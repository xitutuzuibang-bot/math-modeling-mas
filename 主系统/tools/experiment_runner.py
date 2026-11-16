"""Execute frozen candidate commands and validate their actual output evidence."""
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import subprocess
import time
import uuid

if __package__:
    from .data_relations import causal_times
    from .research_protocol import protocol_digest
else:
    from data_relations import causal_times
    from research_protocol import protocol_digest


def _path(root, name):
    if not isinstance(name, str) or not name:
        raise ValueError('path required')
    rel, win = Path(name), PureWindowsPath(name)
    if rel.is_absolute() or win.is_absolute() or win.drive or '..' in rel.parts or '..' in win.parts:
        raise ValueError('path escapes root')
    base = Path(root).resolve()
    target = base
    for part in rel.parts:
        target /= part
        if target.is_symlink() or (hasattr(target, 'is_junction') and target.is_junction()):
            raise ValueError('links are not allowed')
    target = target.resolve()
    if not target.is_relative_to(base):
        raise ValueError('path escapes root')
    return target


def _record(root, name):
    return {'path': name, 'sha256': hashlib.sha256(_path(root, name).read_bytes()).hexdigest()}


def _check_records(root, records):
    if not isinstance(records, list) or not records:
        raise ValueError('nonempty file records required')
    for rec in records:
        if _record(root, rec['path']) != rec:
            raise ValueError('missing or stale file: ' + rec['path'])


def _rows(root, name):
    with _path(root, name).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError('missing or duplicate CSV header')
        count = 0
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError('malformed CSV')
            count += 1
            yield row
        if not count: raise ValueError('empty CSV')


def aggregate_metric(root: Path, csv_path: str, column: str, aggregation: str) -> float:
    if aggregation not in ('sum', 'mean', 'max'):
        raise ValueError('unsupported aggregation requires independently reviewed evaluation script')
    count, total, maximum = 0, 0.0, -math.inf
    for row in _rows(root, csv_path):
        value = float(row[column])
        if not math.isfinite(value): raise ValueError('nonfinite metric')
        total += value
        maximum = max(maximum, value)
        count += 1
    result = maximum if aggregation == 'max' else total / count if aggregation == 'mean' else total
    if not math.isfinite(result): raise ValueError('nonfinite aggregate')
    return result


def _split_plan(root, ev):
    record = ev['split_plan']
    _check_records(root, [record])
    plan = json.loads(_path(root, record['path']).read_text(encoding='utf-8-sig'))
    def members(values, nonempty=True):
        if not isinstance(values, list) or (nonempty and not values) or any(not isinstance(x, str) or not x.strip() for x in values) or len(set(values)) != len(values):
            raise ValueError('invalid sample IDs')
        return set(values)
    def index(rows):
        if not isinstance(rows, list): raise ValueError('folds must be a list')
        out = {}
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'].strip() or row['id'] in out: raise ValueError('invalid fold ID')
            out[row['id']] = row
        return out
    folds = index(plan['folds'])
    if not folds: raise ValueError('folds required')
    for fold in folds.values():
        train, test = members(fold['train']), members(fold['test'])
        if train & test: raise ValueError('outer split overlaps')
        for inner in index(fold['inner']).values():
            a, b = members(inner['train']), members(inner['validation'])
            if a & b or not (a | b) <= train: raise ValueError('invalid inner split')
    if ev['row_keys'] != ['fold_id', 'sample_id']: raise ValueError('split plan requires fold and sample keys')
    for row in _rows(root, ev['evaluation_set']['path']):
        if row['fold_id'] not in folds or row['sample_id'] not in folds[row['fold_id']]['test']: raise ValueError('evaluation key outside test split')
    return folds, members, index


