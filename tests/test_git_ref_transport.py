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

    def test_only_truthful_transients_may_switch(self):
        yes=[URLError(TimeoutError()),URLError(socket.gaierror()),HTTPError("about:blank",503,"",{},None)]
        result=R.Selection(REPO,SHA,"main","default","github-anonymous-git-ref")
        for error in yes:
            with patch.object(T.refs,"resolve",side_effect=error),patch.object(G,"probe",return_value=result) as fallback:
                self.assertEqual(T.pin_selection(SRC),result)
                fallback.assert_called_once()
        no=[HTTPError("about:blank",code,"",{},None) for code in (301,401,403,404,429)]
        no.extend((URLError(ssl.SSLCertVerificationError()),R.Refused("tree_branch_ambiguous_or_subpath")))
        for error in no:
            with patch.object(T.refs,"resolve",side_effect=error),patch.object(G,"probe") as fallback:
                with self.assertRaises((HTTPError,URLError,T.GateError)):T.pin_selection(SRC)
                fallback.assert_not_called()
        tree=R.Selection(REPO,branch="main",kind="tree-branch")
        with patch.object(T.refs,"resolve",side_effect=URLError(TimeoutError())),patch.object(G,"probe") as fallback:
            with self.assertRaises(URLError):T.pin_selection(tree)
            fallback.assert_not_called()


if __name__=="__main__":unittest.main()
