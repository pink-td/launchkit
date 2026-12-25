"""Media stage for first-pass GitHub inputs. Never writes or fabricates legacy jobs.
The proof path is a continuous recording; independent controls/replays never enter the cut."""
import bisect,hashlib,json,math,re,shutil,subprocess,tempfile,os,sys,zipfile
from pathlib import Path
from datetime import datetime,timezone
from backend import evidence_reel as E
from backend.product_brief import plain,relate
from backend.core import ROOT,DATA
from backend.catalog import SCORES

class Blocked(ValueError):
    def __init__(self,stage,reason):super().__init__(reason);self.stage=stage;self.reason=reason
def finite(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def safe_roi(v):
    return isinstance(v,list) and len(v)==4 and all(finite(n) and 0<=n<=1.01 for n in v) and .001<v[2]<=1 and .001<v[3]<=1
def ident(did):
    if not re.fullmatch(r'(?:diag|offline-fixture)-[0-9a-f]{9,28}',did):raise Blocked('input','invalid_campaign_identifier')
    from tools.job_storage import job_dir
    return job_dir(did)
def check_vue_projection(gate,proof):
    """Reject stale, missing or changed evidence for an originally compiled Vue page."""
    from tools import vue2_static_precompile as vue
    mode="browser-static-with-official-vue2-precompile"
    def maybe(build):
        return isinstance(build,dict) and (build.get("mode")==mode or "vue2StaticProjection" in build)
    groups=[g.get("staticBuild") for g in gate.get("runs",[]) if g.get("entry")==proof.get("seedEntry")]
    final=proof.get("staticBuild")
    if not (maybe(final) or any(maybe(b) for b in groups)):
        return
    if len(groups)!=1 or not isinstance(groups[0],dict) or not isinstance(final,dict):
        raise Blocked("capture","vue_static_projection_evidence_disagreed")
    verified=groups[0].get("vue2StaticProjection")
    if (not isinstance(verified,dict) or verified!=final.get("vue2StaticProjection") or
        verified.get("schema")!=vue.PROFILE or verified.get("version")!=vue.VERSION or
        verified.get("entry")!=proof.get("seedEntry") or verified.get("entry") is None or
        any(verified.get(k) is not True for k in ("independentSyntaxParser","unmappedSourceBytesUnchanged")) or
        verified.get("ranRepositoryCodeDuringCompile") is not False or verified.get("compilerDiagnostics")!=0 or
        verified.get("lockedMembers")!={k:v[-1] for k,v in vue.PACKAGES.items()} or
        not all(re.fullmatch(r"[a-f0-9]{64}",str(verified.get(k))) for k in
                  ("sourceSha256","templateSha256","generatedSha256","reconstructedHtmlSha256")) or
        any(build.get("mode")!=mode or build.get("hostExecutedProjectCode") is not False or
            build.get("runtimeNetworkAccessed") is not False for build in (groups[0],final))):
        raise Blocked("capture","vue_static_projection_evidence_disagreed")

def require_verified_original_take(narrative, proof):
    # Use the same original-frame gate before calling the encoder that an
    # independent reviewer uses after delivery. A saved "verified" flag is
    # not a substitute for distinct original images of each operation.
    from tools.evidence_check import ERRORS, Unverified, raw_steps
    try:
        raw_steps(narrative, proof)
    except Unverified as exc:
        raise Blocked("capture", str(exc)) from None
    except ERRORS:
        raise Blocked("capture", "original_capture_artifact_unavailable_or_invalid") from None


def prepare(did):
    from backend.capture_versions import DELIVERED_V2,recognized
    from backend.github_trial import narrative_name
    folder=ident(did);trial_file=E.secure(folder,'trial.json');gate=E.read(trial_file);parent=E.read(E.secure(DATA,'diagnoses',did+'.json'))
    if gate.get('status')!='verified' or gate.get('filmPass') is not False or not gate.get('offline') or gate.get('runId')!=did:raise Blocked('builder','trusted_gate_not_confirmed')
    nar=E.secure(folder,narrative_name(parent));proof=E.read(E.secure(nar,'narrative.json'));bundle=E.read(E.secure(nar,'takes.json'))
    if proof.get('schema')!='launchkit.narrative_capture/v1' or proof.get('status')!='verified' or proof.get('sameSession') is not True:raise Blocked('capture','missing_one_continuous_verified_workflow')
    trial_sha=E.sha(trial_file)
    ver=recognized(gate.get('runnerSha256'),proof.get('narrativeRunnerSha256'),
                   trial=gate,proof=proof,parent=parent,trial_sha=trial_sha)
    if not ver or proof.get('trialRunnerSha256')!=gate.get('runnerSha256') or proof.get('trialSha256')!=trial_sha:raise Blocked('capture','unexpected_or_unpinned_narrative_runner_version')
    if ver.startswith("released-v2-"):
        from tools.job_storage import archive_path, allowed_archive
        digest=gate.get("archiveSha256")
        name=parent.get("archiveName") or (digest+".zip")
        if not isinstance(name,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,90}\.zip",name):
            raise Blocked("capture","historical_fixed_archive_not_available")
        try:
            a=archive_path(name)
            if not allowed_archive(a) or not a.is_file() or not 0<a.stat().st_size<=96_000_000 or E.sha(a)!=digest:
                raise Blocked("capture","historical_fixed_archive_not_available")
        except (OSError,ValueError) as exc:
            if isinstance(exc,Blocked):raise
            raise Blocked("capture","historical_fixed_archive_not_available") from None
        seed=proof["seedTakeIndex"]; seed_name=f"take{seed:02d}"
        evidence=next(e for e in gate["evidence"] if e["id"]==seed)
        witnesses=evidence.get("negativeAndReplay")
        if not isinstance(witnesses,dict):raise Blocked("capture","historical_independent_frames_not_available")
        def checked_original(name,h,limit,*,base=folder):
            try:
                p=E.secure(base,name)
                return (isinstance(h,str) and re.fullmatch(r"[a-f0-9]{64}",h) and p.is_file()
                        and 0<p.stat().st_size<=limit and E.sha(p)==h)
            except (OSError,ValueError):
                return False
        if not checked_original(seed_name+".clip",proof["seedTakeSha256"],64*1024**2):
            raise Blocked("capture","historical_seed_capture_not_available")
        for role in ("control","replay"):
            w=witnesses.get(role)
            file=seed_name+"-"+role+".jpg"
            if not (isinstance(w,dict) and w.get("file")==file and checked_original(file,w.get("sha256"),3500*1024)):
                raise Blocked("capture","historical_independent_frames_not_available")
    if ver==DELIVERED_V2:
        _check_previous_delivered_v2(parent,nar,proof,trial_sha,checked_original)
    proof['recognizedCaptureVersion']=ver
    if proof.get('repo')!=gate['repo'] or proof.get('revision')!=gate['revision'] or proof.get('archiveSha256')!=gate['archiveSha256']:raise Blocked('capture','narrative_provenance_mismatch')
    check_vue_projection(gate,proof)
    flags=proof.get('validation') or {}
    if not all(flags.get(k) is True for k in ('recordedActionsKeptOneBrowserSession','negativeMatchedForEveryMilestone','hasNativeIntermediateFramesForEveryMilestone','approvedForFinalEncoder')):raise Blocked('capture','control_replay_and_native_frame_gate_required')
    info=proof.get('clip') or {}
    if not isinstance(bundle,list) or len(bundle)!=1:raise Blocked('capture','ambiguous_source_recording')
    raw=E.valid_row(nar,bundle[0])
    if info.get('file')!=raw['file'] or info.get('sha256')!=raw['hash'] or info.get('times')!=raw['times']:raise Blocked('capture','source_timeline_identity_mismatch')
    secs=info.get('seconds',[])
    if len(secs)!=len(raw['times']) or len(secs)<5 or not all(finite(n) for n in secs) or sorted(secs)!=secs or secs[0]<-.01 or secs[-1]<.7:raise Blocked('capture','insufficient_recorded_timing')
    final=proof.get('resultFrame') or {}
    if not re.fullmatch(r'[\w-]{1,64}\.jpg',final.get('file','')) or not re.fullmatch(r'[0-9a-f]{64}',final.get('sha256','')):raise Blocked('capture','missing_original_result_frame')
    result=E.secure(nar,final['file'])
    if E.sha(result)!=final['sha256']:raise Blocked('capture','original_result_frame_hash_mismatch')
    if ver=='current':
        require_verified_original_take(nar,proof)
    st=proof.get('steps',[]);prepared=[]
    if not isinstance(st,list):raise Blocked('capture','invalid_workflow_receipt')
    existing=None
    if len(st)==1:
        from tools.single_outcome_story import matches_contract
        existing=proof.get('singleOutcomeContract')
        if (flags.get('singleCompleteWorkflow') is not True or flags.get('twoDistinctLinkedResults') is not False or
                proof.get('reason')!='single_complete_replay_verified_workflow' or not matches_contract(st[0],info,existing)):
            raise Blocked('capture','one_outcome_missing_complete_native_workflow')
        if (st[0].get("surface") or {}).get("kind")=="native-local-keypad":
            from tools.native_keypad import paired_source_evidence
            if not paired_source_evidence(gate,st[0]["surface"]):
                raise Blocked('capture','keypad_missing_second_independently_verified_expression')
        if (st[0].get("surface") or {}).get("kind")=="native-calculation-history":
            from tools.native_calculation_history import paired_source_evidence
            if not paired_source_evidence(gate,st[0]["surface"]):
                raise Blocked('capture','calculator_history_missing_independent_contrast_sum')
        # Re-check the original independent negative/positive witnesses, not
        # only the flags, and keep the same hash-bound continuous source clip.
        for key in ('controlFrame','replayFrame'):
            ev=st[0]['proof'][key]
            source=E.secure(nar,ev['file'])
            if not source.is_file() or E.sha(source)!=ev['sha256']:
                raise Blocked('capture','single_workflow_independent_frame_hash_mismatch')
    elif not 2<=len(st)<=8 or flags.get('twoDistinctLinkedResults') is not True:
        raise Blocked('capture','two_connected_outcomes_required')
    last_begin=-1;result_seen=set();actions_seen=set()
    for i,s in enumerate(st[:3]):
        a=s.get('actions') or []
        if not 1<=len(a)<=8 or any(p.get('op') not in ('fill','click','select','choose','press','enter','seedfile','choose_sample','paste_sample','fill_markup','ink','drag','adjust','toggle','check','highlight','drop_markup','workspace_markup','board_play','timer_transport','raster_scene','quiz_step','calendar_step','fill_native_markup','numeric_panel','local_tab','dated_record','pixel_grid','interval_task','palette_step','live_numeric_step','live_text_step','text_metrics_step','data_reduction','shadow_step','filter_step','merge_grid_step','table_sort_step','table_import_step','typing_complete','document_title_preview','rich_heading_preview','keypad_calculate','record_create','svg_series','nested_article','paired_csv_input','paired_csv_key','paired_table_compare','save_document_local','local_note_create','local_body_only_note','calculation_history','local_note_sidebar_create','local_note_sidebar_readback','empty_palette_generate','fragment_palette_resize','gradient_position_commit','markdown_heading_preview','local_task_card_create','local_categorized_note','fixed_lane_task_create') for p in a):raise Blocked('director','unsupported_recorded_operation')
        if any(p.get('op')=='nested_article' for p in a) and not (existing and existing.get('kind')=='native-workspace-article' and
                a[-1].get('op')=='nested_article' and sum(p.get('op')=='nested_article' for p in a)==1):
            raise Blocked('director','unbound_local_workspace_record')
        if any(p.get('op') in ('paired_csv_input','paired_csv_key','paired_table_compare') for p in a) and not (
                existing and existing.get('kind')=='native-paired-table-compare' and 3<=len(a)<=5 and
                [p.get('op') for p in a]==['paired_csv_input','paired_csv_input']+['paired_csv_key']*(len(a)-3)+['paired_table_compare']):
            raise Blocked('director','unbound_local_csv_pair')
        if any(p.get('op')=='save_document_local' for p in a) and not (
                existing and existing.get('kind')=='native-saved-document' and
                [p.get('op') for p in a]==['fill','fill','save_document_local']):
            raise Blocked('director','unbound_local_document_save')
        if any(p.get("op")=="local_body_only_note" for p in a):
            if not (existing and existing.get("kind")=="native-body-only-note" and
                    [p.get("op") for p in a]==["fill","local_body_only_note"]):
                raise Blocked("director","unbound_body_only_note")
            sf=existing.get("savedBeforeReopenFrame") or {}
            with zipfile.ZipFile(E.secure(nar,raw["file"])) as original:
                try:member=original.getinfo(str(sf["index"])+".jpg")
                except (KeyError,TypeError,ValueError):raise Blocked("capture","body_note_original_saved_frame_missing") from None
                if not 0<member.file_size<=3_500_000 or hashlib.sha256(original.read(member)).hexdigest()!=sf.get("sha256"):
                    raise Blocked("capture","body_note_original_saved_frame_mismatch")
        if any(p.get('op')=='local_note_create' for p in a) and not (
                existing and existing.get('kind')=='native-note-collection' and
                [p.get('op') for p in a]==['fill','fill','local_note_create']):
            raise Blocked('director','unbound_local_note_card')
        if any(p.get('op')=='calculation_history' for p in a) and not (
                existing and existing.get('kind')=='native-calculation-history' and
                [p.get('op') for p in a]==['click','click','click','calculation_history']):
            raise Blocked('director','unbound_calculator_history')
        if any(p.get('op')=='local_categorized_note' for p in a) and not (
                existing and existing.get('viewKind')=='local-note-with-native-category' and
                s.get('resultKind')=='native-local-categorized-note' and
                [p.get('op') for p in a]==['fill','select','local_categorized_note']):
            raise Blocked('director','unbound_native_categorized_note_operations')
        if any(p.get('op')=='fixed_lane_task_create' for p in a) and not (
                existing and existing.get('viewKind')=='fixed-task-in-verified-original-column' and
                s.get('resultKind')=='native-fixed-lane-task' and
                [p.get('op') for p in a]==['click','fill','fill','fixed_lane_task_create']):
            raise Blocked('director','unbound_native_fixed_task_operations')
        if any(p.get('op')=='local_task_card_create' for p in a) and not (
                existing and existing.get('viewKind')=='local-task-in-original-column' and
                s.get('resultKind')=='native-local-task-card' and
                [p.get('op') for p in a]==['click','fill','select','local_task_card_create']):
            raise Blocked('director','unbound_native_task_card_operations')
        if any(p.get('op')=='markdown_heading_preview' for p in a) and not (
                existing and existing.get('viewKind')=='same-pane-markdown-heading' and
                s.get('resultKind')=='native-markdown-heading-preview' and
                [p.get('op') for p in a]==['fill','markdown_heading_preview']):
            raise Blocked('director','unbound_markdown_heading_operations')
        if any(p.get('op')=='gradient_position_commit' for p in a) and not (
                existing and existing.get('viewKind')=='original-gradient-position-and-css' and
                s.get('resultKind')=='native-gradient-position' and
                [p.get('op') for p in a] in (['fill','gradient_position_commit'],['click','fill','gradient_position_commit'])):
            raise Blocked('director','unbound_native_gradient_position')
        if any(p.get('op')=='fragment_palette_resize' for p in a) and not (
                existing and existing.get('viewKind')=='same-document-resized-native-palette' and
                s.get('resultKind')=='native-fragment-palette' and
                [p.get('op') for p in a]==['adjust','fragment_palette_resize']):
            raise Blocked('director','unbound_fragment_palette_operations')
        if any(p.get('op')=='empty_palette_generate' for p in a) and not (
                existing and existing.get('viewKind')=='same-session-counted-native-palette' and
                s.get('resultKind')=='native-empty-palette' and
                [p.get('op') for p in a]==['fill','empty_palette_generate']):
            raise Blocked('director','unbound_empty_palette_operations')
        if any(p.get('op') in ('local_note_sidebar_create','local_note_sidebar_readback') for p in a) and not (
                existing and existing.get('kind')=='native-note-sidebar' and
                [p.get('op') for p in a]==['fill','fill','local_note_sidebar_create','local_note_sidebar_readback']):
            raise Blocked('director','unbound_local_note_sidebar_operations')
        identity=tuple((x.get('op'),x.get('label'),x.get('probe')) for x in a)
        if identity in actions_seen and not any(x.get('op')=='adjust' for x in a):raise Blocked('director','duplicated_operation_and_object_is_not_a_second_story_beat')
        actions_seen.add(identity)
        b,peak,end=(s.get(k) for k in ('beginSec','resultSec','endSec'));fr=s.get('resultFrameIndex')
        if not all(finite(x) for x in (b,peak,end)) or not (last_begin<=b<=peak<=end+.08) or not isinstance(fr,int) or not 0<fr<len(secs):raise Blocked('capture','invalid_step_chronology')
        idx=s.get('beginFrameIndex',max(0,min(fr-1,bisect.bisect_right(secs,b)-1)));last_begin=end-.12
        if type(idx) is not int or not 0<=idx<fr:raise Blocked('capture','invalid_begin_frame')
        from tools.single_outcome_story import negative_witness
        if s.get('rawCDPFrames',0)<1 or not negative_witness(s.get('proof'),s.get('resultKind')):raise Blocked('capture','scene_missing_intermediate_and_control_proof')
        if fr<=idx or abs(secs[fr]-peak)>max(2.0,end-b):raise Blocked('capture','no_observed_result_between_step_boundaries')
        visible=s.get('visibleResult');visible=' · '.join(plain(x,90) for x in visible[:3]) if isinstance(visible,list) else plain(visible,150)
        if s.get('resultIsLiteralText',True):
            from tools.offline_trial import EMPTY_FEEDBACK
            if EMPTY_FEEDBACK.search(visible):raise Blocked('director','empty_feedback_is_not_a_positive_product_outcome')
        from tools.business_outcome import bound
        component=s.get('surface')
        if not bound(component):raise Blocked('director','unbound_visual_change_is_not_verified_product_outcome')
        state=(component['key'],component['afterSig'])
        if not visible or state in result_seen or int(s.get('pixels',0))<16 or not safe_roi(s.get('resultROI')):raise Blocked('capture','distinct_native_result_region_required')
        result_seen.add(state);control=s.get('control')
        if not safe_roi(control):raise Blocked('capture','invalid_control_bounds')
        action=s.get('actionSec');settle=s.get('firstResultSec')
        if not all(finite(v) for v in (action,settle)) or not b-.05<=action<=settle<=end+.05:raise Blocked('director','missing_observed_native_action_clock')
        first_fact=bisect.bisect_left(secs,settle-.001,idx+1,fr+1)
        first_verified=first_fact if idx<first_fact<=fr and abs(secs[first_fact]-settle)<=.35 else None
        clock=dict(act=max(0,min(1,(action-b)/max(.001,end-b))),settle=max(0,min(1,(settle-b)/max(.001,end-b))),recordedSeconds=end-b)
        # This is capture evidence, not a directive from a repo or a prompt.
        # Offer only the first native, built-in file picker with no setup or
        # intermediate user actions. Keep original intermediate source frames.
        picker=s.get("builtInRasterInput") or {}
        csv=proof.get("nativeCsvWorkflow") or {}
        file_op=(a[-1].get("op"),a[-1].get("probe"))
        original_picker=(file_op==("raster_scene","raster:import") and picker.get("nativeChooser") is True and
                         picker.get("delivery")=="trusted-native-filechooser" and
                         re.fullmatch(r"[a-f0-9]{64}",str(picker.get("sha256","")))) or (
                         file_op==("choose_sample","sample:csv") and csv.get("sameDocument") is True and
                         bool(s.get("demoInputs")) and s["demoInputs"]==[csv.get("syntheticInput")])
        if (i==0 and ver=="current" and len(a)==1 and original_picker and first_verified is not None and
                .30<=settle-action<=1.15 and 0<clock["act"]<clock["settle"]<1):
            fractions=[(secs[k]-b)/(end-b) for k in range(idx+1,first_verified) if action<secs[k]<settle]
            if 1<=len(fractions)<=19:
                clock["verifiedFileArrivalSamples"]=fractions
        setup=[]
        for point in a[:-1]:
            when=point.get("atSec");roi=point.get("nativeControlROI")
            if (point.get("setupOnly") is True and point.get("op") in ("fill","click","select","choose","quiz_step","calendar_step","local_tab") and
                finite(when) and b-.03<=when<action and safe_roi(roi) and
                roi[2]<=.70 and roi[3]<=.36):
                setup.append({"op":point["op"],"fraction":round(max(0,(when-b)/max(.001,end-b)),5),
                              "roi":roi,"basis":"recorded native control before the final action"})
        if setup:clock["setup"]=setup[:4 if (existing or {}).get("kind") in ("native-workspace-article","native-paired-table-compare") else 3]
        chosen=[p for p in a if p.get('probe') and not p.get('setupOnly')] or [p for p in a if p.get('probe')];lead=chosen[0] if chosen else a[-1]
        cue=plain(a[-1].get('label',''),55)
        row=dict(raw,id=i,op=lead['op'],label=cue,value=plain(lead.get('probe',''),75),
                 control=control,effect=s['resultROI'],resultROI=s['resultROI'],point=control[:2],resultKind=s.get('resultKind','native-text'),resultIsLiteralText=s.get('resultIsLiteralText',True),
                 after=visible,before=prepared[-1]['after'] if prepared else '',change=visible,purpose=cue+' → '+visible,
                 surface=component,linkage=s.get('linkage'),pixels=int(s['pixels']),sourceRange=[raw['times'][idx],raw['times'][fr]],sourceFrames=[idx,fr],firstVerifiedSourceFrame=first_verified,sourceClock=clock,actions=a,proved=True)
        if existing and existing.get("kind")=="native-note-sidebar" and (s.get("nativeSaveReadback") or {}).get("cameraFrames"):
            from backend.cinema.complete_workflow_lens import sidebar_capture_points
            with zipfile.ZipFile(E.secure(nar,raw["file"])) as original:
                def frame_at(k):
                    member=original.getinfo(f"{k}.jpg")
                    if not 80<=member.file_size<=3_500_000:raise ValueError("Invalid sidebar camera frame")
                    return original.read(member)
                points=sidebar_capture_points(s,info,frame_at)
            # This path always retains the full 1600x1000 work area. If
            # a required patch would be too small at that fit, keep the
            # previously verified camera rather than shrink readable proof.
            saved_title=next((w["roi"] for w in existing.get("terminalWitnesses",[])
                              if w.get("role")=="saved-sidebar-title"),None)
            if points and all(safe_roi(r) and r[2]*1587>=24.5 and r[3]*992>=14.5
                              for r in (saved_title,row["resultROI"],points["controls"][2])):
                row["noteSidebarCamera"]=points
        if existing and existing.get('viewKind') in ('single-native-action','edit-to-read-only-preview','retained-record-creation','paired-native-csv-comparison','local-saved-document-readback','same-session-calculation-history','same-session-counted-native-palette','same-document-resized-native-palette','original-gradient-position-and-css','local-task-in-original-column','fixed-task-in-verified-original-column'):
            from backend.cinema.comparison_lens import _union_roi
            extras=[{k:w[k] for k in ('role','roi','literalText','value')}
                    for w in existing['terminalWitnesses']]
            identity=None
            for w in sorted(extras,key=lambda x:x['role']):
                identity=tuple(w['roi']) if identity is None else _union_roi(identity,w['roi'])
            row.update(singleNativeWitnesses=extras,identityVerified=True,verifiedIdentityROI=list(identity),
                       controlROI=control)
        # Only a browser-observed human-readable chosen option may become a selection caption. Numeric option indexes are not labels.
        picked=next((x for x in reversed(a) if x.get('op')=='choose' and x.get('label') and x.get('probe')==x.get('label')),None)
        if picked:row['selectionContext']={'optionLabel':plain(picked['label'],65),'value':plain(picked['probe'],65),'basis':'recorded visible option'}
        if component.get("kind") in ("native-numeric-panel","native-live-numeric","native-live-text","native-text-metrics") and safe_roi(component.get("labelROI")):
            row["nativeResultContext"]={"kind":"native-readonly-result-label","visibleInResultFrame":True,
                                        "roi":component["labelROI"],"label":plain(component.get(
                                            "resultLabel" if component.get("kind") in ("native-live-text","native-text-metrics") else "label"),45)}
        prepared.append(row)
    return folder,nar,gate,proof,prepared
def _check_previous_delivered_v2(parent,nar,proof,trial_sha,checked_original):
    # New contract is deliberately limited to an already technically screened
    # silent candidate. It cannot recover a missing or modified original by
    # turning an unrecognized capture into a fresh success.
    from backend.evidence_reel import REELS
    rid=parent.get('nativeCandidate')
    if not isinstance(rid,str) or not re.fullmatch(r'[a-f0-9]{16}',rid):
        raise Blocked('capture','historical_native_candidate_not_available')
    try:
        base=E.secure(REELS,rid);doc=E.read(E.secure(base,'review.json'),1_500_000);film=E.secure(base,'film.mp4')
        if not isinstance(doc,dict):raise ValueError()
        original_hash=doc.get('sha256');bytes_=doc.get('bytes');clip=proof.get('clip') or {}
        exact=(doc.get('schema')=='studio/native-campaign/v1' and doc.get('id')==rid and doc.get('source')==proof['id'] and
               all(doc.get(k)==proof.get(k) for k in ('repo','revision','archiveSha256')) and
               doc.get('provenance')=='native-github-single-session' and doc.get('recognizedCaptureVersion')=='current' and
               doc.get('technicalCandidate') is True and doc.get('releaseApproved') is False and doc.get('operatorSupplement') is None and
               doc.get('trialSha256')==trial_sha and doc.get('narrativeSha256')==E.sha(E.secure(nar,'narrative.json')) and
               doc.get('sourceClipSha256')==clip.get('sha256') and isinstance(original_hash,str) and re.fullmatch(r'[a-f0-9]{64}',original_hash) and
               type(bytes_) is int and 1<=bytes_<=150*1024**2 and film.is_file() and film.stat().st_size==bytes_ and E.sha(film)==original_hash)
        if not exact:raise ValueError()
        _assert_video_only_receipt(doc)
        evidence=(doc.get('cut') or {}).get('nativeDecodedChecks')
        if not isinstance(evidence,list) or not 2<=len(evidence)<=120:
            raise ValueError()
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        raise Blocked('capture','historical_native_candidate_not_available') from None
    steps=proof.get('steps')
    if not isinstance(steps,list) or not 1<=len(steps)<=8:
        raise Blocked('capture','historical_continuous_witnesses_not_available')
    from tools.single_outcome_story import negative_witness
    for idx,step in enumerate(steps):
        facts=step.get('proof') if isinstance(step,dict) else None
        if (not isinstance(facts,dict) or step.get('id')!=idx or facts.get('independentReplays')!=2 or
            not negative_witness(facts,step.get('resultKind')) or
            facts.get('separateLiveReplayMatchedContinuousTake') is not True):
            raise Blocked('capture','historical_continuous_witnesses_not_available')
        tags=[]
        for role in ('control','replay'):
            item=facts.get(role+'Frame'); name=f'{role}-step{idx:02d}.jpg'
            if not isinstance(item,dict) or item.get('file')!=name or not checked_original(name,item.get('sha256'),3500*1024,base=nar):
                raise Blocked('capture','historical_continuous_witnesses_not_available')
            tags.append(item['sha256'])
        if tags[0]==tags[1]:raise Blocked('capture','historical_continuous_witnesses_not_available')


def signature():
    files=('backend/product_campaign.py','backend/film_direction.py','backend/release_preview.py','tools/pinned_browser_release.py','tools/registry_prepare.py','tools/reviewed_vendor_projection.py','tools/locked_cdn_assets.py','tools/locked_cdn_fetch.py','tools/locked_cdn_npm.py','tools/locked_cdn_git.py','backend/product_brief.py','backend/cinema/reel_render.py','backend/cinema/native_lens.py','backend/cinema/linked_native_lens.py','backend/cinema/launch_cut.py','backend/cinema/authorized_audio_retime.py','backend/cinema/shadow_lens.py','backend/cinema/reading_lens.py','backend/cinema/board_lens.py','backend/cinema/timer_lens.py','backend/cinema/raster_lens.py','backend/cinema/quiz_lens.py','backend/cinema/calendar_lens.py','backend/cinema/default_native_hook.py','backend/cinema/palette_lens.py','backend/cinema/readout_lens.py','backend/cinema/readout_question.py','backend/cinema/frame_check.py','backend/reel_audio.py','backend/editing/studio_score.py','tools/offline_trial.py','tools/compact_github_browser_source.py','tools/public_git_browser_tree.py','tools/source_preview_dependencies.py','tools/source_preview_dependencies.cjs','tools/documented_browser_entry.py','tools/visible_product_link.py','tools/classic_tailwind_projection.py','tools/module_preflight.py','tools/pinned_node_runtime.py','tools/module_preflight_ast.cjs','tools/archive_route.py','tools/narrative_capture.py','tools/evidence_check.py','tools/native_csv_empty_baseline.py','tools/seeded_csv_filter.py','tools/seeded_csv_narrative.py','tools/replaced_csv_grid_probe.py','tools/rebuilt_csv_narrative.py','tools/business_outcome.py','tools/seed_fallback.py','tools/verified_seed_handoff.py','backend/cinema/surface_proof.py','tools/media_workspace.py','tools/demo_inputs.py','tools/dataset_proof.py','tools/offline_ts.py','backend/capture_versions.py','backend/repo_shape.py','backend/cinema/action_clock.py','backend/cinema/native_value_proof.py','backend/cinema/comparison_lens.py','backend/cinema/sound_check.py','backend/cinema/launch_art.py','tools/local_samples.py','tools/scene_intent.py','tools/job_storage.py','tools/entry_gate.py','tools/visible_workspace.py','tools/workflow_hints.py','tools/native_action_scope.py','tools/modal_record_scene.py','tools/modal_record_action.py','tools/persisted_record_proof.py','tools/local_named_collection_action.py','tools/local_named_collection_flow.py','tools/nested_record_proof.py','tools/nested_article_action.py','tools/nested_article_proof.py','tools/scene_route.py','tools/local_form_scene.py','tools/local_collection_cluster.py','tools/inventory_native_proof.py','tools/markup_proof.py','tools/native_markdown_drop.py','tools/native_markdown_editor.py','tools/native_markup_workspace.py','tools/native_numeric_panel.py','tools/native_numeric_result.py','tools/numeric_panel_transport.py','tools/native_local_tabs.py','tools/native_dated_form.py','tools/native_dated_record_proof.py','tools/dated_record_flow.py','tools/native_pixel_grid.py','tools/native_pixel_grid_proof.py','tools/native_svg_series.py','tools/native_svg_series_proof.py','tools/native_interval_widgets.py','tools/native_interval_action.py','tools/native_interval_result.py','tools/native_palette_widgets.py','tools/native_palette_action.py','tools/native_palette_proof.py','tools/native_empty_palette.py','tools/native_fragment_palette.py','tools/native_gradient_position_action.py','tools/native_gradient_position_proof.py','tools/native_empty_markdown.py','tools/native_task_lanes.py','tools/native_fixed_lane_task.py','tools/native_categorized_note.py','tools/native_local_record_proof.py','tools/vue2_static_precompile.py','tools/vue2_static_ast.cjs','tools/vue2_static_cache.py','tools/native_shadow_action.py','tools/native_shadow_widgets.py','tools/native_shadow_proof.py','tools/native_collection_filter_action.py','tools/native_collection_filter_widgets.py','tools/native_collection_filter_proof.py','tools/data_reduction_action.py','tools/data_reduction_widgets.py','tools/data_reduction_proof.py','tools/live_numeric_widgets.py','tools/live_numeric_action.py','tools/live_numeric_proof.py','tools/live_text_widgets.py','tools/live_text_action.py','tools/live_text_proof.py','tools/text_metrics_widgets.py','tools/text_metrics_action.py','tools/text_metrics_proof.py','tools/optional_telemetry.py','tools/optional_display.py','tools/optional_display_ast.cjs','tools/cloudflare_optional_beacon.py','tools/committed_text_sample.py','tools/single_outcome_story.py','backend/cinema/complete_workflow_lens.py','backend/cinema/native_state_matte.py','tools/native_board_proof.py','tools/native_merge_grid_rules.py','tools/native_merge_grid_view.py','tools/native_merge_grid_proof.py','tools/native_table_sort_widgets.py','tools/native_table_sort_proof.py','tools/native_table_sort_rules.py','tools/native_paired_table_compare.py','tools/paired_csv_inputs.py','tools/paired_csv_result_view.py','tools/paired_csv_numeric_result.py','tools/native_saved_document.py','tools/native_note_collection.py','tools/native_note_sidebar.py','tools/native_body_only_note.py','tools/native_typing_completion.py','tools/native_typing_proof.py','tools/native_document_title.py','tools/native_document_title_proof.py','tools/native_rich_heading.py','tools/native_rich_heading_proof.py','tools/native_keypad.py','tools/keypad_readout_reflow.py','tools/native_calculation_history.py','tools/preview_contract.py','tools/committed_sort_sample.py','tools/committed_sort_import_action.py','tools/committed_sort_import_proof.py','tools/offline_browser_capabilities.py','tools/native_timer_proof.py','tools/native_quiz_proof.py','tools/native_calendar_scene.py','tools/native_calendar_proof.py','tools/local_image_sample.py','tools/native_raster_range.py','tools/raster_scene_proof.py','tools/ink_surface.py','backend/cinema/brush_sound.py','tools/react_module_map.cjs','tools/react_export_slice.cjs','tools/react_link_worker.py','tools/browser_export_visibility.cjs','tools/browser_vendor.py','tools/browser_vendor_link.py','tools/browser_cjs.py','tools/browser_cjs_ast.cjs','tools/offline_react.py','tools/react_npm_runtime.py','tools/react_npm_runtime_ast.cjs','tools/inline_svg_style.py','tools/declared_public_image.py','tools/yarn_lock_view.py','tools/declared_source_alias.py','tools/offline_tailwind.py','tools/tailwind_theme_facts.py','tools/tailwind_theme_ast.cjs','tools/tailwind_class_facts.py','tools/tailwind_class_ast.cjs','tools/vendor_local_react/PROVENANCE.json','tools/vendor_local_react18/PROVENANCE.json','tools/vendor_local_react18/react-runtime-dom.mjs','tools/vendor_local_react18/react-dom.mjs')
    from tools.source_preview_dependencies import dependency_path, profile as source_profile
    source_preview=source_profile(ROOT)
    if source_preview is not None:
        from tools.launchkit_doctor import _RENDER_LOCKS
        def file_digest(rel):
            if rel in _RENDER_LOCKS:
                value=E.sha(dependency_path(ROOT,*rel.split("/")))
                if value!=_RENDER_LOCKS[rel]:
                    raise Blocked("edit","local_verified_render_dependency_changed")
                return value
            return E.sha(E.secure(ROOT,*rel.split("/")))
    else:
        def file_digest(rel):
            return E.sha(E.secure(ROOT,*rel.split("/")))
    return hashlib.sha256(''.join(file_digest(p) for p in files).encode()).hexdigest()
def _final_tracks(info,expected_duration,*,video_only):
    def bad():raise Blocked('screening','unexpected_final_tracks')
    try:
        streams=info['streams'];d=float(info['format']['duration'])
        if not isinstance(streams,list) or not all(isinstance(s,dict) for s in streams):bad()
        videos=[s for s in streams if s.get('codec_type')=='video']
        audio=[s for s in streams if s.get('codec_type')=='audio']
        v=videos[0]
        if not (15<=d<=30 and abs(d-expected_duration)<=.10 and
                (v.get('width'),v.get('height'),v.get('codec_name'))==(1920,1080,'h264')):bad()
        if video_only:
            if len(streams)!=1 or len(videos)!=1:bad()
        elif not audio or audio[0].get('codec_name')!='aac':
            bad()
    except (KeyError,IndexError,TypeError,OverflowError):bad()
    except ValueError as exc:
        if isinstance(exc,Blocked):raise
        bad()
    return d


def _assert_video_only_receipt(doc):
    cut=doc.get('cut') or {}
    if (doc.get('audioMode')!='video-only' or cut.get('audioMode')!='video-only' or
        cut.get('soundtrack') is not None or cut.get('audioEdit') is not None or cut.get('scoreCues')!=[]):
        raise Blocked('screening','unexpected_video_only_receipt')
    _final_tracks(dict(streams=doc.get('streams'),format={'duration':doc.get('duration')}),cut.get('duration'),video_only=True)


def build(did,operator_key=None,*,recut_from=None,private_finish=None):
    from backend.cinema.reel_render import render
    folder,nar,gate,proof,rows=prepare(did)
    record=E.read(E.secure(DATA,'diagnoses',did+'.json'))
    kind='native-github-single-session' if record.get('sourceClass')=='public-github' and record.get('officialSource')=='https://codeload.github.com/'+gate['repo']+'/zip/'+gate['revision'] else 'synthetic-local-regression'
    subset=None
    if record.get("sourceCoverage"):
        from tools import compact_github_browser_source as compact
        from tools.job_storage import archive_path
        try:
            subset=compact.for_task(record,archive_path(record.get("archiveName")))
        except (ValueError,OSError,TypeError) as exc:
            raise Blocked("input","unverified_browser_subset_lineage") from exc
        expected=compact.scope_summary(subset)
        if (operator_key or recut_from is not None or private_finish is not None or
            (gate.get("repo"),gate.get("revision"),gate.get("archiveSha256"))!=
              (record.get("repo"),record.get("revision"),record.get("archiveSha256")) or
            gate.get("browserSubset")!=expected or proof.get("browserSubset")!=expected):
            raise Blocked("input","browser_subset_not_bound_to_original_capture")
        kind=compact.FILM_PROVENANCE
    author=record.get("recoveryMode")=="author-browser-release"
    if author:
        from backend.release_preview import verify_lineage
        if operator_key or kind!="native-github-single-session" or not verify_lineage(record,gate["repo"],gate["revision"],gate["archiveSha256"]):
            raise Blocked("input","unverified_author_release_lineage")
        kind="author-browser-release"
    chosen=record.get("selectedEntry")
    if chosen:
        if (record.get("recoveryMode")!="operator-selected-entry" or record.get("firstPass") is not False or not record.get("parent") or kind!="native-github-single-session" or chosen!=gate.get("selectedEntry") or chosen!=proof.get("selectedEntry") or chosen!=proof.get("seedEntry")):raise Blocked("input","manual_entry_identity_not_bound_to_same_capture")
        kind="operator-selected-entry"
    elif gate.get("selectedEntry") or proof.get("selectedEntry"):raise Blocked("input","unexpected_manual_entry_in_automatic_task")
    match=operator_meta=operator_path=operator_info=None
    if operator_key:
        from backend.assisted_media import checked_match
        try:match,operator_meta,operator_path=checked_match(did,operator_key,nar,rows)
        except ValueError as exc:raise Blocked('supplement',str(exc)) from None
        kind='operator-assisted-cut' if kind in ('native-github-single-session','operator-selected-entry') else 'synthetic-local-regression'
    single=(len(rows)==1 and proof.get('validation',{}).get('singleCompleteWorkflow') is True)
    brief=E.read(E.secure(DATA,'diagnoses',did+'-brief.json'));brief=relate(brief,proof['steps'][:len(rows)],complete_one=single,single_contract=proof.get('singleOutcomeContract'))
    if brief.get('repo')!=gate['repo'] or brief.get('revision')!=gate['revision']:raise Blocked('research','brief_revision_mismatch')
    before=plain(rows[0].get('value') or rows[0]['label'],40)
    then=plain(rows[-1].get('value') or rows[-1]['label'],40)
    hook=(before+' → '+then) if before!=then else plain(brief.get('title'),50)
    # Research language stays traceable to the documented product and observed controls.
    # Instrumentation descriptions (e.g. SVG shape counts) belong in the receipt, not ad copy.
    first_row=rows[0];graphic=not first_row.get('resultIsLiteralText',True)
    title=plain(brief.get('title'),48)
    documented=plain(brief.get('documentedPosition'),160)
    opening=(first_row['label'] if graphic else hook)
    final=plain(rows[-1]['label'] if not rows[-1].get('resultIsLiteralText',True) else rows[-1]['after'],64)
    seed=int(rows[-1]['hash'][:12],16);is_tactile=any(x['op'] in ('drag','adjust','toggle','shadow_step') or x['resultKind'] in ('svg','canvas') for x in rows)
    family=(2,5,8) if is_tactile else (0,1,4) if before.replace('.','').isdigit() else (3,6,7)
    songs=[k for k in SCORES if SCORES[k]['family'] in family] if recut_from is not None else []
    score=songs[seed%len(songs)] if songs else None
    colors=('246276','62c8bb','ffae78') if family==(0,1,4) else ('373e5b','abbadc','eca978') if is_tactile else ('3a4750','b0c1aa','e3a36c')
    # The optional user's preference tunes only the framing and edit of proven material.
    from backend import film_direction
    preference=film_direction.validated(record.get('filmDirection'))
    colors=film_direction.colors(preference,colors)
    # This is an edit specification, not an invented historic "ready" job.
    from backend.product_brief import creative_premise
    brief['editorialPremise']=creative_premise(brief,rows)
    edit_spec=dict(nativeProduction=True,completeWorkflow=single,filmDirection=preference,editorialPremise=brief['editorialPremise'],request=dict(repo=gate['repo']),brief=dict(problem=opening,documentedPosition=documented,documentedFriction=brief.get('documentedFriction'),documentedUseCases=brief.get('documentedUseCases') or []),productTitle=plain(brief.get('title'),60),
                   finalPlan=dict(soundtrack=score,bpm=SCORES[score]['bpm'] if score else 108,studio=dict(palette=colors,arrangement='breaks' if is_tactile else 'pulse' if family==(0,1,4) else 'chamber')))
    intent=dict(opening=opening,ending=final)
    recipe=signature();input_sha=rows[0]['hash']
    assist_id=(operator_meta['sha256']+operator_key+E.sha(E.secure(ROOT,'backend','assisted_media.py'))+E.sha(E.secure(ROOT,'tools','recording_match.py'))) if match else ''
    recut_audio=None
    if recut_from is not None:
        from backend.cinema.authorized_audio_retime import ID,DIGEST
        if (operator_key or kind!='native-github-single-session' or
            not isinstance(recut_from,str) or not ID.fullmatch(recut_from)):
            raise Blocked('input','recut_requires_an_explicitly_approved_original_local_candidate')
        from backend.evidence_reel import REELS
        saved=E.secure(REELS,recut_from)
        original=E.read(E.secure(saved,'review.json'));med=E.secure(saved,'film.mp4')
        audio_sha=original.get('sha256')
        cuts=original.get('cut') or {};streams=original.get('streams') or []
        if (original.get('id')!=recut_from or original.get('provenance')!='native-github-single-session' or
            original.get('source')!=did or original.get('revision')!=gate['revision'] or
            original.get('archiveSha256')!=gate['archiveSha256'] or original.get('sourceClipSha256')!=input_sha or
            original.get('narrativeSha256')!=E.sha(nar/'narrative.json') or original.get('technicalCandidate') is not True or
            not isinstance(audio_sha,str) or not DIGEST.fullmatch(audio_sha) or not med.is_file() or E.sha(med)!=audio_sha or
            len([s for s in streams if s.get('codec_type')=='audio' and s.get('codec_name')=='aac'])!=1 or
            not isinstance(cuts.get('segments'),list) or not isinstance(cuts.get('scoreCues'),list)):
            raise Blocked('input','existing_audio_source_is_missing_or_no_longer_matches_its_local_receipt')
        recut_audio=dict(id=recut_from,sha256=audio_sha,path=med,segments=cuts['segments'],cues=cuts['scoreCues'])
    direction_identity=('film-direction/1:'+json.dumps(preference,sort_keys=True,separators=(',',':'))) if preference else ''
    rid=hashlib.sha256((did+recipe+gate['archiveSha256']+input_sha+assist_id+direction_identity+
                        ('existing-audio-retime/1:'+recut_audio['sha256'] if recut_audio else 'video-only/1')).encode()).hexdigest()[:16]
    video_only=recut_audio is None
    from tools.job_storage import writable_media
    from tools.media_workspace import enough_for
    qa_d=(kind=='synthetic-local-regression')
    if qa_d and not writable_media(folder):raise Blocked('edit','legacy_fixture_read_only')
    private=private_finish is not None
    if private:
        from tools.private_evidence_finish import renderer_context
        if kind!='native-github-single-session' or author or chosen or operator_key or recut_from is not None:
            raise Blocked('edit','private_finish_requires_the_original_native_capture')
        dest=renderer_context(private_finish,did,folder,nar,gate,proof,rows)
    else:
        dest=E.secure(folder,'qa-screening') if qa_d else E.secure(DATA,'reels')
        dest.mkdir(exist_ok=True)
    out=E.secure(dest,rid)
    if out.exists():
        if private:raise Blocked('delivery','private_finish_output_already_exists')
        doc=E.read(E.secure(out,'review.json'))
        if video_only:_assert_video_only_receipt(doc)
        return doc if doc.get('sha256')==E.sha(E.secure(out,'film.mp4')) else _bad()
    scratch=dest if private else E.scratch_root();pending=E.secure(scratch,'ready-'+rid)
    if not private and pending.exists() and not qa_d:
        if video_only:_assert_video_only_receipt(E.read(E.secure(pending,'review.json')))
        return E.promote(pending,out,rid)
    if qa_d:enough_for(dest,48*1024**2)
    if shutil.disk_usage(dest).free<E.MIN_FREE+4*1024*1024 or shutil.disk_usage(scratch).free<E.MIN_FREE+65*1024*1024:raise Blocked('edit','insufficient_space_to_render_safely')
    with tempfile.TemporaryDirectory(prefix='reel-',dir=scratch) as temp:
        work=Path(temp)
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(work)
        source_dir=nar
        if private:
            from tools.private_evidence_finish import copy_clip
            source_dir=copy_clip(work,nar,private_finish)
        if match:
            from backend.assisted_media import render_sources
            try:source_dir,rows,operator_info=render_sources(work,nar,rows,match,operator_meta,operator_path)
            except (ValueError,OSError,subprocess.SubprocessError) as exc:raise Blocked('supplement',str(exc)[:160]) from None
        try:cut=render(work,source_dir,edit_spec,intent,rows,E.tool,E.MIN_FREE,recut_audio=recut_audio,video_only=video_only)
        except (OSError,subprocess.SubprocessError,ValueError) as exc:raise Blocked('screening','render_or_native_frame_gate: '+str(exc)[:146]) from None
        checks=cut.get('nativeDecodedChecks') or []
        action_checks=[c for c in checks if not c.get('verificationRole')]
        if len(action_checks)<2*len(rows) or len({s['scene'] for s in action_checks})!=len(rows):raise Blocked('screening','native_decoded_proof_missing')
        drawing=any(r.get('resultKind')=='ink-canvas' for r in rows)
        if drawing and sorted(c.get('verificationRole') for c in checks if str(c.get('verificationRole','')).startswith('same-final-canvas-mark-'))!=['same-final-canvas-mark-1']*2+['same-final-canvas-mark-2']*2:raise Blocked('screening','final_canvas_must_preserve_both_native_marks')
        if edit_spec['completeWorkflow']:
            from backend.cinema.complete_workflow_lens import native_result_reveal,series_reveal_witnesses
            if native_result_reveal(rows[0]):
                from backend.cinema.reel_render import FPS
                scenes=[s for s in cut.get('segments',[]) if s.get('role')=='result' and isinstance(s.get('actionClock'),dict)]
                if len(scenes)!=1:raise Blocked('screening','record_reveal_action_clock_missing')
                chosen=scenes[0];mark=chosen['actionClock']
                early=round(chosen['start']*FPS)+mark['revealFrame']
                expected={'record-first-original-result':early,'record-original-result-held':early+round(1.2*FPS)}
                focused=[c for c in checks if c.get('verificationRole') in expected]
                if (len(focused)!=2 or {c['verificationRole']:c.get('frame') for c in focused}!=expected or
                        any(c.get('sourceSha256')!=rows[0]['hash'] or c.get('sourceROI')!=rows[0]['resultROI'] or
                            not rows[0]['sourceFrames'][0]<c.get('sourceIndex',-1)<=rows[0]['sourceFrames'][1] for c in focused)):
                    raise Blocked('screening','original_record_must_show_at_its_proven_reveal_and_hold')
                original_src={c["frame"]:c["sourceIndex"] for c in focused}
                for role,roi in series_reveal_witnesses(rows[0]).items():
                    slot="svg-reveal-name" if role=="svg-series-name" else "svg-reveal-trace"
                    roles={slot+"-"+name.removeprefix("record-"):frame for name,frame in expected.items()}
                    xs=[c for c in checks if c.get("verificationRole") in roles]
                    if (len(xs)!=2 or {c["verificationRole"]:c["frame"] for c in xs}!=roles or
                        any(c.get("sourceSha256")!=rows[0]["hash"] or tuple(c.get("sourceROI") or ())!=tuple(roi) or
                            c.get("sourceIndex")!=original_src[c["frame"]] or c.get("literalText") is not False for c in xs)):
                        raise Blocked("screening","both_original_series_witnesses_must_decode_at_reveal_and_hold")
            baseline=[c for c in checks if c.get('verificationRole')=='single-complete-workflow-original-baseline']
            if (len(baseline)!=2 or len({c.get('frame') for c in baseline})!=2 or
                    any(c.get('sourceIndex')!=rows[0]['sourceFrames'][0] or c.get('sourceSha256')!=rows[0]['hash'] for c in baseline)):
                raise Blocked('screening','single_workflow_opening_must_use_original_pre_action_workspace')
            tails=[c for c in checks if c.get('verificationRole')=='single-complete-workflow-original-result']
            if (len(tails)!=2 or len({c.get('frame') for c in tails})!=2 or
                    any(c.get('sourceIndex')!=rows[0]['sourceFrames'][1] or c.get('sourceSha256')!=rows[0]['hash'] for c in tails)):
                raise Blocked('screening','single_workflow_original_result_must_remain_readable_in_ending')
            compare=[c for c in checks if c.get('verificationRole')=='single-complete-original-comparison-before']
            if (len(compare)>1 or any(c.get('sourceIndex')!=rows[0]['sourceFrames'][0] or
                    c.get('sourceSha256')!=rows[0]['hash'] or c.get('sourceROI')!=rows[0]['resultROI'] or
                    c['frame']!=max(x['frame'] for x in tails) for c in compare)):
                raise Blocked('screening','comparison_must_use_original_pre_action_surface')
            for w in rows[0].get('singleNativeWitnesses',[]):
                role='single-native-'+w['role']
                witnesses=[c for c in checks if c.get('verificationRole')==role]
                expected_count=(len(rows[0]['surface']['swatchWitnesses'])
                                if w['role'] in ('palette-native-colors','palette-labels') else 0)
                if (len(witnesses)!=2 or {c.get('frame') for c in witnesses}!={c['frame'] for c in tails} or
                        any(c.get('sourceIndex')!=rows[0]['sourceFrames'][1] or
                            c.get('sourceSha256')!=rows[0]['hash'] or c.get('sourceROI')!=w['roi'] or
                            c.get('literalText') is not w['literalText'] or c.get('visibleResult')!=w['value'] or
                            len(c.get('nativeSubregions') or [])!=expected_count for c in witnesses)):
                    raise Blocked('screening','single_workflow_complete_native_witness_missing')
        if any(r.get("resultKind")=="native-rich-heading-preview" for r in rows):
            from backend.cinema.complete_workflow_lens import rich_heading_bounds
            if len(rows)!=1:raise Blocked("screening","ambiguous_native_heading_workflow")
            actor=rows[0];native_area=rich_heading_bounds(actor)
            action_rows=[c for c in checks if str(c.get("verificationRole","")).startswith("rich-heading-complete-action-view-")]
            if (not native_area or len(action_rows)!=2 or
                    {c["verificationRole"] for c in action_rows}!={"rich-heading-complete-action-view-type","rich-heading-complete-action-view-preview"} or
                    len({c.get("frame") for c in action_rows})!=2 or
                    any(tuple(c.get("sourceROI") or ())!=native_area[0] or c.get("sourceSha256")!=actor["hash"] or
                        c.get("literalText") is not False or not actor["sourceFrames"][0]<=c.get("sourceIndex",-1)<=actor["sourceFrames"][1]
                        for c in action_rows)):
                raise Blocked("screening","rich_heading_action_must_keep_original_title_and_format")
        if any(r.get('resultKind')=='native-box-shadow' for r in rows) and not operator_key:
            linked=cut['director'].get('comparison') or {}
            baseline=[q for q in checks if q.get('verificationRole')=='shadow-native-original-baseline']
            if (linked.get('kind')!='native-shadow-translation' or len(baseline)!=1 or
                baseline[0].get('sourceIndex')!=rows[0]['sourceFrames'][0] or baseline[0].get('sourceSha256')!=rows[0]['hash']):
                raise Blocked('screening','shadow_opening_must_preserve_original_workspace')
            end_frames=None
            for side,r in enumerate(rows):
                s=r['surface']
                for mode,key in (('preview','paintROI'),('css','cssROI')):
                    exact=[q for q in checks if q.get('verificationRole')==f'shadow-native-{mode}-{side+1}']
                    frames={q.get('frame') for q in exact}
                    if (len(exact)!=2 or len(frames)!=2 or end_frames is not None and frames!=end_frames or
                        any(q.get('sourceIndex')!=r['sourceFrames'][1] or q.get('sourceSha256')!=r['hash'] or
                            q.get('sourceROI')!=s[key] or q.get('literalText') is not (mode=='css') or
                            mode=='css' and (q.get('visibleResult')!=s['value'] or q['screenROI'][3]<23) for q in exact)):
                        raise Blocked('screening','both_ready_shadow_states_need_native_picture_and_css_after_encoding')
                    end_frames=frames
        if cut['director'].get('openingSource')=='original_native_readout_baseline':
            expected={'readout-original-before':rows[0]['sourceFrames'][0],
                      'readout-original-result':rows[-1]['sourceFrames'][1],
                      'readout-original-end-label':rows[-1]['sourceFrames'][1],
                      'readout-original-action-label-1':rows[0]['sourceFrames'][1],
                      'readout-original-action-label-2':rows[1]['sourceFrames'][1]}
            if cut['director'].get('readoutOpening')=='native-readout-context-question-v1':
                expected.update({'readout-question-original-controlLayer':rows[0]['sourceFrames'][0],
                                 'readout-question-original-labelLayer':rows[0]['sourceFrames'][0]})
            if cut['director'].get('metricSecondary'):
                for suffix in ('value','label'):
                    expected["secondary-metric-ending-"+suffix]=rows[-1]['sourceFrames'][1]
                    for i in range(2):
                        token=f"secondary-metric-action-{i+1}-{suffix}"
                        views=[c for c in checks if c.get('verificationRole')==token]
                        if (len(views)!=1 or views[0].get('sourceIndex')!=rows[i]['sourceFrames'][1] or
                                views[0].get('sourceSha256')!=rows[0]['hash']):
                            raise Blocked('screening','secondary_original_statistic_missing_during_action')
            for role,index in expected.items():
                views=[c for c in checks if c.get('verificationRole')==role]
                if (len(views)!=2 or len({c.get('frame') for c in views})!=2 or
                    any(c.get('sourceIndex')!=index or c.get('sourceSha256')!=rows[0]['hash'] for c in views)):
                    raise Blocked('screening','original_readout_and_its_full_native_label_must_survive')
        if cut['director'].get('openingSource')=='original_native_palette_baseline':
            expected={'palette-original-before':rows[0]['sourceFrames'][0],
                      'palette-original-result':rows[-1]['sourceFrames'][1],
                      'palette-original-visible-hex':rows[-1]['sourceFrames'][1]}
            for role,index in expected.items():
                views=[c for c in checks if c.get('verificationRole')==role]
                if (len(views)!=2 or len({c.get('frame') for c in views})!=2 or
                    any(c.get('sourceIndex')!=index or c.get('sourceSha256')!=rows[0]['hash'] for c in views)):
                    raise Blocked('screening','palette_original_before_result_and_hex_must_survive')
        comparison=cut['director'].get('comparison') or {}
        if any(r.get('resultKind')=='native-collection-filter' for r in rows) and not operator_key and comparison.get('kind')!='native-filtered-collection':
            raise Blocked('screening','filter_must_show_both_original_checked_subsets')
        if any(r.get('resultKind')=='native-table-import' for r in rows) and not operator_key:
            if comparison.get('kind')!='native-imported-table-order':raise Blocked('screening','table_import_must_close_on_both_native_states')
            for i in (0,1):
                shown=[c for c in checks if c.get('verificationRole')==f'comparison-original-{i+1}']
                if (len(shown)!=2 or len({q['frame'] for q in shown})!=2 or any(q.get('sourceIndex')!=rows[i]['sourceFrames'][1] or
                        q.get('sourceSha256')!=rows[i]['hash'] or q.get('sourceROI')!=rows[i]['resultROI'] for q in shown)):
                    raise Blocked('screening','same_imported_table_both_native_orders_must_decode')
        if cut['director'].get('openingSource')=='native_verified_result_preview':
            previews=[c for c in checks if c.get('verificationRole')=='default-opening-original-result']
            if (len(previews)!=1 or previews[0].get('sourceIndex')!=rows[0]['sourceFrames'][1]
                    or previews[0].get('sourceSha256')!=rows[0]['hash']):
                raise Blocked('screening','default_preview_must_decode_against_original_verified_result')
        # A separate reveal gate never replaces the existing action and native
        # comparison checks. Verify the exact same source at the first displayed
        # result and through a full readability window before promotion.
        linked=cut.get("linkedNativeEvidence") or []
        if linked:
            from backend.cinema.linked_native_lens import HOLD_FRAMES,details as linked_rois,select as linked_select
            family=linked_select(rows)
            if not video_only or family is None or len(linked)!=2:
                raise Blocked('screening','linked_native_evidence_unbound')
            for i,(mark,r) in enumerate(zip(linked,rows)):
                if not isinstance(mark,dict) or mark.get("row")!=i or type(mark.get("firstFrame")) is not int:
                    raise Blocked('screening','linked_native_evidence_unbound')
                for role,idx in (("reveal",mark["firstFrame"]),("held",mark["firstFrame"]+HOLD_FRAMES)):
                    for label,roi in {"linked-main":r["resultROI"],**linked_rois(r)}.items():
                        matches=[q for q in checks if q["frame"]==idx and q.get("verificationRole")==label+"-"+role]
                        if (len(matches)!=1 or not r["firstVerifiedSourceFrame"]<=matches[0]["sourceIndex"]<=r["sourceFrames"][1]
                            or matches[0]["sourceSha256"]!=r["hash"] or tuple(matches[0]["sourceROI"])!=tuple(roi)):
                            raise Blocked('screening','linked_native_first_and_held_result_mismatch')
            if family=="native-interval-chart":
                q=[z for z in checks if z.get("verificationRole")=="linked-opening-baseline"]
                if len(q)!=1 or q[0]["sourceIndex"]!=rows[0]["sourceFrames"][0] or q[0]["sourceSha256"]!=rows[0]["hash"]:
                    raise Blocked('screening','linked_native_workspace_opening_not_original')
        if comparison.get('kind')=='native-timer-transport':
            from collections import Counter
            baseline=[c for c in checks if c.get('verificationRole') and not c['verificationRole'].startswith('linked-')]
            labels=Counter(c['verificationRole'] for c in baseline)
            correct=Counter({'timer-opening-native-baseline':1,'timer-comparison-native-baseline':2,'timer-comparison-native-hold':2})
            if labels!=correct or any(c.get('sourceIndex')!=(rows[1]['sourceFrames'][1] if c['verificationRole']=='timer-comparison-native-hold' else rows[0]['sourceFrames'][0])
                                     for c in baseline):
                raise Blocked('screening','timer_opening_and_both_exact_original_clock_states_required')
        elif comparison.get('kind')=='native-calendar-day':
            from collections import Counter
            labels=Counter(c.get('verificationRole') for c in checks if c.get('verificationRole'))
            expected=Counter({'calendar-opening-original-day':1,'comparison-original-1':2,'comparison-original-2':2,
                              'calendar-result-original-date-header':2})
            if labels!=expected or any(c['sourceIndex']!=(
                    rows[0]['sourceFrames'][0] if c['verificationRole']=='calendar-opening-original-day'
                    else rows[0 if c['verificationRole']=='comparison-original-1' else 1]['sourceFrames'][1])
                    for c in checks if c.get('verificationRole')):
                raise Blocked('screening','calendar_comparison_requires_native_day_event_and_exact_date')
        elif comparison.get('kind')=='native-quiz-progression':
            from collections import Counter
            labels=Counter(c.get('verificationRole') for c in checks if c.get('verificationRole'))
            expected=Counter({'quiz-opening-original-start':1,'comparison-original-1':2,'comparison-original-2':2})
            if labels!=expected or any(c['sourceIndex']!=(
                    rows[0]['sourceFrames'][0] if c['verificationRole']=='quiz-opening-original-start'
                    else rows[1 if c['verificationRole']=='comparison-original-2' else 0]['sourceFrames'][1])
                    for c in checks if c.get('verificationRole')):
                raise Blocked('screening','quiz_invitation_and_two_native_question_frames_required')
        elif comparison.get('kind') in ('native-raster-grayscale','native-raster-brightness'):
            from collections import Counter
            labels=Counter(c.get('verificationRole') for c in checks if c.get('verificationRole'))
            expected=Counter({'raster-opening-original-color':1,'comparison-original-1':2,'comparison-original-2':2})
            if labels!=expected or any(c.get('sourceIndex')!=(rows[1]['sourceFrames'][1] if c['verificationRole']=='comparison-original-2' else rows[0]['sourceFrames'][1])
                                       for c in checks if c.get('verificationRole')):
                raise Blocked('screening','raster_comparison_and_native_color_opening_required')
        elif comparison.get('kind')=='native-filtered-collection':
            from collections import Counter
            labels=Counter(c.get('verificationRole') for c in checks if c.get('verificationRole'))
            expected=Counter({'comparison-original-1':2,'comparison-original-2':2})
            frames=None
            for i,r in enumerate(rows):
                regions=[(f'row-{j+1}',roi) for j,roi in enumerate(r['surface']['retainedRowROIs'])]
                regions.append(('condition',r['control']))
                for label,roi in regions:
                    role=f'filter-end-side-{i+1}-{label}';expected[role]=2
                    selected=[p for p in checks if p.get('verificationRole')==role]
                    current={p['frame'] for p in selected}
                    if (len(selected)!=2 or len(current)!=2 or frames is not None and current!=frames or
                        any(p['sourceIndex']!=r['sourceFrames'][1] or p['sourceSha256']!=r['hash'] or
                            p['sourceROI']!=roi or p['screenROI'][3]<20 for p in selected)):
                        raise Blocked('screening','filter_both_native_results_need_two_proven_rows')
                    frames=current
            if labels!=expected:raise Blocked('screening','filtered_collection_comparison_witness_count_mismatch')
        elif comparison.get('kind')=='native-shadow-translation':
            from collections import Counter
            labels=Counter(c.get('verificationRole') for c in checks if c.get('verificationRole'))
            required=Counter({'shadow-native-original-baseline':1,'shadow-native-preview-1':2,'shadow-native-css-1':2,
                              'shadow-native-preview-2':2,'shadow-native-css-2':2})
            if labels!=required:raise Blocked('screening','shadow_comparison_requires_both_native_pictures_and_css')
        elif comparison and sorted(c.get('verificationRole') for c in checks if c.get('verificationRole'))!=['comparison-original-1']*2+['comparison-original-2']*2:
            raise Blocked('screening','both_originals_required_in_final_comparison')
        f=work/'film.mp4';info=json.loads(subprocess.check_output([E.tool('ffprobe'),'-v','error','-show_entries','format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate','-of','json',str(f)],timeout=15))
        d=_final_tracks(info,cut['duration'],video_only=video_only)
        if video_only:
            audioQC=dict(status='not-applicable',reason='video-only-no-audio-stream')
        else:
            from backend.cinema.sound_check import verify_audio
            try:audioQC=verify_audio(E.tool('ffmpeg'),f,d)
            except (ValueError,OSError,subprocess.SubprocessError) as exc:raise Blocked('screening','final_audio: '+str(exc)[:125]) from None
        doc=dict(audioMode='video-only' if video_only else 'approved-existing-audio',audioQC=audioQC,schema='studio/native-campaign/v1',id=rid,source=did,repo=gate['repo'],revision=gate['revision'],archiveSha256=gate['archiveSha256'],
          trialSha256=E.sha(folder/'trial.json'),narrativeSha256=E.sha(nar/'narrative.json'),sourceClipSha256=input_sha,recipeSha256=recipe,operatorSupplement=operator_info,
          recognizedCaptureVersion=proof['recognizedCaptureVersion'],automaticFirstPass=kind=='native-github-single-session' and not bool(operator_key) and recut_from is None and record.get('firstPass',True) and proof['recognizedCaptureVersion']=='current',continuity='separate operator capture plus automatic source' if operator_key else 'one recorded application session',
          workflowMode='one-complete-result' if edit_spec['completeWorkflow'] else 'two-linked-results',
          created=datetime.now(timezone.utc).isoformat(),provenance=kind,selectedEntry=chosen or None,releaseApproved=False,technicalCandidate=True,
          duration=d,bytes=f.stat().st_size,sha256=E.sha(f),streams=info['streams'],research=brief,cut=cut,
          limitations=['Only observed same-session outcomes are certified.','Commercial quality, brand use and distribution rights require human review.'])
        if subset:
            doc.update(sourceCoverage=compact.COVERAGE,compactTree=subset,
                       sourceBuildReproduced=False,automaticFirstPass=False)
            doc["limitations"].append("Real browser workflow from verified files of the exact commit. The full source archive and omitted images are not included.")
        if preference is not None:doc.update(filmDirection=preference)
        if video_only:_assert_video_only_receipt(doc)
        if private:doc.update(automaticFirstPass=False,privateFinish=dest.name,originalDiagnosisSha256=private_finish.parent_sha)
        if author:
            doc.update(authorRelease=record["authorRelease"],sourceArchiveSha256=record["sourceArchiveSha256"],
                       sourceBuildReproduced=False,automaticFirstPass=False)
        bundle=work/'delivery';bundle.mkdir()
        for name in ('film.mp4','poster.jpg','contact.jpg'):(work/name).replace(bundle/name)
        (bundle/'review.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
        if qa_d:
            # This directory contains only the four new outputs of this synthetic test.
            # Python has an individual emitted candidate, not a general move/cleanup tool.
            if (bundle.resolve()!=bundle or bundle.parent!=work or work.parent!=scratch or out!=E.secure(folder,'qa-screening',rid) or out.exists() or bundle.drive!=out.drive or sorted(x.name for x in bundle.iterdir())!=['contact.jpg','film.mp4','poster.jpg','review.json'] or doc.get('provenance')!='synthetic-local-regression' or E.sha(bundle/'film.mp4')!=doc['sha256']):raise Blocked('delivery','invalid_synthetic_owned_workspace')
            bundle.rename(out);return doc
        if private:
            if (bundle.resolve()!=bundle or bundle.parent!=work or work.parent!=dest or out.exists() or
                    out!=E.secure(dest,rid) or sorted(x.name for x in bundle.iterdir())!=['contact.jpg','film.mp4','poster.jpg','review.json'] or
                    E.sha(bundle/'film.mp4')!=doc['sha256']):raise Blocked('delivery','private_finish_owned_workspace_unverified')
            bundle.rename(out)
            return doc
        bundle.replace(pending)
        return E.promote(pending,out,rid)
def _bad():raise Blocked('delivery','existing_candidate_checksum_mismatch')
if __name__=='__main__':
    try:
        m=build(sys.argv[1],sys.argv[2] if len(sys.argv)==3 else None);print(json.dumps({'id':m['id'],'duration':m['duration'],'sha256':m['sha256']}),flush=True)
    except Exception as exc:
        print(json.dumps({'stage':getattr(exc,'stage','edit'),'error':str(exc)[:250],'stagedId':getattr(exc,'stagedId',None)}),flush=True);sys.exit(1)
