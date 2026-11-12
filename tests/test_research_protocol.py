import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from tools.research_protocol import protocol_digest, check_protocol, check_readiness


class ResearchProtocolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'proof.txt').write_text('proof', encoding='utf-8')
        self.file = {'path': 'proof.txt', 'sha256': hashlib.sha256(b'proof').hexdigest()}
        self.ledger = {'claims': [{'claim_id': 'C1', 'critical': True, 'requirement_ids': ['Q1']}]}
        self.protocol = {'schema_version': 1, 'scope': {'author': 'author'},
            'hypotheses': [{'id': 'H1', 'question_id': 'Q1', 'claim_ids': ['C1'],
                'observation_evidence': [self.file], 'mechanism': 'derivation',
                'falsifiable_prediction': 'equality', 'failure_condition': 'counterexample',
                'decision_implication': 'bound', 'candidate_ids': ['B']}],
            'candidates': [{'id': 'B', 'baseline_id': None, 'change': 'baseline',
                'rationale': 'analytic', 'comparison_id': None}],
            'evaluation': {'evaluation_set': self.file, 'row_keys': ['id'], 'window': 'all',
                'units': 'unit', 'metric': 'bound', 'direction': 'min', 'aggregation': 'max',
                'constraints': 'feasible', 'information_availability': 'given', 'data_split': 'analytic',
                'parameter_selection': 'analytic', 'initial_final_conditions': 'given',
                'postprocessing': 'none', 'environment': 'local'},
            'budget': {'cpu_seconds': 10, 'wall_seconds': 10, 'max_candidates': 1,
                'concurrency': 1, 'memory_mb': 100, 'stop_rule': 'budget'},
            }
        exception = {'kind': 'analytic', 'reason': 'Exact derivation and counterexample', 'evidence': [self.file]}
        review = {'reviewer': 'reviewer', 'reviewer_task_id': 'review-task', 'author_task_id': 'author-task', 'scope': 'exception', 'basis': 'Checked proof', 'content_sha256': protocol_digest(exception), 'ledger_sha256': protocol_digest(self.ledger)}
        raw_review = json.dumps(review).encode('utf-8')
        (self.root / 'exception-review.json').write_bytes(raw_review)
        exception['review_ref'] = {'path': 'exception-review.json', 'sha256': hashlib.sha256(raw_review).hexdigest()}
        self.protocol['scope']['comparison_exception'] = exception
        self.execution = {'schema_version': 1, 'protocol_sha256': protocol_digest(self.protocol),
            'candidate_outcomes': [{'candidate_id': 'B', 'status': 'deferred', 'receipt_ids': [],
                'resource_cost': 0, 'failure_followup': {'stop_reason': 'analytic proof',
                'remaining_risk': 'proof assumptions', 'budget_evidence': [self.file], 'decision': 'stop'}}],
            'receipts': [], 'study_sha256': {}, 'closure': 'exploratory'}
        self.studies = []
        self.sign_execution()

    def sign_execution(self):
        self.execution['review'] = {'status': 'passed', 'reviewer': 'reviewer',
            'reviewer_task_id': 'review-task', 'author_task_id': 'author-task',
            'notes': 'Reviewed closure and remaining risk'}
        self.execution['review']['content_sha256'] = protocol_digest(
            {k: v for k, v in self.execution.items() if k != 'review'})

    def protocol_check(self):
        return check_protocol(self.root, self.protocol, self.ledger, self.studies)

    def readiness(self):
        return check_readiness(self.root, self.protocol, self.execution, self.ledger, self.studies)

    def test_pure_derivation_exception(self):
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['closure'], 'exploratory')
        self.assertFalse(result['semantic_truth_certified'])

    def test_duplicate_study_id(self):
        self.studies[:] = [{'study_id': 'S'}, {'study_id': 'S'}]
        self.assertFalse(self.protocol_check()['passed'])

    def test_missing_candidate_reference(self):
        self.protocol['hypotheses'][0]['candidate_ids'] = ['absent']
        self.assertFalse(self.protocol_check()['passed'])

    def test_changed_protocol_digest(self):
        self.protocol['evaluation']['metric'] = 'changed'
        self.assertFalse(self.readiness()['passed'])

    def test_missing_challenger_requires_reviewed_exception(self):
        self.protocol['scope'].pop('comparison_exception')
        self.assertFalse(self.protocol_check()['passed'])
        self.protocol['scope']['comparison_exception'] = {'kind': 'budget', 'reason': 'limited', 'evidence': [self.file],
                                      'review_ref': self.file}
        self.assertFalse(self.protocol_check()['passed'])

    def test_failure_without_followup_or_stop(self):
        self.execution['candidate_outcomes'][0].update(status='rejected', failure_followup={})
        self.assertFalse(self.readiness()['passed'])

    def test_missing_critical_claim(self):
        self.ledger['claims'].append({'claim_id': 'C2', 'critical': True, 'requirement_ids': ['Q2']})
        self.assertFalse(self.protocol_check()['passed'])

    def test_nonfinite_budget(self):
        self.protocol['budget']['cpu_seconds'] = float('nan')
        self.assertFalse(self.protocol_check()['passed'])

    def test_evidence_escape(self):
        self.protocol['hypotheses'][0]['observation_evidence'] = [{'path': '../proof.txt', 'sha256': self.file['sha256']}]
        self.assertFalse(self.protocol_check()['passed'])

    def test_missing_or_duplicate_outcome(self):
        outcome = self.execution['candidate_outcomes'][0]
        for rows in ([], [outcome, copy.deepcopy(outcome)]):
            self.execution['candidate_outcomes'] = rows
            self.assertFalse(self.readiness()['passed'])

    def test_retained_without_successful_receipt(self):
        self.execution['candidate_outcomes'][0]['status'] = 'retained'
        self.assertFalse(self.readiness()['passed'])

    def test_digest_is_canonical(self):
        expected = hashlib.sha256(b'{"a":1,"z":"\xe4\xb8\xad"}').hexdigest()
        self.assertEqual(protocol_digest({'z': '中', 'a': 1}), expected)
        with self.assertRaises(ValueError):
            protocol_digest({'x': float('inf')})

    def test_exception_review_must_bind_contents_and_ledger(self):
        self.protocol['scope']['comparison_exception']['reason'] = 'changed after review'
        self.assertFalse(self.protocol_check()['passed'])

    def test_run_without_receipt_cannot_be_ready(self):
        self.execution['candidate_outcomes'][0].update(status='run', failure_followup=None)
        self.assertFalse(self.readiness()['passed'])


    def make_compared_execution(self):
        from tools.comparison_study import review_digest, ledger_digest
        self.protocol['candidates'].append({'id': 'T', 'baseline_id': 'B', 'change': 'a=2', 'rationale': 'test', 'comparison_id': 'S'})
        self.protocol['hypotheses'][0]['candidate_ids'].append('T')
        self.protocol['budget']['max_candidates'] = 2
        study = {'study_id': 'S', 'candidate_id': 'T', 'baseline_id': 'B',
                 'schema_version': 1, 'status': 'completed', 'study_type': 'single_factor',
                 'result_claim_ids': [{'claim_id': 'C1', 'requirement_id': 'Q1'}],
                 'author': 'author', 'claim_ids': ['C1'], 'question_ids': ['Q1'],
                 'hypothesis': 'A matters', 'competing_explanation': 'noise',
                 'baseline': {'definition': 'A=1', 'inputs': [], 'code': [], 'configuration': {'a': 1}},
                 'intervention': {'changed_factors': ['a'], 'fixed_factors': [], 'configuration': {'a': 2}},
                 'observable': {'definition': 'value', 'unit': 'u', 'decision_rule': 'min'},
                 'comparison_basis': 'same data', 'falsifier': 'same result', 'evidence': [self.file],
                 'observed_result': 'lower', 'supported_interpretation': 'may improve',
                 'unresolved_confounders': [], 'review': {'status': 'passed', 'reviewer': 'reviewer', 'notes': 'checked'}}
        study['review']['content_sha256'] = review_digest(study)
        study['review']['ledger_sha256'] = ledger_digest(self.ledger)
        self.studies[:] = [study]
        from tools.experiment_runner import run_candidate
        (self.root / 'evaluation.csv').write_text('id\na\nb\n', encoding='utf-8')
        (self.root / 'input.csv').write_text('id,value,unit,window,feasible\na,2,u,all,true\nb,4,u,all,true\n', encoding='utf-8')
        (self.root / 'runner.py').write_text('import shutil,sys\nshutil.copyfile(sys.argv[1],sys.argv[2])\n', encoding='utf-8')
        def rec(name):
            return {'path': name, 'sha256': hashlib.sha256((self.root / name).read_bytes()).hexdigest()}
        self.protocol['evaluation'].update(evaluation_set=rec('evaluation.csv'), metric='value', units='u',
            candidate_configs={'B': {'a': 1}, 'T': {'a': 2}}, inputs=[rec('input.csv')], code=[rec('runner.py')])
        self.protocol['evaluation']['candidate_argv'] = {'B': [sys.executable, 'runner.py', 'input.csv', 'base.csv'], 'T': [sys.executable, 'runner.py', 'input.csv', 'trial.csv']}
        rb = run_candidate(self.root, self.protocol, 'B', [sys.executable, 'runner.py', 'input.csv', 'base.csv'], 'base.csv')
        rt = run_candidate(self.root, self.protocol, 'T', [sys.executable, 'runner.py', 'input.csv', 'trial.csv'], 'trial.csv')
        study['baseline_receipt_id'] = rb['id']
        study['candidate_receipt_id'] = rt['id']
        study['review']['content_sha256'] = review_digest(study)
        digest = protocol_digest(self.protocol)
        index_bytes = json.dumps({'results': [{'claim_id': 'C1', 'requirement_id': 'Q1', 'status': 'passed', 'outputs': [self.file]}]}).encode('utf-8')
        (self.root / 'result-index.json').write_bytes(index_bytes)
        self.execution['result_indexes'] = [{'path': 'result-index.json', 'sha256': hashlib.sha256(index_bytes).hexdigest()}]
        self.execution['protocol_sha256'] = digest
        self.execution['study_sha256'] = {'S': protocol_digest(study)}
        self.execution['receipts'] = [rb, rt]
        self.execution['candidate_outcomes'] = [{'candidate_id': 'B', 'status': 'run', 'receipt_ids': [rb['id']], 'resource_cost': 1},
                                                {'candidate_id': 'T', 'status': 'retained', 'receipt_ids': [rt['id']], 'resource_cost': 1}]
        self.execution['review'] = {'status': 'passed', 'reviewer': 'reviewer', 'reviewer_task_id': 'review-task', 'author_task_id': 'author-task', 'notes': 'Reviewed comparison and counterexamples'}
        self.execution['closure'] = 'ready'
        self.execution['review']['content_sha256'] = protocol_digest({k: v for k, v in self.execution.items() if k != 'review'})

    def test_ready_compared_candidate(self):
        self.make_compared_execution()
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['closure'], 'ready')

    def test_study_cannot_claim_invented_metric(self):
        from tools.comparison_study import review_digest
        self.make_compared_execution()
        study = self.studies[0]
        study['baseline_value'] = 7
        study['review']['content_sha256'] = review_digest(study)
        self.execution['study_sha256']['S'] = protocol_digest(study)
        self.sign_execution()
        self.assertFalse(self.readiness()['passed'])

    def test_result_reference_must_resolve(self):
        self.make_compared_execution()
        self.studies[0]['result_claim_ids'][0]['requirement_id'] = 'unknown'
        from tools.comparison_study import review_digest
        self.studies[0]['review']['content_sha256'] = review_digest(self.studies[0])
        self.execution['study_sha256']['S'] = protocol_digest(self.studies[0])
        self.assertFalse(self.readiness()['passed'])

    def test_not_applicable_is_not_a_completed_strategy_comparison(self):
        from tools.comparison_study import review_digest
        self.make_compared_execution()
        study = self.studies[0]
        study['study_type'] = 'not_applicable'
        study['reason'] = 'nothing compared'
        study['review']['content_sha256'] = review_digest(study)
        self.execution['study_sha256']['S'] = protocol_digest(study)
        self.assertFalse(self.readiness()['passed'])

    def test_transition_chain_must_end_at_current_status(self):
        self.make_compared_execution()
        self.execution['candidate_outcomes'][1]['transitions'] = [{'from': 'planned', 'to': 'run'}]
        self.assertFalse(self.readiness()['passed'])

    def test_stale_result_index_rejected(self):
        self.make_compared_execution()
        (self.root / 'result-index.json').write_text('{}', encoding='utf-8')
        self.assertFalse(self.readiness()['passed'])

    def test_invalid_execution_fails_closed(self):
        result = check_readiness(self.root, self.protocol, None, self.ledger, [])
        self.assertFalse(result['passed'])

    def test_result_requirement_must_match_ledger_claim(self):
        self.make_compared_execution()
        index = {'results': [{'claim_id': 'C1', 'requirement_id': 'wrong', 'status': 'passed', 'outputs': [self.file]}]}
        raw = json.dumps(index).encode('utf-8')
        (self.root / 'result-index.json').write_bytes(raw)
        self.execution['result_indexes'][0]['sha256'] = hashlib.sha256(raw).hexdigest()
        study = self.studies[0]
        study['result_claim_ids'][0]['requirement_id'] = 'wrong'
        from tools.comparison_study import review_digest
        study['review']['content_sha256'] = review_digest(study)
        self.execution['study_sha256']['S'] = protocol_digest(study)
        self.assertFalse(self.readiness()['passed'])

    def test_ready_requires_execution_review(self):
        self.make_compared_execution()
        self.execution['review']['reviewer_task_id'] = 'author-task'
        self.assertFalse(self.readiness()['passed'])

    def test_malformed_transition_fails_closed(self):
        self.make_compared_execution()
        self.execution['candidate_outcomes'][1]['transitions'] = [None]
        self.assertFalse(self.readiness()['passed'])

    def test_exploratory_closure_rejects_planned_outcome(self):
        self.execution['candidate_outcomes'][0]['status'] = 'planned'
        self.sign_execution()
        self.assertTrue(self.protocol_check()['passed'])
        self.assertFalse(self.readiness()['passed'])

    def test_exploratory_closure_requires_bound_review(self):
        self.execution.pop('review')
        self.assertFalse(self.readiness()['passed'])
        self.sign_execution()
        self.execution['candidate_outcomes'][0]['resource_cost'] = 1
        self.assertFalse(self.readiness()['passed'])

    def test_non_object_exception_review_fails_closed(self):
        raw = b'[]'
        (self.root / 'exception-review.json').write_bytes(raw)
        self.protocol['scope']['comparison_exception']['review_ref']['sha256'] = hashlib.sha256(raw).hexdigest()
        result = self.protocol_check()
        self.assertFalse(result['passed'])
        self.assertTrue(result['errors'])

    def test_exploratory_failed_run_requires_stop_or_followup(self):
        self.execution['candidate_outcomes'][0].update(status='run', receipt_ids=['R'])
        self.execution['receipts'] = [{'id': 'R', 'candidate_id': 'B',
            'protocol_sha256': self.execution['protocol_sha256'], 'exit_status': 1, 'outputs': [self.file]}]
        self.sign_execution()
        self.assertFalse(self.readiness()['passed'])


if __name__ == '__main__':
    unittest.main()
