"""Review a training first draft using the pinned modeling system's gates."""
from __future__ import annotations

import json
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from .base_bridge import PATCH_ROOT, check_run_binding, load_base_module, verify_base


FORMAL_RULES = {
    'printed_page_denominator_scope': 'F',
    'submission_source_programs': 'F',
    'backup_email_submission': 'R',
    'result_notice_period': 'R',
    'commercial_display_scope': 'C',
    'team_signature_required': 'F',
}
RESEARCH_KEYS = ('research_protocol', 'research_execution', 'reasoning_depth',
                 'research_handoff', 'comparison_studies', 'results')
DOCUMENT_KEYS = (
    'requirements', 'assumptions', 'verification', 'solver', 'claim_ledger',
    'innovation', 'figure_argument', 'abstract_brief', 'layout_quality', 'revision_review',
    'provenance', 'official_format', 'self_audit',
    *[key for key in RESEARCH_KEYS if key != 'comparison_studies'],
)
INPUT_ERRORS = (AttributeError, ImportError, IndexError, KeyError, OSError,
                OverflowError, RuntimeError, TypeError, ValueError, BadZipFile)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _finding(check_id, source, paths, reason):
    return {'check_id': check_id, 'source': source, 'evidence_paths': list(paths), 'reason': reason}


def _rule_pending(rule, profile):
    rule_id = rule.get('id')
    if (FORMAL_RULES.get(rule_id) != rule.get('source_id') or
            not _text(rule.get('source_id')) or not _text(rule.get('locator'))):
        return False
    if rule_id == 'team_signature_required':
        return rule.get('status') == 'confirmed' and rule.get('value') is True
    return rule.get('status') == 'pending' and _text(profile.get('unresolved', {}).get(rule_id))


def _audit_scope(audit, base_result, profile, sources, audit_path):
    """Classify structured ledger fields while retaining every base diagnostic."""
    blockers, pending = [], {}
    source = 'base:self_audit'
    report_paths = [audit_path]
    for group in ('errors', 'release_blockers'):
        for detail in base_result.get(group, []):
            blockers.append(_finding('self_audit', source, report_paths, detail))
    if audit.get('mode') != 'full' or not base_result.get('runtime_skill_lock_sha256'):
        blockers.append(_finding('self_audit.runtime', source, report_paths,
                                 'Full audit and its independently bound auditor packet lock are required.'))
    expected_pending = 0
    frozen = {row['path']: row['sha256'] for row in audit['review']['files']}

    def reviewed(ref):
        return _text(ref) and ref.split('#', 1)[0] in frozen

    def add_blocker(check_id, message):
        blockers.append(_finding(check_id, source, report_paths, message))

    human = audit['review'].get('human_review', {})
    human_evidence = human.get('evidence')
    if human.get('status') == 'pending' and (not human_evidence or reviewed(human_evidence)):
        expected_pending += 1
        pending['human_review'] = _finding(
            'human_review', 'base:docs/self-audit-integration.md',
            [*report_paths, human_evidence] if human_evidence else report_paths,
            'Team review of the first draft is pending.')
    elif human.get('status') != 'completed' or not reviewed(human_evidence):
        add_blocker('human_review', 'Record pending team review explicitly or bind actual completed review evidence.')

    rules = {rule['id']: rule for rule in profile.get('rules', [])}
    for row in audit['requirements']:
        pending_result = row.get('result') == 'pending'
        official_candidate = row.get('basis') == 'official_candidate'
        if not (pending_result or official_candidate):
            continue
        rule_id = row['requirement_id']
        rule = rules.get(rule_id, {})
        source_ref = row.get('source')
        source_digest = sources.get(rule.get('source_id'), {}).get('sha256')
        if not (_rule_pending(rule, profile) and pending_result and row.get('scope') == 'formal_release'
                and row.get('basis') in ('official_confirmed', 'official_candidate')
                and source_digest and reviewed(source_ref) and '#' in source_ref
                and source_ref.split('#', 1)[1] == rule['locator']
                and frozen[source_ref.split('#', 1)[0]] == source_digest
                and reviewed(row.get('evidence'))):
            add_blocker(rule_id, 'Audit requirement has unresolved applicability or missing verified rule evidence.')
            continue
        expected_pending += 1 + int(official_candidate)
        pending[rule_id] = _finding(
            rule_id, f"{rule['source_id']} {rule['locator']}",
            [audit_path, source_ref, row['evidence']], str(rule['value']))
    for row in audit['checks']:
        if row.get('status') in ('issue', 'pending'):
            add_blocker(row['id'], f"Full audit check is {row['status']}.")
    for row in audit['findings']:
        if row.get('status') in ('issue', 'pending'):
            add_blocker(row['id'], f"Audit finding remains {row['status']}.")

    # At the pinned version each accepted administrative event contributes
    # exactly one base pending entry. Any unexplained pending entry blocks.
    if len(base_result.get('pending_checks', [])) != expected_pending:
        add_blocker('self_audit.pending', 'Base audit has pending conditions outside the allowed ledger entries.')
    if base_result.get('missing_formats'):
        pending['audit_report_formats'] = {
            **_finding('audit_report_formats', 'base:self_audit.FORMATS', report_paths,
                       'Formal audit report formats remain outstanding.'),
            'formats': base_result['missing_formats'],
        }
    if base_result.get('passed') is not True and not (blockers or pending):
        add_blocker('self_audit', 'Base audit did not pass and supplied no eligible pending condition.')
    return blockers, pending


