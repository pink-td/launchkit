"""Self-owned note fixtures; opted-in real Edge with no network or external files."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / ".runtime")]

from tools.native_note_collection import candidate_rows, perform_one, retained, stable_after_reopen, shows, verify, Rejected, SAMPLES, OP, PROBE

URL = "https://preview.invalid/index.html"
CSP = "default-src 'none'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; worker-src 'none'"
EDITOR = """<label for=t>Note Title:</label><input id=t type=text>
<label for=c>Note Content:</label><textarea id=c></textarea>
<button id=add>Add Note</button>"""
SCRIPT = """
const state=JSON.parse(localStorage.getItem('records')||'[["Previous note","Already recorded."]]');
function render(){
 results.replaceChildren();
 for(const [title,body] of state){
  const card=document.createElement('article'),h=document.createElement('h3'),p=document.createElement('p');
  h.textContent=title;p.textContent=body;card.append(h,p);results.append(card);
 }
}
function save(){if(!t.value||!c.value)return;state.push([t.value,c.value]);
 localStorage.setItem('records',JSON.stringify(state));render();t.value=c.value='';}
render();
"""
DOC = """<!doctype html><meta charset=utf-8><main>{editor}<section id=results></section></main>
<script>{script}</script>"""


@unittest.skipUnless(os.name == "nt" and os.environ.get("STUDIO_TEST_NATIVE_NOTE_EDGE") == "1", "opt in to isolated Edge")
class NoteEdge(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        self.addCleanup(p.stop)
        b = p.chromium.launch(channel="msedge", headless=True, chromium_sandbox=True,
            args=["--disable-background-networking","--disable-sync","--disable-extensions",
                  "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9"])
        self.addCleanup(b.close)
        self.browser = b

    def page(self, *, form=False, fixture="", script=None, empty=False):
        context = self.browser.new_context(service_workers="block", accept_downloads=False,viewport={"width":1600,"height":1000})
        self.addCleanup(context.close)
        context.route_web_socket("**/*", lambda s:s.close())
        wrapper = "<form id=editor>" if form else "<div id=editor>"
        editor = wrapper + (fixture or EDITOR) + ("</form>" if form else "</div>")
        if script is None:
            script = SCRIPT+("editor.onsubmit=e=>{e.preventDefault();save()}" if form else "add.onclick=save")
        template=DOC
        if empty:
            template=template.replace("<section id=results></section>",
                "<section><h2>Notes collection</h2><div id=results></div></section>")
            script=script.replace('[["Previous note","Already recorded."]]','[]').replace(
                "results.replaceChildren();","results.replaceChildren(); if(!state.length)results.innerHTML='<p>No records yet.</p>';")
        markup = template.format(editor=editor,script=script)
        def route(r):
            if r.request.url==URL:
                r.fulfill(body=markup,content_type="text/html; charset=utf-8",headers={"content-security-policy":CSP})
            else:
                r.abort()
        context.route("**/*",route)
        p=context.new_page()
        p.goto(URL)
        return p

    def sample(self, page, *, control):
        row=candidate_rows(page)[0]
        initial=page.screenshot()
        receipt=perform_one(page,row,control=control)
        self.assertIsNone(retained(page,receipt))
        self.assertEqual(page.evaluate("performance.timeOrigin"),receipt["stamp"])
        def reopen():
            page.reload(wait_until="domcontentloaded")
        page._studio_check_retained_state=reopen
        reread=retained(page,receipt)
        self.assertIsNotNone(reread)
        self.assertNotEqual(reread["stamp"],receipt["stamp"])
        self.assertTrue(stable_after_reopen(page,reread))
        return row,dict(frames=[initial,page.screenshot()],noteCollectionReceipt=receipt,noteCollectionRetained=reread)

    def test_single_native_actions_and_two_independent_reopens(self):
        for form in (False,True):
            with self.subTest(form=form):
                row,negative=self.sample(self.page(form=form),control=True)
                _,first=self.sample(self.page(form=form),control=False)
                _,replay=self.sample(self.page(form=form),control=False)
                plan=[dict(op=OP,value=PROBE,row=row)]
                proof,pixels=verify(negative,first,replay,plan)
                self.assertGreater(pixels,0)
                self.assertEqual(len(proof["surface"]["witnesses"]),2)
                self.assertEqual(proof["matched"],[SAMPLES[0][1]])
                self.assertTrue(shows(first,-1,proof["surface"]))
                self.assertFalse(shows(first,0,proof["surface"]))
                self.assertFalse(shows(negative,-1,proof["surface"]))
                self.assertEqual(first["noteCollectionRetained"]["inventory"],
                    [list(SAMPLES[0]),["Previous note","Already recorded."]])
                self.assertEqual(len(first["noteCollectionReceipt"]["setup"]),2)
                self.assertEqual(verify(negative,first,first,plan),(None,0))
                self.assertEqual(verify(negative,first,{**replay,"frames":negative["frames"]},plan),(None,0))

    def test_empty_collection_help_is_not_an_old_card(self):
        row,negative=self.sample(self.page(empty=True),control=True)
        _,first=self.sample(self.page(empty=True),control=False)
        _,replay=self.sample(self.page(empty=True),control=False)
        proof,pixels=verify(negative,first,replay,[dict(op=OP,value=PROBE,row=row)])
        self.assertGreater(pixels,15)
        self.assertEqual(proof["surface"]["collectionKey"],"id:results")
        self.assertEqual(first["noteCollectionRetained"]["inventory"],[list(SAMPLES[0])])

    def test_refuses_echo_auto_save_overwrite_and_navigation(self):
        variants=[
            ("toast",EDITOR,SCRIPT.replace("render();t.value","results.setAttribute('aria-live','polite');render();t.value")+"add.onclick=save"),
            ("auto",EDITOR,SCRIPT+"c.oninput=save"),
            ("duplicate",EDITOR+"<button>Create Note</button>",SCRIPT+"add.onclick=save"),
            ("overwrite",EDITOR,SCRIPT.replace("state.push","state.length=0;state.push")+"add.onclick=save"),
            ("url",EDITOR,SCRIPT+"add.onclick=()=>{location.hash='other'}"),
            ("external form","<form action='https://else.invalid/save'>"+EDITOR+"</form>",SCRIPT),
            ("delete name",EDITOR.replace("Add Note","Clear All Notes"),SCRIPT+"add.onclick=save"),
        ]
        for name,fixture,script in variants:
            with self.subTest(name=name):
                page=self.page(fixture=fixture,script=script)
                rows=candidate_rows(page)
                with self.assertRaises(Rejected):
                    perform_one(page,rows[0] if rows else {},control=name=="auto")
        page=self.page(script=SCRIPT.replace("localStorage.setItem('records',JSON.stringify(state));","")+"add.onclick=save")
        receipt=perform_one(page,candidate_rows(page)[0],control=False)
        page._studio_check_retained_state=lambda: page.reload(wait_until="domcontentloaded")
        self.assertIsNone(retained(page,receipt))


if __name__=="__main__":
    unittest.main()
