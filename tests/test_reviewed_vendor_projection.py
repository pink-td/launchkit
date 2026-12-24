import io, unittest, zipfile
from unittest.mock import patch
from tools import reviewed_vendor_projection as V
from tools import locked_cdn_assets as C


JS_URL=V.JSDELIVR+V.JS
CSS_URL=V.JSDELIVR+V.CSS
CSS_SRI=V._FILES[V.CSS][2]
_JS='<script src="'+JS_URL+'"></script>'
_CSS='<link href="'+CSS_URL+'" rel="stylesheet"integrity="'+CSS_SRI+'" crossorigin="anonymous">'
MODULE='<script src="js/main.js" type="module"></script>'
ASSETS={V.JS:b"/* inert test */",V.CSS:b"/* inert styles */"}


def document(head=_CSS,body=MODULE+_JS):
    return ('<!doctype html><html><head><title>Local example</title>'+head+
            '</head><body><main>A local workspace</main>'+body+'</body></html>').encode("utf-8")


class ReviewedVendorProjectionTest(unittest.TestCase):
    def test_stable_asset_only_rewrite_preserves_order_and_proof(self):
        before=document()
        rows=V.plan(before)
        self.assertEqual([x["path"] for x in rows],[V.CSS,V.JS])
        self.assertEqual([x["sourceSRI"] for x in rows],[True,False])
        with patch.object(V,"_pin",return_value=True):
            html,assets,record=V.rewrite(before,rows,ASSETS)
        self.assertNotIn(JS_URL.encode(),html)
        self.assertNotIn(CSS_URL.encode(),html)
        self.assertIn(MODULE.encode(),html)
        self.assertIn(V._FILES[V.JS][2].encode(),html)
        self.assertTrue(all(k.startswith(C.PREFIX+"/") for k in assets))
        self.assertEqual(record["publisherCommit"],V.PUBLISHER_COMMIT)
        self.assertIs(record["runtimeNetworkAccessed"],False)
        self.assertFalse(record["assets"][1]["explicitSourceSRI"])
        self.assertNotEqual(record["sourceHtmlSHA256"],record["projectedHtmlSHA256"])

    def test_exact_path_origin_integrity_and_attributes(self):
        for body in (
            _JS.replace("5.3.7","5.3.8"), _JS.replace(".bundle.min.js",".min.js"),
            _JS.replace(JS_URL,JS_URL+"?x=1"), _JS.replace("5.3.7","5%2E3.7"),
            _JS.replace("cdn.jsdelivr.net","CDN.JSDELIVR.NET"), _JS.replace("https:","http:"),
            _JS.replace("<script",'<script crossorigin="use-credentials"'),
            _JS.replace("<script",'<script type="module"'),
            _JS.replace("<script",'<script integrity="sha384-wrong"'),
            _JS.replace("<script",'<script onload="fail()"'),
            _JS.replace("></script>","> inline </script>"), _JS+_JS,
            '<template>'+_JS+'</template>', '<script src="https://outside.invalid/unpinned.js"></script>'+_JS,
        ):
            with self.subTest(body=body[:110]):
                # Some variants alone don't select this reviewed route; adding
                # the exact CSS ensures other required remote scripts still fail.
                with self.assertRaises(C.Refuse):V.plan(document(body=body))
        for head in (
            '<base href="https://outside.invalid/">'+_CSS,
            '<meta http-equiv="refresh" content="0;url=https://outside.invalid/">'+_CSS,
            _CSS.replace(CSS_SRI,"sha384-wrong"),
            _CSS.replace('rel="stylesheet"','rel="preload"'),
            _CSS.replace('rel="stylesheet"','rel="stylesheet"href="https://outside.invalid/style.css"'),
            _CSS+'<link rel="stylesheet" href="https://outside.invalid/style.css">',
            _CSS.replace(CSS_URL,CSS_URL+"/"),
        ):
            with self.subTest(head=head[:110]),self.assertRaises(C.Refuse):V.plan(document(head=head))
        self.assertEqual(V.plan(document(head="",body=MODULE)),[])

    def test_any_payload_change_rejected_even_when_html_exacts(self):
        h=document()
        for a in (ASSETS,{V.JS:ASSETS[V.JS]}):
            with self.assertRaises(C.Refuse):V.rewrite(h,V.plan(h),a)
        with self.assertRaises(C.Refuse):V._package(b"not the locked archive")

    def test_snapshot_scan_triggers_only_fixed_vendor_evidence(self):
        from backend.repo_shape import inspect
        rev="a"*40
        def scan(page):
            tree=io.BytesIO()
            with zipfile.ZipFile(tree,"w") as z:
                z.writestr("sample-"+rev+"/app/workspace.html",page)
            tree.seek(0)
            return inspect(tree,"owner/sample",rev)
        self.assertTrue(scan(document())["possibleReviewedBrowserVendor"])
        self.assertFalse(scan(document().replace(b"5.3.7",b"5.3.8"))["possibleReviewedBrowserVendor"])

    def test_cache_only_workers_never_fetch_or_publish(self):
        h=document()
        with patch.object(V,"_read",return_value=None),patch.object(V,"_fetch") as fetch,patch.object(V,"_publish") as publish:
            with self.assertRaises(C.Refuse) as bad:V.prepare(h)
            self.assertIn("not_preflighted",str(bad.exception))
            fetch.assert_not_called()
            publish.assert_not_called()
        with patch.object(V,"_read",return_value=ASSETS),patch.object(V,"_pin",return_value=True),patch.object(V,"_fetch") as fetch:
            self.assertIsNotNone(V.prepare(h))
            fetch.assert_not_called()

    def test_mirror_disagreement_cannot_publish(self):
        with patch.object(V,"_package",return_value=ASSETS),patch.object(V,"_pin",return_value=True),patch.object(V,"_bounded_same",return_value=b"unmatched"):
            with self.assertRaises(C.Refuse) as err:
                V._fetch(object(),10)
        self.assertIn("official_cdn_bytes_differ",str(err.exception))


if __name__=="__main__":
    unittest.main()