def _check_fit(root, ev, name):
    folds, members, index = _split_plan(root, ev)
    actual = index(json.loads(_path(root, name).read_text(encoding='utf-8-sig'))['folds'])
    if set(actual) != set(folds): raise ValueError('fit fold coverage mismatch')
    for fid, fold in folds.items():
        a = actual[fid]
        if not members(a['fit']) <= set(fold['train']) or not members(a['init'], False) <= set(fold['train']): raise ValueError('outer fit or init outside train')
        inner, observed = index(fold['inner']), index(a['inner'])
        if set(inner) != set(observed): raise ValueError('inner fold coverage mismatch')
        for iid, spec in inner.items():
            item = observed[iid]
            if not members(item['fit']) <= set(spec['train']) or not members(item['init'], False) <= set(spec['train']) or members(item['score']) != set(spec['validation']): raise ValueError('invalid inner fit, init or score')


def _evaluate(root, protocol, output):
    ev = protocol['evaluation']
    _check_records(root, [ev['evaluation_set']])
    keys = ev['row_keys']
    if not isinstance(keys, list) or not keys or len(set(keys)) != len(keys) or not all(isinstance(k, str) and k for k in keys):
        raise ValueError('row keys required')
    def indexed(rows):
        result = set()
        for row in rows:
            key = tuple(row[k] for k in keys)
            if any(not v.strip() for v in key) or key in result: raise ValueError('missing or duplicate evaluation key')
            result.add(key)
        return result
    frozen_rows = list(_rows(root, ev['evaluation_set']['path']))
    expected = indexed(frozen_rows)
    if 'split_plan' in ev: _split_plan(root, ev)
    if indexed(_rows(root, output)) != expected: raise ValueError('evaluation set mismatch')
    rows = _rows(root, output)
    columns = ev.get('columns', {})
    unit = columns.get('unit', 'unit')
    window = columns.get('window', 'window')
    feasible = columns.get('feasible', 'feasible')
    for row in rows:
        if row[unit] != ev['units'] or row[feasible].lower() != 'true':
            raise ValueError('unit mismatch or infeasible row')
        spec = ev['window']
        if spec != 'not_applicable':
            if isinstance(spec, str):
                if row[window] != spec: raise ValueError('window mismatch')
            elif isinstance(spec, dict):
                stamp = datetime.fromisoformat(row[window].replace('Z', '+00:00'))
                start = datetime.fromisoformat(spec['start'].replace('Z', '+00:00'))
                end = datetime.fromisoformat(spec['end'].replace('Z', '+00:00'))
                if any(x.tzinfo is None for x in (stamp, start, end)) or not start <= stamp <= end:
                    raise ValueError('outside evaluation window')
            else: raise ValueError('invalid window')
    for item in ev.get('causal_times', []):
        if not causal_times(item['feature_available_at'], item['prediction_at'], item['label_start']):
            raise ValueError('future feature')
    weight = ev.get('weight_column')
    if ev['aggregation'] == 'weighted_mean':
        if not isinstance(weight, str) or not weight or weight in keys or weight == ev['metric']: raise ValueError('invalid weight column')
        weights = {}
        for row in frozen_rows:
            w = float(row[weight])
            if not math.isfinite(w) or w < 0: raise ValueError('invalid frozen weight')
            weights[tuple(row[k] for k in keys)] = w
        denominator = math.fsum(weights.values())
        if not math.isfinite(denominator) or denominator <= 0: raise ValueError('invalid frozen weight total')
        terms = []
        for row in _rows(root, output):
            w = weights[tuple(row[k] for k in keys)]
            if weight in row and float(row[weight]) != w: raise ValueError('candidate weight mismatch')
            value = float(row[ev['metric']])
            if not math.isfinite(value): raise ValueError('nonfinite metric')
            terms.append(w * value)
        result = math.fsum(terms) / denominator
        if not math.isfinite(result): raise ValueError('nonfinite aggregate')
        return {ev['metric']: result}
    if weight is not None: raise ValueError('weight column requires weighted_mean')
    return {ev['metric']: aggregate_metric(root, output, ev['metric'], ev['aggregation'])}


