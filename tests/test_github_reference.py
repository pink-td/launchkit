"""Pin public GitHub branches without starting a browser or contacting GitHub in tests."""
import io
import json
from pathlib import Path
import threading
from urllib.error import HTTPError
from unittest import TestCase, mock

from backend import github_reference as R
from backend import github_trial as G


REPO = "fixture/public-studio"
WEB = "https://github.com/" + REPO
API = "https://api.github.com/repos/" + REPO
HEAD = API + "/git/ref/heads/"
TAG = API + "/git/ref/tags/"
SHA = "9" * 40
NEW_SHA = "8" * 40
DID = "diag-" + "1" * 18


def ref(kind, name, sha=SHA, object_type="commit"):
    return {"ref": f"refs/{kind}/{name}", "object": {"type": object_type, "sha": sha}}


class OfficialFixture:
    def __init__(self, docs=None):
        self.docs = docs or {}
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if url not in self.docs:
            raise HTTPError(url, 404, "absent", {}, io.BytesIO(b""))
        return io.BytesIO(json.dumps(self.docs[url]).encode())


class Sources(TestCase):
    def test_root_blank_and_fixed_commit_remain_distinct(self):
        self.assertEqual(R.parse(WEB, "  "), R.Selection(REPO))
        self.assertEqual(R.parse(WEB, "review/next"), R.Selection(REPO, branch="review/next", kind="branch"))
        for kind in ("commit", "tree"):
            network = OfficialFixture()
            p = R.parse(f"{WEB}/{kind}/{SHA}")
            self.assertEqual(R.resolve(p, network), R.Selection(REPO, SHA, kind="commit"))
            self.assertFalse(network.calls)
        self.assertEqual(G.parse_input(WEB), (REPO, None))

    def test_github_repository_leading_punctuation_uses_the_same_exact_source(self):
        from backend.github_snapshot_transfer import exact_url,Refused
        for name in ("-first-project","_workspace",".github","plain-okay"):
            with self.subTest(name=name):
                source="owner/"+name
                url="https://github.com/"+source
                self.assertEqual(R.parse(url),R.Selection(source))
                self.assertEqual(R.parse(url+"/commit/"+SHA).revision,SHA)
                self.assertEqual(exact_url("https://codeload.github.com/"+source+"/zip/"+SHA),(name,SHA))
        for slug in ("owner/..","owner/.","owner/trailing.","owner/a..b","owner/a%2Fb","owner/a:b","-owner/name","owner/extra/dir"):
            with self.subTest(slug=slug):
                with self.assertRaises(R.Refused):R.parse("https://github.com/"+slug)
                with self.assertRaises(Refused):exact_url("https://codeload.github.com/"+slug+"/zip/"+SHA)

    def test_root_github_https_clone_link_uses_the_same_repository(self):
        from backend.github_snapshot_transfer import exact_url,Refused
        self.assertEqual(R.parse(WEB+".git"),R.Selection(REPO))
        self.assertEqual(R.parse(WEB+".git/", "review/next"),R.Selection(REPO,branch="review/next",kind="branch"))
        for link in (WEB+".git.git", WEB+".git/tree/main", "https://github.com/fixture/.git",
                     "https://github.com.evil.invalid/"+REPO+".git"):
            with self.subTest(link=link),self.assertRaises(R.Refused):R.parse(link)
        with self.assertRaises(Refused):
            exact_url("https://codeload.github.com/"+REPO+".git/zip/"+SHA)

    def test_bad_syntax_does_not_enter_metadata_lookup(self):
        for url, name in [(WEB + "/tree/" + SHA + "/src", ""), (WEB + "/tree/feature%2Fr1", ""),
                          (WEB + "/commit/main", ""), (WEB + "/tree/main", "other"),
                          (WEB, "feature/../main"), (WEB, "feature//next"), (WEB, "refs/heads/main"),
                          (WEB, None), (WEB, "main\n"), (WEB, "foo.lock"), (WEB, "HEAD"),
                          ("https://github.com.evil.invalid/owner/repo", "")]:
            with self.subTest(url=url, name=name), self.assertRaises(R.Refused):
                R.parse(url, name)

    def test_default_reads_named_head_and_slash_branch_uses_exact_head(self):
        branch = "release/next"
        p = OfficialFixture({API: {"private": False, "full_name": REPO.upper(), "default_branch": branch},
                             HEAD+branch: ref("heads", branch)})
        self.assertEqual(R.resolve(R.parse(WEB), p), R.Selection(REPO, SHA, branch, "default"))
        self.assertEqual(p.calls, [API, HEAD+branch])
        p.calls.clear()
        self.assertEqual(R.resolve(R.parse(WEB, branch), p), R.Selection(REPO, SHA, branch, "branch"))
        self.assertEqual(p.calls, [HEAD+branch])

    def test_safe_tree_uses_only_entire_exact_ref(self):
        branch = "release/next"
        p = OfficialFixture({HEAD+branch: ref("heads", branch)})
        self.assertEqual(R.resolve(R.parse(WEB+"/tree/"+branch), p),
                         R.Selection(REPO, SHA, branch, "tree-branch"))
        self.assertEqual(p.calls, [HEAD+branch, TAG+"release", HEAD+"release", TAG+branch])

    def test_tree_tag_or_prefix_ambiguity_never_guesses(self):
        branch = "release/next"
        for alias in (TAG+branch, TAG+"release", HEAD+"release"):
            ns, name = alias.split("/git/ref/")[1].split("/", 1)
            p = OfficialFixture({HEAD+branch: ref("heads", branch), alias: ref(ns, name, NEW_SHA)})
            with self.subTest(alias=alias), self.assertRaisesRegex(R.Refused, "tree_branch_ambiguous_or_subpath"):
                R.resolve(R.parse(WEB+"/tree/"+branch), p)
            self.assertEqual(R.resolve(R.parse(WEB, branch), p).revision, SHA)

    def test_missing_branch_and_wrong_ref_never_use_default(self):
        name = "release/absent"
        for choice, reason in [(R.parse(WEB,name),"public_branch_not_found"),
                               (R.parse(WEB+"/tree/"+name),"public_tree_branch_not_found")]:
            p = OfficialFixture()
            with self.assertRaisesRegex(R.Refused, reason):
                R.resolve(choice, p)
            self.assertEqual(p.calls, [HEAD+name])
        p = OfficialFixture({HEAD+name: ref("tags", name)})
        with self.assertRaisesRegex(R.Refused, "invalid_github_reference_response"):
            R.resolve(R.parse(WEB,name), p)

    def test_receipt_pins_before_download_and_resume_never_follows_branch_head(self):
        fixed_branch = "release/next"
        calls, states = [], []
        def download(repo, rev, **kw):
            calls.append((repo, rev))
            raise G.GateError("download", "fixture_stops_here")
        with (mock.patch.object(G, "record", side_effect=lambda d: states.append(dict(d))),
              mock.patch.object(G, "reports_root", return_value=Path.cwd()/"workbench"/"tmp"),
              mock.patch.object(G, "pin_selection", return_value=R.Selection(REPO,SHA,fixed_branch,"branch")) as select,
              mock.patch.object(G, "download", side_effect=download)):
            prior = G.diagnose(WEB, DID, lambda p:None, branch=fixed_branch)
            select.return_value = R.Selection(REPO,NEW_SHA,fixed_branch,"branch")
            with mock.patch.object(G, "read", return_value=prior):
                retried = G.resume(DID, lambda p:None)
        self.assertEqual(calls, [(REPO,SHA), (REPO,SHA)])
        self.assertEqual(select.call_count, 1)
        self.assertEqual(retried["revision"], SHA)
        self.assertEqual(retried["sourceBranch"], fixed_branch)
        self.assertEqual(retried["parent"], DID)
        self.assertTrue(any(r.get("stage")=="download" and r.get("sourceBranch")==fixed_branch for r in states))

    def test_unpinned_failed_branch_retry_keeps_requested_branch(self):
        requested = "release/next"
        prior = {"id":DID,"repo":REPO,"revision":None,"sourceRefKind":"branch","requestedBranch":requested}
        with (mock.patch.object(G, "record"),
              mock.patch.object(G, "reports_root", return_value=Path.cwd()/"workbench"/"tmp"),
              mock.patch.object(G, "pin_selection", side_effect=G.GateError("pin","public_branch_not_found")) as select,
              mock.patch.object(G,"download") as blocked):
            result = G.diagnose(WEB,"diag-"+"2"*18,lambda p:None,prior=prior)
        select.assert_called_once_with(R.Selection(REPO,branch=requested,kind="branch"))
        self.assertEqual(result["reason"],"public_branch_not_found")
        self.assertIsNone(result["revision"])
        blocked.assert_not_called()

    def test_actual_http_entry_advertises_and_forwards_optional_branch(self):
        from backend import api
        from fastapi.testclient import TestClient
        done = threading.Event()
        function = mock.Mock()
        def diagnose(url, did, announce, *, branch=""):
            function(url, branch)
            announce(dict(id=did, repo=REPO, revision=SHA, sourceBranch=branch, requestedBranch=branch,
                          sourceRefKind="branch", stage="build", status="failed"))
            done.set()
        with (mock.patch.object(api, "diag_task", dict(busy=False,current=None)),
              mock.patch.object(G, "history", return_value=[]), mock.patch.object(G, "diagnose", side_effect=diagnose)):
            client = TestClient(api.app, base_url="http://127.0.0.1:44328")
            self.assertEqual(client.get("/api/diagnosis/status").json()["features"]["githubBranchSelection"], True)
            headers = {"x-session": api.token}
            response = client.post("/api/diagnosis",headers=headers,json={"url":WEB+"/commit/"+SHA,"branch":"release/next"})
            self.assertEqual(response.status_code,400)
            response = client.post("/api/diagnosis",headers=headers,json={"url":WEB,"branch":"release/next"})
            self.assertEqual(response.status_code,202)
            self.assertTrue(done.wait(2))
            state=client.get("/api/diagnosis/status").json()["task"]["current"]
            self.assertEqual((state["sourceBranch"],state["revision"]),("release/next",SHA))
            function.assert_called_once_with(WEB,"release/next")
