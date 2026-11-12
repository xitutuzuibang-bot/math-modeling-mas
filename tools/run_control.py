"""Recompute evidence before advancing a run; invalidate downstream artifacts."""
import argparse
import copy
import csv
import json
import math
from pathlib import Path
if __package__:
    from .quality_gates import sha256, within, check_requirements, check_assumptions, check_delivery_bundle
else:
    from quality_gates import sha256, within, check_requirements, check_assumptions, check_delivery_bundle

STAGES = ['intake', 'formulation', 'baseline', 'solving', 'verification', 'writing', 'audit', 'delivery']

def compare(root, path, *, atol, rtol):
    if any(type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in (atol, rtol)):
        raise ValueError('finite nonnegative tolerances required')
    target = within(root, path)
    rows = failures = 0
    maximum = 0.
    with target.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            observed, reference = float(row['observed']), float(row['reference'])
            if not math.isfinite(observed) or not math.isfinite(reference):
                raise ValueError('nonfinite comparison evidence')
            error = abs(observed-reference)
            maximum = max(maximum, error)
            failures += error > atol + rtol * abs(reference)
            rows += 1
    if not rows:
        raise ValueError('comparison evidence empty')
    return {'passed': failures == 0, 'rows': rows, 'failures': failures, 'max_absolute_error': maximum,
            'kind': 'numeric', 'path': path, 'sha256': sha256(target), 'atol': atol, 'rtol': rtol}

def transition(root, state, next_stage, gate):
    current = state.get('stage')
    if current not in STAGES or next_stage not in STAGES or STAGES.index(next_stage) != STAGES.index(current)+1:
        raise ValueError('stage skipping or implicit rollback prohibited')
    allowed = {'formulation': 'requirements', 'baseline': 'assumptions', 'solving': 'numeric',
               'verification': 'numeric', 'writing': 'writing', 'audit': 'delivery', 'delivery': 'delivery'}
    if gate.get('kind') != allowed[next_stage]:
        raise ValueError('wrong gate for requested stage')
    if gate['kind'] == 'numeric':
        if sha256(within(root, gate['path'])) != gate['sha256']:
            raise ValueError('stale comparison evidence')
        result = compare(root, gate['path'], atol=gate['atol'], rtol=gate['rtol'])
    else:
        if sha256(within(root, gate['path'])) != gate['sha256']:
            raise ValueError('stale gate manifest')
        data = json.loads(within(root, gate['path']).read_text(encoding='utf-8-sig'))
        if gate['kind'] == 'requirements':
            result = check_requirements(root, data, require_artifacts=False)
        elif gate['kind'] == 'assumptions':
            result = check_assumptions(data)
        elif gate['kind'] == 'writing':
            from quality_gates import check_claim_ledger, check_result_index, check_verifications
            claims = json.loads(within(root, data['claims']).read_text(encoding='utf-8-sig'))
            index = json.loads(within(root, data['results']).read_text(encoding='utf-8-sig'))
            checks = [check_claim_ledger(root, claims), check_result_index(root, index),
                      check_verifications(data['verifications'], [x['claim_id'] for x in claims['claims'] if x['critical']], root=root)]
            from reasoning_depth import check_reasoning_depth
            dossier = json.loads(within(root, data['reasoning_depth']).read_text(encoding='utf-8-sig'))
            checks.append(check_reasoning_depth(root, dossier, claims))
            result = {'passed': all(x['passed'] for x in checks)}
        else:
            if type(data.get('schema_version')) is not int or data.get('schema_version') != 4:
                raise ValueError('release requires v4 bundle')
            result = check_delivery_bundle(root, data)
    if not result['passed']:
        raise ValueError('recomputed gate failed')
    updated = copy.deepcopy(state)
    updated['stage'] = next_stage
    updated.setdefault('history', []).append({'from': current, 'to': next_stage, 'gate': gate, 'recomputed': result})
    return updated

def invalidate(state, changed):
    updated = copy.deepcopy(state)
    affected = set(changed)
    while True:
        old = len(affected)
        for item in updated.get('artifacts', []):
            if item['id'] in affected or affected.intersection(item.get('dependencies', [])):
                item['status'] = 'stale'
                affected.add(item['id'])
        if len(affected) == old:
            break
    updated['affected_artifacts'] = sorted(affected)
    return updated

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['compare', 'transition', 'invalidate'])
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--path', required=True)
    parser.add_argument('--gate')
    parser.add_argument('--next-stage')
    parser.add_argument('--changed', action='append', default=[])
    parser.add_argument('--atol', type=float, default=0.)
    parser.add_argument('--rtol', type=float, default=0.)
    args = parser.parse_args()
    if args.command == 'compare':
        result = compare(args.root, args.path, atol=args.atol, rtol=args.rtol)
    else:
        state = json.loads(within(args.root, args.path).read_text(encoding='utf-8-sig'))
        result = (transition(args.root, state, args.next_stage, json.loads(within(args.root, args.gate).read_text(encoding='utf-8-sig')))
                  if args.command == 'transition' else invalidate(state, args.changed))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    raise SystemExit(result.get('passed') is False)

if __name__ == '__main__': main()