def _check_evaluator(root, protocol, argv):
    ev = protocol['evaluation']
    evaluator = ev.get('evaluator')
    computation = ev.get('metric_computation', 'column')
    if computation not in ('column', 'custom'):
        raise ValueError('unknown metric computation')
    if evaluator is None:
        if computation == 'custom': raise ValueError('custom metric requires reviewed evaluator')
        return
    try:
        script, review = evaluator['script'], evaluator['review']
        _check_records(root, [script, review])
        if script not in ev['code'] or script['path'] not in argv:
            raise ValueError('evaluator script must be in code manifest and argv')
        data = json.loads(_path(root, review['path']).read_text(encoding='utf-8-sig'))
        if (not isinstance(data, dict) or not all(isinstance(data.get(k), str) and data[k].strip() for k in
                ('reviewer', 'reviewer_task_id', 'author_task_id', 'notes')) or
                data.get('status') != 'passed' or
                data['reviewer_task_id'] == data['author_task_id'] or
                data['reviewer'] == protocol.get('scope', {}).get('author') or
                data.get('script_sha256') != script['sha256'] or
                data.get('metric') != ev['metric'] or data.get('aggregation') != ev['aggregation']):
            raise ValueError('evaluator review is missing, mismatched, or not independent')
    except (KeyError, TypeError, OSError) as exc:
        raise ValueError('invalid evaluator or review') from exc


def _frozen_paths(root, value):
    """Collect every hash-bound file declared anywhere in the frozen contract."""
    paths = []
    if isinstance(value, dict):
        if isinstance(value.get('path'), str) and isinstance(value.get('sha256'), str):
            paths.append(_path(root, value['path']))
        for child in value.values():
            paths.extend(_frozen_paths(root, child))
    elif isinstance(value, list):
        for child in value:
            paths.extend(_frozen_paths(root, child))
    return paths


def _same_file(first, second):
    if first == second:
        return True
    return first.exists() and second.exists() and first.samefile(second)


def run_candidate(root: Path, protocol: dict, candidate_id: str, argv: list[str], output_csv: str) -> dict:
    root = Path(root).resolve()
    ev = protocol['evaluation']
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x for x in argv):
        raise ValueError('argv must be a nonempty list of strings')
    if candidate_id not in [c['id'] for c in protocol['candidates']]: raise ValueError('unknown candidate')
    config = ev['candidate_configs'][candidate_id]
    if ev['candidate_argv'][candidate_id] != argv: raise ValueError('argv differs from frozen command')
    inputs, code = ev['inputs'], ev['code']
    _check_records(root, inputs); _check_records(root, code); _check_records(root, [ev['evaluation_set']]); _check_evaluator(root, protocol, argv)
    if 'split_plan' in ev: _split_plan(root, ev)
    output = _path(root, output_csv)
    side_name = output_csv + '.fit.json' if 'split_plan' in ev else None
    side = _path(root, side_name) if side_name else None
    token = uuid.uuid4().hex
    stdout_name, stderr_name = f'{output_csv}.{token}.stdout.log', f'{output_csv}.{token}.stderr.log'
    log_paths = [_path(root, stdout_name), _path(root, stderr_name)]
    protected = _frozen_paths(root, protocol)
    if any(_same_file(target, frozen) for target in [output, *([side] if side else []), *log_paths] for frozen in protected):
        raise ValueError('output or log conflicts with frozen evidence')
    if any(p.exists() for p in log_paths) or any(_same_file(output, p) for p in log_paths):
        raise ValueError('log path already exists or conflicts with output')
    if side and (any(_same_file(side, p) for p in [output, *log_paths])): raise ValueError('sidecar path collision')
    if output.exists(): output.unlink()
    if side and side.exists(): side.unlink()
    started = datetime.now(timezone.utc).isoformat()
    clock = time.monotonic()
    timeout = protocol['budget']['wall_seconds']
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0: raise ValueError('invalid wall budget')
    timed_out = False
    launch_failed = False
    with log_paths[0].open('xb') as stdout, log_paths[1].open('xb') as stderr:
        try:
            result = subprocess.run(argv, cwd=root, stdout=stdout, stderr=stderr, timeout=timeout, shell=False)
            status = result.returncode
        except subprocess.TimeoutExpired:
            timed_out, status = True, None
            stderr.write(b'\nProcess exceeded wall-clock budget.\n')
        except OSError as exc:
            launch_failed, status = True, None
            stderr.write(str(exc).encode('utf-8'))
    receipt = {'id': token, 'candidate_id': candidate_id, 'protocol_sha256': protocol_digest(protocol),
        'configuration': config.copy(), 'argv': list(argv), 'started_at': started,
        'ended_at': datetime.now(timezone.utc).isoformat(), 'wall_seconds': time.monotonic() - clock,
        'exit_status': status, 'timed_out': timed_out, 'launch_failed': launch_failed, 'inputs': inputs.copy(), 'code': code.copy(),
        'logs': [_record(root, stdout_name), _record(root, stderr_name)],
        'outputs': [_record(root, output_csv)] if output.is_file() else [], 'metrics': {}}
    if side and side.is_file(): receipt['outputs'].append(_record(root, side_name))
    if status == 0 and not timed_out and output.is_file():
        try:
            if side_name: _check_fit(root, ev, side_name)
            receipt['metrics'] = _evaluate(root, protocol, output_csv)
        except (ValueError, KeyError, TypeError, OSError, OverflowError, csv.Error): pass
    return receipt


