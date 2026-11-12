"""Validate the run's frozen audit, generated reports and visual dependencies."""
import json
from pathlib import Path, PurePosixPath
import unicodedata
from zipfile import BadZipFile, ZipFile

if __package__:
    from .layout_quality import review_digest
    from .palette_contract import check_figure_palette, palette_table_digest
    from .quality_gates import gate_boundary, sha256, within
    from .reference_policy import effective_policy, exemplar_guide
    from .run_control import check_audit_ready
    from .self_audit import FORMATS, check_audit
    from .self_audit_report import (REPORT_NAMES, RETAINED_SOURCE_NAMES, WRITING_DIMENSIONS,
                                    _docx_parts, _html_document, _sections, content_digest, render_audit)
else:
    from layout_quality import review_digest
    from palette_contract import check_figure_palette, palette_table_digest
    from quality_gates import gate_boundary, sha256, within
    from reference_policy import effective_policy, exemplar_guide
    from run_control import check_audit_ready
    from self_audit import FORMATS, check_audit
    from self_audit_report import (REPORT_NAMES, RETAINED_SOURCE_NAMES, WRITING_DIMENSIONS,
                                   _docx_parts, _html_document, _sections, content_digest, render_audit)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _path(root, value):
    """Use canonical run-relative paths for all persisted dependency roles."""
    if not _text(value) or '\\' in value or '#' in value or ':' in value:
        raise ValueError(f"canonical run-relative path required: {value!r}")
    relative = PurePosixPath(value)
    if relative.is_absolute() or '..' in relative.parts or relative.as_posix() != value or value == '.':
        raise ValueError(f"canonical run-relative path required: {value!r}")
    try:
        path = within(root, value)
    except RuntimeError as exc:
        raise ValueError(f"unresolvable run-relative path: {value!r}") from exc
    if path.relative_to(root).as_posix() != value:
        raise ValueError(f"canonical run-relative path required: {value!r}")
    return path


