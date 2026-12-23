import unittest
import shutil
import subprocess
from tools import native_markdown_editor as editor


class Fixture:
    url='https://preview.invalid/index.html'
    def __init__(self,reject_focus=False):
        self.trace=[];self.focus=False;self.sample=None;self.reject=reject_focus
        self.mouse=self;self.keyboard=self
    def evaluate(self,source,samples):
        return dict(kind='native-markdown-editor',key='id:editor',previewKey='id:preview',
            box=[100,100,500,600],previewBox=[650,100,500,600],point=[112,128],
            stamp=4.5,focused=self.focus,empty=not self.sample,demo=bool(self.sample),matchedSample=self.sample)
    def click(self,x,y):self.trace.append('click');self.focus=not self.reject
    def move(self,x,y):self.trace.append('hover')
    def press(self,k):self.trace.append(k)
    def insert_text(self,text):
        self.trace.append('type')
        self.sample=next(k for k,v in editor.markup_proof.SAMPLES.items() if v==text)
    def wait_for_timeout(self,ms):pass


class EditorBehavior(unittest.TestCase):
    def test_verified_declared_title_is_private_and_same_document_only(self):
        regular=b'<!doctype html><html><head><!-- <title>fake</title> --><title>Markdown Editor</title></head><body></body></html>'
        self.assertEqual(editor._declared_title(regular),'Markdown Editor')
        for unsafe in (
            b'<head><title>Markdown Editor</title><title>Other</title></head>',
            b'<head><title>Markdown Editor {{doc}}</title></head>',
            b'<head><title>Markdown Editor login</title></head>',
            b'<head><script>const t="<title>Markdown Editor</title>";</script></head>',
            b'<head><!--<title>Markdown Editor</title>--></head>',
            b'<head><title data-bind="t">Markdown Editor</title></head>',
        ):
            self.assertIsNone(editor._declared_title(unsafe))
        class Dynamic(Fixture):
            main_frame=object()
            stamp=4.5
            def on(self,key,callback):self.callback=callback
            def evaluate(self,source,arg=None):
                if source=='()=>performance.timeOrigin':return self.stamp
                if (arg or {}).get('declared')!={'path':'/index.html','stamp':self.stamp}:return None
                return dict(super().evaluate(source,arg),stamp=self.stamp)
        page=Dynamic()
        self.assertIsNone(editor.observe(page))
        self.assertTrue(editor.bind_declared(page,regular))
        self.assertIsNotNone(editor.observe(page))
        self.assertIsNone(editor.observe(Dynamic()))
        page.stamp=5.
        self.assertIsNone(editor.observe(page))
        self.assertTrue(editor.bind_declared(page,regular))
        page.callback(page.main_frame)
        self.assertIsNone(editor.observe(page))

    def test_native_passive_editor_parent_rejects_unrelated_form_controls(self):
        node=shutil.which('node')
        if not node:self.skipTest('Node syntax checker not available')
        start=editor.SOURCE.index(' function passiveForm(')
        end=editor.SOURCE.index(' function key(',start)
        fixture=r'''
const assert=require('node:assert/strict');
global.getComputedStyle=()=>({display:'block'});
const root={closest:()=>form,contains:()=>false};
const form={hasAttribute:k=>attrs.includes(k),querySelector:()=>extra,contains:()=>true};
const hidden={tagName:'TEXTAREA',form,hidden:true,hasAttribute:()=>false};
const input={form,hasAttribute:()=>false};
let attrs=[],extra=null;
form.elements=[input,hidden];
assert.equal(passiveForm(root,input),true);
for(const attr of ['action','target','method']){
  attrs=[attr];assert.equal(passiveForm(root,input),false);
}
attrs=[];extra={};assert.equal(passiveForm(root,input),false);
extra=null;form.elements=[input,hidden,{}];assert.equal(passiveForm(root,input),false);
form.elements=[input,hidden];hidden.hidden=false;assert.equal(passiveForm(root,input),false);
hidden.hidden=true;input.hasAttribute=k=>k==='formtarget';assert.equal(passiveForm(root,input),false);
'''
        q=subprocess.run([node,'-'],input=editor.SOURCE[start:end]+fixture,text=True,capture_output=True,timeout=5)
        self.assertEqual(q.returncode,0,q.stderr)

    def test_measured_line_hit_skips_obstruction_and_refuses_all_blocked(self):
        node=shutil.which('node')
        if not node:self.skipTest('Node not available')
        start=editor.SOURCE.index(' function linePoint(')
        end=editor.SOURCE.index(' function passiveForm(',start)
        fixture=r"""
const assert=require('node:assert/strict');
const reject='iframe';
const measurable=()=>true;
const NodeFilter={SHOW_TEXT:4};
const layer={closest:()=>null};
const line={contains:n=>n===child||n===button,closest:()=>null};
const child={closest:()=>null};
const button={closest:()=>button};
let mode=0;
const document={
  createTreeWalker(){let count=0;return {nextNode:()=>count++?null:{nodeValue:'Text',parentElement:child}};},
  createRange(){return {selectNodeContents(){},getClientRects:()=>[{x:24,y:10,width:28,height:10}]};},
  elementFromPoint(x,y){return mode===0&&x===31&&y===15?child:
    mode===1?button:layer;}
};
assert.deepEqual(linePoint(line,[20,7,100,16],[18,6,150,80]),[31,15]);
mode=1;
assert.equal(linePoint(line,[20,7,100,16],[18,6,150,80]),null);
mode=2;
assert.equal(linePoint(line,[20,7,100,16],[18,6,150,80]),null);
mode=0;
assert.equal(linePoint(line,[20,7,100,16],[33,6,150,80]),null);
"""
        q=subprocess.run([node,'-'],input=editor.SOURCE[start:end]+fixture,text=True,capture_output=True,timeout=5)
        self.assertEqual(q.returncode,0,q.stderr)

    def test_trusted_ui_path_and_refusal_without_native_focus(self):
        p=Fixture();row=editor.candidate_rows(p)[0]
        self.assertEqual(row['markupPreviewKey'],'id:preview')
        self.assertTrue(editor.hover(p,row,'markup:heading'))
        self.assertEqual(p.trace,['hover'])
        self.assertTrue(editor.apply(p,row,'markup:heading'))
        self.assertEqual(p.trace,['hover','click','Control+A','type'])
        self.assertTrue(editor.apply(p,row,'markup:list'))
        self.assertEqual(p.sample,'markup:list')
        bad=Fixture(True);row=editor.candidate_rows(bad)[0]
        with self.assertRaises(editor.EditorRejected):editor.apply(bad,row,'markup:heading')
        self.assertEqual(bad.trace,['click'])


if __name__=='__main__':
    unittest.main()
