import copy
import subprocess
import unittest
from tools import live_numeric_widgets as n


def fixture():
    return dict(kind=n.KIND,key='id:heading',box=[240,240,900,570],stamp=10,
                range=dict(key='id:horizon',box=[270,330,325,25],label='Time Period',min=1,max=40,step=1,value=30),
                result=dict(key='id:result',box=[765,400,109,24],labelKey='id:final',label='Final Balance:',
                            labelBox=[739,370,95,16],value='$13,402.22'))


class NumericWidgets(unittest.TestCase):
    def test_original_numeric_readout_and_control_are_distinct(self):
        x=fixture()
        class Page:
            url='https://preview.invalid/'
            def evaluate(self,js):return copy.deepcopy(x)
        p=Page()
        self.assertEqual(n.observe(p),x)
        x['range']['value']=50
        self.assertIsNone(n.observe(p))
        x['range']['value']=30
        x['result']['box']=x['range']['box']
        self.assertIsNone(n.observe(p))
        x['result']['box']=[765,400,109,24]
        x['result']['value']='Submit 123'
        self.assertIsNone(n.observe(p))
        p.url+='?altered'
        self.assertIsNone(n.observe(p))

    def test_native_associated_label_suffix_and_safety_classification(self):
        part=n.OBSERVE_JS.split(' function stableLabel(raw,current){',1)[1].split(' function controlName',1)[0]
        ranking=n.OBSERVE_JS.split(' function rank(s){',1)[1].split(' function intersects',1)[0]
        unsafe=next(s for s in n.OBSERVE_JS.splitlines() if s.strip().startswith('const unsafe='))
        checks=r"""
const assert=(x)=>{if(!x)throw Error('label contract');};
assert(stableLabel('Time Period: 30 years','30')==='Time Period');
assert(stableLabel('Time Period: 31 years','30')==='Time Period: 31 years');
assert(stableLabel('Time 30x','30')==='Time 30x');
assert(stableLabel('  Amount:  5','5')==='Amount');
assert(rank('Final Balance:')===3);
assert(rank('Your payment')===0);
assert(rank('Period 30 years')===0);
"""
        import json
        js=("new Function('return ('+"+json.dumps(n.OBSERVE_JS)+"+')');"+unsafe+
            "const clean=s=>String(s||'').trim().replace(/\\s+/g,' ');const stableLabel=function(raw,current){"+
            part+";const rank=function(s){"+ranking+";"+checks)
        subprocess.run(['node','-e',js],check=True)
