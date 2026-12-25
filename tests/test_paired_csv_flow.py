"""Actual browser acceptance of the visible two-file, key and result sequence."""
import os
import unittest
from tools import native_paired_table_compare as P
from tools import paired_csv_inputs as K
from tests.test_native_paired_table_compare import _HEADERS

HTML="""<!doctype html><meta charset=utf-8><title>Local difference audit</title>
<style>
body{font:19px Arial;margin:34px;background:#e1ebea} main{background:white;padding:24px;width:880px}
h2{margin:5px 0} section{padding:8px;margin:5px 0} #actions,#result{display:none}
input[type=file]{display:none} button,label{font:inherit;margin:5px}
table{border-collapse:collapse;margin:12px}td,th{border:1px solid #909890;padding:14px}
</style><main><section><h2>File A</h2><input id=a type=file accept=".csv,.tsv,.txt"></section>
<section><h2>File B</h2><input id=b type=file accept=".csv,.txt,text/csv"></section>
<section id=actions>
<label>Unique key columns</label><div><label><input id=key type=checkbox>Record</label>
<label><input type=checkbox>Value</label></div>
<button id=compare type=button disabled>Compare files</button>
</section>
<section id=result>
<div id=views><button type=button>Added 0</button><button type=button id=changed>Changed 1</button>
<button type=button>Removed 0</button></div><div id=output></div>
</section></main>
<script>
const q=id=>document.getElementById(id);
const ready=()=>{q('actions').style.display=q('a').files.length&&q('b').files.length?'block':'none'};
q('a').addEventListener('change',ready);q('b').addEventListener('change',ready);
q('key').addEventListener('change',()=>{q('compare').disabled=!q('key').checked});
const get=async id=>new Map((await q(id).files[0].text()).trim().split('\\n').slice(1).map(s=>s.split(',')));
const add=(owner,tag,text)=>{const el=document.createElement(tag);el.textContent=text;owner.append(el);return el};
q('compare').addEventListener('click',async()=>{
 const a=await get('a'), b=await get('b');
 const edits=[...a.keys()].filter(x=>b.has(x)&&a.get(x)!==b.get(x));
 if(edits.length!==1)return;
 q('result').style.display='block';
 q('changed').addEventListener('click',()=>{
   const t=add(q('output'),'table',''),head=add(add(t,'thead',''),'tr','');
   add(head,'th','Record');add(head,'th','Changed Fields (Old → New)');
   const id=edits[0],line=add(add(t,'tbody',''),'tr','');add(line,'td',id);
   const cell=add(line,'td','');
   for(const [tag,value] of [['strong','Value'],['span',' '+a.get(id)],['b',' → '],['span',b.get(id)]])
      add(cell,tag,value);
 },{once:true});
});
</script>"""


@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_PAIR_FLOW_EDGE")=="1","opt-in isolated Edge")
class PairedCSVActualFlow(unittest.TestCase):
    def test_keys_reveal_native_known_row_without_a_site_adapter(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,
                args=["--disable-background-networking","--disable-extensions","--disable-sync",
                      "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9",
                      "--proxy-bypass-list=<-loopback>"])
            def run(control):
                ctx=browser.new_context(viewport={"width":1600,"height":1000},service_workers="block",accept_downloads=False)
                ctx.route_web_socket("**/*",lambda socket:socket.close())
                def route(r):
                    if r.request.url=="https://preview.invalid/index.html" and r.request.resource_type=="document":
                        return r.fulfill(status=200,headers=_HEADERS,content_type="text/html",body=HTML)
                    return r.abort()
                ctx.route("**/*",route)
                try:
                    page=ctx.new_page()
                    page.goto("https://preview.invalid/index.html")
                    binding=K.discover(page)
                    self.assertFalse(binding["button"]["visible"])
                    self.assertFalse(binding["button"]["enabled"])
                    [row]=P.candidate_rows(page)
                    self.assertEqual(row["pairedTableMode"],"semantic")
                    receipt=P.perform(page,row,control=control)
                    frames=[];surfaces=[]
                    for _ in range(2):
                        page.wait_for_timeout(140)
                        proof=P.observe(page)
                        surfaces.append([proof] if proof else [])
                        frames.append(page.screenshot(type="jpeg",quality=93))
                    return row,dict(pairedTableReceipt=receipt,frames=frames,surfaces=surfaces)
                finally:ctx.close()
            try:
                row,n=run(True);_,a=run(False);_,b=run(False)
                result,pixels=P.verify(n,a,b,[dict(row=row,op=P.OP,value=P.PROBE)])
                self.assertIsNotNone(result)
                self.assertGreater(pixels,150)
                self.assertEqual(result["surface"]["mode"],"field-arrow")
                self.assertEqual(result["surface"]["keySetupCount"],1)
                self.assertIsNone(n["pairedTableReceipt"]["resultReveal"])
                self.assertGreater(a["pairedTableReceipt"]["resultReveal"]["at"],a["pairedTableReceipt"]["at"])
                self.assertEqual([x["phase"] for x in a["pairedTableReceipt"]["steps"]],["original","comparison","key","compare"])
                self.assertFalse(P.shows(n,-1,result["surface"]))
            finally:browser.close()
