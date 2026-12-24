"""Read-only metadata for a pinned failed source when no usable media exists."""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import unicodedata
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED


_ROOT = Path(__file__).resolve().parents[1]
_ARCHIVE_CAP = 12 * 1024 * 1024
_ENTRY_CAP = 20_000
_MEMBER_CAP = 280_000
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_REV = re.compile(r"[0-9a-f]{40}")
_HASH = re.compile(r"[0-9a-f]{64}")
_DID = re.compile(r"diag-[0-9a-f]{18}")
_REASON = re.compile(r"[a-z][a-z0-9_]{2,117}")
_ARCHIVE_NAME = re.compile(r"[A-Za-z0-9_-]{1,90}\.zip")
_BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,119}")
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)
_STAGES = frozenset({"download", "research", "build", "startup", "action", "result", "capture", "director",
                     "edit", "screening", "delivery", "release", "input", "qualification"})
_PREVIEW_STAGES = frozenset({"action", "result", "capture", "director", "edit", "screening", "delivery", "qualification"})
_WITH_MEDIA = frozenset({"candidate", "material", "licensed_still", "documentary_candidate", "partial_action_stills", "staged"})
_MEDIA_FIELDS = ("nativeCandidate", "stagedCandidate", "authorCandidate", "fixtureCandidate", "editorialCandidate",
                 "documentaryCandidate", "materialCandidate", "filmSha256", "posterSha256")
_DOCUMENTATION = ("readme.md", "readme.rst", "readme", "readme.txt", "readme.adoc", "readme.markdown", "docs/readme.md",
                  "docs/index.md", "docs/getting-started.md", "docs/installation.md", "docs/usage.md",
                  "documentation/readme.md", "documentation/index.md", "doc/readme.md")
_LICENSES = ("license", "license.md", "license.txt", "licence", "licence.md", "copying", "copying.md",
             "licensing.md", "content-license.md")
_BUILD_FILE = ("dockerfile", "compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml",
               "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
               "pyproject.toml", "requirements.txt", "poetry.lock", "uv.lock",
               "cargo.toml", "cargo.lock", "go.mod", "go.sum", "gemfile", "composer.json",
               "pom.xml", "build.gradle", "makefile", "cmakelists.txt")
_LAYOUT = ("", "app/", "client/", "web/", "frontend/", "backend/", "server/")
_BUILD = tuple(folder + name for folder in _LAYOUT for name in _BUILD_FILE)
_PAGES = ("index.html", "index.htm", "app/index.html", "web/index.html", "client/index.html",
          "frontend/index.html", "public/index.html", "dist/index.html", "build/index.html",
          "docs/index.html", "examples/index.html", "demo/index.html")


class _Invalid(ValueError):
    pass


def _matches(regex, value):
    return isinstance(value, str) and bool(regex.fullmatch(value))


def _source(doc):
    if (not isinstance(doc, dict) or doc.get("schema") != "studio/public-github-diagnosis/v1" or
            doc.get("sourceClass") != "public-github" or doc.get("status") not in ("failed", "partial") or
            doc.get("filmPass") is not False or any(doc.get(k) for k in _MEDIA_FIELDS) or
            doc.get("commercialApproved") or doc.get("releaseApproved") or
            doc.get("recoveryMode") == "author-browser-release" or doc.get("authorRelease")):
        return None
    recovery = doc.get("automaticRecovery")
    if isinstance(recovery, dict):
        for k in ("authorPreview", "partialAction", "editorial"):
            item = recovery.get(k)
            if isinstance(item, dict) and (item.get("status") in _WITH_MEDIA or
                    any(item.get(field) for field in ("filmSha256", "posterSha256", "nativeCandidate"))):
                return None
    repo, revision, did = (doc.get(k) for k in ("repo", "revision", "id"))
    if (not _matches(_REPO, repo) or repo.endswith((".", ".git")) or ".." in repo or
            not _matches(_REV, revision) or not _matches(_DID, did) or
            not isinstance(doc.get("stage"), str) or doc["stage"] not in _STAGES or
            not _matches(_REASON, doc.get("reason"))):
        return None
    if doc.get("officialSource") != f"https://codeload.github.com/{repo}/zip/{revision}":
        return None
    return repo, revision, did


