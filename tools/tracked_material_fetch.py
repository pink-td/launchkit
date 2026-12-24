"""Small, fixed GitHub object reads for documentary fallback only.

No archive is assembled and nothing is executed or written. The caller must
still validate raster safety, render rights and viewer-facing classification.
"""
from __future__ import annotations

from base64 import b64decode
from binascii import Error as Base64Error
from dataclasses import dataclass
from hashlib import sha1, sha256
import json
import re
import time
import unicodedata
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPRedirectHandler, ProxyHandler, Request, build_opener,
)

from backend.screenshot_table import _ALLOWED_TABLES, claims


_API = "https://api.github.com"
_SHA1 = re.compile(r"[0-9a-f]{40}")
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)
_COMMIT_CAP = 96 * 1024
_TREE_CAP = 2 * 1024 * 1024
_TREE_ENTRIES = 9000
_TEXT_CAP = 128 * 1024
_TABLE_CAP = 24 * 1024
_TOTAL_RAW = 3 * 1024 * 1024
_PER_IMAGE = 1800 * 1024
_BLOB_COUNT = 5
_DEADLINE = 28.0
_SINGLE_CALL = 8.0
_DATA_MODE = {"100644", "100755"}


@dataclass(frozen=True, slots=True)
class BoundFiles:
    tree: str
    files: dict[str, bytes]
    witnesses: list[dict]


