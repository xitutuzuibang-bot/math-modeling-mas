import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from tools.research_protocol import protocol_digest, check_protocol, check_readiness


def bind_run_budget(root, execution, *, usage=(), constraints=None):
    """Write a synthetic reviewed run budget independently of execution."""
    state_path = root / 'state.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    budget = {'user_constraints': constraints if constraints is not None else {'wall_seconds': 30},
              'observed_usage': list(usage)}
    budget['review'] = {
        'status': 'passed', 'reviewer': 'synthetic budget reviewer',
        'reviewer_task_id': 'budget-review-task', 'author_task_id': 'budget-author-task',
        'history_complete': True, 'notes': 'Synthetic history reviewed against retained receipts.',
        'content_sha256': protocol_digest(budget),
    }
    state['budget'] = budget
    state_path.write_text(json.dumps(state), encoding='utf-8')
    execution['budget_history_sha256'] = protocol_digest(budget)
    return budget


def bind_study_lineage(study, row, ledger):
    from tools.comparison_study import review_digest, ledger_digest
    from tools.result_lineage import lineage_digest

    study['result_claim_ids'][0]['lineage_sha256'] = lineage_digest(row)
    study['review'].update(content_sha256=review_digest(study), ledger_sha256=ledger_digest(ledger))


class ResearchProtocolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.initialize()

    def initialize(self, ledger=None):
        self.file = self.evidence('observation.txt', 'A test observation motivates the research question.')
        self.ledger = ledger or {'claims': [{'claim_id': 'C1', 'critical': True, 'requirement_ids': ['Q1']}]}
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

    def evidence(self, name, content):
        raw = content.encode('utf-8')
        (self.root / name).write_bytes(raw)
        return {'path': name, 'sha256': hashlib.sha256(raw).hexdigest()}

    def test_weighted_protocol_requires_distinct_weight_column(self):
        ev = self.protocol['evaluation']
        ev['aggregation'] = 'weighted_mean'
        self.assertFalse(self.protocol_check()['passed'])
        ev['weight_column'] = 'bound'
        self.assertFalse(self.protocol_check()['passed'])
        ev['weight_column'] = 'weight'
        self.assertTrue(self.protocol_check()['passed'])
        ev['row_keys'] = None
        self.assertFalse(self.protocol_check()['passed'])
        ev['row_keys'] = ['id']
        ev['aggregation'] = 'mean'
        self.assertFalse(self.protocol_check()['passed'])

    def test_split_plan_malformed_evaluation_csv_returns_protocol_failure(self):
        ev = self.protocol['evaluation']
        ev['evaluation_set'] = self.evidence('malformed.csv', 'fold_id,sample_id\nf,"unterminated')
        ev['row_keys'] = ['fold_id', 'sample_id']
        ev['split_plan'] = self.evidence('split.json', json.dumps({'folds':[{'id':'f','train':['a'],'test':['b'],'inner':[]}]}))
        result = check_protocol(self.root, self.protocol, self.ledger, self.studies)
        self.assertFalse(result['passed'])
        self.assertIn('invalid split plan', ' '.join(result['errors']))

    def test_split_plan_rejected_when_invalid(self):
        self.protocol['evaluation']['split_plan'] = self.evidence('plan.json', json.dumps({'folds': []}))
        result = check_protocol(self.root, self.protocol, self.ledger, self.studies)
        self.assertFalse(result['passed'])

    def make_analytical_execution(self):
        self.ledger['claims'][0].update(evidence_kind='analytic', assumption_ids=['A1'], status='passed')
        proof = self.evidence('derivation.txt', 'For real x, x*x is nonnegative. Hence x*x+1 >= 1.')
        boundary = self.evidence('boundary.txt', 'Equality holds at x=0. No order is asserted over complex x.')
        exception = self.protocol['scope']['comparison_exception']
        exception.pop('review_ref')
        scope_basis = self.evidence('analytic-scope.txt', 'Plan to derive a lower bound over the reals and check equality at zero.')
        exception.update(applicability='analytical_only', strategy_optimality_claimed=False, evidence=[scope_basis])
        review = {'reviewer': 'reviewer', 'reviewer_task_id': 'scope-review-task', 'author_task_id': 'author-task',
                  'scope': 'Analytical inequality for real x', 'basis': 'Checked order on the reals and equality.',
                  'content_sha256': protocol_digest(exception), 'ledger_sha256': protocol_digest(self.ledger)}
        exception['review_ref'] = self.evidence('exception-review.json', json.dumps(review))
        self.execution.update(protocol_sha256=protocol_digest(self.protocol), closure='ready',
            candidate_outcomes=[{'candidate_id': 'B', 'status': 'proof_completed', 'receipt_ids': [], 'resource_cost': 0}],
            analytic_proofs=[{'claim_id': 'C1', 'status': 'completed', 'proof_evidence': [proof],
                'domain': 'Real x', 'assumption_ids': ['A1'], 'assumptions': 'Usual order on the real numbers.',
                'boundary_or_counterexample': 'Equality holds at x=0. The statement assumes an ordered field.',
                'boundary_evidence': [boundary], 'conclusion_kind': 'restricted_derivation',
                'restricted_conclusion': 'For real x, x*x+1 >= 1.'}])
        bind_run_budget(self.root, self.execution)
        self.sign_execution()

    def sign_execution(self):
        self.execution['review'] = {'status': 'passed', 'reviewer': 'reviewer',
            'reviewer_task_id': 'review-task', 'author_task_id': 'author-task',
            'notes': 'Reviewed closure and remaining risk'}
        if 'analytic_proofs' in self.execution:
            self.execution['review']['proof_claims'] = {'C1': 'Checked the inequality for real x and equality at zero.'}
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

    def test_ready_requires_completed_reviewed_analytical_proof(self):
        self.make_analytical_execution()
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['closure'], 'ready')
        self.assertFalse(result['semantic_truth_certified'])

    def test_analytical_label_without_proof_does_not_make_ready(self):
        self.make_analytical_execution()
        self.execution.pop('analytic_proofs')
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'])
        self.assertTrue(any('analytic_proofs' in error for error in result['errors']), result)

    def test_stale_analytical_boundary_file_blocks_ready(self):
        self.make_analytical_execution()
        (self.root / 'boundary.txt').write_text('Changed after review', encoding='utf-8')
        result = self.readiness()
        self.assertFalse(result['passed'])
        self.assertTrue(any('analytic boundary' in error for error in result['errors']), result)

    def test_analytical_closure_requires_independent_claim_review(self):
        self.make_analytical_execution()
        self.execution['review']['proof_claims'] = {}
        self.assertFalse(self.readiness()['passed'])
        self.sign_execution()
        self.execution['review']['reviewer'] = 'author'
        self.assertFalse(self.readiness()['passed'])

    def test_analytical_closure_cannot_carry_empirical_claims(self):
        self.make_analytical_execution()
        self.ledger['claims'][0]['evidence_kind'] = 'empirical'
        exception = self.protocol['scope']['comparison_exception']
        ref = exception['review_ref']
        review = json.loads((self.root / ref['path']).read_text(encoding='utf-8'))
        review['ledger_sha256'] = protocol_digest(self.ledger)
        exception['review_ref'] = self.evidence(ref['path'], json.dumps(review))
        self.execution['protocol_sha256'] = protocol_digest(self.protocol)
        self.sign_execution()
        self.assertFalse(self.readiness()['passed'])

    def test_analytical_closure_cannot_claim_strategy_optimality(self):
        self.make_analytical_execution()
        self.execution['analytic_proofs'][0]['conclusion_kind'] = 'strategy_optimality'
        self.sign_execution()
        self.assertFalse(self.readiness()['passed'])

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


    def make_compared_execution(self, *, with_prior=False):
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
                 'intervention': {'definition': 'Subtract one from each value',
                                  'changed_factors': ['a'], 'fixed_factors': [], 'configuration': {'a': 2}},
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
        (self.root / 'runner.py').write_text(
            'import csv, sys\n'
            'with open(sys.argv[1], newline="") as source, open(sys.argv[2], "w", newline="") as target:\n'
            '    reader = csv.DictReader(source)\n'
            '    writer = csv.DictWriter(target, reader.fieldnames + ["physical"])\n'
            '    writer.writeheader()\n'
            '    for row in reader:\n'
            '        row["value"] = float(row["value"]) - int(sys.argv[3])\n'
            '        row["physical"] = 10 * float(row["value"])\n'
            '        writer.writerow(row)\n', encoding='utf-8')
        def rec(name):
            return {'path': name, 'sha256': hashlib.sha256((self.root / name).read_bytes()).hexdigest()}
        self.protocol['evaluation'].update(evaluation_set=rec('evaluation.csv'), metric='value', units='u',
            candidate_configs={'B': {'a': 1}, 'T': {'a': 2}}, inputs=[rec('input.csv')], code=[rec('runner.py')])
        argv = {'B': [sys.executable, '-B', 'runner.py', 'input.csv', 'base.csv', '0'],
                'T': [sys.executable, '-B', 'runner.py', 'input.csv', 'trial.csv', '1']}
        self.protocol['evaluation']['candidate_argv'] = argv
        prior = self.make_prior_failed_pilot() if with_prior else None
        rb = run_candidate(self.root, self.protocol, 'B', argv['B'], 'base.csv')
        rt = run_candidate(self.root, self.protocol, 'T', argv['T'], 'trial.csv')
        study['baseline_receipt_id'] = rb['id']
        study['candidate_receipt_id'] = rt['id']
        digest = protocol_digest(self.protocol)
        result = {'claim_id': 'C1', 'requirement_id': 'Q1', 'status': 'passed', 'outputs': [rec('trial.csv')],
                  'output_lineage': {'trial.csv': {'kind': 'receipt', 'receipt_id': rt['id']}},
                  'values': {
                      'objective': {'display': '3.0000', 'unit': 'u', 'condition': 'candidate maximum',
                                    'lineage': {'receipt_id': rt['id'], 'metric': 'value', 'decimals': 4}},
                      'physical': {'display': '20.0', 'unit': 'mm', 'condition': 'candidate physical column mean',
                                   'lineage': {'receipt_id': rt['id'], 'column': 'physical',
                                               'aggregation': 'mean', 'decimals': 1}},
                      'change': {'display': '-1.00', 'unit': 'u', 'condition': 'candidate minus baseline',
                                 'lineage': {'decimals': 2, 'offset': 0, 'terms': [
                                     {'source': {'receipt_id': rt['id'], 'metric': 'value'}, 'coefficient': 1},
                                     {'source': {'receipt_id': rb['id'], 'metric': 'value'}, 'coefficient': -1}]}}
                  }}
        bind_study_lineage(study, result, self.ledger)
        index_bytes = json.dumps({'results': [result]}).encode('utf-8')
        (self.root / 'result-index.json').write_bytes(index_bytes)
        self.execution['result_indexes'] = [{'path': 'result-index.json', 'sha256': hashlib.sha256(index_bytes).hexdigest()}]
        self.execution['protocol_sha256'] = digest
        self.execution['study_sha256'] = {'S': protocol_digest(study)}
        self.execution['receipts'] = [rb, rt]
        self.execution['candidate_outcomes'] = [{'candidate_id': 'B', 'status': 'run', 'receipt_ids': [rb['id']], 'resource_cost': 1},
                                                {'candidate_id': 'T', 'status': 'retained', 'receipt_ids': [rt['id']], 'resource_cost': 1}]
        self.execution['review'] = {'status': 'passed', 'reviewer': 'reviewer', 'reviewer_task_id': 'review-task', 'author_task_id': 'author-task', 'notes': 'Reviewed comparison and counterexamples'}
        self.execution['closure'] = 'ready'
        bind_run_budget(self.root, self.execution, usage=[prior[1]] if prior else [])
        self.execution['review']['content_sha256'] = protocol_digest({k: v for k, v in self.execution.items() if k != 'review'})
        return prior

    def test_ready_compared_candidate(self):
        self.make_compared_execution()
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['closure'], 'ready')

    def test_value_lineage_requires_review_of_derivation_changes(self):
        self.make_compared_execution()
        path = self.root / 'result-index.json'
        index = json.loads(path.read_text(encoding='utf-8'))
        index['results'][0]['values']['objective']['lineage']['decimals'] = 1
        index['results'][0]['values']['objective']['display'] = '3.0'
        self.execution['result_indexes'] = [self.evidence(path.name, json.dumps(index))]
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('differs from the reviewed study', ' '.join(result['errors']))

    def test_workbook_projection_recomputes_actual_cells_from_receipt(self):
        from openpyxl import Workbook

        self.make_compared_execution()
        index = json.loads((self.root / 'result-index.json').read_text(encoding='utf-8'))
        row = index['results'][0]
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = 'Physical'
        worksheet.append(['row', 'measurement'])
        worksheet.append([1, 10.0])
        worksheet.append([2, 30.0])
        path = self.root / 'result.xlsx'
        workbook.save(path)
        receipt_id = self.studies[0]['candidate_receipt_id']
        row['outputs'].append({'path': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        row['output_lineage'][path.name] = {'kind': 'xlsx_projection', 'sheets': {
            'Physical': {'receipt_id': receipt_id, 'columns': {'row': {'ordinal': True},
                'measurement': {'source': 'physical', 'scale': 1, 'offset': 0, 'decimals': 1}}}}}
        bind_study_lineage(self.studies[0], row, self.ledger)
        self.execution['study_sha256']['S'] = protocol_digest(self.studies[0])
        self.execution['result_indexes'] = [self.evidence('result-index.json', json.dumps(index))]
        self.sign_execution()
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])

        worksheet['B2'] = 999
        workbook.save(path)
        row['outputs'][-1]['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.execution['result_indexes'] = [self.evidence('result-index.json', json.dumps(index))]
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('workbook projection', ' '.join(result['errors']))

    def test_ready_can_retain_winning_baseline_and_reject_challenger(self):
        self.protocol['evaluation']['direction'] = 'max'
        self.make_compared_execution()
        baseline, challenger = self.execution['candidate_outcomes']
        base_receipt, trial_receipt = self.execution['receipts']
        self.assertGreater(base_receipt['metrics']['value'], trial_receipt['metrics']['value'])
        baseline['status'] = 'retained'
        challenger.update(status='rejected', failure_followup={
            'decision': 'stop', 'stop_reason': 'Baseline maximum is higher.',
            'remaining_risk': 'Conclusion applies to the two frozen rows.',
            'budget_evidence': [self.file],
        })
        self.sign_execution()
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['closure'], 'ready')

        reviewed = copy.deepcopy(self.execution)
        for fault, expected in (
            ('failed baseline', 'successful baseline receipt required'),
            ('incomplete comparison', 'unresolved or duplicate result reference'),
            ('unexplained rejection', 'failure requires diagnosis'),
        ):
            with self.subTest(fault=fault):
                self.execution = copy.deepcopy(reviewed)
                if fault == 'failed baseline':
                    self.execution['receipts'][0]['exit_status'] = 1
                elif fault == 'incomplete comparison':
                    self.execution['result_indexes'] = []
                else:
                    self.execution['candidate_outcomes'][1].pop('failure_followup')
                self.sign_execution()
                result = self.readiness()
                self.assertFalse(result['passed'], result)
                self.assertIn(expected, ' '.join(result['errors']))

        from tools.comparison_study import review_digest
        self.execution = copy.deepcopy(reviewed)
        study = self.studies[0]
        study['study_type'] = 'observational'
        study['review']['content_sha256'] = review_digest(study)
        self.execution['study_sha256']['S'] = protocol_digest(study)
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('ready comparison requires a completed intervention', result['errors'])

    def make_prior_failed_pilot(self):
        from tools.experiment_runner import run_candidate

        previous = copy.deepcopy(self.protocol)
        previous['scope']['version'] = 'earlier frozen protocol'
        prior_code = self.evidence('prior-pilot.py', 'raise SystemExit(3)\n')
        command = [sys.executable, '-B', prior_code['path']]
        previous['evaluation']['code'] = [prior_code]
        previous['evaluation']['candidate_argv']['B'] = command
        receipt = run_candidate(self.root, previous, 'B', command, 'prior-output.csv')
        self.assertEqual(receipt['exit_status'], 3)
        self.assertNotEqual(receipt['protocol_sha256'], protocol_digest(self.protocol))
        return receipt, self.evidence('prior-receipt.json', json.dumps(receipt))

    def test_ready_counts_actual_failed_pilot_under_an_earlier_protocol(self):
        receipt, _ = self.make_compared_execution(with_prior=True)
        self.assertLessEqual(receipt['ended_at'], self.execution['receipts'][0]['started_at'])
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])
        expected = receipt['wall_seconds'] + sum(row['wall_seconds'] for row in self.execution['receipts'])
        self.assertAlmostEqual(result['run_budget']['totals']['wall_seconds'], expected)

    def test_protocol_rollover_cannot_reset_an_exhausted_run_cap(self):
        pilot, reference = self.make_compared_execution(with_prior=True)
        earlier = pilot['wall_seconds']
        current = sum(row['wall_seconds'] for row in self.execution['receipts'])
        cap = max(earlier, current) + min(earlier, current) / 2
        bind_run_budget(self.root, self.execution, usage=[reference], constraints={'wall_seconds': cap})
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('run cap', ' '.join(result['errors']))
        self.assertAlmostEqual(result['run_budget']['totals']['wall_seconds'], earlier + current)

    def test_missing_or_unknown_run_accounting_stays_pending(self):
        pilot, reference = self.make_compared_execution(with_prior=True)
        state_path = self.root / 'state.json'
        state_path.unlink()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertEqual(result['run_budget']['status'], 'pending')
        state_path.write_text(json.dumps({'budget': {'user_constraints': {'wall_seconds': 10},
            'observed_usage': [{'protocol': 'previous', 'wall_seconds': 100}]}}), encoding='utf-8')
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertEqual(result['run_budget']['status'], 'pending')
        incomplete = bind_run_budget(self.root, self.execution, usage=[reference])
        incomplete.pop('observed_usage')
        state_path.write_text(json.dumps({'budget': incomplete}), encoding='utf-8')
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('explicit observed_usage', ' '.join(result['errors']))
        bind_run_budget(self.root, self.execution, usage=[reference],
                        constraints={'wall_seconds': 30, 'cpu_seconds': 1})
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertEqual(result['run_budget']['status'], 'pending')
        self.assertIn('cpu_seconds', ' '.join(result['errors']))
        unknown = self.evidence('unknown-duration.json', json.dumps(dict(pilot, wall_seconds=None)))
        bind_run_budget(self.root, self.execution, usage=[unknown])
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertEqual(result['run_budget']['status'], 'pending')
        self.assertIn('wall_seconds must be measured', ' '.join(result['errors']))

    def test_stale_run_budget_or_receipt_cannot_pass(self):
        receipt, reference = self.make_compared_execution(with_prior=True)
        budget = bind_run_budget(self.root, self.execution, usage=[reference])
        self.sign_execution()
        state_path = self.root / 'state.json'
        state_path.write_text(json.dumps({'budget': budget, 'stage': 'audit'}), encoding='utf-8')
        self.assertTrue(self.readiness()['passed'])
        budget['user_constraints']['wall_seconds'] = 20
        state_path.write_text(json.dumps({'budget': budget, 'stage': 'audit'}), encoding='utf-8')
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('stale', ' '.join(result['errors']))
        bind_run_budget(self.root, self.execution, usage=[reference])
        self.sign_execution()
        self.evidence(reference['path'], json.dumps(dict(receipt, wall_seconds=0)))
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('stale', ' '.join(result['errors']))

    def test_substitute_budget_file_cannot_replace_canonical_state(self):
        _, reference = self.make_compared_execution(with_prior=True)
        canonical = bind_run_budget(self.root, self.execution, usage=[reference], constraints={'wall_seconds': .001})
        bind_run_budget(self.root, self.execution)
        alternate = (self.root / 'state.json').read_bytes()
        (self.root / 'alternate-state.json').write_bytes(alternate)
        self.execution['budget_history'] = 'alternate-state.json'
        (self.root / 'state.json').write_text(json.dumps({'budget': canonical}), encoding='utf-8')
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('different state', ' '.join(result['errors']))

    def test_noncanonical_receipt_alias_cannot_enter_run_budget(self):
        _, reference = self.make_compared_execution(with_prior=True)
        bind_run_budget(self.root, self.execution, usage=[dict(reference, path='./prior-receipt.json')])
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('canonical', ' '.join(result['errors']))

    def test_same_receipt_cannot_be_counted_in_history_and_current_execution(self):
        self.make_compared_execution()
        reference = self.evidence('duplicated-receipt.json', json.dumps(self.execution['receipts'][0]))
        bind_run_budget(self.root, self.execution, usage=[reference])
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'], result)
        self.assertIn('duplicate receipt ID', ' '.join(result['errors']))

    def test_ready_rejects_cumulative_wall_budget_with_failed_pilot(self):
        self.make_compared_execution()
        self.assertTrue(self.readiness()['passed'])
        pilot = dict(self.execution['receipts'][1], id='failed-pilot', exit_status=1,
                     wall_seconds=self.protocol['budget']['wall_seconds'], outputs=[], metrics={})
        self.execution['receipts'].append(pilot)
        self.execution['candidate_outcomes'][1]['receipt_ids'].append(pilot['id'])
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'])
        self.assertTrue(any('cumulative wall' in error for error in result['errors']), result)

    def test_ready_comparison_requires_all_critical_claims_to_have_study_coverage(self):
        self.make_compared_execution()
        self.ledger['claims'].append({'claim_id': 'C2', 'critical': True, 'requirement_ids': ['Q2']})
        self.protocol['hypotheses'].append({**self.protocol['hypotheses'][0], 'id': 'H2', 'question_id': 'Q2',
                                           'claim_ids': ['C2'], 'candidate_ids': ['B']})
        self.make_compared_receipts_for_changed_protocol()
        result = self.readiness()
        self.assertFalse(result['passed'])
        self.assertTrue(any('comparison coverage' in error and 'C2' in error for error in result['errors']), result)

    def make_compared_receipts_for_changed_protocol(self):
        from tools.comparison_study import review_digest, ledger_digest
        from tools.experiment_runner import run_candidate
        study = self.studies[0]
        receipts = []
        for candidate, output, field, outcome in (
            ('B', 'base.csv', 'baseline_receipt_id', self.execution['candidate_outcomes'][0]),
            ('T', 'trial.csv', 'candidate_receipt_id', self.execution['candidate_outcomes'][1]),
        ):
            (self.root / output).unlink()
            receipt = run_candidate(self.root, self.protocol, candidate, self.protocol['evaluation']['candidate_argv'][candidate], output)
            receipts.append(receipt)
            study[field] = receipt['id']
            outcome['receipt_ids'] = [receipt['id']]
        study['review'].update(content_sha256=review_digest(study), ledger_sha256=ledger_digest(self.ledger))
        self.execution.update(receipts=receipts, protocol_sha256=protocol_digest(self.protocol),
                              study_sha256={'S': protocol_digest(study)})
        self.sign_execution()

    def test_split_receipts_bind_lineage_and_invalid_sidecar_blocks_ready(self):
        from tools.comparison_study import review_digest, ledger_digest
        self.make_compared_execution()
        ev = self.protocol['evaluation']
        plan = {'folds':[{'id':'f','train':['x'],'test':['a','b'],'inner':[]}]}
        ev['split_plan'] = self.evidence('split.json', json.dumps(plan))
        ev['row_keys'] = ['fold_id', 'sample_id']
        ev['evaluation_set'] = self.evidence('evaluation.csv', 'fold_id,sample_id\nf,a\nf,b\n')
        ev['inputs'] = [self.evidence('input.csv', 'fold_id,sample_id,value,unit,window,feasible\nf,a,2,u,all,true\nf,b,4,u,all,true\n')]
        script = (self.root / 'runner.py').read_text(encoding='utf-8')
        script += "\nimport json\nwith open(sys.argv[2]+'.fit.json','w') as f: json.dump({'folds':[{'id':'f','fit':['x'],'init':[],'inner':[]}]},f)\n"
        ev['code'] = [self.evidence('runner.py', script)]
        self.make_compared_receipts_for_changed_protocol()
        rb, rt = self.execution['receipts']
        self.assertEqual(len(rt['outputs']), 2)
        index = json.loads((self.root / 'result-index.json').read_text(encoding='utf-8'))
        row = index['results'][0]
        row['outputs'] = [rt['outputs'][0]]
        row['output_lineage']['trial.csv']['receipt_id'] = rt['id']
        row['values']['objective']['lineage']['receipt_id'] = rt['id']
        row['values']['physical']['lineage']['receipt_id'] = rt['id']
        row['values']['change']['lineage']['terms'][0]['source']['receipt_id'] = rt['id']
        row['values']['change']['lineage']['terms'][1]['source']['receipt_id'] = rb['id']
        bind_study_lineage(self.studies[0], row, self.ledger)
        self.execution['study_sha256']['S'] = protocol_digest(self.studies[0])
        self.execution['result_indexes'] = [self.evidence('result-index.json', json.dumps(index))]
        self.sign_execution()
        result = self.readiness()
        self.assertTrue(result['passed'], result['errors'])
        # Even rehashing the falsified file cannot make an invalid access declaration usable.
        rt['outputs'][1] = self.evidence('trial.csv.fit.json', json.dumps({'folds':[{'id':'f','fit':['a'],'init':[],'inner':[]}]}))
        self.sign_execution()
        result = self.readiness()
        self.assertFalse(result['passed'])
        self.assertIn('coverage missing', ' '.join(result['errors']))

    def test_ready_cannot_cover_claim_with_two_changed_factors_called_single(self):
        from tools.comparison_study import check_comparison_study
        self.make_compared_execution()
        ev = self.protocol['evaluation']
        ev['candidate_configs']['B']['b'] = 1
        ev['candidate_configs']['T']['b'] = 2
        study = self.studies[0]
        study['baseline']['configuration']['b'] = 1
        study['intervention']['configuration']['b'] = 2
        self.make_compared_receipts_for_changed_protocol()
        self.assertFalse(check_comparison_study(self.root, study, self.ledger)['passed'])
        self.assertFalse(self.readiness()['passed'])
        self.assertIn('coverage missing', ' '.join(self.readiness()['errors']))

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
