import hashlib
import tempfile
import unittest
from pathlib import Path
from tools.self_audit import check_audit, summarize_findings

IDS = [f'{c}{i:02d}' for c,n in [('A',4),('B',4),('C',5),('D',3),('E',6),('F',4)] for i in range(1,n+1)]

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root/'paper.pdf').write_bytes(b'paper')
        self.audit = {'schema_version': 1, 'mode':'full', 'requirements':[{'requirement_id':'r1','content':'abstract length','measure':'800-1000','basis':'skill_default','source':'defaults','scope':'paper','confirmation':'confirmed','result':'pass','overrides':[]}], 'checks':[{'id':x,'status':'pass','evidence':['paper.pdf'],'reason':'reviewed'} for x in IDS], 'findings':[], 'review':{'files':[{'path':'paper.pdf','sha256':hashlib.sha256(b'paper').hexdigest()}], 'human_review':{'status':'completed','evidence':'paper.pdf'}}, 'artifacts':[], 'required_formats':[], 'format_override':{'source':'user request','reason':'test requests JSON only'}}
    def runcheck(self, final=True): return check_audit(self.root,self.audit,final=final)
    def test_full_requires_26_unique_checks(self):
        self.audit['checks'].pop(); self.assertFalse(self.runcheck()['passed'])
        self.audit['checks'].append(self.audit['checks'][0]); self.assertFalse(self.runcheck()['passed'])
    def test_precheck_cannot_pass_full(self):
        self.audit['mode']='precheck'; self.assertFalse(self.runcheck()['passed'])
    def test_pass_needs_evidence(self):
        self.audit['checks'][0]['evidence']=[]; self.assertFalse(self.runcheck()['passed'])
    def test_duplicate_finding_count(self):
        f={'id':'P-1','priority':'P2','status':'issue'}; self.audit['findings']=[f,dict(f)]
        self.assertEqual(summarize_findings(self.audit)['total'],1); self.assertFalse(self.runcheck()['passed'])
    def test_missing_human_review_pending(self):
        self.audit['review'].pop('human_review'); self.assertTrue(self.runcheck()['pending_checks'])
    def test_official_candidate_not_confirmed(self):
        self.audit['requirements'][0].update(basis='official_candidate', confirmation='pending')
        self.assertTrue(self.runcheck()['pending_checks'])
    def test_default_not_official_violation(self):
        self.audit['requirements'][0]['result']='issue'; self.assertFalse(self.runcheck()['passed'])
        self.assertNotIn('official violation',str(self.runcheck()).lower())
    def test_changed_audited_file(self):
        (self.root/'paper.pdf').write_bytes(b'changed'); self.assertFalse(self.runcheck()['passed'])
    def test_self_hash_cycle(self):
        self.audit['review']['files'][0]['path']='evidence/self-audit.json'; self.assertFalse(self.runcheck()['passed'])
    def test_requirement_fields_complete(self):
        self.audit['requirements'][0].pop('measure'); self.assertFalse(self.runcheck()['passed'])
    def test_official_silence_keeps_default(self):
        self.audit['requirements'][0]['result']='issue'; self.audit['requirements'].append({'requirement_id':'official','content':'other','measure':'other','basis':'official_confirmed','source':'official','scope':'paper','confirmation':'confirmed','result':'pass','overrides':[]}); self.assertFalse(self.runcheck()['passed'])
    def test_candidate_conflict_precheck_pending(self):
        self.audit['mode']='precheck'; self.audit['requirements'].append({'requirement_id':'candidate','content':'abstract length','measure':'different','basis':'official_candidate','source':'official','scope':'paper','confirmation':'pending','result':'pass','overrides':['r1']}); self.assertTrue(self.runcheck(False)['pending_checks'])
    def test_clean_full_passes(self): self.assertTrue(self.runcheck()['passed'],self.runcheck())
    def test_p1_requires_verified_closure(self):
        self.audit['findings']=[{'id':'P1','check_ids':['B03'],'location':'p1','excerpt':'1','basis':'calculation','priority':'P1','confidence':'high','impact':'claim','action':'fix','status':'issue','closure_evidence':''}]; self.assertTrue(self.runcheck()['release_blockers'])

