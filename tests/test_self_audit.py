import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from tools.self_audit import check_audit, summarize_findings

IDS = [f'{c}{i:02d}' for c,n in [('A',4),('B',4),('C',5),('D',3),('E',6),('F',4)] for i in range(1,n+1)]

class AuditFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root/'paper.pdf').write_bytes(b'paper')
        snapshot = self.root/'skill'; snapshot.mkdir()
        names=['SKILL.md','references/default-requirements.md','references/audit-checklist.md','references/model-and-reproducibility.md','references/writing-review.md','references/report-contract.md','references/inventory-tool.md','references/official-rules-2026.md','references/distillation-notes.md','references/source-manifest.json','scripts/manuscript_inventory.py']
        for name in names:
            path=snapshot/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_text('',encoding='utf-8')
        rows=['| Abstract | abstract length | 800-1000 |','| Keywords | keywords | 4-6 |']
        (snapshot/'references/default-requirements.md').write_text('| 项目 | 默认要求 | 检查口径及例外 |\n|---|---|---|\n'+'\n'.join(rows)+'\n\n',encoding='utf-8')
        lock={'schema_version':1,'files':{name:hashlib.sha256((snapshot/name).read_bytes()).hexdigest() for name in names}}
        lockpath=self.root/'lock.json'; lockpath.write_text(json.dumps(lock),encoding='utf-8'); lockhash=hashlib.sha256(lockpath.read_bytes()).hexdigest()
        hashes=[hashlib.sha256(x.encode('utf-8')).hexdigest() for x in rows]
        entries=[{'row_sha256':h,'requirement_id':f'r{i+1}','applicability':'applicable','reason':'reviewed','evidence':'paper.pdf'} for i,h in enumerate(hashes)]
        inv=self.root/'inventory.json'; inv.write_text(json.dumps({'schema_version':1,'lock_sha256':lockhash,'entries':entries}),encoding='utf-8')
        for name in ('problem.txt','code.py','data.txt','results.txt'): (self.root/name).write_text(name,encoding='utf-8')
        reviewed=['paper.pdf','problem.txt','code.py','data.txt','results.txt','inventory.json']
        files=[{'path':name,'sha256':hashlib.sha256((self.root/name).read_bytes()).hexdigest()} for name in reviewed]
        materials={'paper':'paper.pdf','problem':'problem.txt','attachments':'data.txt','code':'code.py','results':'results.txt'}
        reqs=[{'requirement_id':f'r{i+1}','content':content,'measure':measure,'default_row_sha256':hashes[i],'basis':'skill_default','source':'defaults','scope':'paper','confirmation':'confirmed','result':'pass','overrides':[]} for i,(content,measure) in enumerate([('abstract length','800-1000'),('keywords','4-6')])]
        self.audit = {'schema_version':1,'mode':'full','requirements':reqs,'requirement_inventory':{'path':'inventory.json','snapshot_root':'skill','lock_path':'lock.json','lock_sha256':lockhash}, 'inputs':[{'kind':k,'status':'reviewed','reason':'read','evidence':v} for k,v in materials.items()],'coverage':[{'kind':k,'status':'reviewed','reason':'covered','evidence':v} for k,v in materials.items()], 'checks':[{'id':x,'status':'pass','evidence':['paper.pdf'],'reason':'reviewed'} for x in IDS], 'findings':[], 'review':{'files':files,'outputs':{'ledger':'audit.json','reports':['report.html'],'manifest':'final.json'},'human_review':{'status':'completed','evidence':'paper.pdf'}}, 'artifacts':[], 'required_formats':[], 'format_override':{'source':'user request','reason':'test requests JSON only'}}
    def runcheck(self, final=True):
        (self.root/'audit.json').write_text(json.dumps(self.audit),encoding='utf-8')
        return check_audit(self.root,self.audit,final=final,expected_skill_lock_sha256=hashlib.sha256((self.root/'lock.json').read_bytes()).hexdigest())

class AuditTests(AuditFixture):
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
                mm.packet(root, 'auditor', [], [], 'drafts/task', run_root=run, task_phase='exploratory')
            self.assertFalse((run/'task').exists())