def _load(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: JSON object required")
    return data


def _bound(root, record):
    path = _path(root, record['path'])
    if not path.exists():
        raise FileNotFoundError(f"missing file: {record['path']}")
    if not path.is_file() or not path.stat().st_size or sha256(path) != record['sha256']:
        raise ValueError(f"invalid, empty or stale file: {record['path']}")
    return path


def _runtime_context(root, bundle, provenance, audit):
    ref = provenance['self_audit_skill_snapshot_lock']
    try:
        packet_path = _bound(root, {'path': ref['packet_path'], 'sha256': ref['packet_sha256']})
    except ValueError as exc:
        raise ValueError(f"auditor packet hash or path invalid: {exc}") from exc
    lock_path = _bound(root, {'path': ref['lock_path'], 'sha256': ref['lock_sha256']})
    packet = _load(packet_path)
    if packet.get('role') != 'auditor' or packet.get('task_phase') != 'formal':
        raise ValueError("packet must identify the formal auditor role")
    context = packet['formal_context']
    if not isinstance(context, dict) or context.get('kind') != 'audit_ready':
        raise ValueError("auditor packet must bind an audit_ready manifest")
    readiness = _load(_bound(root, context))
    if readiness.get('paper', {}).get('path') != bundle['paper']:
        raise ValueError("auditor packet precheck paper differs from delivery")
    ready = check_audit_ready(root, readiness)
    if not ready['passed']:
        raise ValueError("auditor packet precheck invalid: " + '; '.join(ready['errors']))
    skills = [row for row in packet['skills'] if row['id'] == 'shumo-ai-zicha']
    if len(skills) != 1 or skills[0].get('lock_sha256') != ref['lock_sha256']:
        raise ValueError("auditor packet skill lock hash mismatch")
    inventory = audit['requirement_inventory']
    skill_path = Path(skills[0]['path'])
    snapshot = _path(root, inventory['snapshot_root'])
    if not skill_path.is_absolute() or skill_path.resolve() != _path(root, inventory['snapshot_root'] + '/SKILL.md'):
        raise ValueError("auditor packet skill snapshot path mismatch")
    if not snapshot.is_dir() or _path(root, inventory['lock_path']) != lock_path:
        raise ValueError("audited snapshot lock path differs from run provenance")
    output = Path(packet['output'])
    if not output.is_absolute() or not output.is_dir() or root not in output.resolve().parents:
        raise ValueError("auditor packet output must identify a task directory in the run")
    policy = effective_policy(provenance.get('reference_policy'), root)
    recorded = packet['reference_policy']
    if recorded not in ('standard', 'official_and_methods'):
        raise ValueError("unknown auditor packet reference policy")
    if policy == 'official_and_methods' and recorded != policy:
        raise ValueError("auditor packet reference policy violates the run policy")
    inputs = [Path(path) for path in packet['inputs']]
    if any(not path.is_absolute() or not path.resolve().is_relative_to(root) for path in inputs):
        raise ValueError("auditor packet inputs must be absolute paths in the run")
    return ref['lock_sha256'], packet


def render_release_audit(root, bundle, output_dir):
    """Generate the declared report formats with the release checker's packet context."""
    root = Path(root).resolve()
    audit = _load(_path(root, bundle['self_audit']))
    if audit.get('mode') != 'full':
        raise ValueError("release report generation requires a full audit")
    provenance = _load(_path(root, bundle['provenance']))
    expected, _ = _runtime_context(root, bundle, provenance, audit)
    formats = audit.get('required_formats', sorted(FORMATS))
    if not formats or len(formats) != len(set(formats)) or not set(formats) <= FORMATS:
        raise ValueError("release report formats must be nonempty and distinct")
    directory = _path(root, output_dir)
    names = [REPORT_NAMES[format_name] for format_name in formats]
    names += [name for format_name, (source_format, name) in RETAINED_SOURCE_NAMES.items()
              if format_name in formats and source_format not in formats]
    expected_paths = {directory / name for name in names}
    outputs = audit['review']['outputs']
    declared_paths = [_path(root, path) for path in outputs['reports']]
    if (set(declared_paths) != expected_paths or len(declared_paths) != len(expected_paths) or
            outputs['ledger'] != bundle['self_audit'] or outputs['manifest'] != bundle['final_manifest']):
        raise ValueError("release report destinations must match the declared audit output roles")
    return render_audit(root, audit, output_dir, formats, expected_skill_lock_sha256=expected)


def _reference(ref, frozen):
    return _text(ref) and ref.split('#', 1)[0] in frozen


def _evidence_list(value, frozen):
    return isinstance(value, list) and bool(value) and all(_reference(ref, frozen) for ref in value)


def _known_exemplar(path):
    parts = PurePosixPath(path.replace('\\', '/')).parts
    return any(exemplar_guide('/'.join(parts[n:])) for n in range(len(parts)))


def _check_review_detail(review, frozen, errors, pending):
    writing = {}
    rows = review.get('writing_dimensions')
    for row in rows if isinstance(rows, list) else []:
        dimension = row['dimension']
        if dimension not in WRITING_DIMENSIONS or dimension in writing:
            errors.append(f"writing_dimensions: unknown or duplicate dimension {dimension!r}")
        writing[dimension] = row
    for dimension in WRITING_DIMENSIONS:
        row = writing.get(dimension, {})
        if (row.get('status') not in ('pass', 'not_applicable') or not _text(row.get('reason')) or
                not _evidence_list(row.get('evidence'), frozen)):
            pending.append(f"writing_dimensions/{dimension}: completed review with frozen evidence required")
    coverage = review.get('run_coverage')
    if not isinstance(coverage, dict):
        coverage = {}
    for key in ('methods', 'runs'):
        rows = review.get(key)
        if not isinstance(rows, list):
            pending.append(f"{key}: review coverage not recorded")
        elif not rows:
            if not (key == 'runs' and coverage.get('status') == 'not_applicable'
                    and _text(coverage.get('reason')) and _reference(coverage.get('evidence'), frozen)):
                pending.append(f"{key}: review coverage not evidenced")
        elif any(not _text(row.get('description')) or not _evidence_list(row.get('evidence'), frozen) for row in rows):
            errors.append(f"{key}: descriptions and frozen review evidence required")
        elif key == 'runs' and coverage.get('status') == 'not_applicable':
            errors.append("runs: recorded executions conflict with a manual-only review")


def _check_materials(root, bundle, source_data, provenance, audit, packet, frozen, errors, pending):
    problem = source_data['requirements']['source']
    packet_inputs = {Path(path).resolve() for path in packet['inputs']}
    solver_records = source_data['solver']['records']
    verification = source_data['verification']['verifications']
    results = source_data['results']['results']
    material = {
        'paper': [{'path': bundle['paper']}],
        'problem': [problem],
        'attachments': [item for item in provenance['question_inputs'] if item['path'] != problem['path']],
        'code': ([{'path': path, 'sha256': digest} for row in solver_records
                  for path, digest in row['code_hashes'].items()] +
                 [item for row in verification for item in row.get('evidence', {}).get('code_files', [])]),
        'results': [item for row in results for item in row.get('outputs', [])] or [{'path': bundle['results']}],
    }
    for kind, items in material.items():
        names = {item['path'] for item in items}
        for item in items:
            path = _path(root, item['path'])
            if not path.is_file() or not path.stat().st_size or path not in packet_inputs:
                errors.append(f"{kind}: actual delivery material missing from auditor packet: {item['path']}")
            row = frozen.get(item['path'])
            if row is None or ('sha256' in item and item['sha256'] != row['sha256']):
                pending.append(f"{kind}: actual delivery material absent or stale in frozen review: {item['path']}")
        for key in ('inputs', 'coverage'):
            row = next((row for row in audit[key] if row['kind'] == kind), {})
            ref = row.get('evidence')
            if names and (row.get('status') != 'reviewed' or not _reference(ref, frozen)
                          or ref.split('#', 1)[0] not in names):
                pending.append(f"{key}/{kind}: evidence must identify actual delivery material")
            elif not names and row.get('status') == 'reviewed' and _reference(ref, frozen):
                if _path(root, ref.split('#', 1)[0]) not in packet_inputs:
                    pending.append(f"{key}/{kind}: reviewed material must be supplied to the auditor packet")


@gate_boundary
def check_release_audit(root, bundle, audit, provenance, source_data):
    """Apply release-only conditions to the actual full audit."""
    root = Path(root).resolve()
    expected, packet, context_error, context_pending = None, None, None, None
    try:
        expected, packet = _runtime_context(root, bundle, provenance, audit)
    except (KeyError, FileNotFoundError) as exc:
        context_pending = f"auditor packet or external skill lock binding missing: {exc}"
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError) as exc:
        context_error = f"auditor packet and external skill lock: {exc}"
    result = check_audit(root, audit, final=True, expected_skill_lock_sha256=expected)
    result['runtime_skill_lock_sha256'] = expected
    errors, pending = result['errors'], result['pending_checks']
    if context_error:
        errors.append(context_error)
    if context_pending:
        pending.append(context_pending)
    # The base checker reports malformed or absent review data before these
    # release checks consume it.
    if errors or packet is None or not isinstance(audit.get('review'), dict):
        result['passed'] = False
        return result
    review = audit['review']
    frozen = {}
    for row in review['files']:
        path = _path(root, row['path'])
        if path in frozen:
            errors.append(f"duplicate frozen review path: {row['path']}")
        frozen[path] = row
    frozen = {row['path']: row for row in frozen.values()}
    if packet['reference_policy'] == 'official_and_methods':
        allowed = {'run_material', 'official_problem', 'official_data', 'official_rules',
                   'general_method', 'official_tool_documentation'}
        for path, row in frozen.items():
            if row.get('source_kind') not in allowed or _known_exemplar(path):
                errors.append(f"reference policy: unapproved reviewed source {path}")
        for path in (*packet['inputs'], *packet.get('reference_guides', [])):
            if _known_exemplar(path):
                errors.append(f"reference policy: exemplar supplied in auditor packet {path}")
    _check_materials(root, bundle, source_data, provenance, audit, packet, frozen, errors, pending)
    _check_review_detail(review, frozen, errors, pending)
    for finding in audit['findings']:
        if finding.get('priority') == 'P1' and finding.get('status') == 'pass':
            closure = finding.get('closure_review', {})
            if (finding.get('closure_kind') not in ('fixed', 'claim_downgraded') or
                    closure.get('status') != 'completed' or not _text(closure.get('reviewer')) or
                    not _reference(closure.get('evidence'), frozen)):
                result['release_blockers'].append(f"{finding['id']}: P1 closure needs a reviewed fix or claim downgrade")
    required = audit.get('required_formats', sorted(FORMATS))
    if not required or len(required) != len(set(required)):
        errors.append("required report formats must be nonempty and distinct")
    elif set(required) != FORMATS and not _reference(audit['format_override'].get('source'), frozen):
        pending.append("format override requires a frozen user instruction")
    result['passed'] = result['passed'] and not (errors or pending or result['release_blockers'])
    return result


