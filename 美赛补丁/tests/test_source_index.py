import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest


PATCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PATCH))

from adapters.profile import check_profile, load_profile


class SourceIndexTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile(PATCH / 'profiles/shuwei-2026-autumn.json')
        self.index_path = PATCH / 'requirements/sources/index.json'

    def test_index_names_sources_without_local_paths(self):
        index = json.loads(self.index_path.read_text(encoding='utf-8'))
        self.assertEqual(index['schema_version'], 2)
        self.assertEqual(set(index['sources']), {'R', 'F', 'C', 'AI', 'T'})
        for source in index['sources'].values():
            self.assertNotIn('user_path', source)
            self.assertRegex(source['sha256'], r'^[0-9a-f]{64}$')
            self.assertTrue(source.get('url') or source.get('acquisition') == 'participant_copy')

    def test_missing_originals_give_setup_instructions(self):
        with tempfile.TemporaryDirectory() as temp:
            sources = Path(temp)
            shutil.copyfile(self.index_path, sources / 'index.json')
            report = check_profile(self.profile, sources)
        self.assertFalse(report['passed'])
        self.assertEqual(len(report['errors']), 5, report)
        self.assertTrue(all('See requirements/sources/SOURCE-SETUP.md' in error
                            for error in report['errors']), report)

    def test_wrong_original_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            sources = Path(temp)
            shutil.copyfile(self.index_path, sources / 'index.json')
            (sources / 'paper-format-2026-autumn.pdf').write_bytes(b'not the indexed original')
            report = check_profile(self.profile, sources)
        self.assertFalse(report['passed'])
        self.assertIn('F: SHA-256 mismatch for paper-format-2026-autumn.pdf', report['errors'])
