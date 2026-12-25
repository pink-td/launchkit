"""Qualification of a single already-proved, complete native product workflow."""
import hashlib
import json
import math
import re
from datetime import date

from tools.business_outcome import bound

SCHEMA = "launchkit.single_outcome_story/v1"
_SHA = re.compile(r"[a-f0-9]{64}\Z")
_NUM = re.compile(r"-?[0-9]{1,10}(?:\.[0-9]{1,8})?\Z")
_TIME_EPS = 0.000003
_ONE_ACTION = frozenset(("native-palette", "native-text-metrics", "native-merge-grid", "native-table-sort", "native-typing-completion","native-svg-series"))
_HEX = re.compile(r"#[0-9a-f]{6}\Z")
_METRIC_LABELS = {
    "words": re.compile(r"(?:words?|word count|total words|number of words):?\Z",re.I),
    "characters": re.compile(r"(?:characters?|character count|total characters|number of characters)(?: \((?:with|including) spaces\))?:?\Z",re.I),
}


def _sha(v):
    return isinstance(v, str) and bool(_SHA.fullmatch(v))


def _num(v):
    return isinstance(v, str) and bool(_NUM.fullmatch(v))


def _finite(v):
    return type(v) in (int, float) and -1e6 <= v <= 1e6 and math.isfinite(v)


def _roi(v):
    if not isinstance(v, (tuple, list)) or len(v) != 4 or not all(_finite(n) for n in v):
        return False
    x, y, w, h = v
    return (w >= 4 / 1600 and h >= 4 / 1000 and
            x-w/2 >= -1e-8 and x+w/2 <= 1+1e-8 and y-h/2 >= -1e-8 and y+h/2 <= 1+1e-8)


def _coincident(a, b):
    return (abs(a[0]-b[0]) < min(a[2], b[2]) * .5 and
            abs(a[1]-b[1]) < min(a[3], b[3]) * .5)


def _same_roi(a, b):
    return _roi(a) and _roi(b) and max(abs(x-y) for x,y in zip(a,b)) < 1e-7


def _inside(parent, child):
    if not _roi(parent) or not _roi(child):
        return False
    return (abs(parent[0]-child[0])+child[2]/2 <= parent[2]/2 + 1e-7 and
            abs(parent[1]-child[1])+child[3]/2 <= parent[3]/2 + 1e-7)


def _disjoint(a, b):
    return _roi(a) and _roi(b) and (
        abs(a[0]-b[0])+1e-7 >= (a[2]+b[2])/2 or abs(a[1]-b[1])+1e-7 >= (a[3]+b[3])/2)


def _same_mode_anchor(a,b):
    if not (_roi(a) and _roi(b)) or abs(a[3]-b[3])>.012:return False
    # The original button is separately bound by its live DOM handle. Permit
    # it to shift when editing chrome opens only along its original dock edge.
    side=(max(a[0],b[0])<.15 or min(a[0],b[0])>.85)
    dy=abs(a[1]-b[1])
    edges=(abs(a[0]-a[2]*.5-b[0]+b[2]*.5),abs(a[0]+a[2]*.5-b[0]-b[2]*.5))
    return min(edges)<=.009 and (dy<=.016 or side and dy<=.074)


def _native_id(x):
    return isinstance(x,str) and bool(re.fullmatch(r"[A-Za-z0-9._:/ -]{1,150}",x))