def _claim_coverage(docs, bounds):
    requirements, results = docs['requirements'], docs['results']['results']
    questions = {row['id'] for row in requirements['questions']}
    claims = docs['claim_ledger']['claims']
    core = {row['claim_id'] for row in claims if row['critical'] is True}
    by_claim = {row['claim_id']: row for row in claims}
    resolved = {row['claim_id'] for row in results if row['status'] == 'passed'}
    verified = set(docs['verification']['core_claims'])
    errors = [f'{claim}: critical claim absent from result or verification core index.'
              for claim in sorted((core - resolved) | (core - verified) | (verified - resolved))]
    errors.extend(f'{claim}: verification core claim absent from the claim ledger.'
                  for claim in sorted(verified - by_claim.keys()))
    assumptions = {row['id'] for row in docs['assumptions']['assumptions']}
    covered = set()
    for row in claims:
        claim = row['claim_id']
        refs = set(row.get('requirement_ids', []))
        if refs - questions or set(row.get('assumption_ids', [])) - assumptions:
            errors.append(f'{claim}: claim references an unknown question or assumption.')
        if claim in core & resolved & verified:
            covered.update(refs)
        for mention in row.get('paper_mentions', []):
            if mention.get('role') in ('body', 'conclusion') and bounds:
                page = mention.get('page')
                if type(page) is not int or not bounds[0] <= page < bounds[1]:
                    errors.append(f'{claim}: main argument numeric mention is outside the body.')
    errors.extend(f'{question}: no independently verified critical result covers this question.'
                  for question in sorted(questions - covered))
    outputs = {item['path']: row.get('requirement_id') for row in results for item in row['outputs']}
    for item in requirements['artifacts']:
        if item.get('format') not in ('pdf', 'txt') and outputs.get(item['path']) != item['requirement_id']:
            errors.append(f"{item['path']}: declared requirement output missing from its result index.")
    if bounds:
        for unit in docs.get('research_handoff', {}).get('units', []):
            page = unit.get('paper_page')
            if type(page) is not int or not bounds[0] <= page < bounds[1]:
                errors.append(f"{unit['claim_id']}: reviewed conclusion excerpt is outside the body.")
    return {'passed': not errors, 'errors': errors}


def _provenance(root, provenance, requirements, base, deps):
    if (provenance.get('system_commit') != base['commit']
            or provenance.get('skill_lock_sha256') != base['file_lock_sha256']):
        raise ValueError('Recorded base commit or registry file-lock digest differs from the verified base.')
    entries = provenance['question_inputs']
    paths = {deps._bound(root, row) for row in entries}
    source = requirements['source']
    if deps._bound(root, source) not in paths or len(paths) != len(entries):
        raise ValueError('Provenance must bind the exact question source and distinct input files.')
    return {'passed': True, 'errors': []}


