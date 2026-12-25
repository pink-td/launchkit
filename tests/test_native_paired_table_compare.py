"""Windows Edge fixture and negative checks for the paired native comparison."""
from pathlib import Path
import os, unittest

from tools import native_paired_table_compare as P

HTML = """<!doctype html><meta charset=utf-8><title>Local comparison fixture</title>
<style>body {margin:40px;background:#fcfbf3;font:20px Arial} section {padding:20px;background:white;width:780px}
label {display:block;padding:5px} input,button {font:inherit;padding:6px} table {margin-top:20px;border-collapse:collapse}
th,td {padding:12px;font:24px Arial;border:1px solid #d5d5d5}</style>
<main><h1>Compare two local tables</h1><section>
<label>Reference File <input type=file id=left accept=.csv></label>
<label>Comparison File <input type=file id=right accept=.csv></label>
<button id=run disabled type=button>Compare Files</button></section><div id=result></div>
</main><script>
const q=s=>document.getElementById(s);
for(const id of ['left','right']) q(id).addEventListener('change',()=>{
 q('run').disabled=!q('left').files.length||!q('right').files.length;
});
const add=(parent,tag,value)=>{
 const node=document.createElement(tag);node.textContent=value;parent.appendChild(node);return node;
}
async function parse(id){
 const string=await q(id).files[0].text();
 return new Map(string.trim().split('\\n').slice(1).map(s=>s.split(',')));
}
q('run').addEventListener('click',async()=>{
 const left=await parse('left'),right=await parse('right');
 const table=add(q('result'),'table','');
 const header=add(add(table,'thead',''),'tr','');
 for(const n of ['Record','Reference','Comparison','Status'])add(header,'th',n);
 const body=add(table,'tbody','');
 for(const [id,value] of left.entries()){
   if(!right.has(id)||right.get(id)===value)continue;
   const row=add(body,'tr','');
   for(const n of [id,value,right.get(id),'Changed'])add(row,'td',n);
 }
});
</script>"""
HTML = HTML.replace(".split('\\n')", ".split('\\\\n')") if ".split('\n')" in HTML else HTML
_HEADERS={"content-security-policy":"default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; form-action 'none'; frame-src 'none'; worker-src 'none'"}


class PairedTableTest(unittest.TestCase):
    def test_probe_is_two_different_fixed_non_formula_inputs(self):
        self.assertEqual(len(P.PAIR),2)
        self.assertEqual(len(set(P.DIGESTS)),2)
        for (name,raw),token in zip(P.PAIR,P.TOKENS):
            self.assertIn(token.encode(),raw)
            self.assertTrue(name.endswith(".csv"))
            self.assertIn(P.RECORD.encode(),raw)
            self.assertNotIn(b"=",raw)

    def test_missing_native_witnesses_never_pass(self):
        row={"pairedTableKey":"id:s"}
        for trials in (({}, {}, {}), ({"surfaces":[[], []]}, {}, {})):
            self.assertEqual(P.verify(*trials,[{"row":row,"op":P.OP,"value":P.PROBE}]),(None,0))

    @unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_PAIR_EDGE")=="1","opt-in isolated Edge fixture")
    def test_actual_compare_two_independent_replays_and_negative(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,args=[
                 "--disable-background-networking","--disable-extensions","--disable-sync",
                 "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9",
                 "--proxy-bypass-list=<-loopback>"])
            def run(negative,html=HTML):
                ctx=browser.new_context(viewport={"width":1600,"height":1000},service_workers="block",accept_downloads=False)
                def local(route):
                    if route.request.url=="https://preview.invalid/index.html" and route.request.resource_type=="document":
                        return route.fulfill(status=200,content_type="text/html",headers=_HEADERS,body=html)
                    return route.abort()
                ctx.route("**/*",local);ctx.route_web_socket("**/*",lambda sock:sock.close())
                try:
                    page=ctx.new_page()
                    page.goto("https://preview.invalid/index.html")
                    candidates=P.candidate_rows(page)
                    if not candidates:return None,None
                    row=candidates[0]; facts=P.perform(page,row,control=negative)
                    surfaces=[]; frames=[]
                    for _ in range(2):
                        page.wait_for_timeout(170)
                        w=P.observe(page)
                        surfaces.append([w] if w else [])
                        frames.append(page.screenshot(type="jpeg",quality=92))
                    return row,dict(surfaces=surfaces,frames=frames,pairedTableReceipt=facts)
                finally:ctx.close()
            try:
                row,n=run(True); _,a=run(False); _,b=run(False)
                self.assertIsNotNone(row)
                plan=[dict(row=row,op=P.OP,value=P.PROBE)]
                witness,pixels=P.verify(n,a,b,plan)
                self.assertIsNotNone(witness,(n["surfaces"],a["surfaces"],b["surfaces"]))
                self.assertGreater(pixels,50)
                self.assertEqual(witness["surface"]["mode"],"changed")
                self.assertEqual([x["phase"] for x in a["pairedTableReceipt"]["steps"]],["original","comparison","compare"])
                self.assertEqual(P.verify(a,a,b,plan),(None,0))
                self.assertEqual(P.verify(n,a,a,plan),(None,0))
                self.assertTrue(P.shows(a,-1,witness["surface"]))
                self.assertFalse(P.shows(n,-1,witness["surface"]))
                self.assertEqual(P.verify(n,{**a,"pairedTableReceipt":{**a["pairedTableReceipt"],"inputDigests":[]}},b,plan),(None,0))
                self.assertEqual(P.verify(n,{**a,"pairedTableReceipt":{**a["pairedTableReceipt"],"owner":"id:different"}},b,plan),(None,0))
                comparison = HTML.replace(
                    "for(const n of [id,value,right.get(id),'Changed'])add(row,'td',n);",
                    "for(const n of [id,value,'--','Removed'])add(row,'td',n);"
                    "const added=add(body,'tr','');for(const n of [id,'--',right.get(id),'Added'])add(added,'td',n);")
                _,na=run(True,comparison); _,pa=run(False,comparison); _,pb=run(False,comparison)
                directional,pixels=P.verify(na,pa,pb,plan)
                self.assertIsNotNone(directional)
                self.assertEqual(directional["surface"]["mode"],"directional")
                self.assertEqual(len(directional["surface"]["witnesses"]),4)
                self.assertGreater(pixels,50)
                # Match genuine grouped headers with native column positions;
                # the result starts below the current camera and must be revealed.
                offscreen=comparison.replace("<div id=result>","<div id=result style=\"margin-top:960px\">").replace(
                    "const header=add(add(table,'thead',''),'tr','');",
                    "const head=add(table,'thead','');const top=add(head,'tr','');"
                    "const group=add(top,'th','Details');group.colSpan=4;"
                    "const header=add(head,'tr','');")
                _,nc=run(True,offscreen); _,pc=run(False,offscreen); _,pd=run(False,offscreen)
                recovered,_=P.verify(nc,pc,pd,plan)
                self.assertIsNotNone(recovered)
                self.assertGreater(recovered["surface"]["resultROI"][1],.1)
                swapped=comparison.replace("[id,value,'--','Removed']","[id,'--',value,'Removed']")
                _,ar=run(False,swapped)
                self.assertEqual(P.verify(na,ar,ar,plan),(None,0))
                self.assertIsNone(run(True,HTML.replace("Comparison File","Reference File"))[0])
                self.assertIsNone(run(True,HTML.replace("<section>","<section><form>").replace("</section>","</form></section>"))[0])
                self.assertIsNone(run(True,HTML.replace('id=left accept=.csv','id=left multiple accept=.csv'))[0])
            finally:browser.close()
