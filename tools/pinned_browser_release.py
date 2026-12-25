"""Conservative discovery and normalization of a published browser artifact.

No network or source execution here. The trusted caller owns official REST/asset
transport, the sandbox, and all release and user-facing qualification decisions.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import re
import stat
import zipfile
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit

MAX_ZIP = 12 * 1024**2
MAX_EXPANDED = MAX_ZIP - 400 * 1024
MAX_FILE = 5_000_000
MAX_HTML = 512 * 1024
MAX_ITEMS = 600
MAX_PAGES = 3
PAGE_SIZE = 30
FULL_SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
REPO = re.compile(r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})")
SAFE_SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@+-]{0,126}")
DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", re.I)
BROWSER_LABEL = re.compile(r"(?:^|[-_.])(?:browser|web|static|client|frontend)(?=[-_.]|$)", re.I)
NOT_BROWSER_LABEL = re.compile(r"(?:^|[-_.])(?:source|src|server|backend|linux|windows|macos|darwin|win32|symbols|debug)(?=[-_.]|$)", re.I)
NONPRODUCT_HTML = re.compile(r"(?:^|[-_.])(?:readme|docs?|documentation|changelog|license|notices?|manual)(?=[-_.]|$)", re.I)
SOURCE_SUFFIX = {".ts", ".tsx", ".jsx", ".vue", ".svelte", ".astro", ".php", ".py", ".rb", ".go",
                 ".java", ".cs", ".sh", ".ps1", ".exe", ".dll", ".node", ".wasm", ".mjs.map"}
SOURCE_FILES = {"package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "dockerfile",
                "tsconfig.json", "composer.json", "go.mod", "cargo.toml", "requirements.txt"}
SOURCE_DIRS = {"node_modules", ".git", ".github", "server", "backend", "__studio_vendor__"}
SCRIPT_TYPE = {"", "module", "application/javascript", "text/javascript", "application/ecmascript", "text/ecmascript"}


class Refuse(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def need(ok, code):
    if not ok:
        raise Refuse(code)


def identity(repo, revision):
    match = REPO.fullmatch(repo) if isinstance(repo, str) else None
    need(match and match[2] not in (".", "..") and bool(SAFE_SEGMENT.fullmatch(match[2]))
         and not match[2].endswith(".") and not DEVICE.fullmatch(match[2])
         and isinstance(revision, str) and FULL_SHA.fullmatch(revision), "invalid_repository_or_revision")
    return match[2]


def obj_id(x):
    return type(x) is int and 0 < x < 2**63


def git_tag(tag):
    return (isinstance(tag, str) and 0 < len(tag) <= 160 and
            bool(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+/-]*", tag)) and
            ".." not in tag and all(x and not x.startswith(".") and not x.endswith((".", ".lock"))
                                    for x in tag.split("/")))


def api(get_json, path):
    try:
        return get_json(path)
    except Exception as err:
        raise Refuse("release_api_unavailable") from err


def tagged_commit(base, tag, get_json):
    ref = api(get_json, f"{base}/git/ref/tags/{quote(tag, safe='')}")
    need(isinstance(ref, dict) and ref.get("ref") == "refs/tags/" + tag, "release_tag_unverified")
    current = ref.get("object")
    seen = set()
    for _ in range(5):
        need(isinstance(current, dict), "release_tag_unverified")
        sha, kind = current.get("sha"), current.get("type")
        need(isinstance(sha, str) and FULL_SHA.fullmatch(sha) and sha not in seen, "release_tag_unverified")
        if kind == "commit":
            return sha
        need(kind == "tag", "release_tag_unverified")
        seen.add(sha)
        tag_object = api(get_json, f"{base}/git/tags/{sha}")
        need(isinstance(tag_object, dict) and tag_object.get("sha") == sha, "release_tag_unverified")
        current = tag_object.get("object")
    raise Refuse("release_tag_unverified")


def artifact_format(name):
    if not (isinstance(name, str) and SAFE_SEGMENT.fullmatch(name) and not DEVICE.fullmatch(name)
            and not NOT_BROWSER_LABEL.search(name)):
        return None
    if name.lower().endswith(".zip") and BROWSER_LABEL.search(name):
        return "browser-zip"
    if name.lower().endswith(".html") and not NONPRODUCT_HTML.search(name):
        return "single-html"
    return None


def assets_for(base, release):
    # GitHub's release representation embeds assets. Bound and reject truncated/no-list
    # results on the conservative path; the trusted call must return the full REST object.
    assets = release.get("assets")
    need(isinstance(assets, list) and len(assets) <= 100, "release_asset_list_unverified")
    result, seen = [], set()
    for a in assets:
        need(isinstance(a, dict) and obj_id(a.get("id")) and a["id"] not in seen, "release_asset_list_unverified")
        seen.add(a["id"])
        name, size, digest = a.get("name"), a.get("size"), a.get("digest")
        form = artifact_format(name)
        if not form:
            continue
        limit = MAX_HTML if form == "single-html" else MAX_ZIP
        if not (a.get("state") == "uploaded" and type(size) is int and 0 < size <= limit
                and isinstance(digest, str) and DIGEST.fullmatch(digest)):
            continue
        aid = a["id"]
        p = f"{base}/releases/assets/{aid}"
        need(a.get("url") in (None, "https://api.github.com" + p), "release_asset_url_unverified")
        result.append(dict(assetId=aid, name=name, size=size, digest=digest, downloadPath=p, sourceFormat=form))
    return result


def candidate(repo, revision, get_json):
    """Return the sole plausible browser asset pinned to this exact commit, else refuse."""
    identity(repo, revision)
    need(callable(get_json), "release_api_unavailable")
    base = "/repos/" + repo
    matches, seen_releases, saw_tag = [], set(), False
    for page in range(1, MAX_PAGES+1):
        releases = api(get_json, f"{base}/releases?per_page={PAGE_SIZE}&page={page}")
        need(isinstance(releases, list) and len(releases) <= PAGE_SIZE, "release_list_unverified")
        for rel in releases:
            need(isinstance(rel, dict) and obj_id(rel.get("id")) and rel["id"] not in seen_releases,
                 "release_list_unverified")
            seen_releases.add(rel["id"])
            if not (rel.get("immutable") is True and rel.get("draft") is False and rel.get("prerelease") is False
                    and git_tag(rel.get("tag_name"))):
                continue
            tag, release_id = rel["tag_name"], rel["id"]
            # Resolve the official ref instead of trusting target_commitish.
            if tagged_commit(base, tag, get_json) != revision:
                continue
            saw_tag = True
            for asset in assets_for(base, rel):
                matches.append(dict(asset, repo=repo, revision=revision, releaseId=release_id, tag=tag,
                                    immutable=True, kind="official-pinned-browser-release-asset"))
            need(len(matches) < 2, "release_browser_asset_ambiguous")
        if len(releases) < PAGE_SIZE:
            break
    else:
        raise Refuse("release_search_budget")
    need(matches, "release_browser_asset_not_found" if saw_tag else "release_exact_immutable_tag_not_found")
    return matches[0]


def pathparts(value, directory=False):
    need(isinstance(value, str) and 0 < len(value) <= 220 and not any(c in value for c in "\\:%"),
         "release_zip_invalid_path")
    if directory:
        need(value.endswith("/"), "release_zip_invalid_path")
        value = value[:-1]
    parts = value.split("/")
    need(len(parts) <= 15 and all(SAFE_SEGMENT.fullmatch(x) and
         not x.endswith(".") and not DEVICE.fullmatch(x) for x in parts), "release_zip_invalid_path")
    return parts


class Entry(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.scripts = []
        self.unsupported = False

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "base":
            self.unsupported = True
        if tag != "script":
            return
        kind = (fields.get("type") or "").strip().lower()
        if kind in ("importmap", "speculationrules"):
            self.unsupported = True
        if kind not in SCRIPT_TYPE:
            return
        if len(attrs) != len(fields) or not fields.get("src"):
            self.unsupported = True
        else:
            self.scripts.append(fields["src"])


def validate_html(files, name):
    raw = files[name]
    need(0 < len(raw) <= MAX_HTML, "release_entry_html_unverified")
    page = Entry()
    try:
        page.feed(raw.decode("utf-8-sig"))
        page.close()
    except (ValueError, UnicodeError) as err:
        raise Refuse("release_entry_html_unverified") from err
    need(not page.unsupported and 0 < len(page.scripts) <= 20, "release_entry_not_built_browser_html")
    parent = name.rpartition("/")[0]
    for src in page.scripts:
        try:
            u = urlsplit(src)
        except ValueError as err:
            raise Refuse("release_entry_not_built_browser_html") from err
        need(not any(c in src for c in "\\:%") and not u.scheme and not u.netloc and
             not u.query and not u.fragment and u.path, "release_entry_not_built_browser_html")
        p = u.path
        if p.startswith("/"):
            # A root-relative built asset is valid only under the selected packaged root.
            target = "/".join(filter(None, (parent, p[1:])))
        elif p.startswith("./"):
            target = "/".join(filter(None, (parent, p[2:])))
        else:
            target = "/".join(filter(None, (parent, p)))
        pathparts(target)
        need(target in files and target.lower().endswith((".mjs", ".js")) and files[target],
             "release_entry_not_built_browser_html")


def _verified_digest(data, expected, limit):
    need(isinstance(expected, str) and DIGEST.fullmatch(expected), "release_digest_unverified")
    need(type(data) is bytes and 0 < len(data) <= limit, "release_asset_size_budget")
    actual = "sha256:" + hashlib.sha256(data).hexdigest()
    need(hmac.compare_digest(actual, expected), "release_asset_digest_mismatch")
    return actual


class StandaloneHTML(HTMLParser):
    """Check the file shape. The offline browser still owns all isolation and proof."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.document = self.bad = self.in_script = self.inline_script = False
        self.scripts = 0

    def handle_decl(self, decl):
        self.document |= decl.strip().casefold() == "doctype html"

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if (tag in ("base", "iframe", "frame", "object", "embed", "portal", "fencedframe") or
            tag == "meta" and (fields.get("http-equiv") or "").strip().lower() == "refresh"):
            self.bad = True
        if tag == "script":
            kind = (fields.get("type") or "").strip().lower()
            if "src" in fields or len(fields) != len(attrs) or kind in ("importmap", "speculationrules"):
                self.bad = True
            self.in_script = kind in SCRIPT_TYPE
            self.scripts += int(self.in_script)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False

    def handle_data(self, data):
        if self.in_script and data.strip():
            self.inline_script = True


