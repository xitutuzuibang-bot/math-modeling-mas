import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import paper_reference as p


class PaperReferenceTests(unittest.TestCase):
    def test_routes_by_mechanism_without_inventing_reading(self):
        result = p.shortlist(ROOT, ['thermal', 'calibration'])
        self.assertEqual(result['papers'][0]['id'], '2020-A070')
        self.assertEqual(result['status'], 'shortlist_only')
        self.assertTrue(all(x['review_scope'] == 'selected_pages' for x in result['papers']))
        self.assertEqual(p.shortlist(ROOT, ['unknown'])['papers'], [])

    def test_rejects_false_page_provenance(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tests') as directory:
            root = Path(directory)
            (root/'references/style-study').mkdir(parents=True)
            data = json.loads((ROOT/'references/style-study/classic-papers.json').read_text(encoding='utf-8'))
            data['papers'] = data['papers'][:1]
            row = data['papers'][0]
            row['notes'] = 'notes.md'
            (root/'notes.md').write_text('fixture')
            row['studied_pages'].append(999)
            (root/'references/style-study/classic-papers.json').write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'page'):
                p.shortlist(root, ['thermal'])

    def test_no_silent_zero_or_boolean_limits(self):
        for limit in (0, True, 7):
            with self.assertRaises(ValueError):
                p.shortlist(ROOT, ['thermal'], limit)
