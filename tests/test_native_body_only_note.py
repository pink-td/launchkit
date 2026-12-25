"""Opt-in real isolated Edge with self-owned one-field note layouts."""
import os
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/".runtime")]
from tools import native_body_only_note as N

URL="https://preview.invalid/index.html"
CSP="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; worker-src 'none'"
DYNAMIC="""<main id=workspace><h1>Local Notes</h1>
<label for=entry>Note body:</label><textarea id=entry></textarea>
<section aria-label="Saved notes" id=notes></section></main>"""
PEER="""<div id=workspace><h2>Minimal Notes</h2><textarea id=entry placeholder="insert your note .."></textarea>
<button id=add>Submit</button></div>"""
SCRIPT="""<script>
const items=JSON.parse(localStorage.getItem('fixture-notes')||INITIAL);
const place=document.querySelector('section')||workspace;
const entry=document.querySelector('#entry');
function show(){
 for(const n of place.querySelectorAll('.note'))n.remove();
 if(!items.length&&place.tagName==='SECTION'){
  const e=document.createElement('p');e.className='note';e.textContent='No notes yet.';place.appendChild(e);
 }
 for(const text of items){
  let r;
  if(place.tagName==='SECTION'){
   r=document.createElement('article');const p=document.createElement('p');p.textContent=text;r.append(p);
  }else{
   r=document.createElement('div');const row=document.createElement('div'),i=document.createElement('i');
   i.textContent='December 25, 2026';row.append(i);r.append(row,document.createTextNode(text));
  }
  r.className='note';place.append(r);
 }
}
function save(){
 if(!entry.value)return;
 OVERWRITE
 items.push(entry.value);
 STORE
 CLEAR
 show();
}
function showButton(){
 if(!entry.value||document.querySelector('#add'))return;
 const btn=document.createElement('button');btn.id='add';btn.textContent='Submit';SPOT;
 btn.onclick=save;
}
const permanent=document.querySelector('#add');
if(permanent)permanent.onclick=save;
entry.oninput=()=>{showButton();AUTO};
show();
</script>"""
STYLE="""<meta charset=utf-8><style>body{font:18px Arial;color:#222} main,#workspace{max-width:630px}
textarea{width:400px;height:65px;display:block} button{display:block;width:160px;height:30px;margin:6px 0}
article,.note{padding:8px;border:1px solid #bbb;margin:8px 0;min-height:30px} p{margin:2px}</style>"""


def markup(dynamic=False,wrong="",passive=False):
    body=DYNAMIC if dynamic else PEER
    s=SCRIPT.replace("INITIAL",'"[]"' if dynamic else """'["Existing local note."]'""")
    s=s.replace("OVERWRITE","items.length=0;" if wrong=="overwrite" else "")
    s=s.replace("CLEAR","" if wrong=="not cleared" else "entry.value='';")
    s=s.replace("STORE","" if wrong=="not stored" else "localStorage.setItem('fixture-notes',JSON.stringify(items));")
    s=s.replace("AUTO","save();" if wrong=="automatic" else "")
    s=s.replace("SPOT","document.querySelector('header').append(btn)" if wrong=="toolbar" else "entry.after(btn)")
    if wrong=="toolbar":body=body.replace('<h1>Local Notes</h1>','<h1>Local Notes</h1><header></header>')
    if wrong=="title plus body":body=body.replace('<textarea','<input placeholder="Note title"><textarea')
    if wrong=="wrong workspace":body=body.replace("Minimal Notes","Submit request")
    if wrong=="navigation":s=s.replace("if(!entry.value)return;","if(!entry.value)return;location.hash='somewhere';")
    sheet=STYLE.replace("<style>","<style>@import url('https://fixture-style.invalid/note.css');",1) if passive else STYLE
    return "<!doctype html>"+sheet+body+s


@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_BODY_ONLY_NOTE_EDGE")=="1","opt in to isolated real Edge")
class BodyOnlyEdge(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        p=sync_playwright().start();self.addCleanup(p.stop)
        self.b=p.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,
           args=["--disable-background-networking","--disable-sync","--disable-extensions",
                 "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9"])
        self.addCleanup(self.b.close)

    def open(self,**kw):
        c=self.b.new_context(service_workers="block",accept_downloads=False,viewport={"width":1600,"height":1000})
        self.addCleanup(c.close)
        c.route_web_socket("**/*",lambda ws:ws.close())
        def route(r):
            if r.request.url==URL:
                r.fulfill(body=markup(**kw),content_type="text/html; charset=utf-8",headers={"content-security-policy":CSP})
            else:r.abort()
        c.route("**/*",route)
        p=c.new_page();p.goto(URL)
        return p

    def trial(self,*,dynamic,control):
        p=self.open(dynamic=dynamic,passive=not dynamic)
        events=[]
        p.on("requestfailed",lambda r:events.append((r.resource_type,r.failure)))
        row=N.candidate_rows(p)[0]
        self.assertEqual(row["bodyNoteButton"] is None,dynamic)
        f=p.screenshot()
        result=N.perform_one(p,row,control=control)
        g=p.screenshot()
        self.assertIsNone(N.retained(p,result))
        self.assertEqual(p.evaluate("performance.timeOrigin"),result["stamp"])
        p._studio_check_retained_state=lambda:p.reload(wait_until="domcontentloaded")
        retained=N.retained(p,result)
        self.assertIsNotNone(retained)
        self.assertEqual(len(retained["old"]),0 if dynamic else 1)
        if not dynamic:self.assertIn(("stylesheet","csp"),events)
        return row,dict(bodyNoteReceipt=result,bodyNoteRetained=retained,frames=[f,g],
                        bodyNoteRetainedFrames=[f,p.screenshot()])

    def test_dynamic_and_peer_native_layout_with_independent_reopen_and_real_pixels(self):
        for dynamic in (False,True):
            with self.subTest(dynamic=dynamic):
                row,n=self.trial(dynamic=dynamic,control=True)
                _,a=self.trial(dynamic=dynamic,control=False)
                _,b=self.trial(dynamic=dynamic,control=False)
                plan=[dict(op=N.OP,value=N.PROBE,row=row)]
                evidence,pixels=N.verify(n,a,b,plan)
                self.assertGreater(pixels,0)
                self.assertEqual(evidence["visibleResult"],N.TEXT)
                self.assertEqual(len(evidence["surface"]["witnesses"]),2)
                self.assertEqual(N.verify(n,a,{**b,"bodyNoteRetainedFrames":n["bodyNoteRetainedFrames"]},plan),(None,0))
                self.assertEqual(N.verify(n,a,a,plan),(None,0))
                self.assertEqual(N.verify(n,a,{**b,"frames":n["frames"]},plan),(None,0))

    def test_reject_ambiguous_submit_autosave_overwrite_echo_and_lost_record(self):
        for why in ("wrong workspace","title plus body","toolbar","automatic","overwrite","not cleared","navigation","not stored"):
            with self.subTest(why=why):
                p=self.open(dynamic=(why=="toolbar"),wrong=why)
                opts=N.candidate_rows(p)
                if why in ("wrong workspace","title plus body"):
                    self.assertEqual(opts,[]);continue
                if why=="not stored":
                    a=N.perform_one(p,opts[0],control=False)
                    p._studio_check_retained_state=lambda:p.reload(wait_until="domcontentloaded")
                    self.assertIsNone(N.retained(p,a))
                else:
                    with self.assertRaises(N.Rejected):N.perform_one(p,opts[0],control=why=="automatic")


if __name__=="__main__":
    unittest.main()
