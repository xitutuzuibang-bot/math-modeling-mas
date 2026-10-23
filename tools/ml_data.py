"""Read-only structural audit for supervised ML CSV data and split contracts."""
import csv
from datetime import datetime
import hashlib
import io
import json
import math
import sqlite3
import tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))

PARTITIONS = ('train', 'validation', 'test')
ROLE_SKILLS = {
    'data': ['exploratory-data-analysis', 'scikit-learn'],
    'solver': ['scikit-learn'],
    'verifier': ['scikit-learn', 'verification-before-completion'],
}


def inside(root, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('expected nonempty project-relative path')
    root = Path(root).resolve()
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError('path outside project')
    return path


def load_contract(root, contract_path):
    contract_file = inside(root, contract_path)
    contract = json.loads(contract_file.read_text(encoding='utf-8-sig'))
    if not isinstance(contract, dict) or contract.get('document_type') != 'ml-data-contract':
        raise ValueError('expected ml-data-contract')
    if contract.get('status') != 'ready':
        raise ValueError('ML data contract must be ready; draft/stale cannot run')
    if contract.get('task') not in ('classification', 'regression'):
        raise ValueError('task must be classification or regression')
    split = contract.get('split')
    if not isinstance(split, dict) or split.get('strategy') not in ('iid', 'group', 'time'):
        raise ValueError('split strategy must be iid, group or time')
    for value in (contract.get('row_id'), contract.get('target'), split.get('column')):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('row_id, target and split column are required')
    if len({contract['row_id'], contract['target'], split['column']}) != 3:
        raise ValueError('row_id, target and split column must differ')
    for field in ('group_column', 'time_column'):
        value = split.get(field)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f'{field} must be a column name or null')
    if split['strategy'] == 'group' and not split.get('group_column'):
        raise ValueError('group strategy requires group_column')
    if split['strategy'] == 'time' and not split.get('time_column'):
        raise ValueError('time strategy requires time_column')
    gap = split.get('gap_seconds', 0)
    if isinstance(gap, bool) or not isinstance(gap, (int, float)) or not math.isfinite(gap) or gap < 0:
        raise ValueError('gap_seconds must be a finite nonnegative number')
    features = contract.get('features')
    if not isinstance(features, list) or not features or not all(isinstance(f, str) and f.strip() for f in features):
        raise ValueError('features must be a nonempty list of column names')
    if len(features) != len(set(features)):
        raise ValueError('duplicate feature names')
    protected = {contract['target'], contract['row_id'], split['column'], split.get('group_column')}
    if protected.intersection(features):
        raise ValueError('features include protected target, ID, group or split columns')
    availability = contract.get('feature_availability')
    if not isinstance(availability, dict):
        raise ValueError('feature availability at prediction must be declared')
    for feature in features:
        item = availability.get(feature)
        if not isinstance(item, dict) or item.get('available_at_prediction') is not True:
            raise ValueError(f'feature {feature} not declared available at prediction')
        if not isinstance(item.get('basis'), str) or not item['basis'].strip():
            raise ValueError(f'prediction availability basis missing for {feature}')
    data_file = inside(root, contract.get('data_path'))
    if not (data_file.is_dir() and (data_file / 'manifest.json').is_file()) and (data_file.suffix.lower() != '.csv' or not data_file.is_file()):
        raise ValueError('data_path must reference UTF-8 CSV or a verified Parquet dataset')
    return contract, contract_file, data_file


def audit(root, contract_path):
    with tempfile.TemporaryDirectory(dir=Path(root)) as scratch:
        connection = sqlite3.connect(str(Path(scratch) / 'audit.sqlite'))
        connection.execute('PRAGMA cache_size=-8192')
        connection.execute('PRAGMA temp_store=FILE')
        try:
            return _audit(root, contract_path, connection)
        except csv.Error as exc:
            raise ValueError('CSV parsing failed') from exc
        finally:
            connection.close()