def _branch(doc):
    value = doc.get("sourceBranch")
    if (not _matches(_BRANCH, value) or ".." in value or value.endswith((".", "/")) or
            any(not item or item in (".", "..") or item.startswith(".") or item.endswith(".lock")
                for item in value.split("/"))):
        return None
    return value


def _reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _open_local(path, expected_name):
    path = Path(path)
    if not path.is_absolute():
        path = _ROOT / path
    if (".." in path.parts or not path.is_relative_to(_ROOT) or
            path.name != expected_name or not _matches(_ARCHIVE_NAME, path.name)):
        raise _Invalid("outside_source_cache")
    node = _ROOT
    for part in path.relative_to(_ROOT).parts:
        node = node / part
        info = node.lstat()
        if _reparse(info):
            raise _Invalid("archive_link")
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _ARCHIVE_CAP:
        raise _Invalid("archive_size")
    return path.open("rb")


def _valid_member(name):
    if (not isinstance(name, str) or not 0 < len(name) <= 1000 or
        unicodedata.normalize("NFC", name) != name or not 1 <= len(name.split("/")) <= 40):
        return False
    return all(part and part != "." and part != ".." and part.casefold() != ".git" and
               not _RESERVED.match(part) and not part.endswith((" ", ".")) and
               not any(c in '\\:<>"|?*' or unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in part)
               for part in name.split("/"))


def _index(zip_, repo, revision):
    rows = zip_.infolist()
    if not 0 < len(rows) <= _ENTRY_CAP:
        raise _Invalid("archive_members")
    prefix = repo.split("/", 1)[1] + "-" + revision
    names = {}
    files = {}
    root_seen = False
    archive_directory = None
    for row in rows:
        directory, slash, member = row.orig_filename.partition("/")
        if (slash != "/" or directory.casefold() != prefix.casefold() or
                (archive_directory is not None and directory != archive_directory)):
            raise _Invalid("archive_root")
        archive_directory = directory
        if not member and row.is_dir():
            if root_seen:
                raise _Invalid("duplicate_root")
            root_seen = True
            continue
        path = member[:-1] if row.is_dir() else member
        key = path.casefold()
        if not _valid_member(path) or key in names:
            raise _Invalid("ambiguous_archive_path")
        names[key] = row.is_dir()
        mode = stat.S_IFMT(row.external_attr >> 16)
        if row.is_dir():
            if mode not in (0, stat.S_IFDIR):
                raise _Invalid("linked_archive_member")
            continue
        if (mode not in (0, stat.S_IFREG) or row.flag_bits & 1 or
                row.compress_type not in (ZIP_DEFLATED, ZIP_STORED) or
                (row.create_system == 0 and row.external_attr & 0x400)):
            raise _Invalid("unsupported_archive_member")
        files[key] = (path, row)
    # A regular file cannot simultaneously be an ancestor of another member.
    for key in names:
        parent = key.rpartition("/")[0]
        while parent:
            if parent in names and not names[parent]:
                raise _Invalid("ambiguous_archive_hierarchy")
            parent = parent.rpartition("/")[0]
    return files


def _selected(zip_, files, repo, revision):
    output = []
    for kind, order, limit in (
        ("documentation", _DOCUMENTATION, 3),
        ("build-declaration", _BUILD, 4),
        ("page-candidate", _PAGES, 3),
        ("license", _LICENSES, 2),
    ):
        count = 0
        for name in order:
            if name not in files:
                continue
            member, info = files[name]
            if (not 0 < info.file_size <= _MEMBER_CAP or
                    info.file_size > 300 * max(1, info.compress_size)):
                continue
            # These selected canonical names are metadata only. Read only the
            # few bounded member streams to check CRC/length and hash exact bytes.
            with zip_.open(info, "r") as source:
                raw = source.read(info.file_size + 1)
            if len(raw) != info.file_size:
                raise _Invalid("archive_member_size")
            output.append({
                "kind": kind, "member": member, "sha256": sha256(raw).hexdigest(),
                "url": f"https://github.com/{repo}/blob/{revision}/" + quote(member, safe="/"),
            })
            count += 1
            if count == limit:
                break
    return output


