"""Film a verified original editor that legitimately replaces its data table."""
from contextlib import nullcontext
from time import monotonic
import re
from tools import local_samples as L, replaced_csv_grid_probe as P
from tools.seeded_csv_narrative import Unverified,scene

SCOPE="cold-verified-file-import-and-author-rerender-in-original-editor/1"
LINK="same_original_editor_after_csv_import_retains_all_fields_despite_table_rebuild"
SHA=re.compile(r"[0-9a-f]{64}")


def matches(take):
    payload=take.payload
    if not isinstance(payload,tuple) or len(payload)!=3:return False
    _,specs,s=payload
    return (isinstance(specs,list) and len(specs)==1 and isinstance(specs[0],dict) and
            (specs[0].get("op"),specs[0].get("probe"))==("choose_sample",P.KEY) and isinstance(s,dict) and
            s.get("kind")=="native-rebuilt-table-import" and s.get("scope")==P.IMPORT_SCOPE and
            s.get("sameDocument") is True and s.get("sameSection") is False and
            s.get("originalEditorPreviouslyHidden") is True and
            bool(re.fullmatch(r"native-csv-editor:[0-9a-f]{24}",str(s.get("key","")))) and
            all(SHA.fullmatch(str(s.get(k,""))) for k in ("beforeSig","afterSig")) and s["beforeSig"]!=s["afterSig"])


def audit_link(link,a,b):
    if not all(isinstance(q,dict) for q in (link,a,b)):
        return False
    x,y=a.get("surface"),b.get("surface")
    if not isinstance(x,dict) or not isinstance(y,dict):return False
    template=L.dataset(P.KEY)["rows"]
    return (link.get("scope")==SCOPE and link.get("sameDocument") is True and
            link.get("differentOriginalStartAndEditRegions") is True and
            link.get("sameOriginalEditRegionForFilter") is True and link.get("allOriginalFieldsPreserved")==4 and
            x.get("kind")=="native-rebuilt-table-import" and x.get("scope")==P.IMPORT_SCOPE and
            x.get("sameDocument") is True and x.get("sameSection") is False and
            x.get("originalEditorPreviouslyHidden") is True and
            x.get("originalHeaderAfter")==["#",*template[0]] and
            x.get("originalTableAfter")==[[str(i+1),*row] for i,row in enumerate(template[1:])] and
            y.get("kind")=="native-rebuilt-table-filter" and y.get("scope")==P.FILTER_SCOPE and
            y.get("sameDocument") is True and y.get("sameOriginalEditRegion") is True and
            y.get("tableRebuiltByOriginalApp") is True and y.get("originalColumnCount")==4 and
            y.get("originalRowAfter")==["1",*template[1]] and b.get("linkage")==LINK)


def capture(browser,snapshot,entry,take,identity,*,deadline,session,restore,camera,routing_clean):
    if not matches(take) or identity!=L.dataset(P.KEY)["identity"]:return None
    _,specs,seed=take.payload
    def run(mode):
        if deadline-monotonic()<12:raise Unverified("capture","bounded_csv_workflow_time_exhausted")
        with session(browser,snapshot,entry) as (page,requests):
            row,_=restore(page,specs[0])
            with (camera(page) if mode=="camera" else nullcontext()) as recording:
                imported=P.perform_import(page,row,control=mode=="import-control",keep_binding=True)
                if not isinstance(imported,tuple) or len(imported)!=2 or not routing_clean([requests]):
                    raise Unverified("action","native_original_csv_workspace_did_not_replay")
                seed_local,dom_handle=imported
                if mode=="import-control":
                    filtered=None
                else:
                    filtered=P.perform_filter(page,imported,control=mode=="filter-control")
                    if not filtered or filtered["stamp"]!=seed_local["stamp"] or filtered["beforeSig"]!=seed_local["afterSig"]:
                        raise Unverified("result","original_edit_region_not_proved_after_csv_import")
                # The context owns all handles. Only serial observations leave.
                del dom_handle,imported
            if not routing_clean([requests]):raise Unverified("action","native_csv_workflow_attempted_unapproved_route")
            return seed_local,filtered,dict(requests),list(recording.native) if recording else [],list(recording.issues) if recording else []

    cold_control=run("import-control");first=run("positive");second=run("positive")
    filter_control=run("filter-control");film=run("camera")
    if len({a[0]["stamp"] for a in (cold_control,first,second,filter_control,film)})!=5:
        raise Unverified("capture","independent_csv_document_sessions_not_distinct")
    a1=P.verify_import(cold_control[0],first[0],second[0])
    a2=P.verify_import(cold_control[0],film[0],second[0])
    b1=P.verify(filter_control[1],first[1],second[1])
    b2=P.verify(filter_control[1],film[1],second[1])
    if not all((a1,a2,b1,b2)):raise Unverified("result","same_original_csv_editor_route_did_not_replay")
    a,b=a2["surface"],b2["surface"]
    if not (all(a[k]==seed[k]==a1["surface"][k] for k in ("beforeSig","afterSig")) and
            b==b1["surface"] and a["afterSig"]==b["beforeSig"] and b["beforeSig"]!=b["afterSig"] and
            a2["nativeColumnGlyphs"]==16 and b2["visuallyMatchedOriginalGlyphs"]==4 and b2["tableReplacedByAuthor"] is True):
        raise Unverified("result","native_csv_route_changed_original_columns_or_import_identity")
    a.update(key=seed["key"],before={"matchingRows":0},after={"matchingRows":4})
    b.update(key=seed["key"],before={"matchingRows":4},after={"matchingRows":1},tableRebuiltByOriginalApp=True)
    selected=film[0]["plan"]["row"]
    at_open=scene(a2,film[0],cold_control[0]["frames"],second[0]["frames"],operation="choose_sample",
                  label=selected["label"],probe=P.KEY,target=selected,time=film[0]["actionAt"],frames=film[0]["frames"],
                  cameras=[a[2] for a in (cold_control,first,second,film)],link="pinned_verified_seed")
    at_filter=scene(b2,film[1],filter_control[1]["frames"],second[1]["frames"],operation="fill",
                    label="Filter the original CSV table",probe=film[1]["value"],target={"box":film[1]["field"]},
                    time=film[1]["actionAt"],frames=film[1]["frames"],
                    cameras=[a[2] for a in (filter_control,first,second,film)],link=LINK)
    link=dict(scope=SCOPE,syntheticInput=identity,csvSurfaceKey=seed["key"],sameDocument=True,
              differentOriginalStartAndEditRegions=True,sameOriginalEditRegionForFilter=True,allOriginalFieldsPreserved=4,
              initialSignature=a["beforeSig"],importSignature=a["afterSig"],filteredSignature=b["afterSig"])
    return [at_open,at_filter],film[3],film[4],film[2],link
