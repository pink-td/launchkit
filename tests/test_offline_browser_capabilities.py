"""Verify honest capability on an owned app; never use external pages."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'.runtime')]
from tools.offline_browser_capabilities import install_disabled_capabilities

CSP="default-src 'none'; script-src 'unsafe-inline'; worker-src 'none'; connect-src 'none'; form-action 'none'"
HTML="""<!doctype html><title>Capability probe</title>
<body><output id="result"></output><script>
let can=false;
try {
  const object=URL.createObjectURL(new Blob(['self.onmessage=()=>{}']));
  const w=new Worker(object); w.terminate(); can=true; URL.revokeObjectURL(object);
} catch {}
document.querySelector('output').textContent=can?'worker path':'author main-thread fallback';
</script></body>"""

class CapabilityTests(unittest.TestCase):
    def test_only_explicit_single_none(self):
        for policy in (None,"default-src 'none'","worker-src 'self'", "worker-src none",
                       "worker-src 'none' blob:","worker-src 'none'; worker-src 'self'",
                       "worker-src 'none', default-src 'none'"):
            with self.subTest(policy=policy):
                p=Mock()
                self.assertFalse(install_disabled_capabilities(p,policy))
                p.add_init_script.assert_not_called()
        p=Mock()
        self.assertTrue(install_disabled_capabilities(p,CSP))
        p.add_init_script.assert_called_once()

    @unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_OFFLINE_CAPABILITIES_EDGE")=="1","opt in to isolated Edge")
    def test_real_edge_author_owned_fallback_and_other_origins(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,
                args=["--disable-background-networking","--disable-sync","--disable-extensions",
                      "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9"])
            for apply,host,title in ((False,"preview.invalid","worker path"),
                (True,"preview.invalid","author main-thread fallback"),(True,"other.invalid","worker path")):
                with self.subTest(apply=apply,host=host):
                    context=browser.new_context(service_workers="block",accept_downloads=False)
                    url=f"https://{host}/index.html"
                    def route(r):
                        if r.request.url==url and r.request.method=="GET":
                            r.fulfill(body=HTML,content_type="text/html",headers={"content-security-policy":CSP})
                        else:r.abort()
                    context.route("**/*",route)
                    context.route_web_socket("**/*",lambda s:s.close())
                    page=context.new_page()
                    if apply:self.assertTrue(install_disabled_capabilities(page,CSP))
                    page.goto(url)
                    self.assertEqual(page.locator("output").inner_text(),title)
                    self.assertEqual(page.evaluate("typeof SharedWorker"),"function")
                    context.close()
            browser.close()

if __name__=="__main__":
    unittest.main()