def _observed(doc, files, digest):
    open_ = doc.get("observedPreviews")
    if (doc["stage"] not in _PREVIEW_STAGES or not _matches(_HASH, doc.get("receiptSha256")) or
            not isinstance(open_, dict) or open_.get("schema") != "studio/observed-preview/v1" or
            open_.get("backendVerified") is not False or open_.get("archiveSha256") != digest):
        return False
    rows = open_.get("entries")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 6:
        return False
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            return False
        p = row.get("entry")
        if not _valid_member(p) or p.casefold() in seen or p.casefold() not in files:
            return False
        seen.add(p.casefold())
        if files[p.casefold()][0] != p or not p.lower().endswith((".html", ".htm")):
            return False
        for key, cap in (("visibleNodes", 5000), ("eligiblePlans", 200)):
            value = row.get(key)
            if value is not None and (type(value) is not int or not 0 <= value <= cap):
                return False
    return True


def _verified(doc, path, repo, revision, digest):
    name = doc.get("archiveName") or digest + ".zip"
    with _open_local(path, name) as source:
        prior = os.fstat(source.fileno())
        if not 0 < prior.st_size <= _ARCHIVE_CAP or _reparse(prior):
            raise _Invalid("archive_size")
        if "archiveBytes" in doc and (type(doc["archiveBytes"]) is not int or doc["archiveBytes"] != prior.st_size):
            raise _Invalid("archive_size")
        actual = sha256()
        size = 0
        for part in iter(lambda: source.read(65536), b""):
            size += len(part)
            if size > _ARCHIVE_CAP:
                raise _Invalid("archive_size")
            actual.update(part)
        if size != prior.st_size or actual.hexdigest() != digest:
            raise _Invalid("archive_hash")
        source.seek(0)
        with ZipFile(source) as zip_:
            files = _index(zip_, repo, revision)
            output = _selected(zip_, files, repo, revision)
            preview = _observed(doc, files, digest)
        final = os.fstat(source.fileno())
        if (prior.st_mtime_ns, prior.st_size, prior.st_ino, prior.st_dev) != (
                final.st_mtime_ns, final.st_size, final.st_ino, final.st_dev):
            raise _Invalid("archive_changed")
    return output, preview


def build(doc, archive=None) -> dict | None:
    """Project only public source evidence. Do not start jobs or infer results."""
    identity = _source(doc)
    if identity is None:
        return None
    repo, revision, did = identity
    result = {
        "schema": "studio/source-recovery-brief/v1", "diagnosis": did, "repo": repo, "revision": revision,
        "sourceUrl": f"https://github.com/{repo}/tree/{revision}", "sourceBranch": _branch(doc),
        "archiveCoverage": "archive-unverified", "archiveSha256": None, "stage": doc["stage"], "reason": doc["reason"],
        "sources": [], "previewOpened": False, "nativeResultVerified": False, "filmPass": False,
        "releaseApproved": False,
    }
    digest = doc.get("archiveSha256")
    if archive is None and digest is None and doc["stage"] == "download" and doc["status"] == "failed":
        result["archiveCoverage"] = "pinned-source-only"
    elif archive is not None and _matches(_HASH, digest):
        try:
            sources, observed = _verified(doc, archive, repo, revision, digest)
        except (ValueError, OSError, BadZipFile, TypeError, RuntimeError, EOFError):
            return result
        result.update(archiveCoverage="verified-archive", archiveSha256=digest, sources=sources, previewOpened=observed)
    return result