if __name__=='__main__': unittest.main()

class PacketDependencyTests(unittest.TestCase):
    def test_missing_local_skill(self):
        from tools import mm
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            with self.assertRaisesRegex(ValueError, 'dependency_missing'):
                mm.packet(root, 'auditor', [], [], 'task', run_root=run)
            self.assertFalse((run/'task').exists())

class AuditEdgeTests(AuditTests):
    def test_unresolved_issue_cannot_pass(self):
        self.audit['checks'][0]['status']='issue'
        self.assertFalse(self.runcheck()['passed'])
    def test_candidate_conflict_uses_candidate_for_precheck(self):
        self.audit['mode']='precheck'; self.audit['requirements'][0]['result']='issue'
        self.audit['requirements'].append({'requirement_id':'candidate','content':'abstract length','measure':'different','basis':'official_candidate','source':'official','scope':'paper','confirmation':'pending','result':'pass','overrides':['r1']})
        result=self.runcheck(False); self.assertTrue(result['pending_checks']); self.assertFalse(result['release_blockers'])

class EvidenceBindingTests(AuditTests):
    def test_pass_evidence_must_be_in_frozen_file_set(self):
        self.audit['checks'][0]['evidence']=['not-reviewed.pdf']
        self.assertFalse(self.runcheck()['passed'])

class ContractSafetyTests(AuditTests):
    def test_human_evidence_must_be_hashed_reviewed_file(self):
        self.audit['review']['human_review']['evidence']='untracked.txt'
        self.assertTrue(self.runcheck()['pending_checks'])
    def test_verified_p1_closure_evidence_must_be_hashed(self):
        self.audit['findings']=[{'id':'P1','check_ids':['B03'],'location':'p1','excerpt':'1','basis':'calculation','priority':'P1','confidence':'high','impact':'claim','action':'fix','status':'pass','closure_evidence':'untracked.txt','closure_verified':True}]
        self.assertTrue(self.runcheck()['release_blockers'])
    def test_report_path_alias_is_cycle(self):
        self.audit['artifacts']=[{'path':'paper.pdf','sha256':hashlib.sha256(b'paper').hexdigest(),'format':'html'}]
        self.audit['review']['files'][0]['path']='folder/../paper.pdf'
        self.assertFalse(self.runcheck()['passed'])
    def test_malformed_ids_return_failed_result(self):
        self.audit['checks'][0]['id']=[]
        self.assertFalse(self.runcheck()['passed'])
    def test_format_override_requires_source_and_reason(self):
        self.audit.pop('format_override')
        self.assertFalse(self.runcheck()['passed'])

class PrecedenceTests(AuditTests):
    def test_user_cannot_override_confirmed_official(self):
        self.audit['requirements'][0].update(basis='official_confirmed', result='issue')
        self.audit['requirements'].append({'requirement_id':'user','content':'alternative','measure':'x','basis':'user','source':'request','scope':'paper','confirmation':'confirmed','result':'pass','overrides':['r1']})
        self.assertFalse(self.runcheck()['passed'])
    def test_override_cycle_rejected(self):
        self.audit['requirements'][0]['overrides']=['user']
        self.audit['requirements'].append({'requirement_id':'user','content':'alternative','measure':'x','basis':'user','source':'request','scope':'paper','confirmation':'confirmed','result':'pass','overrides':['r1']})
        self.assertFalse(self.runcheck()['passed'])

class DefaultDeviationTests(AuditTests):
    def test_justified_default_deviation_is_not_official_violation(self):
        self.audit['requirements'][0].update(result='issue', deviation={'reason':'simple model','evidence':'paper.pdf'})
        self.assertTrue(self.runcheck()['passed'],self.runcheck())
