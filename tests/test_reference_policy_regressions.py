import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import test_runtime

ROOT = Path(__file__).resolve().parents[1]

class IsolationTests(unittest.TestCase):
    def test_package_and_file_loaders_do_not_modify_sys_path(self):
        code = '''import sys, importlib.util
before = list(sys.path)
import tools.paper_reference, tools.mm
assert sys.path == before, (before, sys.path)
for name in ("mm", "paper_reference"):
    spec = importlib.util.spec_from_file_location("isolated_" + name, "tools/" + name + ".py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
assert sys.path == before, (before, sys.path)
'''
        proc = subprocess.run([sys.executable, '-B', '-c', code], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

class AliasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_runtime.RuntimeTests.setUpClass()

    def setUp(self):
        self.fixture = test_runtime.RuntimeTests(methodName='test_unassigned_skill_is_rejected')
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.mm, self.root = self.fixture.mm, self.fixture.root

    def test_internal_state_inherits_for_equivalent_output_paths(self):
        run = self.root/'runs'/'synthetic'
        run.mkdir(parents=True)
        (run/'state.json').write_text(json.dumps({'reference_policy': 'official_and_methods'}))
        for output in ('runs/synthetic/tasks/a', 'sub/../runs/synthetic/tasks/b', str(run/'tasks'/'c')):
            for explicit in (None, 'standard'):
                with self.subTest(output=output, explicit=explicit):
                    packet = self.mm.packet(self.root, 'solver', None, [], output, reference_policy=explicit)
                    self.assertEqual(packet['reference_policy'], 'official_and_methods')

    def test_alias_guides_are_canonicalized_before_filtering(self):
        for name in ('docs/classic-paper-transfer.md', 'references/style-study/format-profile.md'):
            path = self.root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('synthetic guide')
        registry = self.mm.read_json(self.root, 'registry/agents.json')
        registry['agents'][0]['reference_guides'] = ['./docs/classic-paper-transfer.md', 'docs/../references/style-study/format-profile.md', 'system/skill-protocol.md']
        self.fixture.write_json('registry/agents.json', registry)
        packet = self.mm.packet(self.root, 'solver', None, [], 'runs/a/out', reference_policy='official_and_methods')
        self.assertEqual(packet['reference_guides'], [str(self.root/'system/skill-protocol.md')])

    def test_cli_explicit_policy_without_state_and_inherited_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            base = [sys.executable, str(test_runtime.TOOL), '--root', str(self.root), 'packet', 'solver', '--run-root', str(run), '--output', 'out']
            for args in (['--reference-policy', 'official_and_methods'],):
                proc = subprocess.run(base + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(json.loads(proc.stdout)['reference_policy'], 'official_and_methods')
            (run/'state.json').write_text(json.dumps({'reference_policy':'official_and_methods'}))
            proc = subprocess.run(base + ['--reference-policy', 'standard'], capture_output=True, text=True, encoding='utf-8', errors='replace')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(json.loads(proc.stdout)['reference_policy'], 'official_and_methods')


