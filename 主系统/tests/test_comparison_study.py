import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.comparison_study import check_comparison_study, ledger_digest, review_digest


class ComparisonStudyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'evidence.txt').write_text('observed', encoding='utf-8')
        self.ledger = {'claims': [{'claim_id': 'C1', 'requirement_ids': ['Q1']}]}
        self.study = {
            'schema_version': 1, 'status': 'completed', 'study_type': 'single_factor',
            'author': 'Author', 'reason': None, 'claim_ids': ['C1'], 'question_ids': ['Q1'],
            'hypothesis': 'A affects outcome', 'competing_explanation': 'Noise',
            'baseline': {'definition': 'Baseline', 'inputs': [], 'code': [],
                         'configuration': {'a': 1, 'b': True}},
            'intervention': {'changed_factors': ['a'], 'fixed_factors': ['b'],
                             'configuration': {'a': 2, 'b': True}},
            'observable': {'definition': 'Outcome', 'unit': 's', 'decision_rule': 'lower'},
            'comparison_basis': 'same conditions', 'falsifier': 'no difference',
            'evidence': [{'path': 'evidence.txt', 'sha256': hashlib.sha256(b'observed').hexdigest()}],
            'observed_result': 'lower', 'supported_interpretation': 'A may help',
            'unresolved_confounders': [],
            'review': {'status': 'passed', 'reviewer': 'Reviewer', 'notes': 'Checked'}
        }
        self.sign()

    def sign(self):
        self.study['review']['content_sha256'] = review_digest(self.study)
        self.study['review']['ledger_sha256'] = ledger_digest(self.ledger)

    def check(self):
        return check_comparison_study(self.root, self.study, self.ledger)

    def test_single_factor_passes(self):
        result = self.check()
        self.assertTrue(result['passed'], result['errors'])
        self.assertFalse(result['semantic_truth_certified'])

    def test_hidden_second_change_fails(self):
        self.study['intervention']['configuration']['b'] = False
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_stale_evidence_fails(self):
        (self.root / 'evidence.txt').write_text('changed', encoding='utf-8')
        self.assertFalse(self.check()['passed'])

    def test_unknown_claim_fails(self):
        self.study['claim_ids'] = ['unknown']
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_path_escape_fails(self):
        self.study['evidence'][0]['path'] = '../evidence.txt'
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_joint_intervention_preserves_confounders(self):
        self.study['study_type'] = 'joint_intervention'
        self.study['intervention']['changed_factors'] = ['a', 'b']
        self.study['intervention']['fixed_factors'] = []
        self.study['intervention']['configuration']['b'] = False
        self.sign()
        self.assertFalse(self.check()['passed'])
        self.study['unresolved_confounders'] = ['Cannot separate A and B']
        self.sign()
        self.assertTrue(self.check()['passed'], self.check()['errors'])
        self.study['supported_interpretation'] = ''
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_reviewed_not_applicable_passes(self):
        self.study = {'schema_version': 1, 'status': 'completed', 'study_type': 'not_applicable',
                      'author': 'Author', 'claim_ids': ['C1'], 'question_ids': ['Q1'],
                      'reason': 'No comparison relevant',
                      'review': {'status': 'passed', 'reviewer': 'Reviewer', 'notes': 'Checked'}}
        self.sign()
        self.assertTrue(self.check()['passed'], self.check()['errors'])
        for field in ('reason',):
            original = self.study.pop(field)
            self.sign()
            self.assertFalse(self.check()['passed'])
            self.study[field] = original
        self.study['review']['reviewer'] = ' Author '
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_nonfinite_configuration_fails(self):
        for value in (float('nan'), float('inf'), float('-inf')):
            with self.subTest(value=value):
                self.study['baseline']['configuration']['a'] = value
                self.assertFalse(self.check()['passed'])

    def test_bool_and_number_are_distinct(self):
        self.study['intervention']['configuration']['b'] = 1
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_stale_review_and_mismatched_questions_fail(self):
        self.study['question_ids'] = ['Q2']
        self.assertFalse(self.check()['passed'])
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_observational_recorded_configuration_changes(self):
        self.study['study_type'] = 'observational'
        intervention = self.study['intervention']
        intervention['configuration'] = dict(self.study['baseline']['configuration'])
        intervention['changed_factors'] = []
        self.sign()
        self.assertTrue(self.check()['passed'], self.check()['errors'])
        self.study['baseline']['configuration'] = {}
        intervention['configuration'] = {}
        intervention['fixed_factors'] = []
        self.sign()
        self.assertTrue(self.check()['passed'], self.check()['errors'])
        intervention['configuration'] = {'a': 2}
        self.sign()
        self.assertFalse(self.check()['passed'])
        intervention['configuration'] = {}
        intervention['changed_factors'] = ['a']
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_stale_content_signature_fails_independently(self):
        self.study['hypothesis'] = 'Another valid hypothesis'
        self.assertEqual(self.check()['errors'], ['review content digest mismatch'])

    def test_stale_ledger_signature_fails_independently(self):
        self.ledger['description'] = 'Changed ledger metadata'
        self.assertEqual(self.check()['errors'], ['review ledger digest mismatch'])

    def test_package_and_sibling_imports_from_outside_repository(self):
        repo = Path(__file__).resolve().parents[1]
        for path, module in ((repo, 'tools.comparison_study'),
                             (repo / 'tools', 'comparison_study')):
            with self.subTest(module=module):
                code = (f'import sys; sys.path.insert(0, {str(path)!r}); '
                        f'import {module}; print("import OK")')
                result = subprocess.run([sys.executable, '-I', '-B', '-c', code],
                                        cwd=self.root, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), 'import OK')

    def test_invalid_input_fails_closed(self):
        result = check_comparison_study(self.root, None, self.ledger)
        self.assertFalse(result['passed'])
        self.assertFalse(result['semantic_truth_certified'])


if __name__ == '__main__':
    unittest.main()
