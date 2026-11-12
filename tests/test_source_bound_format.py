import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import abstract_quality
import layout_quality
import quality_gates as gates
from test_delivery_v4 import build_valid_bundle


SCOPE = 'Synthetic contest 2025 electronic paper'
MARGINS = {'left': 40, 'top': 45, 'right': 50, 'bottom': 55}
RULES = {
    'paper_size': ('The electronic sheet is 500 by 760 points.',
                   {'width_pt': 500, 'height_pt': 760, 'tolerance_pt': 0}),
    'margins': ('The minimum left, top, right and bottom margins are 40, 45, 50 and 55 points.', MARGINS),
    'abstract_page': ('The abstract appears on physical page 2.', {'page': 2}),
}


def install_format(root, bundle, *, left=52, width=500, abstract_page=2, cover='Title page',
                   abstract_lines=None, body_lines=(), support_files=(), draw_figure=None):
    """Create actual paper and source artifacts for the format subgates."""
    def load(key):
        return json.loads((root / bundle[key]).read_text(encoding='utf-8'))

    def write(key, value):
        (root / bundle[key]).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    if abstract_lines is None:
        abstract_lines = ('Direct evaluation gives the reported value.', '结果 2.0000 s',
                          'The result applies to the test domain.', 'Independent evaluation agrees.')
    method, result, interpretation, validation = abstract_lines
    paper = root / bundle['paper']
    paper.unlink()
    with fitz.open() as doc:
        for _ in range(4):
            doc.new_page(width=width, height=760)
        doc[0].insert_text((left, 100), cover, fontname='china-s')
        page = doc[abstract_page - 1]
        page.insert_text((left, 70), 'Fixture study')
        if body_lines:
            page.insert_text((left, 100), result)
        else:
            page.insert_text((left, 100), f'摘要 {result}', fontname='china-s')
        page.insert_text((left, 200), method)
        page.insert_text((left, 400), interpretation)
        page.insert_text((left, 690), validation)
        page.insert_text((left, 700), 'Keywords: fixture', fontsize=8)
        if abstract_page != 2:
            doc[1].insert_text((left, 100), 'Foreword')
        if body_lines:
            for index, line in enumerate(body_lines):
                doc[2].insert_text((left, 100 + 25 * index), line)
        else:
            doc[2].insert_text((left, 100), '一、问题分析 结果 2.0000 s', fontname='china-s')
        if draw_figure is not None:
            draw_figure(doc[2])
        if support_files:
            doc[3].insert_text((left, 100), '附录 支撑材料 程序代码', fontname='china-s')
            for index, name in enumerate(support_files):
                doc[3].insert_text((left, 130 + 25 * index), name)
        else:
            doc[3].insert_text((left, 100), '附录 支撑材料 本论文没有用到程序', fontname='china-s')
        doc.save(paper)
    paper_hash = gates.sha256(paper)
    snapshot = root / 'rules-2025.txt'
    snapshot.write_text('\n'.join(excerpt for excerpt, _ in RULES.values()), encoding='utf-8')
    snapshot_ref = {'path': snapshot.name, 'sha256': gates.sha256(snapshot)}
    spec = load('official_format')
    spec.update(rules_year=2025, rules_scope=SCOPE, rules_snapshot=snapshot_ref,
                body_start_page=3, appendix_start_page=4)
    spec['page_boundary_review'] = {'status':'accepted', 'paper_sha256':paper_hash,
        'body_start_page':3, 'appendix_start_page':4, 'reviewer':'boundary reviewer',
        'reviewer_kind':'agent', 'notes':'Reviewed the abstract, body and appendix boundaries.'}
    write('official_format', spec)
    rows = []
    for name, (excerpt, params) in RULES.items():
        rows.append({'requirement_id': 'FMT-' + name, 'format_rule': name, 'parameters': dict(params),
                     'basis': 'official_confirmed', 'confirmation': 'confirmed', 'scope': SCOPE,
                     'source': f'{snapshot.name}#{name}', 'source_excerpt': excerpt,
                     'content': excerpt, 'measure': 'Inspect the released PDF', 'overrides': [], 'result': 'pass'})
    audit = {'schema_version': 1, 'mode': 'full', 'requirements': rows,
             'review': {'files': [snapshot_ref]}}
    bundle['self_audit'] = 'self-audit.json'
    write('self_audit', audit)

    ledger = load('claim_ledger')
    for mention in ledger['claims'][0]['paper_mentions']:
        mention['page'] = 2 if mention['role'] == 'abstract' else 3
    write('claim_ledger', ledger)
    brief = load('abstract_brief')
    brief.update(schema_version=3, abstract_page=2,
                 length_policy={'basis': 'user', 'source': 'Fixture brief', 'scope': SCOPE},
                 title_candidates=[{'text': f'Fixture title {i}', 'rationale': 'Describe the studied domain'} for i in range(3)],
                 abstract_candidates=[{'text': f'Fixture abstract {i}', 'rationale': 'State the method and domain',
                                       'sentence_counter_review': ['Checked scope and result']} for i in range(2)],
                 independent_retelling='Reader restated the method and bounded result.')
    for sentence, content in zip(brief['sentences'], abstract_lines):
        sentence['text'] = content
    brief['quality_review'].update(content_sha256=abstract_quality.digest(brief), paper_sha256=paper_hash,
                                   ledger_sha256=abstract_quality.ledger_digest(ledger))
    write('abstract_brief', brief)

    layout = load('layout_quality')
    layout.update(schema_version=3, pdf={'path': bundle['paper'], 'sha256': paper_hash},
                  figure_dependencies={'configuration': {
                      'path': bundle['figure_argument'], 'sha256': gates.sha256(root / bundle['figure_argument'])},
                      'palette': None},
                  abstract_pages=[2], content_bounds_pt=dict(MARGINS),
                  abstract_measurement={'page': 2, 'policy': {'basis': 'user', 'source': 'Fixture brief',
                      'target_fraction': 5 / 6, 'tolerance': .04},
                      'title_text_indices': [0], 'abstract_text_indices': [1, 2, 3, 4], 'keywords_text_indices': [5],
                      'visual_observation': 'The title, abstract and keywords are visible in order.',
                      'target_assessment': 'Measured occupancy is within the fixture target.'})
    layout['body_whitespace'] = {'body_start_page':3, 'appendix_start_page':4,
        'policy':{'source':'fixture run policy', 'threshold_pt':200},
        'pages':[{'page':3, 'observation':'Body ends early.', 'reason':'Appendix starts on a separate page.',
                  'justification':'The short fixture has no further body text.', 'disposition':'accepted'}]}
    layout['review'].update(pdf_sha256=paper_hash, pages=[
        {'page': page, 'checks': dict.fromkeys(layout_quality.CHECKS, 'passed'),
         'notes': 'The fixture text fits the content area.'} for page in range(1, 5)])
    layout['review']['content_sha256'] = layout_quality.review_digest(layout)
    write('layout_quality', layout)
    return spec, audit


class SourceBoundFormatTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.bundle = dict(build_valid_bundle(self.root), schema_version=5)
        self.spec, self.audit = install_format(self.root, self.bundle)

    def test_alternate_confirmed_geometry_and_abstract_page_pass_subgates(self):
        result = gates.check_delivery_bundle(self.root, self.bundle)
        for name in ('official_format', 'paper_numbers', 'abstract_brief', 'layout_quality'):
            with self.subTest(gate=name):
                self.assertTrue(result['gates'][name]['passed'], result['gates'][name]['errors'])
        self.assertFalse(any('layout margins' in error or 'first-page abstract' in error for error in result['errors']))
        self.assertFalse(result['passed'])

    def test_body_appendix_references_are_not_headings_and_bad_range_fails_closed(self):
        for statement in ('Appendix A provides the convergence details.', '附录A给出收敛细节。'):
            with fitz.open(self.root / self.bundle['paper']) as doc:
                doc[2].insert_text((52, 350), statement, fontname='china-s')
                doc.saveIncr()
            self.spec['page_boundary_review']['paper_sha256'] = gates.sha256(self.root / self.bundle['paper'])
            result = gates.check_page_boundary_review(self.root, self.spec)
            self.assertTrue(result['passed'], result)
        self.spec['appendix_start_page'] = 99
        result = gates.check_page_boundary_review(self.root, self.spec)
        self.assertFalse(result['passed'])

    def test_source_excerpt_is_read_from_a_hashed_pdf_snapshot(self):
        source = self.root / 'rules-2025.pdf'
        with fitz.open() as doc:
            page = doc.new_page()
            for i, (excerpt, _) in enumerate(RULES.values(), 1):
                page.insert_text((40, 40 + 30 * i), excerpt, fontsize=9)
            doc.save(source)
        self.spec['rules_snapshot'] = {'path': source.name, 'sha256': gates.sha256(source)}
        self.audit['review']['files'] = [self.spec['rules_snapshot']]
        for row in self.audit['requirements']:
            row['source'] = source.name + '#' + row['format_rule']
        result = gates.check_official_format(self.root, self.spec, source_audit=self.audit)
        self.assertTrue(result['passed'], result['errors'])
        with fitz.open(source) as doc:
            doc[0].insert_text((40, 170), 'Source has changed.')
            doc.saveIncr()
        result = gates.check_official_format(self.root, self.spec, source_audit=self.audit)
        self.assertEqual(set(result['pending_rules']), set(RULES))

    def test_reviewed_source_can_use_another_organizer_hostname(self):
        self.spec['official_source'] = 'https://contest.example.invalid/electronic-paper'
        result = gates.check_official_format(self.root, self.spec, source_audit=self.audit)
        self.assertTrue(result['passed'], result['errors'])
        for url in ('https:///electronic-paper', 'http://contest.example.invalid/electronic-paper',
                    'https://contest.example.invalid@elsewhere.example.invalid/electronic-paper'):
            with self.subTest(url=url):
                self.spec['official_source'] = url
                result = gates.check_official_format(self.root, self.spec, source_audit=self.audit)
                self.assertEqual(set(result['pending_rules']), set(RULES))

    def test_missing_unconfirmed_or_wrong_scope_rules_stay_pending(self):
        for mutation in ('missing', 'candidate', 'candidate conflict', 'scope', 'excerpt', 'snapshot'):
            with self.subTest(mutation=mutation):
                audit = copy.deepcopy(self.audit)
                spec = copy.deepcopy(self.spec)
                row = audit['requirements'][1]
                if mutation == 'missing':
                    audit['requirements'].pop(1)
                elif mutation == 'candidate':
                    row.update(basis='official_candidate', confirmation='pending')
                elif mutation == 'candidate conflict':
                    audit['requirements'].append(dict(row, requirement_id='alternative-margin', basis='official_candidate'))
                elif mutation == 'scope':
                    row['scope'] = 'Different contest year'
                elif mutation == 'excerpt':
                    row['source_excerpt'] = 'An absent quote.'
                else:
                    spec['rules_snapshot'] = None
                result = gates.check_official_format(self.root, spec, source_audit=audit)
                self.assertFalse(result['passed'])
                self.assertIn('margins', result['pending_rules'])

    def test_locked_rule_violation_reads_pdf_despite_weaker_user_target(self):
        self.spec, self.audit = install_format(self.root, self.bundle, left=25)
        self.audit['requirements'].append(dict(self.audit['requirements'][1], requirement_id='user-margin',
            basis='user', parameters=dict.fromkeys(MARGINS, 20), overrides=['FMT-margins']))
        result = gates.check_official_format(self.root, self.spec, source_audit=self.audit)
        self.assertFalse(result['passed'])
        self.assertTrue(any('margin' in error and 'violates' in error for error in result['errors']), result)

    def test_locked_size_and_wrong_readable_abstract_page_fail(self):
        for kwargs, expected in (({'width': 505}, 'page size'), ({'abstract_page': 1}, 'abstract marker')):
            with self.subTest(violation=expected):
                spec, audit = install_format(self.root, self.bundle, **kwargs)
                result = gates.check_official_format(self.root, spec, source_audit=audit)
                self.assertFalse(result['passed'])
                self.assertTrue(any(expected in error for error in result['errors']), result)

    def test_sourced_format_retains_prohibited_pages_and_support_checks(self):
        spec, audit = install_format(self.root, self.bundle, cover='承诺书')
        spec['support_not_applicable_reason'] = None
        result = gates.check_official_format(self.root, spec, source_audit=audit)
        self.assertFalse(result['passed'])
        self.assertTrue(any('commitment/number page' in error for error in result['errors']), result)
        self.assertTrue(any('support archive' in error for error in result['errors']), result)

    def test_corrupt_delivered_pdf_fails_format_subgates(self):
        (self.root / self.bundle['paper']).write_bytes(b'%PDF-corrupt fixture')
        result = gates.check_delivery_bundle(self.root, self.bundle)
        for name in ('official_format', 'paper_numbers', 'abstract_brief', 'layout_quality'):
            with self.subTest(gate=name):
                self.assertFalse(result['gates'][name]['passed'], result)

    def test_layout_cannot_resign_weaker_bounds_than_the_locked_rule(self):
        path = self.root / self.bundle['layout_quality']
        layout = json.loads(path.read_text(encoding='utf-8'))
        layout['content_bounds_pt']['left'] = 25
        layout['review']['content_sha256'] = layout_quality.review_digest(layout)
        path.write_text(json.dumps(layout), encoding='utf-8')
        result = gates.check_delivery_bundle(self.root, self.bundle)
        self.assertTrue(result['gates']['official_format']['passed'], result['gates']['official_format'])
        self.assertFalse(result['gates']['layout_quality']['passed'], result['gates']['layout_quality'])
        self.assertTrue(any('margins weaker' in error for error in result['gates']['layout_quality']['errors']))

    def test_verified_official_silence_permits_a_confirmed_user_rule(self):
        snapshot = self.root / self.spec['rules_snapshot']['path']
        silence = 'No placement is specified for the abstract in electronic submissions.'
        snapshot.write_text('\n'.join([RULES['paper_size'][0], RULES['margins'][0], silence]), encoding='utf-8')
        self.spec['rules_snapshot']['sha256'] = gates.sha256(snapshot)
        self.audit['review']['files'][0] = self.spec['rules_snapshot']
        user_source = self.root / 'user-rule.txt'
        user_source.write_text('For this run the abstract begins on page 2.', encoding='utf-8')
        self.audit['review']['files'].append({'path': user_source.name, 'sha256': gates.sha256(user_source)})
        row = self.audit['requirements'][2]
        row.update(basis='user', source='user-rule.txt#abstract', source_excerpt=user_source.read_text(encoding='utf-8'),
                   official_silence={'source': 'rules-2025.txt#scope', 'source_excerpt': silence})
        result = gates.check_official_format(self.root, self.spec, source_audit=self.audit)
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['applied_rules']['abstract_page']['basis'], 'user')
        row.pop('official_silence')
        result = gates.check_official_format(self.root, self.spec, source_audit=self.audit)
        self.assertFalse(result['passed'])
        self.assertIn('abstract_page', result['pending_rules'])

    def test_abstract_brief_and_numbers_cannot_claim_another_page(self):
        brief_path = self.root / self.bundle['abstract_brief']
        brief = json.loads(brief_path.read_text(encoding='utf-8'))
        brief['abstract_page'] = 1
        brief['quality_review']['content_sha256'] = abstract_quality.digest(brief)
        brief_path.write_text(json.dumps(brief), encoding='utf-8')
        ledger_path = self.root / self.bundle['claim_ledger']
        ledger = json.loads(ledger_path.read_text(encoding='utf-8'))
        ledger['claims'][0]['paper_mentions'][0]['page'] = 3
        ledger_path.write_text(json.dumps(ledger), encoding='utf-8')
        result = gates.check_delivery_bundle(self.root, self.bundle)
        self.assertTrue(any('confirmed abstract page' in error for error in result['gates']['abstract_brief']['errors']), result)
        self.assertTrue(any('confirmed abstract page' in error for error in result['gates']['paper_numbers']['errors']), result)

    def test_v5_rejects_old_abstract_and_layout_even_with_current_hashes(self):
        self.bundle['abstract_min_schema_version'] = 2
        for key, version in (('abstract_brief', 2), ('layout_quality', 1)):
            path = self.root / self.bundle[key]
            data = json.loads(path.read_text(encoding='utf-8'))
            data['schema_version'] = version
            if key == 'abstract_brief':
                data['quality_review']['content_sha256'] = abstract_quality.digest(data)
            else:
                data['review']['content_sha256'] = layout_quality.review_digest(data)
            path.write_text(json.dumps(data), encoding='utf-8')
        result = gates.check_delivery_bundle(self.root, self.bundle)
        for name in ('abstract_brief', 'layout_quality'):
            with self.subTest(gate=name):
                self.assertFalse(result['gates'][name]['passed'], result)
                self.assertTrue(any('v3' in error or 'version 3' in error
                                    for error in result['gates'][name]['errors']), result)
