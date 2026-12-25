"""Opt-in Windows test using the production isolated browser and archive router."""
import io
import json
import os
import unittest
import zipfile


@unittest.skipUnless(os.name=="nt" and os.environ.get("LK_REAL_LAZY_EDGE")=="1",
                     "opt in to the existing local isolated Windows Edge")
class RealLocalDeferredView(unittest.TestCase):
    def test_hover_cannot_load_page_module_but_original_button_can(self):
        from playwright.sync_api import sync_playwright
        from tools import offline_trial as O
        from tools.narrative_capture import BROWSER_ARGS

        revision="a"*40
        files={
            "index.html": b"""<!doctype html><html><head><meta charset="utf-8"><title>Local project summary</title></head>
            <body><main><h1>Project workspace</h1><p>Organize the notes in the original panel.</p>
            <button type="button" id="report">Generate report</button><output id="body" aria-live="polite">Ready</output>
            </main><script type="module" src="/src/main.ts"></script></body></html>""",
            "package.json": json.dumps({"name":"lazy","type":"module","devDependencies":{"typescript":"5.9.3"}}).encode(),
            "src/main.ts": b"""document.querySelector<HTMLButtonElement>("#report")!.addEventListener("click",
                async ()=>{const section=await import("./summary"); document.querySelector("#body")!.textContent=section.result;});""",
            "src/summary.ts": b'export const result: string = "Cedar summary ready";',
        }
        memory=io.BytesIO()
        with zipfile.ZipFile(memory,"w") as zipfile_:
            for k,v in files.items():
                zipfile_.writestr("lazy-"+revision+"/"+k,v)
        memory.seek(0)
        snap=O.Snapshot(memory,"fixture/lazy",revision)
        self.addCleanup(snap.z.close)
        self.assertIsNone(snap.references("index.html"))
        receipt=snap.build_receipts["index.html"]
        self.assertEqual(receipt["exactLocalLazyLinks"],[dict(importer="src/main.ts",requested="./summary",
                         target="src/summary.ts",originalDelayPreserved=True)])
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,
                                       timeout=14000,args=list(BROWSER_ARGS))
            try:
                first=O.observe(browser,snap,"index.html",None,"inspect")
                [button]=[row for row in first["available"] if row.get("label")=="Generate report" and row["tag"]=="button"]
                plan=[dict(op="click",value="",row=button)]
                neutral=O.observe(browser,snap,"index.html",plan,"control")
                runs=[O.observe(browser,snap,"index.html",plan,"action") for i in range(2)]
                self.assertEqual(neutral["intercepted"],{"served":2})
                self.assertTrue(all(x["intercepted"]=={"served":3} and not x["errors"] for x in runs))
                self.assertTrue(all("Cedar summary ready" in json.dumps(x["visible"]) for x in runs))
                self.assertNotIn("Cedar summary ready",json.dumps(neutral["visible"]))
                self.assertTrue(all(x["previewSettled"]["sameOriginDocument"] for x in runs))
            finally:
                browser.close()


if __name__=='__main__':
    unittest.main()