def _independent_execution(root, verification, audit, observed_usage, deps, runner):
    review = audit['review']
    frozen = {row['path']: row['sha256'] for row in review['files']}
    executed = {ref.split('#', 1)[0] for row in review['runs'] for ref in row['evidence']}
    accounted = {(row['path'], row['sha256']) for row in observed_usage}
    observed, errors, files = set(), [], []
    core = set(verification['core_claims'])
    for row in verification['verifications']:
        evidence = row.get('evidence', {})
        claim = row['claim_id']
        if claim not in core or row['tier'] not in ('independent_method', 'external_principle'):
            continue
        if evidence.get('kind') == 'analytic_review' and frozen.get(evidence['path']) == evidence['sha256']:
            observed.add(claim)
        if evidence.get('kind') != 'numeric_comparison':
            continue
        try:
            binding = evidence['execution']
            protocol_ref, receipt_ref = binding['protocol'], binding['receipt']
            protocol = deps._load(deps._bound(root, protocol_ref))
            receipt = deps._load(deps._bound(root, receipt_ref))
            if (receipt_ref['path'] not in executed
                    or (receipt_ref['path'], receipt_ref['sha256']) not in accounted):
                raise ValueError('The auditor run and cumulative compute budget must bind the verifier receipt.')
            required = [evidence, receipt_ref, protocol_ref, *evidence['code_files'], *evidence['input_files']]
            if any(frozen.get(item['path']) != item['sha256'] for item in required):
                raise ValueError('The review must freeze the receipt, its contract, and its code, inputs and comparison.')
            if (receipt['inputs'] != evidence['input_files'] or receipt['code'] != evidence['code_files']
                    or receipt['outputs'][0] != {'path': evidence['path'], 'sha256': evidence['sha256']}
                    or not any(item['path'] in receipt['argv'] for item in receipt['code'])):
                raise ValueError('The receipt must run the declared verifier and bind the exact comparison and inputs.')
            checked = runner.validate_receipt(root, receipt, protocol)
            if not checked['passed']:
                raise ValueError(' '.join(checked['errors']))
            observed.add(claim)
            files.extend(_file_bindings([receipt, protocol]))
        except INPUT_ERRORS as exc:
            errors.append(f'{claim}: invalid independent execution receipt: {exc}')
    errors.extend(f'{claim}: independent verification lacks a successful receipt or frozen proof review.'
                  for claim in sorted(core - observed))
    return {'passed': not errors, 'errors': errors, 'files': files}


def _support_package(root, docs, deps, names, paper):
    spec, audit = docs['official_format'], docs['self_audit']
    path = spec['support_archive']
    result = names(spec['problem'], spec['team'], {'paper': paper, 'support': path})
    if result['errors']:
        return result
    declared = spec['support_files']
    if not isinstance(declared, list) or not declared or len(set(declared)) != len(declared):
        raise ValueError('Support package needs a distinct, nonempty file inventory.')
    solver = {path for row in docs['solver']['records'] for path in row['code_hashes']}
    verification = {item['path'] for row in docs['verification']['verifications']
                    for item in row.get('evidence', {}).get('code_files', [])}
    if not solver or not (solver | verification) <= set(declared):
        raise ValueError('The support inventory omits solver or independent verification code.')
    reviewed = {row['path']: row for row in audit['review']['files']}
    archive = deps._bound(root, reviewed[path])
    if archive.suffix.lower() != '.zip':
        raise ValueError('Include a ZIP of the same source files for byte-for-byte draft verification.')
    with ZipFile(archive) as zipped:
        members = [member.filename for member in zipped.infolist() if not member.is_dir()]
        if len(members) != len(set(members)) or set(members) != set(declared):
            raise ValueError('Support ZIP members differ from the declared file inventory.')
        for name in declared:
            current = deps._bound(root, reviewed[name])
            with zipped.open(name) as member:
                if file_digest(member, 'sha256').hexdigest() != reviewed[name]['sha256']:
                    raise ValueError(f'Support ZIP member differs from frozen file: {current.name}')
    return result


