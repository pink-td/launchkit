"""Archive-only browser code uses the existing offline admission and CSP."""
import hashlib
import json
import unittest
from unittest.mock import patch

from tools import offline_react as L

HTML=b'<meta charset="utf-8"><script type="module" src="/src/main.ts"></script>'
MANIFEST={'name':'local-demo','type':'module','devDependencies':{'typescript':'~6.0.2','vite':'^8.0.12'}}


def data(source=b'import "./site.css"; import { n } from "./counter"; document.body.textContent=String(n);'):
    return {'index.html':HTML,'package.json':json.dumps(MANIFEST).encode(),
            'bun.lock':b'do not parse this file',
            'src/main.ts':source,'src/site.css':b'body { color: #246777; }',
            'src/counter.ts':b'export const n: number = 42;',
            'src/unreachable.ts':b'do not read this file'}


class ArchiveClientTests(unittest.TestCase):
    def test_uses_only_named_source_and_generates_checked_local_style(self):
        fixture=data()
        reads=[]
        def raw(p):
            reads.append(p)
            return fixture.get(p)
        with patch('tools.browser_vendor_link.BrowserLink',side_effect=AssertionError('no package manager')):
            transformed,vendor,report=L.compile_react('index.html',raw,exists=fixture.__contains__,profile='browser-esm',registry_fetch=True)
        self.assertEqual(set(transformed),{'src/main.ts','src/counter.ts'})
        self.assertEqual(set(reads),{'index.html','package.json','src/main.ts','src/counter.ts','src/site.css'})
        self.assertFalse(report['hostExecutedProjectCode'])
        self.assertFalse(report['trustedRegistryPreflight'])
        self.assertFalse(report['repositoryScriptsExecuted'])
        self.assertFalse(report['supportedServer'])
        self.assertEqual(report['packageQualification']['lockPolicy'],'not-used-no-runtime-dependencies')
        [style]=vendor
        self.assertTrue(style.startswith('__studio_vendor__/style-'))
        self.assertIn(b'#246777',vendor[style])
        self.assertEqual(report['vendorFiles'][style]['sha256'],hashlib.sha256(vendor[style]).hexdigest())

    def test_bare_runtime_import_rejected_even_if_manifest_omits_it(self):
        for source in (b'import "some-package"; document.body.textContent="x";',
                       b'import("some-package");', b'import "node:fs";'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                L.compile_react('index.html',data(source),profile='browser-esm')

    def test_no_runtime_package_map_or_custom_transform(self):
        for name,val in [('dependencies',{'unknown':'1.0.0'}),('optionalDependencies',{'unknown':'1.0.0'}),
                         ('peerDependencies',{'unknown':'1.0.0'}),('bundleDependencies',['unknown']),
                         ('workspaces',['packages/*']),('imports',{'#x':'./x.js'}),
                         ('devDependencies',{'vite-plugin-local':'1.0.0'})]:
            with self.subTest(name=name):
                fixture=data();fixture['package.json']=json.dumps(dict(MANIFEST,**{name:val})).encode()
                with self.assertRaisesRegex(ValueError,'local_browser_graph_requires_no_external_runtime_or_custom_build'):
                    L.compile_react('index.html',fixture,profile='browser-esm')
        for name in ('vite.config.ts','webpack.config.cjs','.postcssrc.json'):
            with self.subTest(name=name):
                fixture=data();fixture[name]=b'never evaluate this'
                with self.assertRaisesRegex(ValueError,'local_browser_graph_requires_no_external_runtime_or_custom_build'):
                    L.compile_react('index.html',fixture,profile='browser-esm')

    def test_archive_route_wont_bypass_an_existing_broken_npm_lock(self):
        fixture=data();fixture['package-lock.json']=b'invalid'
        with self.assertRaises(ValueError) as e:
            L.compile_react('index.html',fixture,profile='browser-esm')
        self.assertNotIn('local_browser_graph',str(e.exception))

    def test_ambiguous_import_or_remote_stylesheet_rejected(self):
        ambiguous=data();ambiguous['src/counter.js']=b'export const n = 3;'
        remote=data();remote['src/site.css']=b'body { background: url(https://example.invalid/p) }'
        for fixture in (ambiguous,remote):
            with self.subTest(fixture=fixture), self.assertRaises(ValueError):
                L.compile_react('index.html',fixture,profile='browser-esm')


if __name__=='__main__':
    unittest.main()
