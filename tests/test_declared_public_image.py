from io import BytesIO
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from tools import declared_public_image as B


def tiny_png():
    from PIL import Image
    out=BytesIO()
    Image.new('RGB',(12,12),(211,170,86)).save(out,format='PNG')
    return out.getvalue()


HTML=b'<html><head><link rel="icon" type="image/png" href="/seed.png"></head><body></body></html>'


class PublicImageBindings(TestCase):
    def docs(self):
        return {'package.json':b'{"devDependencies":{"vite":"^6.1.1"}}','public/seed.png':tiny_png(),
                'public/unreferenced.png':tiny_png()}

    def test_exact_explicit_raster_not_arbitrary_public_directory(self):
        docs=self.docs()
        values=B.candidates('index.html',HTML,docs.get,docs.__contains__)
        self.assertEqual(set(values),{'seed.png'})
        self.assertEqual(B.bound_member('seed.png','index.html',values,docs.get),'public/seed.png')
        self.assertIsNone(B.bound_member('unreferenced.png','index.html',values,docs.get))
        self.assertIsNone(B.bound_member('seed.png','else.html',values,docs.get))
        docs['public/seed.png']=tiny_png()[:-1]+b'!'
        self.assertIsNone(B.bound_member('seed.png','index.html',values,docs.get))
        self.assertFalse(B.candidates('web/index.html',HTML,docs.get,docs.__contains__))

    def test_wrong_or_ambiguous_inputs_do_not_mount(self):
        for html in (HTML.replace(b'/seed.png',b'https://example.invalid/seed.png'),
                     HTML.replace(b'/seed.png',b'/seed.png?v=1'),
                     HTML.replace(b'/seed.png',b'/%2e%2e/seed.png'),
                     HTML.replace(b'rel="icon"',b'rel="stylesheet"'),
                     HTML.replace(b'<head>',b'<head><base href="/other/">'),
                     HTML.replace(b'type="image/png"',b'type="image/svg+xml"')):
            docs=self.docs()
            self.assertFalse(B.candidates('index.html',html,docs.get,docs.__contains__))
        for path,body in (('vite.config.js',b'export default {publicDir:false}'),
                          ('package.json',b'{"name":"not-vite"}'),
                          ('seed.png',tiny_png())):
            docs=self.docs();docs[path]=body
            self.assertFalse(B.candidates('index.html',HTML,docs.get,docs.__contains__))

    def test_static_default_vite_config_allows_normal_react_setup(self):
        docs=self.docs()
        docs['package.json']=b'{"devDependencies":{"vite":"^6.1.1","@vitejs/plugin-react":"^4.3.4"}}'
        for config in (
                b"import react from '@vitejs/plugin-react'; import {defineConfig} from 'vite'; export default defineConfig({plugins:[react()],base:'/Notes-App/'})",
                b'import { defineConfig } from "vite"\n// no override\nexport default defineConfig({base:"./",})',
                b'export default {"publicDir":"public", "base":"/"};'):
            docs['vite.config.ts']=config
            assets=B.candidates('index.html',HTML,docs.get,docs.__contains__)
            self.assertEqual(set(assets),{'seed.png'})
            self.assertEqual(assets['seed.png']['scope'],'frozen-source-image-bytes-only')

    def test_config_indirection_or_directory_override_cannot_mount_wrong_icon(self):
        docs=self.docs()
        docs['other.config.js']=b"export default {publicDir:'assets'}"
        for config in (
                b"export {default} from './other.config.js'",
                b"import loaded from './other.config.js'; export default loaded",
                b"import {defineConfig} from 'vite'; export default defineConfig(() => ({base:'/app/'}))",
                b"import {defineConfig} from 'vite'; export default defineConfig({root:'app'})",
                b"import {defineConfig} from 'vite'; export default defineConfig({publicDir:'assets'})",
                b"import {defineConfig} from 'vite'; export default defineConfig({base:getBase()})",
                b"import {defineConfig} from 'vite'; export default defineConfig({plugins:[unknown()]})"):
            with self.subTest(config=config):
                docs['vite.config.js']=config
                self.assertFalse(B.candidates('index.html',HTML,docs.get,docs.__contains__))

    def test_png_with_intact_envelope_but_corrupt_idat_is_not_served(self):
        docs=self.docs()
        raw=bytearray(docs['public/seed.png'])
        raw[raw.index(b'IDAT') + 4] ^= 0xff
        docs['public/seed.png']=bytes(raw)
        self.assertTrue(docs['public/seed.png'].endswith(b'IEND\xaeB`\x82'))
        self.assertFalse(B.candidates('index.html',HTML,docs.get,docs.__contains__))

    def test_preview_route_uses_frozen_archive_only(self):
        from tools.offline_trial import Snapshot
        b=BytesIO()
        sha='f'*40
        docs=self.docs()
        docs['index.html']=HTML
        with ZipFile(b,'w') as zip:
            for path,data in docs.items():zip.writestr('project-'+sha+'/'+path,data)
        s=Snapshot(b,'owner/project',sha)
        self.addCleanup(s.z.close)
        self.assertIsNone(s.route_asset('index.html','seed.png'))
        s.build_receipts['index.html']={'declaredPublicImages':B.candidates('index.html',HTML,s.raw,s.files.__contains__)}
        self.assertEqual(s.route_asset('index.html','seed.png'),'public/seed.png')
        self.assertIsNone(s.route_asset('index.html','unreferenced.png'))
        self.assertIsNone(s.route_asset('other.html','seed.png'))
