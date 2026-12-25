"""Read-only local audit of an already recorded public-GitHub evidence packet."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.diagnosis_context import (
    ARCHIVE, CODE, IDENT, NARRATIVE, REPO, REV, SHA, _frames, _matches,
    _numeric, _read, _safe, _source, _validated,
)
from tools.business_outcome import bound

ROOT = Path(__file__).resolve().parents[1]
REEL = re.compile(r"[0-9a-f]{16}")
PHASES = ("before", "action", "negativeControl", "independentReplay", "finalPicture")
STAGES = dict(zip(PHASES, ("操作前", "真实动作", "阴性对照", "独立复验", "最终画面")))
JPEG_LIMIT = 3_500_000
CLIP_LIMIT = 30 * 1024**2
FILM_LIMIT = 240 * 1024**2
DECODER_SHA = "3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec"
ERRORS = (AttributeError, IndexError, KeyError, OSError, TypeError, ValueError,
          zipfile.BadZipFile, subprocess.SubprocessError)


class Unverified(ValueError):
    pass


def need(condition, reason):
    if not condition:
        raise Unverified(reason)


def record(path):
    data, digest = _read(path)
    need(data and digest, "missing_or_invalid_receipt")
    return data, digest


def jpeg(data):
    return 80 <= len(data) <= JPEG_LIMIT and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")


def witness(nar, claim, filename):
    p = _safe(nar, filename)
    need(claim.get("file") == filename and _matches(p, claim.get("sha256"), JPEG_LIMIT),
         "witness_file_missing_or_checksum_mismatch")
    need(jpeg(p.read_bytes()), "witness_is_not_a_jpeg")
    return {"file": filename, "sha256": claim["sha256"]}


def raw_steps(nar, proof):
    clip = proof["clip"]
    take = _safe(nar, "take00.clip")
    need(clip.get("file") == take.name and _matches(take, clip.get("sha256"), CLIP_LIMIT),
         "recorded_clip_missing_or_checksum_mismatch")
    sec, times, sources = (clip[k] for k in ("seconds", "times", "frameSources"))
    need(all(isinstance(seq, list) for seq in (sec, times, sources)) and
         5 <= len(sec) == len(times) == len(sources) <= 135 and
         all(_numeric(x) for x in sec + times) and sec[0] == times[0] == 0 and times[-1] == 1 and
         .7 <= sec[-1] <= 180 and
         all(l < r for seq in (sec, times) for l, r in zip(seq, seq[1:])) and
         all(abs(t - s / sec[-1]) < .0015 for t, s in zip(times, sec)) and
         all(k in ("cdp", "screenshot") for k in sources) and
         clip.get("totalNativeIntermediateFrames") == sources.count("cdp") and _frames(take, len(sec)),
         "recorded_clip_timeline_or_frames_invalid")
    steps = proof["steps"]
    need(isinstance(steps, list) and 1 <= len(steps) <= 3, "no_recorded_step")
    csv=proof.get("nativeCsvWorkflow")
    if csv is not None:
        from tools import local_samples, native_csv_empty_baseline, seeded_csv_narrative, rebuilt_csv_narrative
        sample=local_samples.dataset(native_csv_empty_baseline.KEY)["identity"]
        need(isinstance(csv,dict) and csv.get("scope") in (seeded_csv_narrative.SCOPE,rebuilt_csv_narrative.SCOPE)
             and csv.get("sameDocument") is True and csv.get("syntheticInput")==sample and len(steps)==2,
             "csv_workflow_must_be_one_original_document_and_one_known_input")
        first,second=steps
        a,b=first["surface"],second["surface"]
        need(csv.get("csvSurfaceKey")==a.get("key")==b.get("key") and
             a.get("beforeSig")==csv.get("initialSignature") and
             a.get("afterSig")==b.get("beforeSig")==csv.get("importSignature") and
             b.get("afterSig")==csv.get("filteredSignature") and
             all(_validated(SHA,csv.get(k)) for k in ("initialSignature","importSignature","filteredSignature")) and
             a.get("before")=={"matchingRows":0} and a.get("after")==b.get("before")=={"matchingRows":4}
             and b.get("after")=={"matchingRows":1} and first.get("demoInputs")==[sample] and not second.get("demoInputs"),
             "csv_workflow_cannot_substitute_another_table_or_input_after_import")
        if csv["scope"]==seeded_csv_narrative.SCOPE:
            empty=csv["originalEmptyPrompt"]
            need(a.get("beforeBaselineKind")==native_csv_empty_baseline.SCOPE and a.get("originalWorkspaceTransition") is True
                 and a["beforeSig"]==empty.get("signature") and
                 second.get("linkage")=="same_unchanged_native_csv_table_filtered_after_import",
                 "csv_workflow_empty_state_or_original_table_mismatch")
        else:
            need(rebuilt_csv_narrative.audit_link(csv,first,second),
                 "rebuilt_table_not_bound_to_the_same_original_editor_after_import")
    baselines, actions, results, end_prior = [], [], [], -1
    with zipfile.ZipFile(take) as bundle:
        for i, step in enumerate(steps):
            start, end, action, settle = (step[k] for k in (
                "beginFrameIndex", "resultFrameIndex", "actionSec", "firstResultSec"))
            need(type(step.get("id")) is int and step["id"] == i and
                 type(start) is int and type(end) is int and 0 <= start < end < len(sec) and
                 start >= end_prior and step.get("endFrameIndex") == end and
                 sources[start] == sources[end] == "screenshot" and
                 all(_numeric(step.get(k)) and abs(step[k] - s) <= .015 for k, s in
                     (("beginSec", sec[start]), ("resultSec", sec[end]), ("endSec", sec[end]))) and
                 _numeric(action) and _numeric(settle) and sec[start] <= action <= settle <= sec[end],
                 "recorded_step_timing_invalid")
            ops = step["actions"]
            need(isinstance(ops, list) and 1 <= len(ops) <= 8 and
                 all(_validated(CODE, op.get("op")) and _numeric(op.get("atSec")) and
                     sec[start] <= op["atSec"] <= action for op in ops) and
                 all(a["atSec"] <= b["atSec"] for a, b in zip(ops, ops[1:])) and
                 abs(ops[-1]["atSec"] - action) <= .001 and ops[-1]["op"] not in ("hover", "focus"),
                 "no_bound_native_operation")
            middle = [j for j in range(start + 1, end) if sources[j] == "cdp"]
            surface = step.get("surface")
            need(middle and len(middle) == step.get("rawCDPFrames") and
                 any(sec[j] >= ops[0]["atSec"] for j in middle) and
                 bound(surface) and bool(surface.get("beforeSig")) and
                 surface["beforeSig"] != surface["afterSig"] and
                 type(step.get("pixels")) is int and step["pixels"] >= 16,
                 "no_independent_business_state_in_native_capture")

            def frame(j):
                b = bundle.read(f"{j}.jpg")
                need(jpeg(b), "invalid_native_recorded_jpeg")
                return hashlib.sha256(b).hexdigest()

            l, r = frame(start), frame(end)
            need(l != r, "before_and_after_frames_identical")
            lead=step.get("nativeClockPauseLeadin")
            if lead is not None:
                j=lead.get("immediatelyBeforeClickIndex")
                before=lead.get("beforeSeconds"); pre=lead.get("immediatelyBeforeClickSeconds")
                direction=surface.get("direction")
                need(surface.get("kind")=="native-timer" and surface.get("phase")=="timer:pause" and
                     ops[-1]["op"]=="timer_transport" and ops[-1].get("probe")=="timer:pause" and
                     type(j) is int and start<j<end and sources[j]=="screenshot" and
                     _numeric(lead.get("immediatelyBeforeClickSec")) and
                     abs(sec[j]-lead["immediatelyBeforeClickSec"])<=.001 and
                     0<sec[j]-sec[start]<=1.8 and sec[j]<action and
                     type(before) is int and type(pre) is int and type(direction) is int and direction in (-1,1) and
                     0<=before and 0<=pre and direction*(pre-before)==1 and
                     pre==surface.get("baselineSeconds") and
                     _validated(SHA,lead.get("immediatelyBeforeClickSha256")),
                     "timer_leadin_not_bound_to_the_moving_original_clock_before_click")
                pre_sha=frame(j)
                need(pre_sha==lead["immediatelyBeforeClickSha256"] and pre_sha!=l,
                     "timer_leadin_missing_distinct_original_pre_click_frame")
            action_view = min(middle, key=lambda j: (abs(sec[j] - action), j))
            baselines.append({"step": i + 1, "index": start, "seconds": sec[start], "sha256": l})
            actions.append({"step": i + 1, "operations": [op["op"] for op in ops],
                            "seconds": action, "nativeFrame": action_view,
                            "nativeFrameSha256": frame(action_view), "originalResultFrame": end,
                            "originalResultSha256": r, "intermediateFrames": len(middle)})
            results.append(end)
            end_prior = end
    result = proof["resultFrame"]
    need(result.get("index") == results[-1] and
         witness(nar, result, "native-result.jpg")["sha256"] == actions[-1]["originalResultSha256"],
         "final_original_result_image_does_not_match_its_clip")
    return clip["sha256"], len(sec), steps, baselines, actions, results


def decode_patches(film, checks, workspace):
    # One known, bundled decoder; no PATH lookup and no project executables.
    from tools.source_preview_dependencies import dependency_root
    runtime = _safe(dependency_root(workspace), ".runtime")
    ff = _safe(runtime, "imageio_ffmpeg", "binaries", "ffmpeg-win-x86_64-v9.0.2.exe")
    need(_matches(ff, DECODER_SHA, 128 * 1024**2), "pinned_local_decoder_missing_or_changed")
    if str(runtime) not in sys.path:
        sys.path.insert(0, str(runtime))
    from contextlib import closing
    from backend.cinema.frame_check import decoded_native_frames

    groups = {}
    for c in checks:
        groups.setdefault(c["frame"], []).append(c)
    with closing(decoded_native_frames(str(ff), film, groups, timeout=32)) as decoded:
        for at, frame in decoded:
            for c in groups.pop(at):
                x, y, w, h = c["screenROI"]
                patch = frame.crop((x, y, x + w, y + h))
                if hashlib.sha256(patch.tobytes()).hexdigest() != c["decodedPatchSha256"]:
                    raise Unverified("decoded_picture_differs_from_saved_pixel_checksum")
    need(not groups, "not_all_recorded_picture_regions_were_decoded")


def final_picture(reels, did, rid, task, trial_sha, narrative_sha, take_sha,
                  count, steps, results, decoder, workspace):
    if not rid:
        raise Unverified("no_linked_film_for_this_task")
    folder = _safe(reels, rid)
    m, review_sha = record(_safe(folder, "review.json"))
    from tools import compact_github_browser_source as compact
    subset=compact.for_task(task) if task.get("sourceCoverage") else None
    provenance=compact.FILM_PROVENANCE if subset else "native-github-single-session"
    if subset:
        need(m.get("compactTree")==subset and m.get("sourceCoverage")==compact.COVERAGE and
             m.get("automaticFirstPass") is False and m.get("sourceBuildReproduced") is False,
             "browser_subset_film_must_disclose_limited_source")
    need(m.get("id") ==rid and m.get("source") == did and
         m.get("schema") == "studio/native-campaign/v1" and
         m.get("provenance") == provenance and
         m.get("technicalCandidate") is True and m.get("operatorSupplement") is None and
         all(m.get(k) == task.get(k) for k in ("repo", "revision", "archiveSha256")) and
         m.get("trialSha256") == trial_sha and m.get("narrativeSha256") == narrative_sha and
         m.get("sourceClipSha256") == take_sha and
         (rid != task.get("nativeCandidate") or m.get("sha256") == task.get("filmSha256")),
         "film_does_not_belong_to_this_task_and_recording")
    movie = _safe(folder, "film.mp4")
    need(_matches(movie, m.get("sha256"), FILM_LIMIT) and movie.stat().st_size == m.get("bytes"),
         "saved_film_missing_or_checksum_mismatch")
    with movie.open("rb") as media:
        need(media.read(8)[4:] == b"ftyp", "saved_film_is_not_a_local_mp4")
    video = [row for row in m["streams"] if row.get("codec_type") == "video"]
    need(len(video) == 1 and all(video[0].get(k) == v for k, v in
         (("codec_name", "h264"), ("width", 1920), ("height", 1080), ("avg_frame_rate", "30/1"))) and
         _numeric(m.get("duration")) and 1 < m["duration"] <= 180,
         "film_track_does_not_match_the_native_review_format")
    checks = m["cut"]["nativeDecodedChecks"]
    need(isinstance(checks, list) and 2 <= len(checks) <= 160, "no_encoded_frame_proof")
    matched = {j: set() for j in results}
    for c in checks:
        f, j, rect = c["frame"], c["sourceIndex"], c["screenROI"]
        need(type(f) is int and 0 <= f <= 5400 and f / 30 < m["duration"] + .05 and
             type(j) is int and 0 <= j < count and c.get("sourceSha256") == take_sha and
             c.get("sourceFile") == "take00.clip" and _validated(SHA, c.get("decodedPatchSha256")) and
             isinstance(rect, list) and len(rect) == 4 and all(type(x) is int for x in rect),
             "encoded_frame_reference_does_not_match_the_source_clip")
        x, y, w, h = rect
        need(0 <= x <= 1920 - w and 0 <= y <= 1080 - h and w >= 12 and h >= 12,
             "encoded_region_is_offscreen_or_too_small")
        if not c.get("verificationRole") and j in matched and c.get("sourceROI") == steps[results.index(j)]["resultROI"]:
            matched[j].add(f)
    need(all(len(v) >= 2 for v in matched.values()), "each_result_needs_two_distinct_encoded_frames")
    decoder(movie, checks, workspace)
    return {"id": rid, "sha256": m["sha256"], "reviewSha256": review_sha,
            "decodedRegions": len(checks), "frameSecondsByStep": [[round(f / 30, 3) for f in sorted(matched[j])] for j in results],
            "localFilm": f"/review-media/{rid}/film.mp4", "localReview": f"/review-media/{rid}/review.json"}


def cleaned_public_archive(task, name, archive_path):
    """A missing owned ZIP can be reported, never mistaken for rehashed bytes."""
    from tools import compact_github_browser_source as compact
    owned=task.get("snapshotAcquisition")
    did,repo,rev=task.get("id"),task.get("repo"),task.get("revision")
    if task.get("sourceCoverage"):
        try:compact.for_task(task)
        except compact.Refused:return False
        info=task.get("browserSubsetAcquisition")
        lineage=bool(isinstance(owned,dict) and owned.get("terminal")=="archive_exceeds_12_mib_budget" and
                     isinstance(info,dict) and info.get("status")=="verified_browser_subset" and
                     info.get("snapshotIsTaskOwned") is True and info.get("archiveBytes")==task.get("archiveBytes") and
                     type(task.get("archiveBytes")) is int and 0<task["archiveBytes"]<=compact.MAX_BYTES)
    else:
        lineage=bool(isinstance(repo,str) and isinstance(rev,str) and
                     task.get("officialSource")=="https://codeload.github.com/"+repo+"/zip/"+rev and
                     type(task.get("archiveBytes")) is int and 0<task["archiveBytes"]<=48*1024**2 and
                     isinstance(owned,dict) and owned.get("snapshotIsTaskOwned") is True and
                     owned.get("terminal")=="verified_complete_snapshot" and
                     owned.get("archiveBytes")==task["archiveBytes"] and owned.get("partialBytesReused") is False)
    return bool(not archive_path.exists() and not archive_path.is_symlink()
                and _validated(IDENT,did) and _validated(REPO,repo) and _validated(REV,rev)
                and re.fullmatch(r"owned-"+re.escape(did)+r"-[0-9a-f]{24}[.]zip",name)
                and task.get("sourceCleanup")=="removed-owned-source-after-delivery"
                and task.get("sourceClass")=="public-github" and task.get("status")=="candidate"
                and task.get("stage")=="delivery" and task.get("filmPass") is True
                and _validated(REEL,task.get("nativeCandidate")) and _validated(SHA,task.get("filmSha256"))
                and lineage)


def audit(did, *, film=None, expected_revision=None, workspace=ROOT, decoder=decode_patches):
    """Project a receipt chain, never replaying a repository or writing new artifacts."""
    out = {"schema": "studio/local-evidence-check/v1", "status": "incomplete",
           "runsRepository": False, "commercialApproval": False,
           "source": {"status": "unverified"},
           "phases": {key: {"status": "unverified", "reason": "prerequisite_not_verified"} for key in PHASES}}

    def set_phase(key, **data):
        out["phases"][key] = {"status": "verified", **data}

    def block(item, reason):
        item.update(status="unverified", reason=str(reason) if isinstance(reason, Unverified) else "artifact_unavailable_or_invalid")

    try:
        need(_validated(IDENT, did) and (film is None or _validated(REEL, film)) and
             (expected_revision is None or _validated(REV, expected_revision)), "invalid_task_film_or_commit_identifier")
        out["task"] = did
        base = _safe(workspace, "workbench")
        task, task_sha = record(_safe(base, "diagnoses", did + ".json"))
        out["recordedStage"] = _validated(CODE, task.get("stage"))
        out["recordedReason"] = _validated(CODE, task.get("reason"))
        repo, rev, archive = (task.get(k) for k in ("repo", "revision", "archiveSha256"))
        need(task.get("id") == did and task.get("schema") == "studio/public-github-diagnosis/v1" and
             _validated(REPO, repo) and _validated(REV, rev), "no_valid_pinned_public_commit_record")
        out["source"].update(repo=repo, revision=rev, localDiagnosis=f"/diagnosis/{did}/receipt.json",
                             diagnosisSha256=task_sha, originalFirstPass=task.get("firstPass") is True)
        need(expected_revision is None or rev == expected_revision, "commit_differs_from_expected")
        need(_validated(SHA, archive), "no_complete_pinned_archive")
        name = task.get("archiveName") or archive + ".zip"
        need(_validated(ARCHIVE, name), "invalid_local_archive_identifier")
        holdouts = _safe(base, "holdouts")
        zipped = _safe(holdouts, "input", name)
        from tools import compact_github_browser_source as compact
        subset=compact.for_task(task) if task.get("sourceCoverage") else None
        if subset:out["source"]["browserSubset"]=compact.scope_summary(subset)
        if _matches(zipped, archive, 48 * 1024**2):
            if subset:compact.for_task(task,zipped)
            out["source"].update(status="verified", archiveSha256=archive, archiveRehashed=True)
        else:
            need(cleaned_public_archive(task,name,zipped),
                 "fixed_archive_not_available_in_local_copy_or_checksum_mismatch")
            # The original archive SHA is still bound to the trial, recording and
            # final movie below. Only use the status 'verified' for present bytes.
            out["source"].update(status="recorded_archive_cleaned", archiveSha256=archive, archiveRehashed=False)
    except ERRORS as exc:
        block(out["source"], exc)
        return out

    try:
        folder = _safe(holdouts, did)
        gate, trial_sha = record(_safe(folder, "trial.json"))
        identity = {"id": did, **{k: task[k] for k in ("repo", "revision", "archiveSha256")}}
        need(trial_sha == task.get("receiptSha256") and _source(gate, identity, "runId") and
             gate.get("schema") == "launchkit.offline_trial/v1" and gate.get("offline") is True and
             gate.get("filmPass") is False and _validated(SHA, gate.get("runnerSha256")) and
             gate.get("runnerSha256") == task.get("runnerSha256") and
             gate.get("browserSubset")==out["source"].get("browserSubset"),
             "offline_trial_is_not_bound_to_this_task")
        out["source"].update(trialSha256=trial_sha, localTrial=f"/diagnosis/{did}/trial.json")
        need(gate.get("status") == "verified", "offline_trial_did_not_verify_a_native_action")
        dirname = task.get("narrativeDir") or "narrative"
        need(_validated(NARRATIVE, dirname), "invalid_capture_reference")
        need(_validated(SHA, task.get("narrativeSha256")), "no_checksum_bound_continuous_capture_for_this_task")
        nar = _safe(folder, dirname)
        proof, narrative_sha = record(_safe(nar, "narrative.json"))
        need(narrative_sha == task["narrativeSha256"] and _source(proof, identity, "id") and
             proof.get("schema") == "launchkit.narrative_capture/v1" and proof.get("sameSession") is True and
             proof.get("trialSha256") == trial_sha and proof.get("trialRunnerSha256") == gate["runnerSha256"] and
             proof.get("browserSubset")==out["source"].get("browserSubset"),
             "narrative_is_not_bound_to_this_task_and_trial")
        out["source"].update(narrativeSha256=narrative_sha, localNarrative=f"/diagnosis/{did}/narrative.json")
        take_sha, count, steps, before, actions, results = raw_steps(nar, proof)
        set_phase("before", recordedFrames=before, sourceClipSha256=take_sha)
        set_phase("action", steps=actions)
    except ERRORS as exc:
        block(out["phases"]["action"], exc)
        return out

    for phase, key, prefix in (("negativeControl", "controlFrame", "control"),
                               ("independentReplay", "replayFrame", "replay")):
        try:
            retained = []
            for i, step in enumerate(steps):
                p = step["proof"]
                control = p["controlFrame"].get("sha256")
                replay = p["replayFrame"].get("sha256")
                same = actions[i]["originalResultSha256"]
                need(_validated(SHA, control) and _validated(SHA, replay) and control not in (replay, same),
                     "negative_witness_cannot_be_the_positive_outcome")
                if phase == "negativeControl":
                    from tools.single_outcome_story import negative_witness
                    need(negative_witness(p,step.get("resultKind")), "no_saved_negative_comparison")
                else:
                    n = p.get("independentReplays")
                    need(type(n) is int and n >= 2 and p.get("separateLiveReplayMatchedContinuousTake") is True,
                         "independent_replays_not_confirmed_by_originating_receipt")
                evidence = witness(nar, p[key], f"{prefix}-step{i:02d}.jpg")
                retained.append({"step": i + 1, **evidence, **({"recordedColdStartReplays": n} if phase == "independentReplay" else {})})
            set_phase(phase, retainedWitnesses=retained)
        except ERRORS as exc:
            block(out["phases"][phase], exc)

    try:
        need(proof.get("status") == "verified" and proof.get("validation", {}).get("approvedForFinalEncoder") is True,
             "continuous_capture_is_not_complete")
        rid = film or _validated(REEL, task.get("nativeCandidate"))
        picture = final_picture(_safe(base, "reels"), did, rid, task, trial_sha, narrative_sha,
                                take_sha, count, steps, results, decoder, workspace)
        set_phase("finalPicture", **picture)
    except ERRORS + (ImportError,) as exc:
        block(out["phases"]["finalPicture"], exc)

    if all(x["status"] == "verified" for x in out["phases"].values()):
        out["status"] = ("complete" if out["source"]["status"] == "verified"
                         else "artifacts_verified_archive_cleaned")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("task", help="existing local diag-… identifier")
    ap.add_argument("--film", help="an optional same-task 16-character candidate ID")
    ap.add_argument("--revision", help="expected full 40-character public Git commit")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of the concise local report")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = audit(args.task, film=args.film, expected_revision=args.revision)
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        source = result["source"]
        state = result["status"]
        labels = {"complete":"\u5b8c\u6574", "artifacts_verified_archive_cleaned":"\u5b9e\u5f55\u4e0e\u89c6\u9891\u5df2\u6838\u5bf9"}
        print("\u8bc1\u636e\u5305\uff1a" + labels.get(state,"\u4e0d\u5b8c\u6574"))
        if source.get("repo"):
            print(f"{source['repo']} @ {source['revision']}")
        if source["status"] == "verified":
            note = "\u5df2\u91cd\u65b0\u6838\u5bf9\u672c\u673a\u6e90\u7801\u5305"
        elif source["status"] == "recorded_archive_cleaned":
            note = "\u5df2\u6309\u539f\u7248\u672c\u5b8c\u6210\u5f55\u5236\u540e\u6e05\u7406\u4e0b\u8f7d\u5305\uff1b\u672c\u6b21\u672a\u91cd\u4e0b\u6e90\u7801"
        else:
            note = source.get("reason","")
        print("\u56fa\u5b9a\u6765\u6e90\uff1a" + note)
        if result.get("recordedStage") and result.get("recordedReason"):
            print(f"原任务：{result['recordedStage']} / {result['recordedReason']}")
        for name, item in result["phases"].items():
            if item["status"] != "verified":
                print(f"{STAGES[name]}：未核验 · {item['reason']}")
            elif name == "finalPicture":
                print(f"{STAGES[name]}：已核验 · {item['decodedRegions']} 个解码区域 · {item['localFilm']}")
            elif name == "independentReplay":
                print(f"{STAGES[name]}：每步复核 1 张留存的复验图；次数来自原取证记录")
            else:
                print(f"{STAGES[name]}：已核验")
        print("这是本机已留存材料的复查。未重新操作应用；观感与发布许可需另行验收。")
    return 0 if result["status"] == "complete" else 2


if __name__ == "__main__":
    sys.exit(main())
