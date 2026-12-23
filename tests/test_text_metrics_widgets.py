import copy
import json
import subprocess
import unittest
from tools import text_metrics_widgets as w


def snapshot():
    a=dict(key='id:w',box=[750,302,18,19],labelKey='id:wl',label='Word Count',labelBox=[705,270,86,18],value='0',metric='words')
    b=dict(key='id:c',box=[912,302,18,19],labelKey='id:cl',label='Characters (with spaces)',labelBox=[850,270,155,18],value='0',metric='characters')
    return dict(kind=w.KIND,key='id:worksheet',stamp=101,box=[300,270,705,230],
                input=dict(key='id:input',box=[300,310,380,190],label='Start typing or paste your text here',value='',tag='textarea'),
                result={k:v for k,v in a.items() if k!='metric'},metrics=[a,b])


class TextMetricsWidgets(unittest.TestCase):
    def test_two_separate_real_zero_glyphs_and_only_known_sample_inputs(self):
        x=snapshot()
        class Page:
            url='https://preview.invalid/'
            def evaluate(self,j):return copy.deepcopy(x)
        p=Page()
        self.assertEqual(w.observe(p),x)
        x['metrics'][1]['label']='Characters (excluding spaces)'
        self.assertIsNone(w.observe(p))
        x['metrics'][1]['label']='Character Count'
        x['metrics'][1]['value']='1'
        self.assertIsNone(w.observe(p))
        x['input']['value']=w.SAMPLES[1]
        x['metrics'][1]['value']='42'
        self.assertIsNotNone(w.observe(p))
        x['metrics'][1]['box']=x['metrics'][0]['box']
        self.assertIsNone(w.observe(p))
        x=snapshot()
        x['input']['value']='unapproved pasted text'
        self.assertIsNone(w.observe(p))
        body=w.OBSERVE_JS.split(' function kind(x){',1)[1].split(' function key(',1)[0]
        script=("new Function('return ('+"+json.dumps(w.OBSERVE_JS)+"+')');"
                "const clean=x=>String(x||'').trim().replace(/\\s+/g,' ');const kind=function(x){"+body+
                ";if(kind('Word Count')!=='words'||kind('Characters (with spaces)')!=='characters'||"
                "kind('Characters (excluding spaces)')||kind('words per minute'))throw Error('metric semantics');")
        subprocess.run(['node','-e',script],check=True)


    def test_unique_passive_sibling_pair_beats_summary_duplicate(self):
        body=w.OBSERVE_JS.split(' function choosePair(candidates){',1)[1].split(' const title=clean',1)[0]
        rules=r"""
const active='input';const document={body:{}};
const overlap=(a,b)=>a[0]<b[0]+b[2]&&a[0]+a[2]>b[0]&&a[1]<b[1]+b[3]&&a[1]+a[3]>b[1];
function node(parentElement,blocked=false){return {parentElement,closest:()=>null,querySelector:()=>blocked};}
const site=node(document.body,true),wrap=node(site),panel=node(wrap),summary=node(wrap);
function item(owner,metric,id,x){
  return {owner,metric,key:id,labelKey:id+' label',box:[x,140,20,15],labelBox:[x,101,65,15]};
}
const w=item(node(panel),'words','first word',120),c=item(node(panel),'characters','chars',275);
const duplicate=item(node(summary),'words','summary word',580);
const equal=item(node(panel),'words','same panel word',440);
if(choosePair([w,c,duplicate])?.a!==w || choosePair([w,c,equal])!==null)throw Error('ambiguous metrics');
panel.querySelector=()=>true;wrap.querySelector=()=>true;
if(choosePair([w,c,duplicate])!==null)throw Error('non-passive metric panel');
"""
        # Declarations in rules are evaluated before mocked pair calls.
        shell="new Function('return ('+"+json.dumps(w.OBSERVE_JS)+"+')');const choosePair=function(candidates){"+body+";"+rules
        subprocess.run(['node','-e',shell],check=True)

    def test_multiline_placeholder_has_strict_statistical_tail(self):
        body=w.OBSERVE_JS.split(' function safePlaceholder(raw){',1)[1].split(' function kind(',1)[0]
        keep='\n'.join(s for s in w.OBSERVE_JS.splitlines() if s.strip().startswith(('const avoid=','const inputDescribed=','const clean=')))
        checks=r"""
const check=(x)=>{if(!x)throw Error('multiline hint contract');};
check(safePlaceholder('Paste or type your content here...\n\n\u2728 Live stats update as you type...')==='Paste or type your content here');
check(safePlaceholder('Paste or type your text here\u2026\n\u2728 Live stats update as you type\u2026')===safePlaceholder('Paste or type your text here...\n\u2728 Live stats update as you type...'));
check(safePlaceholder('Type or paste your string here\r\n\u2022 Counts update as you type.')==='Type or paste your string here');
check(safePlaceholder('Paste or type your content here...\n\u2728 Upload to update as you type...')===null);
check(safePlaceholder('Paste or type your content here...\n<em>Live stats update as you type</em>')===null);
check(safePlaceholder('Paste or type your content here...\nAnother unrelated instruction')===null);
check(safePlaceholder('Paste or type your content here...\nCounts update as you type.\nLive stats update as you type.\nCounts update as you type.')===null);
"""
        js=keep+';const safePlaceholder=function(raw){'+body+';'+checks
        subprocess.run(['node','-e',js],check=True)
