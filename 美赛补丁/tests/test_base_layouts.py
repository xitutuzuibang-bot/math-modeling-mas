"""Exercise the package trust checks against real Git trees and status."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters import base_bridge


class BaseLayoutTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        self.git('init', '-q')
        self.base = self.repo / '主系统'
        (self.base / 'registry').mkdir(parents=True)
        (self.base / 'tools').mkdir()
        (self.base / 'tools/mm.py').write_bytes(b'# synthetic structure; validation isolated below\n')
        file_lock, skill_lock = b'file pin', b'skill pin'
        (self.base / 'registry/file-lock.json').write_bytes(file_lock)
        (self.base / 'registry/skills.json').write_bytes(skill_lock)
        self.commit()
        self.original_tree = self.git('rev-parse', 'HEAD:主系统')
        overrides = patch.multiple(
            base_bridge, create=True, EXPECTED_SYSTEM_TREE=self.original_tree,
            EXPECTED_FILE_LOCK=sha256(file_lock).hexdigest(), EXPECTED_SKILL_LOCK=sha256(skill_lock).hexdigest(),
            load_base_module=lambda *_: SimpleNamespace(validate=lambda _: []),
        )
        overrides.start()
        self.addCleanup(overrides.stop)

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), *args], check=True, capture_output=True,
                              encoding='utf-8', errors='replace').stdout.strip()

    def commit(self):
        self.git('add', '--all')
        self.git('-c', 'user.name=Test runner', '-c', 'user.email=tests@example.invalid',
                 'commit', '-qm', 'Fixture snapshot')

    def test_clean_nested_release_reports_actual_commit_and_system_tree(self):
        result = base_bridge.verify_base(self.base)
        self.assertTrue(result['passed'], result)
        self.assertEqual(result['commit'], self.git('rev-parse', 'HEAD'))
        self.assertEqual(result['system_tree'], self.original_tree)
        result = base_bridge.verify_base(self.base, expected_commit='0' * 40)
        self.assertFalse(result['passed'], result)
        self.assertIn('commit', result['errors'][0])

    def test_current_tree_must_stay_clean_and_match_reviewed_subtree(self):
        (self.base / 'tools/mm.py').write_bytes(b'# changed\n')
        dirty = base_bridge.verify_base(self.base)
        self.assertFalse(dirty['passed'], dirty)
        self.assertIn('working tree', dirty['errors'][0])

        self.commit()
        changed = base_bridge.verify_base(self.base)
        self.assertFalse(changed['passed'], changed)
        self.assertIn('system tree', changed['errors'][0])

    def test_identical_reviewed_subtree_in_wrong_location_is_rejected(self):
        wrong = self.repo / 'other'
        self.base.rename(wrong)
        self.commit()
        self.assertEqual(self.git('rev-parse', 'HEAD:other'), self.original_tree)
        result = base_bridge.verify_base(wrong)
        self.assertFalse(result['passed'], result)
        self.assertIn('layout', result['errors'][0])


if __name__ == '__main__':
    unittest.main()
