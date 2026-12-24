from base64 import b64encode
from hashlib import sha1, sha256
from io import BytesIO
import json
import unittest

from PIL import Image

from tools import tracked_material_fetch as m


REPO = "fixture/board"
REV = "a" * 40
API = "https://api.github.com/repos/" + REPO + "/git"
TABLE = "docs/images/README.md"
HOME = "docs/images/home.png"
WORK = "docs/images/work.png"
READ = b"""# Board Studio

Original project prose, diagrams, and repository screenshots are licensed
under [CC BY 4.0](CONTENT-LICENSE.md). Third-party data retains its rights.
"""
LEGAL = b"""Original project text and illustrations are licensed under
[Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).

Suggested attribution:
> Board Studio by Board Team, 2026, licensed under CC BY 4.0.
"""


def oid(kind, data):
    tag = f"{kind} {len(data)}\0".encode("ascii")
    return sha1(tag + data).hexdigest()


def image(color):
    buf = BytesIO()
    Image.new("RGB", (800, 450), color).save(buf, format="PNG")
    return buf.getvalue()


def fixture(*, extra=None, fake_digest=False, modes=None):
    # Git-format IDs for the rooted synthetic fixture, without invoking Git.
    files = {HOME: image("navy"), WORK: image("red"), "README.md": READ,
             "CONTENT-LICENSE.md": LEGAL, "docs/images/not-selected.png": image("white")}
    hashes = [sha256(files[p]).hexdigest() for p in (HOME, WORK)]
    if fake_digest:
        hashes[1] = "f" * 64
    files[TABLE] = f"""The captures use the default empty project. No private
data, credentials, or unlicensed third-party media appear.
The screenshots are project documentation covered by the repository's
CC BY 4.0 content licence.

| File | View | SHA-256 |
| --- | --- | --- |
| home.png | Product homepage, 800 by 450 pixels | {hashes[0]} |
| work.png | Project workspace, 800 by 450 pixels | {hashes[1]} |
""".encode("utf-8")
    files.update(extra or {})
    modes = modes or {}
    branch = {}
    for path, raw in files.items():
        current = branch
        bits = path.split("/")
        for bit in bits[:-1]:
            current = current.setdefault(bit, {})
        current[bits[-1]] = raw
    rows, blobs = [], {}

    def tree(entries, prefix=""):
        git = []
        for name, value in entries.items():
            path = prefix + name
            if isinstance(value, dict):
                ident = tree(value, path + "/")
                key, mode = name + "/", "40000"
                rows.append({"path": path, "mode": "040000", "sha": ident, "type": "tree"})
            else:
                ident = oid("blob", value)
                key, mode = name, modes.get(path, "100644")
                rows.append({"path": path, "mode": mode, "sha": ident,
                             "type": "blob", "size": len(value)})
                blobs[ident] = {"sha": ident, "size": len(value), "encoding": "base64",
                                "content": "\n".join(
                                    b64encode(value).decode()[n:n+60]
                                    for n in range(0, len(b64encode(value)), 60))}
            git.append((key, f"{mode} {name}\0".encode("utf-8") + bytes.fromhex(ident)))
        return oid("tree", b"".join(raw for _, raw in sorted(git)))

    root_id = tree(branch)
    routes = {"/commits/" + REV: {"sha": REV, "tree": {"sha": root_id}},
              "/trees/" + root_id + "?recursive=1": {"sha": root_id, "tree": rows, "truncated": False}}
    routes.update({"/blobs/" + key: val for key, val in blobs.items()})
    requests = []

    def transport(url, limit, deadline):
        requests.append(url)
        assert url.startswith(API + "/")
        assert 0 < deadline <= 8.0
        raw = json.dumps(routes[url[len(API):]], ensure_ascii=False).encode("utf-8")
        assert len(raw) <= limit
        return url, raw

    return files, root_id, routes, requests, transport