def _terminal(surface, action):
    op=action["op"]; probe=action["probe"]; box=surface["resultROI"]
    if surface["kind"]=="native-svg-series":
        from tools.native_svg_series import OP,PROBE
        from tools.native_svg_series_proof import SCOPE
        label,stroke=(surface.get(k) for k in ("labelROI","strokeROI"))
        before,after=(surface.get(k) for k in ("beforeCount","afterCount"))
        if (op!=OP or probe!=PROBE or surface.get("scope")!=SCOPE or
                surface.get("value")!="One named SVG series added" or surface.get("literalText") is not False or
                surface.get("nativePaintedSeries") is not True or surface.get("hoverUnchanged") is not True or
                surface.get("captionLiteral") is not False or surface.get("persistenceProved") is not False or
                surface.get("probe")!=PROBE or not _sha(surface.get("labelHash")) or
                not all(isinstance(surface.get(k),str) and re.fullmatch(r"[0-9]+(?:/[0-9]+){0,14}",surface[k]) for k in ("ownerKey","svgKey","buttonKey")) or
                type(before) is not int or not 2<=before<=24 or type(after) is not int or after!=before+1 or
                type(surface.get("independentReplays")) is not int or surface["independentReplays"]!=2 or
                type(surface.get("nativeLabelPixels")) is not int or surface["nativeLabelPixels"]<40 or
                type(surface.get("nativeStrokePixels")) is not int or surface["nativeStrokePixels"]<18 or
                not (_inside(box,label) and _inside(box,stroke) and _disjoint(label,stroke) and
                     _inside(stroke,surface.get("strokeInkROI"))) or
                not all(_disjoint(action["nativeControlROI"],roi) for roi in (label,stroke))):
            return None
        return [dict(role="svg-series-name",roi=list(label),literalText=False,value=""),
                dict(role="svg-series-painted-trace",roi=list(stroke),literalText=False,value="")]
    if surface["kind"]=="native-typing-completion":
        from tools.native_typing_completion import OP,PROBE,SCOPE
        h,m,p=(surface.get(k) for k in ("headingROI","mistakesROI","panelROI"))
        heading=surface.get("heading")
        if (op!=OP or probe!=PROBE or surface.get("probe")!=PROBE or surface.get("scope")!=SCOPE or
                not isinstance(heading,str) or not 1<=len(heading)<=38 or
                surface.get("literalText") is not True or surface.get("value")!="100%" or
                surface.get("sameVisiblePromptCompleted") is not True or
                surface.get("focusOnlyUnchanged") is not True or surface.get("syntheticPerformance") is not True or
                type(surface.get("independentCompletionSessions")) is not int or surface["independentCompletionSessions"]!=2 or
                not _same_roi(surface.get("accuracyROI"),box) or not all(_inside(p,r) for r in (box,h,m)) or
                not (_disjoint(h,m) and _disjoint(h,box) and _disjoint(m,box))):
            return None
        return [dict(role="typing-native-completed",roi=list(h),literalText=True,value=heading),
                dict(role="typing-native-zero-mistakes",roi=list(m),literalText=True,value="0")]
    if surface["kind"]=="native-palette":
        count=surface.get("count"); native=surface.get("observedNativeColors"); label=surface.get("labelROI")
        color=surface.get("colorROI"); swatches=surface.get("swatchWitnesses")
        if (surface.get("scope")!="native-palette/v1" or op!="palette_step" or
            probe!=surface.get("probe") or probe!="palette:generate" or surface.get("literalText") is not False or
            surface.get("persistenceProved") is not False or type(count) is not int or not 3<=count<=12 or
            type(surface.get("beforeCount")) is not int or surface["beforeCount"]!=count or
            not isinstance(native,list) or len(native)!=count or
            not all(isinstance(c,str) and _HEX.fullmatch(c) for c in native) or len(set(native))!=count or
            not all(_sha(surface.get(k)) for k in ("beforeClaimSig","claimStateSig","claimSig")) or
            surface["beforeClaimSig"]!=surface["claimStateSig"] or surface["claimSig"]==surface["claimStateSig"] or
            surface.get("allNativeHexLabelsIndependentlyPainted") is not True or not isinstance(swatches,list) or len(swatches)!=count or
            not _inside(box,label) or not _inside(box,color) or not _disjoint(label,color)):
            return None
        cells=[]
        for entry,hex_value in zip(swatches,native):
            if not isinstance(entry,dict) or entry.get("hex")!=hex_value:return None
            c,l=entry.get("colorROI"),entry.get("labelROI")
            if not _inside(color,c) or not _inside(label,l) or any(not _disjoint(old,roi) for old in cells for roi in (c,l)):
                return None
            cells.extend((c,l))
        return [
            dict(role="palette-native-colors",roi=list(color),literalText=False,value="",verifiedValues=list(native)),
            dict(role="palette-labels",roi=list(label),literalText=False,value="",verifiedValues=list(native)),
        ]
    if surface["kind"]=="native-table-sort":
        from tools.native_table_sort_rules import BASIS,DIRECTIONS,verify as ordered
        from tools.native_table_sort_proof import OP,SCOPE
        column=surface.get("column"); rows=surface.get("beforeRows"); after=surface.get("afterRows")
        values=surface.get("nativeSortWitnesses"); head=surface.get("nativeColumnTitleROI")
        label=surface.get("columnLabel")
        if (surface.get("scope")!=SCOPE or op!=OP or probe not in DIRECTIONS or
            surface.get("probe")!=probe or surface.get("basis")!=BASIS or
            not _native_id(surface.get("key")) or not _native_id(surface.get("buttonKey")) or
            surface.get("key")==surface.get("buttonKey") or not _inside(box,head) or
            not isinstance(label,str) or re.fullmatch(r"[A-Za-z][A-Za-z -]{0,25}",label) is None or
            surface.get("literalText") is not False or surface.get("persistenceProved") is not False or
            surface.get("sameOriginalRows") is not True or
            not (surface.get("negativeHoverKeptOrder") is True or surface.get("negativeFocusKeptOrder") is True) or
            type(surface.get("independentTableSessions")) is not int or surface["independentTableSessions"]!=2 or
            not isinstance(values,list) or not 2<=len(values)<=18):
            return None
        complete=ordered(rows,after,col=column,direction=probe)
        if (not complete or type(surface.get("rowCount")) is not int or surface["rowCount"]!=len(rows) or
            type(surface.get("changedRows")) is not int or surface["changedRows"]!=len(complete["movedSlots"])):
            return None
        move={v["after"]:v["before"] for v in complete["moves"]}; slots=set(); rois=[head]; proof=[]
        for v in values:
            if (not isinstance(v,dict) or type(j:=v.get("slot")) is not int or j not in move or j in slots or
                type(v.get("sourceSlot")) is not int or v["sourceSlot"]!=move[j] or
                not _inside(box,roi:=v.get("roi")) or not all(_disjoint(roi,x) for x in rois) or
                type(v.get("pixels")) is not int or v["pixels"]<10 or v.get("before")!=rows[j][column] or
                v.get("value")!=after[j][column] or v["before"]==v["value"] or
                re.fullmatch(r"[+-]?[0-9]{1,24}(?:\.[0-9]{1,16})?",v["value"]) is None):return None
            slots.add(j);rois.append(roi);proof.append(v)
        proof.sort(key=lambda v:v["slot"])
        grabs=(proof[0],proof[-1])
        return [dict(role="table-sort-column",roi=list(head),literalText=False,value=""), *(
                dict(role=f"table-sort-value-{q['slot']+1}",roi=list(q["roi"]),literalText=True,value=q["value"]) for q in grabs)]
    if surface["kind"]=="native-merge-grid":
        from tools import native_merge_grid_rules as rules
        from tools.native_merge_grid_proof import DIRECTIONS, OP, SCOPE
        old,new=surface.get("beforeGrid"),surface.get("afterGrid")
        marker=surface.get("nativePaintedCells")
        if (surface.get("scope")!=SCOPE or op!=OP or probe not in DIRECTIONS or
            surface.get("probe")!=probe or not _native_id(surface.get("key")) or not _sha(surface.get("claimSig")) or
            surface.get("literalText") is not False or surface.get("persistenceProved") is not False or
            surface.get("validDirectionAndExactlyOneSpawn") is not True or surface.get("focusOnlyBoardKept") is not True or
            type(surface.get("independentBoardSessions")) is not int or surface["independentBoardSessions"]!=2 or
            not all(isinstance(x,list) and len(x)==16 and all(type(y) is int for y in x) for x in (old,new)) or
            not isinstance(marker,list) or not 1<=len(marker)<=16):
            return None
        valid=rules.verify([old[i:i+4] for i in range(0,16,4)],
                           [new[i:i+4] for i in range(0,16,4)],probe)
        if (not valid or surface.get("newTile")!=valid["spawn"] or
            type(surface.get("mergeCount")) is not int or surface["mergeCount"]!=len(valid["merges"])):
            return None
        moved={(x["row"],x["col"]) for x in valid["moveChangedCells"]}
        cells=set()
        mapped=[]
        for item in marker:
            if (not isinstance(item,dict) or type(item.get("row")) is not int or
                type(item.get("col")) is not int or type(item.get("changedPixels")) is not int or
                item["changedPixels"]<22 or not _inside(box,item.get("roi"))):
                return None
            pos=item["row"],item["col"]
            if pos not in moved or pos in cells:return None
            cells.add(pos)
            j=4*pos[0]+pos[1]
            if (type(item.get("before")) is not int or type(item.get("after")) is not int or
                item["before"]!=old[j] or item["after"]!=new[j] or old[j]==new[j]):
                return None
            if new[j]>0:mapped.append((pos,item))
        if not mapped:return None
        strongest=sorted(mapped,key=lambda p:(-p[1]["changedPixels"],p[0]))[:3]
        return [dict(role=f"native-tile-r{r+1}c{c+1}",roi=list(item["roi"]),
                     literalText=False,value="") for (r,c),item in strongest]
    if surface["kind"]!="native-text-metrics":return None
    vals=surface.get("metricValues"); names=surface.get("metricLabels")
    rois=surface.get("metricROIs"); labels=surface.get("metricLabelROIs")
    ids=tuple(surface.get(q) for q in ("key","inputKey","resultKey","labelKey"))
    if (surface.get("scope")!="native-text-metrics/v1" or op!="text_metrics_step" or
        probe!=surface.get("probe") or probe!="text-metrics:first" or surface.get("literalText") is not True or
        surface.get("persistenceProved") is not False or surface.get("proofKind")!="native-word-and-character-glyphs" or
        vals!={"words":"4","characters":"24"} or surface.get("value")!="4" or
        not all(_native_id(q) for q in ids) or len(set(ids))!=4 or
        not all(isinstance(m,dict) and set(m)==set(_METRIC_LABELS) for m in (names,rois,labels)) or
        names["words"]!=surface.get("resultLabel") or not _same_roi(rois["words"],box) or
        not _same_roi(labels["words"],surface.get("labelROI"))):
        return None
    parts=[]; terminal=[]
    for metric in ("words","characters"):
        label,roi,lr=names[metric],rois[metric],labels[metric]
        if (not isinstance(label,str) or not _METRIC_LABELS[metric].fullmatch(label) or
            not _roi(roi) or not _roi(lr) or not _disjoint(roi,lr) or
            any(not _disjoint(old,add) for old in parts for add in (roi,lr))):return None
        parts.extend((roi,lr))
        if metric=="characters":
            terminal.append(dict(role="characters-value",roi=list(roi),literalText=True,value=vals[metric]))
        terminal.append(dict(role=metric+"-label",roi=list(lr),literalText=False,value="",verifiedLabel=label))
    return terminal


