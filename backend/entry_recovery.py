"""Choose only another static-ready entry from an already pinned public snapshot."""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit
import zipfile

from backend import evidence_reel as evidence
from backend.core import DATA
from tools import job_storage

ID=re.compile(r"diag-[0-9a-f]{18}")
HEX=re.compile(r"[0-9a-f]{16}")
REV=re.compile(r"[0-9a-f]{40}")
DIGEST=re.compile(r"[0-9a-f]{64}")
REPO=re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
MAX_ZIP=12*1024**2
MAX_PAGES=8
MAX_OPTIONS=4

class Unavailable(ValueError):
    pass


def _matches(pattern,value):
    return isinstance(value,str) and bool(pattern.fullmatch(value))


class _HTML(HTMLParser):
    """Reject features that require origins outside the fixed browser profile."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rejected=False

    def handle_starttag(self,tag,attrs):
        row=dict(attrs)
        if tag in ("base","iframe","object","embed","frame"):
            self.rejected=True
        if tag=="meta" and (row.get("http-equiv") or "").lower()=="refresh":
            self.rejected=True
        if tag=="script" and (row.get("type") or "").strip().lower()=="importmap":
            self.rejected=True
        if tag=="link" and set((row.get("rel") or "").lower().split())&{"stylesheet","modulepreload"}:
            try:
                u=urlsplit(row.get("href") or "")
                if not u.path or u.scheme or u.netloc or u.path.startswith("//"):
                    self.rejected=True
            except ValueError:
                self.rejected=True


def _source(did):
    if not _matches(ID,did):
        raise Unavailable("invalid_job_id")
    doc=evidence.read(evidence.secure(DATA,"diagnoses",did+".json"),275000)
    if not isinstance(doc,dict) or doc.get("id")!=did or doc.get("status") not in ("failed","partial") or doc.get("sourceClass")!="public-github":
        raise Unavailable("no_failed_pinned_public_job")
    repo,rev,sha=(doc.get(k) for k in ("repo","revision","archiveSha256"))
    if not (_matches(REPO,repo) and ".." not in repo and _matches(REV,rev) and _matches(DIGEST,sha)
            and doc.get("officialSource")=="https://codeload.github.com/"+repo+"/zip/"+rev):
        raise Unavailable("invalid_pinned_source_identity")
    name=doc.get("archiveName") or sha+".zip"
    archive=job_storage.archive_path(name)
    if not job_storage.allowed_archive(archive) or not 0<archive.stat().st_size<=MAX_ZIP:
        raise Unavailable("same_pinned_archive_unavailable")
    primary=doc.get("selectedEntry")
    try:
        trial_path=evidence.secure(job_storage.job_dir(did),"trial.json")
        if trial_path.is_file():
            trial=evidence.read(trial_path,1_000_000)
            if (trial.get("runId")!=did or trial.get("repo")!=repo or trial.get("revision")!=rev or trial.get("archiveSha256")!=sha
                or doc.get("receiptSha256") and evidence.sha(trial_path)!=doc["receiptSha256"]):
                raise Unavailable("old_browser_record_does_not_bind_same_snapshot")
            if not primary and trial.get("runs"):
                primary=trial["runs"][0].get("entry")
    except (IndexError,AttributeError,TypeError):
        raise Unavailable("invalid_old_browser_record") from None
    return doc,archive,primary


def _key(did,sha,path):
    return hashlib.sha256(("entry-option/v1\0"+did+"\0"+sha+"\0"+path).encode("utf8")).hexdigest()[:16]


def _preflight(snapshot,path):
    if not isinstance(path,str) or len(path)>155 or PurePosixPath(path).suffix!=".html":
        return False
    if path not in snapshot.files or snapshot.files[path].file_size>256*1024:
        return False
    h=_HTML()
    try:
        h.feed(snapshot.read(path).decode("utf-8-sig"));h.close()
        if h.rejected:return False
        return not snapshot.references(path)
    except (ValueError,UnicodeError,zipfile.BadZipFile,OSError,AttributeError):
        return False


def evaluate(did,chosen=None):
    """Return prior plus safe display entries, never a host path or raw user scope."""
    from tools import offline_trial as gate
    if chosen is not None and not _matches(HEX,chosen):
        raise Unavailable("invalid_entry_option")
    doc,archive,primary=_source(did)
    repo,rev,sha=(doc[k] for k in ("repo","revision","archiveSha256"))
    with archive.open("rb") as buf:
        if hashlib.file_digest(buf,"sha256").hexdigest()!=sha:
            raise Unavailable("fixed_snapshot_hash_mismatch")
        buf.seek(0)
        try:snap=gate.Snapshot(buf,repo,rev)
        except (gate.Rejection,zipfile.BadZipFile,ValueError,OSError):raise Unavailable("fixed_snapshot_cannot_be_checked") from None
        try:
            paths=snap.entries(limit=MAX_PAGES,manual=True)
            # If the runner never actually opened a document, leave its first
            # automatic choice to the ordinary resume path.
            original=primary or (paths[0] if paths else None)
            items=[]
            for path in paths:
                if path==original:continue
                identifier=_key(did,sha,path)
                if chosen is not None and chosen!=identifier:continue
                if not _preflight(snap,path):continue
                items.append({"id":identifier,"entry":path,"staticStatus":"offline-static-preflight","entrySource":snap.entry_record(path)["kind"]})
                if chosen is not None or len(items)>=MAX_OPTIONS:break
        finally:
            snap.z.close()
    if chosen is not None and not items:
        raise Unavailable("entry_option_no_longer_verified")
    return doc,items
