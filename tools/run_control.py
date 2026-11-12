"""Recompute evidence before advancing a run; invalidate downstream artifacts."""
import argparse
import copy
import csv
import json
import math
from pathlib import Path
if __package__:
    from .quality_gates import (sha256, within, check_requirements, check_assumptions, check_delivery_bundle,
                                check_claim_ledger, check_result_index, check_verifications, check_formal_research)
else:
    from quality_gates import (sha256, within, check_requirements, check_assumptions, check_delivery_bundle,
                               check_claim_ledger, check_result_index, check_verifications, check_formal_research)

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

def check_audit_ready(root, data):
    """Validate frozen materials and a scoped precheck, allowing open findings."""
    if __package__:
        from .self_audit import check_audit
    else:
        from self_audit import check_audit

    def bound(item):
        if not isinstance(item, dict):
            raise ValueError('audit readiness requires file bindings')
        path = within(root, item['path'])
        if not path.is_file() or not path.stat().st_size or sha256(path) != item['sha256']:
            raise ValueError('stale or missing audit input')
        return path

    paper = bound(data['paper'])
    if paper.suffix.lower() != '.pdf':
        raise ValueError('audit readiness requires a PDF')
    import fitz
    try:
        with fitz.open(paper) as doc:
            if not doc.is_pdf or doc.needs_pass or len(doc) == 0:
                raise ValueError('audit readiness requires a readable PDF')
    except RuntimeError as exc:
        raise ValueError(f'audit readiness: {exc}') from exc
    inputs = data.get('inputs')
    if not isinstance(inputs, list) or not inputs:
        raise ValueError('audit readiness requires inputs')
    paths = [bound(item) for item in inputs]
    precheck_path = bound(data['precheck'])
    precheck = json.loads(precheck_path.read_text(encoding='utf-8-sig'))
    if precheck.get('mode') != 'precheck' or not precheck.get('checks'):
        raise ValueError('executed precheck required')
    audited = {row.get('path'): row.get('sha256') for row in precheck.get('review', {}).get('files', [])}
    if any(audited.get(row['path']) != row['sha256'] for row in [data['paper'], *inputs]):
        raise ValueError('precheck must bind paper and inputs')
    checked = check_audit(root, precheck)
    return {'passed': not checked['errors'], 'errors': checked['errors'], 'precheck': checked,
            'inputs': [str(path) for path in (paper, *paths, precheck_path)]}


def check_writing(root, data):
    """Apply the formal writing gate to transitions and task packets."""
    try:
        claims = json.loads(within(root, data['claims']).read_text(encoding='utf-8-sig'))
        index = json.loads(within(root, data['results']).read_text(encoding='utf-8-sig'))
        core = [claim['claim_id'] for claim in claims['claims'] if claim['critical']]
        checks = {'claims': check_claim_ledger(root, claims), 'results': check_result_index(root, index),
                  'verification': check_verifications(data['verifications'], core, root=root),
                  'research': check_formal_research(root, data, claims)}
    except (KeyError, OSError, TypeError) as exc:
        raise ValueError(f'invalid writing manifest: {exc}') from exc
    errors = [f'{key}: {error}' for key, check in checks.items() for error in check['errors']]
    return {'passed': all(check['passed'] for check in checks.values()), 'errors': errors, 'checks': checks}


def transition(root, state, next_stage, gate):
    current = state.get('stage')
    if current not in STAGES or next_stage not in STAGES or STAGES.index(next_stage) != STAGES.index(current)+1:
        raise ValueError('stage skipping or implicit rollback prohibited')
    allowed = {'formulation': 'requirements', 'baseline': 'assumptions', 'solving': 'numeric',
               'verification': 'numeric', 'writing': 'writing', 'audit': 'audit_ready', 'delivery': 'delivery'}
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
        elif gate['kind'] == 'audit_ready':
            result = check_audit_ready(root, data)
        elif gate['kind'] == 'writing':
            result = check_writing(root, data)
        else:
            if type(data.get('schema_version')) is not int or data.get('schema_version') != 5:
                raise ValueError('release requires v5 bundle')
            result = check_delivery_bundle(root, data)
    if not result['passed']:
        details = '; '.join(result.get('errors', []))
        raise ValueError(f'recomputed gate failed: {details}' if details else 'recomputed gate failed')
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
