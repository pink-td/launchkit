"""Own fixtures under the same no-network Edge boundary as the native runner."""
import os
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'.runtime')]
from tools.paired_csv_inputs import discover,select_record_keys,FILES,Rejected

SELECTS="""
<label for=a>Key column (File A)</label><select id=a><option value=>Choose</option><option>Record</option><option>Value</option></select>
<label for=b>Key column (File B)</label><select id=b><option value=>Choose</option><option>Record</option><option>Value</option></select>
<script>function update(){run.disabled=!(a.value==='Record'&&b.value==='Record')} a.onchange=b.onchange=update</script>"""
CHIPS="""<label>Unique key column(s)</label><div><label><input id=k type=checkbox>Record</label>
<label><input type=checkbox>Value</label></div><script>k.onchange=()=>run.disabled=!k.checked</script>"""
DOC="""<!doctype html><meta charset=utf-8><main id=board>
<section><h2>File A</h2><div role=button aria-label="Load old file"><input id=f1 type=file accept=".csv,.tsv,.txt,text/csv,text/plain"></div></section>
<section><h2>File B</h2><div><label>Click or drop CSV / XLSX</label><input id=f2 type=file accept=".csv,.xlsx,.xls,.qvd"></div></section>
<button id=run disabled>Compare files</button>{controls}</main>"""
DATA=(b"Record,Value\nK,Old\n",b"Record,Value\nK,New\n")

@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_PAIRED_INPUT_EDGE")=="1","opt in to local Edge")
class PairEdge(unittest.TestCase):
    def exercise(self, controls, *, variant="", reject_at=None):
        from playwright.sync_api import sync_playwright
        content=DOC.format(controls=controls)
        if variant=="swapped":content=content.replace("File A","File B",1)
        if variant=="unknown":content=content.replace(".csv,.xlsx,.xls,.qvd","image/*")
        if variant=="duplicate":content=content.replace("<option>Record</option>","<option>Record</option><option>Record</option>",1)
        with sync_playwright() as p:
            b=p.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,
                args=["--disable-background-networking","--disable-sync","--disable-extensions",
                      "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9"])
            c=b.new_context(viewport={"width":1600,"height":1000},service_workers="block",accept_downloads=False)
            def route(r):
                if r.request.url=="https://preview.invalid/index.html":
                    r.fulfill(body=content,content_type="text/html",headers={"content-security-policy":"default-src 'none'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'"})
                else:r.abort()
            c.route("**/*",route)
            c.route_web_socket("**/*",lambda s:s.close())
            page=c.new_page()
            page.goto("https://preview.invalid/index.html")
            initial=discover(page)
            if reject_at=="binding":
                self.assertIsNone(initial);return
            self.assertIsNotNone(initial)
            for idx in range(2):
                page.locator("#f"+str(idx+1)).set_input_files({"name":FILES[idx],"mimeType":"text/csv","buffer":DATA[idx]})
            if reject_at=="key":
                with self.assertRaises(Rejected):select_record_keys(page,initial,expected_sizes=tuple(map(len,DATA)))
                self.assertTrue(page.locator("#run").is_disabled());return
            out=select_record_keys(page,initial,expected_sizes=tuple(map(len,DATA)))
            self.assertTrue(out["unlocked"])
            self.assertTrue(page.locator("#run").is_enabled())
            self.assertEqual(len(out["keyBoxes"]),2 if controls==SELECTS else 1)
            self.assertTrue(all(x["selected"] for x in out["binding"]["selection"]["controls"]))
    def test_native_select_pair(self):self.exercise(SELECTS)
    def test_native_checkbox_chips(self):self.exercise(CHIPS)
    def test_other_file_formats_rejected(self):self.exercise(SELECTS,variant="unknown",reject_at="binding")
    def test_ambiguous_titles_rejected(self):self.exercise(SELECTS,variant="swapped",reject_at="binding")
    def test_duplicate_record_options_rejected(self):self.exercise(SELECTS,variant="duplicate",reject_at="key")

if __name__=="__main__":
    unittest.main()
