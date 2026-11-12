import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from tools.experiment_runner import run_candidate, validate_receipt, aggregate_metric
except ImportError:
    run_candidate = validate_receipt = aggregate_metric = None


class ExperimentRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'set.csv').write_text('id\na\nb\n', encoding='utf-8')
        (self.root / 'input.csv').write_text('id,value,unit,window,feasible\na,2,u,all,true\nb,4,u,all,true\n', encoding='utf-8')
        (self.root / 'run.py').write_text('import shutil,sys\nshutil.copyfile(sys.argv[1],sys.argv[2])\n', encoding='utf-8')
        self.protocol = {'evaluation': {'evaluation_set': self.record('set.csv'), 'row_keys': ['id'],
            'metric': 'value', 'units': 'u', 'window': 'all', 'aggregation': 'sum',
            'candidate_configs': {'B': {'method': 'base'}}, 'inputs': [self.record('input.csv')],
            'code': [self.record('run.py')]}, 'candidates': [{'id': 'B'}], 'budget': {'wall_seconds': 5}}

    def record(self, name):
        return {'path': name, 'sha256': hashlib.sha256((self.root / name).read_bytes()).hexdigest()}

    def command(self, args):
        self.protocol['evaluation']['candidate_argv'] = {'B': args}
        return run_candidate(self.root, self.protocol, 'B', args, 'out.csv')

    def run_it(self):
        self.assertIsNotNone(run_candidate, 'experiment runner must exist')
        return self.command([sys.executable, 'run.py', 'input.csv', 'out.csv'])

    def test_metrics_recomputed_not_trusted(self):
        r = self.run_it()
        self.assertTrue(validate_receipt(self.root, r, self.protocol)['passed'])
        r['metrics']['value'] = 7
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])
        self.assertEqual(aggregate_metric(self.root, 'out.csv', 'value', 'sum'), 6)

    def test_nonzero_exit_no_success(self):
        r = self.command([sys.executable, '-c', 'raise SystemExit(2)']) if run_candidate else self.run_it()
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_timeout_no_success(self):
        self.protocol['budget']['wall_seconds'] = 0.1
        r = self.command([sys.executable, '-c', 'import time; time.sleep(2)']) if run_candidate else self.run_it()
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_changed_input_stales_receipt(self):
        r = self.run_it()
        (self.root / 'input.csv').write_text('changed', encoding='utf-8')
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def check_bad_rows(self, data):
        (self.root / 'input.csv').write_text(data, encoding='utf-8')
        self.protocol['evaluation']['inputs'] = [self.record('input.csv')]
        r = self.run_it()
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_non_temporal_evaluation_needs_no_window_column(self):
        (self.root / 'input.csv').write_text('id,value,unit,feasible\na,2,u,true\nb,4,u,true\n', encoding='utf-8')
        self.protocol['evaluation']['inputs'] = [self.record('input.csv')]
        self.protocol['evaluation']['window'] = 'not_applicable'
        r = self.run_it()
        self.assertTrue(validate_receipt(self.root, r, self.protocol)['passed'])
        self.assertEqual(aggregate_metric(self.root, 'out.csv', 'value', 'mean'), 3)
        self.assertEqual(aggregate_metric(self.root, 'out.csv', 'value', 'max'), 4)

    def test_reviewed_evaluator_script_is_executed_and_bound(self):
        script = "import csv,sys\nwith open(sys.argv[1], newline='') as f: rows=list(csv.DictReader(f))\nfor row in rows: row['value']=str(float(row['value']) ** 2)\nwith open(sys.argv[2], 'w', newline='') as f:\n w=csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)\n"
        (self.root / 'evaluate.py').write_text(script, encoding='utf-8')
        evaluator = self.record('evaluate.py')
        self.protocol['evaluation']['code'] = [evaluator]
        review = {'status': 'passed', 'reviewer': 'reviewer', 'reviewer_task_id': 'review', 'author_task_id': 'author',
                  'notes': 'Checked squared metric', 'script_sha256': evaluator['sha256'],
                  'metric': 'value', 'aggregation': 'sum'}
        (self.root / 'evaluator-review.json').write_text(json.dumps(review), encoding='utf-8')
        self.protocol['evaluation']['metric_computation'] = 'custom'
        self.protocol['evaluation']['evaluator'] = {'script': evaluator,
            'review': self.record('evaluator-review.json')}
        r = self.command([sys.executable, 'evaluate.py', 'input.csv', 'out.csv'])
        self.assertTrue(validate_receipt(self.root, r, self.protocol)['passed'])
        self.assertEqual(r['metrics']['value'], 20)
        (self.root / 'evaluator-review.json').write_text('{}', encoding='utf-8')
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_declared_custom_metric_requires_reviewed_script(self):
        self.protocol['evaluation']['metric_computation'] = 'custom'
        with self.assertRaises(ValueError):
            self.run_it()

    def test_unreviewed_evaluator_is_rejected(self):
        self.protocol['evaluation']['evaluator'] = {'script': self.record('run.py'), 'review': self.record('input.csv')}
        with self.assertRaises(ValueError):
            self.run_it()

    def test_output_alias_does_not_remove_frozen_files(self):
        for name in ('./input.csv', './set.csv', './run.py', 'INPUT.CSV'):
            if name == 'INPUT.CSV' and sys.platform != 'win32':
                continue
            before = {p: (self.root / p).read_bytes() for p in ('input.csv', 'set.csv', 'run.py')}
            args = [sys.executable, 'run.py', 'input.csv', name]
            self.protocol['evaluation']['candidate_argv'] = {'B': args}
            with self.subTest(name=name), self.assertRaises(ValueError):
                run_candidate(self.root, self.protocol, 'B', args, name)
            self.assertEqual(before, {p: (self.root / p).read_bytes() for p in before})

    def test_review_and_nested_manifest_cannot_be_output(self):
        (self.root / 'config.json').write_text('{}', encoding='utf-8')
        self.protocol['evaluation']['extra_manifest'] = self.record('config.json')
        for name in ('./config.json', './input.csv'):
            args = [sys.executable, 'run.py', 'input.csv', name]
            self.protocol['evaluation']['candidate_argv'] = {'B': args}
            with self.subTest(name=name), self.assertRaises(ValueError):
                run_candidate(self.root, self.protocol, 'B', args, name)
            self.assertTrue((self.root / name).exists())
        review = {'status': 'passed', 'reviewer': 'reviewer', 'reviewer_task_id': 'review',
                  'author_task_id': 'author', 'notes': 'checked', 'script_sha256': self.record('run.py')['sha256'],
                  'metric': 'value', 'aggregation': 'sum'}
        (self.root / 'review.json').write_text(json.dumps(review), encoding='utf-8')
        self.protocol['evaluation']['evaluator'] = {'script': self.record('run.py'), 'review': self.record('review.json')}
        args = [sys.executable, 'run.py', 'input.csv', './review.json']
        self.protocol['evaluation']['candidate_argv'] = {'B': args}
        with self.assertRaises(ValueError):
            run_candidate(self.root, self.protocol, 'B', args, './review.json')
        self.assertEqual(json.loads((self.root / 'review.json').read_text()), review)

    def test_log_collision_preserves_frozen_file_and_output(self):
        (self.root / 'out.csv').write_text('existing output', encoding='utf-8')
        (self.root / 'out.csv.fixed.stdout.log').write_text('frozen log', encoding='utf-8')
        self.protocol['evaluation']['extra_manifest'] = self.record('out.csv.fixed.stdout.log')
        with patch('tools.experiment_runner.uuid.uuid4') as token:
            token.return_value.hex = 'fixed'
            with self.assertRaises(ValueError): self.run_it()
        self.assertEqual((self.root / 'out.csv').read_text(), 'existing output')
        self.assertEqual((self.root / 'out.csv.fixed.stdout.log').read_text(), 'frozen log')

    def test_malformed_csv_returns_failure_and_next_run_succeeds(self):
        (self.root / 'bad.csv').write_text('id,value,unit,window,feasible\na,"unterminated', encoding='utf-8')
        ev = self.protocol['evaluation']
        ev['inputs'] = [self.record('input.csv'), self.record('bad.csv')]
        self.protocol['candidates'].append({'id': 'T'})
        ev['candidate_configs']['T'] = {'method': 'challenger'}
        ev['candidate_argv'] = {'B': [sys.executable, 'run.py', 'bad.csv', 'bad-out.csv'],
                                'T': [sys.executable, 'run.py', 'input.csv', 'good-out.csv']}
        failed = run_candidate(self.root, self.protocol, 'B', ev['candidate_argv']['B'], 'bad-out.csv')
        self.assertFalse(validate_receipt(self.root, failed, self.protocol)['passed'])
        success = run_candidate(self.root, self.protocol, 'T', ev['candidate_argv']['T'], 'good-out.csv')
        self.assertTrue(validate_receipt(self.root, success, self.protocol)['passed'])
        self.assertFalse(validate_receipt(self.root, failed, self.protocol)['passed'])

    def test_malformed_csv_validation_fails_closed(self):
        r = self.run_it()
        (self.root / 'out.csv').write_text('id,value\na,"unterminated', encoding='utf-8')
        r['outputs'] = [self.record('out.csv')]
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_evaluator_requires_passed_review(self):
        review = {'reviewer': 'reviewer', 'reviewer_task_id': 'review', 'author_task_id': 'author',
                  'notes': 'checked', 'script_sha256': self.record('run.py')['sha256'],
                  'metric': 'value', 'aggregation': 'sum'}
        for status in (None, 'pending', 'rejected'):
            if status is not None: review['status'] = status
            (self.root / 'review.json').write_text(json.dumps(review), encoding='utf-8')
            self.protocol['evaluation']['evaluator'] = {'script': self.record('run.py'), 'review': self.record('review.json')}
            with self.subTest(status=status), self.assertRaises(ValueError): self.run_it()

    def test_output_nan(self):
        self.check_bad_rows('id,value,unit,window,feasible\na,nan,u,all,true\nb,4,u,all,true\n')

    def test_missing_evaluation_row(self):
        self.check_bad_rows('id,value,unit,window,feasible\na,2,u,all,true\n')

    def test_duplicate_evaluation_key(self):
        self.check_bad_rows('id,value,unit,window,feasible\na,2,u,all,true\na,4,u,all,true\n')

    def test_wrong_unit_or_window(self):
        for row in ('a,2,x,all,true', 'a,2,u,other,true'):
            self.check_bad_rows('id,value,unit,window,feasible\n' + row + '\nb,4,u,all,true\n')

    def test_infeasible_rows_exclude_ranking(self):
        self.check_bad_rows('id,value,unit,window,feasible\na,2,u,all,false\nb,4,u,all,true\n')

    def test_posthoc_revision_exploratory(self):
        r = self.run_it()
        changed = copy.deepcopy(self.protocol)
        changed['evaluation']['metric'] = 'new'
        self.assertFalse(validate_receipt(self.root, r, changed)['passed'])

    def test_future_feature_rejected(self):
        self.protocol['evaluation']['causal_times'] = [{'feature_available_at': '2025-01-02T00:00:00+00:00',
            'prediction_at': '2025-01-01T00:00:00+00:00', 'label_start': '2025-01-03T00:00:00+00:00'}]
        r = self.run_it()
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_unfrozen_command_cannot_rank(self):
        r = self.run_it()
        r['argv'].append('unfrozen')
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_different_conditions_no_ranking(self):
        r = self.run_it()
        r['configuration']['method'] = 'unfrozen'
        self.assertFalse(validate_receipt(self.root, r, self.protocol)['passed'])

    def test_unbound_or_mismatched_comparison_cannot_rank(self):
        from tools.comparison_study import check_execution_binding
        base = self.run_it()
        study = {'baseline_id': 'B', 'candidate_id': 'B', 'baseline_receipt_id': base['id'],
                 'candidate_receipt_id': base['id'], 'baseline': {'configuration': {'method': 'base'}},
                 'intervention': {'configuration': {'method': 'changed'}}}
        self.assertFalse(check_execution_binding(self.root, study, self.protocol, [base])['passed'])

if __name__ == '__main__':
    unittest.main()
