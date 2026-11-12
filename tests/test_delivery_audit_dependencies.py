import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tools import layout_quality, mm, palette_contract, quality_gates, self_audit_report
from tools.self_audit import IDS
from tools.delivery_audit_dependencies import render_release_audit
from test_delivery_v4 import build_valid_bundle
from test_source_bound_format import install_format


REPO = Path(__file__).resolve().parents[1]
DIMENSIONS = ('词汇', '句式', '段落', '逻辑', '作者判断', '数据表述', '图表', '结构', '引用', '整体')


def write_json(root, path, data):
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')


def read_json(root, path):
    return json.loads((root / path).read_text(encoding='utf-8'))


def binding(root, path, **fields):
    return {'path': path, 'sha256': hashlib.sha256((root / path).read_bytes()).hexdigest(), **fields}


def make_snapshot(root):
    names = ['SKILL.md', 'references/default-requirements.md', 'references/audit-checklist.md',
             'references/model-and-reproducibility.md', 'references/writing-review.md', 'references/report-contract.md',
             'references/inventory-tool.md', 'references/official-rules-2026.md', 'references/distillation-notes.md',
             'references/source-manifest.json', 'scripts/manuscript_inventory.py']
    for name in names:
        path = root / 'skill' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('Synthetic generic fixture.\n', encoding='utf-8')
    line = '| Domain | Describe the domain | Inspect the paper |'
    (root / 'skill' / names[1]).write_text(
        '| 项目 | 默认要求 | 检查口径及例外 |\n|---|---|---|\n' + line + '\n\n', encoding='utf-8')
    write_json(root, 'lock.json', {'schema_version': 1, 'files': {
        name: binding(root, f'skill/{name}')['sha256'] for name in names}})
    row_hash = hashlib.sha256(line.encode('utf-8')).hexdigest()
    write_json(root, 'inventory.json', {'schema_version': 1, 'lock_sha256': binding(root, 'lock.json')['sha256'],
        'entries': [{'row_sha256': row_hash, 'requirement_id': 'default-domain', 'applicability': 'applicable',
                     'reason': 'The restricted domain is reported.', 'evidence': 'paper.pdf#page=3'}]})
    return {'requirement_id': 'default-domain', 'content': 'Describe the domain', 'measure': 'Inspect the paper',
            'default_row_sha256': row_hash, 'basis': 'skill_default', 'source': 'Locked default table',
            'scope': 'paper', 'confirmation': 'confirmed', 'result': 'pass', 'overrides': []}


def seal_manifest(root, bundle, audit):
    outputs = audit['review']['outputs']
    layout = read_json(root, bundle['layout_quality'])
    palette = layout['figure_dependencies']['palette']
    reports = {row['path'] for row in audit['artifacts']}
    sources = {row['source_path'] for row in audit['artifacts'] if 'source_path' in row} - reports
    files = [
        binding(root, bundle[key], role=role) for key, role in (
            ('self_audit', 'ledger'), ('paper', 'paper'), ('provenance', 'provenance'),
            ('figure_argument', 'figure_config'), ('layout_quality', 'visual_review'))
    ]
    files += [binding(root, path, role='report') for path in sorted(reports)]
    files += [binding(root, path, role='report_source') for path in sorted(sources)]
    if palette:
        files.append(binding(root, palette['path'], role='palette'))
    write_json(root, outputs['manifest'], {'schema_version': 1, 'files': files})


