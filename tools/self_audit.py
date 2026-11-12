"""Structural and evidence binding checks for a modeling self-audit.

These checks do not certify the truth of the review or reviewer independence.
"""
import hashlib
from pathlib import Path

IDS = {f'{c}{i:02d}' for c, n in [('A',4),('B',4),('C',5),('D',3),('E',6),('F',4)] for i in range(1,n+1)}
STATUSES = {'pass', 'issue', 'pending', 'not_applicable'}
BASES = {'official_confirmed', 'official_candidate', 'user', 'skill_default'}
FORMATS = {'docx', 'word_pdf', 'html', 'html_pdf'}


def summarize_findings(audit):
    unique = {}
    for item in audit.get('findings', []):
        if isinstance(item, dict) and item.get('id'):
            unique.setdefault(item['id'], item)
    return {'total': len(unique), 'by_priority': {p: sum(x.get('priority') == p for x in unique.values()) for p in ('P0','P1','P2','P3')}, 'by_status': {s: sum(x.get('status') == s for x in unique.values()) for s in STATUSES}}


def _check_audit(root: Path, audit: dict, *, final: bool = False) -> dict:
    root = Path(root).resolve()
    errors, warnings, pending, blockers = [], [], [], []
    def rows(key):
        value = audit.get(key)
        if not isinstance(value, list) or any(not isinstance(x, dict) for x in value):
            errors.append(f'{key} must be a list of objects')
            return []
        return value
    def binding(item, label):
        path, digest = item.get('path'), item.get('sha256')
        if not isinstance(path, str) or not path or not isinstance(digest, str):
            errors.append(f'{label}: path and sha256 required'); return
        candidate = (root / path).resolve()
        if not candidate.is_relative_to(root) or candidate == root:
            errors.append(f'{label}: path outside root'); return
        if not candidate.is_file():
            errors.append(f'{label}: missing file {path}'); return
        if hashlib.sha256(candidate.read_bytes()).hexdigest() != digest:
            errors.append(f'{label}: hash mismatch {path}')
    if not isinstance(audit, dict):
        return {'passed':False,'errors':['audit must be object'],'warnings':[],'pending_checks':[],'release_blockers':[],'missing_formats':[], 'semantic_truth_certified':False}
    if audit.get('schema_version') != 1: errors.append('schema_version must be 1')
    mode = audit.get('mode')
    if mode not in {'precheck','full'}: errors.append('invalid mode')
    if final and mode != 'full': blockers.append('precheck is not a full audit')
    checks = rows('checks'); ids = [x.get('id') for x in checks]
    if len(ids) != len(set(ids)): errors.append('duplicate check IDs')
    if any(x not in IDS for x in ids): errors.append('unknown check ID')
    if mode == 'full' and set(ids) != IDS: errors.append('full audit requires all 26 checks')
    for c in checks:
        status = c.get('status'); ident = c.get('id')
        if status not in STATUSES: errors.append(f'{ident}: invalid status')
        if status in {'pass','issue'} and not c.get('evidence'): errors.append(f'{ident}: evidence required')
        if status == 'not_applicable' and not c.get('reason'): errors.append(f'{ident}: applicability reason required')
        if status == 'pending': pending.append(f'{ident}: pending')
        if status == 'issue': warnings.append(f'{ident}: issue')
    verified_files = set()
    review_data = audit.get('review', {})
    if isinstance(review_data, dict) and isinstance(review_data.get('files'), list):
        for item in review_data['files']:
            if isinstance(item, dict) and isinstance(item.get('path'), str):
                path = (root / item['path']).resolve()
                if path.is_relative_to(root) and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == item.get('sha256'):
                    verified_files.add(path)
    def verified_reference(value):
        return isinstance(value, str) and bool(value) and (root / value.split('#', 1)[0]).resolve() in verified_files
    requirements = rows('requirements'); reqids = [x.get('requirement_id') for x in requirements]
    if not requirements or None in reqids or len(set(reqids)) != len(reqids): errors.append('requirements need unique IDs')
    by_id = {r.get('requirement_id'): r for r in requirements}
    rank = {'skill_default': 0, 'user': 1, 'official_candidate': 2, 'official_confirmed': 3}
    for r in requirements:
        for target in r.get('overrides', []):
            if target in by_id and rank.get(r.get('basis'), -1) <= rank.get(by_id[target].get('basis'), -1):
                errors.append(f"{r.get('requirement_id')}: invalid override precedence or cycle")
        ident = r.get('requirement_id')
        if any(not r.get(k) for k in ('content','measure','basis','source','scope','confirmation','result')) or not isinstance(r.get('overrides'), list): errors.append(f'{ident}: incomplete requirement')
        if r.get('basis') not in BASES or r.get('result') not in STATUSES: errors.append(f'{ident}: invalid basis or result')
        if any(x not in reqids for x in r.get('overrides', [])): errors.append(f'{ident}: unknown override')
        if r.get('basis') == 'official_candidate': pending.append(f'{ident}: official applicability unconfirmed')
        if r.get('basis') == 'official_confirmed' and r.get('confirmation') != 'confirmed': errors.append(f'{ident}: official source not confirmed')
        if r.get('result') == 'pending': pending.append(f'{ident}: requirement pending')
        if r.get('result') == 'issue':
            overridden = any(r.get('requirement_id') in x.get('overrides', []) and x.get('basis') in {'official_confirmed','user'} and rank.get(x.get('basis'), -1) > rank.get(r.get('basis'), -1) and x.get('confirmation') == 'confirmed' for x in requirements)
            candidate_override = mode == 'precheck' and r.get('basis') in {'skill_default', 'user'} and any(ident in x.get('overrides', []) and x.get('basis') == 'official_candidate' for x in requirements)
            deviation = r.get('deviation')
            justified = r.get('basis') == 'skill_default' and isinstance(deviation, dict) and bool(deviation.get('reason')) and verified_reference(deviation.get('evidence'))
            if candidate_override: pending.append(f'{ident}: candidate conflict requires confirmation')
            elif justified: warnings.append(f'{ident}: justified default deviation')
            elif not overridden: blockers.append(f'{ident}: applicable requirement issue ({r.get("basis")})')
    findings = rows('findings'); fids = [x.get('id') for x in findings]
    if None in fids or len(set(fids)) != len(fids): errors.append('findings need unique IDs')
    for f in findings:
        ident = f.get('id')
        if any(not f.get(k) for k in ('check_ids','location','excerpt','basis','priority','confidence','impact','action','status')) or 'closure_evidence' not in f: errors.append(f'{ident}: incomplete finding')
        if f.get('priority') not in {'P0','P1','P2','P3'} or f.get('confidence') not in {'high','medium','low','unknown'} or f.get('status') not in STATUSES: errors.append(f'{ident}: invalid finding classification')
        if not isinstance(f.get('check_ids'), list) or any(x not in IDS for x in f.get('check_ids', [])): errors.append(f'{ident}: invalid check IDs')
        if f.get('status') == 'pending': pending.append(f'{ident}: finding pending')
        if f.get('priority') in {'P0','P1'} and not (f.get('status') == 'pass' and verified_reference(f.get('closure_evidence')) and f.get('closure_verified') is True): blockers.append(f'{ident}: unresolved {f.get("priority")}')
    review = audit.get('review', {})
    if not isinstance(review, dict): review = {}; errors.append('review must be object')
    files = review.get('files', [])
    if not isinstance(files, list) or not files or any(not isinstance(x, dict) for x in files): errors.append('review files required'); files=[]
    seen = set()
    artifact_paths = {(root / x['path']).resolve() for x in rows('artifacts') if isinstance(x.get('path'), str)}
    for item in files:
        path = item.get('path', '')
        if path in seen: errors.append('duplicate reviewed file')
        seen.add(path)
        if isinstance(path, str) and ((root / path).resolve().name in {'self-audit.json','manifest.json','delivery-manifest.json'} or (root / path).resolve() in artifact_paths): errors.append(f'review dependency cycle: {path}')
        binding(item, 'review')
    for c in checks:
        evidence = c.get('evidence', [])
        if not isinstance(evidence, list) or any(not isinstance(x, str) or x.split('#', 1)[0] not in seen for x in evidence):
            errors.append(f"{c.get('id')}: evidence must reference a reviewed file")
    human = review.get('human_review')
    if not isinstance(human, dict) or human.get('status') != 'completed' or not verified_reference(human.get('evidence')): pending.append('human review not evidenced')
    artifacts = audit.get('artifacts', []) if isinstance(audit.get('artifacts'), list) else []
    for a in artifacts: binding(a, 'artifact')
    required = audit.get('required_formats', sorted(FORMATS) if mode == 'full' else [])
    if not isinstance(required, list) or any(x not in FORMATS for x in required): errors.append('invalid required formats'); required=[]
    override = audit.get('format_override')
    if set(required) != FORMATS and mode == 'full' and (not isinstance(override, dict) or not override.get('source') or not override.get('reason')):
        errors.append('format override requires user source and reason')
    missing = sorted(set(required) - {x.get('format') for x in artifacts})
    if missing: warnings.append('report formats missing')
    passed = not (errors or blockers or pending or any(c.get('status') == 'issue' for c in checks) or (final and missing))
    return {'passed':passed, 'errors':errors, 'warnings':warnings, 'pending_checks':pending, 'release_blockers':blockers, 'missing_formats':missing, 'semantic_truth_certified':False}


def check_audit(root: Path, audit: dict, *, final: bool = False) -> dict:
    try:
        return _check_audit(root, audit, final=final)
    except (TypeError, ValueError, KeyError, OSError, AttributeError) as exc:
        return {'passed': False, 'errors': [f'malformed audit: {exc}'], 'warnings': [], 'pending_checks': [], 'release_blockers': [], 'missing_formats': [], 'semantic_truth_certified': False}
