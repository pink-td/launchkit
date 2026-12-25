"""Opt-in: real isolated Edge on self-owned native note sidebar fixtures."""
import os
from pathlib import Path
import sys
from time import monotonic
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/".runtime")]
from tools import native_note_sidebar as N

URL="https://preview.invalid/index.html"
CSP="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; worker-src 'none'"
DOC="""<!doctype html><meta charset=utf-8>
<style>
body{color:#242424;background:#fff;font:16px Arial} main{display:flex;align-items:flex-start;gap:36px;}
aside,.shelf{width:290px} .editor{width:740px}
#t,#content{font:16px Arial;box-sizing:border-box;width:700px;padding:10px;display:block;margin:10px 0;outline:none;}
#content{height:180px} #rows>*{display:block;border:0;background:white;color:#242424;cursor:pointer;
 width:270px;padding:8px;text-align:left;font:16px Arial;}
#rows strong,#rows h3,#rows p,#rows span{display:block;margin:2px;font:16px Arial;}
#rows strong,#rows h3{font-weight:bold}
</style>
<main>SHELF<div class=editor id=editor><h2 id=head>New Note</h2>FIELDS<button id=save>SAVE</button></div></main>
<script>
const prior=INITIAL,state=JSON.parse(localStorage.getItem('owned-fixture')||JSON.stringify(prior));
const shelf=document.querySelector('#rows'),t=document.querySelector('#t'),c=document.querySelector('#content');
const h=document.querySelector('#head'),save=document.querySelector('#save');
function editor(note){
 t.value=note?note[0]:'';
 c.value=note?READBACK:'';
 h.textContent=note?'Edit Note':'New Note';
 save.textContent=note?'Update Note':'SAVE';
}
function render(){
 shelf.replaceChildren();
 if(!state.length){const p=document.createElement('p');p.textContent='No notes yet.';shelf.append(p);}
 for(const n of state){
   const row=document.createElement('ROW'),title=document.createElement('TITLE'),preview=document.createElement('PREVIEW');
   title.textContent=n[0];preview.textContent=n[1].length>40?n[1].slice(0,40)+'...':n[1];
   row.append(title,preview);shelf.append(row);
   row.HANDLER=()=>editor(n);
 }
}
save.onclick=()=>{if(!t.value||!c.value)return; MUTATE state.unshift([t.value,c.value]);
 WRITE
 editor(null);render();};
render();
</script>"""


def html(*,alternate=False,wrong=""):
    shelf=('<section class=shelf><h2>Your Notes</h2><button id=new>New Note</button><div id=rows></div></section>'
           if alternate else '<aside><h2>📝 My Notes</h2><div id=rows></div></aside>')
    inputs=('<label for=t>Note Title:</label><input id=t type=text>'
            '<label for=content>Note Content:</label><textarea id=content></textarea>' if alternate else
            '<input id=t type=text placeholder="Note title..."><textarea id=content placeholder="Write your note..."></textarea>')
    signs={"SHELF":shelf,"FIELDS":inputs,"SAVE":"Save Note" if alternate else "💾 Save Note",
           "INITIAL":"[]" if alternate else "[['First local note','Initial note text.'],['Other local note','Other stored information.']]",
           "READBACK":"n[1].slice(0,40)" if wrong=="clipped" else "note[1]",
           "ROW":"button" if alternate else "div","TITLE":"h3" if alternate else "strong",
           "PREVIEW":"span" if alternate else "p","HANDLER":"onmouseenter" if wrong=="hover" else "onclick",
           "MUTATE":"state.length=0;" if wrong=="overwrite" else "",
           "WRITE":"" if wrong=="not stored" else "localStorage.setItem('owned-fixture',JSON.stringify(state));"}
    s=DOC
    for k,v in signs.items():s=s.replace(k,v)
    if wrong=="wrong save":s=s.replace("💾 Save Note","Send Note")
    if wrong=="placeholder":s=s.replace("Write your note...","Message recipient")
    if wrong=="clipped":s=s.replace("note?n[1].slice","note?note[1].slice")
    if wrong=="navigation":s=s.replace("()=>editor(n)","()=>{location.hash='elsewhere';editor(n)}")
    return s


@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_NOTE_SIDEBAR_EDGE")=="1","opt in to isolated Edge")
class SidebarEdge(unittest.TestCase):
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
        c.route_web_socket("**/*",lambda s:s.close())
        def route(r):
            if r.request.url==URL:r.fulfill(body=html(**kw),content_type="text/html; charset=utf-8",headers={"content-security-policy":CSP})
            else:r.abort()
        c.route("**/*",route)
        page=c.new_page();page.goto(URL)
        return page

    @staticmethod
    def shot(page):
        return monotonic(),page.screenshot(type="jpeg",quality=96)

    def run_case(self,*,control,alternate):
        p=self.open(alternate=alternate)
        row=N.candidate_rows(p)[0]
        before=self.shot(p)
        a=N.perform_one(p,row,control=control)
        self.assertEqual(len(a["setup"]),2)
        self.assertGreaterEqual(a["setup"][1]["at"]-a["setup"][0]["at"],.20)
        self.assertGreaterEqual(a["at"]-a["setup"][1]["at"],.32)
        after=self.shot(p)
        self.assertIsNone(N.retained(p,a))
        retained_frames=[]
        def reopen():
            p.reload(wait_until="domcontentloaded")
            retained_frames.append(self.shot(p))
        p._studio_check_retained_state=reopen
        r=N.retained(p,a,checkpoint=lambda:None)
        self.assertIsNotNone(r)
        self.assertEqual(len(r["prior"]),0 if alternate else 2)
        if not control:self.assertGreaterEqual(r["at"]-r["hoverAt"],.32)
        retained_frames.append(self.shot(p))
        return row,dict(noteSidebarReceipt=a,noteSidebarRetained=r,frames=[before,after],noteSidebarRetainedFrames=retained_frames)

    def test_scoped_create_and_full_retained_readback_on_two_layouts(self):
        for alternate in (False,True):
            with self.subTest(alternate=alternate):
                row,n=self.run_case(control=True,alternate=alternate)
                _,a=self.run_case(control=False,alternate=alternate)
                _,b=self.run_case(control=False,alternate=alternate)
                plan=[dict(op=N.OP,value=N.PROBE,row=row)]
                proof,pixels=N.verify(n,a,b,plan)
                self.assertGreater(pixels,0)
                self.assertEqual(len(proof["surface"]["witnesses"]),3)
                self.assertEqual(N.verify(n,a,a,plan),(None,0))
                self.assertEqual(N.verify(n,a,{**b,"noteSidebarRetainedFrames":n["noteSidebarRetainedFrames"]},plan),(None,0))

    def test_reject_wrong_controls_overwrite_and_incomplete_readback(self):
        for wrong in ("placeholder","wrong save","overwrite","not stored","hover","clipped","navigation"):
            with self.subTest(wrong=wrong):
                p=self.open(wrong=wrong)
                opts=N.candidate_rows(p)
                if wrong in ("placeholder","wrong save"):
                    self.assertEqual(opts,[]);continue
                if wrong=="overwrite":
                    with self.assertRaises(N.Rejected):N.perform_one(p,opts[0],control=False)
                    continue
                a=N.perform_one(p,opts[0],control=False)
                p._studio_check_retained_state=lambda:p.reload(wait_until="domcontentloaded")
                self.assertIsNone(N.retained(p,a))


if __name__=="__main__":
    unittest.main()