def install_audit_dependencies(root, bundle, *, figures=True, material=None, extra_sources=None, figure_rows=None):
    bundle['final_manifest'] = 'final.json'
    audit = read_json(root, bundle['self_audit'])
    audit['requirements'].append(make_snapshot(root))
    (root / 'sample-data.txt').write_text('1 2\n', encoding='utf-8')
    (root / 'user-report-formats.txt').write_text('Deliver the DOCX and HTML audit reports for this fixture.', encoding='utf-8')
    (root / 'manual-audit.txt').write_text(
        'Synthetic review record. Compare the table by hand. No audit program was run.', encoding='utf-8')
    (root / 'method.txt').write_text('A general note about bounded evaluation.', encoding='utf-8')
    if material is None:
        solver = read_json(root, bundle['solver'])
        solver['records'][0]['code_hashes'] = {'proof.txt': binding(root, 'proof.txt')['sha256']}
        write_json(root, bundle['solver'], solver)
        material = {'paper': [bundle['paper']], 'problem': ['question.txt'], 'attachments': ['sample-data.txt'],
                    'code': ['proof.txt'], 'results': ['result.csv']}
    layout = read_json(root, bundle['layout_quality'])
    if figures:
        palette = {'sequential': {'fixture': ['#112233', '#445566']}}
        write_json(root, 'palette.json', palette)
        palette_binding = binding(root, 'palette.json')
        table = palette_contract.build_palette(palette['sequential']['fixture'])
        table_digest = hashlib.sha256(b''.join(struct.pack('>d', n) for row in table for n in row)).hexdigest()
        figure_rows = figure_rows if figure_rows is not None else [{'id': 'F1', 'body_or_gallery': 'body', 'research_question': 'How does the field vary?',
                        'distinct_contribution': 'Shows limits', 'dimension': '2D', 'verification': 'Compared scale',
                        'source_data': binding(root, 'result.csv'), 'units': 's', 'palette_id': 'fixture',
                        'palette_sha256': palette_binding['sha256'], 'palette_table_sha256': table_digest,
                        'norm': 'linear', 'vmin': 0, 'vmax': 2, 'center': None, 'missing_encoding': 'hatched',
                        'encoding_kind': 'sequential'}]
        for row in figure_rows:
            row.update(palette_sha256=palette_binding['sha256'], palette_table_sha256=table_digest)
    else:
        palette_binding, figure_rows = None, []
    write_json(root, bundle['figure_argument'], {'figures': figure_rows})
    layout['figure_dependencies'] = {'configuration': binding(root, bundle['figure_argument']), 'palette': palette_binding}
    layout['review']['content_sha256'] = layout_quality.review_digest(layout)
    write_json(root, bundle['layout_quality'], layout)
    material_paths = list(dict.fromkeys(path for paths in material.values() for path in paths))
    paths = {path: 'run_material' for path in (*material_paths, 'inventory.json', 'manual-audit.txt',
             'user-report-formats.txt', bundle['figure_argument'], bundle['layout_quality'])}
    paths.update({path: 'official_problem' for path in material['problem']})
    paths.update({path: 'official_data' for path in material['attachments']})
    paths[read_json(root, bundle['official_format'])['rules_snapshot']['path']] = 'official_rules'
    paths['method.txt'] = 'general_method'
    paths.update(extra_sources or {})
    if palette_binding:
        paths['palette.json'] = 'run_material'
    state = read_json(root, 'state.json') if (root / 'state.json').is_file() else {}
    write_json(root, 'state.json', dict(state, reference_policy='official_and_methods'))
    audit.update(required_formats=['docx', 'html'], artifacts=[],
        format_override={'source': 'user-report-formats.txt', 'reason': 'The fixture user requested portable reports.'},
        requirement_inventory={'path': 'inventory.json', 'snapshot_root': 'skill', 'lock_path': 'lock.json',
                               'lock_sha256': binding(root, 'lock.json')['sha256']},
        checks=[{'id': ident, 'status': 'pass', 'evidence': ['manual-audit.txt'], 'reason': 'Synthetic record.'}
                for ident in sorted(IDS)],
        findings=[])
    for key in ('inputs', 'coverage'):
        audit[key] = [{'kind': kind, 'status': 'reviewed', 'reason': 'Reviewed fixture material.', 'evidence': entries[0]}
                      for kind, entries in material.items()]
    audit['review'] = {
        'files': [binding(root, path, source_kind=kind) for path, kind in paths.items()],
        'outputs': {'ledger': bundle['self_audit'], 'manifest': bundle['final_manifest'],
                    'reports': ['reports/audit.docx', 'reports/audit.html']},
        'human_review': {'status': 'completed', 'evidence': 'manual-audit.txt'},
        'writing_dimensions': [{'dimension': label, 'status': 'pass', 'evidence': ['paper.pdf#page=3'],
                                'reason': 'Compared text and scope.'} for label in DIMENSIONS],
        'methods': [{'description': 'Read the generic fixture and checked the material by hand.',
                     'evidence': ['manual-audit.txt', 'method.txt']}],
        'runs': [],
        'run_coverage': {'status': 'not_applicable', 'reason': 'Manual checks only.', 'evidence': 'manual-audit.txt'}}
    precheck = dict(audit, mode='precheck', required_formats=[])
    precheck.pop('requirement_inventory')
    precheck['requirements'] = [row for row in audit['requirements'] if row['basis'] != 'skill_default']
    precheck['review'] = {'files': audit['review']['files'],
        'outputs': {'ledger': 'audit-precheck.json', 'manifest': 'precheck-manifest.json',
                    'reports': ['precheck-notes.md']}}
    write_json(root, 'audit-precheck.json', precheck)
    write_json(root, 'audit-ready.json', {
        'paper': binding(root, bundle['paper']),
        'inputs': [binding(root, path) for path in paths if path != bundle['paper']],
        'precheck': binding(root, 'audit-precheck.json'),
    })
    packet = mm.packet(REPO, 'auditor', [], list(paths), 'auditor', run_root=root,
        local_skill_roots={'shumo-ai-zicha': {'root': str(root/'skill'), 'lock': str(root/'lock.json')}},
        audit_ready='audit-ready.json')
    write_json(root, 'auditor-packet.json', packet)
    provenance = quality_gates.snapshot_provenance(
        REPO, [root / path for path in material['problem'] + material['attachments']], root)
    provenance.update(reference_policy='official_and_methods',
        self_audit_skill_snapshot_lock={'packet_path': 'auditor-packet.json',
            'packet_sha256': binding(root, 'auditor-packet.json')['sha256'], 'lock_path': 'lock.json',
            'lock_sha256': binding(root, 'lock.json')['sha256']})
    write_json(root, bundle['provenance'], provenance)
    write_json(root, bundle['self_audit'], audit)
    generated = render_release_audit(root, bundle, 'reports')
    if generated['missing']:
        raise AssertionError(generated['missing'])
    audit['artifacts'] = generated['generated']
    write_json(root, bundle['self_audit'], audit)
    seal_manifest(root, bundle, audit)
    return audit


class DeliveryAuditDependenciesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = dict(build_valid_bundle(self.root), schema_version=5)
        install_format(self.root, self.bundle)
        self.audit = install_audit_dependencies(self.root, self.bundle)

    def check(self, name, passed, message=None):
        outcome = quality_gates.check_delivery_bundle(self.root, self.bundle)
        gate = outcome.get('gates', {}).get(name)
        self.assertIsNotNone(gate, outcome)
        self.assertIs(gate['passed'], passed, gate)
        if message:
            self.assertIn(message, str(gate))
        return outcome

    def write_audit(self):
        write_json(self.root, self.bundle['self_audit'], self.audit)

    def test_report_manifest_dag(self):
        self.check('self_audit', True)
        outcome = self.check('final_manifest', True)
        self.assertFalse(outcome['passed'])  # 6D owns full v5 release.
        self.check('figure_dependencies', True)
        digest = self_audit_report.content_digest(self.audit)
        self.assertEqual({item['derived_from'] for item in self.audit['artifacts']}, {digest})
        self.assertEqual({item['validation_skill_lock_sha256'] for item in self.audit['artifacts']},
                         {binding(self.root, 'lock.json')['sha256']})
        provenance = read_json(self.root, self.bundle['provenance'])
        self.assertEqual(provenance['skill_lock_sha256'], binding(REPO, 'registry/file-lock.json')['sha256'])
        self.assertNotEqual(provenance['skill_lock_sha256'], binding(self.root, 'lock.json')['sha256'])

    def test_reference_policy_applies_to_self_audit(self):
        method = next(row for row in self.audit['review']['files'] if row['path'] == 'method.txt')
        method['source_kind'] = 'competition_exemplar'
        self.write_audit()
        self.check('self_audit', False, 'reference policy')

    def test_reference_policy_rejects_known_exemplar_even_if_mislabeled(self):
        path = 'references/style-study/fixture.txt'
        (self.root / path).parent.mkdir(parents=True)
        (self.root / path).write_text('Synthetic negative case.', encoding='utf-8')
        self.audit['review']['files'].append(binding(self.root, path, source_kind='general_method'))
        self.write_audit()
        self.check('self_audit', False, 'reference policy')

    def test_packet_cannot_use_a_different_skill_path_with_same_digest(self):
        packet = read_json(self.root, 'auditor-packet.json')
        packet['skills'][0]['path'] = str(self.root / 'unrelated/SKILL.md')
        write_json(self.root, 'auditor-packet.json', packet)
        provenance = read_json(self.root, self.bundle['provenance'])
        provenance['self_audit_skill_snapshot_lock']['packet_sha256'] = binding(self.root, 'auditor-packet.json')['sha256']
        write_json(self.root, self.bundle['provenance'], provenance)
        self.check('self_audit', False, 'snapshot path')

    def test_stale_packet_hash_and_stale_snapshot_fail(self):
        packet = self.root / 'auditor-packet.json'
        original = packet.read_bytes()
        packet.write_bytes(original + b'\n')
        self.check('self_audit', False, 'packet hash')
        packet.write_bytes(original)
        (self.root / 'skill/SKILL.md').write_text('Altered snapshot.', encoding='utf-8')
        self.check('self_audit', False, 'missing or changed resource')

    def test_missing_runtime_packet_is_pending(self):
        (self.root / 'auditor-packet.json').unlink()
        outcome = self.check('self_audit', False)
        audit_result = outcome['gates']['self_audit']
        self.assertTrue(any('auditor packet' in note for note in audit_result['pending_checks']), audit_result)
        self.assertFalse(audit_result['errors'], audit_result)

    def test_delivery_blocks_open_p0(self):
        self.audit['findings'] = [{'id': 'P0-example', 'check_ids': ['A01'], 'location': 'p1', 'excerpt': 'Result',
            'basis': 'calculation', 'priority': 'P0', 'confidence': 'high', 'impact': 'claim', 'action': 'fix',
            'status': 'issue', 'closure_evidence': ''}]
        self.write_audit()
        self.check('self_audit', False, 'unresolved P0')

    def test_p1_close_requires_a_reviewed_real_disposition(self):
        finding = {'id': 'P1-example', 'check_ids': ['A01'], 'location': 'p1', 'excerpt': 'Result',
                   'basis': 'calculation', 'priority': 'P1', 'confidence': 'high', 'impact': 'claim',
                   'action': 'Limit the claim to the measured domain.', 'status': 'pass',
                   'closure_evidence': 'paper.pdf#page=3', 'closure_verified': True}
        self.audit['findings'] = [finding]
        self.write_audit()
        self.check('self_audit', False, 'P1 closure')
        finding.update(closure_kind='claim_downgraded', closure_review={'status': 'completed',
                       'reviewer': 'Fixture reviewer', 'evidence': 'manual-audit.txt'})
        self.write_audit()
        self.check('self_audit', True)

    def test_unexecuted_human_check_pending(self):
        self.audit['review']['human_review']['status'] = '未执行'
        self.write_audit()
        self.check('self_audit', False, 'human review not evidenced')

    def test_review_detail_refs_use_frozen_files_and_missing_stays_pending(self):
        self.audit['review']['writing_dimensions'].pop()
        self.audit['review']['methods'][0]['evidence'] = ['reports/audit.html']
        self.audit['review'].pop('run_coverage')
        self.write_audit()
        self.check('self_audit', False, 'writing_dimensions/整体')
        self.check('self_audit', False, 'methods')
        self.check('self_audit', False, 'runs')

    def test_actual_material_must_be_reviewed(self):
        self.audit['inputs'][0]['evidence'] = 'manual-audit.txt'
        self.write_audit()
        self.check('self_audit', False, 'inputs/paper')

    def test_report_declared_digest_cannot_follow_final_ledger_bytes(self):
        self.audit['artifacts'][0]['derived_from'] = binding(self.root, self.bundle['self_audit'])['sha256']
        self.write_audit()
        seal_manifest(self.root, self.bundle, self.audit)
        self.check('final_manifest', False, 'derived_from')

    def test_manifest_cannot_hash_itself_or_add_an_alias(self):
        manifest_path = self.bundle['final_manifest']
        manifest = read_json(self.root, manifest_path)
        manifest['files'].append(binding(self.root, manifest_path, role='report_source'))
        write_json(self.root, manifest_path, manifest)
        self.check('final_manifest', False)
        manifest['files'][-1] = binding(self.root, 'reports/../paper.pdf', role='report')
        write_json(self.root, manifest_path, manifest)
        self.check('final_manifest', False, 'canonical')

    def test_stale_report_bytes_fail(self):
        (self.root / 'reports/audit.html').write_text('<html>other content</html>', encoding='utf-8')
        self.check('final_manifest', False, 'stale')

    def test_unrelated_html_cannot_pass_with_refreshed_output_hashes(self):
        path = 'reports/audit.html'
        (self.root / path).write_text('<!doctype html><p>Unrelated report</p>', encoding='utf-8')
        report = next(row for row in self.audit['artifacts'] if row['format'] == 'html')
        report['sha256'] = binding(self.root, path)['sha256']
        self.write_audit()
        seal_manifest(self.root, self.bundle, self.audit)
        self.check('final_manifest', False, 'content or external skill lock binding')

    def test_html_rejects_changed_or_extra_content_with_original_digest_labels(self):
        path = 'reports/audit.html'
        target = self.root / path
        original = target.read_text(encoding='utf-8')
        self.assertIn('唯一问题数: 0', original)
        head, first_section, _ = original.split('<section>', 2)
        for changed in (original.replace('唯一问题数: 0', '唯一问题数: 999'),
                        original.replace('台账证据检查通过，最终交付另行复核。', '存在未关闭的 P0，禁止发布。'),
                        original.replace('</html>', '<p>存在 999 个未解决的 P0 问题。</p></html>'),
                        head + '<section>' + first_section + '</html>'):
            with self.subTest(size=len(changed)):
                target.write_text(changed, encoding='utf-8')
                report = next(row for row in self.audit['artifacts'] if row['format'] == 'html')
                report['sha256'] = binding(self.root, path)['sha256']
                self.write_audit()
                seal_manifest(self.root, self.bundle, self.audit)
                self.check('final_manifest', False, 'report content differs')

    def test_docx_rejects_changed_count_with_original_digest_labels(self):
        from zipfile import ZipFile

        path = 'reports/audit.docx'
        target = self.root / path
        with ZipFile(target) as document:
            entries = {name: document.read(name) for name in document.namelist()}
        xml = entries['word/document.xml'].decode('utf-8')
        self.assertIn('唯一问题数: 0', xml)
        entries['word/document.xml'] = xml.replace('唯一问题数: 0', '唯一问题数: 999').encode('utf-8')
        with ZipFile(target, 'w') as document:
            for name, contents in entries.items():
                document.writestr(name, contents)
        report = next(row for row in self.audit['artifacts'] if row['format'] == 'docx')
        report['sha256'] = binding(self.root, path)['sha256']
        self.write_audit()
        seal_manifest(self.root, self.bundle, self.audit)
        self.check('final_manifest', False, 'report content differs')

    def test_relabelled_paper_pdf_cannot_bind_forged_supporting_source(self):
        # Deliberately adversarial evidence. No converter runs in this test.
        path = 'reports/audit-html.pdf'
        (self.root / path).write_bytes((self.root / self.bundle['paper']).read_bytes())
        self.audit['required_formats'].append('html_pdf')
        self.audit['review']['outputs']['reports'].append(path)
        self.write_audit()
        digest = self_audit_report.content_digest(self.audit)
        forged = binding(self.root, path, format='html_pdf', derived_from=digest,
                         validation_skill_lock_sha256=binding(self.root, 'lock.json')['sha256'],
                         source_format='html', tool='Microsoft Edge (version unavailable)',
                         source_path='reports/audit.html', source_sha256='0' * 64)
        # Use reports legitimately generated for this ledger content so the
        # negative reaches the alleged PDF conversion source.
        portable = self_audit_report.render_audit(self.root, self.audit, 'reports', ['docx', 'html'],
            expected_skill_lock_sha256=binding(self.root, 'lock.json')['sha256'])
        self.assertFalse(portable['missing'], portable)
        self.audit['artifacts'] = portable['generated'] + [forged]
        self.write_audit()
        seal_manifest(self.root, self.bundle, self.audit)
        self.check('final_manifest', False, 'stale file: reports/audit.html')
        forged['source_sha256'] = binding(self.root, 'reports/audit.html')['sha256']
        self.write_audit()
        seal_manifest(self.root, self.bundle, self.audit)
        self.check('final_manifest', False, 'PDF audit content or external skill lock binding')

    def test_palette_change_stales_pdf(self):
        palette = read_json(self.root, 'palette.json')
        palette['sequential']['fixture'][0] = '#223344'
        write_json(self.root, 'palette.json', palette)
        self.check('figure_dependencies', False, 'stale')

    def test_valid_unit_or_limit_change_stales_pdf(self):
        path = self.bundle['figure_argument']
        before = read_json(self.root, path)
        for updates in ({'vmin': .1}, {'vmax': 3}, {'units': 'ms'}, {'norm': 'two_slope', 'center': 1}):
            with self.subTest(updates=updates):
                config = read_json(self.root, path)
                config['figures'][0].update(updates)
                write_json(self.root, path, config)
                self.check('figure_dependencies', False, 'stale')
                write_json(self.root, path, before)

    def test_palette_id_must_resolve_in_actual_namespace(self):
        path = self.bundle['figure_argument']
        config = read_json(self.root, path)
        config['figures'][0]['palette_id'] = 'absent'
        write_json(self.root, path, config)
        layout = read_json(self.root, self.bundle['layout_quality'])
        layout['figure_dependencies']['configuration'] = binding(self.root, path)
        layout['review']['content_sha256'] = layout_quality.review_digest(layout)
        write_json(self.root, self.bundle['layout_quality'], layout)
        self.check('figure_dependencies', False, 'not found')

    def test_empty_figure_inventory_must_be_explicit(self):
        path = self.bundle['figure_argument']
        layout = read_json(self.root, self.bundle['layout_quality'])
        for plan, passed in (({'figures': []}, True), ({}, False)):
            with self.subTest(plan=plan):
                write_json(self.root, path, plan)
                layout['figure_dependencies'] = {'configuration': binding(self.root, path), 'palette': None}
                layout['review']['content_sha256'] = layout_quality.review_digest(layout)
                write_json(self.root, self.bundle['layout_quality'], layout)
                self.check('figure_dependencies', passed)


