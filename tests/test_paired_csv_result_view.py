"""Exercise native results with self-owned pages under restricted local Edge."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / ".runtime")]
from tools.paired_csv_result_view import inspect_result, reveal_locator, Rejected

URL = "https://preview.invalid/index.html"
TABLE = """<table><thead><tr><th>RECORD</th><th>CHANGED FIELDS (OLD → NEW)</th></tr></thead>
<tbody><tr><td>Lattice 31</td><td><span>Value</span> <span>Amber Quartz</span> <span>→</span> <span>Indigo Cedar</span></td>
</tr></tbody></table>"""
TABS = """<div id=tabs><button>Added 0</button> <button id=changed>Changed 1</button>
<button>Removed 0</button></div>"""
CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; worker-src 'none'"


@unittest.skipUnless(os.name == "nt" and os.environ.get("STUDIO_TEST_PAIRED_RESULT_EDGE") == "1", "opt in to local Edge")
class ResultEdge(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        self.addCleanup(p.stop)
        b = p.chromium.launch(channel="msedge", headless=True, chromium_sandbox=True,
            args=["--disable-background-networking", "--disable-sync", "--disable-extensions",
                  "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://preview-deny.invalid:9"])
        self.addCleanup(b.close)
        self.context = b.new_context(service_workers="block", accept_downloads=False)
        self.context.route_web_socket("**/*", lambda s: s.close())

    def page(self, markup):
        def route(r):
            if r.request.url == URL:
                r.fulfill(body="<!doctype html><meta charset=utf-8><main>"+markup+"</main>",
                          content_type="text/html; charset=utf-8", headers={"content-security-policy": CSP})
            else:
                r.abort()
        self.context.unroute("**/*")
        self.context.route("**/*", route)
        page = self.context.new_page()
        self.addCleanup(page.close)
        page.goto(URL)
        return page

    def test_safe_tab_binding_and_offscreen_native_result(self):
        page = self.page(TABS+'<div style="height:1600px"></div><section id=result hidden>'+TABLE+
                         '</section><script>changed.onclick=()=>result.hidden=false</script>')
        binding = inspect_result(page)
        self.assertIsNone(binding["proof"])
        self.assertEqual(binding["reveal"]["count"], 1)
        with self.assertRaises(Rejected):
            reveal_locator(page, {**binding["reveal"], "count": 2})
        reveal_locator(page, binding["reveal"]).click()
        proof = inspect_result(page)["proof"]
        self.assertEqual([proof[k] for k in ("record","field","old","new")],
                         ["Lattice 31","Value","Amber Quartz","Indigo Cedar"])
        self.assertEqual(set(proof["boxes"]), {"record","field","old","arrow","new"})
        self.assertGreater(proof["boxes"]["record"][1], 1000)
        page.locator("table").scroll_into_view_if_needed()
        self.assertLess(inspect_result(page)["proof"]["boxes"]["record"][1], 720)

    def test_count_sidebar_save_and_invalid_native_evidence_rejected(self):
        negatives = [
            "<button>Changed 1</button>", "<aside>"+TABS+"</aside>",
            TABS.replace("Added 0", "Save"), TABS+TABS.replace("id=changed","id=another"),
            TABLE.replace("<table>","<table hidden>"), TABLE+TABLE,
            TABLE.replace("Amber Quartz</span> <span>→</span> <span>Indigo Cedar",
                          "Indigo Cedar</span> <span>→</span> <span>Amber Quartz"),
            TABLE.replace("<span>→</span>", "<span>←</span>"),
            TABLE.replace("<span>→</span>", "<span>⇄</span>"),
            TABLE.replace("OLD → NEW","OLD / NEW"), TABLE.replace("Amber Quartz","Unknown Quartz"),
            TABLE.replace("Lattice 31","Different record"), TABLE.replace("Value</span>", "Owner</span>"),
            TABLE.replace("<th>RECORD</th>", "<th>OTHER</th>"),
        ]
        for markup in negatives:
            with self.subTest(markup=markup):
                page = self.page(markup)
                try:
                    self.assertIsNone(inspect_result(page))
                finally:
                    page.close()


if __name__ == "__main__":
    unittest.main()
