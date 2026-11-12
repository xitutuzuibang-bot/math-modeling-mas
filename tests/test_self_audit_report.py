import json
import tempfile
import unittest
from pathlib import Path
from tools.self_audit_report import render_audit, content_digest

class ReportTests(unittest.TestCase):
    def test_honest_escaped_report_and_stable_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audit = {'mode':'precheck','checks':[{'id':'A01','status':'pending'}],
                     'findings':[{'id':'F1','priority':'P1','status':'issue','location':'page 2', 'excerpt':'<script>bad</script>'}],
                     'inputs':[{'kind':'paper','status':'partial'}], 'coverage':[], 'requirements':[],
                     'review':{'files':[], 'outputs':{'reports':['report/audit.html','report/audit.md']}}, 'artifacts':[]}
            before = content_digest(audit)
            result = render_audit(root, audit, 'report', ['html','md'])
            self.assertEqual(len(result['generated']), 2)
            self.assertEqual(result['missing'], [])
            html = (root/'report/audit.html').read_text(encoding='utf-8')
            self.assertIn('&lt;script&gt;bad&lt;/script&gt;', html)
            self.assertNotIn('<script>bad</script>', html)
            self.assertIn('@media print', html)
            self.assertIn('A01', html)
            self.assertIn('pending', html)
            self.assertIn('F1', html)
            for heading in ('审查概况','审查范围与要求','论文顺序','优先级顺序','未检查与待核实'):
                self.assertIn(heading, html)
            audit['artifacts'] = result['generated']
            self.assertEqual(before, content_digest(audit))

    def test_conversion_failure_is_missing(self):
        with tempfile.TemporaryDirectory() as d:
            result = render_audit(Path(d), {'mode':'precheck','findings':[], 'checks':[], 'review':{'files':[]}}, 'out', ['unsupported'])
            self.assertFalse(result['generated'])
            self.assertEqual(result['missing'][0]['format'], 'unsupported')

class DoctorReportDiscoveryTests(unittest.TestCase):
    def test_doctor_reports_conversion_discovery_without_claiming_execution(self):
        import tools.mm as mm
        result = mm.doctor(Path(__file__).resolve().parents[1])
        self.assertEqual(set(result['report_conversion_discoverable_not_execution_tested']), {'word_com', 'edge'})
        self.assertTrue(all(isinstance(x, bool) for x in result['report_conversion_discoverable_not_execution_tested'].values()))
    def test_diagnostics_are_grouped_without_losing_ids(self):
        from tools.self_audit_report import _sections
        audit = {'mode':'precheck','findings':[], 'checks':[{'id':f'A{i:02d}','status':'pending'} for i in range(1,5)], 'review':{'files':[]}}
        entries = _sections(Path('.'), audit)[4][1]
        joined = ' '.join(entries)
        for i in range(1,5): self.assertIn(f'A{i:02d}: pending', joined)
        self.assertTrue(any('A01: pending' in x and 'A02: pending' in x for x in entries))
    def test_chinese_report_has_labeled_findings_and_readable_counts(self):
        from tools.self_audit_report import _sections
        audit = {'mode':'precheck','checks':[], 'findings':[{'id':'F1','priority':'P1','status':'issue','location':'第2页','excerpt':'观察','basis':'依据内容','impact':'影响内容','action':'整改内容','confidence':'unknown'}], 'inputs':[{'kind':'paper','status':'partial','reason':'待完成'}], 'review':{'files':[]}}
        text = '\n'.join(x for _, lines in _sections(Path('.'),audit) for x in lines)
        for phrase in ('存在问题', '置信度', '依据', '影响', '整改', '论文', '预检'):
            self.assertIn(phrase,text)
        self.assertNotIn('{"kind"',text)
    def test_five_sections_include_module_writing_and_evidence_appendix(self):
        from tools.self_audit_report import _sections
        audit = {'mode':'precheck','checks':[{'id':'A01','status':'pending','evidence':[]}, {'id':'E01','status':'issue','evidence':['paper.pdf#p1']}], 'findings':[], 'review':{'files':[{'path':'paper.pdf','sha256':'abc'}]}}
        sections = _sections(Path('.'), audit)
        self.assertEqual(len(sections),5)
        headings = [s[0] for s in sections]
        self.assertTrue(any('模块' in s and '写作' in s for s in headings))
        self.assertTrue(any('证据' in s and '附录' in s for s in headings))
        text = '\n'.join(v for _, lines in sections for v in lines)
        self.assertIn('E01', text)
        self.assertIn('paper.pdf#p1', text)