def review_first_draft(base_root: Path, run_root: Path, manifest: dict, profile: dict) -> dict:
    """Read the v5 evidence graph and report whether the draft can be handed to readers."""
    root = Path(run_root).resolve()
    checks, blockers, pending, files = {}, [], {}, {}
    report = {'ready_for_team_review': False, 'technical_blockers': blockers,
              'administrative_pending': [], 'base_checks': checks, 'format_check': {},
              'formal_release_status': 'not_evaluated', 'reviewed_files': []}

    def run_check(check_id, source, paths, callback, *, passed=True):
        try:
            result = callback()
        except INPUT_ERRORS as exc:
            result = {'passed': False, 'errors': [f'{type(exc).__name__}: {exc}']}
        checks[check_id] = result
        if passed is not None:
            details = result.get('errors', [])
            if not details and passed and result.get('passed') is not True:
                details = ['Check failed.']
            blockers.extend(_finding(check_id, source, paths, detail) for detail in details)
        return result

    abstract_version = manifest.get('abstract_min_schema_version', 3) if isinstance(manifest, dict) else None
    if (not isinstance(manifest, dict) or type(manifest.get('schema_version')) is not int
            or manifest['schema_version'] != 5 or type(abstract_version) is not int or abstract_version != 3):
        blockers.append(_finding('manifest', 'base:templates/delivery-gates.json',
                                 [str(Path(base_root) / 'templates/delivery-gates.json')],
                                 'Use the base v5 manifest with abstract schema version 3.'))
        return report

    base = run_check('base_integrity', 'patch:base_bridge.verify_base', [str(base_root)],
                     lambda: verify_base(base_root))
    if not base['passed']:
        return report
    profile_path = PATCH_ROOT / 'profiles/shuwei-2026-autumn.json'
    overlay_path = PATCH_ROOT / 'workflows/shuwei-overlay.md'

    def verify_run_binding():
        if json.loads(profile_path.read_text(encoding='utf-8-sig')) != profile:
            raise ValueError('Use the exact profile retained for this run.')
        state = check_run_binding(root, profile_path, overlay_path, base_root)
        if state.get('stage') != 'audit':
            raise ValueError('The first draft can only be reviewed at the existing audit stage.')
        return {'passed': True, 'errors': [], 'observed_usage': state['budget']['observed_usage']}

    run_binding = run_check('run_binding', 'patch:base_bridge.check_run_binding',
                            ['state.json', str(profile_path), str(overlay_path)], verify_run_binding)
    if not run_binding['passed']:
        return report
    observed_usage = run_binding['observed_usage']

    try:
        gates = load_base_module(base_root, 'quality_gates')
        control = load_base_module(base_root, 'run_control')
        deps = load_base_module(base_root, 'delivery_audit_dependencies')
        revision_gate = load_base_module(base_root, 'revision_review')
        runner = load_base_module(base_root, 'experiment_runner')
        from .shuwei_format import check_names, check_pdf
        paper = manifest['paper']
        paper_file = deps._path(root, paper)
        if not paper_file.is_file() or paper_file.is_relative_to(root / 'drafts'):
            raise ValueError('The reviewed paper must be an actual frozen PDF outside exploratory drafts.')
        files[paper] = gates.sha256(paper_file)

        def load(key):
            value = manifest[key]
            path = deps._path(root, value)
            files[value] = gates.sha256(path)
            return deps._load(path)

        docs = {key: load(key) for key in DOCUMENT_KEYS}
        studies = manifest['comparison_studies']
        if type(studies) is not list:
            raise ValueError('comparison_studies must be a list of run-relative paths.')
        docs['comparison_studies'] = []
        for path in studies:
            study_path = deps._path(root, path)
            files[path] = gates.sha256(study_path)
            docs['comparison_studies'].append(deps._load(study_path))
    except INPUT_ERRORS as exc:
        blockers.append(_finding('manifest', 'base:templates/delivery-gates.json',
                                 [value for value in manifest.values() if isinstance(value, str)],
                                 str(exc)))
        return report

    spec = docs['official_format']
    layout = docs['layout_quality']
    ledger = docs['claim_ledger']
    audit_path = manifest['self_audit']
    format_paths = [paper, manifest['official_format'], manifest['layout_quality']]
    if (spec.get('paper') != paper or spec.get('layout_quality', manifest['layout_quality']) != manifest['layout_quality']):
        blockers.append(_finding('format_identity', 'patch:shuwei_format', format_paths,
                                 'Format review must reference the same PDF and layout review as the manifest.'))
    fmt = run_check('shuwei_format', 'patch:shuwei_format.check_pdf', format_paths,
                    lambda: check_pdf(root, {**spec, 'layout_quality': manifest['layout_quality']}, profile, base_root=base_root),
                    passed=False)
    report['format_check'] = fmt
    bounds = fmt.get('body_bounds')
    if fmt.get('technical_passed') is not True or not bounds or fmt.get('pdf_sha256') != files[paper]:
        blockers.append(_finding('shuwei_format', 'patch:shuwei_format.check_pdf',
                                 format_paths, 'Current PDF and technical layout must pass with confirmed body bounds.'))

    abstract_policy = {'page': 1, 'markers': ['Summary']}
    writing = {'claims': manifest['claim_ledger'], **{key: manifest[key] for key in RESEARCH_KEYS}}
    run_check('writing', 'base:run_control.check_writing',
              [manifest[key] for key in ('claim_ledger', 'results', 'verification')],
              lambda: control.check_writing(root, dict(writing, verifications=docs['verification']['verifications'])))
    run_check('formal_research', 'base:quality_gates.check_formal_research',
              [paper, *[manifest[key] for key in RESEARCH_KEYS if key != 'comparison_studies'], *studies],
              lambda: gates.check_formal_research(root, manifest, ledger, paper=paper,
                                                   minimum_handoff_version=2, body_bounds=bounds))
    atomic = {
        'requirements': lambda: gates.check_requirements(root, docs['requirements']),
        'assumptions': lambda: gates.check_assumptions(docs['assumptions']),
        'solver': lambda: gates.check_solver_records(docs['solver']['records'], root),
        'innovation': lambda: gates.check_innovation_decision(root, docs['innovation']),
        'figure_argument': lambda: gates.check_figure_argument(root, docs['figure_argument']),
        'abstract_brief': lambda: gates.check_abstract_brief(root, docs['abstract_brief'], docs['requirements'],
                                                           ledger, paper, 3, abstract_policy=abstract_policy),
        'paper_numbers': lambda: gates.check_paper_numbers(root, paper, ledger, docs['results'],
                                                          abstract_policy=abstract_policy),
    }
    for key, checker in atomic.items():
        entry = manifest.get(key, paper)
        function = {'solver': 'solver_records', 'innovation': 'innovation_decision'}.get(key, key)
        run_check(key, f'base:quality_gates.check_{function}', [entry], checker)
    run_check('claim_coverage', 'patch:base v5 cross-references',
              [manifest[key] for key in ('requirements', 'claim_ledger', 'verification', 'results')],
              lambda: _claim_coverage(docs, bounds))
    execution = run_check('independent_execution', 'base:experiment_runner.validate_receipt',
                          [manifest['verification'], audit_path, 'state.json'],
                          lambda: _independent_execution(root, docs['verification'], docs['self_audit'],
                                                         observed_usage, deps, runner))
    docs['independent_execution_files'] = execution.get('files', [])
    run_check('layout_quality', 'base:layout_quality.check_layout_quality via patch:shuwei_format', format_paths,
              lambda: fmt.get('layout_measurement', {
                  'passed': False, 'errors': ['No current signed layout v3 measurement.'],
              }))
    for path, digest in fmt.get('non_prose_source_hashes', {}).items():
        files[path] = digest
    run_check('figure_dependencies', 'base:delivery_audit_dependencies.check_figure_dependencies',
              [paper, manifest['figure_argument'], manifest['layout_quality']],
              lambda: deps.check_figure_dependencies(root, manifest, layout))
    run_check('revision_review', 'base:revision_review.check_revision_review', [paper, manifest['revision_review']],
              lambda: revision_gate.check_revision_review(root, docs['revision_review'], ledger, paper))
    run_check('provenance', 'base:quality_gates.snapshot_provenance', [manifest['provenance']],
              lambda: _provenance(root, docs['provenance'], docs['requirements'], base, deps))
    run_check('support_archive', 'patch:shuwei_format.check_names + frozen source bytes',
              [manifest['official_format'], audit_path],
              lambda: _support_package(root, docs, deps, check_names, paper), passed=False)
    base_audit = run_check(
        'self_audit', 'base:delivery_audit_dependencies.check_release_audit', [audit_path, manifest['provenance']],
        lambda: deps.check_release_audit(root, manifest, docs['self_audit'], docs['provenance'], docs),
        passed=None)
    _complete_review(root, manifest, profile, docs, base_audit, fmt, files, observed_usage, deps, control,
                     run_check, blockers, pending)
    report.update(ready_for_team_review=not blockers, administrative_pending=list(pending.values()),
                  formal_release_status='pending' if pending else 'not_evaluated')
    if not blockers:
        frozen = [{'path': path, 'sha256': digest} for path, digest in sorted(files.items())]

        def confirm_freeze():
            for item in frozen:
                # Successful runner logs may be empty and still have reviewed bytes.
                path = deps._path(root, item['path'])
                if not path.is_file() or deps.sha256(path) != item['sha256']:
                    raise ValueError(f"Evidence changed during review: {item['path']}")
            return {'passed': True, 'errors': []}

        if run_check('reviewed_files', 'base:delivery_audit_dependencies._bound', list(files),
                     confirm_freeze)['passed']:
            report['reviewed_files'] = frozen
        else:
            report['ready_for_team_review'] = False
    return report


