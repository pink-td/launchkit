from pathlib import Path
import unittest

from tools.declared_public_image import bound_member,candidates


HTML=b'<html><head><link rel="icon" href="/icon.svg"></head><body></body></html>'
ASSET=b'<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22"><g id="a"><path d="M0 0L20 20" fill="#000"/></g><g mask="url(#a)"><path d="M2 2L3 5"/></g></svg>'


class TestPublicSVGIcon(unittest.TestCase):
    def test_same_archive_only(self):
        files={'package.json':b'{"devDependencies":{"vite":"^8.0.0"}}','public/icon.svg':ASSET}
        result=candidates('index.html',HTML,files.get,files.__contains__)
        self.assertEqual(bound_member('icon.svg','index.html',result,files.get),'public/icon.svg')
        self.assertIsNone(bound_member('wrong.svg','index.html',result,files.get))
        for buf in (
            ASSET.replace(b'<g id=',b'<g onclick="x()" id='),
            ASSET.replace(b'url(#a)',b'url(https://example.invalid/x)'),
            ASSET.replace(b'url(#a)',b'url(#b)'),
            ASSET.replace(b'<g id=',b'<script id=').replace(b'</g><g mask=',b'</script><g mask=',1),
            ASSET.replace(b'fill="#000"',b'style="fill:red;@import(ui)"'),
            b'<!DOCTYPE svg>'+ASSET,
        ):
            with self.subTest(buf=buf):
                other=dict(files,**{'public/icon.svg':buf})
                self.assertEqual(candidates('index.html',HTML,other.get,other.__contains__),{})
                self.assertIsNone(bound_member('icon.svg','index.html',result,other.get))
        for html in (b'<head><base href="https://example.invalid">'+HTML,HTML.replace(b'/icon.svg',b'//example.invalid/icon.svg')):
            self.assertEqual(candidates('index.html',html,files.get,files.__contains__),{})
