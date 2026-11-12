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

class NewLayoutContractTests(LayoutQualityTests):
    def test_v2_requires_sourced_pdf_measurement(self):
        spec = self.fixture()
        spec['schema_version'] = 2
        from layout_quality import review_digest
        spec['review']['content_sha256'] = review_digest(spec)
        result = self.check(spec)
        self.assertFalse(result['passed'])
        self.assertTrue(any('measurement' in e or 'policy' in e for e in result['errors']), result)
    def test_v2_measures_actual_pdf_text_not_user_ratios(self):
        spec = self.fixture()
        doc = fitz.open(self.root / 'paper.pdf')
        page = doc[0]
        page.insert_text((50, 130), 'Main abstract text')
        page.insert_text((50, 180), 'Keywords')
        doc.save(self.root / 'updated.pdf')
        doc.close()
        (self.root / 'paper.pdf').unlink()
        (self.root / 'updated.pdf').rename(self.root / 'paper.pdf')
        sha = hashlib.sha256((self.root / 'paper.pdf').read_bytes()).hexdigest()
        spec['schema_version'] = 2
        spec['pdf']['sha256'] = sha
        spec['review']['pdf_sha256'] = sha
        spec['abstract_measurement'] = {'page':1, 'policy':{'basis':'user','source':'user','target_fraction':0.15,'tolerance':0.03}, 'title_text_indices':[0], 'abstract_text_indices':[1], 'keywords_text_indices':[2], 'visual_observation':'All three spans checked.', 'target_assessment':'Short fixture; target is not a rule.'}
        from layout_quality import review_digest
        spec['review']['content_sha256'] = review_digest(spec)
        result = self.check(spec)
        self.assertTrue(result['passed'], result)
        self.assertGreater(result['abstract_measurement']['title_to_keywords_fraction'], result['abstract_measurement']['title_to_abstract_fraction'])
        spec['abstract_measurement']['keywords_text_indices'] = [20]
        spec['review']['content_sha256'] = review_digest(spec)
        self.assertFalse(self.check(spec)['passed'])
    def test_v2_rejects_short_occupancy_without_sourced_override(self):
        spec = self.fixture()
        spec['schema_version'] = 2
        spec['abstract_measurement'] = {'page':1, 'policy':{'basis':'user','source':'user','target_fraction':5/6,'tolerance':0.03}, 'title_text_indices':[0], 'abstract_text_indices':[0], 'keywords_text_indices':[0], 'visual_observation':'checked','target_assessment':'good'}
        from layout_quality import review_digest
        spec['review']['content_sha256'] = review_digest(spec)
        result = self.check(spec)
        self.assertFalse(result['passed'])
        self.assertTrue(any('measurement' in e for e in result['errors']))
    def test_v2_short_real_page_cannot_pass_on_free_text(self):
        spec = self.fixture()
        doc=fitz.open(self.root/'paper.pdf'); page=doc[0]
        page.insert_text((50,130),'Abstract text')
        page.insert_text((50,180),'Keywords')
        doc.save(self.root/'updated.pdf'); doc.close()
        (self.root/'paper.pdf').unlink(); (self.root/'updated.pdf').rename(self.root/'paper.pdf')
        sha=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest()
        spec['schema_version']=2; spec['pdf']['sha256']=sha; spec['review']['pdf_sha256']=sha
        spec['abstract_measurement']={'page':1,'policy':{'basis':'user','source':'user','target_fraction':5/6,'tolerance':0.03},'title_text_indices':[0],'abstract_text_indices':[1],'keywords_text_indices':[2],'visual_observation':'checked','target_assessment':'good'}
        from layout_quality import review_digest
        spec['review']['content_sha256']=review_digest(spec)
        result=self.check(spec)
        self.assertFalse(result['passed'], result)
        self.assertFalse(result['abstract_measurement']['target_met'])
        spec['abstract_measurement']['target_override']={'basis':'official_confirmed','confirmed':True,'source':'official template section 3','reason':'Required margins constrain available height'}
        spec['review']['content_sha256']=review_digest(spec)
        self.assertTrue(self.check(spec)['passed'], self.check(spec))
        spec['abstract_measurement']['target_override']['source']=''
        spec['review']['content_sha256']=review_digest(spec)
        self.assertFalse(self.check(spec)['passed'])
    def test_v2_rejects_invisible_pdf_text_padding(self):
        spec=self.fixture(); doc=fitz.open(self.root/'paper.pdf'); page=doc[0]
        page.insert_text((50,130),'Abstract text')
        page.insert_text((50,400),'hidden padding',render_mode=3)
        page.insert_text((50,450),'Keywords')
        doc.save(self.root/'updated.pdf'); doc.close()
        (self.root/'paper.pdf').unlink(); (self.root/'updated.pdf').rename(self.root/'paper.pdf')
        sha=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest()
        spec['schema_version']=2; spec['pdf']['sha256']=sha; spec['review']['pdf_sha256']=sha
        spec['abstract_measurement']={'page':1,'policy':{'basis':'user','source':'user','target_fraction':0.68,'tolerance':0.1},'title_text_indices':[0],'abstract_text_indices':[1,2],'keywords_text_indices':[3],'visual_observation':'checked','target_assessment':'good'}
        from layout_quality import review_digest
        spec['review']['content_sha256']=review_digest(spec)
        result=self.check(spec)
        self.assertFalse(result['passed'],result)
        self.assertTrue(any('invisible' in e for e in result['errors']))


