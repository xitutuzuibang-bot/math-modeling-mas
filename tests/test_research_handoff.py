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
