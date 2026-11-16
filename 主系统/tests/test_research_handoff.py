import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import research_handoff as rh

class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); raw=b'y=2*x; test x=3 gives y=6'
        (self.root/'evidence.txt').write_bytes(raw)
        self.ledger={'claims':[{'claim_id':'C1','critical':True}]}
        u={k:'Concrete fixture' for k in ('question','derivation','method_choice','finding','strongest_objection','test_performed','test_result','scope','paper_section')}
        u.update(claim_id='C1',author='author',disposition='resolved',paper_excerpt='y=2*x',paper_page=1,
          anchors=[{'kind':k,'path':'evidence.txt','sha256':hashlib.sha256(raw).hexdigest(),'excerpt':'y=2*x','supports':'linear rule and evaluated case'} for k in ('derivation','validation')])
        self.data={'schema_version':1,'units':[u]}; self.sign()
    def sign(self):
        self.data['review']={'status':'accepted','reviewer':'reviewer','reviewer_kind':'agent','content_sha256':rh.digest(self.data),
          'ledger_sha256':hashlib.sha256(json.dumps(self.ledger,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),'units':{'C1':'Equation and evaluated case agree; extrapolation untested.'}}
    def check(self): return rh.check(self.root,self.data,self.ledger)
    def test_valid(self): self.assertTrue(self.check()['passed'])
    def test_missing_critical(self):
        self.data['units']=[]; self.sign(); self.assertFalse(self.check()['passed'])
    def test_stale_evidence(self):
        (self.root/'evidence.txt').write_text('changed'); self.assertFalse(self.check()['passed'])
    def test_self_review(self):
        self.data['review']['reviewer']='author'; self.assertFalse(self.check()['passed'])
    def test_stale_review(self):
        self.data['units'][0]['finding']='changed'; self.assertFalse(self.check()['passed'])
    def test_unresolved(self):
        self.data['units'][0]['disposition']='pending'; self.sign(); self.assertFalse(self.check()['passed'])
    def test_path_escape(self):
        self.data['units'][0]['anchors'][0]['path']='../secret'; self.sign(); self.assertFalse(self.check()['passed'])
    def test_actual_pdf_and_changed_pdf(self):
        import fitz
        with fitz.open() as d:
            d.new_page().insert_text((72,72),'y=2*x'); d.save(self.root/'paper.pdf')
        self.data['review']['paper_sha256']=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest()
        self.assertTrue(rh.check(self.root,self.data,self.ledger,'paper.pdf')['passed'])
        self.data['units'][0]['paper_excerpt']='invented proof'; self.sign()
        self.assertFalse(rh.check(self.root,self.data,self.ledger,'paper.pdf')['passed'])
    def test_writer_packet_requires_handoff(self):
        import test_external_run_root as external
        fixture=external.ExternalRunRootTests(); fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        registry=fixture.mm.read_json(fixture.root,'registry/agents.json')
        registry['agents'][0]['requires_research_handoff']=True
        fixture.package.write('registry/agents.json',registry)
        with self.assertRaises(FileNotFoundError): fixture.packet()
        self.assertFalse((fixture.run_dir/'writer').exists())

class HandoffComparisonTests(HandoffTests):
    def test_comparison_binding_matches_intervention(self):
        self.data['units'][0].update(comparison_id='S', intervention_definition='changed')
        self.sign()
        study = {'study_id':'S', 'claim_ids':['C1'], 'intervention':{'definition':'actual'}}
        self.assertFalse(rh.check(self.root, self.data, self.ledger, studies=[study])['passed'])
        self.assertFalse(rh.check(self.root, self.data, self.ledger)['passed'])


class BodyAnchorTests(HandoffTests):
    def test_v2_requires_distinct_reviewed_body_anchors(self):
        import fitz
        with fitz.open() as doc:
            doc.new_page().insert_text((72,72), 'front')
            doc.new_page().insert_text((72,72), 'shared derivation; method rationale; validation result; scope limit')
            doc.new_page().insert_text((72,72), 'appendix only')
            doc.save(self.root/'paper.pdf')
        self.data['schema_version']=2
        unit=self.data['units'][0]
        unit['paper_page']=2; unit['paper_excerpt']='shared derivation'
        unit['paper_anchors']=[{'role':r,'page':2,'excerpt':e} for r,e in [('derivation','shared derivation'),('mechanism','method rationale'),('validation','validation result'),('scope','scope limit')]]
        self.sign(); self.data['review']['paper_sha256']=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest()
        self.data['review']['body_bounds']=[2,3]
        self.data['review']['paper_anchor_reviews']={'C1':{r:{'status':'accepted','supports':r+' supports the stated claim in context.'} for r in ('derivation','mechanism','validation','scope')}}
        def check(): return rh.check(self.root,self.data,self.ledger,'paper.pdf',minimum_version=2,body_bounds=(2,3))
        self.assertTrue(check()['passed'],check())
        for mutation in ('duplicate','appendix','missing','review'):
            before=copy.deepcopy(self.data)
            if mutation=='duplicate': unit['paper_anchors'][1]['excerpt']='shared derivation'
            if mutation=='appendix': unit['paper_anchors'][1].update(page=3,excerpt='appendix only')
            if mutation=='missing': unit['paper_anchors'].pop()
            if mutation=='review': del self.data['review']['paper_anchor_reviews']['C1']['scope']
            self.sign(); self.data['review']['paper_sha256']=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest()
            self.data['review']['body_bounds']=[2,3]
            self.data['review']['paper_anchor_reviews']=before['review']['paper_anchor_reviews'] if mutation!='review' else {'C1':{}}
            self.assertFalse(check()['passed'],mutation)
            self.data=before; unit=self.data['units'][0]
        self.assertFalse(rh.check(self.root,self.data,self.ledger,'paper.pdf',minimum_version=2,body_bounds=(1,4))['passed'])
        self.data['review']['body_bounds']=[2,4]
        self.assertTrue(rh.check(self.root,self.data,self.ledger,'paper.pdf',minimum_version=2,body_bounds=(2,4))['passed'])

class PrewritingV2Tests(HandoffTests):
    def test_v2_can_enter_writing_before_final_pdf_exists(self):
        self.data['schema_version']=2
        self.sign()
        self.assertTrue(self.check()['passed'], self.check())
        self.assertEqual(self.check()['phase'], 'prewriting')

class AnchorVisibilityTests(HandoffTests):
    def test_hidden_and_nested_anchors_do_not_substitute_for_four_roles(self):
        import fitz
        with fitz.open() as doc:
            doc.new_page().insert_text((72,72),'front')
            page=doc.new_page(); page.insert_text((72,72),'visible main argument')
            page.insert_text((72,100),'hidden derivation; hidden method; hidden test; hidden scope',render_mode=3)
            page.insert_text((72,130),'alpha beta gamma delta')
            page.insert_text((72,160),'white derivation; white method; white test; white scope',color=(1,1,1))
            doc.new_page().insert_text((72,72),'Appendix'); doc.save(self.root/'paper.pdf')
        self.data['schema_version']=2; self.data['units'][0]['paper_page']=2
        self.data['units'][0]['paper_excerpt']='visible main argument'
        roles=('derivation','mechanism','validation','scope')
        def run(excerpts, supports):
            self.data['units'][0]['paper_anchors']=[dict(role=r,page=2,excerpt=e) for r,e in zip(roles,excerpts)]
            self.sign(); self.data['review'].update(paper_sha256=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest(),body_bounds=[2,3],paper_anchor_reviews={'C1':{r:dict(status='accepted',supports=x) for r,x in zip(roles,supports)}})
            return rh.check(self.root,self.data,self.ledger,'paper.pdf',minimum_version=2,body_bounds=(2,3))
        self.assertFalse(run(['hidden derivation','hidden method','hidden test','hidden scope'],['a','b','c','d'])['passed'])
        self.assertFalse(run(['white derivation','white method','white test','white scope'],['a','b','c','d'])['passed'])
        self.assertFalse(run(['visible main argument','main argument','argument','visible'],['a','b','c','d'])['passed'])
        self.assertFalse(run(['alpha','beta','gamma','delta'],['same']*4)['passed'])
        self.assertTrue(run(['alpha','beta','gamma','delta'],['a','b','c','d'])['passed'])

class RepeatedAnchorPositionTests(HandoffTests):
    def test_independent_later_match_is_used_even_when_first_is_inside_another_anchor(self):
        import fitz
        with fitz.open() as doc:
            doc.new_page().insert_text((72,72),'front')
            doc.new_page().insert_text((72,72),'alpha beta gamma; beta; delta; epsilon')
            doc.new_page().insert_text((72,72),'Appendix'); doc.save(self.root/'paper.pdf')
        roles=('derivation','mechanism','validation','scope')
        self.data['schema_version']=2; unit=self.data['units'][0]
        unit.update(paper_page=2,paper_excerpt='alpha beta gamma',paper_anchors=[dict(role=r,page=2,excerpt=e) for r,e in zip(roles,('alpha beta gamma','beta','delta','epsilon'))])
        self.sign(); self.data['review'].update(paper_sha256=hashlib.sha256((self.root/'paper.pdf').read_bytes()).hexdigest(),body_bounds=[2,3],paper_anchor_reviews={'C1':{r:dict(status='accepted',supports=r+' supports this claim') for r in roles}})
        result=rh.check(self.root,self.data,self.ledger,'paper.pdf',minimum_version=2,body_bounds=(2,3))
        self.assertTrue(result['passed'],result)
