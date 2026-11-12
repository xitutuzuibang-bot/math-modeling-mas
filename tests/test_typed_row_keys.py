"""Date/interval official layouts must be checked, not coerced to float."""
import copy
from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import quality_gates as g

class TypedRowsTests(unittest.TestCase):
    def setUp(self):
        self.spec={'columns':3,'precision_decimals':4,'row_keys':[
            {'column':0,'type':'date','values':['2030-02-01',None,'2030-02-02']},
            {'column':1,'type':'text','values':['0:00-4:00','4:00-8:00','0:00-4:00']}],
            'numeric_columns':[2]}
        self.rows=[['date','interval','energy'],[datetime(2030,2,1),'0:00-4:00',1.25],[None,'4:00-8:00',2.5],[datetime(2030,2,2),'0:00-4:00',3.75]]
    def check(self,rows=None,spec=None):
        spec=spec or self.spec; errors=[]
        g._check_artifact_plan({'path':'x.xlsx','format':'xlsx','sheets':[dict(spec,name='schedule')]},errors,True)
        g._check_rows(iter(self.rows if rows is None else rows),spec,'x/schedule',errors)
        return errors
    def test_official_date_and_grouped_interval_layout(self):
        self.assertEqual(self.check(),[])
    def test_truncation_reordering_wrong_interval_and_date_fail(self):
        for rows in [self.rows[:-1],self.rows[:1]+self.rows[2:]+self.rows[1:2]]:
            self.assertTrue(self.check(rows))
        for column,value in [(0,datetime(2030,2,3)),(0,datetime(2030,2,1,1)),(1,'0:10-4:10'),(2,1.123456),(2,float('nan'))]:
            rows=copy.deepcopy(self.rows);rows[1][column]=value
            self.assertTrue(self.check(rows),(column,value))
    def test_date_strings_are_supported_without_locale_guessing(self):
        rows=copy.deepcopy(self.rows);rows[1][0]='2030-02-01';rows[3][0]='2030-02-02'
        self.assertEqual(self.check(rows),[])
        rows[1][0]='02/01/2030';self.assertTrue(self.check(rows))
    def test_invalid_or_bypass_declarations_fail(self):
        variants=[]
        for field,value in [('column',-1),('column',True),('type','anything'),('values',['2030-02-30',None,'2030-02-02']),('values',['2030-02-01'])]:
            s=copy.deepcopy(self.spec);s['row_keys'][0][field]=value;variants.append(s)
        for patch in [{'row_keys':[]},{'numeric_columns':[]},{'numeric_columns':[0,2]},{'time':{'start':0,'stop':2,'step':1}}]:
            s=copy.deepcopy(self.spec);s.update(patch);variants.append(s)
        for s in variants:
            errors=[];g._check_artifact_plan({'path':'x.xlsx','format':'xlsx','sheets':[dict(s,name='s')]},errors,True)
            self.assertTrue(errors,s)
    def test_explicit_zero_event_rows(self):
        s={'columns':2,'row_keys':[{'column':0,'type':'text','values':[]}],'precision_decimals':4}
        self.assertEqual(self.check([['event','energy']],s),[])
        self.assertTrue(self.check([['event','energy'],['unexpected',1]],s))
    def test_nonfinite_and_text_are_rejected_without_decimal_limit(self):
        s=copy.deepcopy(self.spec);s.pop('precision_decimals')
        self.assertEqual(self.check(spec=s),[])
        for value in ['invalid',float('nan'),float('inf')]:
            rows=copy.deepcopy(self.rows);rows[1][2]=value
            self.assertTrue(self.check(rows,s))
    def test_xlsx_roundtrip_preserves_date_keys_and_detects_missing_day(self):
        from openpyxl import Workbook,load_workbook
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'official.xlsx'; book=Workbook()
            for row in self.rows:book.active.append(row)
            book.save(path);book.close()
            read=load_workbook(path,read_only=True,data_only=True)
            self.assertEqual(self.check(list(read.active.iter_rows(values_only=True))),[])
            read.close()
            book=load_workbook(path);book.active.delete_rows(4);book.save(path);book.close()
            read=load_workbook(path,read_only=True,data_only=True)
            self.assertTrue(self.check(list(read.active.iter_rows(values_only=True))))
            read.close()
    def test_full_requirements_entry_rejects_text_without_precision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'question.txt').write_text('fixture')
            (root/'values.csv').write_text('date,value\n2030-02-01,2.5\n')
            manifest={'problem':'fixture','source':{'path':'question.txt','sha256':g.sha256(root/'question.txt')},
                'question_count':1,'questions':[{'id':'1','source_basis':'fixture','quantities':['value'],'time':'one day','space':'none','artifact_ids':['R1'],'paper_tables':[],'precision_decimals':None}],
                'interpretations':[{'requirement':'R1','basis':'fixture','decision':'ISO dates'}],
                'artifacts':[{'requirement_id':'R1','path':'values.csv','format':'csv','columns':2,'row_keys':[{'column':0,'type':'date','values':['2030-02-01']}]}]}
            self.assertTrue(g.check_requirements(root,manifest)['passed'])
            for value in ['not-a-number','NaN','inf']:
                (root/'values.csv').write_text('date,value\n2030-02-01,'+value+'\n')
                self.assertFalse(g.check_requirements(root,manifest)['passed'])

class ContinuedTableTests(unittest.TestCase):
    def test_continued_table_does_not_end_current_body(self):
        item={'table_checks':[{'caption':'表 4 结果','row_labels':['起点','终点'],'min_numeric_cells':4}]}
        for marker in ['续表4','续表 4','续 表 4']:
            errors=[]
            g._check_paper_tables('表 4 结果 起点 1.1 2.2 '+marker+' 指标 终点 3.3 4.4 表 5 别表',item,'paper',errors)
            self.assertEqual(errors,[],marker)
    def test_next_real_table_cannot_supply_missing_rows(self):
        item={'table_checks':[{'caption':'表 4 结果','row_labels':['起点','终点'],'min_numeric_cells':4}]}
        errors=[]
        g._check_paper_tables('表 4 结果 起点 1.1 2.2 续表4 指标 表 5 别表 终点 3.3 4.4',item,'paper',errors)
        self.assertTrue(errors)
    def test_other_number_continuation_cannot_supply_missing_rows(self):
        item={'table_checks':[{'caption':'表 4 结果','row_labels':['起点','终点'],'min_numeric_cells':4}]}
        errors=[]
        g._check_paper_tables('表 4 结果 起点 1.1 2.2 续表5 指标 终点 3.3 4.4',item,'paper',errors)
        self.assertTrue(errors)

if __name__=='__main__':unittest.main()