def validate_receipt(root: Path, receipt: dict, protocol: dict) -> dict:
    errors = []
    try:
        if receipt['protocol_sha256'] != protocol_digest(protocol): raise ValueError('protocol changed; run is exploratory')
        ev = protocol['evaluation']; cid = receipt['candidate_id']
        if cid not in [c['id'] for c in protocol['candidates']] or receipt['configuration'] != ev['candidate_configs'][cid]: raise ValueError('candidate or configuration mismatch')
        if receipt['argv'] != ev['candidate_argv'][cid] or not isinstance(receipt['argv'], list) or not receipt['argv'] or not all(isinstance(x, str) and x for x in receipt['argv']): raise ValueError('argv differs from frozen command')
        if type(receipt['exit_status']) is not int or receipt['exit_status'] != 0 or receipt['timed_out'] is not False or receipt['launch_failed'] is not False: raise ValueError('execution failed or timed out')
        start, end = (datetime.fromisoformat(receipt[k]) for k in ('started_at', 'ended_at'))
        if start.tzinfo is None or end.tzinfo is None or end < start or not 0 <= receipt['wall_seconds'] <= protocol['budget']['wall_seconds'] + 1: raise ValueError('invalid execution times')
        _check_evaluator(root, protocol, receipt['argv'])
        if receipt['inputs'] != ev['inputs'] or receipt['code'] != ev['code']: raise ValueError('input or code contract mismatch')
        _check_records(root, receipt['inputs']); _check_records(root, receipt['code']); _check_records(root, receipt['logs']); _check_records(root, receipt['outputs'])
        if len(receipt['logs']) != 2 or len(receipt['outputs']) != (2 if 'split_plan' in ev else 1): raise ValueError('missing logs or output')
        artifacts = [_path(root, rec['path']) for rec in receipt['outputs'] + receipt['logs']]
        protected = _frozen_paths(root, protocol)
        if any(_same_file(target, frozen) for target in artifacts for frozen in protected):
            raise ValueError('output or log conflicts with frozen evidence')
        if any(_same_file(a, b) for i, a in enumerate(artifacts) for b in artifacts[i+1:]):
            raise ValueError('output or log collision')
        if 'split_plan' in ev:
            if receipt['outputs'][1]['path'] != receipt['outputs'][0]['path'] + '.fit.json': raise ValueError('invalid sidecar path')
            _check_fit(root, ev, receipt['outputs'][1]['path'])
        actual = _evaluate(root, protocol, receipt['outputs'][0]['path'])
        if receipt['metrics'] != actual: raise ValueError('metric differs from recomputed output')
    except (ValueError, TypeError, KeyError, OSError, OverflowError, AttributeError, csv.Error) as exc:
        errors.append(str(exc))
    return {'passed': not errors, 'errors': errors, 'semantic_truth_certified': False}
