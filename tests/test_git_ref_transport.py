"""Exercise bounded official ref advertisements without touching GitHub."""
import io
import socket
import ssl
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from backend import git_ref_transport as G
from backend import github_reference as R
from backend import github_trial as T

REPO="owner/project"
SHA="1"*40
OTHER="2"*40
SRC=R.Selection(REPO)


def pkt(w):
    return f"{len(w)+4:04x}".encode()+w


def wire(*,head=SHA,name="main",ref=SHA,extra=(), caps=None, advertised=None):
    cap=caps if caps is not None else "multi_ack symref=HEAD:refs/heads/"+name
    lines=advertised if advertised is not None else [(ref,"refs/heads/"+name),*extra]
    return (pkt(G.HEADER)+b"0000"+pkt((head+" HEAD\0"+cap+"\n").encode())
            +b"".join(pkt(f"{h} {r}\n".encode()) for h,r in lines)+b"0000")


class RefTransportTest(unittest.TestCase):
    def test_default_matches_advertised_named_head(self):
        got=G.parse_advertisement(wire(name="edge",extra=((OTHER,"refs/pull/99/head"),)),SRC)
        self.assertEqual((got.branch,got.revision,got.reference_transport),("edge",SHA,"github-anonymous-git-ref"))

    def test_explicit_slash_name_not_tag_and_not_symbolic_head(self):
        x=R.Selection(REPO,branch="review/dot-version",kind="branch")
        self.assertEqual(G.parse_advertisement(wire(extra=((OTHER,"refs/heads/review/dot-version"),)),x).revision,OTHER)
        with self.assertRaisesRegex(R.Refused,"public_branch_not_found"):
            G.parse_advertisement(wire(extra=((OTHER,"refs/tags/review/dot-version"),)),x)
        with self.assertRaisesRegex(R.Refused,"unsupported_anonymous_ref_probe"):
            G.parse_advertisement(wire(),R.Selection(REPO,branch="main",kind="tree-branch"))

    def test_malformed_or_mismatched_adverts_fail_closed(self):
        for body in (wire(ref=OTHER), wire(caps="no-symref"), wire()[:-1], wire()+b"x",
                     wire(extra=((SHA,"refs/heads/main"),)), b"0030"+b"not the official Git header",
                     wire(extra=((OTHER,"HEAD"),)), wire(ref="0"*40)):
            with self.subTest(body=body[:30]):
                with self.assertRaises(R.Refused):G.parse_advertisement(body,SRC)

    def test_transport_uses_exact_anonymous_endpoint_and_mime(self):
        class Response(io.BytesIO):
            status=200
            headers={"Content-Type":G.TYPE}
        def open_(req,timeout):
            self.assertEqual(req.full_url,"https://github.com/"+REPO+".git/info/refs?service=git-upload-pack")
            self.assertEqual(req.get_method(),"GET")
            self.assertNotIn("Authorization",req.headers)
            self.assertGreater(timeout,0)
            return Response(wire())
        self.assertEqual(G.probe(SRC,20,opener=open_,now=lambda:10).revision,SHA)
        class Wrong(Response):
            headers={"Content-Type":"text/html"}
        with self.assertRaises(R.Refused):G.probe(SRC,20,opener=lambda *a,**k:Wrong(wire()),now=lambda:10)

    def test_root_pins_with_git_and_no_rest(self):
        result=R.Selection(REPO,SHA,"main","default","github-anonymous-git-ref-v2")
        with (patch.object(T.refs,"resolve") as rest,
              patch.object(G,"probe_scoped",return_value=result) as query,
              patch.object(G,"probe") as legacy):
            self.assertEqual(T.pin_selection(SRC),result)
            query.assert_called_once()
            legacy.assert_not_called()
            rest.assert_not_called()

    def test_only_truthful_transients_may_switch_git_protocols(self):
        yes=[URLError(TimeoutError()),URLError(socket.gaierror()),HTTPError("about:blank",503,"",{},None),
             G.ScopedUnavailable("official_git_scoped_ref_unsupported")]
        result=R.Selection(REPO,SHA,"main","default","github-anonymous-git-ref")
        for error in yes:
            with (patch.object(T.refs,"resolve") as rest,patch.object(G,"probe_scoped",side_effect=error),
                  patch.object(G,"probe",return_value=result) as fallback):
                self.assertEqual(T.pin_selection(SRC),result)
                fallback.assert_called_once()
                rest.assert_not_called()
        no=[HTTPError("about:blank",code,"",{},None) for code in (301,401,403,404,429)]
        no.extend((URLError(ssl.SSLCertVerificationError()),R.Refused("invalid_official_git_ref_advertisement")))
        for error in no:
            with (patch.object(T.refs,"resolve") as rest,patch.object(G,"probe_scoped",side_effect=error),
                  patch.object(G,"probe") as fallback):
                with self.assertRaises((HTTPError,URLError,T.GateError)):T.pin_selection(SRC)
                fallback.assert_not_called()
                rest.assert_not_called()
        tree=R.Selection(REPO,branch="main",kind="tree-branch")
        with patch.object(T.refs,"resolve",side_effect=URLError(TimeoutError())),patch.object(G,"probe_scoped") as query:
            with self.assertRaises(URLError):T.pin_selection(tree)
            query.assert_not_called()


