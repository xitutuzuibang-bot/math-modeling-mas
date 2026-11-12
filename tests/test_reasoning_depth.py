import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import reasoning_depth as rd


class ReasoningDepthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        content = ('OLS: y=a+bx; stationarity gives b=2, a=1. '
                   'Design rank=2 for x=[0,1,2]. Constant baseline SSE=8; linear SSE=0. '
                   'Perturb y[2] by .1: slope changes .05. '
                   'Counterexample x=[1,1,1] has rank=1. Extrapolation is untested.')
        (self.root / 'analysis.txt').write_text(content, encoding='utf-8')
        self.evidence = {'path': 'analysis.txt', 'sha256': hashlib.sha256(content.encode()).hexdigest(),
                         'excerpt': content}
        def record(text):
            return {'reasoning': text, 'evidence': [copy.deepcopy(self.evidence)]}
        claim = {'claim_id': 'C1', 'question': 'Estimate the linear response on x in [0,2].',
                 'assumptions': record('Independent errors; full rank design; linear mean.'),
                 'derivation': record('Solve the two normal equations for a and b.'),
                 'limitations': record('Rank failure and extrapolation limit this result.'),
                 'comparison': record('Same three points and SSE metric; choose linear fit for zero SSE.'),
                 'candidates': [{'id': 'linear', 'roles': ['selected'], **record('Fit intercept and slope.')},
                                {'id': 'constant', 'roles': ['baseline', 'rival'], **record('Fit a constant mean.')}],
                 'checks': {k: {'status': 'performed', **record(v)} for k, v in {
                     'identifiability': 'Rank two identifies both coefficients.',
                     'sensitivity': 'Changing the last response by .1 changes slope by .05.',
                     'counterexample': 'Equal x values destroy rank and coefficient uniqueness.'}.items()}}
        self.ledger = {'claims': [{'claim_id': 'C1', 'critical': True, 'status': 'passed'}]}
        self.dossier = {'schema_version': 1, 'claims': [claim]}
        self.sign()

    def tearDown(self):
        self.temp.cleanup()

    def sign(self):
        self.dossier['semantic_review'] = {
            'status': 'accepted', 'reviewer': 'fixture independent reviewer', 'reviewer_kind': 'human',
            'reviewed_at': '2026-11-03T12:00:00+08:00',
            'content_sha256': rd.review_digest(self.dossier, self.ledger),
            'claims': [{'claim_id': 'C1', 'decision': 'accepted',
                        'sections': list(rd.REVIEW_SECTIONS),
                        'rationale': 'Normal equations and rank check support interpolation; limitation is explicit.'}]}

    def result(self):
        return rd.check_reasoning_depth(self.root, self.dossier, self.ledger)

    def test_positive_auditable_specimen(self):
        self.assertEqual(self.result(), {'passed': True, 'errors': []})

    def test_baseline_may_be_selected_after_comparison(self):
        candidates = self.dossier['claims'][0]['candidates']
        candidates[0]['roles'] = ['selected', 'baseline']
        candidates[1]['roles'] = ['rival']
        self.sign()
        self.assertTrue(self.result()['passed'])

    def test_pending_ledger_cannot_be_signed_into_acceptance(self):
        self.ledger['claims'][0]['status'] = 'pending'
        self.sign()
        self.assertFalse(self.result()['passed'])

    def test_missing_duplicate_unknown_claim(self):
        for claims in ([], self.dossier['claims'] * 2, [{**self.dossier['claims'][0], 'claim_id': 'C2'}]):
            with self.subTest(claims=claims):
                original = self.dossier['claims']
                self.dossier['claims'] = claims
                self.sign()
                self.assertFalse(self.result()['passed'])
                self.dossier['claims'] = original

    def test_stale_review_dossier_ledger_and_evidence(self):
        self.dossier['claims'][0]['question'] += ' changed'
        self.assertFalse(self.result()['passed'])
        self.sign()
        self.ledger['claims'][0]['status'] = 'pending'
        self.assertFalse(self.result()['passed'])
        self.sign()
        (self.root / 'analysis.txt').write_text('changed', encoding='utf-8')
        self.assertFalse(self.result()['passed'])

    def test_pending_review_empty_evidence_and_fabricated_excerpt(self):
        self.dossier['semantic_review']['status'] = 'pending'
        self.assertFalse(self.result()['passed'])
        self.dossier['claims'][0]['derivation']['evidence'] = []
        self.sign()
        self.assertFalse(self.result()['passed'])
        self.dossier['claims'][0]['derivation']['evidence'] = [{**self.evidence, 'excerpt': 'invented'}]
        self.sign()
        self.assertFalse(self.result()['passed'])

    def test_applicability_requires_reason_evidence_and_review(self):
        check = self.dossier['claims'][0]['checks']['identifiability']
        check['status'] = 'not_applicable'
        check['reasoning'] = ''
        self.sign()
        self.assertFalse(self.result()['passed'])

    def test_missing_rival_and_unreviewed_section(self):
        self.dossier['claims'][0]['candidates'][1]['roles'] = ['baseline']
        self.sign()
        self.assertFalse(self.result()['passed'])
        self.dossier['claims'][0]['candidates'][1]['roles'].append('rival')
        self.sign()
        self.dossier['semantic_review']['claims'][0]['sections'].remove('sensitivity')
        self.assertFalse(self.result()['passed'])

    def test_malformed_inputs_fail_closed(self):
        for value in (None, [], 'bad', {'claims': [None]}, {'claims': 'bad'}):
            self.assertFalse(rd.check_reasoning_depth(self.root, value, self.ledger)['passed'])
            self.assertFalse(rd.check_reasoning_depth(self.root, self.dossier, value)['passed'])

    def test_path_escape(self):
        self.dossier['claims'][0]['derivation']['evidence'][0]['path'] = '../outside.txt'
        self.sign()
        self.assertFalse(self.result()['passed'])


if __name__ == '__main__':
    unittest.main()

class ReasoningComparisonTests(ReasoningDepthTests):
    def test_comparison_binding_matches_study(self):
        self.dossier['claims'][0]['comparison'].update(comparison_id='S', intervention_definition='wrong')
        self.sign()
        studies = [{'study_id': 'S', 'claim_ids': ['C1'], 'intervention': {'definition': 'actual'}}]
        self.assertFalse(rd.check_reasoning_depth(self.root, self.dossier, self.ledger, studies=studies)['passed'])
