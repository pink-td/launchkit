import json
import unittest
from unittest.mock import patch

from tools import module_preflight as P


def run(html,assets=None):
    assets=assets or {}
    fetched=[]
    def reader(path):
        fetched.append(path);return assets.get(path)
    return P.preflight(html.encode('utf8'),reader),fetched


class StaticModuleTest(unittest.TestCase):
    def test_nested_and_narrow_importmap(self):
        html='<script type="importmap">{"imports":{"demo":"/shim.mjs"}}</script><script type="module" src="src/start.mjs"></script>'
        r,seen=run(html,{'src/start.mjs':b"import {x} from 'demo'; export {y} from '../final.mjs'",
                         'shim.mjs':b'export const x=3', 'final.mjs':b'export const y=4'})
        self.assertEqual(r['receipt']['status'],'verified')
        self.assertEqual(seen,['src/start.mjs','shim.mjs','final.mjs'])
        self.assertEqual(r['receipt']['resolvedStaticEdges'],2)

    def test_invalid_portable_parser_blocks_without_starting_any_binary(self):
        from tools.pinned_node_runtime import PinnedNodeError
        with patch.object(P,'_pinned_parser_node',side_effect=PinnedNodeError('pinned_node_sha256_mismatch')), \
             patch.object(P.subprocess,'Popen',side_effect=AssertionError('must not launch')):
            r,seen=run("<script type=module>export const x=1;</script>")
        self.assertEqual(r['reason'],'pinned_static_parser_runtime_invalid')
        self.assertEqual(r['receipt']['status'],'blocked')
        self.assertEqual(seen,[])

    def test_required_external_and_escaped_literal(self):
        for ref in ('https://remote.invalid/private.js','//remote.invalid/private.js','data:text/javascript,void0','\\u0068ttps://remote.invalid/private.js','#forbidden'):
            r,seen=run('<script type="module">export * from "'+ref+'";</script>')
            self.assertEqual(r['reason'],'required_static_module_url_not_pinned_to_asset')
            self.assertEqual(seen,[])
            self.assertNotIn('private.js',json.dumps(r))

    def test_required_missing_and_bare(self):
        r,seen=run("<script type=module>import './missing.mjs';</script>")
        self.assertEqual(r['reason'],'required_static_module_missing_from_entry_assets')
        self.assertEqual(seen,['missing.mjs'])
        self.assertEqual(run("<script type=module>import 'notmapped';</script>")[0]['reason'],
                         'required_static_module_bare_specifier_unmapped')

    def test_comments_strings_dynamic_and_inert_html(self):
        html='''<template><script type=module src="https://inert.invalid/a.js"></script></template>
<noscript><script type=module src="https://inert.invalid/b.js"></script></noscript>
<script type=module>
// import "https://example.invalid/comment.mjs"
const note="import 'https://example.invalid/string.mjs'";
const regex=/import[ ]+/;
const later=()=>import("https://example.invalid/lazy.mjs");
export const base=import.meta.url;
</script>'''
        r,seen=run(html)
        self.assertEqual(seen,[])
        self.assertIsNone(r['reason'])
        self.assertEqual(r['receipt']['status'],'verified')
        self.assertEqual(r['receipt']['lazyImportsNotFollowed'],1)
        self.assertEqual(r['receipt']['importMetaObserved'],1)

    def test_unsupported_map_and_parse_are_uncertain(self):
        for html in (
            "<script type=importmap>{\"scopes\":{},\"imports\":{}}</script><script type=module>import 'x'</script>",
            "<script type=module>const obj = ;</script>",
            "<script type=module>import './b.mjs?maybe';</script>",
        ):
            r,seen=run(html)
            self.assertIsNone(r['reason'])
            self.assertEqual(r['receipt']['status'],'uncertain')
            self.assertFalse(seen)
