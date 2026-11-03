import sys
import hashlib
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import paper_budget
import fitz


class PaperBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        with fitz.open() as doc:
            for n in range(33):
                page = doc.new_page()
                page.insert_text((72, 100), 'Appendix' if n == 29 else f'Content {n+1}')
            doc.save(self.root / 'paper.pdf')
        self.spec = {'paper': 'paper.pdf', 'body_start_page': 2,
                     'appendix_start_page': 30, 'appendix_markers': ['Appendix']}
        self.review()

    def review(self):
        self.spec['page_boundary_review'] = {
            'status': 'accepted', 'paper_sha256': hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest(),
            'body_start_page': self.spec['body_start_page'],
            'appendix_start_page': self.spec['appendix_start_page'],
            'reviewer_kind': 'agent', 'reviewer': 'fixture reviewer',
            'notes': 'Synthetic test boundaries inspected.'}

    def tearDown(self):
        self.temp.cleanup()

    def test_28_body_pages_not_total_pages(self):
        result = paper_budget.check_budget(self.root, self.spec)
        self.assertTrue(result['passed'])
        self.assertEqual((result['body_pages'], result['total_pages'], result['reserve_pages']), (28, 33, 2))
        self.assertFalse(result['content_quality_certified'])

    def test_short_and_over_target_fail_user_target(self):
        self.spec['body_start_page'] = 3
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])
        self.spec['body_start_page'] = 1
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])

    def test_fake_appendix_boundary_and_escape_fail(self):
        self.spec['appendix_start_page'] = 31
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])
        self.spec['paper'] = '../paper.pdf'
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])

    def test_bad_types_and_missing_boundary_fail(self):
        for value in (None, True, 0, 999, '2'):
            self.spec['body_start_page'] = value
            self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])

    def test_unreviewed_or_stale_boundary_cannot_pass(self):
        self.spec['page_boundary_review']['paper_sha256'] = 'stale'
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])
        del self.spec['page_boundary_review']
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])

    def test_explicit_no_appendix(self):
        self.spec.update(body_start_page=6, appendix_start_page=None, no_appendix=True)
        self.review()
        result = paper_budget.check_budget(self.root, self.spec)
        self.assertTrue(result['passed'])
        self.assertEqual(result['appendix_pages'], 0)
        del self.spec['no_appendix']
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])

    def test_contradictory_declaration_and_boolean_review_page(self):
        self.spec['no_appendix'] = True
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])
        del self.spec['no_appendix']
        self.spec['page_boundary_review']['body_start_page'] = True
        self.assertFalse(paper_budget.check_budget(self.root, self.spec)['passed'])


if __name__ == '__main__':
    unittest.main()
