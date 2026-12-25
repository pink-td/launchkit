"""Source-only proof of literal archive-bound deferred module imports."""
import json
import time
import unittest

from tools import offline_react as R

HTML=b'<script type="module" src="/src/main.ts"></script>'
MANIFEST=json.dumps({"name":"offline-fixture","type":"module","devDependencies":{"typescript":"5.9.3"}}).encode()


def fixture(code):
    return {'index.html':HTML,'package.json':MANIFEST,
            'src/main.ts':code,'src/section.ts':b'export const visibleValue: string = "Cedar report";'}


class LocalLazyTests(unittest.TestCase):
    def test_original_deferral_remains_and_target_is_prevalidated(self):
        src=fixture(b'document.querySelector("button")?.addEventListener("click", () => import("./section").then(x=>document.body.textContent=x.visibleValue));')
        found,vendor,receipt=R.compile_react('index.html',src,profile='browser-esm')
        self.assertEqual(set(found),{'src/main.ts','src/section.ts'})
        self.assertEqual(vendor,{})
        self.assertIn(b'import("./section.ts").then',found['src/main.ts'])
        self.assertEqual(receipt["exactLocalLazyLinks"],[dict(importer="src/main.ts",requested="./section",target="src/section.ts",originalDelayPreserved=True)])
        self.assertFalse(receipt["hostExecutedProjectCode"])
        self.assertFalse(receipt["networkFetch"])
        self.assertFalse(receipt["trustedRegistryPreflight"])

    def test_remote_computed_escaped_or_unbound_targets_never_run(self):
        cases=[b'import("https://example.invalid/x.js");',b'import("./section.ts?b");',
               b'const file="./section.ts"; import(file);',
               b'import("./nothing");',b'import("node:fs");',b'import("../../other/x");',
               b'import("./theme.css");',b'import("./section", {with:{type:"json"}});',
               b'import.meta.url;']
        for source in cases:
            with self.subTest(source=source),self.assertRaises(ValueError):
                R.compile_react('index.html',fixture(source),profile='browser-esm')

    def test_link_graph_still_refuses_unqualified_scope_and_ambiguity(self):
        with self.assertRaisesRegex(ValueError,'browser_module_static_link_analysis_rejected'):
            R._named_links(b'import("./section.ts");',time.monotonic()+10)
        source=fixture(b'import("./section");')
        source['src/section.js']=b'export const wrong = 42;'
        with self.assertRaisesRegex(ValueError,'extensionless_source_missing_or_ambiguous'):
            R.compile_react('index.html',source,profile='browser-esm')
        bad=fixture(b'import("./section");')
        bad['src/section.ts']=b'fetch("https://example.invalid");'
        with self.assertRaisesRegex(ValueError,'browser_module_static_link_analysis_rejected'):
            R.compile_react('index.html',bad,profile='browser-esm')


if __name__=='__main__':
    unittest.main()