def negative_witness(proof,kind):
    if not isinstance(proof,dict):return False
    if kind=="native-markdown-heading-preview":
        return proof.get("negativePlainTextInSameViewDidNotProduceHeading") is True
    return proof.get("negativeHoverFocusDidNotProduceResult") is True


def _proof(proof,kind):
    if (not isinstance(proof, dict) or type(proof.get("independentReplays")) is not int or
            proof["independentReplays"] != 2 or
            not negative_witness(proof,kind) or
            proof.get("separateLiveReplayMatchedContinuousTake") is not True):
        return False
    for key, name in (("controlFrame", "control-step00.jpg"), ("replayFrame", "replay-step00.jpg")):
        p = proof.get(key)
        if not isinstance(p, dict) or p.get("file") != name or not _sha(p.get("sha256")):
            return False
    return proof["controlFrame"]["sha256"] != proof["replayFrame"]["sha256"]


def retained_record_anchors(surface):
    """Original record identity plus two nonoverlapping, visible native glyph bounds."""
    from tools.inventory_native_proof import SAMPLES, _id, _number, _sig
    if (not isinstance(surface,dict) or surface.get("kind")!="inventory" or
            surface.get("materializedRecord")!="retained-local-record/v1" or
            surface.get("scope")!="retained" or surface.get("literalText") is not False or
            surface.get("evidence")!="separate_native_item_code_and_name_with_matched_replays"):
        return None
    code,name=surface.get("sampleCode"),surface.get("sampleName")
    if not isinstance(code,str) or code not in SAMPLES or SAMPLES[code]!=name:return None
    before,after=surface.get("before"),surface.get("after")
    if (not isinstance(before,dict) or set(before)!={"present","count"} or before["present"] is not False or
            before["count"] is not None or not isinstance(after,dict) or set(after)!={"present","count"} or
            after["present"] is not True or (after["count"] is not None and not _number(after["count"]))):
        return None
    key=_id(code,name)
    if (surface.get("key")!=key or surface.get("id")!=key or
            surface.get("beforeSig")!=_sig(key,None,False) or
            surface.get("afterSig")!=_sig(key,after["count"],True)):return None
    name_roi,code_roi=surface.get("nativeNameROI"),surface.get("nativeCodeROI")
    if (not _disjoint(name_roi,code_roi) or
            not all(_inside(surface.get("resultROI"),roi) for roi in (name_roi,code_roi)) or
            not all(type(surface.get(k)) is int and 32<=surface[k]<=1600000 for k in ("nativeNamePixels","nativeCodePixels"))):
        return None
    return [dict(role="native-record-name",roi=list(name_roi),literalText=True,value=name),
            dict(role="native-record-code",roi=list(code_roi),literalText=True,value=code)]


def _named_view_sequence(actions):
    phases=("original-collection-overview","native-new-container-dialog","verified-new-collection")
    if len(actions) not in (4,5):return False
    return [a.get("nativeViewPhase") for a in actions]==[phases[0]]+[phases[1]]*(len(actions)-3)+[phases[2]]*2


def _paired_table_witnesses(surface, action):
    from tools.native_paired_table_compare import DIGESTS,NUMERIC_DIGESTS,KEY,ROLES,SCOPE,terminal_texts
    mode=surface.get("mode")
    owner=surface.get("owner")
    key=surface.get("key")
    evidence=surface.get("witnesses")
    result=surface.get("resultROI")
    allowed=terminal_texts(surface)
    digests=NUMERIC_DIGESTS if mode=="numeric-delta" else DIGESTS
    if (not allowed or mode=="numeric-delta" and surface.get("sameStableComparisonRow") is not True or
            surface.get("scope")!=SCOPE or not isinstance(mode,str) or mode not in ROLES or
            not isinstance(owner,str) or not KEY.fullmatch(owner) or not isinstance(key,str) or not KEY.fullmatch(key) or
            not isinstance(evidence,list) or len(evidence)!=len(ROLES[mode]) or
            surface.get("nativeExactDelta") is not True or surface.get("negativeNoCommit") is not True or
            type(surface.get("independentReplays")) is not int or surface["independentReplays"]!=2 or
            surface.get("syntheticInputDigests")!=list(digests) or
            not _disjoint(result,action["nativeControlROI"])):
        return None
    terminal=[]
    for expected, fact in zip(ROLES[mode],evidence):
        if not isinstance(fact,dict) or fact.get("role")!=expected:
            return None
        box=fact.get("roi")
        if not _inside(result,box) or any(not _disjoint(box,q["roi"]) for q in terminal):
            return None
        terminal.append(dict(role=expected,roi=list(box),literalText=expected in allowed,value=allowed.get(expected,"")))
    return terminal


def _note_witnesses(surface,action):
    from tools.native_note_collection import SAMPLES,KIND,SCOPE
    title,body=SAMPLES[0]
    if (surface.get("kind")!=KIND or surface.get("scope")!=SCOPE or not _native_id(surface.get("key")) or
            not _native_id(surface.get("collectionKey")) or surface.get("title")!=title or surface.get("value")!=body or
            not all(surface.get(k) is True for k in ("literalText","negativeNoCommit","persistedAfterIndependentReopens","priorCardsPreserved")) or
            not all(type(surface.get(k)) is int and surface[k]==2 for k in ("independentReplays","separateReopenWitnesses"))):
        return None
    entries=surface.get("witnesses")
    if not isinstance(entries,list) or len(entries)!=2:return None
    terminal=[]
    for entry,role,value in zip(entries,("note-title","note-body"),(title,body)):
        if not isinstance(entry,dict) or entry.get("role")!=role or type(entry.get("pixels")) is not int or entry["pixels"]<16:
            return None
        roi=entry.get("roi")
        if not _disjoint(roi,action["nativeControlROI"]) or any(not _disjoint(roi,w["roi"]) for w in terminal):
            return None
        terminal.append(dict(role=role,roi=list(roi),literalText=True,value=value))
    return terminal if _same_roi(terminal[1]["roi"],surface.get("resultROI")) else None


def _calculation_history_witnesses(surface,actions):
    from tools.native_calculation_history import OP,SCOPE,PROBES
    a=actions[-1];earlier=actions[:-1]
    probe=a.get("probe")
    if (a.get("op")!=OP or not isinstance(probe,str) or probe not in PROBES or surface.get("probe")!=probe or
            surface.get("scope")!=SCOPE or not _native_id(surface.get("key")) or not _native_id(surface.get("historyKey")) or
            not _sha(surface.get("initialSig")) or surface.get("hoverKeptHistory") is not True or
            type(surface.get("independentPositiveReplays")) is not int or surface["independentPositiveReplays"]!=2 or
            surface.get("literalText") is not True or
            (surface.get("operation"),surface.get("value"))!=PROBES[probe]):
        return None
    expr,value=PROBES[probe]
    if [s.get("op") for s in earlier]!=["click"]*3 or [s.get("probe") for s in earlier]!=list(expr):
        return None
    parts=surface.get("witnesses")
    if (not isinstance(parts,list) or len(parts)!=2 or not _disjoint(*parts) or
        any(not _inside(surface["resultROI"],roi) or
            any(not _disjoint(q["nativeControlROI"],roi) for q in actions) for roi in parts)):
        return None
    return [dict(role="history-expression",roi=list(parts[0]),literalText=True,value=expr),
            dict(role="history-result",roi=list(parts[1]),literalText=True,value=value)]


