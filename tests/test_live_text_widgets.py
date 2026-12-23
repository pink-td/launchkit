import copy
import json
import subprocess
import unittest
from tools import live_text_widgets as w


def worksheet():
    return dict(kind=w.KIND,key='id:tool',stamp=41,box=[310,170,800,420],
                input=dict(key='id:source',box=[350,330,340,140],label='Input text',value='',tag='textarea'),
                result=dict(key='id:result',box=None,labelKey='id:result-label',label='Result',labelBox=[725,300,65,19],value=''))


class LiveTextWidgets(unittest.TestCase):
    def test_actual_synthetic_literal_only_and_detached_visible_range(self):
        x=worksheet()
        class Page:
            url='https://preview.invalid/'
            def evaluate(self,script):return copy.deepcopy(x)
        page=Page()
        self.assertEqual(w.observe(page),x)
        x['input']['value']='unapproved authorship'
        self.assertIsNone(w.observe(page))
        x['input']['value']=w.SAMPLES[0]
        x['result']['value']='amber-stone-cedar-leaf'
        x['result']['box']=[750,331,225,18]
        self.assertEqual(w.observe(page),x)
        x['result']['box']=x['input']['box']
        self.assertIsNone(w.observe(page))
        x['result']['box']=[750,331,225,18]
        x['result']['value']='amber stone cedar leaf contact Example'
        self.assertIsNone(w.observe(page))
        page.url+='?untrusted'
        self.assertIsNone(w.observe(page))
        js=w.OBSERVE_JS.split(' function safeResult(s){',1)[1].split(' function key(',1)[0]
        contract=r"""
const check=x=>{if(!x)throw Error('sample guard')};
check(safeResult(''));
check(safeResult('AMBER STONE, CEDAR LEAF!'));
check(safeResult('violet_paper_indigo_shell'));
check(!safeResult('Bob Indigo Shell'));
check(!safeResult('amber-stone-cedar-leaf 42'));
check(!safeResult('Amber <stone> Cedar leaf'));
"""
        loader=("new Function('return ('+"+json.dumps(w.OBSERVE_JS)+"+')');const allowed="+json.dumps(w.SAMPLES)+
                ";const same=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);const safeResult=function(s){"+js+";"+contract)
        subprocess.run(['node','-e',loader],check=True)