@gate_boundary
def check_figure_dependencies(root, bundle, layout):
    """Bind palette and configuration bytes to the existing final PDF visual review."""
    root = Path(root).resolve()
    deps = layout['figure_dependencies']
    config = _bound(root, deps['configuration'])
    if config != _path(root, bundle['figure_argument']):
        raise ValueError("final PDF review must bind the delivered figure configuration")
    if _bound(root, layout['pdf']) != _path(root, bundle['paper']):
        raise ValueError("visual review PDF differs from delivered paper")
    review = layout['review']
    if (review.get('status') != 'passed' or review.get('pdf_sha256') != layout['pdf']['sha256']
            or review.get('content_sha256') != review_digest(layout)):
        raise ValueError("stale or incomplete final PDF visual review")
    plan = _load(config)
    figures, palette = plan['figures'], deps['palette']
    if not isinstance(figures, list) or any(not isinstance(figure, dict) for figure in figures):
        raise ValueError("figure configuration requires an explicit figures list")
    if not figures:
        if palette is not None:
            raise ValueError("empty figure configuration must explicitly record null palette")
        return {'passed': True, 'errors': [], 'accessibility_certified': False}
    palette_data = _load(_bound(root, palette))
    errors = check_figure_palette(plan, palette_data)['errors']
    if not errors:
        for row in figures:
            _bound(root, row['source_data'])
            if not _text(row.get('units')):
                errors.append(f"{row['id']}: explicit figure units required")
            if row.get('palette_sha256') != palette['sha256']:
                errors.append(f"{row['id']}: stale figure palette source hash")
            if row.get('palette_table_sha256') != palette_table_digest(palette_data, row['encoding_kind'], row['palette_id']):
                errors.append(f"{row['id']}: stale figure RGB table hash")
    return {'passed': not errors, 'errors': errors, 'accessibility_certified': False}


