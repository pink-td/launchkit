import copy
import subprocess
import unittest
from tools import native_palette_widgets as p


def facts():
    a=dict(key='id:red',hex='#aa3311',hexText='#AA3311',rgb=[170,51,17],
           sampleBox=[350,340,18,18],labelBox=[370,388,50,15],box=[330,320,120,100])
    b=dict(key='id:blue',hex='#1e649a',hexText='#1E649A',rgb=[30,100,154],
           sampleBox=[487,340,18,18],labelBox=[500,388,50,15],box=[470,320,120,100])
    return dict(kind='native-palette',key='id:palette',stamp=1,box=[320,310,280,120],
                entries=[a,b],generate=dict(key='id:generate',box=[350,240,150,35],label='Generate Palette'),
                size=dict(key='id:size',box=[530,240,150,35],label='Colors',min=2,max=8,step=1,value=2))


class NativePalette(unittest.TestCase):
    def test_unique_within_native_observer_binding_and_css_color_contract(self):
        r=facts()
        class Page:
            url='https://preview.invalid/'
            def evaluate(self,js):return copy.deepcopy(r)
        page=Page()
        self.assertEqual(p.observe(page),r)
        r['entries'][0]['rgb'][0]=169
        self.assertIsNone(p.observe(page))
        r['entries'][0]['rgb'][0]=170
        r['entries'][0]['labelBox']=[110,120,18,18]
        self.assertIsNone(p.observe(page))
        page.url+='?alien'
        self.assertIsNone(p.observe(page))
        self.assertTrue(p.selector('dom:0/1/2/3/4/5/6/7/8/9').endswith(' > :nth-child(10)'))
        body=p.OBSERVE_JS.split(' function rgb(s){',1)[1].split(' function nearText',1)[0]
        contract="const rgb=function(s){"+body+";const check=(x)=>{if(!x)throw Error('CSS paint');};"
        contract+="check(rgb({backgroundColor:'rgb(170, 51, 17)',backgroundImage:'none'}).join(',')==='170,51,17');"
        contract+="check(!rgb({backgroundColor:'rgba(170, 51, 17, .5)',backgroundImage:'none'}));"
        contract+="check(!rgb({backgroundColor:'rgb(170, 51, 17)',backgroundImage:'linear-gradient(red,blue)'}));"
        subprocess.run(['node','-e',"new Function('return ('+"+repr(p.OBSERVE_JS)+"+')');"+contract],check=True)
