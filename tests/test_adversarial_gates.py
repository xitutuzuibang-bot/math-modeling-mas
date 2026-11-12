"""Adversarial contracts: malicious manifests must fail without crashing."""
import copy
import math
from pathlib import Path
import sys
import unittest
import json
import subprocess
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import quality_gates as g


class AdversarialTests(unittest.TestCase):
    def test_wrong_root_types_across_all_manifest_gates(self):
        checks = [lambda x: g.check_requirements('.', x), g.check_assumptions,
                  lambda x: g.check_result_index('.', x), lambda x: g.check_claim_ledger('.', x),
                  lambda x: g.check_innovation_decision('.', x), lambda x: g.check_official_format('.', x),
                  lambda x: g.check_figure_argument('.', x), lambda x: g.check_delivery_bundle('.', x)]
        for i, checker in enumerate(checks):
            for payload in (None, True, 7, 'passed', []):
                with self.subTest(check=i, payload=payload):
                    self.assertFalse(checker(payload)['passed'])

    def test_cli_cannot_silently_downgrade_to_legacy(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root / 'tests') as directory:
            manifest = Path(directory) / 'bundle.json'
            manifest.write_text('{}', encoding='utf-8')
            run = subprocess.run([sys.executable, str(root / 'tools/quality_gates.py'), 'delivery',
                                  str(manifest), '--root', directory], capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertTrue(any('schema_version' in e for e in json.loads(run.stdout)['errors']))

    def test_malformed_manifest_matrix_returns_structured_failure(self):
        attacks = [None, [], True, 7, 'passed', {'claims': None}, {'claims': [None]},
                   {'claims': [False]}, {'claims': [{}]}, {'claims': [{'critical': False}]}]
        for payload in attacks:
            with self.subTest(payload=payload):
                result = g.check_claim_ledger('.', payload)
                self.assertFalse(result['passed'])
                self.assertTrue(result['errors'])

    def test_nonfinite_assumption_comparisons_never_pass(self):
        for value in (float('nan'), float('inf'), -float('inf'), True, '0.1', None):
            for field in ('model_delta', 'numerical_error'):
                item = {'assumptions': [{'id': 'A1', 'statement': 'constant', 'basis': 'fixture',
                    'affects': ['C1'], 'risk': 'high', 'probe': {'status': 'done', 'model_delta': 1.,
                    'numerical_error': .01, 'units': 's', 'method': 'paired comparison'}}]}
                item['assumptions'][0]['probe'][field] = value
                with self.subTest(value=value, field=field):
                    self.assertFalse(g.check_assumptions(item)['passed'])

    def test_fake_version_cannot_select_legacy_profile(self):
        for version in (None, False, 0, -1, '2', [], {}, 5, float('nan')):
            with self.subTest(version=version):
                result = g.check_delivery_bundle('.', {'schema_version': version})
                self.assertFalse(result['passed'])
                self.assertTrue(any('schema_version' in e for e in result['errors']))

    def test_duplicate_result_ids_are_rejected(self):
        row = {'claim_id': 'C1', 'status': 'passed', 'dependencies': [], 'outputs': []}
        result = g.check_result_index('.', {'results': [row, copy.deepcopy(row)]})
        self.assertTrue(any('duplicate' in e for e in result['errors']))

    def test_all_noncritical_claims_cannot_disable_core_checks(self):
        result = g.check_claim_ledger('.', {'claims': [{'claim_id': 'C1', 'critical': False}]})
        self.assertFalse(result['passed'])

    def test_unknown_risk_does_not_disable_assumption_probe(self):
        for risk in ('HIGH', 'passed', '', None, False):
            item = {'assumptions': [{'id': 'A1', 'statement': 'constant', 'basis': 'fixture',
                                    'affects': ['C1'], 'risk': risk}]}
            with self.subTest(risk=risk):
                self.assertFalse(g.check_assumptions(item)['passed'])


if __name__ == '__main__':
    unittest.main()