class AuditEdgeTests(AuditFixture):
    def test_unresolved_issue_cannot_pass(self):
        self.audit['checks'][0]['status']='issue'
        self.assertFalse(self.runcheck()['passed'])
    def test_candidate_conflict_uses_candidate_for_precheck(self):
        self.audit['mode']='precheck'; self.audit['requirements'][0]['result']='issue'
        self.audit['requirements'].append({'requirement_id':'candidate','content':'abstract length','measure':'different','basis':'official_candidate','source':'official','scope':'paper','confirmation':'pending','result':'pass','overrides':['r1']})
        result=self.runcheck(False); self.assertTrue(result['pending_checks']); self.assertFalse(result['release_blockers'])

class EvidenceBindingTests(AuditFixture):
    def test_pass_evidence_must_be_in_frozen_file_set(self):
        self.audit['checks'][0]['evidence']=['not-reviewed.pdf']
        self.assertFalse(self.runcheck()['passed'])

class ContractSafetyTests(AuditFixture):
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

class PrecedenceTests(AuditFixture):
    def test_user_cannot_override_confirmed_official(self):
        self.audit['requirements'][0].update(basis='official_confirmed', result='issue')
        self.audit['requirements'].append({'requirement_id':'user','content':'alternative','measure':'x','basis':'user','source':'request','scope':'paper','confirmation':'confirmed','result':'pass','overrides':['r1']})
        self.assertFalse(self.runcheck()['passed'])
    def test_override_cycle_rejected(self):
        self.audit['requirements'][0]['overrides']=['user']
        self.audit['requirements'].append({'requirement_id':'user','content':'alternative','measure':'x','basis':'user','source':'request','scope':'paper','confirmation':'confirmed','result':'pass','overrides':['r1']})
        self.assertFalse(self.runcheck()['passed'])

class DefaultDeviationTests(AuditFixture):
    def test_justified_default_deviation_is_not_official_violation(self):
        self.audit['requirements'][0].update(result='issue', deviation={'reason':'simple model','evidence':'paper.pdf'})
        self.assertTrue(self.runcheck()['passed'],self.runcheck())

class ReviewBlockerTests(AuditFixture):
    def test_full_without_snapshot_inventory_cannot_pass(self):
        self.audit.pop('requirement_inventory')
        self.assertFalse(self.runcheck()['passed'])
    def test_missing_problem_and_code_are_pending(self):
        self.audit['inputs'][1]['status']='missing'; self.audit['inputs'][3]['status']='unread'
        self.assertTrue(self.runcheck()['pending_checks'])
    def test_renamed_ledger_path_is_rejected(self):
        self.audit['review']['outputs']={'ledger':'paper.pdf','reports':['report.bin'],'manifest':'delivery.bin'}
        self.assertFalse(self.runcheck()['passed'])
    def test_requirement_na_needs_reason_and_evidence(self):
        self.audit['requirements'][0]['result']='not_applicable'
        self.assertFalse(self.runcheck()['passed'])

class ReferenceClosureTests(unittest.TestCase):
    def test_new_reference_not_in_lock_rejected(self):
        import json
        from tools.mm import resolve_local_skill
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'skill'; base.mkdir()
            required=['SKILL.md','references/default-requirements.md','references/audit-checklist.md','references/model-and-reproducibility.md','references/writing-review.md','references/report-contract.md','references/inventory-tool.md','references/official-rules-2026.md','references/distillation-notes.md','references/source-manifest.json','scripts/manuscript_inventory.py']
            for name in required:
                path=base/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_text('',encoding='utf-8')
            (base/'SKILL.md').write_text('[extra](references/new.md)',encoding='utf-8')
            (base/'references/new.md').write_text('new',encoding='utf-8')
            lock=Path(tmp)/'lock.json'; lock.write_text(json.dumps({'schema_version':1,'files':{n:hashlib.sha256((base/n).read_bytes()).hexdigest() for n in required}}),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'dependency_missing'):
                resolve_local_skill('shumo-ai-zicha',{'shumo-ai-zicha':{'root':str(base),'lock':str(lock)}})

