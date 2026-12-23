"""Only synthetic in-memory input; runs the bundled transformer, not compiled code."""
import os
import unittest
from unittest.mock import patch
from tools import offline_ts as m

HTML=b'<meta charset="utf-8"><script type="module" src="./main.ts"></script>'
def fixture(main, **other):
    return {'index.html':HTML, 'main.ts':main, **other}

class OfflineTypeScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name!='nt':
            raise unittest.SkipTest('branch ships the qualified Windows transformer')
        m._trusted_bin()

    def test_real_transpilation_only_graph_and_reproducible_receipt(self):
        original=fixture(b'import { amount } from "./units.ts"; document.body.textContent=String(amount(21));',
                         **{'units.ts':b'export function amount(x: number): number {return x*4;}',
                            'tsconfig.json':b'invalid ignored', 'unreachable.ts':b'deliberately invalid'})
        opened=[]
        def load(path):
            opened.append(path)
            return original.get(path)
        virtual,report=m.compile_static('index.html',load)
        self.assertEqual(opened,['index.html','main.ts','units.ts'])
        self.assertEqual(sorted(virtual),['main.ts','units.ts'])
        self.assertIn(b'./units.ts',virtual['main.ts'])
        self.assertNotIn(b': number',virtual['units.ts'])
        self.assertEqual(report['toolSha256'],m.DIGEST)
        self.assertFalse(report['hostExecutedProjectCode'])
        self.assertFalse(report['projectConfigRead'])
        self.assertEqual(virtual, m.compile_static('index.html',original)[0])
        self.assertEqual(report, m.compile_static('index.html',original)[1])

    def test_nested_html_and_static_reexport(self):
        doc={'view/index.html':HTML,
             'view/main.ts':b'import { level } from "./lib/facade.ts"; document.body.textContent=level;',
             'view/lib/facade.ts':b'export * from "./original.js";',
             'view/lib/original.js':b'export const level="Level 10";'}
        result,_=m.compile_static('view/index.html',doc)
        self.assertEqual(len(result),3)
        self.assertIn(b'./original.js', result['view/lib/facade.ts'])

    def test_external_bare_absolute_escaped_dynamic_or_missing_never_admitted(self):
        scenarios=[
            ('bare',b'import "react";','relative_explicit_module_required'),
            ('https',b'import "https://example.invalid/app.ts";','relative_explicit_module_required'),
            ('absolute',b'import "/main.ts";','relative_explicit_module_required'),
            ('node',b'import "node:fs";','relative_explicit_module_required'),
            ('dynamic',b'import("./units.ts");','runtime_module_loading_not_supported'),
            ('outside',b'import "./../no.ts";','invalid_static_module_path'),
            ('unsigned_asset',b'import "./styles.css";','only_ts_or_js_modules_allowed'),
            ('missing',b'import "./absent.ts";','static_module_missing'),
            ('runtime',b'const x = require("some"); console.log(x);','runtime_module_loading_not_supported')
        ]
        for label,source,reason in scenarios:
            with self.subTest(label=label), self.assertRaisesRegex(m.Unsupported,reason):
                m.compile_static('index.html',fixture(source))

    def test_type_only_compile_time_symbol_never_loaded(self):
        out,_=m.compile_static('index.html',fixture(
            b'import type { Amount } from "./not-needed.ts"; const x: Amount=4; console.log(x);'))
        self.assertEqual(set(out),{'main.ts'})

    def test_scope_budget_blocks_before_overlimit_asset_load(self):
        source={'index.html':HTML,'main.ts':b'import "./s0.ts";'}
        for i in range(m.MAX_FILES):
            source[f's{i}.ts']=f'import "./s{i+1}.ts";'.encode()
        with self.assertRaisesRegex(m.Unsupported,'static_module_graph_budget'):
            m.compile_static('index.html',source)
        with self.assertRaisesRegex(m.Unsupported,'static_module_file_budget'):
            m.compile_static('index.html',fixture(b'x'* (m.MAX_FILE+1)))

    def test_blocks_import_map_inline_extra_classic_crossorigin_and_base(self):
        variants=[b'<script type=importmap>{}</script>'+HTML,
                  b'<script>alert(1)</script>'+HTML,
                  b'<script src=addon.js></script>'+HTML,
                  b'<base href=https://example.invalid>'+HTML,
                  HTML.replace(b'src=',b'crossorigin src=')]
        for html in variants:
            with self.subTest(html=html), self.assertRaisesRegex(m.Unsupported,'one_external_es_module_entry_required'):
                m.compile_static('index.html',{'index.html':html,'main.ts':b'const n:number=3;'})

    def test_pinned_binary_only(self):
        with patch.object(m,'DIGEST','0'*64), self.assertRaisesRegex(m.Unsupported,'pinned_transformer_hash_mismatch'):
            m.compile_static('index.html',fixture(b'document.body.textContent="hi";'))

if __name__=='__main__':
    unittest.main()
