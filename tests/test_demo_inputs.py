import unittest
from tools import demo_inputs as m
from tools import offline_trial as g

class DemoDataTests(unittest.TestCase):
    def test_finite_payload_rejects_filename_and_url(self):
        for v in ('x.csv','C:/test.csv','https://host/fixture',None):
            with self.assertRaises(ValueError):m.media(v)
        self.assertEqual(m.identity('sample:csv')['source'],'studio-generated-synthetic-input')
        self.assertLess(len(m.media('sample:csv')['buffer']),512)

    def test_form_or_upload_never_accepted(self):
        base=dict(tag='input',type='file',form=False,accept='text/csv',label='Local table',hint='seed')
        self.assertEqual(m.files_for(base),['sample:csv'])
        for d in ({'form':True},{'label':'Upload CSV'},{'accept':'image/*'},{'accept':'*/*'},{'type':'password'}):
            self.assertEqual(m.files_for(dict(base,**d)),[])

    def test_sample_literals_follow_native_field(self):
        self.assertEqual(m.fill_options({'type':'text','value':'#ffffff'})[0],'#285a70')
        self.assertEqual(m.fill_options({'type':'number','min':'2','max':'2','value':'0'}),['2'])
        self.assertEqual(m.fill_options({'type':'email','value':''}),[])

    def test_numeric_hints_remain_finite_and_text_is_not_forced(self):
        self.assertEqual(m.fill_options(dict(type='text',label='Quantity',value=''))[0],'42')
        self.assertEqual(m.fill_options(dict(type='text',label='Amount',value='42.00'))[0],'8')
        self.assertEqual(m.fill_options(dict(type='text',label='Name your batch',value=''))[0],'Sample 42')
        self.assertEqual(m.fill_options(dict(type='password',label='Input',value='')),[])
        self.assertEqual(m.numeric_choices(dict(type='number',min='90',max='100',value='')),[])

    def test_empty_or_nonmatching_feedback_is_not_a_positive_business_result(self):
        for t in ('Nothing matches that filter.','No entries','No matching rows','0 results','暂无项目','未找到'):
            self.assertTrue(g.EMPTY_FEEDBACK.search(t),t)
        self.assertFalse(g.EMPTY_FEEDBACK.search('84 units'))

    def test_list_seeding_never_reads_a_file(self):
        states=[{'kind':'list','rows':[{'text':'Amber review'},{'text':'Birch work'}]}]
        c=m.choose_search_seeds([{'label':'Filter projects','type':'search','value':''}],states)
        self.assertEqual(m.fill_options(c[0])[0],'Amber')
        self.assertEqual(m.choose_search_seeds([{'label':'New project','value':''}],states),[{'label':'New project','value':''}])