def _normalized_archive(repo_name, revision, files):
    dest = io.BytesIO()
    # Stored deterministic ZIP: enclose exact bytes, do not extract or rewrite.
    with zipfile.ZipFile(dest, "w", allowZip64=False) as out:
        for name, data in sorted(files.items()):
            i = zipfile.ZipInfo(f"{repo_name}-{revision}/" + name, (1980, 1, 1, 0, 0, 0))
            i.create_system = 3
            i.external_attr = (stat.S_IFREG | 0o644) << 16
            out.writestr(i, data)
    made = dest.getvalue()
    need(len(made) <= MAX_ZIP, "release_derived_size_budget")
    return made


def normalize_html(asset_bytes, repo, revision, expected_digest, name):
    """Bind an official standalone HTML to the existing exact-entry worker."""
    repo_name = identity(repo, revision)
    need(artifact_format(name) == "single-html", "release_html_name_invalid")
    actual = _verified_digest(asset_bytes, expected_digest, MAX_HTML)
    page = StandaloneHTML()
    try:
        need(b"\x00" not in asset_bytes, "release_html_not_standalone")
        page.feed(asset_bytes.decode("utf-8-sig"))
        page.close()
    except (ValueError, UnicodeError, AssertionError) as err:
        raise Refuse("release_html_not_standalone") from err
    need(page.document and not page.bad and page.inline_script and 1 <= page.scripts <= 20,
         "release_html_not_standalone")
    made = _normalized_archive(repo_name, revision, {"index.html": asset_bytes})
    return made, {
        "kind": "official-release-html-derived-snapshot", "repo": repo, "revision": revision,
        "sourceDigest": actual, "sourceBytes": len(asset_bytes), "derivedSha256": hashlib.sha256(made).hexdigest(),
        "derivedBytes": len(made), "sourceEntry": name, "entry": "index.html",
        "memberCount": 1, "reproducedSourceBuild": False, "hostExecutedProjectCode": False,
    }