class TrackedMaterialFetchTests(unittest.TestCase):
    def test_reads_only_required_five_verified_blobs(self):
        files, tree, routes, requests, transport = fixture()
        result = m.fetch(REPO, REV, transport=transport)
        useful = ["README.md", "CONTENT-LICENSE.md", TABLE, HOME, WORK]
        self.assertEqual(result.tree, tree)
        self.assertEqual(result.files, {path: files[path] for path in useful})
        self.assertEqual(result.witnesses, [
            {"path": p, "gitBlob": oid("blob", files[p]), "sha256": sha256(files[p]).hexdigest(),
             "bytes": len(files[p])} for p in useful
        ])
        self.assertEqual(len(requests), 7)
        self.assertNotIn(API + "/blobs/" + oid("blob", files["docs/images/not-selected.png"]), requests)

    def check_refused(self, reason, transport):
        with self.assertRaises(m.Refused) as exc:
            m.fetch(REPO, REV, transport=transport)
        self.assertEqual(exc.exception.code, reason)

    def test_wrong_commit_truncated_tree_mixed_root_and_modified_entries(self):
        _, tree, routes, _, transport = fixture()
        commit = "/commits/" + REV
        tree_route = "/trees/" + tree + "?recursive=1"
        routes[commit]["sha"] = "0" * 40
        self.check_refused("commit_identity", transport)
        routes[commit]["sha"] = REV
        routes[tree_route]["truncated"] = True
        self.check_refused("tree_identity_or_limits", transport)
        routes[tree_route]["truncated"] = False
        routes[tree_route]["sha"] = "0" * 40
        self.check_refused("tree_identity_or_limits", transport)
        routes[tree_route]["sha"] = tree
        entry = next(x for x in routes[tree_route]["tree"] if x["path"] == HOME)
        entry["sha"] = "0" * 40
        self.check_refused("tree_object_mismatch", transport)

    def test_redirect_or_oversize_refused_even_with_custom_transport(self):
        _, _, _, _, good = fixture()
        self.check_refused("response_origin", lambda url, lim, time: ("https://example.invalid", b"{}"))
        self.check_refused("response_size", lambda url, lim, time: (url, b"a" * (lim + 1)))
        self.check_refused("response_origin", lambda url, lim, time: (url + "#redirect", good(url, lim, time)[1]))

    def test_raw_blob_tamper_api_identity_and_declared_digest(self):
        files, _, routes, _, transport = fixture()
        path = "/blobs/" + oid("blob", files[WORK])
        routes[path]["sha"] = "0" * 40
        self.check_refused("blob_identity_or_encoding", transport)
        routes[path]["sha"] = oid("blob", files[WORK])
        raw = bytearray(files[WORK])
        raw[120] ^= 1
        routes[path]["content"] = b64encode(raw).decode("ascii")
        self.check_refused("git_blob_mismatch", transport)
        self.check_refused("material_sha256_mismatch", fixture(fake_digest=True)[-1])

    def test_unsafe_paths_links_and_duplicate_case(self):
        for extra in ({"docs/../secret.txt": b"x"}, {"Docs/images/HOME.png": b"x"}, {"docs/con": b"x"}):
            self.check_refused("unsafe_or_duplicate_tree_path", fixture(extra=extra)[-1])
        self.check_refused("unsupported_tree_entry", fixture(modes={HOME: "120000"})[-1])

    def test_conflict_cannot_fall_back_and_never_fetches_rasters(self):
        for path in ("REUSE.toml", "LAUNCHKIT-ASSETS.json", ".reuse/dep5", "docs/.reuse/dep5",
                     "docs/images/LICENSE", "docs/images/REUSE.toml", WORK + ".license"):
            with self.subTest(path=path):
                files, _, _, requests, transport = fixture(extra={path: b"unknown"})
                self.check_refused("competing_rights", transport)
                for asset in (HOME, WORK):
                    self.assertNotIn(API + "/blobs/" + oid("blob", files[asset]), requests)
        self.check_refused("table_missing_or_ambiguous", fixture(extra={"screenshots/README.md": b"x"})[-1])

    def test_document_fails_before_raster_requests(self):
        files, _, _, requests, transport = fixture(extra={TABLE: b"Screenshot license not declared"})
        self.check_refused("unverified_screenshot_claims", transport)
        x = API + "/blobs/" + oid("blob", files[WORK])
        self.assertNotIn(x, requests)

    def test_bad_source_does_not_call_network(self):
        for bad_repo, bad_revision in (("owner/repo/else", REV), ("owner/repo?x=1", REV),
                                       ("owner/repo", "main"), ("owner/repo.git", REV)):
            with self.assertRaises(m.Refused) as exc:
                m.fetch(bad_repo, bad_revision, transport=lambda *args: self.fail("unexpected fetch"))
            self.assertEqual(exc.exception.code, "source_identity")


if __name__ == "__main__":
    unittest.main()