def _audit(root, contract_path, connection):
    contract, contract_file, data_file = load_contract(root, contract_path)
    from quality_gates import sha256
    from disk_state import DiskMap, TimeBounds
    if data_file.is_dir():
        from big_data import validate_dataset
        import polars as pl
        manifest = validate_dataset(data_file)
        columns = list(manifest['schema'])
        def parquet_rows():
            for shard in manifest['shards']:
                for row in pl.read_parquet(data_file / shard['path']).iter_rows(named=True):
                    yield {k: '' if v is None else str(v) for k, v in row.items()}
        reader = parquet_rows()
        input_hash = sha256(data_file / 'manifest.json')
    else:
        input_hash = sha256(data_file)
        with data_file.open(encoding='utf-8-sig', newline='') as stream:
            columns = csv.DictReader(stream, strict=True).fieldnames
        def csv_rows():
            with data_file.open(encoding='utf-8-sig', newline='') as stream:
                yield from csv.DictReader(stream, strict=True)
        reader = csv_rows()
    if not columns or len(columns) != len(set(columns)) or any(not name for name in columns):
        raise ValueError('CSV needs unique nonempty column headers')
    split = contract['split']
    required = {contract['row_id'], contract['target'], split['column'], *contract['features']}
    required.update(value for value in (split.get('group_column'), split.get('time_column')) if value)
    if required.difference(columns):
        raise ValueError('CSV missing required columns: ' + ', '.join(sorted(required.difference(columns))))
    errors, warnings = set(), set()
    counts = dict.fromkeys(PARTITIONS, 0)
    ids, groups, feature_splits = (DiskMap(connection, name) for name in ('ids', 'groups', 'features'))
    times = {part: TimeBounds() for part in PARTITIONS}
    labels = {part: set() for part in PARTITIONS}
    missing = dict.fromkeys(contract['features'], 0)
    try:
        rows = reader
    except csv.Error as exc:
        raise ValueError('CSV parsing failed') from exc
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            errors.add('malformed_csv_row')
            continue
        identity = row[contract['row_id']].strip()
        if not identity or identity in ids:
            errors.add('duplicate_or_missing_row_id')
        ids.add(identity)
        partition = row[split['column']]
        if partition not in counts:
            errors.add('invalid_partition')
        else:
            counts[partition] += 1
        if not row[contract['target']].strip():
            errors.add('missing_target')
        if partition not in counts:
            continue
        if contract['task'] == 'classification':
            labels[partition].add(row[contract['target']])
            if len(labels[partition]) > 20_000:
                raise ValueError('classification label cardinality exceeds audit budget; review task definition')
        for feature in missing:
            missing[feature] += int(not row[feature].strip())
        group_column = split.get('group_column')
        if group_column:
            group = row[group_column].strip()
            if not group:
                errors.add('missing_group')
            if group in groups and groups[group] != partition:
                errors.add('group_overlap')
            groups[group] = partition
        fingerprint = tuple(row[f] for f in contract['features'])
        if fingerprint in feature_splits and feature_splits[fingerprint] != partition:
            warnings.add('cross_split_equal_features_review')
        feature_splits[fingerprint] = partition
        if split['strategy'] == 'time':
            try:
                instant = datetime.fromisoformat(row[split['time_column']].replace('Z', '+00:00'))
                if instant.tzinfo is None:
                    raise ValueError('timestamps need timezone offsets')
                times[partition].append(instant)
            except ValueError:
                errors.add('invalid_or_timezone_missing_time')
    if not all(counts.values()):
        errors.add('empty_required_partition')
    if split['strategy'] == 'time' and all(times.values()):
        for earlier, later in zip(PARTITIONS, PARTITIONS[1:]):
            delta = (min(times[later]) - max(times[earlier])).total_seconds()
            if delta <= 0 or delta < split.get('gap_seconds', 0):
                errors.add('time_order_or_gap')
    if contract['task'] == 'classification':
        if len(labels['train']) < 2:
            errors.add('single_class_training')
        if (labels['validation'] | labels['test']) - labels['train']:
            errors.add('unseen_target_class')
    if split['strategy'] == 'iid':
        warnings.add('iid_independence_not_verified')
    current_hash = sha256(data_file / 'manifest.json' if data_file.is_dir() else data_file)
    if current_hash != input_hash:
        errors.add('input_changed_during_audit')
    return {
        'passed': not errors, 'scope': 'automated_structural_checks_only',
        'semantic_review_required': True, 'availability_declarations_independently_verified': False,
        'input_sha256': input_hash,
        'storage': 'parquet_shards' if data_file.is_dir() else 'streamed_csv',
        'index_backend': 'sqlite_disk',
        'contract_sha256': hashlib.sha256(contract_file.read_bytes()).hexdigest(),
        'strategy': split['strategy'], 'counts': counts, 'missing_features': missing,
        'errors': sorted(errors), 'warnings': sorted(warnings),
        'not_checked': ['target-derived feature semantics', 'prediction-time availability evidence',
                        'fold-local fitting', 'near duplicates', 'label-window overlap',
                        'test-set tuning history', 'model validity'],
    }


def prepare(root, role, inputs):
    if role not in ROLE_SKILLS:
        raise ValueError('ml-data pipeline only supports data, solver and verifier roles')
    candidates = []
    for value in inputs:
        path = inside(root, value)
        if path.suffix.lower() != '.json' or not path.is_file():
            continue
        try:
            candidate = json.loads(path.read_text(encoding='utf-8-sig'))
        except (UnicodeError, ValueError):
            continue
        if isinstance(candidate, dict) and candidate.get('document_type') == 'ml-data-contract':
            candidates.append(value)
    if len(candidates) != 1:
        raise ValueError('ml-data needs exactly one input ml-data-contract JSON')
    workflow = inside(root, 'workflows/ml-data.md')
    if not workflow.is_file():
        raise ValueError('missing ml-data workflow')
    report = audit(root, candidates[0])
    if role == 'solver' and not report['passed']:
        raise ValueError('ML structural audit failed; return to data role: ' + ', '.join(report['errors']))
    return {'id': 'ml-data', 'workflow': str(workflow),
            'contract': str(inside(root, candidates[0])), 'audit': report}, ROLE_SKILLS[role]
