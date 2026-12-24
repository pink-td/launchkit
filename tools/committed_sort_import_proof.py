"""Prove a native committed-example import before any sorting operation."""
from __future__ import annotations

import hashlib
import json
import math
import re

from tools import markup_proof as M
from tools.committed_sort_sample import AUTHOR_CLASS, BUILTIN_CLASS, PROBES, builtin
from tools.data_reduction_proof import _stable_changes
from tools.native_table_sort_proof import _glyph, _record, _shape

KIND="native-table-import"
SCOPE=KIND+"/v1"
OP="table_import_step"
PROBE="sample:committed-sort-csv"
_SHA=re.compile(r"[a-f0-9]{64}\Z")
META=("archivePath","documentPath","sha256","bindingSha256","headers","rows","sourceClass","key")


def _digest(x):
    return hashlib.sha256(json.dumps(x,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()


def identity(x):
    if not isinstance(x,dict):return None
    public={k:x.get(k) for k in META}
    if public["sourceClass"] is None:public["sourceClass"]=AUTHOR_CLASS
    if public["key"] is None:public["key"]=PROBE
    if public["sourceClass"]==BUILTIN_CLASS:
        reference=builtin() or {}
        return public if reference and all(reference.get(k)==public[k] for k in META) else None
    if public["sourceClass"]!=AUTHOR_CLASS or public["key"]!=PROBE:return None
    if (not all(isinstance(public.get(k),str) and _SHA.fullmatch(public[k]) for k in ("sha256","bindingSha256")) or
        not all(isinstance(public.get(k),str) and 1<=len(public[k])<=120 for k in ("archivePath","documentPath"))):
        return None
    h,r=public["headers"],public["rows"]
    if (not isinstance(h,list) or not 2<=len(h)<=6 or any(not isinstance(t,str) or not t for t in h) or
        not isinstance(r,list) or not 3<=len(r)<=18 or any(not isinstance(row,list) or len(row)!=len(h) or
            not all(isinstance(v,str) and v for v in row) for row in r)):
        return None
    return public


def _source_sig(s,record=None):
    if record is None:return _digest([SCOPE,s["bindingSha256"],"no-sortable-table"])
    return _digest([SCOPE,s["bindingSha256"],record["key"],record["button"],
                    tuple(v[0] for v in record["header"]),record["matrix"]])


def _matches(r,s):
    return (r is not None and tuple(t[0] for t in r["header"])==tuple(s["headers"]) and
            r["matrix"]==tuple(map(tuple,s["rows"])))


def state_at(records,surface):
    try:
        if surface.get("kind")!=KIND or surface.get("scope")!=SCOPE:return None
        s=identity(surface.get("sourceExample"))
        if s is None:return None
        hits=[r for r in records if isinstance(r,dict) and r.get("kind")=="native-table-sort"]
        if not hits:return _source_sig(s)
        if len(hits)!=1:return None
        r=_record(hits,surface.get("key"))
        return _source_sig(s,r) if _matches(r,s) and r["button"]==surface.get("buttonKey") else None
    except (TypeError,ValueError,KeyError,OverflowError):return None


def accepted_binding(run,record,receipt_key="committedSortImport"):
    """Carry the genuine earlier chooser activation into a linked later scene."""
    try:
        s=identity(run.get("committedSortSample")); q=run.get(receipt_key)
        if (not s or not isinstance(q,dict) or q.get("sourceClass")!=s["sourceClass"] or
            q.get("key")!=s["bindingSha256"] or q.get("sha256")!=s["sha256"] or q.get("stamp")!=record["stamp"] or
            q.get("sameDocument") is not True or q.get("control") is not False or q.get("fileDelivered") is not True or
            not _matches(record,s)):
            return None
        return s["bindingSha256"]
    except (TypeError,KeyError,ValueError):return None


def _marks(observations,frames,col,all_groups):
    first=observations[0][1]
    seen=[]
    for i,row in enumerate(first["rows"]):
        label_boxes=[]
        for j,e in enumerate(row):
            masks=[]
            for fact,im in zip(observations,frames):
                for t in (1,2):
                    masks.append(_glyph(im[t],fact[t]["rows"][i][j][2]))
            if not all(x is not None for x in masks) or min(M._jaccard(masks[0],x) for x in masks[1:])<.65:continue
            change=_stable_changes(all_groups,e[2])
            if change<max(8,round(e[2][2]*e[2][3]*.055)):continue
            label_boxes.append((j,e[2],change))
        if len(label_boxes)>=2 and any(j==col for j,_,_ in label_boxes):
            seen.append(dict(slot=i,roi=M._roi([x for _,x,_ in label_boxes]),
                             sourceGlyphStablePixels=sum(n for _,_,n in label_boxes)))
    return seen


def verify(negative,one,two,plan):
    if (not isinstance(plan,list) or len(plan)!=1 or not isinstance(q:=plan[0],dict)
        or q.get("op")!=OP or q.get("value") not in PROBES or not isinstance(row:=q.get("row"),dict)):
        return None,0
    try:
        samples=[];frames=[];stamps=set();baseline=None;source=None
        for i,run in enumerate((negative,one,two)):
            s=identity(run.get("committedSortSample")); applied=run.get("tableImportReceipt")
            if (not s or s["bindingSha256"]!=row.get("sortImportKey") or s["key"]!=q.get("value") or not isinstance(applied,dict) or
                applied.get("sourceClass")!=s["sourceClass"] or applied.get("sha256")!=s["sha256"] or
                applied.get("key")!=s["bindingSha256"] or applied.get("sameDocument") is not True or
                applied.get("control") is not (i==0) or applied.get("fileDelivered") is not (i!=0)):
                return None,0
            if source is None:source=s
            elif source!=s:return None,0
            stamp=applied.get("stamp")
            if type(stamp) not in (int,float) or stamp<=0 or not math.isfinite(stamp) or stamp in stamps:return None,0
            stamps.add(stamp)
            audit=run.get("intercepted") or run.get("routing") or {}
            if any(v for k,v in audit.items() if k.startswith("blocked_") or k in ("request_outside_origin","page_error")):return None,0
            states=run.get("surfaces")
            if not isinstance(states,list) or len(states)!=3:return None,0
            records=[[q for q in t if isinstance(q,dict) and q.get("kind")=="native-table-sort"] for t in states]
            if records[0] or (not i and any(records)):return None,0
            observed=[None]+[_record(a) for a in records[1:]]
            if i:
                if any(len(t)!=1 for t in records[1:]) or not all(_matches(r,s) and r["stamp"]==stamp for r in observed[1:]):
                    return None,0
                if baseline is None:baseline=observed[1]
                if any(not _shape(baseline,p) for p in observed[1:]):return None,0
            images=M._frames(run)
            if not images:return None,0
            samples.append(observed);frames.append(images)
        bounded=[p[1] for p in samples[1:]]
        if not all(bounded):return None,0
        # Judge the real newly painted digits/labels, not the area of
        # decorative whitespace a site happens to put around its table.
        pairs=list(zip(samples,frames))
        selected=_marks(samples[1:],frames[1:],baseline["column"],pairs)
        if len(selected)<2:return None,0
        pixels=sum(q["sourceGlyphStablePixels"] for q in selected)
        roi=M._roi([baseline["box"]])
        proof=dict(kind=KIND,scope=SCOPE,key=baseline["key"],buttonKey=baseline["button"],
                   sourceExample=source,beforeSig=_source_sig(source),afterSig=_source_sig(source,baseline),
                   resultROI=roi,observedRowCount=len(source["rows"]),exactRowsInOriginalOrder=True,
                   rawOriginalTableRows=True,nativeImportWitnesses=selected,literalText=False,persistenceProved=False)
        caption="Original example" if source["sourceClass"]==AUTHOR_CLASS else "Anonymous test example"
        text=f'{caption}, {len(source["rows"])} rows in the native table'
        return dict(surface=proof,matched=[text],region=roi,targetROI=roi,pixels=pixels),pixels
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,AttributeError,OSError):
        return None,0
