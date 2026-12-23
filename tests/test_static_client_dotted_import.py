import unittest

from tools.offline_react import Unsupported, _dependency


class DottedStaticImportTest(unittest.TestCase):
    def test_unique_source_only(self):
        root='site'
        from_path='site/src/app/index.tsx'
        local='site/src/app/theme.styles'
        def find(spec, *members):
            return _dependency(from_path,root,spec,set(members).__contains__)
        self.assertEqual(find('./theme.styles',local+'.tsx'),local+'.tsx')
        self.assertEqual(find('./theme.styles.tsx',local+'.tsx'),local+'.tsx')
        for query,members in (
            ('./theme.styles',(local,local+'.tsx')),
            ('./theme.styles',(local+'.tsx',local+'.ts')),
            ('./theme.styles',(local+'/index.ts',)),
            ('./theme.config',('site/src/app/theme.config.ts',)),
            ('./theme.d.ts',('site/src/app/theme.d.ts',)),
            ('./theme.svg',('site/src/app/theme.svg.js',)),
            ('../../../outside.styles',('outside.styles.js',)),
        ):
            with self.subTest(query=query,members=members):
                with self.assertRaises(Unsupported):find(query,*members)
