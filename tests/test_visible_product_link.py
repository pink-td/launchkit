import unittest

from tools import visible_product_link as L


class Snapshot:
    def __init__(self,rows=None):
        self.rows=rows if rows is not None else [
            dict(path="guides/start.html",allow="automatic",kind="documented-product-entry"),
            dict(path="product/editor.html",allow="automatic",kind="nested-document")]
        self.files={row["path"]:object() for row in self.rows}

    def entry_triage(self):
        return dict(schema="studio/entry-triage/v1",rows=self.rows)


class Page:
    def __init__(self,fact=None,root="guides/start.html",moved=None):
        self.url=L.ORIGIN+"/"+root
        self.moved=moved
        self.fact=fact
        self.requests=[]

    def evaluate(self,code,parameters):
        if code!=L.OBSERVE_JS:
            raise AssertionError("Only the fixed passive probe is allowed")
        self.requests.append(parameters)
        if self.moved:self.url=self.moved
        return self.fact


class ProductLinkTests(unittest.TestCase):
    def test_exact_canonical_documentation_entry_to_sibling_app(self):
        p=Page(dict(href="../product/editor.html",intent="open-product"))
        self.assertEqual(L.candidate(p,Snapshot(),"guides/start.html"),
                         dict(entry="product/editor.html",intent="open-product"))
        self.assertEqual(p.requests,[dict(url=p.url,cap=240)])

    def test_only_exact_automatic_root_or_documented_source(self):
        for entry,kind,expected in (("index.html","root-document",True),
                                   ("nested/index.html","root-document",False),
                                   ("nested/index.html","nested-document",False),
                                   ("docs/index.html","documented-browser-workspace",True)):
            with self.subTest(entry=entry,kind=kind):
                p=Page(dict(href="/product/editor.html",intent="launch-product"),root=entry)
                rows=Snapshot().rows[1:]+[dict(path=entry,allow="automatic",kind=kind)]
                self.assertEqual(bool(L.candidate(p,Snapshot(rows),entry)),expected)

    def test_reject_remote_query_fragment_aliased_escape_and_nonhtml(self):
        for href in ("//outside.invalid/product/editor.html","https://outside.invalid/editor.html",
                     "https://preview.invalid/product/editor.html", "javascript:alert(1)",
                     "../product/editor.html?mode=app","../product/editor.html#app",
                     "../../product/editor.html","../product/editor%2f.html",
                     "../product/editor.html%3fmode=x","../product/../..",
                     "../product/editor.js","start.html","../other/index.html"):
            with self.subTest(href=href):
                self.assertIsNone(L.candidate(Page(dict(href=href,intent="open-product")),
                                             Snapshot(),"guides/start.html"))

    def test_require_a_single_automatic_target_and_safe_purpose(self):
        f=dict(href="../product/editor.html",intent="try-product")
        for allow,kind,reason in (("blocked","prototype",None),
                                  ("manual-only","nested-document",None),
                                  ("automatic","example-or-documentation",None),
                                  ("automatic","reference-policy-document",None),
                                  ("automatic","nested-document","needs-build")):
            with self.subTest(allow=allow,kind=kind,reason=reason):
                s=Snapshot()
                s.rows[1].update(allow=allow,kind=kind,reason=reason)
                self.assertIsNone(L.candidate(Page(f),s,"guides/start.html"))
        s=Snapshot()
        s.rows.append(dict(s.rows[1]))
        self.assertIsNone(L.candidate(Page(f),s,"guides/start.html"))
        self.assertIsNone(L.candidate(Page(f|dict(intent="download")),Snapshot(),"guides/start.html"))
        self.assertIsNone(L.candidate(Page([f,f]),Snapshot(),"guides/start.html"))

    def test_never_accept_detour_or_query_and_never_act_on_source(self):
        f=dict(href="../product/editor.html",intent="start-product")
        p=Page(f,root="guides/start.html?loading")
        self.assertIsNone(L.candidate(p,Snapshot(),"guides/start.html"))
        self.assertFalse(p.requests)
        p=Page(f,moved="https://preview.invalid/other.html")
        self.assertIsNone(L.candidate(p,Snapshot(),"guides/start.html"))
