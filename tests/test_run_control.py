import sys
from pathlib import Path
import tempfile
import unittest
import json
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import run_control as c

class ControlTests(unittest.TestCase):
    def test_recompute_and_stale_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / 'comparison.csv'
            data.write_text('observed,reference\n2,2\n3.01,3\n', encoding='utf-8')
            gate = c.compare(root, 'comparison.csv', atol=.02, rtol=0)
            self.assertTrue(gate['passed'])
            state = {'stage': 'baseline'}
            self.assertEqual(c.transition(root, state, 'solving', gate)['stage'], 'solving')
            with self.assertRaises(ValueError):
                c.transition(root, state, 'delivery', gate)
            data.write_text('observed,reference\n4,2\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'stale'):
                c.transition(root, state, 'solving', gate)
            self.assertFalse(c.compare(root, 'comparison.csv', atol=.02, rtol=0)['passed'])

    def test_nonfinite_and_empty_evidence_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for value in ('observed,reference\n', 'observed,reference\nNaN,2\n'):
                (root / 'x.csv').write_text(value, encoding='utf-8')
                with self.assertRaises(ValueError):
                    c.compare(root, 'x.csv', atol=.1, rtol=0)

    def test_transitive_invalidation(self):
        state = {'artifacts': [{'id': 'data', 'dependencies': ['raw'], 'status': 'passed'},
                              {'id': 'model', 'dependencies': ['data'], 'status': 'passed'},
                              {'id': 'abstract', 'dependencies': ['model'], 'status': 'passed'}]}
        changed = c.invalidate(state, ['raw'])
        self.assertEqual([x['status'] for x in changed['artifacts']], ['stale']*3)
        changed = c.invalidate(state, ['model'])
        self.assertEqual([x['status'] for x in changed['artifacts']], ['passed','stale','stale'])

    def test_declared_pass_without_recomputable_evidence_is_rejected(self):
        from quality_gates import check_verifications
        row = {'claim_id':'C1','tier':'independent_method','shares_main_rhs':False,'status':'passed','method':'comparison'}
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(check_verifications([row], ['C1'], root=directory)['passed'])

    def test_release_cannot_use_v3(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'bundle.json').write_text(json.dumps({'schema_version': 3}), encoding='utf-8')
            gate = {'kind': 'delivery', 'path': 'bundle.json', 'sha256': c.sha256(root/'bundle.json')}
            with self.assertRaisesRegex(ValueError, 'v5'):
                c.transition(root, {'stage': 'audit'}, 'delivery', gate)

    def test_valid_historical_v4_cannot_advance_delivery(self):
        from test_delivery_v4 import build_valid_bundle
        from quality_gates import check_delivery_bundle
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = build_valid_bundle(root)
            self.assertTrue(check_delivery_bundle(root, bundle, allow_legacy=True)['passed'])
            gate = {'kind': 'delivery', 'path': 'bundle.json', 'sha256': c.sha256(root/'bundle.json')}
            with self.assertRaisesRegex(ValueError, 'v5'):
                c.transition(root, {'stage': 'audit'}, 'delivery', gate)

if __name__ == '__main__': unittest.main()