def _file_bindings(document):
    """Collect actual file bindings visible in the evidence documents."""
    if isinstance(document, dict):
        if _text(document.get('path')) and _text(document.get('sha256')):
            yield document
        for item in document.values():
            yield from _file_bindings(item)
    elif isinstance(document, list):
        for item in document:
            yield from _file_bindings(item)


def _complete_review(root, manifest, profile, docs, base_audit, fmt, files, observed_usage, deps, control,
                     run_check, blockers, pending):
    audit_path = manifest['self_audit']
    source_index = PATCH_ROOT / 'requirements/sources/index.json'
    try:
        sources = json.loads(source_index.read_text(encoding='utf-8-sig'))['sources']
        audit = docs['self_audit']
        scope_blockers, scope_pending = _audit_scope(audit, base_audit, profile, sources, audit_path)
        blockers.extend(scope_blockers)
        pending.update(scope_pending)
        rules = {rule['id']: rule for rule in profile['rules']}
        for item in fmt.get('pending_checks', []):
            rule = rules.get(item['id'], {})
            if (item['scope'] != 'formal_release' or not _rule_pending(rule, profile)
                    or rule.get('source_id') != item.get('source_id') or rule.get('locator') != item.get('locator')):
                blockers.append(_finding(item['id'], 'patch:shuwei_format.check_pdf',
                                         [manifest['layout_quality']], item['reason']))
        for rule in rules.values():
            if rule.get('status') != 'pending' and rule.get('id') != 'team_signature_required':
                continue
            if not _rule_pending(rule, profile):
                blockers.append(_finding(rule['id'], 'patch:competition profile', [str(source_index)],
                                         'Unresolved rule lacks an approved draft scope and source.'))
                continue
            evidence = source_index.parent / sources[rule['source_id']]['filename']
            pending.setdefault(rule['id'], _finding(
                rule['id'], f"{rule['source_id']} {rule['locator']}", [str(evidence)],
                'Signed team commitment is pending.' if rule['id'] == 'team_signature_required'
                else profile['unresolved'][rule['id']]))

        ref = docs['provenance']['self_audit_skill_snapshot_lock']
        packet_ref = {'path': ref['packet_path'], 'sha256': ref['packet_sha256']}
        packet = deps._load(deps._bound(root, packet_ref))
        readiness = packet['formal_context']
        ready = deps._load(deps._bound(root, readiness))
        run_check('audit_ready', 'base:run_control.check_audit_ready', [readiness['path'], ready['precheck']['path']],
                  lambda: control.check_audit_ready(root, ready))
        revision = docs['revision_review']
        layout_review = docs['layout_quality']['review']
        if layout_review['reviewer'].strip() in {docs['abstract_brief']['author'].strip(),
                                                  revision['review']['author'].strip()}:
            blockers.append(_finding('layout_reviewer', 'patch:independent draft review',
                                     [manifest['layout_quality'], manifest['revision_review']],
                                     'The paper author cannot act as the independent layout reviewer.'))
        bounds = fmt.get('body_bounds')
        if bounds and any(not bounds[0] <= page < bounds[1] for page in revision['body_pages']):
            blockers.append(_finding('revision_bounds', 'patch:body boundary binding',
                                     [manifest['revision_review'], manifest['official_format']],
                                     'Revision review claims an out-of-body page as body evidence.'))
        if not blockers:
            precheck = deps._load(deps._bound(root, ready['precheck']))
            lock_ref = {'path': ref['lock_path'], 'sha256': ref['lock_sha256']}
            lock = deps._load(deps._bound(root, lock_ref))
            snapshot = audit['requirement_inventory']['snapshot_root']
            members = [{'path': f'{snapshot}/{name}', 'sha256': digest}
                       for name, digest in lock['files'].items()]
            solver_files = [{'path': path, 'sha256': digest} for row in docs['solver']['records']
                            for key in ('input_hashes', 'code_hashes') for path, digest in row[key].items()]
            known_bindings = [packet_ref, readiness, lock_ref, *members, *solver_files, *observed_usage]
            for item in [*known_bindings, *_file_bindings([docs, ready, precheck])]:
                if item['path'] in files and files[item['path']] != item['sha256']:
                    raise ValueError(f"Evidence changed during review: {item['path']}")
                files[item['path']] = item['sha256']
    except INPUT_ERRORS as exc:
        blockers.append(_finding('audit_bindings', 'base:delivery_audit_dependencies',
                                 [audit_path, manifest['provenance']], f'{type(exc).__name__}: {exc}'))

