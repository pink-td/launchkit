"""A replay-verified, single-session native application narrative (offline only).

Consumes one immutable offline_trial receipt and the same pinned ZIP. Cold replays
are witnesses, never edited into the primary take; only the final uninterrupted
browser session can contribute film frames. No snapshots are downloaded here.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import quote, unquote, urlsplit
import zipfile

# Trusted neighboring implementation: share its immutable ZIP, no-network policy,
# sensitive-surface rules, control taxonomy and replay proof; no dynamic import from ZIP.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline_trial as gate
from tools import native_empty_palette as empty_palette, native_fragment_palette as fragment_palette
from tools import native_gradient_position_action as gradient_position
from tools import native_empty_markdown as empty_markdown
from tools import native_task_lanes as task_lanes
from tools import native_fixed_lane_task as fixed_task
from tools import native_categorized_note as categorized_note
from tools import native_body_only_note as body_note
from tools import native_paired_table_compare as paired_table,native_saved_document as saved_document,native_note_collection as note_collection,native_calculation_history as calculation_history,native_note_sidebar as note_sidebar

ROOT, HOLDOUTS = gate.ROOT, gate.HOLDOUTS
# offline_trial registers both trusted checkout and tools paths during import.
# Under -ISB never pop a path by index; keep the checkout available to native proof helpers.
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
W, H = gate.W, gate.H
SCHEMA = "launchkit.narrative_capture/v1"
BROWSER_ARGS = (
    "--disable-background-networking", "--disable-sync", "--disable-extensions",
    "--disable-component-update", "--disable-domain-reliability", "--dns-prefetch-disable",
    "--no-first-run", "--host-resolver-rules=MAP * ~NOTFOUND",
    "--proxy-server=http://preview-deny.invalid:9", "--proxy-bypass-list=<-loopback>",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
)

class Stop(Exception):
    def __init__(self, stage, reason):
        self.stage, self.reason = stage, reason
        super().__init__(reason)


def hash_path(p):
    with p.open("rb") as f:
        return gate.digest(f)


def read_json(p, max_bytes=1_200_000):
    if not gate.job_storage.allowed_media(p) or not p.is_file() or p.stat().st_size > max_bytes:
        raise Stop("input", "unsafe_or_missing_source_receipt")
    try:
        return json.loads(p.read_text("utf-8"))
    except (UnicodeError, ValueError):
        raise Stop("input", "malformed_source_receipt") from None


def bind(did, stream):
    root = gate.job_storage.job_dir(did)
    receipt_path = root / "trial.json"
    receipt = read_json(receipt_path)
    rows = read_json(root / "takes.json")
    runner = hash_path(Path(gate.__file__))
    digest = gate.digest(stream)
    if not isinstance(receipt, dict) or not isinstance(rows, list):
        raise Stop("input", "malformed_source_receipt")
    if (receipt.get("schema") != gate.SCHEMA or receipt.get("runId") != did or
            receipt.get("status") != "verified" or receipt.get("filmPass") is not False or
            receipt.get("archiveSha256") != digest or receipt.get("runnerSha256") != runner):
        raise Stop("input", "source_trial_identity_mismatch")
    repo, rev = receipt.get("repo", ""), receipt.get("revision", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}/[A-Za-z0-9_.-]{1,100}", repo) or ".." in repo or not re.fullmatch("[a-f0-9]{40}", rev):
        raise Stop("input", "invalid_pinned_identity")
    # Bind to the precise verified worker winner before considering any seed.
    from tools.preview_contract import selected as select_preview
    preview = select_preview(receipt,digest,need_action=True)
    if not preview:
        raise Stop("input","source_preview_evidence_is_not_bound_to_entry")
    chosen_ids = (receipt.get("chosenEvidence") or {}).get("takeIds")
    # Link seed to an actually verified run, not a freely edited action list.
    from tools.seed_fallback import BoundSeed
    seeds=[]
    receipt_sha=hash_path(receipt_path)
    evidence = receipt.get("evidence") or []
    for group in receipt.get("runs", []):
        if group.get("entry")!=preview["entry"]:
            continue
        for attempt in group.get("attempts", []):
            if attempt.get("stage") != "verified":
                continue
            number = attempt.get("take")
            if type(number) is not int or not 0 <= number < len(evidence) or not 0 <= number < len(rows):
                continue
            if chosen_ids is not None and number not in chosen_ids:
                continue
            row, proof = rows[number], evidence[number]
            name = "take%02d.clip" % number
            clip = root / name
            if (not gate.inside(clip, root) or not gate.job_storage.allowed_media(clip) or not clip.is_file() or clip.stat().st_size > 30_000_000 or
                    row.get("id") != number or row.get("file") != name or proof.get("file") != name or
                    row.get("hash") != proof.get("sha256") or hash_path(clip) != row.get("hash") or
                    row.get("steps") != attempt.get("steps") or
                    not group.get("entry") or not gate.path_ok(group["entry"])):
                continue
            key = (group["entry"], proof.get("matched"), row["steps"],proof.get("surface"))
            if not isinstance(key[1], list) or not key[1] or not 0 < len(key[2]) <= 6:
                continue
            if len(seeds)>=2 or seeds and (key[0]!=seeds[0].entry or any(x.take_id==number or x.clip_sha256==row["hash"] for x in seeds)):
                continue
            seeds.append(BoundSeed(number,key[0],row["hash"],receipt_sha,digest,key[1:]))
    if not seeds:
        raise Stop("input", "no_valid_verified_seed_take")
    stream.seek(0)
    snap = gate.Snapshot(stream, repo, rev)
    try:
        snap.bind_public_subset(getattr(stream,"name",None),did,rev,digest)
        if snap.compact_scope!=receipt.get("browserSubset"):
            raise Stop("input","source_browser_subset_witness_mismatch")
    except (Stop,gate.Rejection):
        snap.z.close()
        raise
    entry = seeds[0].entry
    override=receipt.get("selectedEntry")
    if override and override!=entry or entry not in snap.entries(limit=8 if override else 3,manual=bool(override)):
        snap.z.close()
        raise Stop("build", "seed_entry_not_available_offline")
    from tools.vue2_static_precompile import PENDING as VUE_PENDING
    issue=snap.references(entry)
    if snap.compact_scope and (entry!="index.html" or issue or snap.generated.get(entry) or snap.virtual.get(entry)):
        snap.z.close()
        raise Stop("build","compact_original_committed_page_no_longer_available")
    trial_groups=[g for g in receipt.get("runs",[]) if g.get("entry")==entry]
    trial_build=trial_groups[0].get("staticBuild") if len(trial_groups)==1 else None
    trial_vue=trial_build.get("vue2StaticProjection") if isinstance(trial_build,dict) else None
    trial_display=trial_build.get("optionalDisplayBlocked") if isinstance(trial_build,dict) else None
    current_display=(snap.build_receipts.get(entry) or {}).get("optionalDisplayBlocked")
    if trial_display!=current_display:
        snap.z.close()
        raise Stop("build","seed_optional_display_scope_changed")
    trial_analytics=trial_build.get("optionalCloudflareBlocked") if isinstance(trial_build,dict) else None
    current_analytics=(snap.build_receipts.get(entry) or {}).get("optionalCloudflareBlocked")
    if trial_analytics!=current_analytics:
        snap.z.close()
        raise Stop("build","seed_optional_analytics_scope_changed")
    if issue==VUE_PENDING and isinstance(trial_vue,dict) and trial_vue.get("entry")==entry:
        snap.vue_seed_projection=trial_vue
    elif issue or trial_vue is not None:
        snap.z.close()
        raise Stop("build", "seed_vue_compilation_not_bound" if issue==VUE_PENDING or trial_vue else "seed_entry_not_available_offline")
    provenance = {
        "selectedEntry":override,"entrySelection":"operator-selected-entry" if override else "automatic",
        "repo": repo, "revision": rev, "archiveSha256": digest,
        "trialSha256": receipt_sha, "trialRunnerSha256": runner,
        "seedEntry": entry, "previewContract":preview.get("schema"),
        "staticBuild":snap.build_receipts.get(entry) or {"mode":"committed-static-assets","hostExecutedProjectCode":False},
    }
    if snap.compact_scope:provenance["browserSubset"]=snap.compact_scope
    return snap, entry, seeds, provenance


@contextmanager
def session(browser, snapshot, entry):
    from playwright.sync_api import Error
    ctx = browser.new_context(viewport={"width": W, "height": H}, locale="en-US",
                              accept_downloads=False, permissions=[], service_workers="block",
                              device_scale_factor=1, ignore_https_errors=False)
    from tools.archive_route import route_path
    page_name = entry
    intercepted = Counter()
    doc_served = False
    count, served = 0, 0
    initial=True
    omitted_stills=set()
    try:
        def serve(route):
            nonlocal doc_served, count, served
            req = route.request
            count += 1
            try:
                u = urlsplit(req.url)
                rel = route_path(u.path)
                if (count<=160 and doc_served and
                    snapshot.missing_initial_still(req,u,rel,entry,page,initial,omitted_stills)):
                    omitted_stills.add(rel)
                    intercepted["omitted_initial_still"]+=1
                    return route.abort()
                if (u.scheme != "https" or u.netloc != "preview.invalid" or req.method != "GET"
                        or count > 160 or served >= 18_000_000
                        or (req.resource_type == "document" and (doc_served or rel != page_name))
                        or req.resource_type not in ("document", "script", "stylesheet", "image", "font", "other")
                        or not (p := snapshot.route_asset(entry, rel))):
                    intercepted["blocked_" + req.resource_type] += 1
                    if req.resource_type in ("document","xhr","fetch") or req.method!="GET":
                        intercepted["blocked_active_route"] += 1
                    if u.scheme!="https" or u.netloc!="preview.invalid":
                        intercepted["blocked_outside_origin"] += 1
                    return route.abort()
                if req.resource_type == "document":
                    doc_served = True
                b = snapshot.read(p,entry)
                if served + len(b) > 18_000_000:
                    intercepted["blocked_byte_budget"] += 1
                    return route.abort()
                served += len(b)
                intercepted["served"] += 1
                return route.fulfill(status=200, content_type=snapshot.content_type(p,entry),
                                     headers=gate.HEADERS, body=b)
            except Exception:
                intercepted["asset_error"] += 1
                try:
                    route.abort()
                except Error:
                    pass
        if not hasattr(ctx, "route_web_socket"):
            raise Stop("startup", "browser_websocket_guard_unavailable")
        ctx.route("**/*", serve)
        def reject_socket(socket):
            intercepted["blocked_websocket"]+=1
            socket.close()
        ctx.route_web_socket("**/*",reject_socket)
        page = ctx.new_page()
        from tools.offline_browser_capabilities import install_disabled_capabilities
        install_disabled_capabilities(page,gate.HEADERS["content-security-policy"])
        def allow_same_document_once():
            nonlocal doc_served
            doc_served=False
        gate.install_reopen(page,gate.ORIGIN+"/"+quote(page_name),allow_same_document_once)
        def reject_popup(p):
            if p!=page:
                intercepted["blocked_popup"]+=1
                p.close()
        def reject_dialog(d):
            intercepted["blocked_dialog"]+=1
            d.dismiss()
        ctx.on("page",reject_popup)
        page.on("dialog",reject_dialog)
        page.on("pageerror", lambda _: intercepted.update(["page_error"]))
        page.set_default_timeout(1900)
        try:
            navigation=page.goto(gate.ORIGIN + "/" + quote(page_name), wait_until="domcontentloaded", timeout=7000)
            page.wait_for_timeout(360)
        except Error:
            raise Stop("startup", "document_unavailable") from None
        finally:
            initial=False
        if snapshot.compact_scope and any(k.startswith("blocked_") for k in intercepted):
            raise Stop("startup","compact_original_webpage_requires_unavailable_resource")
        try:gate.begin_preview(page,page_name,navigation,doc_served)
        except gate.Rejection as exc:raise Stop(exc.stage,exc.reason) from None
        gate.observed(page)
        try:
            text_preparation=gate.prepared_text_sample(page,snapshot.raw(entry),intercepted)
        except gate.Rejection as exc:raise Stop(exc.stage,exc.reason) from None
        if text_preparation:gate.observed(page)
        from tools.native_markdown_editor import bind_declared as declared_markdown_workspace
        declared_markdown_workspace(page,snapshot.raw(entry))
        from tools.native_merge_grid_proof import settle_initial as settle_merge_grid
        settle_merge_grid(page)
        from tools.committed_sort_sample import for_page as committed_sort_example
        page._studio_committed_sort_example=committed_sort_example(page,snapshot)
        gate.markdown_drop_rows(page)
        page._studio_text_preparation=text_preparation
        page._studio_gradient_archive=(snapshot,entry)
        yield page, intercepted
    finally:
        ctx.close()


def controls(page):
    gate.observed(page)
    return gate.available_controls(page)


def matches(row, spec):
    marked_drop=spec.get("op")=="drop_markup" and spec.get("dropKey") and row.get("dropKey")==spec["dropKey"]
    hint=row.get("hint")
    if hint is None and spec.get("op")=="workspace_markup" and spec.get("workspaceKey")==row.get("workspaceKey"):
        hint=""
    if hint is None and spec.get("op")=="raster_scene" and row.get("imagePicker") is True:
        # The trusted visible image picker separately verified native
        # association and purpose and does not carry generic input hints.
        hint=""
    if hint is None and spec.get("op")=="table_import_step" and spec.get("sortImportKey") and row.get("sortImportKey")==spec["sortImportKey"]:
        # The dedicated native chooser separately pins the original picker and CSV.
        hint=""
    if not isinstance(hint,str) or row.get("label") != spec.get("label") or not marked_drop and gate.DENY.search(row["label"]+" "+hint):
        return False
    if bool(row.get("form"))!=bool(spec.get("formKey")):
        return False
    for name in ("tag", "type", "id", "formKey", "formDomain", "markupId", "markupBasis", "markupPreviewId", "markupKey", "markupPreviewKey", "dropKey", "workspaceKey", "boardKey", "boardSlot", "boardPhase", "timerKey", "timerSlot", "timerPhase", "rasterKey", "rasterRole", "rasterRangeKey", "rasterRangeMode", "pickerKey", "quizKey", "quizSlot", "quizPhase", "calendarKey", "calendarSlot", "calendarPhase", "calendarDate", "calendarDefaultDate", "numericPanelKey", "numericSlot", "datedFormKey", "localTabKey", "localTabSlot", "localTabTarget", "pixelGridKey", "pixelGridSize", "pixelGridInputKey", "intervalKey", "intervalChartKey", "intervalPhase", "paletteKey", "palettePhase", "emptyPaletteKey", "fragmentPaletteKey","gradientPositionKey","markdownEditorId","taskLaneKey","fixedBoardKey","localRecordKey", "liveNumericKey", "liveNumericPhase", "liveTextKey", "liveTextPhase", "textMetricsKey", "textMetricsPhase", "typingKey", "typingProbe", "documentTitleKey", "titleToggleKey", "richHeadingKey", "richToggleKey", "keypadKey", "svgKey", "ownerKey", "buttonKey", "nestedArticleKey", "nestedArticleColumn", "pairedTableKey", "pairedTableMode", "savedDocumentKey", "noteCollectionKey", "calculationHistoryKey", "noteSidebarKey", "noteSidebarList", "noteSidebarUrl"):
        if name=="id" and spec.get("op")=="interval_task" and spec.get("probe")=="interval:extend":continue
        if name in ("calendarDate","calendarDefaultDate") and spec.get("op")=="calendar_step" and spec.get("probe")=="calendar:open":continue
        if spec.get(name) and row.get(name) != spec[name]:
            return False
    return True


def restore_step(page, spec):
    current = controls(page)
    viable = [r for r in current if matches(r, spec)]
    if not viable:
        raise Stop("action", "previously_verified_control_no_longer_visible")
    exact = [r for r in viable if r["i"] == spec.get("index")]
    if exact:
        row = exact[0]
    elif len(viable) == 1:
        row = viable[0]
    else:
        raise Stop("action", "ambiguous_live_control")
    scope=spec.get("workflowScope")
    if scope is not None and (not gate.workflow_scope(scope) or row.get("scopeKey")!=scope):
        raise Stop("action","native_workflow_scope_changed_before_action")
    op, probe = spec["op"], spec["probe"]
    typ, tag = row["type"], row["tag"]
    if op==note_sidebar.OP:
        allowed=(probe==note_sidebar.PROBE and row["i"]==note_sidebar.SLOT and
                 bool(spec.get("noteSidebarKey")) and spec["noteSidebarKey"]==row.get("noteSidebarKey") and
                 spec.get("noteSidebarList")==row.get("noteSidebarList") and spec.get("noteSidebarUrl")==row.get("noteSidebarUrl")==page.url)
    elif op==body_note.OP:
        allowed=(probe==body_note.PROBE and row["i"]==body_note.SLOT and
                 bool(spec.get("bodyNoteScope")) and all(spec.get(k)==row.get(k) for k in
                    ("bodyNoteScope","bodyNoteOwner","bodyNoteButton","url")) and row.get("url")==page.url)
    elif op==note_collection.OP:
        allowed=(probe==note_collection.PROBE and row["i"]==note_collection.SLOT and
                 bool(spec.get("noteCollectionKey")) and spec["noteCollectionKey"]==row.get("noteCollectionKey"))
    elif op==saved_document.OP:
        allowed=(probe==saved_document.PROBE and row["i"]==saved_document.SLOT and
                 bool(spec.get("savedDocumentKey")) and spec["savedDocumentKey"]==row.get("savedDocumentKey"))
    elif op==paired_table.OP:
        allowed=(probe in paired_table.PROBES and row["i"]==paired_table.SLOT and
                 bool(spec.get("pairedTableKey")) and spec["pairedTableKey"]==row.get("pairedTableKey"))
    elif op=="nested_article":
        from tools.nested_article_action import allowed as article_allowed
        allowed=article_allowed(row,probe,spec)
    elif op=="record_create":
        from tools import modal_record_action as M
        if probe!=M.PROBE:raise Stop("action","local_record_wrong_builtin_sample")
        try:row,_=M.restore(page,gate.SELECT,row,spec)
        except M.Rejected as exc:raise Stop("action",str(exc)) from None
        allowed=True
    elif spec.get("collectionKey") or spec.get("inventoryQuantity"):
        try:row=gate.authorize_inventory_step(page,row,op,probe,spec)
        except gate.Rejection as exc:raise Stop(exc.stage,exc.reason) from None
        allowed=True
    elif row.get("form"):
        try:gate.authorize_form_step(page,row,op,probe)
        except gate.Rejection as exc:raise Stop(exc.stage,exc.reason) from None
        allowed=True
    elif op=="table_import_step":
        from tools.committed_sort_sample import PROBES
        allowed=(tag==typ=="native-sort-import" and probe in PROBES and bool(spec.get("sortImportKey")) and
                 row.get("sortImportKey")==spec.get("sortImportKey") and
                 row.get("sortImportProbe")==spec.get("sortImportProbe")==probe)
    elif op=="rich_heading_preview":
        from tools.native_rich_heading import PROBE,KIND,INDEX
        allowed=(tag==typ==KIND and row.get("i")==INDEX and spec.get("index")==INDEX and probe==PROBE and
                 all(spec.get(k) and spec[k]==row.get(k) for k in ("richHeadingKey","richToggleKey")))
    elif op=="document_title_preview":
        from tools.native_document_title import PROBE,KIND,INDEX
        allowed=(tag==typ==KIND and row.get("i")==INDEX and spec.get("index")==INDEX and probe==PROBE and
                 all(spec.get(k) and spec[k]==row.get(k) for k in ("documentTitleKey","titleToggleKey")))
    elif op=="svg_series":
        from tools.native_svg_series import TAG,INDEX,PROBE
        allowed=(tag==TAG and row.get("i")==INDEX==spec.get("index") and probe==PROBE and
                 all(spec.get(k) and spec[k]==row.get(k) for k in ("svgKey","ownerKey","buttonKey")))
    elif op==categorized_note.OP:
        allowed=(row["i"]==spec.get("index")==categorized_note.SLOT and tag==categorized_note.TAG and typ=="button" and
                 probe==categorized_note.PROBE and bool(spec.get("localRecordKey")) and row.get("localRecordKey")==spec.get("localRecordKey"))
    elif op==fixed_task.OP:
        allowed=(row["i"]==spec.get("index")==fixed_task.SLOT and tag==fixed_task.TAG and typ=="button" and
                 probe==fixed_task.PROBE and bool(spec.get("fixedBoardKey")) and row.get("fixedBoardKey")==spec.get("fixedBoardKey"))
    elif op==task_lanes.OP:
        allowed=(row["i"]==spec.get("index")==task_lanes.SLOT and tag==task_lanes.TAG and typ=="button" and
                 probe==task_lanes.PROBE and bool(spec.get("taskLaneKey")) and row.get("taskLaneKey")==spec.get("taskLaneKey"))
    elif op==empty_markdown.OP:
        allowed=(row["i"]==spec.get("index")==empty_markdown.INDEX and tag==empty_markdown.TAG and typ=="select" and
                 probe==empty_markdown.PROBE and bool(spec.get("markdownEditorId")) and
                 row.get("markdownEditorId")==spec.get("markdownEditorId"))
    elif op==gradient_position.OP:
        allowed=(probe==gradient_position.PROBE and row["i"]==gradient_position.SLOT and tag==gradient_position.TAG and
                 bool(spec.get("gradientPositionKey")) and row.get("gradientPositionKey")==spec["gradientPositionKey"])
    elif op==fragment_palette.OP:
        allowed=(probe==fragment_palette.PROBE and row["i"]==fragment_palette.SLOT and tag==fragment_palette.TAG and
                 bool(spec.get("fragmentPaletteKey")) and row.get("fragmentPaletteKey")==spec["fragmentPaletteKey"])
    elif op==empty_palette.OP:
        allowed=(probe in empty_palette.PROBES and row["i"]==empty_palette.SLOT and tag==empty_palette.TAG and
                 bool(spec.get("emptyPaletteKey")) and row.get("emptyPaletteKey")==spec["emptyPaletteKey"])
    elif op==calculation_history.OP:
        allowed=(probe in calculation_history.PROBES and row["i"]==calculation_history.SLOT and tag==calculation_history.TAG and
                 bool(spec.get("calculationHistoryKey")) and row.get("calculationHistoryKey")==spec["calculationHistoryKey"])
    elif op=="keypad_calculate":
        from tools.native_keypad import TAG,INDEX,PROBES
        allowed=(tag==TAG and typ=="" and row.get("i")==INDEX==spec.get("index") and
                 probe in PROBES and bool(spec.get("keypadKey")) and row.get("keypadKey")==spec["keypadKey"])
    elif op=="typing_complete":
        from tools.native_typing_completion import PROBE,TAG
        allowed=(tag==typ==TAG and probe==PROBE and bool(spec.get("typingKey")) and
                 all(spec.get(k)==row.get(k) for k in ("typingKey","typingProbe")))
    elif op=="table_sort_step":
        from tools.native_table_sort_rules import DIRECTIONS
        from tools.native_table_sort_proof import KIND
        allowed=(tag==typ==KIND and probe in DIRECTIONS and bool(spec.get("tableSortKey")) and
                 all(row.get(k)==spec.get(k) for k in ("tableSortKey","sortButtonKey","sortDirection")) and
                 probe==row.get("sortDirection"))
    elif op=="merge_grid_step":
        from tools.native_merge_grid_proof import DIRECTIONS,KIND
        allowed=(tag==typ==KIND and probe in DIRECTIONS and bool(spec.get("mergeGridKey")) and
                 row.get("mergeGridKey")==spec.get("mergeGridKey"))
    elif op=="filter_step":
        from tools.native_collection_filter_action import KINDS,TAG
        allowed=(tag==typ==TAG and probe in KINDS and bool(spec.get("filterKey")) and
                 all(row.get(k)==spec.get(k) for k in ("filterKey","filterPhase")))
    elif op=="shadow_step":
        from tools.native_shadow_action import PROBES,TAG
        allowed=(tag==typ==TAG and probe in PROBES and bool(spec.get("shadowKey")) and
                 all(row.get(k)==spec.get(k) for k in ("shadowKey","shadowPhase")))
    elif op=="data_reduction":
        from tools.data_reduction_action import PROBE,TAG
        allowed=(tag==typ==TAG and probe==PROBE and bool(spec.get("dataReductionKey")) and
                 all(row.get(k)==spec.get(k) for k in ("dataReductionKey","dataReductionSampleSha256")))
    elif op=="text_metrics_step":
        from tools.text_metrics_action import PROBES,TAG
        allowed=(tag==typ==TAG and bool(spec.get("textMetricsKey")) and probe in PROBES and
                 all(row.get(k)==spec.get(k) for k in ("textMetricsKey","textMetricsPhase")))
    elif op=="live_text_step":
        from tools.live_text_action import PROBES,TAG
        allowed=(tag==typ==TAG and bool(spec.get("liveTextKey")) and probe in PROBES and
                 all(row.get(k)==spec.get(k) for k in ("liveTextKey","liveTextPhase")))
    elif op=="live_numeric_step":
        from tools.live_numeric_action import PROBES,TAG
        allowed=(tag==typ==TAG and bool(spec.get("liveNumericKey")) and probe in PROBES and
                 all(row.get(k)==spec.get(k) for k in ("liveNumericKey","liveNumericPhase")))
    elif op=="palette_step":
        from tools.native_palette_action import PROBES,TAG
        allowed=(tag==typ==TAG and bool(spec.get("paletteKey")) and probe in PROBES and
                 all(row.get(k)==spec.get(k) for k in ("paletteKey","palettePhase")))
    elif op=="interval_task":
        from tools.native_interval_action import PROBES,TAG
        allowed=(tag==typ==TAG and bool(spec.get("intervalChartKey")) and probe in PROBES and
                 all(row.get(k)==spec.get(k) for k in ("intervalKey","intervalChartKey","intervalPhase")))
    elif op=="pixel_grid":
        allowed=(tag==typ=="native-pixel-grid" and bool(spec.get("pixelGridKey"))
                 and bool(spec.get("pixelGridInputKey")) and all(row.get(k)==spec.get(k) for k in ("pixelGridKey","pixelGridSize","pixelGridInputKey"))
                 and probe in ("grid:outline","grid:accent"))
    elif op=="dated_record":
        from tools.native_dated_form import PROBES,TAG
        allowed=(tag==typ==TAG and probe in PROBES and bool(spec.get("datedFormKey"))
                 and row.get("datedFormKey")==spec["datedFormKey"])
    elif op=="local_tab":
        allowed=(tag==typ=="native-local-tab" and bool(spec.get("localTabKey")) and probe==row.get("value")
                 and all(row.get(k)==spec.get(k) for k in ("localTabKey","localTabSlot","localTabTarget")))
    elif op=="numeric_panel":
        from tools.native_numeric_panel import PROBES,TAG
        allowed=(tag==typ==TAG and probe in PROBES and spec.get("numericSlot")=="calculate"
                 and bool(spec.get("numericPanelKey")) and row.get("numericPanelKey")==spec["numericPanelKey"])
    elif op=="raster_scene":
        from tools.local_image_sample import TAG
        from tools.native_raster_range import TAG as RANGE, INDEX as RANGE_INDEX
        role=row.get("rasterRole")
        allowed=bool(spec.get("rasterKey")) and all(row.get(k)==spec.get(k) for k in ("rasterKey","rasterRole","rasterRangeKey","rasterRangeMode","pickerKey")) and (
            (probe=="raster:import" and row.get("imagePicker") and tag==typ==TAG and role=="import") or
            (probe=="raster:grayscale" and role=="grayscale" and (
                tag=="input" and typ=="checkbox" and not row.get("checked") or
                tag==RANGE and typ=="range" and row.get("i")==RANGE_INDEX==spec.get("index") and bool(row.get("rasterRangeKey")))) or
            (probe=="raster:brightness" and role=="brightness" and tag==RANGE and typ=="range" and
                row.get("i")==70001==spec.get("index") and row.get("rasterRangeMode")=="brightness" and bool(row.get("rasterRangeKey"))))
    elif op=="timer_transport":
        from tools.native_timer_proof import TAG,PROBES
        allowed=(tag==typ==TAG and probe in PROBES and probe==row.get("timerPhase")
            and bool(spec.get("timerKey")) and type(spec.get("timerSlot")) is int
            and all(row.get(k)==spec.get(k) for k in ("timerKey","timerSlot","timerPhase")))
    elif op=="calendar_step":
        keys=("calendarKey","calendarSlot","calendarPhase") if probe=="calendar:open" else ("calendarKey","calendarSlot","calendarPhase","calendarDate","calendarDefaultDate")
        allowed=(tag==typ=="native-calendar-control" and bool(spec.get("calendarKey"))
                 and probe in ("calendar:open","calendar:date","calendar:title","calendar:commit","calendar:day")
                 and probe==row.get("calendarPhase")
                 and all(row.get(k)==spec.get(k) for k in keys))
        if allowed and probe=="calendar:open" and spec.get("calendarDate"):
            row=dict(row,calendarDate=spec["calendarDate"],calendarDefaultDate=spec.get("calendarDefaultDate"))
    elif op=="quiz_step":
        allowed=(tag==typ=="native-quiz-control" and bool(spec.get("quizKey"))
                 and probe in ("quiz:start","quiz:choose","quiz:next")
                 and probe==row.get("quizPhase")
                 and all(row.get(k)==spec.get(k) for k in ("quizKey","quizSlot","quizPhase")))
    elif op=="board_play":
        allowed=(bool(spec.get("boardKey")) and all(row.get(k)==spec.get(k) for k in ("boardKey","boardSlot","boardPhase"))
                 and tag=="native-board-cell" and probe in ("board:reveal","board:turn") and probe==row.get("boardPhase"))
    elif op=="drop_markup":
        from tools.markup_proof import SAMPLES
        allowed=bool(spec.get("dropKey")) and row.get("dropKey")==spec["dropKey"] and probe in SAMPLES
    elif op=="workspace_markup":
        from tools.markup_proof import SAMPLES
        allowed=(tag==typ=="native-markup-workspace" and row["i"]==spec["index"]==71000 and
                 bool(spec.get("workspaceKey")) and spec["workspaceKey"]==row.get("workspaceKey") and probe in SAMPLES)
    elif op=="fill_native_markup":
        from tools.markup_proof import SAMPLES
        allowed=(tag==typ=="native-markup-surface" and bool(spec.get("markupKey"))
                 and bool(spec.get("markupPreviewKey")) and probe in SAMPLES
                 and all(row.get(k)==spec.get(k) for k in ("markupKey","markupPreviewKey")))
    elif op=="fill_markup":
        from tools.markup_proof import samples_for
        allowed=(bool(spec.get("markupId")) and all(row.get(k)==spec.get(k)
                  for k in ("markupId","markupBasis","markupPreviewId")) and probe in samples_for(row))
    elif op == "ink":
        from tools.ink_surface import VALUES
        allowed=bool(row.get("inkKey")) and tag=="canvas" and probe in VALUES
    elif op == "click":
        allowed = bool(gate.CLICK.search(row["label"])) and (typ == "button" or not row["form"] and tag != "input")
        allowed = not gate.decorative_shell_display(row) and ((allowed and not probe) or gate.route_allowed(row,"click",probe))
    elif op == "choose":
        allowed=gate.option_ok(row,probe)
    elif op == "paste_sample":
        allowed=probe in gate.local_samples.text_samples(row)
    elif op == "choose_sample":
        allowed=row.get("samplePicker") and probe in row.get("sampleKeys",[])
    elif op == "seedfile":
        allowed=probe in gate.demo_inputs.files_for(row)
    elif op == "enter":
        allowed=tag=="input" and typ in ("text","search") and not row.get("form") and probe=="Enter" and (bool(gate.NATIVE_ENTER.search(row["label"]+" "+row["hint"])) or gate.route_allowed(row,"enter",probe))
    elif op == "adjust":
        allowed = tag == "input" and typ == "range" and probe in ("ArrowLeft", "ArrowRight", "Home", "End")
    elif op == "toggle":
        allowed = tag == "input" and typ in ("checkbox","radio") and probe in ("on","off") and (typ != "radio" or probe == "on")
    elif op == "select":
        allowed = tag == "select" and bool(re.fullmatch(r"[\w .-]{1,48}", probe))
        allowed = allowed and any(o["value"] == probe and not o["disabled"] and
                                  not gate.DENY.search(o["label"] + " " + o["value"]) for o in row["opts"])
    elif op == "fill":
        if tag not in ("input", "textarea"):
            allowed = False
        else:
            allowed = probe in gate.demo_inputs.fill_options(row) or gate.route_allowed(row,"fill",probe)
    else:
        allowed = False
    if not allowed or gate.SECRET.search(probe):
        raise Stop("action", "action_not_in_offline_native_policy")
    return row, gate.actual_locator(page,row)


def to_specs(plan):
    return gate.label_rows(plan)

def checked_specs(group):
    if not isinstance(group, list) or not 1 <= len(group) <= 6:
        raise Stop("input", "invalid_seed_action_group")
    for s in group:
        if (not isinstance(s, dict) or type(s.get("index")) is not int or not (0 <= s["index"] < 140 or s.get("op")=="choose_sample" and 10000<=s["index"]<10180 or s.get("op")=="ink" and 20000<=s["index"]<20080 or s.get("op")=="drop_markup" and 40000<=s["index"]<40100 or s.get("op")=="board_play" and 45000<=s["index"]<45100 or s.get("op")=="timer_transport" and s["index"] in (46000,46001) or s.get("op")=="raster_scene" and (50000<=s["index"]<50180 or s["index"] in (70000,70001)) or s.get("op")=="quiz_step" and 47000<=s["index"]<=47003 or s.get("op")=="calendar_step" and 48000<=s["index"]<=48004 or s.get("op")=="workspace_markup" and s["index"]==71000 or s.get("op")=="fill_native_markup" and s["index"]==52000 or s.get("op")=="numeric_panel" and s["index"]==53000 or s.get("op")=="local_tab" and 54000<=s["index"]<=54004 or s.get("op")=="dated_record" and s["index"]==55000 or s.get("op")=="pixel_grid" and s["index"]==56000 or s.get("op")=="interval_task" and s["index"] in (57000,57001) or s.get("op")=="palette_step" and s["index"] in (58000,58001) or s.get("op")=="live_numeric_step" and s["index"] in (59000,59001) or s.get("op")=="live_text_step" and s["index"] in (60000,60001) or s.get("op")=="text_metrics_step" and s["index"] in (61000,61001) or s.get("op")=="data_reduction" and s["index"]==62000 or s.get("op")=="shadow_step" and s["index"] in (63000,63001) or s.get("op")=="filter_step" and s["index"] in (64000,64001) or s.get("op")=="merge_grid_step" and s["index"]==65000 or s.get("op")=="table_sort_step" and s["index"]==66000 or s.get("op")=="table_import_step" and s["index"]==66001 or s.get("op")=="typing_complete" and s["index"]==67000 or s.get("op")=="document_title_preview" and s["index"]==68000 or s.get("op")=="rich_heading_preview" and s["index"]==68001 or s.get("op")=="keypad_calculate" and s["index"]==69000 or s.get("op")=="svg_series" and s["index"]==72000 or s.get("op")=="nested_article" and s["index"]==74111 or s.get("op")==paired_table.OP and s["index"]==paired_table.SLOT or s.get("op")==saved_document.OP and s["index"]==saved_document.SLOT or s.get("op")==note_collection.OP and s["index"]==note_collection.SLOT or s.get("op")==calculation_history.OP and s["index"]==calculation_history.SLOT or s.get("op")==gradient_position.OP and s["index"]==gradient_position.SLOT or s.get("op")==fragment_palette.OP and s["index"]==fragment_palette.SLOT or s.get("op")==empty_palette.OP and s["index"]==empty_palette.SLOT or s.get("op")==empty_markdown.OP and s["index"]==empty_markdown.INDEX or s.get("op")==task_lanes.OP and s["index"]==task_lanes.SLOT or s.get("op")==fixed_task.OP and s["index"]==fixed_task.SLOT or s.get("op")==categorized_note.OP and s["index"]==categorized_note.SLOT or s.get("op")==note_sidebar.OP and s["index"]==note_sidebar.SLOT or s.get("op")==body_note.OP and s["index"]==body_note.SLOT) or
                not isinstance(s.get("label"), str) or not isinstance(s.get("probe"), str) or
                not 0 < len(s["label"]) <= 90 or len(s["probe"]) > 48 or
                s.get("op") not in (saved_document.OP, note_collection.OP, note_sidebar.OP, body_note.OP, calculation_history.OP, empty_palette.OP, fragment_palette.OP, gradient_position.OP, empty_markdown.OP, task_lanes.OP, fixed_task.OP, categorized_note.OP, paired_table.OP, "nested_article", "record_create", "click", "fill", "select", "choose", "adjust", "toggle", "enter", "seedfile","paste_sample","choose_sample","ink","fill_markup","drop_markup","workspace_markup","board_play","timer_transport","raster_scene","quiz_step","calendar_step","fill_native_markup","numeric_panel","local_tab","dated_record","pixel_grid","interval_task","palette_step","live_numeric_step","live_text_step","text_metrics_step","data_reduction","shadow_step","filter_step","merge_grid_step","table_sort_step","table_import_step","typing_complete","document_title_preview","rich_heading_preview","keypad_calculate","svg_series")):
            raise Stop("input", "invalid_seed_native_action")
    keys=[s.get("workflowScope") for s in group]
    if any(k is not None for k in keys) and (len(group)<2 or not gate.workflow_scope(keys[0]) or any(k!=keys[0] for k in keys)):
        raise Stop("input","native_workflow_scope_not_bound_to_all_steps")
    return group


def shot(page):
    gate.observed(page)
    return time.monotonic(), page.screenshot(type="jpeg", quality=94, caret="hide", timeout=3500)


def one_group(page, specs, negative=False, need_frames=True, camera_timer_pause=None):
    from playwright.sync_api import Error
    workspace=None
    if any(s["op"]=="workspace_markup" for s in specs):
        if len(specs)!=1:raise Stop("action","local_markup_workspace_requires_one_native_write")
        try:
            row,_=restore_step(page,specs[0])
            workspace=gate.prepare_markup_workspace(page,row)
        except gate.Rejection as exc:raise Stop(exc.stage,exc.reason) from None
    old = gate.observed(page)
    surfaces = [gate.surface_samples(page)]
    frames = [shot(page)] if need_frames else []
    calendar_before=None
    if any(s["op"]=="calendar_step" and s["probe"]=="calendar:commit" for s in specs):
        from tools.native_calendar_scene import observe as calendar_observe
        date=specs[-1].get("calendarDate")
        if not isinstance(date,str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}",date):
            raise Stop("action","calendar_date_not_bound_before_open")
        cal=calendar_observe(page,date)
        if not isinstance(cal,dict) or cal.get("stage")!="grid":
            raise Stop("action","native_calendar_before_state_missing")
        calendar_before={"record":cal,"image":frames[0][1]} if frames else None
    began = time.monotonic()
    pause_leadin = None
    actions = []
    live = []
    native_drop=None;native_raster=None;calculation_history_receipt=None;numeric_receipt=None;dated=None;dated_anchor=None;pixel_start=None;interval_receipt=None;palette_receipt=None;empty_palette_receipt=None;fragment_palette_receipt=None;gradient_position_receipt=None;empty_markdown_receipt=None;task_lanes_receipt=None;fixed_task_receipt=None;categorized_note_receipt=None;live_numeric_receipt=None;live_text_receipt=None;data_reduction_receipt=None;shadow_receipt=None;filter_receipt=None;merge_grid_receipt=None;table_sort_receipt=None;table_import_receipt=None;typing_progress=None;document_title_receipt=None;rich_heading_receipt=None;keypad_receipt=None;keypad_precommit=None;raster_range_receipt=None
    temporal=any(s["op"]=="timer_transport" for s in specs)
    if temporal and (len(specs)!=1 or specs[0]["op"]!="timer_transport"):
        raise Stop("action","timer_requires_single_native_transport")
    record_execution=None;record_observations=[];paired_table_receipt=None;saved_document_receipt=None;note_collection_receipt=None;note_sidebar_receipt=None;body_note_receipt=None
    from tools import nested_article_action as A
    article=None;article_states=[]
    from tools.local_named_collection_flow import start as named_start,Unverified as NamedUnverified
    nested=named_start(specs)
    svg_series_mode=any(s["op"]=="svg_series" for s in specs)
    svg_series_states=[]
    if svg_series_mode:
        if len(specs)!=1:raise Stop("action","native_svg_series_requires_one_control")
        from tools.native_svg_series import observe as observed_svg_series
        svg_series_states.append(observed_svg_series(page))
    end_form_watch=gate.monitor_form_requests(page,svg_series_mode or nested is not None or any(s["op"] in (A.OP,paired_table.OP,saved_document.OP,note_collection.OP,note_sidebar.OP,body_note.OP,calculation_history.OP,empty_palette.OP,fragment_palette.OP,gradient_position.OP,empty_markdown.OP,task_lanes.OP,fixed_task.OP,categorized_note.OP) for s in specs) or any(s.get("formKey") or s.get("collectionKey") or s.get("inventoryQuantity") or s["op"] in ("record_create","workspace_markup","drop_markup","board_play","timer_transport","raster_scene","quiz_step","calendar_step","fill_native_markup","numeric_panel","local_tab","dated_record","pixel_grid","interval_task","palette_step","live_numeric_step","live_text_step","text_metrics_step","merge_grid_step","table_sort_step","table_import_step","typing_complete","document_title_preview","rich_heading_preview","keypad_calculate") for s in specs))
    try:
        for i, s in enumerate(specs):
            row, el = restore_step(page, s)
            if camera_timer_pause is not None:
                from tools.native_timer_proof import capture_visible_pause_leadin, TimerRejected
                def guard_pause_camera():
                    gate.observed(page)
                    if end_form_watch.pending():
                        raise Stop("action","timer_pause_leadin_attempted_service_or_navigation")
                if negative or not need_frames or s["op"]!="timer_transport" or len(specs)!=1:
                    raise Stop("capture","timer_pause_leadin_not_one_positive_camera_step")
                try:
                    pause_leadin=capture_visible_pause_leadin(page,row,camera_timer_pause,lambda:shot(page),guard_pause_camera)
                except TimerRejected as err:
                    raise Stop("capture",str(err)) from None
                frames=[pause_leadin["before"],pause_leadin["beforeClickFrame"]]
                # The movement is pre-click, not an effect attributed to Pause.
                # Keep the immediate pre-click frame for the original temporal
                # proof; the timeline also shows the earlier real running tick.
                surfaces[0]=[pause_leadin["beforeClick"]]
            if s["op"]=="calendar_step" and s["probe"]=="calendar:commit":
                surfaces[0]=gate.surface_samples(page)
            if s["op"]=="pixel_grid":
                if len(specs)!=1:raise Stop("action","native_pixel_art_requires_one_bound_grid")
                try:row=gate.prepare_pixel(page,row,s['probe'])
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                surfaces[0]=gate.surface_samples(page)
                if need_frames:
                    pixel_start=shot(page)
                    frames.append(pixel_start)
            if s["op"]=="dated_record":
                try:dated_anchor=gate.prepare_dated_camera(page,lambda:shot(page) if need_frames else None)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                surfaces[0]=dated_anchor["surface"]
                if need_frames:frames.append(dated_anchor["frame"])
            if nested:
                if end_form_watch.pending():raise NamedUnverified("named_collection_attempted_service_or_navigation")
                nested.step(page,i,row,(lambda:shot(page)) if need_frames else None)
                if end_form_watch.pending():raise NamedUnverified("named_collection_attempted_service_or_navigation")
            act = time.monotonic();delivered=None
            if s["op"]==A.OP:
                if len(specs)!=1:raise Stop("action","native_workspace_requires_one_scoped_workflow")
                def guard_article():
                    gate.observed(page)
                    if end_form_watch.pending():raise A.Rejected("native_workspace_attempted_service_or_navigation")
                def empty_photo():
                    q=shot(page);frames.append(q);return q
                article=A.perform(page,row,s["probe"],negative=negative,guard=guard_article,checkpoint=empty_photo if need_frames else None)
                act=article["at"];action_box=article["box"]
                if not negative:
                    for item in article["setup"]:
                        x,y,w,h=item["box"]
                        actions.append({**{k:item[k] for k in ("op","label","probe","at")},"setupOnly":True,
                                        "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]=="record_create":
                if len(specs)!=1:raise Stop("action","local_record_requires_one_modal_workflow")
                from tools import modal_record_action as M
                try:record_execution=M.perform(page,gate.SELECT,row,s["probe"],negative=negative,strict_observed=gate.observed)
                except M.Rejected as e:raise Stop("action",str(e)) from None
                record_observations=[record_execution["before"]]
                act=record_execution["at"];action_box=record_execution["box"]
                if not negative:
                    for item in record_execution["setup"]:
                        x,y,w,h=item["box"]
                        actions.append({**{k:item[k] for k in ("op","label","probe","at")},"setupOnly":True,
                                        "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]=="rich_heading_preview":
                if len(specs)!=1:raise Stop("action","rich_heading_requires_one_bound_live_scene")
                from tools.native_rich_heading import SAMPLE as rich_sample
                try:rich_heading_receipt=gate.native_rich_heading_action(page,row,s["probe"],control=negative)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                witness=rich_heading_receipt
                act=witness["previewAt"]
                if not negative:
                    for op,label,probe,at,rect in (
                        ("click","Open the editor","",witness["openedAt"],witness["openBox"]),
                        ("fill","Edit the original heading’s first line",rich_sample,witness["at"],witness["started"]["glyphBox"]),
                    ):
                        x,y,w,h=rect
                        actions.append({"op":op,"label":label,"probe":probe,"at":at,"setupOnly":True,
                                        "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
                action_box=list(witness["toggleBox"])
            elif s["op"]=="document_title_preview":
                if len(specs)!=1:raise Stop("action","document_title_requires_one_bound_preview")
                from tools.native_document_title import SAMPLE as title_sample
                try:document_title_receipt=gate.native_document_title_action(page,row,s["probe"],control=negative)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                witness=document_title_receipt
                act=witness["previewAt"]
                x,y,w,h=witness["before"]["glyphBox"]
                if not negative:
                    actions.append({"op":"fill","label":"Edit the original document title","probe":title_sample,
                                    "at":witness["at"],"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
                # The plan remains bound to the heading. Only the camera's main
                # actionable point belongs to the original preview button.
                action_box=list(witness["toggleBox"])
            elif s["op"] in (saved_document.OP,note_collection.OP,note_sidebar.OP,body_note.OP):
                is_note=s["op"]==note_collection.OP
                is_sidebar=s["op"]==note_sidebar.OP
                is_body=s["op"]==body_note.OP
                if len(specs)!=1:raise Stop("action","local_record_requires_one_bound_edit")
                def document_checkpoint():
                    if end_form_watch.pending():raise Stop("action","local_record_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                action=gate.body_note_action if is_body else gate.note_sidebar_action if is_sidebar else gate.add_note_action if is_note else gate.save_document_action
                try:receipt=action(page,row,s["probe"],control=negative,checkpoint=document_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                if is_body:body_note_receipt=receipt
                elif is_sidebar:note_sidebar_receipt=receipt
                elif is_note:note_collection_receipt=receipt
                else:saved_document_receipt=receipt
                act=receipt["at"]
                for point in receipt["setup"]:
                    x,y,w,h=point["box"]
                    actions.append({"op":point["op"],"label":point["label"],"probe":point["probe"],
                                    "at":point["at"],"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
                action_box=receipt["box"]
            elif s["op"]==paired_table.OP:
                if len(specs)!=1:raise Stop("action","paired_table_requires_one_bound_comparison")
                def pair_checkpoint():
                    if end_form_watch.pending():raise Stop("action","paired_table_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:paired_table_receipt=gate.paired_table_action(page,row,s["probe"],control=negative,checkpoint=pair_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                act=paired_table_receipt["at"]
                for point in paired_table_receipt["steps"][:-1]:
                    x,y,w,h=point["box"]
                    is_key=point["phase"] in ("key","value")
                    actions.append({"op":paired_table.KEY_OP if is_key else paired_table.INPUT_OP,
                                    "label":point["label"],"probe":point["probe"] if is_key else "",
                                    "at":point["at"],"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
                action_box=paired_table_receipt["box"]
            elif s["op"]==categorized_note.OP:
                if len(specs)!=1:raise Stop("action","categorized_note_requires_one_form")
                def note_checkpoint():
                    if end_form_watch.pending():raise Stop("action","categorized_note_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:categorized_note_receipt=categorized_note.perform(page,row,s["probe"],control=negative,checkpoint=note_checkpoint,retain_result=False)
                except categorized_note.Rejected as e:raise Stop("action",str(e)) from None
                act=categorized_note_receipt["actionAt"];action_box=categorized_note_receipt["submitBox"]
                for op,label,probe,at,box in categorized_note_receipt["steps"]:
                    x,y,w,h=box
                    actions.append({"op":op,"label":label,"probe":probe,"at":at,"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]==fixed_task.OP:
                if len(specs)!=1:raise Stop("action","fixed_task_board_requires_one_board")
                def task_card_checkpoint():
                    if end_form_watch.pending():raise Stop("action","fixed_task_board_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:fixed_task_receipt=fixed_task.perform(page,row,control=negative,checkpoint=task_card_checkpoint,retain_result=False)
                except fixed_task.Rejected as e:raise Stop("action",str(e)) from None
                act=fixed_task_receipt["commit"];action_box=fixed_task_receipt["commitBox"]
                for op,label,probe,at,box in fixed_task_receipt["steps"]:
                    x,y,w,h=box
                    actions.append({"op":op,"label":label,"probe":probe,"at":at,"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]==task_lanes.OP:
                if len(specs)!=1:raise Stop("action","task_board_requires_one_board")
                def task_card_checkpoint():
                    if end_form_watch.pending():raise Stop("action","task_board_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:task_lanes_receipt=task_lanes.perform(page,row,s["probe"],control=negative,checkpoint=task_card_checkpoint,retain_result=False)
                except task_lanes.Rejected as e:raise Stop("action",str(e)) from None
                act=task_lanes_receipt["actionAt"];action_box=task_lanes_receipt["submitBox"]
                for op,label,probe,at,box in task_lanes_receipt["steps"]:
                    x,y,w,h=box
                    actions.append({"op":op,"label":label,"probe":probe,"at":at,"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]==empty_markdown.OP:
                if len(specs)!=1:raise Stop("action","empty_markdown_requires_one_bound_editor")
                def markdown_input_checkpoint():
                    if end_form_watch.pending():raise Stop("action","empty_markdown_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:empty_markdown_receipt=gate.empty_markdown_action(page,row,s["probe"],control=negative,checkpoint=markdown_input_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                act=empty_markdown_receipt["at"];action_box=empty_markdown_receipt["before"]["modeBox"]
                x,y,w,h=empty_markdown_receipt["inputBox"]
                actions.append({"op":"fill","label":"Write Markdown","probe":empty_markdown.SOURCE if not negative else empty_markdown.SAMPLE,
                                "at":empty_markdown_receipt["typedAt"],"setupOnly":True,
                                "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]==gradient_position.OP:
                if len(specs)!=1:raise Stop("action","gradient_position_needs_one_control")
                def gradient_checkpoint():
                    if end_form_watch.pending():raise Stop("action","gradient_position_attempted_service")
                    if need_frames:frames.append(shot(page))
                archive,entry=page._studio_gradient_archive
                gradient_position_receipt=gradient_position.run(page,row,s["probe"],control=negative,
                                snapshot=archive,entry=entry,checkpoint=gradient_checkpoint)
                if not gradient_position_receipt:raise Stop("result","gradient_position_original_witness_unverified")
                steps=gradient_position_receipt["after"]["actions"]
                _,act,action_box=steps[-1]
                for op,t,b in steps[:-1]:
                    x,y,w,h=b
                    actions.append(dict(op=op,label="Select the next color stop" if op=="click" else "Enter a new stop position",
                                        probe="",at=t,setupOnly=True,nativeControlROI=[(x+w/2)/W,(y+h/2)/H,w/W,h/H]))
            elif s["op"]==fragment_palette.OP:
                if len(specs)!=1:raise Stop("action","fragment_palette_requires_one_bound_panel")
                def fragment_checkpoint():
                    if end_form_watch.pending():raise Stop("action","fragment_palette_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:fragment_palette_receipt=gate.fragment_palette_action(page,row,s["probe"],control=negative,checkpoint=fragment_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                steps=fragment_palette_receipt["steps"]
                act=steps[-1]["at"];action_box=steps[-1]["box"]
                x,y,w,h=steps[0]["box"]
                actions.append({"op":"adjust","label":"Set color count to four","probe":steps[0]["probe"],
                                "at":steps[0]["at"],"setupOnly":True,
                                "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]==empty_palette.OP:
                if len(specs)!=1:raise Stop("action","empty_palette_requires_one_bound_panel")
                def palette_count_checkpoint():
                    if end_form_watch.pending():raise Stop("action","empty_palette_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:empty_palette_receipt=gate.empty_palette_action(page,row,s["probe"],control=negative,checkpoint=palette_count_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                steps=empty_palette_receipt["steps"]
                act=steps[-1]["at"];action_box=steps[-1]["box"]
                x,y,w,h=steps[0]["box"]
                actions.append({"op":"fill","label":"Set color count","probe":steps[0]["probe"],
                                "at":steps[0]["at"],"setupOnly":True,
                                "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]==calculation_history.OP:
                if len(specs)!=1:raise Stop("action","calculation_history_requires_one_bound_calculator")
                def history_checkpoint():
                    if end_form_watch.pending():raise Stop("action","calculation_history_attempted_service_or_navigation")
                    if need_frames:frames.append(shot(page))
                try:calculation_history_receipt=gate.calculation_history_action(page,row,s["probe"],control=negative,checkpoint=history_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                steps=calculation_history_receipt["steps"]
                act=steps[-1]["at"];action_box=steps[-1]["box"]
                for point in steps[:-1]:
                    x,y,w,h=point["box"]
                    actions.append({"op":"click","label":"Key "+point["label"],"probe":point["probe"],"at":point["at"],"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            elif s["op"]=="keypad_calculate":
                if len(specs)!=1:raise Stop("action","keypad_requires_one_bound_calculation")
                def keypad_checkpoint():
                    nonlocal keypad_precommit
                    keypad_precommit=shot(page)
                    if need_frames:frames.append(keypad_precommit)
                try:keypad_receipt=gate.keypad_action(page,row,s["probe"],control=negative,checkpoint=keypad_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                act=keypad_receipt["at"]
                for point in keypad_receipt["setup"]:
                    x,y,w,h=point["box"]
                    actions.append({"op":"click","label":"Key "+point["label"],"probe":point["probe"],
                                    "at":point["at"],"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
                action_box=keypad_receipt["box"]
            elif s["op"]=="typing_complete":
                if len(specs)!=1:raise Stop("action","native_typing_requires_one_local_exercise")
                def typing_checkpoint():
                    nonlocal typing_progress
                    from tools.native_typing_completion import observe as observe_typing
                    fact=observe_typing(page)
                    img=shot(page) if need_frames else None
                    typing_progress={"fact":fact,"frame":img}
                try:delivered=gate.typing_completion_action(page,row,s["probe"],control=negative,checkpoint=typing_checkpoint)
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                act=delivered["at"]
            elif negative and i == len(specs) - 1:
                try:delivered=gate.hover_action(page,row,el,s["op"],s["probe"])
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
            else:
                try:delivered=gate.apply_action(page,row,el,s["op"],s["probe"])
                except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
                if s["op"]=="drop_markup":native_drop=delivered
                if s["op"]=="raster_scene" and s["probe"]=="raster:import":native_raster=delivered
            if s["op"]=="raster_scene" and row.get("rasterRangeKey"):
                if not isinstance(delivered,dict):raise Stop("action","native_grayscale_slider_receipt_missing")
                raster_range_receipt=delivered
                act=delivered["at"]
            if s["op"]=="table_import_step":
                if not isinstance(delivered,dict):raise Stop("action","committed_table_import_receipt_missing")
                table_import_receipt=delivered;act=delivered["at"]
            if s["op"]=="table_sort_step":
                if not isinstance(delivered,dict):raise Stop("action","native_table_sort_action_receipt_missing")
                table_sort_receipt=delivered;act=delivered["at"]
            if s["op"]=="merge_grid_step":
                if not isinstance(delivered,dict):raise Stop("action","native_merge_grid_action_receipt_missing")
                merge_grid_receipt=delivered;act=delivered["at"]
            if s["op"]=="svg_series":
                if not isinstance(delivered,dict) or not isinstance(delivered.get("at"),(int,float)):
                    raise Stop("action","native_svg_series_action_receipt_missing")
                act=delivered["at"]
            if s["op"]=="filter_step":
                if not isinstance(delivered,dict):raise Stop("action","native_filter_action_receipt_missing")
                filter_receipt=delivered;act=delivered["at"]
            if s["op"]=="shadow_step":
                if not isinstance(delivered,dict):raise Stop("action","shadow_native_action_receipt_missing")
                shadow_receipt=delivered;act=delivered["at"]
            if s["op"]=="data_reduction" or (s["op"]=="choose_sample" and s["probe"]=="sample:csv-dedup"):
                if not isinstance(delivered,dict):raise Stop("action","data_reduction_action_receipt_missing")
                data_reduction_receipt=delivered.get("dataReductionReceipt",delivered)
            if s["op"] in ("live_text_step","text_metrics_step") and isinstance(delivered,dict):live_text_receipt=delivered
            if s["op"]=="live_numeric_step" and isinstance(delivered,dict):live_numeric_receipt=delivered
            if s["op"]=="palette_step" and isinstance(delivered,dict):palette_receipt=delivered
            if s["op"]=="interval_task" and isinstance(delivered,dict):
                interval_receipt=delivered
                act=delivered["at"]
                named=delivered.get("setup") or []
                if not negative and s["probe"]=="interval:create" and len(named)==1:
                    u,v,w,h=delivered["fieldBoxes"]["action"]
                    actions.append({"op":"click","label":"Add local task","probe":"","at":act,"setupOnly":True,
                                    "nativeControlROI":[(u+w*.5)/W,(v+h*.5)/H,w/W,h/H]})
                    act=named[0]["at"]
                    row=dict(row,box=named[0]["box"])
            if s["op"] in ("numeric_panel","dated_record") and isinstance(delivered,dict):
                if s["op"]=="numeric_panel":numeric_receipt=delivered
                else:dated=gate.dated_receipt(delivered,dated_anchor)
                act=delivered["at"]
                for point in delivered["setup"]:
                    x,y,w,h=point["box"]
                    actions.append({"op":"fill","label":point["label"],"probe":point["probe"],
                                    "at":point["at"],"setupOnly":True,
                                    "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
            page.wait_for_timeout(105)
            gate.observed(page)
            bounds=action_box if s["op"] in (saved_document.OP,note_collection.OP,note_sidebar.OP,body_note.OP,calculation_history.OP,empty_palette.OP,fragment_palette.OP,gradient_position.OP,empty_markdown.OP,task_lanes.OP,fixed_task.OP,categorized_note.OP,paired_table.OP,"nested_article","record_create","document_title_preview","rich_heading_preview","keypad_calculate") else row.get("box",[])
            hit=None
            if isinstance(bounds,(list,tuple)) and len(bounds)==4:
                x,y,w,h=bounds
                if 0<=x<x+w<=gate.W+.5 and 0<=y<y+h<=gate.H+.5:
                    hit=[(x+w*.5)/gate.W,(y+h*.5)/gate.H,w/gate.W,h/gate.H]
            actions.append({"op":s["op"],"label":s["label"],"probe":s["probe"],"at":act,
                            "setupOnly":i!=len(specs)-1,"nativeControlROI":hit,
                            **({"nativeViewPhase":nested.view_phase(i)} if nested else {})})
            if need_frames and i != len(specs) - 1:
                frames.append(shot(page))
            action={"row":row,"op":s["op"],"value":s["probe"]}
            if "workflowScope" in s:action["workflowScope"]=s["workflowScope"]
            live.append(action)
        if dated:
            try:dated["datedViewportShift"]=gate.position_dated_camera(page,dated_anchor)
            except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
        page.mouse.move(2, 2)
        # Both the control and positives may show a numeric count-up animation.
        page.wait_for_timeout(1250 if numeric_receipt else 1150 if temporal else 980 if any(s["op"]=="board_play" and s["probe"]=="board:turn" for s in specs) else 385)
        now = gate.observed(page)
        surfaces.append(gate.surface_samples(page))
        if record_execution:record_observations.append(M.record_state(page,row,s["probe"]))
        if article:article_states.append(A.state(page,row,article))
        if nested:nested.snapshot(page)
        if svg_series_mode:svg_series_states.append(observed_svg_series(page))
        if need_frames:
            frames.append(shot(page))
        page.wait_for_timeout(1200 if temporal else 410)
        final = gate.observed(page)
        surfaces.append(gate.surface_samples(page))
        if record_execution:record_observations.append(M.record_state(page,row,s["probe"]))
        if article:article_states.append(A.state(page,row,article))
        if nested:nested.snapshot(page)
        if svg_series_mode:svg_series_states.append(observed_svg_series(page))
        if need_frames:
            frames.append(shot(page))
    except (NamedUnverified,A.Rejected) as exc:
        raise Stop("action",str(exc)) from None
    except Error:
        raise Stop("action", "native_action_could_not_complete") from None
    finally:
        remote_form_attempt=end_form_watch()
    if remote_form_attempt:raise Stop("action","local_form_attempted_service_or_navigation")
    restored_doc=None;restored_note=None;restored_sidebar=None;reopen_at=None;sidebar_frames=[];sidebar_save_frames=[]
    restored_body_note=None;body_note_saved=[];body_note_reopened=[]
    try:
        gate.settled_preview(page)
        if categorized_note_receipt:
            try:categorized_note_receipt=categorized_note.retain(page,categorized_note_receipt)
            except categorized_note.Rejected as exc:raise Stop("result",str(exc)) from None
        if fixed_task_receipt:
            try:fixed_task_receipt=fixed_task.retain(page,fixed_task_receipt)
            except fixed_task.Rejected as exc:raise Stop("result",str(exc)) from None
        if task_lanes_receipt:
            try:task_lanes_receipt=task_lanes.retain(page,task_lanes_receipt)
            except task_lanes.Rejected as exc:raise Stop("result",str(exc)) from None
        if saved_document_receipt:
            # Prove the rest of this actual camera take in the same browser
            # context by reopening only its original immutable document.
            reopen_at=time.monotonic()
            restored_doc=gate.check_saved_document(page,saved_document_receipt)
            if need_frames:frames.append(shot(page))
            page.wait_for_timeout(145)
            if not saved_document.stable_after_reopen(page,restored_doc):
                raise gate.Rejection("result","saved_document_changed_after_reopen")
            if need_frames:frames.append(shot(page))
        if body_note_receipt:
            if need_frames:
                frames.append(shot(page))
                body_note_saved=[frames[0],frames[-1]]
            reopen_at=time.monotonic()
            restored_body_note=gate.check_body_note(page,body_note_receipt)
            if need_frames:frames.append(shot(page))
            page.wait_for_timeout(145)
            if not body_note.stable_after_reopen(page,restored_body_note):
                raise gate.Rejection("result","body_note_changed_after_reopen")
            if need_frames:
                frames.append(shot(page))
                body_note_reopened=[frames[0],frames[-1]]
        if note_sidebar_receipt:
            reopen_at=time.monotonic()
            sidebar_save_frames=list(frames)
            def sidebar_checkpoint():
                if need_frames:
                    frame=shot(page)
                    frames.append(frame);sidebar_frames.append(frame)
            restored_sidebar=gate.check_note_sidebar(page,note_sidebar_receipt,sidebar_checkpoint)
            # The earlier frame is pre-click, not the first complete result.
            # Capture a separate post-click frame before checking the hold.
            sidebar_checkpoint()
            page.wait_for_timeout(120)
            if not note_sidebar.stable_after_readback(page,restored_sidebar):
                raise gate.Rejection("result","note_sidebar_body_changed_after_readback")
            sidebar_checkpoint()
            if not negative:
                if restored_sidebar.get("selected") is not True:
                    raise gate.Rejection("result","note_sidebar_click_did_not_read_back")
                x,y,w,h=restored_sidebar["box"]
                actions[-1]["setupOnly"]=True
                actions.append({"op":note_sidebar.READBACK,"label":"Open saved note","probe":note_sidebar.PROBE,
                                "at":restored_sidebar["at"],"setupOnly":False,
                                "nativeControlROI":[(x+w*.5)/W,(y+h*.5)/H,w/W,h/H]})
        if note_collection_receipt:
            reopen_at=time.monotonic()
            restored_note=gate.check_note_collection(page,note_collection_receipt)
            if need_frames:frames.append(shot(page))
            page.wait_for_timeout(145)
            if not note_collection.stable_after_reopen(page,restored_note):
                raise gate.Rejection("result","note_card_changed_after_reopen")
            if need_frames:frames.append(shot(page))
    except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
    if dated:
        try:gate.position_dated_camera(page,dated_anchor,return_to_form=True)
        except gate.Rejection as e:raise Stop(e.stage,e.reason) from None
    from tools.committed_sort_import_proof import identity as sort_example_identity
    try:
        nested_proof=nested.output(frames,negative) if nested else {}
    except NamedUnverified as exc:
        raise Stop("action",str(exc)) from None
    article_proof=A.proof_output(article,*article_states,None,frames) if article and need_frames else {}
    return {"frames": frames, "surfaces": surfaces, "visible": [old, now, final], "actions": actions, "plan": live,
            **article_proof,**({"_articleExecution":article} if article and need_frames else {}),
            **nested_proof,**({"_namedCollection":nested} if nested else {}),
            **({"svgSeriesStates":svg_series_states} if svg_series_mode else {}),
            **({"recordExecution":record_execution,"recordObservations":record_observations,
                "surfaceFrames":[frames[0],frames[-2],frames[-1]] if need_frames else None} if record_execution else {}),
            "begin": began, "end": time.monotonic(),"calculationHistoryReceipt":calculation_history_receipt,"bodyNoteReceipt":body_note_receipt,"bodyNoteRetained":restored_body_note,"bodyNoteSaveFrames":body_note_saved,"bodyNoteRetainedFrames":body_note_reopened,"noteSidebarReceipt":note_sidebar_receipt,"noteSidebarRetained":restored_sidebar,"noteSidebarRetainedFrames":sidebar_frames,"noteSidebarSaveFrames":sidebar_save_frames,"noteCollectionReceipt":note_collection_receipt,"noteCollectionRetained":restored_note,"savedDocumentReceipt":saved_document_receipt,"savedDocumentRetained":restored_doc,"reopenAt":reopen_at,"pairedTableReceipt":paired_table_receipt,"keypadReceipt":keypad_receipt,"keypadBeforeCommitFrame":keypad_precommit,"typingProgress":typing_progress,"documentTitleReceipt":document_title_receipt,"richHeadingReceipt":rich_heading_receipt,"nativeDrop":native_drop,"workspaceMarkup":workspace,"sceneReceipt":native_raster,"rasterRangeReceipt":raster_range_receipt,
            "calendarBefore":calendar_before,"numericReceipt":numeric_receipt,"datedReceipt":dated,"intervalReceipt":interval_receipt,"paletteReceipt":palette_receipt,"emptyPaletteReceipt":empty_palette_receipt,"fragmentPaletteReceipt":fragment_palette_receipt,"gradientPositionReceipt":gradient_position_receipt,"emptyMarkdownReceipt":empty_markdown_receipt,"taskLanesReceipt":task_lanes_receipt,"fixedTaskReceipt":fixed_task_receipt,"categorizedNoteReceipt":categorized_note_receipt,"liveNumericReceipt":live_numeric_receipt,"liveTextReceipt":live_text_receipt,"dataReductionReceipt":data_reduction_receipt,"shadowReceipt":shadow_receipt,"filterReceipt":filter_receipt,"mergeGridReceipt":merge_grid_receipt,"tableSortReceipt":table_sort_receipt,"tableImportReceipt":table_import_receipt,
            "committedSortSample":sort_example_identity(getattr(page,"_studio_committed_sort_example",None)),
            "committedSortImport":getattr(page,"_studio_committed_sort_delivery",None),"textPreparation":getattr(page,"_studio_text_preparation",None),
            **({"surfaceFrames":[dated_anchor["frame"],frames[-2],frames[-1]]} if dated and need_frames else
               {"surfaceFrames":[pixel_start,frames[-2],frames[-1]]} if pixel_start else
               {"surfaceFrames":[pause_leadin["beforeClickFrame"],frames[-2],frames[-1]],"pauseLeadin":pause_leadin}
               if pause_leadin else {})}


def outcome_text(run, when=-1):
    return {v for v, _ in run["visible"][when]}


def shows(run, index, milestone):
    surface = milestone.get("surface")
    from tools.business_outcome import bound
    if not bound(surface):return False
    if surface.get('kind')==note_sidebar.KIND:
        return note_sidebar.shows(run,index,surface)
    if surface.get('kind')==categorized_note.KIND:
        receipt=run.get("categorizedNoteReceipt")
        return bool(receipt and index!=0 and not receipt["control"] and categorized_note.final_match(receipt,surface))
    if surface.get('kind')==fixed_task.KIND:
        receipt=run.get("fixedTaskReceipt")
        return bool(receipt and index!=0 and fixed_task.final_match(receipt,surface))
    if surface.get('kind')==task_lanes.KIND:
        receipt=run.get("taskLanesReceipt")
        return bool(receipt and index!=0 and not receipt["control"] and
                    task_lanes._delta(receipt["base"],receipt["live"],surface.get("laneKey"),False))
    if surface.get('kind')==empty_markdown.KIND:
        receipt=run.get("emptyMarkdownReceipt") or {}
        o=receipt.get("before" if index==0 else "viewed" if index==1 else "settled")
        return empty_markdown.state_at(o,surface)==surface.get("afterSig")
    if surface.get('kind')==gradient_position.KIND:
        receipt=run.get("gradientPositionReceipt") or {}
        return gradient_position.state_at(receipt.get("before" if index==0 else "after"))==surface.get("afterSig")
    if surface.get('kind')==fragment_palette.KIND:
        receipt=run.get("fragmentPaletteReceipt") or {}
        state=receipt.get("before" if index==0 else "first" if index==1 else "final")
        return fragment_palette.state_at(state,surface)==surface.get("afterSig")
    if surface.get('kind')==empty_palette.KIND:
        receipt=run.get("emptyPaletteReceipt") or {}
        o=receipt.get("before" if index==0 else "first" if index==1 else "final")
        return empty_palette.state_at(o,surface)==surface.get("afterSig")
    if surface.get('kind')==calculation_history.KIND:
        receipt=run.get("calculationHistoryReceipt") or {}
        state=receipt.get("before" if index==0 else "first" if index==1 else "final")
        return calculation_history.state_at(state,surface)==surface.get("afterSig")
    if surface.get('kind')==body_note.KIND:
        return body_note.shows(run,index,surface)
    if surface.get('kind')==note_collection.KIND:
        return note_collection.shows(run,index,surface)
    if surface.get('kind')==saved_document.KIND:
        return saved_document.shows(run,index,surface)
    if surface.get('kind')==paired_table.KIND:
        return paired_table.shows(run,index,surface)
    if surface.get('kind')=='native-svg-series':
        from tools.native_svg_series_proof import shows as svg_series_shows
        return svg_series_shows(run,index,surface)
    if surface.get('kind')=='native-workspace-article':
        from tools.nested_article_proof import state_at as article_state
        return index!=0 and article_state(run,surface)==surface.get("afterSig")
    if surface.get('kind')=='native-persisted-record':
        from tools.persisted_record_proof import state_at
        from tools.nested_record_proof import SCOPE as NAMED_SCOPE,state_at as named_state_at
        captured=run.get("recordObservations") or []
        identify=named_state_at if surface.get("scope")==NAMED_SCOPE else state_at
        return len(captured)==3 and identify(captured[index],surface)==surface.get("afterSig")
    if surface.get('kind')=='native-raster':
        from tools.raster_scene_proof import shows as raster_shows
        return raster_shows(run,index,surface)
    if surface.get('kind')=='native-calendar':
        from tools.native_calendar_proof import shows as calendar_shows
        return calendar_shows(run["surfaces"][index],surface)
    if surface.get('kind')=='native-typing-completion':
        from tools.native_typing_completion import visible_in
        return visible_in(run,index,surface)
    if surface.get('kind')=='native-merge-grid':
        from tools.native_merge_grid_proof import claim_replay
        return index!=0 and bool(surface.get('claimSig')) and claim_replay(run,surface)==surface['claimSig']
    if surface.get('kind')=='native-palette':
        # A random-generating tool repeats the observed action/invariant,
        # not the same RGB values. A still cannot prove that it generated.
        from tools.native_palette_proof import claim_replay
        return index!=0 and claim_replay(run,surface)==surface.get('claimSig') and bool(surface.get('claimSig'))
    if surface.get('kind')=='native-quiz':
        from tools.native_quiz_proof import shows as quiz_shows
        return quiz_shows(run,index,surface)
    if surface.get('kind')=='native-timer':
        from tools.native_timer_proof import shows as timer_shows
        return timer_shows(run,index,surface)
    if surface.get('kind')=='ink-canvas':
        from tools.ink_surface import state_matches
        return state_matches(run['surfaces'][index],surface)
    return gate.state_for(run["surfaces"][index],surface) == surface["afterSig"]


def result_layout(run, checked, text):
    if checked.get("surface"):
        region = checked.get("targetROI") or checked.get("resultROI")
        if not isinstance(region,(list,tuple)) or len(region)!=4:
            raise Stop("result","missing_native_graphic_region")
        return list(region)
    return logical_roi(run,text)


def named_object_link(run,prior):
    # Link real operations across different screen regions only when the prior
    # creation introduced the unique, accessible native control for this object.
    if not prior or not shows(run,0,prior) or len(run.get('plan',[]))!=1:return None
    live=run['plan'][0];row=live['row']
    if live['op'] not in ('toggle','select','adjust') or row.get('tag') not in ('input','select'):return None
    ops=prior.get('specs') or [];before=prior.get('beforeControls');after=prior.get('after_controls')
    if not isinstance(before,list) or not isinstance(after,list) or len(ops)<2 or not any(x['op'] in ('enter','click') for x in ops):return None
    names=[x['probe'] for x in ops if x['op']=='fill' and re.fullmatch(r'[A-Za-z][A-Za-z0-9 -]{5,60}',x['probe']) and ' ' in x['probe']]
    for name in names:
        contains=lambda r: bool(re.search(r'(?<![\w-])'+re.escape(name)+r'(?![\w-])',r.get('label',''),re.I))
        ident=lambda r: tuple(r.get(k,'') for k in ('tag','type','id','label'))
        if contains(row) and not any(contains(r) for r in before) and sum(ident(row)==ident(r) for r in after)==1:
            return 'newly_created_named_objects_own_native_control'
    return None

def continuity(run, prior, region, text, surface=None):
    if prior is None:
        return "pinned_verified_seed"
    if surface or prior.get("surface"):
        old = prior.get("surface") or {}
        if "native-table-import" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}; sample=old.get("sourceExample") or {}
            if (old.get("kind")=="native-table-import" and now.get("kind")=="native-table-sort" and
                old.get("key")==now.get("key") and old.get("buttonKey")==now.get("buttonKey") and
                sample.get("bindingSha256") and sample["bindingSha256"]==now.get("committedExampleBinding") and
                sample.get("rows")==now.get("beforeRows") and shows(run,0,prior)):
                return "same_imported_original_rows_reordered_in_the_same_native_table"
            return None
        if "native-text-metrics" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-text-metrics" and
                all(now.get(k)==old.get(k) for k in ("key","inputKey","resultKey","labelKey")) and
                now.get("probe")=="text-metrics:contrast" and old.get("probe")=="text-metrics:first" and
                old.get("afterSig")==now.get("beforeSig") and shows(run,0,prior)):
                return "same_text_metrics_update_for_a_new_example"
            return None
        if "native-live-text" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-live-text" and
                all(now.get(k)==old.get(k) for k in ("key","inputKey","resultKey","labelKey")) and
                now.get("probe")=="live-text:contrast" and old.get("probe")=="live-text:first" and
                old.get("afterSig")==now.get("beforeSig") and shows(run,0,prior)):
                return "same_native_output_transforms_a_new_example"
            return None
        if "native-live-numeric" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-live-numeric" and
                now.get("key")==old.get("key") and now.get("resultKey")==old.get("resultKey") and
                now.get("probe")=="live-numeric:contrast" and old.get("probe")=="live-numeric:first" and
                old.get("afterSig")==now.get("beforeSig") and shows(run,0,prior)):
                return "same_live_readout_follows_a_new_native_setting"
            return None
        if "native-palette" in ((surface or {}).get("kind"),old.get("kind")):
            from tools.native_palette_proof import claim_at,state_at
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-palette" and now.get("key")==old.get("key") and
                now.get("probe")=="palette:resize" and old.get("probe")=="palette:generate" and
                old.get("claimStateSig")==now.get("beforeClaimSig")==claim_at(run["surfaces"][0],old)):
                # The actual continuous shot must keep the identical native
                # starting palette, not just its shape; independent trial
                # runs can contain different generated RGB values.
                if prior.get("actual") is not None and state_at(run["surfaces"][0],old)!=old.get("afterSig"):
                    return None
                return "same_native_palette_values_precede_a_real_count_transition"
            return None
        if "native-interval-chart" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-interval-chart" and
                    all(now.get(k)==old.get(k) for k in ("key","name","startIndex"))
                    and now.get("probe")=="interval:extend" and old.get("probe")=="interval:create" and
                    old.get("afterSig")==now.get("beforeSig") and shows(run,0,prior)):
                return "same_named_native_task_keeps_start_and_extends_its_actual_bar"
            return None
        if "native-pixel-grid" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-pixel-grid" and
                    now.get("key")==old.get("key") and now.get("inputKey")==old.get("inputKey") and now.get("probe")=="grid:accent"
                    and old.get("probe")=="grid:outline" and
                    old.get("afterSig")==now.get("beforeSig") and shows(run,0,prior)):
                from tools.native_pixel_grid_proof import mark_at
                mark=mark_at(run["surfaces"][0],old)
                if mark and all(mark_at(run["surfaces"][i],old)==mark for i in (1,2)):
                    return "same_native_pixel_canvas_keeps_outline_after_the_accent"
            return None
        if "native-dated-record" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-dated-record" and
                    all(now.get(k)==old.get(k) for k in ("key","unit","datedFormKey")) and
                    now.get("date")!=old.get("date") and old.get("afterSig")==now.get("beforeSig")
                    and now.get("beforeSig")!=now.get("afterSig") and shows(run,0,prior)):
                return "same_native_history_retains_the_first_synthetic_record"
            return None
        if "native-numeric-panel" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (now.get("kind")==old.get("kind")=="native-numeric-panel" and
                    all(now.get(k)==old.get(k) for k in ("key","slot","label","calculatorKey")) and
                    now.get("probe")!=old.get("probe") and old.get("afterSig")==now.get("beforeSig")
                    and now.get("beforeSig")!=now.get("afterSig") and shows(run,0,prior)):
                return "same_calculator_with_a_single_changed_example_input"
            return None
        if "native-data-reduction" in ((surface or {}).get("kind"),old.get("kind")):
            now=surface or {}
            if (old.get("kind")==now.get("kind")=="native-data-reduction"
                and old.get("probe")=="import" and now.get("probe")=="deduplicate"
                and old.get("key")==now.get("key") and bool(old.get("sourceSampleSha256"))
                and old.get("sourceSampleSha256")==now.get("sourceSampleSha256")
                and old.get("datasetFingerprint")==now.get("datasetFingerprint")
                and old.get("afterSig")==now.get("beforeSig") and now.get("beforeSig")!=now.get("afterSig")
                and shows(run,0,prior)):
                return "same_original_table_with_duplicate_rows_removed"
            return None
        if "native-raster" in ((surface or {}).get("kind"),old.get("kind")):
            from tools.raster_scene_proof import linked as same_raster
            return "same_native_imported_image_changed_in_place" if same_raster(run,old,surface) else None
        if "native-calendar" in ((surface or {}).get("kind"),old.get("kind")):
            from tools.native_calendar_proof import linked as same_event
            return "same_native_calendar_date_retained_event_for_readback" if same_event(old,surface) and shows(run,0,prior) else None
        if "native-quiz" in ((surface or {}).get("kind"),old.get("kind")):
            from tools.native_quiz_proof import linked as same_quiz
            return "same_public_quiz_advanced_to_a_distinct_native_question" if same_quiz(run,old,surface) else None
        if "native-timer" in ((surface or {}).get("kind"),old.get("kind")):
            from tools.native_timer_proof import linked as same_timer
            return "same_native_clock_started_advanced_then_held" if same_timer(run,old,surface) else None
        if ((surface or {}).get("kind")=="ink-canvas" or old.get("kind")=="ink-canvas"):
            if ((surface or {}).get("kind")==old.get("kind")=="ink-canvas"
                    and old.get("key")==surface.get("key") and old.get("inkPath")!=surface.get("inkPath") and shows(run,0,prior)):
                from tools.ink_surface import mark_at
                keep=mark_at(run["surfaces"][0],old)
                if keep and all(mark_at(run["surfaces"][i],old)==keep for i in (1,-1)):
                    return "second_stroke_on_same_canvas_preserved_first_stroke"
            return None
        if ((surface or {}).get("kind")==old.get("kind")=="inventory" and
            old.get("key")==surface.get("key") and old.get("afterSig")==surface.get("beforeSig") and
            surface.get("afterSig")!=surface.get("beforeSig") and shows(run,0,prior)):
            return "same_native_inventory_item_count_changed"
        if (surface and old.get("key")==surface.get("key") and old.get("kind")==surface.get("kind")
                and old.get("afterSig")==surface.get("beforeSig") and surface.get("beforeSig")!=surface.get("afterSig")
                and shows(run,0,prior)):
            return "same_native_component_continues_prior_verified_state"
        return named_object_link(run,prior)
    # Proximity of novel text is not identity or continuity.
    return None


def reapply(page, milestones, frames=False, raster_state=None):
    for m in milestones:
        visual=(m.get("surface") or {}).get("kind") in ("native-raster","native-palette","native-merge-grid")
        # Replaying a prefix also needs its original screenshots when a
        # backed raster state is the thing being carried into the next shot.
        bio = one_group(page, m["specs"], need_frames=frames or visual)
        if not shows(bio,1,m) or not shows(bio,-1,m) or shows(bio,0,m):
            raise Stop("result", "verified_prefix_did_not_replay")
        if raster_state is not None and (m.get("surface") or {}).get("kind")=="native-raster":
            from tools.raster_scene_proof import present
            raster_state["native"]=present(bio,m)
    return controls(page)


def logical_roi(run, text):
    rects = [r for t, r in run["visible"][-1] if t == text]
    if not rects:
        raise Stop("result", "verified_result_text_no_longer_visible")
    x, y, w, h = max(rects, key=lambda r: r[2] * r[3])
    return [(x + w/2)/W, (y + h/2)/H, w/W, h/H]


def linked(before, previous, result_roi, updated, old_text):
    if previous is None:
        return "pinned_verified_seed"
    if old_text == updated or old_text not in before:
        return None
    x, y, w, h = previous
    u, v, b, a = result_roi
    if abs(x-u) <= max(.12, (w+b)/2+.035) and abs(y-v) <= max(.10, (h+a)/2+.04):
        return "same_visible_result_region_from_previous_state"
    return None


_DANGEROUS_ROUTING=frozenset(("blocked_active_route","blocked_websocket","blocked_popup","blocked_dialog"))
def routing_hard(samples):
    return any(any(r.get(k,0) for k in _DANGEROUS_ROUTING) for r in samples)
def routing_clean(samples):
    return bool(samples) and all(not any(n for k,n in r.items() if k.startswith("blocked_") or k in ("page_error","asset_error")) for r in samples)

def article_reopen(page,run):
    from tools import nested_article_action as A
    receipt=run.pop("_articleExecution",None)
    if receipt is not None:
        try:
            page._studio_check_retained_state()
            gate.observed(page)
            run["nestedArticle"]["retained"]=A.state(page,run["plan"][0]["row"],receipt,reopened=True)
        except A.Rejected as exc:
            raise Stop("result",str(exc)) from None


def attempt(browser, snapshot, entry, prefix, specs, required=None, *, exploration_deadline=None, audit=None):
    runs = []
    candidates = None
    for mode in (True, False, False):
        if exploration_deadline is not None and time.monotonic()>exploration_deadline-5:
            raise Stop("capture","bounded_seed_exploration_time_exhausted")
        with session(browser, snapshot, entry) as (p, requests):
            try:
                previous={}
                reapply(p, prefix,raster_state=previous)
                sample = one_group(p, specs, negative=mode)
                if previous.get("native"):sample["previousRaster"]=previous["native"]
                if sample.get("nestedArticle"):
                    article_reopen(p,sample)
                    sample["retained"]=[];sample["alternate"]=None
                    if not mode:candidates=[];candidate_form_routes=[]
                elif sample.get("savedDocumentRetained") or sample.get("noteCollectionRetained") or sample.get("noteSidebarRetained") or sample.get("bodyNoteRetained") or sample.get("calculationHistoryReceipt") or sample.get("emptyPaletteReceipt") or sample.get("fragmentPaletteReceipt") or sample.get("gradientPositionReceipt") or sample.get("emptyMarkdownReceipt") or sample.get("taskLanesReceipt") or sample.get("fixedTaskReceipt") or sample.get("categorizedNoteReceipt"):
                    sample["retained"]=[];sample["alternate"]=None
                    if not mode:candidates=[];candidate_form_routes=[]
                elif not mode:
                    candidates = controls(p)
                    candidate_form_routes=gate.native_form_plans(p,candidates)
                    if nested:=sample.pop("_namedCollection",None):
                        from tools.local_named_collection_flow import Unverified as NamedUnverified
                        try:
                            sample["recordRetained"]=nested.retained(p,gate.monitor_form_requests,gate.observed)
                        except NamedUnverified as exc:
                            raise Stop("action",str(exc)) from None
                        sample["retained"]=[];sample["alternate"]=None
                    elif sample.get("recordExecution"):
                        from tools import modal_record_action as M
                        sample["recordRetained"]=M.retained(p,sample["plan"][0]["row"],sample["recordExecution"])
                        sample["retained"]=[];sample["alternate"]=None
                    elif gate.inventory_actions(sample["plan"]):
                        candidate_form_routes=gate.inventory_quantity_plans(p,candidates)+candidate_form_routes
                        sample["inventoryRetained"]=gate.inventory_retained(p,sample["plan"])
                        sample["retained"]=[];sample["alternate"]=None
                    else:
                        sample["retained"]=gate.retention_if_needed(p,sample["surfaces"],sample["plan"])
                        sample["alternate"]=gate.alternate_fields(p,sample["plan"]) if not sample["retained"] else None
            finally:
                if audit is not None:audit.append(dict(requests))
            sample["routing"] = dict(requests)
            if routing_hard([sample["routing"]]):
                raise Stop("action","narrative_rejected_unsafe_route_attempt")
            runs.append(sample)
    control, real, replay = runs
    older=(prefix[-1].get("surface") or {}) if prefix else {}
    observed, count = gate.verify(control,real,replay,real["plan"],ink_prior=older if older.get("kind")=="ink-canvas" else None,
                                  raster_prior=older if older.get("kind")=="native-raster" else None,
                                  quiz_prior=older if older.get("kind")=="native-quiz" else None,
                                  calendar_prior=older if older.get("kind")=="native-calendar" else None,
                                  pixel_prior=older if older.get("kind")=="native-pixel-grid" else None,
                                  interval_prior=older if older.get("kind")=="native-interval-chart" else None,
                                  palette_prior=older if older.get("kind")=="native-palette" else None,
                                  live_numeric_prior=older if older.get("kind")=="native-live-numeric" else None,
                                  live_text_prior=older if older.get("kind")=="native-live-text" else None,
                                  text_metrics_prior=older if older.get("kind")=="native-text-metrics" else None,
                                   shadow_prior=older if older.get("kind")=="native-box-shadow" else None,
                                   filter_prior=older if older.get("kind")=="native-collection-filter" else None)
    from tools.business_outcome import bound
    if not observed or not bound(observed.get("surface")):
        failure=gate.rejection_after_replay(*[dict(r,errors={"page_error":r.get("routing",{}).get("page_error",0)}) for r in (control,real,replay)])
        raise Stop("result", failure or "step_has_no_repeatable_non_echo_result_" + str(count))
    expected = set(required) if required is not None else set(observed["matched"])
    choices=[v for v in observed["matched"] if v in expected]
    if not choices:
        raise Stop("result", "initial_trial_result_did_not_replay")
    surface=observed.get("surface");last=prefix[-1] if prefix else None
    for text in choices:
        roi=result_layout(real,observed,text)
        linkage=continuity(real,last,roi,text,surface)
        if linkage and (not last or continuity(replay,last,roi,text,surface)):break
    else:raise Stop("result", "new_state_not_linked_to_previous_visible_outcome")
    return {"specs": specs, "text": text, "surface": surface, "roi": roi, "effect": observed["region"],
            "pixels": observed["pixels"], "linkage": linkage, "control": control,
            "replica": replay["frames"][-1][1], "independentPositiveRun": replay,
            "recordRetainedPair":[real.get("recordRetained") or (real.get("nestedArticle") or {}).get("retained"),
                                  replay.get("recordRetained") or (replay.get("nestedArticle") or {}).get("retained")],
            "inventoryRetainedPair": [real.get("inventoryRetained"),replay.get("inventoryRetained")],
            "retainedPair": [real.get("retained",[]),replay.get("retained",[])], "alternatePair":[real.get("alternate"),replay.get("alternate")], "after_controls": candidates, "after_form_plans":candidate_form_routes, "routing": [r["routing"] for r in runs]}


def signature(specs):
    return tuple((s["op"], s["label"], s["probe"]) for s in specs)


def next_plans(available, prefix, seed_before, avoid=(), forms=()):
    initial={(p.get("tag"),p.get("type"),p.get("id"),p.get("label")) for p in seed_before}
    values=[s["probe"].strip().casefold() for s in prefix[-1]["specs"] if s["op"]=="fill" and len(s["probe"].strip())>=4]
    def target_priority(q):
        label=q.get("label","").casefold()
        direct=any(v in label for v in values)
        new=(q.get("tag"),q.get("type"),q.get("id"),q.get("label")) not in initial
        return (not direct,not new,q["i"])
    ordered=sorted(available,key=target_priority)
    schedule = [to_specs(p) for p in [*forms,*gate.plans(ordered)]]
    def was_tried(p):
        # The other established input vector for this exact bound calculator
        # remains a distinct replay candidate; never repeat either identical spec.
        if len(p)==1 and p[0]["op"] in ("numeric_panel","dated_record","pixel_grid"):return False
        return (tuple(s["op"] for s in p),p[-1]["label"]) in avoid
    schedule = [p for p in schedule if not was_tried(p)]
    used_dates={old["specs"][-1]["probe"] for old in prefix if old["specs"][-1]["op"]=="dated_record"}
    used_pixels={old["specs"][-1]["probe"] for old in prefix if old["specs"][-1]["op"]=="pixel_grid"}
    if used_pixels:
        schedule=[p for p in schedule if p[-1]["op"]!="pixel_grid" or p[-1]["probe"] not in used_pixels]
    if used_dates:
        # Do not upsert the first synthetic date while trying to show a
        # second added record; the linked test requires retaining both.
        schedule=[p for p in schedule if p[-1]["op"]!="dated_record" or p[-1]["probe"] not in used_dates]
    known = {s["label"] for s in seed_before}
    prior = {signature(p["specs"]) for p in prefix}
    seed_label = prefix[-1]["specs"][-1]["label"]
    # New state controls first, then re-use the same transformation on a
    # different generic value, then alternatives. Stable UI order breaks ties.
    def rank(plan):
        last = plan[-1]
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-table-import" and len(plan)==1 and last['op']=='table_sort_step'):return -16
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-text-metrics" and len(plan)==1
                and last["op"]=="text_metrics_step" and last["probe"]=="text-metrics:contrast"):return -14
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-live-text" and len(plan)==1
                and last["op"]=="live_text_step" and last["probe"]=="live-text:contrast"):return -13
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-live-numeric" and len(plan)==1
                and last["op"]=="live_numeric_step" and last["probe"]=="live-numeric:contrast"):return -12
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-palette" and len(plan)==1
                and last["op"]=="palette_step" and last["probe"]=="palette:resize"):return -11
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-interval-chart" and len(plan)==1
                and last["op"]=="interval_task" and last["probe"]=="interval:extend"):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-pixel-grid" and len(plan)==1
                and last["op"]=="pixel_grid" and last["probe"]=="grid:accent"):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-dated-record" and len(plan)==1
                and last["op"]=="dated_record" and last["probe"]!=prefix[-1]["specs"][-1]["probe"]):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-numeric-panel" and len(plan)==1
                and last["op"]=="numeric_panel" and last["probe"]!=prefix[-1]["specs"][-1]["probe"]):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-raster" and len(plan)==1
                and last["op"]=="raster_scene" and last["probe"] in ("raster:grayscale","raster:brightness")):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-timer" and len(plan)==1
                and last["op"]=="timer_transport" and last["probe"]=="timer:pause"):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-calendar" and len(plan)==1
                and last["op"]=="calendar_step" and last["probe"]=="calendar:day"):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-quiz" and 2<=len(plan)<=3
                and last["op"]=="quiz_step" and last["probe"]=="quiz:next"):return -10
        if ((prefix[-1].get("surface") or {}).get("kind")=="native-board" and len(plan)==1 and last["op"]=="board_play" and last["probe"]=="board:turn"):return -8
        if ((prefix[-1].get("surface") or {}).get("kind")=="markup-preview" and len(plan)==1 and last["op"] in ("fill_markup","drop_markup","fill_native_markup","workspace_markup") and last["probe"]!=prefix[-1]["specs"][-1]["probe"]):return -5
        if ((prefix[-1].get("surface") or {}).get("kind")=="ink-canvas" and len(plan)==1
                and last["op"]=="ink" and last["probe"]!=prefix[-1]["specs"][-1]["probe"]):return -6
        if (prefix[-1].get("surface") or {}).get("evidence")=="known_synthetic_rows_with_native_cell_pixels" and re.search(r"filter|search|sort|筛选|过滤|搜索|排序",last["label"],re.I) and last["op"] in ("fill","select","click"):return -4
        if (prefix[-1].get("surface") or {}).get("kind")=="native-field" and len(plan)==1 and last["op"]=="fill" and last["label"]==seed_label:return -2
        if values and any(v in last["label"].casefold() for v in values) and last["op"] in ("click","toggle","select","adjust"):return -1
        if last["label"] not in known and last["op"] in ("click","toggle","select","adjust"):
            return 0
        if len(plan) > 1 and last["label"] == seed_label:
            return 1
        if last["op"] == "click":
            return 2
        if last["op"] == "select":
            return 3
        if len(plan) > 1:
            return 4
        return 5
    choices = [p for p in schedule if signature(p) not in prior]
    unique = {}
    for p in sorted(choices, key=rank):
        unique.setdefault(signature(p), p)
    best=list(unique.values())[:4]
    # A real repeated control may transform an existing state again. It cannot
    # count unless distinct output and the same causal component are certified.
    repeat=next((p for p in schedule if signature(p)==signature(prefix[-1]["specs"])),None)
    if repeat and any(s["op"]=="adjust" for s in repeat):best.append(repeat)
    elif len(unique)>4:best.append(list(unique.values())[4])
    return best


class Continuity:
    """Timestamp actual Chromium rasters. No repeated source films or synthesized frames."""
    def __init__(self, page):
        self.page = page
        self.cdp = None
        self.native = []
        self.issues = []
        self.last = 0.

    def __enter__(self):
        from playwright.sync_api import Error
        try:
            self.cdp = self.page.context.new_cdp_session(self.page)
            def frame(event):
                try:
                    got = time.monotonic()
                    if got - self.last >= .032 and len(self.native) < 100:
                        # Width/height are verified before writing any evidence.
                        self.native.append((got, base64.b64decode(event["data"])))
                        self.last = got
                finally:
                    try:
                        self.cdp.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
                    except Error:
                        pass
            self.cdp.on("Page.screencastFrame", frame)
            self.cdp.send("Page.startScreencast", dict(format="jpeg", quality=92,
                        maxWidth=W, maxHeight=H, everyNthFrame=1))
        except Error:
            self.issues.append("cdp_screencast_unavailable")
        return self

    def __exit__(self, *ignored):
        if self.cdp is not None:
            from playwright.sync_api import Error
            try:
                self.cdp.send("Page.stopScreencast")
            except Error:
                self.issues.append("cdp_screencast_stop_unavailable")


def final_capture(browser, snapshot, entry, prefix, deadline=None):
    saved = []
    failed = None
    with session(browser, snapshot, entry) as (p, requests):
        with Continuity(p) as recording:
            for m in prefix:
                try:
                    if deadline is not None and time.monotonic()>deadline-5:
                        raise Stop("capture","bounded_final_capture_time_exhausted")
                    expected=m.get("surface") or {}
                    pause_camera=(expected if expected.get("kind")=="native-timer" and
                                  expected.get("phase")=="timer:pause" and expected.get("transport") is None else None)
                    actual = one_group(p, m["specs"], camera_timer_pause=pause_camera)
                    if actual.get("nestedArticle"):article_reopen(p,actual)
                    if saved and (saved[-1].get("surface") or {}).get("kind")=="native-raster":
                        from tools.raster_scene_proof import present
                        prev=present(saved[-1]["actual"],saved[-1])
                        if prev:actual["previousRaster"]=prev
                    if routing_hard([requests]):
                        raise Stop("action","narrative_rejected_unsafe_route_attempt")
                    if not shows(actual,1,m) or not shows(actual,-1,m) or shows(actual,0,m):
                        raise Stop("result", "recording_did_not_reproduce_verified_business_result")
                    # Independent re-open witnesses never enter the continuous recording.
                    ra,rb=m.get("retainedPair",([],[]))
                    aa,ab=m.get("alternatePair",(None,None))
                    older=(saved[-1].get("surface") or {}) if saved else {}
                    replica=m.get("independentPositiveRun")
                    if not isinstance(replica,dict) or replica is actual:
                        raise Stop("capture","independent_positive_recording_witness_missing")
                    wa,wb=m.get("inventoryRetainedPair",(None,None))
                    rca,rcb=m.get("recordRetainedPair",(None,None))
                    # The final live camera is matched against a distinct
                    # positive replay, never a second copy of its own frames.
                    # Independent re-open witnesses stay outside the film.
                    check, _ = gate.verify(m["control"],dict(actual,retained=ra,alternate=aa,inventoryRetained=wa,recordRetained=rca),
                                          dict(replica,retained=rb,alternate=ab,inventoryRetained=wb,recordRetained=rcb),
                                          actual["plan"],ink_prior=older if older.get("kind")=="ink-canvas" else None,
                                          raster_prior=older if older.get("kind")=="native-raster" else None,
                                          quiz_prior=older if older.get("kind")=="native-quiz" else None,
                                          calendar_prior=older if older.get("kind")=="native-calendar" else None,
                                  pixel_prior=older if older.get("kind")=="native-pixel-grid" else None,
                                  interval_prior=older if older.get("kind")=="native-interval-chart" else None,
                                  palette_prior=older if older.get("kind")=="native-palette" else None,
                                  live_numeric_prior=older if older.get("kind")=="native-live-numeric" else None,
                                  live_text_prior=older if older.get("kind")=="native-live-text" else None,
                                  text_metrics_prior=older if older.get("kind")=="native-text-metrics" else None,
                                   shadow_prior=older if older.get("kind")=="native-box-shadow" else None,
                                   filter_prior=older if older.get("kind")=="native-collection-filter" else None)
                    if not check or m["text"] not in check["matched"]:
                        raise Stop("result", "recording_did_not_preserve_positive_vs_negative_visual_proof")
                    layout = result_layout(actual,check,m["text"])
                    last_m = saved[-1] if saved else None
                    relationship = continuity(actual,last_m,layout,m["text"],check.get("surface"))
                    if not relationship:
                        raise Stop("result", "recording_lost_previous_state_link")
                    saved.append({**m, "actual": actual, "roi": layout, "effect": check["region"],
                                  "surface":check.get("surface"),"pixels": check["pixels"], "linkage": relationship})
                except (Stop, gate.Rejection) as why:
                    failed = {"stage": why.stage, "reason": why.reason}
                    break
        routing = dict(requests)
    return saved, recording.native, recording.issues, failed, routing


def image_write(p, data):
    try:gate.media_budget.enough_for(p.parent,len(data)+20000)
    except ValueError:raise Stop("capture","c_disk_reserve_prevented_extra_native_image") from None
    with p.open("xb") as f:
        f.write(data)
    return {"file": p.name, "sha256": hashlib.sha256(data).hexdigest()}


def before_value(run,roi):
    # Record only an existing visible text node in the same native result area.
    # Always leave the state unknown rather than borrowing a neighboring title.
    cx,cy,w,h=roi;x0,y0,x1,y1=cx-w/2,cy-h/2,cx+w/2,cy+h/2
    found=[]
    for text,box in run["visible"][0]:
        x,y,r,b=box[0]/W,box[1]/H,box[2]/W,box[3]/H
        if not 1<len(text)<125 or gate.SECRET.search(text):continue
        area=max(0,min(x1,x+r)-max(x0,x))*max(0,min(y1,y+b)-max(y0,y))
        overlap=area/max(.000001,min(w*h,r*b))
        if overlap>=.64 and abs(y+b/2-cy)<max(.05, .55*(h+b)):found.append((overlap,-abs(y+b/2-cy),text))
    return max(found)[-1] if found else None

def control_roi(row):
    x, y, w, h = row["box"]
    return [(x + w/2)/W, (y + h/2)/H, w/W, h/H]


def emit(out, steps, native, report):
    from PIL import Image
    if not steps:
        return
    explicit = {t: (t, data, "screenshot") for m in steps for t, data in m["actual"]["frames"]}
    origin, stop = min(explicit), max(explicit)
    def sec(t):
        return round(max(0., t - origin), 6)
    merged = dict(explicit)
    for t, img in native:
        if len(merged) >= 135:
            break
        if origin + .018 < t < stop - .018 and not any(abs(t-s) < .01 for s in explicit):
            with Image.open(io.BytesIO(img)) as picture:
                if picture.size != (W, H):
                    continue
            merged[t] = (t, img, "cdp")
    frames = [merged[t] for t in sorted(merged)]
    if not (1 < len(frames) <= 135 and sum(len(buf) for _, buf, _ in frames) <= 28 * 1024**2
            and all(len(buf) <= 3_500_000 for _, buf, _ in frames)):
        raise Stop("result", "continuous_clip_over_local_media_budget")
    lookup = {stamp: i for i, (stamp, _, _) in enumerate(frames)}
    filename = "take00.clip"
    media = out / filename
    # All frames are already in memory: reserve true bytes for the evidence and
    # replays before the first byte is published. Do not lower content gates.
    extra=sum(len(m['control']['frames'][-1][1])+len(m['replica']) for m in steps)
    try:gate.media_budget.enough_for(out,sum(len(buf) for _,buf,_ in frames)+extra+len(steps[-1]['actual']['frames'][-1][1])+300000)
    except ValueError:raise Stop("capture","c_disk_reserve_prevented_evidence_bundle") from None
    with zipfile.ZipFile(media, "x", compression=zipfile.ZIP_STORED) as z:
        for i, (_, data, _) in enumerate(frames):
            z.writestr(f"{i}.jpg", data)
    source = hash_path(media)
    report["clip"] = {
        "file": filename, "sha256": source,
        "times": [round((t-origin)/(stop-origin), 7) for t, _, _ in frames],
        "seconds": [sec(t) for t, _, _ in frames],
        "frameSources": [s for _, _, s in frames],
        "totalNativeIntermediateFrames": sum(k == "cdp" for _, _, k in frames),
    }
    report["steps"] = []
    for i, m in enumerate(steps):
        a = m["actual"]
        begin, end = a["frames"][0][0], a["frames"][-1][0]
        primary_action = a["actions"][-1]["at"]
        region = (a["actions"][-1]["nativeControlROI"] if a.get("savedDocumentReceipt") or a.get("noteCollectionReceipt") or a.get("noteSidebarReceipt") or a.get("bodyNoteReceipt") or a.get("calculationHistoryReceipt") or a.get("emptyPaletteReceipt") or a.get("fragmentPaletteReceipt") or a.get("gradientPositionReceipt") or a.get("taskLanesReceipt") or a.get("fixedTaskReceipt") or a.get("categorizedNoteReceipt") or a.get("pairedTableReceipt") or a.get("recordExecution") or a.get("nestedArticle") or a.get("documentTitleReceipt") or a.get("richHeadingReceipt")
                  else control_roi(a["plan"][-1]["row"]))
        control = image_write(out / ("control-step%02d.jpg" % i), m["control"]["frames"][-1][1])
        replay = image_write(out / ("replay-step%02d.jpg" % i), m["replica"])
        temporal=(m.get("surface") or {}).get("kind")=="native-timer"
        timer_observations=([next(v['display'] for v in group
                                  if v.get('kind')=='native-timer' and v.get('key')==m['surface']['key'])
                             for group in a["surfaces"]] if temporal else [])
        report["steps"].append({
            "id": i, "demoInputs": [{"name":n,"sha256":h,"source":"launchkit-synthetic"} for (n,_),h in zip(paired_table.PAIR,paired_table.DIGESTS)]
                       if a.get("pairedTableReceipt") else [gate.local_samples.dataset(act["probe"])["identity"] for act in a["actions"] if act["op"] in gate.SAMPLE_OPS], "actions": [{k:v for k,v in a1.items() if k != "at"} | {"atSec": sec(a1["at"])}
                                  for a1 in a["actions"]],
            "beginSec": sec(begin), "actionSec": sec(primary_action),
            "firstResultSec": sec(a["frames"][-2][0]), "resultSec": sec(end), "endSec": sec(end),
            "beginFrameIndex": lookup[begin], "resultFrameIndex": lookup[end], "endFrameIndex": lookup[end],
            "control": region, "point": region[:2], "resultROI": m["roi"], "effect": m["effect"],
            "visibleBefore": before_value(a,m["roi"]) if not m.get("surface") else (m["surface"].get("before") or {}).get("value") if m["surface"].get("kind")=="native-field" else m["surface"].get("originalHeading") if m["surface"].get("kind") in ("native-document-title-preview","native-rich-heading-preview") else None, "visibleResult": m["text"], "resultKind": (m.get("surface") or {}).get("kind","native-text"),
            "resultIsLiteralText": not bool(m.get("surface")) or (m.get("surface") or {}).get("literalText") is True, "surface": m.get("surface"), "pixels": m["pixels"], "linkage": m["linkage"],
            "rawCDPFrames": sum(begin < t < end and k == "cdp" for t, _, k in frames),
            **({"builtInRasterInput":a["sceneReceipt"]} if a.get("sceneReceipt") else {}),
            **({"pairedResultRevealSec":sec(a["pairedTableReceipt"]["resultReveal"]["at"])}
               if (a.get("pairedTableReceipt") or {}).get("resultReveal") else {}),
            **({"nativeSaveReadback":{"reopenAtSec":sec(a["reopenAt"]),"sameEntry":True,"sameBrowserContext":True}}
                if a.get("savedDocumentRetained") or a.get("noteCollectionRetained") or a.get("noteSidebarRetained") or a.get("bodyNoteRetained") else {}),
**({"nativeClockObserved":timer_observations,
                "clockClaimBasis":"three same-session original digit regions and an independent time-based hover control"} if temporal else {}),
            "proof": {"independentReplays": 2,
                      **({"negativePlainTextInSameViewDidNotProduceHeading":True} if a.get("emptyMarkdownReceipt") else
                         {"negativeHoverFocusDidNotProduceResult":True}),
                      "controlFrame": control, "replayFrame": replay, "routing": m["routing"], "separateReopenWitnesses":2 if a.get("savedDocumentRetained") or a.get("noteCollectionRetained") or a.get("noteSidebarRetained") or a.get("bodyNoteRetained") or a.get("taskLanesReceipt") or a.get("fixedTaskReceipt") or a.get("categorizedNoteReceipt") else sum(bool(v) for v in m.get("recordRetainedPair" if (m.get("surface") or {}).get("kind") in ("native-persisted-record","native-workspace-article") else
                                          "inventoryRetainedPair" if (m.get("surface") or {}).get("kind")=="inventory" else "retainedPair",[])),
                        "separateLiveReplayMatchedContinuousTake":True, "separateCounterfactualProbes":sum(bool(v) for v in m.get("alternatePair",[])) if (m.get("surface") or {}).get("kind")=="native-field" else 0},
        })
        if a.get("pauseLeadin"):
            lead=a["pauseLeadin"];pre_t,pre_frame=lead["beforeClickFrame"]
            if not begin<pre_t<primary_action or not begin in explicit or explicit[pre_t][1]!=pre_frame:
                raise Stop("capture","timer_before_click_frame_not_original")
            report["steps"][-1]["nativeClockPauseLeadin"]={
                "beforeSeconds":lead["baselineSeconds"],"immediatelyBeforeClickSeconds":lead["beforeClickSeconds"],
                "immediatelyBeforeClickIndex":lookup[pre_t],"immediatelyBeforeClickSec":sec(pre_t),
                "immediatelyBeforeClickSha256":hashlib.sha256(pre_frame).hexdigest(),
            }
        if a.get("bodyNoteRetained") and a.get("bodyNoteSaveFrames"):
            t,data=a["bodyNoteSaveFrames"][-1]
            if (t not in explicit or explicit[t][1]!=data or not primary_action<t<a["reopenAt"]):
                raise Stop("result","body_note_original_save_frame_not_bound")
            report["steps"][-1]["nativeSaveReadback"]["savedFrame"]={
                "index":lookup[t],"sec":sec(t),"sha256":hashlib.sha256(data).hexdigest()}
        if len(steps)==1 and a.get("noteSidebarRetained") and a.get("noteSidebarSaveFrames") and a.get("noteSidebarRetainedFrames"):
            sb=a["noteSidebarSaveFrames"]
            read=a["noteSidebarRetainedFrames"][0]
            save=a["actions"][-2]["at"]
            before_save=next((f for f in reversed(sb) if a["actions"][1]["at"]<f[0]<save),None)
            if before_save and save<sb[-1][0]<a["reopenAt"]<read[0]<primary_action:
                points={"beforeSave":before_save,"saved":sb[-1],"reopened":read}
                if all(t in explicit and explicit[t][1]==data for t,data in points.values()):
                    report["steps"][-1]["nativeSaveReadback"]["cameraFrames"]={
                        k:dict(index=lookup[t],sec=sec(t),sha256=hashlib.sha256(data).hexdigest())
                        for k,(t,data) in points.items()}
    report.update(sameSession=True)
    last = report["steps"][-1]
    last_buf = steps[-1]["actual"]["frames"][-1][1]
    report["resultFrame"] = {
        **image_write(out / "native-result.jpg", last_buf), "index": last["resultFrameIndex"],
        "visibleResult": last["visibleResult"], "resultROI": last["resultROI"],
    }
    first = report["steps"][0]
    row = {"id": 0, "file": filename, "times": report["clip"]["times"], "hash": source,
           "point": first["point"], "control": first["control"], "effect": last["effect"],
           "op": first["actions"][-1]["op"], "kind": "single-browser-narrative",
           "label": first["actions"][-1]["label"], "value": first["actions"][-1]["probe"],
           "pixels": last["pixels"], "purpose": "One native browser flow with observed results",
           "proved": True, "before": "", "after": last["visibleResult"], "change": last["visibleResult"],
           "sameSession": True}
    gate.json_put(out / "takes.json", [row])


def status(doc, stage, reason, state="failed"):
    doc.update(status=state, failureStage=stage, reason=reason)


def blank(did):
    return {"schema": SCHEMA, "id": did, "status": "failed", "failureStage": "input",
            "reason": "not_started", "sameSession": False, "filmPass": False,
            "narrativeRunnerSha256": hash_path(Path(__file__).resolve()), "steps": [], "experiments": [],
            "startedAt": gate.timestamp()}


def recover_seed_history(out, report):
    old_runs=[]
    if out.name!="narrative":
        eligible=[out.parent/"narrative"]+sorted(out.parent.glob("narrative-attempt-*"))[:15]
        for former in eligible:
            if former==out or not re.fullmatch(r"narrative(?:-attempt-[0-9a-f]{12})?",former.name):continue
            last_file=former/"narrative.json"
            if not last_file.is_file():continue
            old=read_json(last_file)
            if any(old.get(k)!=report[k] for k in ("repo","archiveSha256","trialSha256")):continue
            old_runs.append((hash_path(last_file),old))
    return old_runs


_RETRY_SEMANTIC=re.compile(r"step_has_no_repeatable_non_echo_result_[0-9]{1,9}")
def seed_semantic(stage,reason):
    return stage=="result" and (reason=="new_state_not_linked_to_previous_visible_outcome"
                               or bool(_RETRY_SEMANTIC.fullmatch(str(reason))))

def forbidden_discovery(err,audit):
    if routing_hard(audit):return True
    code=str(err.reason)
    return any(p in code for p in ("unauthor","unsafe","navigation","denied","outside_origin","sensitive","credential","secret","path","sandbox"))


def build(did, archive, out, report):
    from playwright.sync_api import Error, sync_playwright
    from tools.seed_fallback import Choice,Probe,choose
    if archive.stat().st_size > 96_000_000:
        raise Stop("input", "archive_byte_budget_exceeded")
    deadline = time.monotonic() + 92
    with archive.open("rb") as stream:
        snap, entry, seeds, provenance = bind(did, stream)
        report.update(provenance)
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch(channel="msedge", headless=True, chromium_sandbox=True,
                                                 timeout=14_000, args=list(BROWSER_ARGS))
                except Error:
                    raise Stop("startup", "edge_sandbox_unavailable") from None
                try:
                    report["browser"] = {"version": browser.version, "sandboxRequested": True,
                                         "archiveRoutingOnly": True}
                    if getattr(snap,"vue_seed_projection",None):
                        issue=snap.references(entry,browser=browser)
                        build_proof=snap.build_receipts.get(entry) or {}
                        if issue or build_proof.get("vue2StaticProjection")!=snap.vue_seed_projection:
                            raise Stop("build",issue or "seed_vue_projection_changed_between_isolated_runs")
                        report["staticBuild"]=build_proof
                    old_runs=recover_seed_history(out,report)
                    first_seed=seeds[0]
                    from tools import seeded_csv_narrative as csv_flow, rebuilt_csv_narrative as rebuilt_flow
                    csv_route=rebuilt_flow if rebuilt_flow.matches(first_seed) else csv_flow
                    if csv_route.matches(first_seed):
                        seed_trial=gate.job_storage.job_dir(did)/"trial.json"
                        record=read_json(seed_trial)
                        if hash_path(seed_trial)!=first_seed.trial_sha256:
                            raise Stop("input","source_trial_identity_mismatch")
                        seed_sample=record["evidence"][first_seed.take_id].get("syntheticInput")
                        try:
                            proven=csv_route.capture(browser,snap,entry,first_seed,seed_sample,deadline=deadline,
                                                    session=session,restore=restore_step,camera=Continuity,
                                                    routing_clean=routing_clean)
                        except csv_flow.Unverified as why:
                            report["experiments"].append(dict(stage=why.stage,ok=False,reason=why.reason))
                            raise Stop(why.stage,why.reason) from None
                        if proven is not None:
                            saved,cdp,issues,routing,link=proven
                            emit(out,saved,cdp,report)
                            frames_ok=len(report["steps"])==2 and all(s["rawCDPFrames"]>=1 for s in report["steps"])
                            report.update(seedTakeIndex=first_seed.take_id,seedTakeSha256=first_seed.clip_sha256,
                                          seedNativeResult=first_seed.payload[0],seedSurface=first_seed.payload[2],
                                          automaticSeedFallbackUsed=False,safeUntriedFollowups=0,
                                          captureRouting=routing,captureWarnings=issues,nativeCsvWorkflow=link,
                                          seedAttempts=[{"take":first_seed.take_id,"sha256":first_seed.clip_sha256,
                                                         "outcome":"linked","routingCleanForFallback":True,"completed":True}],
                                          seedFallbackDecision="first_seed_linked")
                            report["recovery"]={"captureDirectory":out.name,"previousReceiptSha256":[h for h,_ in old_runs][:3],
                                                "previouslyFailedAttemptsExcluded":0,"oldFramesSplicedIntoNewSession":False}
                            report["validation"]={"recordedActionsKeptOneBrowserSession":True,"twoDistinctLinkedResults":True,
                                                  "negativeMatchedForEveryMilestone":True,
                                                  "hasNativeIntermediateFramesForEveryMilestone":frames_ok,
                                                  "singleCompleteWorkflow":False,"approvedForFinalEncoder":frames_ok}
                            if frames_ok:status(report,None,"two_linked_replay_verified_native_results","verified")
                            else:status(report,"capture","continuous_native_intermediate_evidence_missing","partial")
                            return
                    def probe(bound, *, exploration_deadline, followup_limit):
                        history=[];audit=[];failures=[]
                        expected,specs,recorded_surface=bound.payload
                        specs=checked_specs(specs)
                        def event(**parts):
                            history.append({"seedTake":bound.take_id,**parts})
                            report["experiments"].append(history[-1])
                        def proof(milestones,remaining,avoided):
                            return {"milestones":milestones,"remaining":remaining,"avoided":avoided}
                        with session(browser, snap, entry) as (p, req):
                            before = controls(p)
                            audit.append(dict(req))
                        first=None
                        try:
                            if routing_hard(audit):raise Stop("action","narrative_rejected_unsafe_route_attempt")
                            first = attempt(browser, snap, entry, [], specs, required=expected,
                                            exploration_deadline=exploration_deadline,audit=audit)
                        except (Stop, gate.Rejection) as err:
                            event(stage=err.stage,ok=False,reason=err.reason)
                            if bound is not first_seed and seed_semantic(err.stage,err.reason) and not forbidden_discovery(err,audit):
                                return Probe(bound,'partial',proof=None,failures=((err.stage,err.reason),),
                                             routing_clean=routing_clean(audit),finished=True)
                            raise
                        invariant=("key","kind","beforeSig","afterSig")
                        recorded_seed=recorded_surface or {}
                        fresh_seed=first.get("surface") or {}
                        if recorded_seed.get("kind")=="ink-canvas" or fresh_seed.get("kind")=="ink-canvas":
                            from tools.ink_surface import compatible
                            if not compatible(recorded_seed,fresh_seed):
                                raise Stop("result","replayed_drawing_seed_changed_shape_or_color")
                        elif recorded_seed.get("kind")=="native-palette" and fresh_seed.get("kind")=="native-palette":
                            if not all(recorded_seed.get(k) and recorded_seed.get(k)==fresh_seed.get(k) for k in
                                ("key","probe","claimSig","beforeClaimSig","claimStateSig")):
                                raise Stop("result","replayed_palette_operation_or_structure_changed")
                        elif recorded_seed.get("kind")==fresh_seed.get("kind")=="native-merge-grid":
                            if not all(recorded_seed.get(k) and recorded_seed.get(k)==fresh_seed.get(k)
                                       for k in ("key","probe","scope","claimSig")):
                                raise Stop("result","replayed_native_merge_grid_action_or_component_changed")
                        elif any(fresh_seed.get(k)!=recorded_seed.get(k) for k in invariant):
                            raise Stop("result","recording_seed_component_or_state_identity_changed")
                        first['beforeControls']=before
                        milestones = [first]
                        event(stage="seed",ok=True,visibleResult=first["text"])
                        avoided={(tuple(e["opSequence"]),e.get("target"))
                                 for _,old in old_runs for e in old.get("experiments",[])[:15]
                                 if e.get("ok") is False and seed_semantic(e.get("stage"),e.get("reason"))
                                 and e.get("seedTake",old.get("seedTakeIndex",first_seed.take_id))==bound.take_id
                                 and isinstance(e.get("opSequence"),list)}
                        if fresh_seed.get("kind")=="inventory" and routing_clean(audit):
                            from tools.single_outcome_story import retained_record_anchors
                            reopens=first.get("inventoryRetainedPair",[])
                            if (retained_record_anchors(fresh_seed) and len(reopens)==2 and all(reopens) and
                                    [x["op"] for x in specs]==["fill","fill","click"] and
                                    [x["probe"] for x in specs]==[fresh_seed["sampleCode"],fresh_seed["sampleName"],""]):
                                # Do not invent a disconnected follow-up for a completed record.
                                # The single-outcome frame and persistence checks still run below.
                                return Probe(bound,"partial",dict(proof(milestones,0,avoided),retainedRecordTerminal=True),
                                             routing_clean=True,finished=True)
                        if fresh_seed.get("kind") in ("native-persisted-record","native-workspace-article") and routing_clean(audit):
                            reopens=first.get("recordRetainedPair",[])
                            if len(reopens)==2 and all(reopens):
                                return Probe(bound,"partial",dict(proof(milestones,0,avoided),retainedRecordTerminal=True),
                                             routing_clean=True,finished=True)
                        if fresh_seed.get("kind") in (saved_document.KIND,note_collection.KIND,note_sidebar.KIND,body_note.KIND,calculation_history.KIND,empty_palette.KIND,fragment_palette.KIND,gradient_position.KIND,empty_markdown.KIND,task_lanes.KIND,fixed_task.KIND,categorized_note.KIND,paired_table.KIND,"native-merge-grid","native-table-sort","native-typing-completion","native-document-title-preview","native-rich-heading-preview","native-local-keypad","native-svg-series"):
                            # A complete single native workflow needs terminal proof, not
                            # unrelated extra moves or a second exercise.
                            return Probe(bound,"partial",proof(milestones,0,avoided),
                                         routing_clean=routing_clean(audit),finished=True)
                        candidates=next_plans(first["after_controls"],milestones,before,avoided,first["after_form_plans"])
                        # If two already verified entry seeds exist, do not spend
                        # the whole shared clock exploring only the first branch.
                        planned=candidates[:followup_limit or (2 if len(seeds)>1 else len(candidates))]
                        finished=True
                        for steps in planned:
                            if time.monotonic()>exploration_deadline-9:
                                finished=False
                                break
                            opseq=[x['op'] for x in steps];target=steps[-1]['label']
                            try:
                                m=attempt(browser,snap,entry,milestones,steps,exploration_deadline=exploration_deadline,audit=audit)
                            except (Stop,gate.Rejection) as err:
                                event(opSequence=opseq,target=target,ok=False,stage=err.stage,reason=err.reason)
                                if forbidden_discovery(err,audit):raise
                                failures.append((err.stage,err.reason))
                                if err.reason=="bounded_seed_exploration_time_exhausted":
                                    finished=False
                                    break
                                continue
                            except Error:
                                failures.append(("startup","browser_session_interrupted"))
                                event(opSequence=opseq,target=target,ok=False,stage="startup",reason="browser_session_interrupted")
                                continue
                            event(opSequence=opseq,target=target,ok=True,stage="result",visibleResult=m["text"])
                            milestones.append(m)
                            return Probe(bound,'linked',proof(milestones,0,avoided),failures=tuple(failures),
                                         routing_clean=routing_clean(audit),finished=True)
                        failed=avoided|{(tuple(z["opSequence"]),z.get("target")) for z in history
                                        if z.get("ok") is False and z.get("opSequence")}
                        left=len(next_plans(first["after_controls"],milestones,before,failed,first["after_form_plans"]))
                        return Probe(bound,'partial',proof(milestones,left,avoided),failures=tuple(failures),
                                     routing_clean=routing_clean(audit),finished=finished)

                    # Clean routing is required for a *fallback*, not for
                    # the previous first-seed behavior when an optional image
                    # is absent. Active route attempts already raised above.
                    initial=probe(first_seed,exploration_deadline=deadline-21,followup_limit=None)
                    if initial.state=='linked':
                        option=Choice(initial,(initial,),"first_seed_linked")
                    elif initial.proof and initial.proof.get("retainedRecordTerminal") is True:
                        option=Choice(initial,(initial,),"complete_retained_native_record_selected")
                    elif (len(seeds)==1 or not initial.finished or not initial.routing_clean or
                          any(not seed_semantic(*why) for why in initial.failures)):
                        option=Choice(initial,(initial,),"preserve_original_partial_without_fallback")
                    else:
                        def use_cached_first(seed,**limits):
                            return initial if seed is first_seed else probe(seed,**limits)
                        option=choose(first_seed,seeds[1],use_cached_first,deadline=deadline,
                                      final_reserve=21,min_probe_budget=25)
                    report["seedAttempts"]=[{"take":p.seed.take_id,"sha256":p.seed.clip_sha256,
                                             "outcome":p.state,"routingCleanForFallback":p.routing_clean,"completed":p.finished}
                                            for p in option.attempts]
                    report["seedFallbackDecision"]=option.reason
                    chosen=option.selected
                    if chosen is None or not chosen.proof:
                        raise Stop("result","no_capture_seed_safe_to_finalize")
                    selected=chosen.seed
                    report.update(seedTakeIndex=selected.take_id,seedTakeSha256=selected.clip_sha256,
                                  seedNativeResult=selected.payload[0],seedSurface=selected.payload[2],
                                  automaticSeedFallbackUsed=selected is not first_seed)
                    report["recovery"]={"captureDirectory":out.name,"previousReceiptSha256":[h for h,_ in old_runs][:3],
                                        "previouslyFailedAttemptsExcluded":len(chosen.proof["avoided"]),
                                        "oldFramesSplicedIntoNewSession":False}
                    report["safeUntriedFollowups"]=chosen.proof["remaining"]
                    done, cdp, issues, err, routing = final_capture(browser,snap,entry,chosen.proof["milestones"],deadline=deadline)
                    report.update(captureRouting=routing,captureWarnings=issues)
                    if routing_hard([routing]):
                        raise Stop("action","narrative_rejected_unsafe_route_attempt")
                    emit(out, done, cdp, report)
                    frames_ok = bool(done) and all(s["rawCDPFrames"] >= 1 for s in report["steps"])
                    from tools.single_outcome_story import qualify as one_complete
                    single=None
                    if (len(done)==len(chosen.proof["milestones"])==1 and not err and
                            frames_ok and chosen.routing_clean and routing_clean([routing])):
                        single=one_complete(report["steps"][0],report["clip"])
                        surface=report["steps"][0].get("surface") or {}
                        if single and surface.get("kind")=="native-local-keypad":
                            from tools.native_keypad import paired_source_evidence
                            if not paired_source_evidence(read_json(gate.job_storage.job_dir(did)/"trial.json"),surface):
                                single=None
                        if single and surface.get("kind")==calculation_history.KIND:
                            if not calculation_history.paired_source_evidence(read_json(gate.job_storage.job_dir(did)/"trial.json"),surface):
                                single=None
                    if single:
                        report["singleOutcomeContract"]=single
                    report["validation"] = {
                        "recordedActionsKeptOneBrowserSession": bool(done),
                        "twoDistinctLinkedResults": len(done) >= 2,
                        "negativeMatchedForEveryMilestone": bool(done),
                        "hasNativeIntermediateFramesForEveryMilestone": frames_ok,
                        "singleCompleteWorkflow": bool(single),
                        "approvedForFinalEncoder": frames_ok and (len(done)>=2 or bool(single)),
                    }
                    if len(done) == 2 and frames_ok:
                        status(report, None, "two_linked_replay_verified_native_results", "verified")
                    elif single:
                        status(report,None,"single_complete_replay_verified_workflow","verified")
                    elif err:
                        status(report, err["stage"], err["reason"], "partial" if done else "failed")
                    elif not frames_ok:
                        status(report, "capture", "continuous_native_intermediate_evidence_missing",
                               "partial" if done else "failed")
                    elif len(done)==1 and (done[0].get("surface") or {}).get("kind")==paired_table.KIND:
                        samples=done[0].get("routing",[])+[routing]
                        reason=("native_comparison_completed_but_application_reported_error"
                                if any(x.get("page_error",0) for x in samples)
                                else "native_comparison_completed_but_video_evidence_incomplete")
                        status(report,"capture",reason,"partial")
                    else:
                        status(report, "result", "no_second_linked_replay_verified_result", "partial")
                finally:
                    browser.close()
        finally:
            snap.z.close()


def worker(did, archive, out):
    from tools.source_preview_dependencies import dependency_root
    sys.path.insert(0, str(dependency_root(ROOT) / ".runtime"))
    report = blank(did)
    try:
        build(did, archive, out, report)
    except (Stop, gate.Rejection) as x:
        status(report, x.stage, x.reason, "partial" if report["steps"] else "failed")
    except zipfile.BadZipFile:
        status(report, "input", "invalid_zip")
    except ImportError:
        status(report, "startup", "local_browser_runtime_dependencies_missing")
    except Exception as x:
        status(report, "capture", "internal_" + type(x).__name__, "partial" if report["steps"] else "failed")
    report["finishedAt"] = gate.timestamp()
    gate.json_put(out / "narrative.json", report)
    return int(report["status"] != "verified")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--diagnosis-id", "--run-id", dest="did", required=True)
    p.add_argument("--archive", required=True)
    p.add_argument("--capture-name",default="narrative")
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,43}[a-z0-9])?", a.did) or a.did == "input":
        p.error("expected a local offline trial receipt identifier")
    archive = Path(os.path.abspath(a.archive))
    main_root = gate.job_storage.job_dir(a.did,new=True)
    if not re.fullmatch(r"narrative(?:-attempt-[0-9a-f]{12})?",a.capture_name):p.error("unrecognized capture folder")
    out = main_root / a.capture_name
    if (not gate.inside(out, main_root) or not gate.job_storage.allowed_job(main_root,a.did) or not main_root.is_dir() or
            not gate.job_storage.allowed_archive(archive) or
            archive.suffix.lower() != ".zip" or not archive.is_file()):
        p.error("expected a run directory and verified non-linked ZIP within the isolated workbench")
    if os.name != "nt":
        p.error("validated platform is Windows Edge")
    if a.worker:
        if not out.is_dir() or (out / "narrative.json").exists() or not gate.owned_worker_env(out):
            p.error("worker must have its reserved empty output directory")
        return worker(a.did, archive, out)
    try:gate.media_budget.enough_for(ROOT,gate.media_budget.media_headroom())
    except (ValueError,OSError):p.error("preserving local system/rendering disk reserves")
    try:
        out.mkdir(exist_ok=False)
    except FileExistsError:
        p.error("narrative already exists; use a new immutable diagnosis ID for a new trial")
    scratch = gate.media_budget.workspace(out)
    use = {"SYSTEMROOT", "WINDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMSPEC",
           "PATHEXT", "NUMBER_OF_PROCESSORS", "OS", "PROCESSOR_ARCHITECTURE"}
    env = {k: v for k, v in os.environ.items() if k.upper() in use}
    for k in ("TEMP", "TMP", "TMPDIR", "USERPROFILE", "LOCALAPPDATA", "APPDATA"):
        env[k] = str(scratch)
    cmd = [sys.executable, "-ISB", str(Path(__file__).resolve()), "--worker",
           "--diagnosis-id", a.did, "--archive", str(archive),"--capture-name",a.capture_name]
    why = "trusted_worker_stopped"
    try:
        subprocess.run(cmd, cwd=ROOT, env=env, timeout=120, check=False, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        why = "trusted_worker_deadline"
    result = out / "narrative.json"
    if not result.is_file():
        report = blank(a.did)
        status(report, "capture", why)
        report["finishedAt"] = gate.timestamp()
        gate.json_put(result, report)
    report = read_json(result)
    print(json.dumps({k: report.get(k) for k in ("id", "status", "failureStage", "reason", "filmPass")}))
    return int(report["status"] != "verified")


if __name__ == "__main__":
    raise SystemExit(main())