class ReportPDFContentTests(unittest.TestCase):
    def test_pdf_text_requires_complete_content_even_when_labels_match(self):
        import fitz
        from tools.delivery_audit_dependencies import _report_file

        digest, lock = 'a' * 64, 'b' * 64
        summary = ['唯一问题数: 1', '审查内容 SHA-256：' + digest, '调用方提供的技能锁 SHA-256：' + lock]
        finding = 'F-1｜优先级 P2｜状态 通过 (pass)'
        sections = [('审查概况', summary), ('论文顺序的问题详情', [finding])]
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'report.pdf'
            for tail in (['论文顺序的问题详情', finding], [], ['论文顺序的问题详情', 'F-1｜状态 存在问题 (issue)']):
                # Exercise actual PDF text extraction independently of Office.
                with fitz.open() as document:
                    page = document.new_page(width=820, height=500)
                    for index, line in enumerate(['自查报告', '审查概况', *summary]):
                        page.insert_text((30, 30 + 24 * index), line, fontsize=9, fontname='china-s')
                    if tail:
                        page = document.new_page(width=820, height=500)
                        for index, line in enumerate(tail):
                            page.insert_text((30, 30 + 24 * index), line, fontsize=9, fontname='china-s')
                    document.save(target)
                if tail == ['论文顺序的问题详情', finding]:
                    _report_file(target, 'word_pdf', digest, lock, sections)
                else:
                    with self.assertRaisesRegex(ValueError, 'PDF report content differs'):
                        _report_file(target, 'word_pdf', digest, lock, sections)
