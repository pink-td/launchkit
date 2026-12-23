import unittest
from tools.archive_route import referenced_path, route_path


class ArchiveRoute(unittest.TestCase):
    def test_exact_normal_browser_paths_and_nested_references(self):
        self.assertEqual(route_path('/demos/exact-name.html'),'demos/exact-name.html')
        self.assertEqual(route_path('/docs/My%20File%2Ejs'),'docs/My File.js')
        self.assertEqual(route_path('/a/%E9%A2%9C%E8%89%B2.js'),'a/\u989c\u8272.js')
        self.assertNotEqual(route_path('/a/A.js'),route_path('/a/a.js'))
        entry='demos/diff.html'
        self.assertEqual(referenced_path(entry,'./local.js'),'demos/local.js')
        self.assertEqual(referenced_path(entry,'../javascript/file.js'),'javascript/file.js')
        self.assertEqual(referenced_path(entry,'/assets/theme.css'),'assets/theme.css')
        self.assertEqual(referenced_path('demos/editor/page.html','../ui/./view.js'),'demos/ui/view.js')
        self.assertEqual(referenced_path('deep/root/page.html','/x/../a'), 'a')

    def test_rejects_ambiguity_encoding_and_root_escape(self):
        for path in ('/', 'a.js','//user@host/a', '/https://host/a', '/a//b.js','/a/','/a/../b',
                     '/a/%2e%2E/b','/a/%2fb','/a/%5cb','/a/%252fb','/a/foo%','/a/foo%a',
                     '/a/%08.js','/a/%7F.js','/a/%C0%AF','/a/%ED%A0%80','/a/%E2%80%AE.js',
                     '/a?q=x','/a%3fq','/a%23hash','/a#frag','/a/a.','/a/a%20',
                     '/a/a:b','/a/user@host','/a/a\\b','/a/x\nb','/a/'+('x'*240)):
            with self.subTest(path=path):
                self.assertIsNone(route_path(path))
        for entry,ref in [('demos/diff.html','../../escape.js'),('index.html','../escape.js'),
                          ('demos/diff.html','/../escape.js'),('demos/diff.html','/x/../../b'),
                          ('demos/diff.html','../%2e%2e/a'),('demos/diff.html','.%2e/b.js'),
                          ('demos/diff.html','./..'),('demos/diff.html','x/'),('demos/diff.html','a?b'),
                          ('demos/diff.html','//elsewhere/x'),('demos/diff.html','javascript:alert'),
                          ('demos/diff.html','../%2Fa'),('demos/diff.html','x%252ey'),
                          ('/demos/diff.html','a'),('demos/../diff.html','a'),('demos/x%20y.html','a')]:
            with self.subTest(entry=entry,ref=ref):
                self.assertIsNone(referenced_path(entry,ref))
