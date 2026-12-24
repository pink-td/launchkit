"""Bind a Ready Preview to one exact archive document and its verified takes."""
from __future__ import annotations

import re
from urllib.parse import quote

from tools.archive_route import route_path

ORIGIN = "https://preview.invalid"
LEGACY = "studio/ready-preview/v1"
CONTRACT = "studio/ready-preview/v2"
REPLAY_CONTRACT = "studio/ready-preview-replays/v1"
_HEX = re.compile(r"[a-f0-9]{64}")
_ROLES = ("negative", "positive", "replay")


def _entry(p):
    return isinstance(p, str) and len(p) <= 239 and route_path("/" + quote(p)) == p


def same_document(entry, current_url):
    """Only the canonical archive path, optionally with a same-document hash."""
    if not _entry(entry) or not isinstance(current_url, str) or len(current_url) > 3072:
        return False
    canonical = ORIGIN + "/" + quote(entry)
    return current_url == canonical or (
        current_url.startswith(canonical + "#") and
        not any(ord(x) < 32 or ord(x) == 127 for x in current_url)
    )


def _stamp(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{24}", value) is not None


def health(entry, *, response_url, status, current_url, served, viewport_ready, document_checked,
           document_stamp=None):
    """Only an exact same-route 200, with workspace/document checks, is ready."""
    if (not _entry(entry) or response_url != ORIGIN + "/" + quote(entry) or
        type(status) is not int or status != 200):
        raise ValueError("ready_preview_document_identity_mismatch")
    if not same_document(entry, current_url):
        raise ValueError("ready_preview_current_document_mismatch")
    if not (served is True and viewport_ready is True and document_checked is True):
        raise ValueError("ready_preview_workspace_not_verified")
    if document_stamp is not None and not _stamp(document_stamp):
        raise ValueError("ready_preview_invalid_document_stamp")
    out = {"schema": CONTRACT if document_stamp is not None else LEGACY,
           "adapter": "isolated-static-browser", "entry": entry, "httpStatus": 200,
           "sameOriginDocument": True, "visibleWorkspace": True, "safeDocumentChecks": True,
           "backendVerified": False}
    if document_stamp is not None:
        out.update(exactArchiveDocument=True, documentStamp=document_stamp)
    return out


def _valid_health(h, entry, version):
    return (
        isinstance(h, dict) and h.get("schema") == version and _entry(entry) and h.get("entry") == entry
        and h.get("adapter") == "isolated-static-browser" and type(h.get("httpStatus")) is int
        and h.get("httpStatus") == 200 and h.get("backendVerified") is False
        and all(h.get(k) is True for k in ("sameOriginDocument", "visibleWorkspace", "safeDocumentChecks"))
        and (version == LEGACY or (h.get("exactArchiveDocument") is True and _stamp(h.get("documentStamp"))))
    )


def bind_replays(entry, n, a, b):
    """Require exact entry at start and final inspection in three distinct documents."""
    stamps = []
    for run in (n, a, b):
        if not isinstance(run, dict):
            return None
        start, end = run.get("previewHealth"), run.get("previewSettled")
        if not all(_valid_health(x, entry, CONTRACT) for x in (start, end)):
            return None
        if start["documentStamp"] != end["documentStamp"]:
            return None
        stamps.append(start["documentStamp"])
    if len(set(stamps)) != len(_ROLES):
        return None
    return {"schema": REPLAY_CONTRACT, "entry": entry, "allFinalDocumentsChecked": True,
            "documentStamps": dict(zip(_ROLES, stamps))}


def _valid_binding(binding, entry):
    if (not isinstance(binding, dict) or binding.get("schema") != REPLAY_CONTRACT or
        binding.get("entry") != entry or binding.get("allFinalDocumentsChecked") is not True):
        return False
    stamps = binding.get("documentStamps")
    return (isinstance(stamps, dict) and set(stamps) == set(_ROLES)
            and all(_stamp(x) for x in stamps.values()) and len(set(stamps.values())) == 3)


def _verified(group):
    items = group.get("attempts", [])
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        return None
    ids = [r.get("take") for r in items if r.get("stage") == "verified" and
           r.get("reason") == "repeatable_visible_result"]
    return ids if _take_ids(ids) else [] if not ids else None


def _take_ids(ids):
    return (isinstance(ids, list) and 1 <= len(ids) <= 2
            and all(type(i) is int and 0 <= i < 2 for i in ids) and len(set(ids)) == len(ids))


def observed_previews(trial, archive_sha):
    """Describe pages actually opened; this cannot promote a page to a capture."""
    if (not isinstance(trial,dict) or trial.get("previewContract")!=CONTRACT
        or not isinstance(archive_sha,str) or not _HEX.fullmatch(archive_sha)
        or trial.get("archiveSha256")!=archive_sha):
        return None
    browser=trial.get("browser")
    groups=trial.get("runs")
    if (not isinstance(browser,dict) or browser.get("sandboxRequested") is not True
        or browser.get("offlineRouting") is not True or not isinstance(groups,list)
        or not 1<=len(groups)<=6 or not all(isinstance(g,dict) for g in groups)):
        return None
    rows=[]
    seen=set()
    for g in groups:
        entry=g.get("entry")
        if not _valid_health(g.get("previewHealth"),entry,CONTRACT):
            continue
        if entry in seen:
            return None
        seen.add(entry)
        nodes=g.get("visibleNodes")
        plans=g.get("eligiblePlans")
        rows.append(dict(entry=entry,visibleNodes=nodes if type(nodes) is int and 0<=nodes<=5000 else None,
                         eligiblePlans=plans if type(plans) is int and 0<=plans<=200 else None))
    return dict(schema="studio/observed-preview/v1",archiveSha256=archive_sha,
                backendVerified=False,entries=rows) if rows else None


def selected(trial, archive_sha, *, need_action=False):
    """Read legacy unambiguous receipts; require a v2 winner for new receipts."""
    if (not isinstance(trial, dict) or not isinstance(archive_sha, str) or not _HEX.fullmatch(archive_sha)
        or trial.get("archiveSha256") != archive_sha):
        return None
    browser = trial.get("browser")
    groups = trial.get("runs")
    if (not isinstance(browser, dict) or browser.get("sandboxRequested") is not True or
        browser.get("offlineRouting") is not True or not isinstance(groups, list) or
        not 1 <= len(groups) <= 6 or not all(isinstance(g, dict) for g in groups)):
        return None
    verified = [_verified(g) for g in groups]
    if any(x is None for x in verified):
        return None
    successful = [(g,v) for g,v in zip(groups,verified) if v]
    marker = trial.get("previewContract")
    if marker is None and "previewContract" not in trial:
        if "chosenEvidence" in trial:
            return None
        eligible = [g for g in groups if _valid_health(g.get("previewHealth"), g.get("entry"), LEGACY)]
        # Old already-recorded clips may have a single verified scope, even if
        # they scouted other entries. Do not retrofit a winner from an ambiguity.
        if need_action:
            if len(successful)!=1 or not any(successful[0][0] is g for g in eligible):
                return None
            scope=successful[0][0]
        elif len(eligible)==1:
            scope=eligible[0]
        else:
            return None
    elif marker==CONTRACT:
        chosen=trial.get("chosenEvidence")
        if not isinstance(chosen,dict) or trial.get("status")!="verified":
            return None
        entry,ids=chosen.get("entry"),chosen.get("takeIds")
        if not _entry(entry) or not _take_ids(ids):
            return None
        if trial.get("selectedEntry") is not None and trial["selectedEntry"]!=entry:
            return None
        entry_groups=[g for g in groups if g.get("entry")==entry]
        if len(entry_groups)!=1 or len(successful)!=1:
            return None
        scope=entry_groups[0]
        if successful[0][0] is not scope or set(successful[0][1])!=set(ids):
            return None
        if not _valid_health(scope.get("previewHealth"),entry,CONTRACT):
            return None
        evidence=trial.get("evidence")
        if not isinstance(evidence,list) or len(evidence)!=len(ids) or not all(
            isinstance(e,dict) and type(e.get("id")) is int and e.get("entry")==entry and
            _valid_binding(e.get("previewReplay"),entry) for e in evidence
        ) or {e["id"] for e in evidence}!=set(ids):
            return None
    else:
        return None
    return {**scope["previewHealth"],"archiveSha256":archive_sha}
