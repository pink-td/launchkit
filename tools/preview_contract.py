"""Health receipt for a fixed synthetic browser origin, not a backend claim."""
from __future__ import annotations
from urllib.parse import quote,urlsplit
import re
from tools.archive_route import route_path

ORIGIN='https://preview.invalid'
_HEX=re.compile(r"[a-f0-9]{64}")


def _entry(p):
    return isinstance(p,str) and len(p)<=239 and route_path("/"+quote(p))==p


def health(entry, *, response_url, status, current_url, served, viewport_ready, document_checked):
    """Only the actual same-origin document response can establish readiness."""
    if not _entry(entry) or response_url!=ORIGIN+'/'+quote(entry) or type(status) is not int or status!=200:
        raise ValueError('ready_preview_document_identity_mismatch')
    u=urlsplit(current_url)
    if (u.scheme,u.netloc)!=('https','preview.invalid') or not (
       served is True and viewport_ready is True and document_checked is True):
        raise ValueError('ready_preview_workspace_not_verified')
    return {'schema':'studio/ready-preview/v1','adapter':'isolated-static-browser',
            'entry':entry,'httpStatus':200,'sameOriginDocument':True,'visibleWorkspace':True,
            'safeDocumentChecks':True,'backendVerified':False}


def selected(trial, archive_sha, *, need_action=False):
    """Bind the receipt to the attempt that produced actual business evidence."""
    if not isinstance(trial,dict) or not isinstance(archive_sha,str) or not _HEX.fullmatch(archive_sha) or trial.get('archiveSha256')!=archive_sha:
        return None
    browser=trial.get('browser') or {}
    if browser.get('sandboxRequested') is not True or browser.get('offlineRouting') is not True:
        return None
    for group in trial.get('runs', [])[:6]:
        h=group.get('previewHealth')
        if not isinstance(h,dict):continue
        if (h.get('schema')!='studio/ready-preview/v1' or h.get('adapter')!='isolated-static-browser' or
            not _entry(h.get('entry')) or h['entry']!=group.get('entry') or h.get('httpStatus')!=200 or
            h.get('backendVerified') is not False or any(h.get(k) is not True for k in
                ('sameOriginDocument','visibleWorkspace','safeDocumentChecks'))):
            continue
        if need_action and not any(a.get('stage')=='verified' and a.get('reason')=='repeatable_visible_result'
                                   for a in group.get('attempts',[])):
            continue
        return {**h,'archiveSha256':archive_sha}
    return None
