"""Bounded, read-only acquisition of an exact official GitHub source archive.

The host imposes a process deadline. This worker never restores a partial
stream, follows redirects, executes archive content, or publishes a cache file.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import sys
import time
from urllib import error, request
import zipfile

from backend.github_reference import OWNER,REPO,valid_repo_name

MAX_ZIP = 12 * 1024 * 1024
TOTAL_SECONDS = 42
BACKOFF = .65
CHUNK = 65536
URL = re.compile(rf"https://codeload\.github\.com/({OWNER.pattern})/({REPO.pattern})/zip/([0-9a-f]{{40}})\Z")
PART = re.compile(r"incoming-[0-9a-f]{24}\.part\Z")


class Refused(ValueError):
    pass


class Transient(OSError):
    pass


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise Refused("redirect_refused")


def exact_url(url):
    match = URL.fullmatch(url) if isinstance(url, str) else None
    if not match or not valid_repo_name(match[2]):
        raise Refused("unexpected_download_host_or_revision")
    return match[2], match[3]


def open_snapshot(url, timeout):
    exact_url(url)
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    req = request.Request(url, headers={
        "User-Agent": "StudioDot-ReadOnlySnapshot/1.0",
        "Accept": "application/zip",
        "Accept-Encoding": "identity",
    })
    return opener.open(req, timeout=timeout)


def _budget(deadline, clock):
    remaining = deadline - clock()
    if remaining <= 0:
        raise Refused("snapshot_download_timed_out")
    return remaining


def _own_remove(part, ident):
    if ident is None:
        return
    try:
        st = part.stat(follow_symlinks=False)
    except FileNotFoundError:
        return
    if part.resolve() != part or not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != ident:
        raise Refused("snapshot_partial_path_identity_changed")
    part.unlink()


def _network_reason(exc):
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "official_snapshot_connection_timed_out"
    if isinstance(exc, http.client.IncompleteRead):
        return "snapshot_body_truncated"
    if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, http.client.RemoteDisconnected)):
        return "official_snapshot_connection_interrupted"
    if isinstance(exc, socket.gaierror) and exc.errno == getattr(socket, "EAI_AGAIN", object()):
        return "official_snapshot_dns_temporarily_unavailable"
    return None


def _validate_zip(part, root):
    with part.open('rb') as f:
        if f.read(4) != b"PK\x03\x04":
            raise Refused("not_a_zip_archive")
    try:
        with zipfile.ZipFile(part) as z:
            names = z.infolist()
            if not 1 <= len(names) <= 20_000 or not any(not n.is_dir() for n in names):
                raise Refused("snapshot_zip_entry_budget_or_empty")
            if any('/' not in n.orig_filename or n.orig_filename.partition('/')[0].casefold() != root for n in names):
                raise Refused("snapshot_archive_root_not_revision_bound")
    except zipfile.BadZipFile:
        raise Refused("snapshot_zip_directory_invalid") from None


def acquire(url, part, *, open_response=open_snapshot, reserve=lambda _: None,
            clock=time.monotonic, sleep=time.sleep, total_seconds=TOTAL_SECONDS):
    """Fetch from byte zero on each attempt; only a complete bounded object survives."""
    outcomes = []
    attempted = 0
    result = lambda why: dict(ok=False, outcomes=outcomes, attemptCount=attempted, reason=why)
    try:
        repo, sha = exact_url(url)
        part = Path(part).absolute()
        if not part.parent.is_dir() or part.parent.resolve() != part.parent or part.exists() or part.is_symlink():
            raise Refused("snapshot_partial_path_not_new")
        deadline = clock() + min(TOTAL_SECONDS, max(0., float(total_seconds)))
    except (OSError, ValueError, TypeError) as exc:
        return result(str(exc) if isinstance(exc, Refused) else "snapshot_acquisition_input_invalid")
    root = (repo + "-" + sha).casefold()
    for i in range(2):
        ident = None
        keep = False
        retry = None
        try:
            if i:
                if _budget(deadline, clock) <= BACKOFF + .1:
                    raise Refused("snapshot_download_timed_out")
                sleep(BACKOFF)
            remain = _budget(deadline, clock)
            attempted += 1
            with open_response(url, min(12., remain)) as f:
                _budget(deadline, clock)
                if f.geturl() != url:
                    raise Refused("redirect_refused")
                status = f.getcode()
                if status in (500, 502, 503, 504):
                    raise Transient("official_snapshot_server_temporarily_unavailable")
                if status != 200:
                    raise Refused(_http_reason(status))
                enc = (f.headers.get("Content-Encoding") or "identity").strip().lower()
                if enc != "identity":
                    raise Refused("snapshot_unexpected_transfer_encoding")
                header = f.headers.get("Content-Length")
                if header is not None and (not re.fullmatch(r"[0-9]{1,9}", header) or not 0 < int(header) <= MAX_ZIP):
                    raise Refused("archive_exceeds_12_mib_budget")
                declared = int(header) if header is not None else None
                reserve(declared or CHUNK)
                digest = hashlib.sha256()
                size = 0
                with part.open("xb") as out:
                    fs = os.fstat(out.fileno())
                    ident = fs.st_dev, fs.st_ino
                    while True:
                        _budget(deadline, clock)
                        block = f.read1(CHUNK)
                        _budget(deadline, clock)
                        if not isinstance(block, bytes) or len(block) > CHUNK:
                            raise Refused("snapshot_unexpected_transfer_bytes")
                        if not block:
                            break
                        size += len(block)
                        if size > MAX_ZIP or (declared is not None and size > declared):
                            raise Refused("archive_exceeds_12_mib_budget")
                        if size % 1048576 < CHUNK:
                            reserve(len(block))
                        digest.update(block)
                        out.write(block)
                    if declared is not None and size != declared:
                        raise Transient("snapshot_body_truncated")
            _budget(deadline, clock)
            _validate_zip(part, root)
            _budget(deadline, clock)
            keep = True
            outcomes.append("verified_complete_snapshot")
            return dict(ok=True, outcomes=outcomes, attemptCount=attempted, digest=digest.hexdigest(), byteCount=size)
        except Refused as exc:
            outcomes.append(str(exc))
            return result(str(exc))
        except Transient as exc:
            retry = str(exc)
        except error.HTTPError as exc:
            exc.close()
            if exc.code in (500, 502, 503, 504):
                retry = "official_snapshot_server_temporarily_unavailable"
            else:
                why = _http_reason(exc.code)
                outcomes.append(why)
                return result(why)
        except (error.URLError, OSError, http.client.HTTPException) as exc:
            retry = _network_reason(exc.reason if isinstance(exc, error.URLError) else exc)
            if not retry:
                why = "official_snapshot_connection_failed"
                outcomes.append(why)
                return result(why)
        finally:
            if not keep:
                _own_remove(part, ident)
        outcomes.append(retry)
        if i:
            return result("snapshot_transient_retry_exhausted")
    return result("snapshot_transfer_worker_fault")


def _http_reason(status):
    if status == 404:
        return "public_repository_not_found_or_private"
    if status in (403, 429):
        return "github_rate_or_permission_limit"
    if type(status) is int and 100 <= status <= 599:
        return "github_http_" + str(status)
    return "snapshot_invalid_http_status"


def main():
    try:
        url, name = sys.argv[1:]
        if not PART.fullmatch(name):
            raise Refused("snapshot_partial_path_not_new")
        from tools.job_storage import archive_dir, archive_path
        from tools.media_workspace import enough_for, media_headroom
        folder = archive_dir(new=True)
        p = archive_path(name, new=True)
        if p.parent != folder or not folder.is_dir():
            raise Refused("snapshot_partial_path_not_new")
        def reserve(size):
            try:
                enough_for(folder, media_headroom() + size)
            except (OSError, ValueError):
                raise Refused("disk_reserve_for_snapshot_and_browser") from None
        report = acquire(url, p, reserve=reserve, total_seconds=TOTAL_SECONDS-.35)
    except (OSError, ValueError, TypeError, AttributeError):
        report = dict(ok=False, outcomes=[], attemptCount=0, reason="snapshot_transfer_worker_fault")
    print(json.dumps(report, separators=(',', ':')))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
