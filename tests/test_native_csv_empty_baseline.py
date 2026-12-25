import unittest
from copy import deepcopy
from tools import native_csv_empty_baseline as B

def record():
    return dict(scope=B.SCOPE,nativeCsvInput=True,enabledOpenButton=True,button='Open file',
                workspace=dict(tag='main',role='',counts=0,prompt=[
                    dict(text='Drop your CSV file here',box=[110,120,155,22])]))

class CsvEmpty(unittest.TestCase):
    def test_original_workspace_signs_only_semantic_empty_state(self):
        self.assertRegex(B.signature(record()),r'^[a-f0-9]{64}$')
        self.assertEqual(B.signature(record()),B.signature(deepcopy(record())))

    def test_existing_table_false_button_text_missing_or_duplicate_prompt_refused(self):
        for kind in ('existing_table','disabled','not_native','missing','duplicate','arbitrary_text'):
            v=record()
            if kind=='existing_table':v['workspace']['counts']=1
            elif kind=='disabled':v['enabledOpenButton']=False
            elif kind=='not_native':v['nativeCsvInput']=False
            elif kind=='missing':v['workspace']['prompt']=[]
            elif kind=='duplicate':v['workspace']['prompt']*=2
            else:v['workspace']['prompt'][0]['text']='Empty'
            self.assertIsNone(B.signature(v),kind)
