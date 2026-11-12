import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import abstract_quality as aq


class AbstractQualityTests(unittest.TestCase):
    def setUp(self):
        self.requirements = {'questions': [{'id': 'route'}, {'id': 'forecast'}]}
        self.ledger = {'claims': [
            {'claim_id': q, 'critical': True, 'status': 'passed', 'requirement_ids': [q]}
            for q in ('route', 'forecast')]}
        self.brief = {'schema_version': 2, 'author': 'writer', 'sentences': [],
                      'question_summaries': [], 'validation_summary': {
                          'sentence_ids': ['validation'], 'scope': 'Small exhaustive instances and held-out time blocks',
                          'finding': 'Exact objective matches; holdout error reported separately'}}
        for q, method in [('route', 'enumeration'), ('forecast', 'blocked time validation')]:
            for role in ('method', 'result', 'interpretation'):
                self.brief['sentences'].append({'id': q + role, 'purpose': role,
                    'text': f'{q} {role} using {method}', 'question_ids': [q],
                    'claim_ids': [] if role == 'method' else [q]})
            self.brief['question_summaries'].append({'question_id': q,
                **{role + '_sentence_ids': [q + role] for role in ('method', 'result', 'interpretation')},
                'method_reason': method + ' addresses the stated constraint',
                'interpretation': 'Decision tradeoff within the evaluated cases'})
        self.brief['sentences'].append({'id': 'validation', 'purpose': 'verification',
            'text': 'Verification is limited to evaluated cases.', 'question_ids': ['route', 'forecast'],
            'claim_ids': ['route', 'forecast']})
        self.sign()

    def sign(self):
        self.brief['quality_review'] = {'reviewer': 'auditor', 'reviewer_kind': 'agent',
            'status': 'accepted', 'content_sha256': aq.digest(self.brief),
            'paper_sha256': 'pdf-hash', 'ledger_sha256': aq.ledger_digest(self.ledger),
            'requirements_sha256': aq.ledger_digest(self.requirements),
            'question_reviews': {q['id']: 'Reviewed method choice, result scope and interpretation against evidence.'
                                 for q in self.requirements['questions']}}

    def check(self, minimum=1):
        return aq.check(self.brief, self.requirements, self.ledger, 'pdf-hash', minimum)

    def test_two_different_domains_pass(self):
        self.assertTrue(self.check()['passed'])
        self.assertFalse(self.check()['semantic_quality_certified'])

    def test_each_question_needs_method_and_interpretation(self):
        for field in ('method_sentence_ids', 'interpretation_sentence_ids'):
            with self.subTest(field=field):
                saved = copy.deepcopy(self.brief)
                self.brief['question_summaries'][0][field] = []
                self.sign()
                self.assertFalse(self.check()['passed'])
                self.brief = saved

    def test_result_cannot_relabel_as_method(self):
        self.brief['question_summaries'][0]['method_sentence_ids'] = ['routeresult']
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_wrong_question_claim_fails_even_if_known_and_verified(self):
        self.brief['sentences'][1]['claim_ids'] = ['forecast']
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_result_sentence_cannot_claim_unearned_extra_question(self):
        self.brief['sentences'][1]['question_ids'].append('forecast')
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_duplicate_sentence_or_question_fails(self):
        self.brief['sentences'].append(copy.deepcopy(self.brief['sentences'][0]))
        self.sign()
        self.assertFalse(self.check()['passed'])
        self.brief['sentences'].pop()
        self.brief['question_summaries'].append(copy.deepcopy(self.brief['question_summaries'][0]))
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_validation_scope_and_actual_sentence_required(self):
        for key, value in [('scope', ''), ('sentence_ids', ['routermethod']), ('finding', '')]:
            saved = copy.deepcopy(self.brief)
            self.brief['validation_summary'][key] = value
            self.sign()
            self.assertFalse(self.check()['passed'])
            self.brief = saved

    def test_validation_needs_question_and_no_irrelevant_claims(self):
        self.brief['sentences'][-1]['question_ids'] = []
        self.sign()
        self.assertFalse(self.check()['passed'])
        self.brief['sentences'][-1]['question_ids'] = ['route']
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_requirements_change_invalidates_review(self):
        self.requirements['questions'][0]['constraint'] = 'Changed decision horizon'
        self.assertFalse(self.check()['passed'])

    def test_changed_content_pdf_or_ledger_invalidates_review(self):
        self.brief['sentences'][0]['text'] += ' changed'
        self.assertFalse(self.check()['passed'])
        self.sign()
        self.assertFalse(aq.check(self.brief, self.requirements, self.ledger, 'other-pdf')['passed'])
        self.ledger['claims'][0]['note'] = 'evidence revised'
        self.assertFalse(self.check()['passed'])

    def test_review_must_cover_all_questions_and_not_be_self_review(self):
        self.brief['quality_review']['question_reviews'].pop('forecast')
        self.assertFalse(self.check()['passed'])
        self.sign()
        self.brief['quality_review']['reviewer'] = 'writer'
        self.assertFalse(self.check()['passed'])

    def test_legacy_is_explicit_and_new_minimum_blocks_downgrade(self):
        self.brief = {}
        self.assertEqual(self.check()['profile'], 'legacy-v1')
        self.assertFalse(self.check(2)['passed'])
        self.brief = {'schema_version': 999}
        self.assertFalse(self.check()['passed'])

    def test_malformed_data_fails_closed(self):
        self.brief['question_summaries'] = None
        self.assertFalse(self.check()['passed'])

    def test_actual_pdf_gate_executes_v2_checks(self):
        import fitz
        import quality_gates as gates
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with fitz.open() as doc:
                page = doc.new_page()
                page.insert_text((72, 60), '摘要', fontname='china-s')
                for i, row in enumerate(self.brief['sentences']):
                    page.insert_text((72, 90 + 30 * i), row['text'], fontsize=8)
                doc.save(root / 'paper.pdf')
            (root / 'style.txt').write_text('Academic style audit with facts preserved.')
            self.brief.update(status='ready', critical_review='Each question reviewed',
                style_pass={'path': 'style.txt', 'sha256': gates.sha256(root / 'style.txt')})
            self.sign()
            self.brief['quality_review']['paper_sha256'] = gates.sha256(root / 'paper.pdf')
            self.assertTrue(gates.check_abstract_brief(root, self.brief, self.requirements,
                                                     self.ledger, 'paper.pdf')['passed'])
            self.brief['question_summaries'][0]['method_sentence_ids'] = []
            self.sign()
            self.brief['quality_review']['paper_sha256'] = gates.sha256(root / 'paper.pdf')
            result = gates.check_abstract_brief(root, self.brief, self.requirements, self.ledger, 'paper.pdf')
            self.assertFalse(result['passed'])
            self.assertTrue(any('method_sentence_ids' in e for e in result['errors']))


if __name__ == '__main__':
    unittest.main()

class NewAbstractContractTests(AbstractQualityTests):
    def test_v3_requires_reviewed_candidates_and_sourced_rules(self):
        self.brief['schema_version'] = 3
        self.sign()
        result = self.check(3)
        self.assertFalse(result['passed'])
        self.assertTrue(any('candidate' in e or 'policy' in e for e in result['errors']), result)
    def test_v3_happy_path_and_invalidated_evidence(self):
        self.brief.update(schema_version=3,
            length_policy={'basis':'user','source':'user','scope':'first page','deviates_from_default':False},
            title_candidates=[{'text':f'Title {i}','rationale':f'Focus {i}'} for i in range(3)],
            abstract_candidates=[{'text':f'Candidate {i}','rationale':'Selection reason','sentence_counter_review':['Evidence and limitations reviewed']} for i in range(2)],
            independent_retelling='Reader restated both questions, methods and findings.')
        self.sign()
        self.assertTrue(self.check(3)['passed'], self.check(3))
        self.brief['title_candidates'][0]['text'] = 'Changed without review'
        self.assertFalse(self.check(3)['passed'])
