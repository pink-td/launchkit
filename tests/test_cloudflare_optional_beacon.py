import unittest
from tools.cloudflare_optional_beacon import URL,qualify

SAMPLE='c4'*16
TAG="<script type=\"module\" src=\""+URL+"\" data-cf-beacon='{\"token\":\""+SAMPLE+"\"}'></script>"
HTML="<html><head>"+TAG+"</head><body><script src='./app.js?20'></script></body></html>"

class BlockedBeacon(unittest.TestCase):
    def run_with(self,html=HTML,app=b'const x = 0;',others=()):
        files={'app.js':app,**dict(others)}
        return qualify('index.html',html.encode(),list(files),files.__getitem__)

    def test_preserves_author_bytes_and_never_returns_fixture_token(self):
        proof=self.run_with()
        self.assertTrue(proof['originalBytesPreserved'])
        self.assertTrue(proof['externalScriptMustRemainBlocked'])
        self.assertNotIn(SAMPLE,repr(proof))

    def test_rejects_urls_new_executable_and_dangerous_tag_shapes(self):
        for change in (HTML.replace(URL,URL+'?core=1'),HTML.replace(URL,'https://unknown.example/beacon.min.js'),
                       HTML.replace(TAG,TAG+TAG),HTML.replace('</script>', 'native();</script>',1),
                       HTML.replace(TAG,TAG.replace('type="module"','type="module" onload="start()"')),
                       HTML.replace('</head>',"<link rel='modulepreload' href='"+URL+"'></head>"),
                       HTML.replace(TAG,TAG+"<script src='https://other.example/core.js'></script>")):
            self.assertIsNone(self.run_with(change))

    def test_rejects_required_uses_missing_local_sources_and_unchecked_secondary(self):
        self.assertIsNone(self.run_with(app=b'window.__cfBeacon.required()'))
        self.assertIsNone(self.run_with(others=(('src/secondary.mjs',b'const x = document.querySelector("script[data-cf-beacon]");'),)))
        self.assertIsNone(qualify('index.html',HTML.encode(),[],lambda _:b''))


class OptionalBeaconInRequiredGraph(unittest.TestCase):
    def test_only_verified_declared_beacon_leaves_the_required_graph(self):
        from tools.module_preflight import preflight
        assets={"app.js":b"document.title='Original local tool';"}
        valid=preflight(HTML.encode(),assets.get,entry="index.html",cloudflare_scripts=list(assets))
        self.assertIsNone(valid['reason'])
        self.assertEqual(valid['receipt']['originalAnalyticsModuleNotFetched'],1)
        self.assertEqual(valid['receipt']['documentModuleScripts'],0)
        self.assertEqual(preflight(HTML.encode(),assets.get,entry="index.html")['reason'],
                         'required_static_module_url_not_pinned_to_asset')
        other=HTML.replace('</head>',"<script type='module' src='https://elsewhere.invalid/required.js'></script></head>")
        self.assertEqual(preflight(other.encode(),assets.get,entry="index.html",cloudflare_scripts=list(assets))['reason'],
                         'required_static_module_url_not_pinned_to_asset')