def _note_sidebar_witnesses(surface,actions):
    from tools.native_note_sidebar import BODY,KIND,OP,PROBE,READBACK,TITLE
    if (surface.get("kind")!=KIND or surface.get("scope")!="native-note-sidebar-reopened" or
            not _native_id(surface.get("key")) or surface.get("title")!=TITLE or surface.get("value")!=BODY or
            not all(surface.get(k) is True for k in ("literalText","negativeNoCommit","persistedAfterIndependentReopens",
                                                     "preservedOtherItems","readbackRequired")) or
            not all(type(surface.get(k)) is int and surface[k]==2 for k in ("independentReplays","separateReopenWitnesses"))):
        return None
    if ([a.get("op") for a in actions]!=["fill","fill",OP,READBACK] or
            [a.get("probe") for a in actions]!=[TITLE,BODY,PROBE,PROBE]):
        return None
    facts=surface.get("witnesses")
    if not isinstance(facts,list) or len(facts)!=3:return None
    witnesses=[]
    for item,role,value in zip(facts,("saved-sidebar-title","reopened-title","reopened-full-body"),(TITLE,TITLE,BODY)):
        if not isinstance(item,dict) or item.get("role")!=role or type(item.get("pixels")) is not int or item["pixels"]<16:
            return None
        roi=item.get("roi")
        if not _roi(roi) or any(not _disjoint(roi,w["roi"]) for w in witnesses):return None
        witnesses.append(dict(role=role,roi=list(roi),literalText=True,value=value))
    return witnesses if _same_roi(witnesses[-1]["roi"],surface.get("resultROI")) else None


def _fragment_palette_witnesses(surface,actions):
    from tools.native_fragment_palette import OP,PROBE,SCOPE
    if len(actions)!=2:
        return None
    setup,click=actions
    box=surface.get("resultROI")
    if (surface.get("scope")!=SCOPE or surface.get("probe")!=PROBE or surface.get("literalText") is not False or
            setup.get("op")!="adjust" or setup.get("probe")!="ArrowLeft" or click.get("op")!=OP or click.get("probe")!=PROBE or
            any(type(surface.get(k)) is not int or surface[k]!=v for k,v in (("value",4),("beforeCount",5),("afterCount",4),("independentPositiveReplays",2))) or
            not all(surface.get(k) is True for k in ("sameDocument","zeroSideEffects","hoverStayedFive","canonicalOrderedHexState")) or
            not _roi(box) or any(not _disjoint(box,a["nativeControlROI"]) for a in actions)):
        return None
    entries=surface.get("swatchWitnesses")
    if not isinstance(entries,list) or len(entries)!=4:
        return None
    spans=[]
    values=set()
    for w in entries:
        if not isinstance(w,dict) or not isinstance(w.get("hex"),str) or not _HEX.fullmatch(w["hex"]):
            return None
        values.add(w["hex"])
        for r in (w.get("colorROI"),w.get("labelROI")):
            if not _inside(box,r) or any(not _disjoint(x,r) for x in spans):
                return None
            spans.append(r)
    if len(values)<2:
        return None
    return [dict(role="palette-native-colors",roi=list(box),literalText=False,value=""),
            dict(role="palette-labels",roi=list(box),literalText=False,value="")]


def _empty_palette_witnesses(surface,actions):
    from tools.native_empty_palette import OP,PROBES,SCOPE
    if len(actions)!=2:
        return None
    setup,commit=actions
    n=PROBES.get(commit.get("probe"))
    box=surface.get("resultROI")
    if (n is None or surface.get("scope")!=SCOPE or commit.get("op")!=OP or
            setup.get("op")!="fill" or setup.get("probe")!=str(n) or surface.get("probe")!=commit["probe"] or
            any(type(surface.get(k)) is not int or surface[k]!=n for k in ("requestedCount","observedCount","count")) or
            surface.get("beforeCount")!=0 or surface.get("literalText") is not False or
            surface.get("independentPositiveReplays")!=2 or not all(surface.get(k) is True for k in (
                "nativePaintMatchesVisibleHex","hoverStayedEmpty","randomColorsNotCompared")) or
            not _roi(box) or any(not _disjoint(box,a["nativeControlROI"]) for a in actions)):
        return None
    entries=surface.get("swatchWitnesses")
    if not isinstance(entries,list) or len(entries)!=n:
        return None
    spans=[]
    colors=set()
    for item in entries:
        if not isinstance(item,dict) or not isinstance(item.get("hex"),str) or not _HEX.fullmatch(item["hex"]):
            return None
        colors.add(item["hex"])
        for r in (item.get("colorROI"),item.get("labelROI")):
            if not _inside(box,r) or any(not _disjoint(a,r) for a in spans):
                return None
            spans.append(r)
    if len(colors)<2:
        return None
    return [dict(role="palette-native-colors",roi=list(box),literalText=False,value=""),
            dict(role="palette-labels",roi=list(box),literalText=False,value="")]


def body_note_witnesses(surface,actions):
    from tools.native_body_only_note import KIND,OP,PROBE,TEXT
    if (surface.get("kind")!=KIND or surface.get("scope")!="body-only-local-note-reopened" or
        surface.get("value")!=TEXT or not _native_id(surface.get("key")) or
        any(surface.get(k) is not True for k in ("literalText","negativeNoCommit","persistedAfterIndependentReopens","preservedOtherItems")) or
        any(type(surface.get(k)) is not int or surface[k]!=2 for k in ("independentReplays","separateReopenWitnesses")) or
        len(actions)!=2 or [a.get("op") for a in actions]!=["fill",OP] or
        [a.get("probe") for a in actions]!=[TEXT,PROBE]):
        return None
    facts=surface.get("witnesses")
    if not isinstance(facts,list) or len(facts)!=2:return None
    for p,role in zip(facts,("saved-native-note-body","reopened-native-note-body")):
        if (not isinstance(p,dict) or p.get("role")!=role or type(p.get("pixels")) is not int or p["pixels"]<12 or
            not _roi(p.get("roi")) or any(not _disjoint(p["roi"],a.get("nativeControlROI")) for a in actions)):
            return None
    if not _same_roi(facts[1]["roi"],surface.get("resultROI")):return None
    return [dict(role="reopened-native-note-body",roi=list(facts[1]["roi"]),literalText=True,value=TEXT)]