class BodyWhitespaceTests(NewLayoutContractTests):
    def test_v3_sparse_body_requires_page_disposition_and_ignores_invisible_text(self):
        spec=self.fixture()
        doc=fitz.open(self.root/'paper.pdf'); page=doc[0]
        page.insert_text((50,130),'Abstract text'); page.insert_text((50,180),'Keywords')
        page=doc.new_page(width=400,height=500); page.insert_text((50,80),'Short body')
        page.insert_text((50,440),'invisible padding',render_mode=3)
        doc.new_page(width=400,height=500).insert_text((50,80),'Appendix')
        doc.save(self.root/'new.pdf'); doc.close()
        (self.root/'paper.pdf').unlink(); (self.root/'new.pdf').rename(self.root/'paper.pdf')
        sha=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest()
        spec['schema_version']=3; spec['pdf']['sha256']=sha; spec['review']['pdf_sha256']=sha
        spec['abstract_measurement']={'page':1,'policy':{'basis':'user','source':'user','target_fraction':.15,'tolerance':.03},'title_text_indices':[0],'abstract_text_indices':[1],'keywords_text_indices':[2],'visual_observation':'checked','target_assessment':'checked'}
        spec['body_whitespace']={'body_start_page':2,'appendix_start_page':3,'policy':{'source':'run policy','threshold_pt':100},'pages':[]}
        for n in (2,3): spec['review']['pages'].append({'page':n,'checks':{k:'passed' for k in ('readability','hierarchy','captions','tables','formulas','abstract')},'notes':'checked'})
        from layout_quality import review_digest, check_layout_quality
        def check():
            spec['review']['content_sha256']=review_digest(spec)
            return check_layout_quality(self.root,spec,minimum_version=3,body_bounds=(2,3))
        result=check(); self.assertFalse(result['passed'],result)
        self.assertGreater(result['body_whitespace'][0]['empty_pt'],300)
        spec['body_whitespace']['pages']=[{'page':2,'observation':'Body ends early','reason':'Section ends here','justification':'Natural flow leaves this section short','disposition':'accepted'}]
        self.assertTrue(check()['passed'],check())
        del spec['body_whitespace']['pages'][0]['justification']
        self.assertFalse(check()['passed'])
        spec['body_whitespace']['pages'][0]['justification']='Natural flow leaves this section short'
        spec['body_whitespace']['pages'][0]['disposition']='revise'
        self.assertFalse(check()['passed'])

class DrawingWhitespaceTests(BodyWhitespaceTests):
    def test_white_and_transparent_drawings_do_not_hide_sparse_pages(self):
        spec=self.fixture()
        doc=fitz.open(self.root/'paper.pdf'); page=doc[0]; page.insert_text((50,130),'Abstract text'); page.insert_text((50,180),'Keywords')
        for fill,opacity in (((1,1,1),1),((0,0,0),0)):
            page=doc.new_page(width=400,height=500); page.insert_text((50,80),'Short body')
            page.draw_rect(fitz.Rect(50,440,340,459),color=None,fill=fill,fill_opacity=opacity)
            page.insert_text((198,480),'2')
            page.insert_text((50,450),'hidden padding',render_mode=3)
            page.insert_text((50,440),'white padding',color=(1,1,1))
        doc.new_page(width=400,height=500).insert_text((50,80),'Appendix')
        doc.save(self.root/'new.pdf'); doc.close(); (self.root/'paper.pdf').unlink(); (self.root/'new.pdf').rename(self.root/'paper.pdf')
        sha=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest(); spec['schema_version']=3; spec['pdf']['sha256']=sha; spec['review']['pdf_sha256']=sha
        spec['abstract_measurement']={'page':1,'policy':{'basis':'user','source':'user','target_fraction':.15,'tolerance':.03},'title_text_indices':[0],'abstract_text_indices':[1],'keywords_text_indices':[2],'visual_observation':'checked','target_assessment':'checked'}
        spec['body_whitespace']={'body_start_page':2,'appendix_start_page':4,'policy':{'source':'run policy','threshold_pt':100},'pages':[]}
        with fitz.open(self.root/'paper.pdf') as pdf:
            spec['exclusions']=[{'page':n,'kind':'text','index':1,'bbox':list(pdf[n-1].get_texttrace()[1]['bbox']),'purpose':'footer','reason':'Page number','reviewer':'reviewer','pdf_sha256':sha} for n in (2,3)]
        for n in (2,3,4): spec['review']['pages'].append({'page':n,'checks':{k:'passed' for k in ('readability','hierarchy','captions','tables','formulas','abstract')},'notes':'checked'})
        from layout_quality import review_digest,check_layout_quality
        def check():
            spec['review']['content_sha256']=review_digest(spec)
            return check_layout_quality(self.root,spec,minimum_version=3,body_bounds=(2,4))
        result=check(); self.assertFalse(result['passed']); self.assertEqual([p['triggered'] for p in result['body_whitespace']],[True,True])
        spec['body_whitespace']['policy']['threshold_pt']=1000
        self.assertFalse(check()['passed'])