class StrongerContractTests(AuditFixture):
    def test_unjustified_check_not_applicable_fails(self):
        self.audit['checks'][0].update(status='not_applicable', reason='no data', evidence=[])
        self.assertFalse(self.runcheck()['passed'])
    def test_missing_coverage_is_pending(self):
        self.audit['coverage'][1]['status']='unknown'
        self.assertTrue(self.runcheck()['pending_checks'])
    def test_ledger_path_must_be_the_actual_input(self):
        self.audit['review']['outputs']['ledger']='other-ledger.json'
        self.assertFalse(self.runcheck()['passed'])
    def test_default_inventory_missing_row_fails(self):
        self.audit['requirements'].pop()
        self.assertFalse(self.runcheck()['passed'])
    def test_snapshot_tamper_fails(self):
        (self.root/'skill/references/default-requirements.md').write_text('changed',encoding='utf-8')
        self.assertFalse(self.runcheck()['passed'])
    def test_na_code_can_be_justified(self):
        self.audit['inputs'][3].update(status='not_applicable',reason='analytic proof',evidence='paper.pdf')
        self.audit['coverage'][3].update(status='not_applicable',reason='analytic proof',evidence='paper.pdf')
        self.assertTrue(self.runcheck()['passed'],self.runcheck())

class InventoryIntegrityTests(AuditFixture):
    def reseal_inventory(self, data):
        path=self.root/'inventory.json'; path.write_text(json.dumps(data),encoding='utf-8')
        next(x for x in self.audit['review']['files'] if x['path']=='inventory.json')['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    def test_duplicate_inventory_row_fails(self):
        data=json.loads((self.root/'inventory.json').read_text()); data['entries'].append(dict(data['entries'][0])); self.reseal_inventory(data)
        self.assertFalse(self.runcheck()['passed'])
    def test_inventory_extra_row_fails(self):
        data=json.loads((self.root/'inventory.json').read_text()); data['entries'][0]['row_sha256']='a'*64; self.reseal_inventory(data)
        self.assertFalse(self.runcheck()['passed'])
    def test_row_content_mismatch_fails(self):
        self.audit['requirements'][0]['content']='wrong default'
        self.assertFalse(self.runcheck()['passed'])
    def test_applicability_needs_reviewed_evidence(self):
        data=json.loads((self.root/'inventory.json').read_text()); data['entries'][0]['evidence']='unknown'; self.reseal_inventory(data)
        self.assertFalse(self.runcheck()['passed'])
    def test_renamed_manifest_alias_cannot_be_reviewed(self):
        self.audit['review']['outputs']['manifest']='alias/../paper.pdf'
        self.assertFalse(self.runcheck()['passed'])

class MissingCategoryTests(AuditFixture):
    def test_omitted_problem_and_code_are_pending(self):
        self.audit['inputs']=[x for x in self.audit['inputs'] if x['kind'] not in {'problem','code'}]
        result=self.runcheck(); self.assertTrue(any('problem' in x for x in result['pending_checks'])); self.assertTrue(any('code' in x for x in result['pending_checks']))

class RuntimeBindingTests(AuditFixture):
    def test_essential_material_not_applicable_stays_pending(self):
        for category in ('paper','problem','results'):
            for key in ('inputs','coverage'):
                next(x for x in self.audit[key] if x['kind']==category).update(status='not_applicable',reason='none',evidence='paper.pdf')
        result=self.runcheck(); self.assertFalse(result['passed']); self.assertTrue(result['pending_checks'])
    def test_full_without_external_expected_lock_is_pending(self):
        (self.root/'audit.json').write_text(json.dumps(self.audit),encoding='utf-8')
        result=check_audit(self.root,self.audit,final=True)
        self.assertTrue(result['pending_checks']); self.assertFalse(result['passed'])
    def test_mismatched_expected_lock_rejects_consistent_snapshot(self):
        (self.root/'audit.json').write_text(json.dumps(self.audit),encoding='utf-8')
        result=check_audit(self.root,self.audit,final=True,expected_skill_lock_sha256='f'*64)
        self.assertFalse(result['passed']); self.assertTrue(result['errors'])
    def test_packet_exports_actual_locked_skill_digest(self):
        from tools.mm import packet
        root=Path(__file__).resolve().parents[1]
        config={'shumo-ai-zicha':{'root':str(self.root/'skill'),'lock':str(self.root/'lock.json')}}
        bundle=packet(root,'auditor',[],[],'drafts/packet',run_root=self.root,local_skill_roots=config,task_phase='exploratory')
        record=next(x for x in bundle['skills'] if x['id']=='shumo-ai-zicha')
        self.assertEqual(record['lock_sha256'],hashlib.sha256((self.root/'lock.json').read_bytes()).hexdigest())
        (self.root/'audit.json').write_text(json.dumps(self.audit),encoding='utf-8')
        self.assertTrue(check_audit(self.root,self.audit,final=True,expected_skill_lock_sha256=record['lock_sha256'])['passed'])

class RuntimeBindingEdgeTests(AuditFixture):
    def test_scoped_precheck_can_defer_essential_material(self):
        self.audit['mode']='precheck'
        for key in ('inputs','coverage'):
            next(x for x in self.audit[key] if x['kind']=='problem').update(status='not_applicable',reason='scoped check',evidence='paper.pdf')
        result=self.runcheck(False)
        self.assertFalse(any('essential material' in x for x in result['pending_checks']))
    def test_audit_cannot_supply_its_own_expected_digest(self):
        self.audit['expected_skill_lock_sha256']=self.audit['requirement_inventory']['lock_sha256']
        (self.root/'audit.json').write_text(json.dumps(self.audit),encoding='utf-8')
        result=check_audit(self.root,self.audit,final=True)
        self.assertTrue(result['pending_checks'])
    def test_internally_consistent_reduced_snapshot_does_not_match_packet(self):
        from tools.mm import packet
        repo=Path(__file__).resolve().parents[1]
        config={'shumo-ai-zicha':{'root':str(self.root/'skill'),'lock':str(self.root/'lock.json')}}
        bundle=packet(repo,'auditor',[],[],'drafts/packet',run_root=self.root,local_skill_roots=config,task_phase='exploratory')
        expected=next(x['lock_sha256'] for x in bundle['skills'] if x['id']=='shumo-ai-zicha')
        path=self.root/'skill/references/default-requirements.md'
        path.write_text('| 项目 | 默认要求 | 检查口径及例外 |\n|---|---|---|\n| Abstract | abstract length | 800-1000 |\n\n',encoding='utf-8')
        lockpath=self.root/'lock.json'; lock=json.loads(lockpath.read_text()); lock['files']['references/default-requirements.md']=hashlib.sha256(path.read_bytes()).hexdigest(); lockpath.write_text(json.dumps(lock),encoding='utf-8')
        reduced=hashlib.sha256(lockpath.read_bytes()).hexdigest()
        invpath=self.root/'inventory.json'; inv=json.loads(invpath.read_text()); inv['lock_sha256']=reduced; inv['entries']=inv['entries'][:1]; invpath.write_text(json.dumps(inv),encoding='utf-8')
        next(x for x in self.audit['review']['files'] if x['path']=='inventory.json')['sha256']=hashlib.sha256(invpath.read_bytes()).hexdigest()
        self.audit['requirement_inventory']['lock_sha256']=reduced; self.audit['requirements']=self.audit['requirements'][:1]
        (self.root/'audit.json').write_text(json.dumps(self.audit),encoding='utf-8')
        self.assertTrue(check_audit(self.root,self.audit,final=True,expected_skill_lock_sha256=reduced)['passed'])
        result=check_audit(self.root,self.audit,final=True,expected_skill_lock_sha256=expected)
        self.assertFalse(result['passed']); self.assertTrue(any('runtime packet' in x for x in result['errors']))

class EssentialMaterialTests(AuditFixture):
    def test_each_essential_input_and_coverage_cannot_be_na(self):
        for kind in ('paper','problem','results'):
            for key in ('inputs','coverage'):
                with self.subTest(kind=kind, inventory=key):
                    item=next(x for x in self.audit[key] if x['kind']==kind)
                    before=dict(item)
                    item.update(status='not_applicable', reason='not needed', evidence='paper.pdf')
                    result=self.runcheck()
                    self.assertTrue(any(f'{key}/{kind}' in p for p in result['pending_checks']))
                    item.update(before)
    def test_attachments_na_allowed_with_evidence(self):
        for key in ('inputs','coverage'):
            next(x for x in self.audit[key] if x['kind']=='attachments').update(status='not_applicable',reason='no attachments',evidence='problem.txt')
        self.assertTrue(self.runcheck()['passed'],self.runcheck())