def normalize(asset_bytes, repo, revision, expectedDigest):
    """Return (derived Snapshot ZIP, provenance). It is not a source rebuild."""
    repo_name = identity(repo, revision)
    asset_digest = _verified_digest(asset_bytes, expectedDigest, MAX_ZIP)
    files, seen, total = {}, {}, 0
    try:
        need(asset_bytes.startswith(b"PK\x03\x04"), "release_zip_unreadable")
        with zipfile.ZipFile(io.BytesIO(asset_bytes)) as archive:
            entries = archive.infolist()
            need(0 < len(entries) <= MAX_ITEMS, "release_zip_file_budget")
            for m in entries:
                name = m.orig_filename
                directory = m.is_dir()
                parts = pathparts(name, directory)
                stem = "/".join(parts)
                key = stem.casefold()
                need(key not in seen, "release_zip_duplicate_path")
                seen[key] = (stem, directory)
                mode = stat.S_IFMT(m.external_attr >> 16)
                need(not (m.flag_bits & 1) and mode in (0, stat.S_IFDIR if directory else stat.S_IFREG) and
                     not m.external_attr & 0x400 and m.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                     "release_zip_unsupported_member")
                need((not directory or m.file_size == 0) and 0 <= m.file_size <= MAX_FILE,
                     "release_zip_file_budget")
                total += m.file_size
                need(total <= MAX_EXPANDED, "release_zip_expansion_budget")
                if directory:
                    continue
                low = parts[-1].lower()
                need(low not in SOURCE_FILES and not any(low.endswith(s) for s in SOURCE_SUFFIX) and
                     not any(x.casefold() in SOURCE_DIRS for x in parts[:-1]), "release_zip_source_or_native_member")
                with archive.open(m) as f:
                    data = f.read(m.file_size + 1)
                need(len(data) == m.file_size, "release_zip_unreadable")
                files[stem] = data
        dirs = {}
        for stem, directory in seen.values():
            parts = stem.split("/")
            for i in range(1, len(parts)+(1 if directory else 0)):
                parent = "/".join(parts[:i])
                k = parent.casefold()
                need(k not in dirs or dirs[k] == parent, "release_zip_duplicate_path")
                need(k not in seen or seen[k] == (parent, True), "release_zip_path_conflict")
                dirs[k] = parent
    except Refuse:
        raise
    except (ValueError, EOFError, OSError, NotImplementedError, RuntimeError, zipfile.BadZipFile) as err:
        raise Refuse("release_zip_unreadable") from err
    roots = [n for n in files if n.endswith("/index.html") or n == "index.html"]
    need(len(roots) == 1 and roots[0].count("/") <= 2, "release_zip_entry_missing_or_ambiguous")
    name = roots[0]
    prefix = name[:-len("index.html")]
    # No unrelated second package; only a bounded index's one containing folder.
    need(all(n.startswith(prefix) for n in files), "release_zip_mixed_root")
    validate_html(files, name)
    made = _normalized_archive(repo_name, revision, {old[len(prefix):]: data for old, data in files.items()})
    return made, {
        "kind": "official-release-zip-derived-snapshot", "repo": repo, "revision": revision,
        "sourceDigest": asset_digest, "sourceBytes": len(asset_bytes), "derivedSha256": hashlib.sha256(made).hexdigest(),
        "derivedBytes": len(made), "sourceEntry": name, "entry": "index.html",
        "memberCount": len(files), "reproducedSourceBuild": False, "hostExecutedProjectCode": False,
    }