def _report_file(path, format_name, digest, expected, sections):
    suffix = format_name if format_name in ('html', 'docx') else 'pdf'
    if path.suffix.lower() != '.' + suffix:
        raise ValueError(f"{path.name}: report file does not have the declared {format_name} extension")
    if format_name == 'docx':
        try:
            contents = _docx_parts(sections)
            with ZipFile(path) as docx:
                names = docx.namelist()
                actual = {name: docx.read(name).decode('utf-8') for name in contents}
                text = actual['word/document.xml']
        except (BadZipFile, KeyError, UnicodeError) as exc:
            raise ValueError(f"{path.name}: invalid DOCX report") from exc
    elif format_name == 'html':
        text = path.read_text(encoding='utf-8-sig')
        if not text.lstrip().lower().startswith('<!doctype html>'):
            raise ValueError(f"{path.name}: invalid HTML report")
    else:
        import fitz
        def normalized(value):
            return ''.join(unicodedata.normalize('NFKC', value).split())
        try:
            with fitz.open(path) as pdf:
                if not pdf.is_pdf or pdf.needs_pass or pdf.page_count == 0:
                    raise ValueError(f"{path.name}: report PDF must be readable and nonempty")
                text = normalized(''.join(page.get_text() for page in pdf))
        except RuntimeError as exc:
            raise ValueError(f"{path.name}: invalid report PDF") from exc
        if digest not in text or expected not in text:
            raise ValueError(f"{path.name}: PDF audit content or external skill lock binding absent or stale")
        expected_text = normalized('自查报告' + ''.join(title + ''.join(lines) for title, lines in sections))
        if text != expected_text:
            raise ValueError(f"{path.name}: PDF report content differs from the rendered ledger sections")
        return
    if f"审查内容 SHA-256：{digest}" not in text or f"调用方提供的技能锁 SHA-256：{expected}" not in text:
        raise ValueError(f"{path.name}: report content or external skill lock binding absent or stale")
    if format_name == 'docx':
        matches = len(names) == len(contents) and set(names) == set(contents) and actual == contents
    else:
        matches = text == _html_document(sections)
    if not matches:
        raise ValueError(f"{path.name}: report content differs from the rendered ledger sections")


