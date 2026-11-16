"""Real CSV boundary cases for the machine-learning data route."""
import csv
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MLDataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.rows = [
            ['a', 'u1', '2026-01-01T00:00:00Z', '1', '2', 'train'],
            ['b', 'u2', '2026-01-02T00:00:00Z', '3', '4', 'train'],
            ['c', 'u3', '2026-01-04T00:00:00Z', '5', '6', 'validation'],
            ['d', 'u4', '2026-01-06T00:00:00Z', '7', '8', 'test'],
        ]
        self.contract = {
            'document_type': 'ml-data-contract', 'status': 'ready',
            'task': 'regression', 'data_path': 'data.csv', 'row_id': 'id',
            'target': 'y', 'features': ['x'],
            'feature_availability': {'x': {'available_at_prediction': True, 'basis': 'Measured before outcome'}},
            'split': {'strategy': 'iid', 'column': 'partition', 'group_column': None,
                      'time_column': None, 'gap_seconds': 0},
        }

    def module(self, name='ml_data'):
        path = ROOT / 'tools' / (name + '.py')
        self.assertTrue(path.is_file(), 'Missing ML data pipeline implementation')
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def write(self):
        with (self.root / 'data.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['id', 'entity', 'time', 'x', 'y', 'partition'])
            writer.writerows(self.rows)
        (self.root / 'contract.json').write_text(json.dumps(self.contract), encoding='utf-8')

    def audit(self):
        self.write()
        return self.module().audit(self.root, 'contract.json')

    def test_valid_iid_is_readonly_and_records_input_hash(self):
        self.write()
        before = hashlib.sha256((self.root / 'data.csv').read_bytes()).hexdigest()
        report = self.module().audit(self.root, 'contract.json')
        self.assertTrue(report['passed'])
        self.assertEqual(report['input_sha256'], before)
        self.assertEqual(report['counts'], {'train': 2, 'validation': 1, 'test': 1})
        self.assertEqual(hashlib.sha256((self.root / 'data.csv').read_bytes()).hexdigest(), before)
        self.assertTrue(report['semantic_review_required'])

    def test_group_overlap_is_rejected(self):
        self.contract['split'].update(strategy='group', group_column='entity')
        self.rows[2][1] = 'u1'
        self.assertIn('group_overlap', self.audit()['errors'])

    def test_csv_parquet_audit_parity_for_all_split_strategies(self):
        module = self.module()
        import big_data
        for strategy in ('iid', 'group', 'time'):
            self.contract['data_path'] = 'data.csv'
            self.contract['split'].update(strategy=strategy, group_column='entity' if strategy == 'group' else None,
                                          time_column='time' if strategy == 'time' else None)
            self.write()
            reference = module.audit(self.root, 'contract.json')
            destination = self.root / ('dataset-' + strategy)
            big_data.ingest(self.root / 'data.csv', destination,
                {key: 'str' for key in ('id', 'entity', 'time', 'x', 'y', 'partition')}, batch_rows=1)
            self.contract['data_path'] = destination.name
            (self.root / 'contract.json').write_text(json.dumps(self.contract), encoding='utf-8')
            actual = module.audit(self.root, 'contract.json')
            for key in ('passed', 'counts', 'missing_features', 'errors', 'warnings'):
                self.assertEqual(reference[key], actual[key], (strategy, key))
            (self.root/'workflows').mkdir(exist_ok=True)
            (self.root/'workflows/ml-data.md').write_text('workflow', encoding='utf-8')
            context, _ = module.prepare(self.root, 'solver', ['contract.json'])
            self.assertTrue(context['audit']['passed'])
            self.assertEqual(context['audit']['storage'], 'parquet_shards')

    def test_disjoint_groups_pass(self):
        self.contract['split'].update(strategy='group', group_column='entity')
        self.assertTrue(self.audit()['passed'])

    def test_time_inversion_is_rejected(self):
        self.contract['split'].update(strategy='time', time_column='time')
        self.rows[-1][2] = '2025-01-01T00:00:00Z'
        self.assertIn('time_order_or_gap', self.audit()['errors'])

    def test_time_gap_is_enforced(self):
        self.contract['split'].update(strategy='time', time_column='time', gap_seconds=3 * 86400)
        self.assertIn('time_order_or_gap', self.audit()['errors'])

    def test_ordered_times_pass(self):
        self.contract['split'].update(strategy='time', time_column='time', gap_seconds=86400)
        self.assertTrue(self.audit()['passed'])

    def test_target_and_future_feature_are_rejected(self):
        self.contract['features'] = ['x', 'y']
        self.write()
        with self.assertRaisesRegex(ValueError, 'protected'):
            self.module().audit(self.root, 'contract.json')
        self.contract['features'] = ['x']
        self.contract['feature_availability']['x']['available_at_prediction'] = False
        self.write()
        with self.assertRaisesRegex(ValueError, 'prediction'):
            self.module().audit(self.root, 'contract.json')

    def test_duplicate_id_and_missing_partition_are_rejected(self):
        self.rows[-1][0] = 'a'
        self.rows[-1][-1] = ''
        report = self.audit()
        self.assertIn('duplicate_or_missing_row_id', report['errors'])
        self.assertIn('invalid_partition', report['errors'])

    def test_cross_split_equal_features_require_investigation(self):
        self.rows[-1][3] = '1'
        self.assertIn('cross_split_equal_features_review', self.audit()['warnings'])

    def test_path_escape_and_boolean_gap_are_rejected(self):
        self.contract['data_path'] = '../outside.csv'
        self.write()
        with self.assertRaisesRegex(ValueError, 'outside'):
            self.module().audit(self.root, 'contract.json')
        self.contract['data_path'] = 'data.csv'
        self.contract['split']['gap_seconds'] = True
        self.write()
        with self.assertRaisesRegex(ValueError, 'gap_seconds'):
            self.module().audit(self.root, 'contract.json')

    def test_malformed_csv_and_absent_labels_are_rejected(self):
        self.rows[0].append('extra')
        self.rows[1][4] = ''
        report = self.audit()
        self.assertIn('malformed_csv_row', report['errors'])
        self.assertIn('missing_target', report['errors'])

    def test_route_loads_skills_workflow_and_contract(self):
        mm = self.module('mm')
        self.assertIn('pipeline', inspect.signature(mm.packet).parameters, 'Missing ML route')
        (ROOT / 'runs').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'runs') as folder:
            packet = mm.packet(ROOT, 'data', [], ['examples/ml-data/iid.json'],
                               Path(folder).relative_to(ROOT).as_posix(), pipeline='ml-data')
        self.assertEqual(packet['pipeline']['id'], 'ml-data')
        self.assertTrue(Path(packet['pipeline']['workflow']).is_file())
        self.assertIn('scikit-learn', [s['id'] for s in packet['skills']])
        self.assertIn('exploratory-data-analysis', [s['id'] for s in packet['skills']])
        self.assertEqual(packet['pipeline']['audit']['counts']['train'], 2)

    def test_route_requires_contract_and_correct_role_without_creating_output(self):
        mm = self.module('mm')
        self.assertIn('pipeline', inspect.signature(mm.packet).parameters, 'Missing ML route')
        output = 'runs/ml-invalid-should-not-exist'
        for role, inputs in [('data', []), ('writer', ['examples/ml-data/iid.json'])]:
            with self.assertRaises(ValueError):
                mm.packet(ROOT, role, None, inputs, output, pipeline='ml-data')
        self.assertFalse((ROOT / output).exists())

    def test_solver_is_blocked_but_verifier_can_investigate_failed_audit(self):
        mm = self.module('mm')
        (ROOT / 'runs').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'runs') as folder:
            original_root = self.root
            self.root = Path(folder)
            self.contract['data_path'] = (self.root / 'data.csv').relative_to(ROOT).as_posix()
            self.contract['split'].update(strategy='group', group_column='entity')
            self.rows[-1][1] = 'u1'
            self.write()
            contract_path = (self.root / 'contract.json').relative_to(ROOT).as_posix()
            output = (self.root / 'solver').relative_to(ROOT).as_posix()
            with self.assertRaisesRegex(ValueError, 'structural audit failed'):
                mm.packet(ROOT, 'solver', [], [contract_path], output, pipeline='ml-data')
            self.assertFalse((ROOT / output).exists())
            result = mm.packet(ROOT, 'verifier', [], [contract_path],
                               (self.root / 'verifier').relative_to(ROOT).as_posix(), pipeline='ml-data')
            self.assertFalse(result['pipeline']['audit']['passed'])
            self.assertIn('scikit-learn', [s['id'] for s in result['skills']])
            self.root = original_root

    def test_classification_requires_training_classes_and_known_holdout_labels(self):
        self.contract['task'] = 'classification'
        self.rows[0][4] = self.rows[1][4] = 'no'
        report = self.audit()
        self.assertIn('single_class_training', report['errors'])
        self.assertIn('unseen_target_class', report['errors'])

    def test_timezones_and_strict_boundary_are_required(self):
        self.contract['split'].update(strategy='time', time_column='time')
        self.rows[0][2] = '2026-01-01T00:00:00'
        self.assertIn('invalid_or_timezone_missing_time', self.audit()['errors'])
        self.rows[0][2] = self.rows[2][2]
        self.assertIn('time_order_or_gap', self.audit()['errors'])

    def test_empty_partition_and_missing_group_are_rejected(self):
        self.contract['split'].update(strategy='group', group_column='entity')
        self.rows[2][1] = ''
        self.rows[-1][-1] = 'validation'
        report = self.audit()
        self.assertIn('empty_required_partition', report['errors'])
        self.assertIn('missing_group', report['errors'])

    def test_contract_must_be_ready_with_evidence_basis(self):
        self.contract['status'] = 'draft'
        self.write()
        with self.assertRaisesRegex(ValueError, 'ready'):
            self.module().audit(self.root, 'contract.json')
        self.contract['status'] = 'ready'
        self.contract['feature_availability']['x']['basis'] = ''
        self.write()
        with self.assertRaisesRegex(ValueError, 'basis'):
            self.module().audit(self.root, 'contract.json')

    def test_malformed_header_has_structured_error_type(self):
        self.write()
        (self.root / 'data.csv').write_text('"unterminated header', encoding='utf-8')
        error = None
        try:
            self.module().audit(self.root, 'contract.json')
        except Exception as caught:
            error = caught
        self.assertIsInstance(error, ValueError)
        self.assertIn('CSV parsing failed', str(error))


if __name__ == '__main__':
    unittest.main()