def v2_caps(*, extra=(), prelude=True):
    return ((pkt(G.HEADER)+b"0000" if prelude else b"")
            +b"".join(pkt(row+b"\n") for row in (b"version 2",b"ls-refs=unborn",*extra))+b"0000")


def refs_reply(*items):
    return b"".join(pkt((s+" "+n+(" "+a if a else "")+"\n").encode()) for s,n,a in items)+b"0000"


class RefTransportV2Test(unittest.TestCase):
    def invoke(self,replies,options=None,*,source=SRC):
        class Response(io.BytesIO):
            status=200
            def __init__(self,payload,ctype,tweaks=None):
                super().__init__(payload)
                self.headers={"Content-Type":ctype,"Content-Length":str(len(payload)),**(tweaks or {})}
        calls=[]
        base="https://github.com/"+REPO+".git"
        def open_(req,timeout):
            pos=len(calls)
            self.assertGreater(timeout,0)
            hdr={k.lower():v for k,v in req.header_items()}
            self.assertEqual(hdr["git-protocol"],"version=2")
            self.assertFalse({"authorization","proxy-authorization","cookie"} & hdr.keys())
            if pos==0:
                self.assertEqual((req.full_url,req.get_method()),(base+"/info/refs?service=git-upload-pack","GET"))
                self.assertIsNone(req.data)
                mime=G.TYPE
            else:
                self.assertEqual((req.full_url,req.get_method()),(base+"/git-upload-pack","POST"))
                self.assertEqual(hdr["content-type"],G.REQUEST)
                self.assertTrue(req.data.startswith(pkt(b"command=ls-refs\n")+b"0001"))
                self.assertNotIn(b"command=fetch",req.data)
                mime=G.RESULT
            calls.append(req.data)
            self.assertLess(pos,len(replies))
            return Response(replies[pos],mime,options.get(pos) if options else None)
        got=G.probe_scoped(source,20,opener=open_,now=lambda:10)
        self.assertEqual(len(calls),len(replies))
        return got,calls

    def test_default_queries_only_head_and_named_default(self):
        named="refs/heads/release/stable"
        replies=[v2_caps(extra=(b"object-format=sha1",)),
                 refs_reply((SHA,"HEAD","symref-target:"+named)),
                 refs_reply((OTHER,named+"-backup",None),(SHA,named,None))]
        got,calls=self.invoke(replies)
        self.assertEqual((got.branch,got.revision,got.reference_transport),
                         ("release/stable",SHA,"github-anonymous-git-ref-v2"))
        self.assertIn(pkt(b"ref-prefix HEAD\n"),calls[1])
        self.assertIn(pkt(b"ref-prefix "+named.encode()+b"\n"),calls[2])
        self.assertNotIn(pkt(b"ref-prefix refs/\n"),calls[2])

    def test_explicit_slash_branch_never_slips_to_tag_or_other_branch(self):
        source=R.Selection(REPO,branch="review/build",kind="branch")
        target="refs/heads/review/build"
        match=refs_reply((SHA,"refs/tags/review/build",None),(OTHER,target,None))
        got,calls=self.invoke([v2_caps(prelude=False),match],source=source)
        self.assertIn(pkt(b"ref-prefix refs/heads/review/build\n"),calls[1])
        self.assertEqual((got.branch,got.revision),("review/build",OTHER))
        with self.assertRaisesRegex(R.Refused,"public_branch_not_found"):
            self.invoke([v2_caps(),refs_reply((SHA,"refs/tags/review/build",None))],source=source)

    def test_race_or_missing_named_default_is_not_guessed(self):
        head=refs_reply((SHA,"HEAD","symref-target:refs/heads/main"))
        for answer in (b"0000",refs_reply((OTHER,"refs/heads/main",None)),
                       refs_reply((SHA,"refs/heads/main","symref-target:refs/heads/dev"))):
            with self.subTest(answer=answer),self.assertRaisesRegex(R.Refused,"official_git_default_branch_unresolved"):
                self.invoke([v2_caps(),head,answer])

    def test_bad_framing_duplicate_refs_mime_and_large_replies_refused(self):
        head=refs_reply((SHA,"HEAD","symref-target:refs/heads/main"))
        for answer in (head[:-1],head+b"0000",refs_reply((SHA,"HEAD",None),(OTHER,"HEAD",None))):
            with self.subTest(answer=answer),self.assertRaises(R.Refused):
                self.invoke([v2_caps(),answer])
        for tweak in ({"Content-Type":"text/plain"},{"Content-Length":str(G.SCOPED_MAX+1)},
                      {"Content-Encoding":"gzip"}):
            with self.assertRaises(R.Refused):self.invoke([v2_caps(),head],{1:tweak})

    def test_valid_v0_web_advertisement_still_works(self):
        got,calls=self.invoke([wire(name="edge")])
        self.assertEqual((got.branch,got.reference_transport,calls),("edge","github-anonymous-git-ref",[None]))


if __name__=="__main__":unittest.main()
