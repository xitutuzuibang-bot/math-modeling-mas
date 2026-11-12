import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
import test_runtime

ROOT = Path(__file__).resolve().parents[1]
from tools import paper_reference

class ReferencePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_runtime.RuntimeTests.setUpClass()

    def setUp(self):
        self.fixture = test_runtime.RuntimeTests(methodName='test_unassigned_skill_is_rejected')
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.mm, self.root = self.fixture.mm, self.fixture.root

    def write_json(self, path, obj):
        self.fixture.write_json(path, obj)

    def test_policy_filters_and_state_cannot_downgrade(self):
        registry = self.mm.read_json(self.root, 'registry/agents.json')
        guides = ['docs/classic-paper-transfer.md', 'references/style-study/format-profile.md', 'system/skill-protocol.md']
        for name in guides[:2]:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('synthetic', encoding='utf-8')
        registry['agents'][0]['reference_guides'] = guides
        self.write_json('registry/agents.json', registry)
        standard = self.mm.packet(self.root, 'solver', None, [], 'runs/a/out')
        self.assertEqual(standard['reference_policy'], 'standard')
        self.assertEqual(len(standard['reference_guides']), 3)
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            explicit = self.mm.packet(self.root, 'solver', None, [], 'before-state', run_root=run, reference_policy='official_and_methods')
            self.assertEqual(explicit['reference_policy'], 'official_and_methods')
            (run/'state.json').write_text(json.dumps({'reference_policy': 'official_and_methods'}))
            (run/'raw.txt').write_text('synthetic data')
            for explicit in (None, 'standard', 'official_and_methods'):
                result = self.mm.packet(self.root, 'solver', None, ['raw.txt'], 'out', run_root=run, reference_policy=explicit)
                self.assertEqual(result['reference_policy'], 'official_and_methods')
                self.assertEqual(result['reference_guides'], [str(self.root/'system/skill-protocol.md')])
                self.assertNotIn('Historical examples', result['instructions'])
                self.assertEqual(result['inputs'], [str(run/'raw.txt')])
            cmd = [sys.executable, str(test_runtime.TOOL), '--root', str(self.root), 'packet', 'solver', '--run-root', str(run), '--input', 'raw.txt', '--output', 'cli', '--reference-policy', 'official_and_methods']
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(json.loads(proc.stdout)['reference_policy'], 'official_and_methods')

    def test_shortlist_disabled_before_catalog_read_and_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            result = paper_reference.shortlist(directory, ['synthetic'], reference_policy='official_and_methods')
            self.assertEqual(result['status'], 'disabled')
            self.assertEqual(result['papers'], [])
            proc = subprocess.run([sys.executable, str(ROOT/'tools/paper_reference.py'), '--root', directory, '--tags', 'synthetic', '--reference-policy', 'official_and_methods'], capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(json.loads(proc.stdout)['papers'], [])
            (Path(directory)/'state.json').write_text(json.dumps({'reference_policy': 'official_and_methods'}))
            self.assertEqual(paper_reference.shortlist(directory, ['synthetic'], reference_policy='standard', run_root=directory)['status'], 'disabled')

class RegistryPolicyTests(unittest.TestCase):
    def test_all_registered_forbidden_guides_are_filtered(self):
        from tools.reference_policy import exemplar_guide
        registry = json.loads((ROOT/'registry/agents.json').read_text(encoding='utf-8'))
        all_guides = [g for agent in registry['agents'] for g in agent.get('reference_guides', [])]
        forbidden = [g for g in all_guides if g.startswith('docs/classic-paper-') or g.startswith('references/style-study/')]
        self.assertTrue(forbidden)
        self.assertTrue(all(exemplar_guide(g) for g in forbidden))
        self.assertFalse(exemplar_guide('docs/revision-learning.md'))
