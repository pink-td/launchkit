"""One continuous, independently re-proven native CSV import and filter."""
from contextlib import nullcontext
from time import monotonic

from tools import local_samples as L
from tools import native_csv_empty_baseline as opened, seeded_csv_filter as filtered

SCOPE="cold-verified-import-and-filter-on-the-same-csv-table/1"


class Unverified(ValueError):
    def __init__(self,stage,reason):
        super().__init__(reason)
        self.stage,self.reason=stage,reason


def matches(take):
    payload=take.payload
    if not isinstance(payload,tuple) or len(payload)!=3:return False
    _,specs,surface=payload
    return (isinstance(specs,list) and len(specs)==1 and isinstance(specs[0],dict) and
            (specs[0].get("op"),specs[0].get("probe"))==("choose_sample",opened.KEY) and
            filtered.seed_data(dict(syntheticInput=L.dataset(opened.KEY)["identity"],surface=surface)) is not None)


def joined(a,b,seed):
    """Same original synthetic input, visible table, and exact adjoining states."""
    x,y=a.get("surface"),b.get("surface")
    basis=b.get("previousSeed")
    if not all(isinstance(z,dict) for z in (x,y,basis)):return False
    return (x.get("beforeBaselineKind")==opened.SCOPE and x.get("originalWorkspaceTransition") is True and
            b.get("filterContinuationScope")==filtered.SCOPE and
            basis.get("knownInputSha256")==seed["syntheticInput"]["sha256"] and
            x.get("key")==y.get("key")==basis.get("surfaceKey")==seed["surface"].get("key") and
            x.get("beforeSig") and x["beforeSig"]!=x.get("afterSig") and
            x["afterSig"]==y.get("beforeSig")==basis.get("afterSig")==seed["surface"].get("afterSig") and
            y["beforeSig"]!=y.get("afterSig") and y.get("after")=={"matchingRows":1})


def capture(browser,snapshot,entry,take,identity,*,deadline,session,restore,camera,routing_clean):
    if not matches(take) or identity!=L.dataset(opened.KEY)["identity"]:return None
    _,specs,surface=take.payload
    seed=dict(surface=surface,syntheticInput=identity)

    def run(mode):
        if deadline-monotonic()<12:
            raise Unverified("capture","bounded_csv_flow_time_exhausted")
        try:
            with session(browser,snapshot,entry) as (page,requests):
                row,_=restore(page,specs[0])
                if not opened.eligible(page,row):
                    if mode=="import-control" and routing_clean([requests]):return None
                    raise Unverified("action","native_empty_csv_workspace_or_picker_not_bound")
                # Only the fifth cold context supplies the continuous film.
                with (camera(page) if mode=="camera" else nullcontext()) as recording:
                    imported=opened.perform(page,row,control=mode=="import-control",snapshot=snapshot,entry=entry)
                    if not imported or not routing_clean([requests]):
                        raise Unverified("action","native_csv_import_or_exact_route_unverified")
                    if mode!="import-control":
                        if not imported.get("actualNativeChooser"):raise Unverified("action","native_csv_picker_not_verified")
                        narrowed=filtered.perform(page,seed,control=mode=="filter-control")
                        if not narrowed or narrowed.get("originalDocument")!=imported.get("stamp"):
                            raise Unverified("result","native_csv_filter_did_not_prove_the_same_imported_table")
                    else:narrowed=None
                if not routing_clean([requests]):raise Unverified("action","native_csv_workflow_attempted_unapproved_route")
                return row,imported,narrowed,dict(requests),list(recording.native) if recording else [],list(recording.issues) if recording else []
        except Unverified:raise
        except (RuntimeError,ValueError,TypeError,KeyError,IndexError) as why:
            if getattr(why,"stage",None) is not None:
                raise Unverified(why.stage,why.reason) from None
            raise Unverified("result","native_csv_context_facts_unavailable") from None

    hover_import=run("import-control")
    if hover_import is None:return None
    first=run("positive")
    second=run("positive")
    hover_filter=run("filter-control")
    main=run("camera")
    if not len({x[1]["stamp"] for x in (hover_import,first,second,hover_filter,main)})==5:
        raise Unverified("capture","independent_csv_document_sessions_not_distinct")
    stages=(first,second,main)
    if any(a[1]["actualTable"]["rows"]!=main[1]["actualTable"]["rows"] for a in stages[:2]):
        raise Unverified("result","native_csv_imported_table_not_stable_between_runs")
    open_a=opened.verify(hover_import[1],first[1],second[1],seed_row=main[0])
    open_m=opened.verify(hover_import[1],main[1],second[1],seed_row=main[0])
    filter_a,_=filtered.verify(hover_filter[2],first[2],second[2],seed)
    filter_m,_=filtered.verify(hover_filter[2],main[2],second[2],seed)
    if not (all((open_a,open_m,filter_a,filter_m)) and joined(open_a,filter_a,seed) and joined(open_m,filter_m,seed) and
            all(x["surface"]==y["surface"] for x,y in ((open_a,open_m),(filter_a,filter_m)))):
        raise Unverified("result","same_csv_import_and_filter_not_independently_reproduced")

    def scene(check,run,control,replay,*,operation,label,probe,target,time,frames,cameras,link):
        x,y,w,h=target["box"]
        box=[(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]
        region=list(check.get("resultROI") or check["targetROI"])
        return dict(actual=dict(frames=frames,actions=[dict(op=operation,label=label,probe=probe,at=time,
                     setupOnly=False,nativeControlROI=box)],plan=[dict(row=target)],surfaces=run["surfaces"],visible=run["visible"]),
                    text=check["matched"][0],surface=check["surface"],roi=region,effect=region,
                    pixels=check["pixels"],linkage=link,control=dict(frames=control),replica=replay[-1][1],routing=cameras)
    import_step=scene(open_m,main[1],hover_import[1]["frames"],second[1]["frames"],operation="choose_sample",
                      label=main[0]["label"],probe=opened.KEY,target=main[0],time=main[1]["actionAt"],frames=main[1]["frames"],
                      cameras=[x[3] for x in (hover_import,first,second,main)],link="pinned_verified_seed")
    live=main[2]["plan"]
    filter_step=scene(filter_m,main[2],hover_filter[2]["surfaceFrames"],second[2]["surfaceFrames"],operation="fill",
                      label=live["row"]["label"],probe=live["value"],target=live["row"],time=main[2]["actionAt"],
                      frames=main[2]["surfaceFrames"],cameras=[x[3] for x in (hover_filter,first,second,main)],
                      link="same_unchanged_native_csv_table_filtered_after_import")
    link=dict(scope=SCOPE,syntheticInput=identity,csvSurfaceKey=open_m["surface"]["key"],sameDocument=True,
              initialSignature=open_m["surface"]["beforeSig"],importSignature=open_m["surface"]["afterSig"],
              filteredSignature=filter_m["surface"]["afterSig"],originalEmptyPrompt=open_m["emptyBaseline"],
              originalArchiveAssetHashes=main[1]["originalArchiveAssets"])
    return [import_step,filter_step],main[4],main[5],main[3],link