def _complete(surface, actions):
    kind = surface["kind"]
    setup, action = actions[:-1], actions[-1]
    op, probe = action["op"], action["probe"]
    used = [a["probe"] for a in setup]
    if kind=="native-body-only-note":
        return body_note_witnesses(surface,actions) is not None
    if kind=="native-note-sidebar":
        return _note_sidebar_witnesses(surface,actions) is not None
    if kind=="native-note-collection":
        from tools.native_note_collection import OP,PROBE,SAMPLES
        return ([s["op"] for s in setup]==["fill","fill"] and used==list(SAMPLES[0]) and op==OP and probe==PROBE and
                _note_witnesses(surface,action) is not None)
    if kind=="native-saved-document":
        from tools.native_saved_document import BODY,KEY,OP,PROBE,SCOPE,TITLE
        key=surface.get("key")
        return (surface.get("scope")==SCOPE and isinstance(key,str) and KEY.fullmatch(key) and
                surface.get("title")==TITLE and surface.get("value")==BODY and
                all(surface.get(k) is True for k in ("literalText","nativeExactDocument","negativeNoCommit","persistedAfterIndependentReopens")) and
                all(type(surface.get(k)) is int and surface[k]==2 for k in ("independentReplays","separateReopenWitnesses")) and
                [s["op"] for s in setup]==["fill","fill"] and used==[TITLE,BODY] and op==OP and probe==PROBE and
                _inside(setup[1]["nativeControlROI"],surface.get("resultROI")) and
                _disjoint(surface["resultROI"],action["nativeControlROI"]))
    if kind=="native-paired-table-compare":
        from tools.native_paired_table_compare import INPUT_OP,KEY_OP,OP,PROBE,NUMERIC_PROBE,SETUP
        numbers=surface.get("mode")=="numeric-delta"
        keys=surface.get("keySetupCount")
        choice=surface.get("setupProbes")
        return (op==OP and probe==(NUMERIC_PROBE if numbers else PROBE) and
                type(keys) is int and 0<=keys<=2 and isinstance(choice,list) and len(choice)==keys and
                choice in ([],["Record"],["Record","Record"],["Value"],["Record","Value"]) and
                (numbers or "Value" not in choice) and
                [s["op"] for s in setup]==[INPUT_OP,INPUT_OP]+[KEY_OP]*keys and
                [s.get("label") for s in setup[:2]]==list(SETUP) and used==["",""]+choice and
                _paired_table_witnesses(surface,action) is not None)
    if kind=="native-workspace-article":
        from tools.nested_article_action import OP,PROBE,PROTOCOL,WORKSPACE
        return (surface.get("scope")==PROTOCOL and surface.get("value")==PROBE and
                all(surface.get(k) is True for k in ("nativeExactTitle","persistedAfterIndependentReopens","negativeNoCommit","syntheticTitle","nativeArticle","literalText")) and
                all(type(surface.get(k)) is int and surface[k]==v for k,v in (("beforeCount",0),("afterCount",1),("independentReplays",2),("separateReopenWitnesses",2))) and
                all(re.fullmatch(r"[0-9]+(?:/[0-9]+){0,19}",str(surface.get(key) or "")) for key in ("key","columnKey")) and
                _sha(surface.get("headingHash")) and [a["op"] for a in setup]==["fill","click","click","fill"] and
                used==[WORKSPACE,"","",PROBE] and op==OP and probe==PROBE and
                _disjoint(surface["resultROI"],action["nativeControlROI"]))
    if kind=="native-persisted-record":
        from tools.modal_record_action import OP,PROBE
        from tools.persisted_record_proof import SCOPE as RECORD_SCOPE
        from tools.nested_record_proof import SCOPE as NAMED_SCOPE,PROBES as NAMED_PROBES
        if surface.get("scope")==NAMED_SCOPE:
            from tools.scene_route import SAFE_VALUES
            owner,h,value=(surface.get(x) for x in ("ownerKey","titleHash","value"))
            ops=[a["op"] for a in setup]
            return (_named_view_sequence(actions) and
                    all(surface.get(k) is True for k in ("nativeExactTitle","persistedAfterIndependentReopens","negativeNoCommit",
                       "syntheticTitle","literalText","nativeSingleListItem")) and
                    all(type(surface.get(k)) is int and surface[k]==2 for k in ("separateReopenWitnesses","independentReplays")) and
                    type(surface.get("beforeCount")) is int and surface["beforeCount"]==0 and
                    type(surface.get("afterCount")) is int and surface["afterCount"]==1 and
                    isinstance(owner,str) and bool(re.fullmatch(r"[0-9]+(?:/[0-9]+){0,13}",owner)) and _sha(h) and
                    surface.get("key")=="nested:"+owner+":"+h[:18] and value in NAMED_PROBES and
                    (ops==["click","click","fill"] and used==["","",value] or
                     ops==["click","fill","click","fill"] and used[0]==used[2]=="" and used[1] in SAFE_VALUES and used[3]==value) and
                    op=="click" and probe=="" and
                    all(_disjoint(surface["resultROI"],a["nativeControlROI"]) for a in actions[-2:]))
        count,want,slot=surface.get("beforeCount"),surface.get("afterCount"),surface.get("appendedSlot")
        return (surface.get("scope")==RECORD_SCOPE and
                all(surface.get(k) is True for k in ("nativeExactTitle","persistedAfterIndependentReopens","negativeNoCommit","syntheticTitle","literalText")) and
                all(type(surface.get(k)) is int and surface[k]==2 for k in ("separateReopenWitnesses","independentReplays")) and
                type(count) is int and 0<=count<=39 and type(want) is int and want==count+1 and type(slot) is int and 0<=slot<want and
                isinstance(surface.get("ownerKey"),str) and bool(re.fullmatch(r"[0-9]+(?:/[0-9]+){0,13}",surface["ownerKey"])) and
                _sha(surface.get("headingHash")) and isinstance(surface.get("contentKey"),str) and surface["contentKey"].startswith(surface["ownerKey"]+"/") and
                surface.get("key")=="persisted:"+surface["ownerKey"]+":"+surface["headingHash"][:18] and
                len(setup)==2 and [a["op"] for a in setup]==["click","fill"] and used==["",PROBE] and
                op==OP and probe==surface.get("value")==PROBE and
                all(_disjoint(surface["resultROI"],a["nativeControlROI"]) for a in actions))
    if kind=="inventory":
        anchors=retained_record_anchors(surface)
        return (bool(anchors) and len(setup)==2 and [a["op"] for a in setup]==["fill","fill"] and
                used==[surface["sampleCode"],surface["sampleName"]] and op=="click" and probe=="" and
                all(_disjoint(w["roi"],a["nativeControlROI"]) for w in anchors for a in actions))
    if kind=="native-local-categorized-note":
        from tools.native_categorized_note import OP,PROBE,SCOPE,SAMPLE
        return (op==OP and probe==PROBE==surface.get("probe") and surface.get("scope")==SCOPE and
                surface.get("literalText") is True and surface.get("value")==SAMPLE and
                surface.get("independentPositiveReplays")==surface.get("independentPositiveReloads")==2 and
                isinstance(surface.get("category"),str) and 0<len(surface["category"])<=31 and
                isinstance(surface.get("categoryKey"),str) and 0<len(surface["categoryKey"])<=40 and
                [x["op"] for x in setup]==["fill","select"] and used==[SAMPLE,surface["categoryKey"]] and
                _roi(surface.get("categoryROI")) and _disjoint(surface["categoryROI"],surface["resultROI"]) and
                all(_disjoint(surface["resultROI"],x["nativeControlROI"]) and _disjoint(surface["categoryROI"],x["nativeControlROI"]) for x in actions))
    if kind=="native-fixed-lane-task":
        from tools.native_fixed_lane_task import OP,PROBE,SCOPE,SAMPLE
        return (op==OP and probe==PROBE==surface.get("probe") and surface.get("scope")==SCOPE and
                surface.get("literalText") is True and surface.get("destinationInferred") is True and
                (surface.get("value"),surface.get("description"))==SAMPLE and
                surface.get("independentPositiveReplays")==surface.get("independentPositiveReloads")==2 and
                isinstance(surface.get("lane"),str) and 1<=len(surface["lane"])<=24 and
                [x["op"] for x in setup]==["click","fill","fill"] and used==["",*SAMPLE] and
                _roi(surface.get("laneROI")) and _disjoint(surface["resultROI"],surface["laneROI"]) and
                _disjoint(surface["resultROI"],action["nativeControlROI"]))
    if kind=="native-local-task-card":
        from tools.native_task_lanes import OP,PROBE,SCOPE,SAMPLE
        return (op==OP and probe==PROBE==surface.get("probe") and surface.get("scope")==SCOPE and
                surface.get("literalText") is True and surface.get("value")==SAMPLE and
                surface.get("independentPositiveReplays")==surface.get("independentPositiveReloads")==2 and
                bool(surface.get("lane")) and isinstance(surface.get("laneKey"),str) and
                surface["laneKey"]==surface.get("key") and [x["op"] for x in setup]==["click","fill","select"] and
                used==["",SAMPLE,surface["laneKey"]] and _roi(surface.get("laneROI")) and
                _disjoint(surface["resultROI"],surface["laneROI"]) and _disjoint(surface["resultROI"],action["nativeControlROI"]))
    if kind=="native-markdown-heading-preview":
        from tools.native_empty_markdown import OP,PROBE,SCOPE,SAMPLE,SOURCE
        return ([s.get("op") for s in setup]==["fill"] and used==[SOURCE] and op==OP and probe==PROBE
                and surface.get("scope")==SCOPE and surface.get("probe")==PROBE and surface.get("value")==SAMPLE
                and surface.get("literalText") is True and surface.get("readOnly") is True
                and surface.get("plainTextControlUnformatted") is True
                and type(surface.get("independentPositiveReplays")) is int and surface["independentPositiveReplays"]==2
                and surface.get("persistenceProved") is False
                and _disjoint(surface["resultROI"],action["nativeControlROI"]))
    if kind=="native-gradient-position":
        from tools.native_gradient_position_action import OP,PROBE,SCOPE
        return (op==OP and probe==PROBE==surface.get("probe") and surface.get("scope")==SCOPE and
                surface.get("literalText") is False and surface.get("sameDocument") is True and
                surface.get("hoverStayedOriginal") is True and surface.get("independentPositiveReplays")==2 and
                [a.get("op") for a in setup] in (["fill"],["click","fill"]) and
                _roi(surface.get("paintROI")) and _disjoint(surface["resultROI"],surface["paintROI"]) and
                all(_disjoint(surface["resultROI"],a["nativeControlROI"]) for a in actions))
    if kind=="native-fragment-palette":
        return _fragment_palette_witnesses(surface,actions) is not None
    if kind=="native-empty-palette":
        return _empty_palette_witnesses(surface,actions) is not None
    if kind=="native-calculation-history":
        return _calculation_history_witnesses(surface,actions) is not None
    if kind=="native-local-keypad":
        from tools.native_keypad import OP,PROBES,SCOPE
        expected=("2+3","5") if probe==PROBES[0] else ("","12")
        expression=surface.get("operation")
        return (op==OP and probe in PROBES and probe==surface.get("probe") and surface.get("scope")==SCOPE
                and len(setup)==3 and all(a["op"]=="click" for a in setup) and "".join(used)==expression
                and (expression==expected[0] if probe==PROBES[0] else expression in ("4*3","4+8"))
                and surface.get("value")==expected[1] and surface.get("literalText") is True
                and surface.get("hoverKeptPreEquals") is True and surface.get("independentPositiveReplays")==2
                and all(_disjoint(surface["resultROI"],a["nativeControlROI"]) for a in actions))
    if kind == "native-numeric-panel":
        if (surface.get("scope") != "native-numeric-panel/v1" or
                surface.get("syntheticInputs") is not True or surface.get("literalText") is not True or
                surface.get("arithmeticCertified") is not False or surface.get("probe") not in ("numeric:a", "numeric:b") or
                not _num(surface.get("value")) or not isinstance(surface.get("calculatorKey"), str) or
                not surface["calculatorKey"] or not isinstance(surface.get("textKey"), str) or not surface["textKey"] or
                not 2 <= len(setup) <= 4 or any(a["op"] != "fill" or not _num(a["probe"]) for a in setup)):
            return False
        if op == "numeric_panel":
            return probe == surface["probe"]
        # A continuously updating calculator has no submit. A verifier that
        # explicitly binds every native fill including the final commit is needed.
        return (op == "fill" and _num(probe) and
                surface.get("syntheticActionValues") == [*used, probe])
    if kind == "native-dated-record":
        if (op != "dated_record" or probe not in ("dated:a", "dated:b") or
                surface.get("scope") != "native-dated-record/v1" or
                surface.get("associationOnly") is not True or surface.get("syntheticInputs") is not True or
                not _inside(surface["resultROI"], surface.get("dateROI")) or
                not _inside(surface["resultROI"], surface.get("valueROI")) or
                len(setup) not in (2, 3) or [a["op"] for a in setup[-2:]] != ["fill", "fill"] or
                len(setup) == 3 and (setup[0]["op"] != "local_tab" or
                                      not re.fullmatch(r"tab:[0-9]", setup[0]["probe"])) or
                used[-2:] != [surface.get("date"), surface.get("value")] or
                not _num(used[-1]) or not re.fullmatch(r"\d{4}-\d\d-\d\d", used[-2])):
            return False
        try:
            return date.fromisoformat(used[-2]).isoformat() == used[-2]
        except ValueError:
            return False
    if kind == "native-rich-heading-preview":
        from tools.native_rich_heading_proof import OP,PROBE,SCOPE,SAMPLE
        area=surface.get("contextROI")
        return (len(setup)==2 and setup[0]["op"]=="click" and setup[0]["probe"]=="" and
                setup[1]["op"]=="fill" and setup[1]["probe"]==SAMPLE and op==OP and
                probe==surface.get("probe")==PROBE and surface.get("scope")==SCOPE and
                _same_mode_anchor(setup[0]["nativeControlROI"],action["nativeControlROI"]) and
                surface.get("value")==surface.get("heading")==SAMPLE and
                isinstance(surface.get("originalHeading"),str) and 0<len(surface["originalHeading"])<=90 and
                surface["originalHeading"]!=SAMPLE and surface.get("literalText") is True and
                _native_id(surface.get("key")) and _native_id(surface.get("toggleKey")) and
                surface["key"]!=surface["toggleKey"] and _sha(surface.get("contextSha256")) and
                _sha(surface.get("structureSha256")) and surface.get("originalStructureKept") is True and
                surface.get("editingActivationVerified") is True and surface.get("viewerModeConfirmed") is True and
                surface.get("modeOnlyControlKeptTitle") is True and surface.get("originalHeadingIdentityKept") is True and
                surface.get("savesClaimed") is False and surface.get("persistenceProved") is False and
                type(surface.get("independentPreviewSessions")) is int and surface["independentPreviewSessions"]==2 and
                _roi(area) and _disjoint(area,surface.get("resultROI")))
    if kind == "native-document-title-preview":
        from tools.native_document_title_proof import OP,PROBE,SCOPE,SAMPLE
        area=surface.get("contextROI")
        return (len(setup)==1 and setup[0]["op"]=="fill" and setup[0]["probe"]==SAMPLE and
                op==OP and probe==surface.get("probe")==PROBE and surface.get("scope")==SCOPE and
                surface.get("value")==surface.get("heading")==SAMPLE and
                isinstance(surface.get("originalHeading"),str) and 0<len(surface["originalHeading"])<=80 and
                surface["originalHeading"]!=SAMPLE and surface.get("literalText") is True and
                _native_id(surface.get("key")) and _native_id(surface.get("toggleKey")) and
                surface["key"]!=surface["toggleKey"] and _sha(surface.get("contextSha256")) and
                surface.get("viewerModeConfirmed") is True and surface.get("modeOnlyControlKeptTitle") is True and
                surface.get("originalHeadingIdentityKept") is True and surface.get("savesClaimed") is False and
                surface.get("persistenceProved") is False and type(surface.get("independentPreviewSessions")) is int and
                surface["independentPreviewSessions"]==2 and _roi(area) and _disjoint(area,surface.get("resultROI")))
    if kind == "native-interval-chart":
        return (len(setup) == 1 and setup[0]["op"] == "click" and setup[0]["probe"] == "" and
                op == "interval_task" and probe == surface.get("probe") == "interval:create" and
                surface.get("scope") in ("native-interval-chart/v1", "native-interval-chart/v2") and
                surface.get("name") == "Studio design review" and surface.get("persistenceProved") is False and
                type(surface.get("startIndex")) is int and 0 <= surface["startIndex"] < 400 and
                type(surface.get("duration")) is int and 1 <= surface["duration"] <= 365 and
                _inside(surface["resultROI"], surface.get("barROI")) and
                _inside(surface["resultROI"], surface.get("labelROI")))
    return False