class Refused(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Refused("redirect")


def _transport(url, max_bytes, timeout_seconds):
    """Single direct request; no credentials, cookies, proxies or redirects."""
    # Deadline is checked while streaming, separate from socket timeout.
    # The enclosing command runner also enforces a process-level wall cap.
    deadline = time.monotonic() + timeout_seconds
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Accept-Encoding": "identity",
        "User-Agent": "LaunchKit-Tracked-Material/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with opener.open(request, timeout=timeout_seconds) as source:
            if source.geturl() != url or source.status != 200:
                raise Refused("response_origin")
            content_length = source.headers.get("Content-Length")
            if content_length is not None and (not content_length.isascii() or
                    not content_length.isdecimal() or len(content_length) > 10 or
                    int(content_length) > max_bytes):
                raise Refused("response_size")
            if source.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise Refused("response_encoding")
            out = bytearray()
            read = getattr(source, "read1", source.read)
            while True:
                if time.monotonic() >= deadline:
                    raise Refused("time_budget")
                part = read(min(65536, max_bytes + 1 - len(out)))
                if not part:
                    break
                out.extend(part)
                if len(out) > max_bytes:
                    raise Refused("response_size")
            return source.geturl(), bytes(out)
    except (OSError, URLError, TimeoutError):
        raise Refused("github_unavailable") from None


def _distinct(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise Refused("ambiguous_response")
        output[key] = value
    return output


def _identity(value):
    return isinstance(value, str) and bool(_SHA1.fullmatch(value))


def _valid_path(path):
    if not isinstance(path, str) or not 0 < len(path) <= 1000 or unicodedata.normalize("NFC", path) != path:
        return False
    parts = path.split("/")
    if not 1 <= len(parts) <= 40:
        return False
    return all(
        part and part not in (".", "..") and part.casefold() != ".git" and
        not part.endswith((" ", ".")) and not _RESERVED.match(part) and
        not any(c in '\\:<>"|?*' or unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in part)
        for part in parts
    )


def _oid(kind, data):
    return sha1(kind + b" " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def _index_tree(document, tree_id):
    rows = document.get("tree")
    if (document.get("sha") != tree_id or document.get("truncated") is not False or
            not isinstance(rows, list) or len(rows) > _TREE_ENTRIES):
        raise Refused("tree_identity_or_limits")
    entries = {}
    names = set()
    children = {"": []}
    for row in rows:
        if not isinstance(row, dict):
            raise Refused("unsafe_tree_row")
        path, kind, mode, ident = (row.get(key) for key in ("path", "type", "mode", "sha"))
        if not _valid_path(path) or path.casefold() in names or not _identity(ident):
            raise Refused("unsafe_or_duplicate_tree_path")
        names.add(path.casefold())
        is_dir = kind == "tree" and mode == "040000"
        if is_dir:
            children.setdefault(path, [])
        elif (kind != "blob" or not isinstance(mode, str) or mode not in _DATA_MODE
                or type(row.get("size")) is not int or not 0 <= row["size"] < (1 << 40)):
            raise Refused("unsupported_tree_entry")
        entries[path] = row
        parent, _, name = path.rpartition("/")
        raw_name = name.encode("utf-8")
        children.setdefault(parent, []).append(
            (raw_name + (b"/" if is_dir else b""), (b"40000" if is_dir else mode.encode("ascii")) +
                b" " + raw_name + b"\0" + bytes.fromhex(ident))
        )
    # API identifies the root and lists Git tree entries. Re-hashing each
    # directory also binds the flattened listing to the actual tree object.
    for path, parts in children.items():
        if path and (path not in entries or entries[path].get("type") != "tree"):
            raise Refused("tree_hierarchy")
        expected = entries[path]["sha"] if path else tree_id
        if _oid(b"tree", b"".join(data for _, data in sorted(parts))) != expected:
            raise Refused("tree_object_mismatch")
    return entries


def _reject_competing(entries, table_path, paths=()):
    names = {name.casefold() for name in entries}
    directory = table_path.rsplit("/", 1)[0]
    levels = [""] + ["/".join(directory.split("/")[:i]) + "/" for i in range(1, len(directory.split("/")) + 1)]
    for prefix in levels:
        denied = ["reuse.toml", ".reuse/dep5", "launchkit-assets.json"]
        if prefix:
            denied += ["license", "license.md", "license.txt", "licence", "licence.md",
                       "licensing.md", "copyright", "copyright.md", "copying", "copying.md",
                       "content-license.md", "notice", "notice.md", "third_party_notices.md"]
        if any((prefix + candidate).casefold() in names for candidate in denied):
            raise Refused("competing_rights")
    if any((path + ".license").casefold() in names for path in paths):
        raise Refused("competing_rights")


def fetch(repo, revision, *, transport=None) -> BoundFiles:
    """Read exactly three author license/table documents and two declared rasters.

    The optional transport for tests is called as
    transport(url, max_bytes, timeout_seconds) -> (final_url, body_bytes).
    """
    if (not isinstance(repo, str) or not _REPO.fullmatch(repo) or
            repo.endswith((".", ".git")) or not _identity(revision)):
        raise Refused("source_identity")
    if transport is not None and not callable(transport):
        raise Refused("invalid_transport")
    transport = transport or _transport
    prefix = f"{_API}/repos/{repo}/git"
    deadline = time.monotonic() + _DEADLINE

    def query(relative, cap):
        left = deadline - time.monotonic()
        if left <= 0:
            raise Refused("time_budget")
        url = prefix + relative
        uri = urlsplit(url)
        if uri.scheme != "https" or uri.netloc != "api.github.com" or uri.fragment:
            raise Refused("request_origin")
        try:
            final_url, content = transport(url, cap, min(left, _SINGLE_CALL))
        except Refused:
            raise
        except (ValueError, TypeError, OSError, URLError):
            raise Refused("github_unavailable") from None
        if time.monotonic() > deadline:
            raise Refused("time_budget")
        if final_url != url:
            raise Refused("response_origin")
        if not isinstance(content, bytes) or not content or len(content) > cap:
            raise Refused("response_size")
        try:
            doc = json.loads(content.decode("utf-8"), object_pairs_hook=_distinct)
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            raise Refused("invalid_response") from None
        if not isinstance(doc, dict):
            raise Refused("invalid_response")
        return doc

    commit = query("/commits/" + revision, _COMMIT_CAP)
    tree_meta = commit.get("tree")
    if commit.get("sha") != revision or not isinstance(tree_meta, dict) or not _identity(tree_meta.get("sha")):
        raise Refused("commit_identity")
    tree = tree_meta["sha"]
    entries = _index_tree(query("/trees/" + tree + "?recursive=1", _TREE_CAP), tree)
    table_paths = sorted(path for path in entries if path.casefold() in _TABLE_PATH_LOWER)
    if len(table_paths) != 1 or table_paths[0] not in _ALLOWED_TABLES:
        raise Refused("table_missing_or_ambiguous")
    table_path = table_paths[0]
    _reject_competing(entries, table_path)
    files = {}
    witnesses = []
    total = 0

    def blob(path, max_raw, digest=None):
        nonlocal total
        entry = entries.get(path)
        if (entry is None or entry.get("type") != "blob" or
                not 0 < entry["size"] <= max_raw or len(witnesses) >= _BLOB_COUNT or
                total + entry["size"] > _TOTAL_RAW):
            raise Refused("material_missing_or_size")
        expected_size, git_blob = entry["size"], entry["sha"]
        # GitHub wraps the canonical base64 text every 60 columns (newlines
        # use two JSON characters); permit a bounded 10% wrap allowance.
        base64_size = 4 * ((expected_size + 2) // 3)
        cap = base64_size + base64_size // 10 + 4096
        doc = query("/blobs/" + git_blob, cap)
        content = doc.get("content")
        if (doc.get("sha") != git_blob or type(doc.get("size")) is not int or
                doc["size"] != expected_size or doc.get("encoding") != "base64" or
                not isinstance(content, str) or not content.isascii()):
            raise Refused("blob_identity_or_encoding")
        content = content.replace("\n", "").replace("\r", "")
        if len(content) != base64_size:
            raise Refused("blob_encoded_size")
        try:
            raw = b64decode(content, validate=True)
        except (Base64Error, ValueError):
            raise Refused("blob_encoding") from None
        if len(raw) != expected_size or _oid(b"blob", raw) != git_blob:
            raise Refused("git_blob_mismatch")
        actual = sha256(raw).hexdigest()
        if digest is not None and actual != digest:
            raise Refused("material_sha256_mismatch")
        total += len(raw)
        files[path] = raw
        witnesses.append({"path": path, "gitBlob": git_blob, "sha256": actual, "bytes": len(raw)})
        return raw

    def text(path, cap):
        try:
            result = blob(path, cap).decode("utf-8")
        except UnicodeError:
            raise Refused("material_not_utf8") from None
        if "\x00" in result:
            raise Refused("material_not_utf8")
        return result

    readme = text("README.md", _TEXT_CAP)
    legal = text("CONTENT-LICENSE.md", _TABLE_CAP)
    table = text(table_path, _TABLE_CAP)
    wanted = claims(table, readme, legal, table_path)
    directory = table_path.rpartition("/")[0]
    if len(wanted) != 2 or {item.view_kind for item in wanted} != {"homepage", "workspace"}:
        raise Refused("unverified_screenshot_claims")
    if any(item.path.rpartition("/")[0] != directory or item.license != "CC-BY-4.0"
           or item.source != table_path or not _valid_path(item.path) or
           not re.fullmatch(r"[0-9a-f]{64}", item.sha256) for item in wanted):
        raise Refused("unverified_screenshot_claims")
    _reject_competing(entries, table_path, [item.path for item in wanted])
    if any(item.path not in entries or entries[item.path].get("type") != "blob" or
           not 0 < entries[item.path]["size"] <= _PER_IMAGE for item in wanted):
        raise Refused("material_missing_or_size")
    if total + sum(entries[item.path]["size"] for item in wanted) > _TOTAL_RAW:
        raise Refused("material_missing_or_size")
    for item in wanted:
        blob(item.path, _PER_IMAGE, item.sha256)
    return BoundFiles(tree, files, witnesses)


_TABLE_PATH_LOWER = frozenset(path.casefold() for path in _ALLOWED_TABLES)