from test_self_audit import AuditFixture
class ReportRuntimeBindingTests(AuditFixture):
    def test_report_uses_external_packet_lock_context(self):
        from tools.self_audit_report import render_audit
        from tools.mm import packet
        import hashlib
        self.audit['review']['outputs']['reports']=['out/audit.html']
        (self.root/'audit.json').write_text(json.dumps(self.audit),encoding='utf-8')
        repo=Path(__file__).resolve().parents[1]
        config={'shumo-ai-zicha':{'root':str(self.root/'skill'),'lock':str(self.root/'lock.json')}}
        bundle=packet(repo,'auditor',[],[],'drafts/packet',run_root=self.root,local_skill_roots=config,
                      task_phase='exploratory')
        digest=next(x for x in bundle['skills'] if x['id']=='shumo-ai-zicha')['lock_sha256']
        result=render_audit(self.root,self.audit,'out',['html'],expected_skill_lock_sha256=digest)
        self.assertIn('结构检查: passed',(self.root/'out/audit.html').read_text(encoding='utf-8'))
        self.assertEqual(result['generated'][0]['validation_skill_lock_sha256'],digest)
        render_audit(self.root,self.audit,'out',['html'])
        self.assertIn('trusted runtime skill lock digest missing',(self.root/'out/audit.html').read_text(encoding='utf-8'))
        render_audit(self.root,self.audit,'out',['html'],expected_skill_lock_sha256='f'*64)
        self.assertIn('snapshot lock differs from runtime packet',(self.root/'out/audit.html').read_text(encoding='utf-8'))
    def test_word_pdf_binds_delivered_docx_regardless_of_order(self):
        from unittest.mock import patch
        import hashlib
        def convert(source, output):
            output.write_bytes(b'%PDF-test')
            return ('test converter','docx')
        for formats in (['docx','word_pdf'],['word_pdf','docx']):
            with tempfile.TemporaryDirectory() as d, patch('tools.self_audit_report._word_pdf',side_effect=convert), patch('tools.self_audit_report._docx', wraps=__import__('tools.self_audit_report',fromlist=['_docx'])._docx) as builder:
                result=render_audit(Path(d), {'mode':'precheck','findings':[], 'checks':[], 'review':{'files':[]}}, 'out', formats)
                pdf=next(x for x in result['generated'] if x['format']=='word_pdf')
                docx=next(x for x in result['generated'] if x['format']=='docx')
                self.assertEqual(pdf['source_sha256'],docx['sha256'])
                self.assertEqual(builder.call_count,1)

    def test_paper_order_sorts_numeric_page_locations(self):
        from tools.self_audit_report import _sections
        audit={'mode':'precheck','checks':[], 'review':{'files':[]},'findings':[{'id':'late','priority':'P1','status':'issue','location':'page 10'}, {'id':'early','priority':'P1','status':'issue','location':'page 2'}]}
        lines=_sections(Path('.'),audit)[1][1]
        self.assertIn('early',lines[0]); self.assertIn('late',lines[1])
    def test_word_pdf_only_retains_named_source(self):
        from unittest.mock import patch
        import hashlib
        def convert(source, output):
            output.write_bytes(b'%PDF-test')
            return ('test converter','docx')
        with tempfile.TemporaryDirectory() as d, patch('tools.self_audit_report._word_pdf', side_effect=convert):
            result=render_audit(Path(d), {'mode':'precheck','findings':[], 'checks':[], 'review':{'files':[]}}, 'out', ['word_pdf'])
            item=result['generated'][0]
            self.assertEqual(item['source_sha256'], hashlib.sha256((Path(d)/item['source_path']).read_bytes()).hexdigest())
    def test_html_pdf_only_retains_named_source(self):
        from unittest.mock import patch
        import hashlib
        def convert(source, output):
            output.write_bytes(b'%PDF-test')
            return ('test browser','html')
        with tempfile.TemporaryDirectory() as d, patch('tools.self_audit_report._html_pdf', side_effect=convert):
            result=render_audit(Path(d), {'mode':'precheck','findings':[], 'checks':[], 'review':{'files':[]}}, 'out', ['html_pdf'])
            item=result['generated'][0]
            self.assertEqual(item['source_sha256'], hashlib.sha256((Path(d)/item['source_path']).read_bytes()).hexdigest())

class ReportDimensionEvidenceTests(unittest.TestCase):
    def test_sections_show_actual_dimensions_and_mark_missing(self):
        from tools.self_audit_report import _sections
        audit = {'mode':'precheck','checks':[], 'findings':[], 'review': {'files':[],
            'writing_dimensions':[{'dimension':'词汇','status':'issue','evidence':['paper.pdf#p2'],'reason':'重复词语'},
                                  {'dimension':'逻辑','status':'pass','evidence':['paper.pdf#p3'],'reason':'推导已核对'}]}}
        section = _sections(Path('.'), audit)[2][1]
        text = '\n'.join(section)
        self.assertIn('词汇', text); self.assertIn('issue', text); self.assertIn('paper.pdf#p2', text)
        self.assertIn('逻辑', text); self.assertIn('pass', text); self.assertIn('paper.pdf#p3', text)
        self.assertTrue(any('图表' in line and '未记录' in line for line in section))

    def test_appendix_reports_methods_runs_and_missing(self):
        from tools.self_audit_report import _sections
        audit = {'mode':'precheck','checks':[], 'findings':[], 'review': {'files':[],
            'methods':[{'description':'逐句对照论文和结果','evidence':['paper.pdf#p1']}],
            'runs':[{'description':'执行残差复核','evidence':['verify.log']} ]}}
        appendix = '\n'.join(_sections(Path('.'), audit)[4][1])
        for phrase in ('逐句对照论文和结果','paper.pdf#p1','执行残差复核','verify.log'): self.assertIn(phrase,appendix)
        audit['review'].pop('methods'); audit['review'].pop('runs')
        appendix = '\n'.join(_sections(Path('.'), audit)[4][1])
        self.assertIn('方法：未记录',appendix); self.assertIn('运行记录：未记录',appendix)
    def test_dimension_without_evidence_is_pending(self):
        from tools.self_audit_report import _sections
        audit={'mode':'precheck','checks':[], 'findings':[], 'review':{'files':[], 'writing_dimensions':[{'dimension':'词汇','status':'pass','evidence':[]}]}}
        rows=_sections(Path('.'),audit)[2][1]
        row=next(x for x in rows if x.startswith('词汇：'))
        self.assertIn('待核实',row)
        self.assertIn('证据：未记录',row)
    def test_dimension_without_observation_remains_pending(self):
        from tools.self_audit_report import _sections
        audit={'mode':'precheck','checks':[],'findings':[],'review':{'files':[],'writing_dimensions':[{'dimension':'逻辑','status':'pass','evidence':['paper.pdf#p1'],'reason':''}]}}
        row=next(x for x in _sections(Path('.'),audit)[2][1] if x.startswith('逻辑：'))
        self.assertIn('待核实',row)