def qualify(step, clip):
    """Return a deterministic binding, not authorization or proof of new pixels.

    The caller must only use fresh captured narrative evidence after independent
    positive/negative verification. The renderer must additionally verify the
    file hashes, chronology and final decoded native result as usual.
    """
    if (not isinstance(step, dict) or not isinstance(clip, dict) or
            type(step.get("id")) is not int or step["id"] != 0 or
            step.get("linkage") != "pinned_verified_seed" or not _proof(step.get("proof"),step.get("resultKind")) or
            type(step.get("pixels")) is not int or step["pixels"] < 16 or
            clip.get("file") != "take00.clip" or not _sha(clip.get("sha256"))):
        return None
    surface = step.get("surface")
    if (not isinstance(surface, dict) or not isinstance(surface.get("kind"), str) or not bound(surface) or step.get("resultKind") != surface["kind"] or
            not _sha(surface.get("beforeSig")) or not _sha(surface.get("afterSig")) or
            surface["beforeSig"] == surface["afterSig"] or
            not _same_roi(step.get("resultROI"), surface.get("resultROI")) or
            type(step.get("resultIsLiteralText")) is not bool or
            step["resultIsLiteralText"] != (surface.get("literalText") is True)):
        return None
    visible = step.get("visibleResult")
    if (not isinstance(visible, str) or not visible.strip() or len(visible) > 180 or
            step["resultIsLiteralText"] and visible != surface.get("value")):
        return None

    clocks = tuple(step.get(k) for k in ("beginSec", "actionSec", "firstResultSec", "resultSec", "endSec"))
    if not all(_finite(t) for t in clocks):
        return None
    begin, main, observed, result, end = clocks
    if not (0 <= begin < main < observed <= result == end <= 120):
        return None

    actions = step.get("actions")
    single = surface["kind"] in _ONE_ACTION
    if not isinstance(actions, list) or (len(actions)!=1 if single else not 2 <= len(actions) <= 5):
        return None
    gradient_position=surface["kind"]=="native-gradient-position"
    rich_preview=surface["kind"]=="native-rich-heading-preview"
    sidebar=surface["kind"]=="native-note-sidebar"
    if sidebar:
        from tools.native_note_sidebar import BODY as sidebar_body
    else:sidebar_body=None
    named_record=(surface["kind"]=="native-persisted-record" and
                  surface.get("scope")=="same-named-container-record-reopened/v1")
    named_views=named_record and all(isinstance(a,dict) for a in actions) and _named_view_sequence(actions)
    previous = begin
    boxes = []
    for i, a in enumerate(actions):
        if (not isinstance(a, dict) or a.get("setupOnly") is not (i < len(actions)-1) or
                not isinstance(a.get("op"), str) or not isinstance(a.get("probe"), str) or (len(a["probe"]) > 65 and (not sidebar or a["probe"]!=sidebar_body)) or
                not _finite(a.get("atSec")) or not previous < a["atSec"] <= main or
                not _roi(a.get("nativeControlROI")) or any(_coincident(a["nativeControlROI"], b)
                    and not (rich_preview and i==2 and j==0 and _same_mode_anchor(a["nativeControlROI"],b))
                    and not (gradient_position and i==len(actions)-1 and j==i-1 and actions[j].get("op")=="fill" and a.get("op")=="gradient_position_commit" and _same_roi(a["nativeControlROI"],b))
                    # The proved blank-container transition may put the new
                    # input over the old overview button's former screen spot.
                    # Reuse never extends to a second click or either submit.
                    and not (named_views and j==0 and i==len(actions)-2 and a.get("op")=="fill" and actions[j].get("op")=="click")
                    for j,b in enumerate(boxes))):
            return None
        boxes.append(a["nativeControlROI"])
        previous = a["atSec"]
    if not (abs(previous-main) <= _TIME_EPS and _same_roi(step.get("control"), boxes[-1])):
        return None
    terminal = None
    if single:
        terminal = _terminal(surface,actions[0])
        if terminal is None:return None
    elif not _complete(surface,actions):
        return None
    paired=surface["kind"]=="native-paired-table-compare"
    note_card=surface["kind"]=="native-note-collection"
    body_note=surface["kind"]=="native-body-only-note"
    saved=body_note or surface["kind"] in ("native-saved-document","native-note-collection","native-note-sidebar")
    if saved:
        readback=step.get("nativeSaveReadback")
        if (not isinstance(readback,dict) or readback.get("sameEntry") is not True or readback.get("sameBrowserContext") is not True or
                not _finite(readback.get("reopenAtSec")) or
                not (actions[-2]["atSec"]<readback["reopenAtSec"]<main if sidebar else main<readback["reopenAtSec"]<observed) or
                type(step["proof"].get("separateReopenWitnesses")) is not int or step["proof"]["separateReopenWitnesses"]!=2):
            return None
        terminal=(_note_sidebar_witnesses(surface,actions) if sidebar else _note_witnesses(surface,actions[-1]) if note_card else
                  body_note_witnesses(surface,actions) if body_note else
                  [dict(role="native-document-reopened-body",roi=list(step["resultROI"]),literalText=True,value=visible)])
    if paired:
        revealed=step.get("pairedResultRevealSec")
        if revealed is not None and (not _finite(revealed) or not main<revealed<observed):
            return None
        terminal=_paired_table_witnesses(surface,actions[-1])
    if surface["kind"] in ("native-persisted-record","native-workspace-article") and (type(step["proof"].get("separateReopenWitnesses")) is not int or
            step["proof"]["separateReopenWitnesses"]!=2):
        return None
    if surface["kind"]=="inventory":
        witness_count=step["proof"].get("separateReopenWitnesses")
        terminal=retained_record_anchors(surface)
        if (type(witness_count) is not int or witness_count!=2 or not terminal or
                visible!=f'{surface["sampleName"]} ({surface["sampleCode"]}) retained after reopening'):
            return None

    times, sources = clip.get("seconds"), clip.get("frameSources")
    start, stop = step.get("beginFrameIndex"), step.get("resultFrameIndex")
    if (not isinstance(times, list) or not isinstance(sources, list) or
            not 5 <= len(times) == len(sources) <= 135 or type(start) is not int or type(stop) is not int or
            not 0 <= start < stop < len(times) or
            (start, stop) != (0, len(times)-1) or step.get("endFrameIndex") != stop or
            not all(_finite(t) for t in times) or any(a >= b for a,b in zip(times,times[1:])) or
            any(tag not in ("cdp", "screenshot") for tag in sources) or
            not sources[start] == sources[stop] == "screenshot" or
            abs(times[start]-begin) > _TIME_EPS or abs(times[stop]-result) > _TIME_EPS):
        return None
    native = [i for i in range(start+1, stop) if sources[i] == "cdp"]
    before_main = [i for i in native if actions[0]["atSec"] <= times[i] < main]
    after_main = [i for i in native if main < times[i] < observed]
    if (type(step.get("rawCDPFrames")) is not int or step["rawCDPFrames"] != len(native) or
            type(clip.get("totalNativeIntermediateFrames")) is not int or clip["totalNativeIntermediateFrames"] != len(native) or
            (not before_main and not single) or not after_main or len(native) < 3):
        return None
    # Intermediate frames prove continuous native capture, not the settled
    # outcome itself. A one-action film needs no invented setup timing.
    if surface["kind"] in ("native-local-task-card","native-local-categorized-note","native-fixed-lane-task"):
        if step["proof"].get("separateReopenWitnesses")!=2:return None
        cuts=[a["atSec"] for a in actions]
        windows=[[i for i in native if lo<times[i]<hi] for lo,hi in zip(cuts,cuts[1:]+[observed])]
        if not all(windows):return None
        witnesses=[w[-1] for w in windows]
    elif surface["kind"]=="native-markdown-heading-preview":
        before_setup=[i for i in native if times[i]<actions[0]["atSec"]]
        if not before_setup or not before_main or not after_main:return None
        witnesses=[before_setup[-1],before_main[-1],after_main[0]]
    elif body_note:
        saved_frame=readback.get("savedFrame")
        if (not terminal or not isinstance(saved_frame,dict) or set(saved_frame)!={"index","sec","sha256"} or
            type(saved_frame.get("index")) is not int or not start<saved_frame["index"]<stop or
            sources[saved_frame["index"]]!="screenshot" or saved_frame.get("sec")!=times[saved_frame["index"]] or
            not main<saved_frame["sec"]<readback["reopenAtSec"] or not _sha(saved_frame.get("sha256"))):
            return None
        after_save=[i for i in after_main if times[i]<readback["reopenAtSec"]]
        after_reopen=[i for i in after_main if times[i]>readback["reopenAtSec"]]
        if not after_save or not after_reopen:return None
        witnesses=[before_main[-1],after_save[0],after_reopen[-1]]
    elif rich_preview or paired or saved:
        # Both native setup phases must have their own captured transition.
        between_open_and_type=[i for i in before_main if times[i]<actions[1]["atSec"]]
        between_type_and_preview=[i for i in before_main if times[i]>=actions[1]["atSec"]]
        if not between_open_and_type or not between_type_and_preview:return None
        witnesses=[between_open_and_type[-1],between_type_and_preview[-1],after_main[0]]
    elif single:
        witnesses=[after_main[0]]
        if native[0] not in witnesses:witnesses.append(native[0])
        witnesses.extend(i for i in reversed(native) if i not in witnesses)
        witnesses=sorted(witnesses[:3])
    else:
        witnesses = sorted({before_main[-1], after_main[0]})
        witnesses.append(next(i for i in reversed(native) if i not in witnesses))
        witnesses.sort()
    contract = dict(schema=SCHEMA, kind=surface["kind"], actionIndices=list(range(len(actions))),
                    mainActionIndex=len(actions)-1, nativeFrameIndices=witnesses, resultFrameIndex=stop)
    if single:contract.update(viewKind="single-native-action",terminalWitnesses=terminal)
    if surface["kind"]=="native-fixed-lane-task":
        contract.update(viewKind="fixed-task-in-verified-original-column",terminalWitnesses=[
            dict(role="native-fixed-task-column",roi=surface["laneROI"],literalText=True,value=surface["lane"])])
    if surface["kind"]=="native-local-task-card":
        contract.update(viewKind="local-task-in-original-column",terminalWitnesses=[
            dict(role="native-task-column-name",roi=surface["laneROI"],literalText=True,value=surface["lane"])])
    if surface["kind"]=="native-local-categorized-note":
        contract.update(viewKind="local-note-with-native-category",terminalWitnesses=[
            dict(role="native-note-category",roi=surface["categoryROI"],literalText=True,value=surface["category"])])
    if surface["kind"]=="native-markdown-heading-preview":
        contract.update(viewKind="same-pane-markdown-heading")
    if surface["kind"]=="native-gradient-position":
        contract.update(viewKind="original-gradient-position-and-css",terminalWitnesses=[
            dict(role="original-painted-gradient",roi=surface["paintROI"],literalText=False,value="")])
    if surface["kind"]=="native-fragment-palette":
        contract.update(viewKind="same-document-resized-native-palette",terminalWitnesses=_fragment_palette_witnesses(surface,actions))
    if surface["kind"]=="native-empty-palette":
        contract.update(viewKind="same-session-counted-native-palette",terminalWitnesses=_empty_palette_witnesses(surface,actions))
    if surface["kind"]=="native-calculation-history":
        contract.update(viewKind="same-session-calculation-history",terminalWitnesses=_calculation_history_witnesses(surface,actions))
    if paired:
        contract.update(viewKind="paired-native-csv-comparison",terminalWitnesses=terminal)
        if revealed is not None:contract["revealedAt"]=revealed
    if saved:contract.update(viewKind="local-saved-document-readback",terminalWitnesses=terminal,reopenedAt=readback["reopenAtSec"])
    if body_note:contract["savedBeforeReopenFrame"]=readback["savedFrame"]
    if surface["kind"]=="inventory":contract.update(viewKind="retained-record-creation",terminalWitnesses=terminal)
    if surface["kind"] in ("native-document-title-preview","native-rich-heading-preview"):
        role="native-preserved-heading-format" if rich_preview else "native-document-neighbor"
        contract.update(viewKind="edit-to-read-only-preview",terminalWitnesses=[
            dict(role=role,roi=list(surface["contextROI"]),literalText=False,value="")
        ])
    data = [
        contract, clip["sha256"], times, sources, clocks, step["surface"], step["resultROI"], visible,
        [(a["op"], a["probe"], a["atSec"], a["nativeControlROI"],a["nativeViewPhase"]) if named_record else
         (a["op"], a["probe"], a["atSec"], a["nativeControlROI"]) for a in actions],
        step["proof"]["controlFrame"], step["proof"]["replayFrame"],
    ]
    if sidebar and readback.get("cameraFrames") is not None:
        data.append(readback["cameraFrames"])
    try:
        encoded = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        return None
    return dict(contract, sha256=hashlib.sha256(encoded.encode("ascii")).hexdigest())


def matches_contract(step, clip, contract):
    if not isinstance(contract, dict):
        return False
    result = qualify(step, clip)
    # Type-sensitive equality prevents bool/float substitution for frame indices.
    try:
        return result is not None and json.dumps(contract, sort_keys=True) == json.dumps(result, sort_keys=True)
    except (TypeError, ValueError):
        return False