@gate_boundary
def check_final_manifest(root, bundle, audit, layout, *, expected_skill_lock_sha256):
    """Check the actual final manifest against the ledger and its output graph."""
    root = Path(root).resolve()
    if not expected_skill_lock_sha256:
        raise ValueError("manifest requires the independently bound auditor packet skill lock")
    outputs = audit['review']['outputs']
    manifest_path = _path(root, bundle['final_manifest'])
    ledger_path = _path(root, bundle['self_audit'])
    if (_path(root, outputs['manifest']) != manifest_path or _path(root, outputs['ledger']) != ledger_path):
        raise ValueError("manifest and ledger must match audit review output roles")
    if _load(ledger_path) != audit:
        raise ValueError("manifest must bind the actual final audit ledger")
    digest = content_digest(audit)
    sections = _sections(root, audit, expected_skill_lock_sha256=expected_skill_lock_sha256)
    roles = {bundle[key]: role for key, role in (
        ('self_audit', 'ledger'), ('paper', 'paper'), ('provenance', 'provenance'),
        ('figure_argument', 'figure_config'), ('layout_quality', 'visual_review'))}
    if len(roles) != 5:
        raise ValueError("manifest dependencies must have distinct paths")
    palette = layout['figure_dependencies']['palette']
    if palette is not None:
        if palette['path'] in roles:
            raise ValueError("palette path conflicts with another manifest role")
        roles[palette['path']] = 'palette'
    reports = {}
    required = audit.get('required_formats', sorted(FORMATS))
    if not required or len(required) != len(set(required)) or not set(required) <= FORMATS:
        raise ValueError("manifest requires nonempty distinct final report formats")
    for report in audit['artifacts']:
        format_name = report['format']
        path = _bound(root, report)
        if format_name not in required or format_name in reports or report['path'] in roles:
            raise ValueError("manifest needs one distinct output per requested report format")
        if report['derived_from'] != digest or report['validation_skill_lock_sha256'] != expected_skill_lock_sha256:
            raise ValueError(f"{path.name}: stale derived_from or auditor packet skill lock digest")
        if format_name in ('docx', 'html'):
            _report_file(path, format_name, digest, expected_skill_lock_sha256, sections)
        roles[report['path']] = 'report'
        reports[format_name] = report
    if set(reports) != set(required):
        raise ValueError("manifest requires every requested report")
    for format_name, source_format, tool in (('word_pdf', 'docx', 'Microsoft Word '),
                                               ('html_pdf', 'html', 'Microsoft Edge')):
        if format_name not in reports:
            continue
        report = reports[format_name]
        if report['source_format'] != source_format or not _text(report.get('tool')) or not report['tool'].startswith(tool):
            raise ValueError(f"{format_name}: actual source format and converter tool required")
        source_name = report['source_path']
        source = _bound(root, {'path': source_name, 'sha256': report['source_sha256']})
        if source_format in reports:
            if source_name != reports[source_format]['path']:
                raise ValueError(f"{format_name}: source must match the delivered {source_format} report")
        else:
            if source_name in roles:
                raise ValueError(f"{format_name}: retained source conflicts with another manifest role")
            roles[source_name] = 'report_source'
            _report_file(source, source_format, digest, expected_skill_lock_sha256, sections)
        _report_file(_path(root, report['path']), format_name, digest, expected_skill_lock_sha256, sections)
    declared_reports = [_path(root, path) for path in outputs['reports']]
    report_paths = {_path(root, path) for path, role in roles.items() if role in ('report', 'report_source')}
    if set(declared_reports) != report_paths or len(declared_reports) != len(report_paths):
        raise ValueError("review.outputs.reports must identify every report and retained source exactly once")
    frozen = {_path(root, row['path']) for row in audit['review']['files']}
    if frozen.intersection({ledger_path, manifest_path, *report_paths}):
        raise ValueError("reviewed files cannot contain final manifest, ledger or report outputs")
    expected_roles = {_path(root, path): role for path, role in roles.items()}
    if len(expected_roles) != len(roles) or manifest_path in expected_roles:
        raise ValueError("manifest output cannot be a dependency of itself")
    manifest = _load(manifest_path)
    if type(manifest.get('schema_version')) is not int or manifest['schema_version'] != 1:
        raise ValueError("final manifest schema_version must be 1")
    found = {}
    for row in manifest['files']:
        path = _path(root, row['path'])
        if path == manifest_path or path in found:
            raise ValueError("manifest dependency cycle or duplicate path")
        _bound(root, row)
        found[path] = row['role']
    if found != expected_roles:
        raise ValueError("manifest role/path inventory does not match the actual outputs and dependencies")
    return {'passed': True, 'errors': [], 'conversion_execution_certified': False}
