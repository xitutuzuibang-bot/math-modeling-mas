import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import test_writing_pipeline as writing
import test_reasoning_depth as reasoning


class ExternalRunRootTests(unittest.TestCase):
    def setUp(self):
        self.package = writing.WritingPipelineTests()
        self.package.setUp()
        self.mm, self.root = self.package.mm, self.package.root
        registry = self.mm.read_json(self.root, 'registry/agents.json')
        registry['agents'][0]['requires_research_review'] = True
        self.package.write('registry/agents.json', registry)
        self.temp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.temp.name) / 'independent'
        self.run_dir.mkdir()
        sample = reasoning.ReasoningDepthTests()
        sample.setUp()
        self.addCleanup(sample.tearDown)
        (self.run_dir / 'analysis.txt').write_bytes((sample.root / 'analysis.txt').read_bytes())
        self.write('dossier.json', sample.dossier)
        self.write('ledger.json', sample.ledger)
        self.write('outline.json', {'document_type': 'paper-outline', 'status': 'ready',
            'sections': [{'title': 'Model', 'purpose': 'explain', 'requirement_ids': ['Q1']}],
            'research_review': {'run_root': '.', 'dossier': 'dossier.json', 'ledger': 'ledger.json'}})
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.package.tearDown)

    def write(self, name, obj):
        (self.run_dir / name).write_text(json.dumps(obj), encoding='utf-8')

    def packet(self, inputs=None, output='writer'):
        return self.mm.packet(self.root, 'writer', None, inputs or ['outline.json'], output, run_root=self.run_dir)

    def test_external_review_and_output_use_same_explicit_root(self):
        packet = self.packet()
        self.assertEqual(packet['outline'], str(self.run_dir / 'outline.json'))
        self.assertEqual(packet['output'], str(self.run_dir / 'writer'))
        self.assertIn(str(self.run_dir / 'dossier.json'), packet['inputs'])

    def test_cli_external_root(self):
        result = subprocess.run([sys.executable, str(writing.TOOL), '--root', str(self.root), 'packet', 'writer',
                                 '--run-root', str(self.run_dir), '--input', 'outline.json', '--output', 'writer'],
                                capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['output'], str(self.run_dir / 'writer'))

    def test_reject_escape_and_other_review_root_before_output(self):
        for inputs, output in [(['../outside.json'], 'writer'), (['outline.json'], '../escape'),
                               (['outline.json'], '.')]:
            with self.subTest(inputs=inputs, output=output), self.assertRaises(ValueError):
                self.packet(inputs, output)
        outline = json.loads((self.run_dir / 'outline.json').read_text())
        outline['research_review']['run_root'] = '..'
        self.write('outline.json', outline)
        with self.assertRaises(ValueError):
            self.packet()
        self.assertFalse((self.run_dir / 'writer').exists())

    def test_reject_package_overlap_and_review_file_escape(self):
        for run_root in (self.root, self.root.parent, self.root / 'runs'):
            with self.subTest(run_root=run_root), self.assertRaisesRegex(ValueError, 'separate'):
                self.mm.packet(self.root, 'writer', None, ['outline.json'], 'writer', run_root=run_root)
        outline = json.loads((self.run_dir / 'outline.json').read_text())
        outline['research_review']['dossier'] = '../dossier.json'
        self.write('outline.json', outline)
        with self.assertRaises(ValueError):
            self.packet()
        self.assertFalse((self.run_dir / 'writer').exists())

    def test_review_evidence_hash_still_checked(self):
        (self.run_dir / 'analysis.txt').write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'research review failed'):
            self.packet()
        self.assertFalse((self.run_dir / 'writer').exists())

    def test_external_root_requires_opt_in(self):
        with self.assertRaises(ValueError):
            self.mm.packet(self.root, 'writer', None, [str(self.run_dir / 'outline.json')], str(self.run_dir / 'writer'))


if __name__ == '__main__':
    unittest.main()

