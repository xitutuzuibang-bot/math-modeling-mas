import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

import fitz
from tools.abstract_quality import ledger_digest
from tools.revision_review import check_revision_review, review_digest


class RevisionReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ('before.pdf', 'after.pdf', 'source.pdf', 'new.pdf'):
            doc = fitz.open()
            for page in range(2):
                doc.new_page().insert_text((72, 72), name + str(page))
            doc.save(self.root / name)
            doc.close()
        self.ledger = {'claims': [{'claim_id': 'c1', 'status': 'passed'}]}
        self.spec = {'schema_version': 1, 'mode': 'revision',
                     'before': self.record('before.pdf'), 'after': self.record('after.pdf'),
                     'body_pages': [1, 2], 'items': [{'id': 'i1', 'claim_ids': ['c1'],
                     'dimension': 'writing', 'before_pages': [1], 'after_pages': [2],
                     'finding': 'Missing explanation', 'action': 'Added explanation',
                     'remaining_gap': 'None', 'status': 'fixed'}],
                     'sources': [{'url': 'https://example.org/paper', 'local_path': 'source.pdf',
                     'sha256': self.record('source.pdf')['sha256'], 'read_pages': [1],
                     'observed_pattern': 'Comparison uses matching units',
                     'adopt_or_reject_reason': 'Adopt matching units'}]}
        self.sign()

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, name):
        return {'path': name, 'sha256': hashlib.sha256((self.root / name).read_bytes()).hexdigest()}

    def sign(self):
        self.spec['review'] = {'author': 'author', 'reviewer': 'reviewer', 'status': 'passed',
            'content_sha256': review_digest(self.spec), 'ledger_sha256': ledger_digest(self.ledger),
            'pdf_sha256': self.spec['after']['sha256'], 'viewed_pages': [1, 2],
            'item_reviews': {'i1': 'Checked the explanation on the final page.'}}

    def check(self, paper='after.pdf'):
        return check_revision_review(self.root, self.spec, self.ledger, paper)

    def test_bound_revision_passes(self):
        result = self.check()
        self.assertTrue(result['passed'], result['errors'])
        self.assertFalse(result['semantic_quality_certified'])

    def test_first_draft_no_fake_baseline(self):
        self.spec['mode'] = 'first_draft'
        self.spec['before'] = None
        self.spec['items'][0]['before_pages'] = []
        self.sign()
        self.assertTrue(self.check()['passed'])
        self.spec['before'] = self.record('before.pdf')
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_new_pdf_old_review_fails(self):
        self.spec['after'] = self.record('new.pdf')
        self.assertFalse(self.check('new.pdf')['passed'])

    def test_unviewed_changed_page_fails(self):
        self.spec['review']['viewed_pages'] = [1]
        self.assertFalse(self.check()['passed'])

    def test_page_mapping_out_of_range_fails(self):
        self.spec['items'][0]['after_pages'] = [3]
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_pending_finding_fails(self):
        self.spec['items'][0]['status'] = 'pending'
        self.sign()
        self.assertFalse(self.check()['passed'])

    def test_reviewed_legitimate_whitespace_passes(self):
        item = self.spec['items'][0]
        item.update(dimension='layout', finding='Whitespace retained for readability',
                    action='Reviewed page and retained spacing', remaining_gap='None')
        self.sign()
        self.assertTrue(self.check()['passed'])

    def test_invalid_paths_and_malformed_fail_closed(self):
        self.spec['after']['path'] = '../outside.pdf'
        self.sign()
        self.assertFalse(self.check()['passed'])
        self.assertFalse(check_revision_review(self.root, None, self.ledger, 'after.pdf')['passed'])

    def test_paper_must_be_same_file(self):
        self.assertFalse(self.check('new.pdf')['passed'])

    def test_source_pages_and_hash_are_checked(self):
        self.spec['sources'][0]['read_pages'] = [3]
        self.sign()
        self.assertFalse(self.check()['passed'])
