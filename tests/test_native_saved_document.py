"""Owned Windows Edge fixtures for durable native document save; no public program executed."""
import os, unittest
from tools import native_saved_document as D

HEADERS={"content-security-policy":"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; frame-src 'none'; worker-src 'none'"}
URL="https://preview.invalid/index.html"
STYLE="""<style>body{margin:40px;background:#faf3e8;font:22px Arial} main,section{width:800px;display:grid;gap:16px}
h1{margin:0}button,input,textarea,div[contenteditable]{font:inherit;padding:10px;border:1px solid #999}
button{justify-self:start}textarea,div[contenteditable]{height:140px;box-sizing:border-box;background:white}
input{width:660px}label{display:block}</style>"""
A="""<header><button id=save type=button>Save</button></header><main><h1>Draft Notebook</h1>
<section><input id=title type=text placeholder="Note title"><div id=body contenteditable=true></div></section></main>"""
B="""<main><h1>Draft Notebook</h1><section><label>Document title<input id=title type=text></label>
<textarea id=body aria-label="Document body"></textarea><button id=save type=button>Save document</button></section></main>"""
SCRIPT="""<script>
const title=document.getElementById('title'),body=document.getElementById('body'),save=document.getElementById('save');
const draft=JSON.parse(localStorage.getItem('draft')||'null');
function read(){return body.nodeName==='TEXTAREA'?body.value:body.innerText}
function set(v){if(body.nodeName==='TEXTAREA')body.value=v;else body.textContent=v}
function store(){localStorage.setItem('draft',JSON.stringify([title.value,read()]))}
if(draft){title.value=draft[0];set(draft[1])}
save.addEventListener('click',store);
</script>"""


class SavedDocumentTest(unittest.TestCase):
    def test_reopen_not_replaced_by_unproved_clip(self):
        row={"savedDocumentKey":"id:only"}
        self.assertEqual(D.verify({}, {}, {},[dict(row=row,op=D.OP,value=D.PROBE)]),(None,0))
        self.assertNotIn("http",D.BODY)
        self.assertNotEqual(D.TITLE,D.BODY)

    @unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_DOCUMENT_EDGE")=="1","opt-in isolated Edge fixture")
    def test_two_layouts_and_reopen_negatives(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,args=[
                 "--disable-background-networking","--disable-extensions","--disable-sync",
                 "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9",
                 "--proxy-bypass-list=<-loopback>"])
            def exercise(layout,control,src=SCRIPT,*,allow_reload=True):
                ctx=browser.new_context(viewport={"width":1600,"height":1000},service_workers="block",accept_downloads=False)
                served=[0]
                def route(r):
                    if r.request.url==URL and r.request.resource_type=="document" and served[0]<(2 if allow_reload else 1):
                        served[0]+=1
                        return r.fulfill(status=200,content_type="text/html",headers=HEADERS,
                                         body="<!doctype html><title>Document Fixture</title>"+STYLE+layout+src)
                    return r.abort()
                ctx.route("**/*",route);ctx.route_web_socket("**/*",lambda s:s.close())
                try:
                    page=ctx.new_page()
                    page.goto(URL)
                    rows=D.candidate_rows(page)
                    if not rows:return None,None
                    row=rows[0]; frames=[page.screenshot(type="jpeg",quality=92,caret="hide")]
                    page._studio_check_retained_state=lambda:page.reload(wait_until="domcontentloaded")
                    def capture():frames.append(page.screenshot(type="jpeg",quality=92,caret="hide"))
                    a=D.perform(page,row,control=control,checkpoint=capture);capture()
                    try:b=D.retained(page,a)
                    except Exception:
                        if allow_reload:raise
                        b=None
                    if b:capture()
                    return row,dict(frames=frames,savedDocumentReceipt=a,savedDocumentRetained=b)
                finally:ctx.close()
            try:
                blocked_font='<link rel=stylesheet href="https://assets.invalid/font-style.css">'
                for layout in (A,blocked_font+B):
                    with self.subTest(layout=layout[:24]):
                        row,n=exercise(layout,True);_,a=exercise(layout,False);_,b=exercise(layout,False)
                        self.assertIsNotNone(row)
                        plan=[dict(row=row,op=D.OP,value=D.PROBE)]
                        result,pixels=D.verify(n,a,b,plan)
                        self.assertIsNotNone(result,[(q['savedDocumentReceipt'],q['savedDocumentRetained']) for q in (n,a,b)])
                        self.assertGreater(pixels,60)
                        self.assertEqual(result["surface"]["separateReopenWitnesses"],2)
                        self.assertEqual(len(a["frames"]),5)
                        self.assertEqual([s["phase"] for s in a["savedDocumentReceipt"]["steps"]],["title","body","save"])
                        self.assertEqual(D.verify(n,a,a,plan),(None,0))
                _,auto=exercise(A,True,SCRIPT.replace("save.addEventListener('click',store);","body.addEventListener('input',store);"))
                self.assertIsNone(auto["savedDocumentRetained"])
                _,toast=exercise(A,False,SCRIPT.replace("save.addEventListener('click',store);","save.addEventListener('click',()=>save.title='Saved');"))
                self.assertIsNone(toast["savedDocumentRetained"])
                _,without_reload=exercise(A,False,allow_reload=False)
                self.assertIsNone(without_reload["savedDocumentRetained"])
                self.assertIsNone(exercise(A.replace('placeholder="Note title"','type="password"'),False)[0])
            finally:browser.close()
