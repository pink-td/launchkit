import unittest

from tools.declared_source_alias import parse_source_alias

VITE=b"""
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react';
import ts from "vite-tsconfig-paths"
export default defineConfig({ plugins: [react(), ts(),], });
"""
TS=b'''
{
  "include": ["src", "literal // not a comment",],
  "probe": [true, false, null, 0, -12.34e+5,],
  "compilerOptions": { // only in-document paths
     "strict": true, "allowJs": false, "maxNodeModuleJsDepth": 2,
     "baseUrl": ".",
     "paths": {
         "*": ["./src/*",], "app": ["./src/boot"], "app/*":["./src/core/*"],
     },
  },
}
'''

class AliasTest(unittest.TestCase):
    def test_order_and_refusals(self):
        view=parse_source_alias(TS,VITE)
        self.assertIsNone(view.jsx_import_source)
        arrow=VITE.replace(b'plugin-react',b'plugin-react-swc')
        arrow=arrow.replace(b'defineConfig({',b'defineConfig(() => ({').replace(b'});',b'}));')
        arrow=arrow.replace(b'react()',b"react({jsxImportSource:'@emotion/react',})")
        self.assertEqual(parse_source_alias(TS,arrow).jsx_import_source,'@emotion/react')
        self.assertIsNone(parse_source_alias(TS,arrow.replace(b'@emotion/react',b'other')))
        self.assertEqual(view.mapped('app'),'./src/boot')
        self.assertEqual(view.mapped('app/start'),'./src/core/start')
        self.assertEqual(view.mapped('feature'),'./src/feature')
        self.assertIsNone(view.mapped('@scope/../thing'))
        for config,vite in (
            (TS.replace(b'"baseUrl": "."',b'"baseUrl": "../"'),VITE),
            (TS.replace(b'"baseUrl": "."',b'"baseUrl": ".", "baseUrl": "."'),VITE),
            (TS.replace(b'"compilerOptions"',b'"extends":"other", "compilerOptions"'),VITE),
            (TS.replace(b'./src/boot',b'./src/../secret'),VITE),
            (TS.replace(b'"./src/boot"',b'"./src/boot","./src/alt"'),VITE),
            (TS,VITE.replace(b'ts(),',b'/* ts(), */')),
            (TS,VITE.replace(b'ts()',b'ts({})')),
            (TS,VITE.replace(b'ts()',b'"ts"')),
            (TS,VITE+b' /ts()/;'),
            (TS.replace(b'true',b'tr/**/ue'),VITE),
            (TS.replace(b'12.34',b'12/**/.34'),VITE),
            (TS.replace(b'false',b'falsefalse'),VITE),
        ):
            with self.subTest(config=config,vite=vite):
                self.assertIsNone(parse_source_alias(config,vite))

    def test_entry_tree_resolution(self):
        from tools.offline_react import Unsupported, _declared_alias_target, _declared_local_aliases
        files={'preview/tsconfig.json':TS, 'preview/vite.config.ts':VITE,
               'preview/src/boot/index.tsx':b'export{}', 'preview/src/dupe.ts':b'export{}',
               'preview/src/dupe.tsx':b'export{}'}
        adapter, recorded=_declared_local_aliases('preview',files,files.__contains__)
        self.assertFalse(recorded['pluginExecuted'])
        resolve=lambda key, packages: _declared_alias_target(adapter, 'preview/src/main.tsx', 'preview', key, files.__contains__, packages)
        self.assertEqual(resolve('app',set()),'preview/src/boot/index.tsx')
        self.assertIsNone(resolve('missing',{'missing'}))
        with self.assertRaises(Unsupported):resolve('app',{'app'})
        with self.assertRaises(Unsupported):resolve('dupe',set())
        files['preview/vite.config.mts']=VITE
        self.assertIsNone(_declared_local_aliases('preview',files,files.__contains__))
