from unittest import TestCase, mock
from hashlib import sha256

from tools.optional_telemetry import project


UUID='267049c5-9e7e-4a1b-a920-83a7f802d304'
URL='https://analytics.example.net/script.js'
TAG='<script defer src="'+URL+'" data-website-id="'+UUID+'"></script>'
JS='<script src="./app.js" defer></script>'


def html(head,body='<main>Óptimo</main>'+JS):
    return ('\ufeff<!doctype html><html><head>\r\n'+head+'\r\n</head><body>'+body+'</body></html>').encode('utf-8')


class OptionalTelemetry(TestCase):
    def test_deletes_exact_bytes_and_reads_only_canonical_local_js(self):
        source=html('<title>Product</title>'+TAG)
        read=mock.Mock(return_value=b'const button = document.querySelector("button");')
        value=project('docs/index.html',source,read)
        after=source.replace(TAG.encode(),b'')
        self.assertEqual(value['html'],after)
        self.assertEqual(value['receipt']['sourceSha256'],sha256(source).hexdigest())
        self.assertFalse(value['receipt']['remoteScriptIdentityVerified'])
        self.assertEqual(value['receipt']['projectionCount'],1)
        read.assert_called_once_with('docs/app.js')

    def test_rejects_lookalikes_duplicate_or_ambiguous_placement(self):
        wrong=[TAG+TAG,TAG.replace('script.js','script.js?x'),
               TAG.replace('analytics.example.net','analytics.Example.net'),
               TAG.replace('analytics.example.net','analytics.10.0.0.2'),
               TAG.replace('analytics.example.net','analytics.example.net:443'),
               TAG.replace('https://analytics','https://person@analytics'),
               TAG.replace('></script>','/>'),
               TAG.replace('></script>','> </script>'),
               TAG.replace(UUID,UUID.replace('-4a1b-','-5a1b-')),
               '<base href="/">'+TAG,'<template>'+TAG+'</template>',
               '<noscript>'+TAG+'</noscript>',
               TAG+'<!-- another reference to '+URL+' -->']
        for head in wrong:
            reader=mock.Mock(return_value=b'const app = true;')
            self.assertIsNone(project('index.htm',html(head),reader),head)
            reader.assert_not_called()

    def test_refuses_uncertain_dependencies_or_missing_independent_script(self):
        self.assertIsNone(project('index.html',html(TAG,'<main></main>'),mock.Mock()))
        for tag in ('<script type="module" src="./main.js"></script>',
                    '<script src="./main.mjs"></script>',
                    '<script type="importmap">{}</script>'+JS,
                    '<script src="./main.ts"></script>'):
            reader=mock.Mock()
            self.assertIsNone(project('index.html',html(TAG,tag),reader))
            reader.assert_not_called()
        self.assertIsNone(project('index.html',html(TAG,'<script src="../app.js"></script>'),mock.Mock()))
        for dep in ('umami.track("start");','const endpoint="'+URL+'";',
                    'import("./remote.js");','fetch("/something");'):
            self.assertIsNone(project('index.html',html(TAG),mock.Mock(return_value=dep.encode())))
        self.assertIsNone(project('index.html',html(TAG,'<img src="https://other.net/a">'+JS),mock.Mock()))

    def test_preserves_unrelated_stylesheet_and_committed_inline_business(self):
        head=TAG+'<link rel="stylesheet" href="https://fonts.example.net/css">'
        source=html(head,'<main></main><script>document.title = "App";</script>')
        reader=mock.Mock()
        answer=project('index.html',source,reader)
        self.assertEqual(answer['html'],source.replace(TAG.encode(),b''))
        self.assertEqual(len(answer['receipt']['retainedInlineScripts']),1)
        reader.assert_not_called()
        source=html(TAG,'<script>window.umami.track("unsafe");</script>')
        self.assertIsNone(project('index.html',source,reader))

    def test_numeric_dns_interior_only(self):
        reader=mock.Mock(return_value=b'const ready = true;')
        valid=TAG.replace('analytics.example.net','analytics.123456.xyz')
        self.assertEqual(project('index.html',html(valid),reader)['receipt']['projectionCount'],1)
        reader.assert_called_once_with('app.js')
        for host in ('analytics.127.0.0.1','127.0.0.1','[::1]','analytics.123456.local',
                     'analytics.xn--numeric.xyz','analytics.-123.xyz','analytics.123456.xyz:443'):
            reader.reset_mock()
            self.assertIsNone(project('index.html',html(TAG.replace('analytics.example.net',host)),reader))
            reader.assert_not_called()


AD_ID='ca-pub-1234567890123456'
AD_URL='https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='+AD_ID
AD_META='<meta name="google-adsense-account" content="'+AD_ID+'">'
AD_TAG='<script async src="'+AD_URL+'" crossorigin="anonymous"></script>'
AD_FONTS="<style>\n@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap');\nbody{font-family: Inter,sans-serif}</style>"
AD_ICON="""<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><circle r='4'/></svg>">"""
AD_BODY="""<main><button>Generate</button>
<a href="https://example.net/project" target="_blank" rel="noopener">Project</a></main>
<script>const img = `<svg xmlns="http://www.w3.org/2000/svg" width="30"></svg>`; document.querySelector('button').onclick = () => document.title = "Ready";</script>"""


class IndependentAdvertising(TestCase):
    def test_only_drops_exact_independent_advertising_tag(self):
        head=AD_META+AD_TAG+AD_ICON+AD_FONTS
        source=html(head,AD_BODY)
        reader=mock.Mock()
        answer=project('index.html',source,reader)
        self.assertEqual(answer['html'],source.replace(AD_TAG.encode(),b''))
        self.assertEqual(answer['receipt']['mode'],'omits-independent-advertising')
        self.assertEqual(answer['receipt']['sourceSha256'],sha256(source).hexdigest())
        self.assertEqual(answer['receipt']['outputSha256'],sha256(answer['html']).hexdigest())
        self.assertFalse(answer['receipt']['outgoingRequestMade'])
        self.assertFalse(answer['receipt']['removedScriptFetched'])
        reader.assert_not_called()

    def test_refuses_access_gating_dynamic_dependence_or_unexpected_sources(self):
        def result(head,body=AD_BODY):
            return project('index.html',html(head,body),mock.Mock(return_value=b'void 1'))
        for head in (AD_META+AD_TAG*2,AD_TAG,AD_META+AD_TAG.replace('123456','567890'),AD_META+TAG+AD_TAG,
                     AD_META+AD_TAG.replace('anonymous','use-credentials'),AD_META+AD_TAG.replace('pagead2.','pagead3.'),
                     AD_META+AD_TAG.replace('"></script>','&other=1"></script>',1),AD_META+AD_TAG.replace('async','defer'),
                     AD_META+AD_TAG.replace('"></script>', '">useAd()</script>')):
            self.assertIsNone(result(head),head)
        for body in (AD_BODY+'<script>window.adsbygoogle.push({})</script>',
                     AD_BODY+'<script>if(adblock) disableApp()</script>',
                     AD_BODY+'<script>fetch("http://www.w3.org/2000/svg")</script>',
                     AD_BODY+'<script src="https://other.example.net/plugin.js"></script>',
                     AD_BODY+'<img src="https://another.example.net/image.png">',
                     AD_BODY.replace('noopener','opener')):
            self.assertIsNone(result(AD_META+AD_TAG,body),body)
