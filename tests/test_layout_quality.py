import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

import fitz
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))


class LayoutQualityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def fixture(self, overflow=None):
        doc = fitz.open()
        page = doc.new_page(width=400, height=500)
        page.insert_text((50, 70), 'Abstract: tested numerical results', fontsize=12)
        if overflow == 'drawing':
            page.draw_rect(fitz.Rect(10, 100, 100, 140))
        elif overflow == 'image':
            pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 5, 5), False)
            pix.clear_with(180)
            page.insert_image(fitz.Rect(10, 100, 100, 140), pixmap=pix)
        elif overflow == 'text':
            page.insert_text((10, 140), 'outside margin')
        doc.save(self.root / 'paper.pdf')
        doc.close()
        digest = hashlib.sha256((self.root / 'paper.pdf').read_bytes()).hexdigest()
        spec = {'schema_version': 1, 'pdf': {'path': 'paper.pdf', 'sha256': digest},
                'content_bounds_pt': {'left': 40, 'top': 40, 'right': 40, 'bottom': 40},
                'abstract_pages': [1], 'exclusions': [],
                'review': {'status': 'passed', 'reviewer': 'Fixture reviewer',
                           'reviewed_at': '2026-11-03T10:00:00+08:00', 'pdf_sha256': digest,
                           'pages': [{'page': 1, 'checks': {key: 'passed' for key in
                               ['readability', 'hierarchy', 'captions', 'tables', 'formulas', 'abstract']},
                                      'notes': 'Title, abstract and body inspected at readable zoom.'}]}}

        from layout_quality import review_digest
        spec['review']['content_sha256'] = review_digest(spec)
        return spec

    def check(self, spec):
        from layout_quality import check_layout_quality
        return check_layout_quality(self.root, spec)

    def test_valid_reviewed_pdf_passes(self):
        result = self.check(self.fixture())
        self.assertTrue(result['passed'], result)

    def test_actual_graphics_and_text_overflow_fail(self):
        for kind in ('drawing', 'image', 'text'):
            with self.subTest(kind=kind):
                result = self.check(self.fixture(kind))
                self.assertFalse(result['passed'])
                self.assertTrue(any(kind in error and 'overflow' in error for error in result['errors']), result)

    def test_pending_stale_and_incomplete_review_fail(self):
        good = self.fixture()
        for change in ('pending', 'stale', 'missing_page', 'missing_check', 'abstract_na'):
            spec = copy.deepcopy(good)
            if change == 'pending': spec['review']['status'] = 'pending'
            if change == 'stale': spec['review']['pdf_sha256'] = '0' * 64
            if change == 'missing_page': spec['review']['pages'] = []
            if change == 'missing_check': del spec['review']['pages'][0]['checks']['tables']
            if change == 'abstract_na': spec['review']['pages'][0]['checks']['abstract'] = 'not_applicable'
            with self.subTest(change=change): self.assertFalse(self.check(spec)['passed'])

    def test_changed_pdf_fails_even_if_review_hash_unchanged(self):
        spec = self.fixture()
        with (self.root / 'paper.pdf').open('ab') as stream: stream.write(b'\n%changed')
        self.assertFalse(self.check(spec)['passed'])

    def test_exact_reviewed_decoration_exclusion_and_stale_bbox(self):
        spec = self.fixture('drawing')
        spec['exclusions'] = [{'page': 1, 'kind': 'drawing', 'index': 0,
                               'bbox': [10, 100, 100, 140], 'purpose': 'background',
                               'reason': 'Decorative background rectangle visually reviewed; contains no results.',
                               'reviewer': 'Fixture reviewer', 'pdf_sha256': spec['pdf']['sha256']}]
        from layout_quality import review_digest
        spec['review']['content_sha256'] = review_digest(spec)
        self.assertTrue(self.check(spec)['passed'])
        spec['exclusions'][0]['bbox'] = [0, 0, 400, 500]
        self.assertFalse(self.check(spec)['passed'])

    def test_changed_layout_policy_requires_new_review(self):
        spec = self.fixture()
        spec['content_bounds_pt']['left'] = 1
        self.assertFalse(self.check(spec)['passed'])

    def test_malformed_input_fails_closed(self):
        for spec in (None, {}, {'pdf': []}):
            self.assertFalse(self.check(spec)['passed'])


if __name__ == '__main__': unittest.main()
