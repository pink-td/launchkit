"""Whole-row, native-pixel proof of one explicit local table sort."""
from __future__ import annotations

import hashlib
import json
import math
import re

from PIL import Image, ImageChops, ImageFilter, ImageOps
from tools import markup_proof as M
from tools.data_reduction_proof import _stable_changes
from tools.native_table_sort_rules import BASIS,DIRECTIONS,order,verify as ordered

KIND = "native-table-sort"
SCOPE = "native-table-sort/v1"
OP = "table_sort_step"
SLOT = 66000
_SAFE = re.compile(r"[A-Za-z0-9+.-][A-Za-z0-9 ._()+-]{0,49}\Z")
_RISK = re.compile(r"\b(?:email|address|phone|customer|patient|password|account|user|employee|secret|token|private|login)\b",re.I)
_PHONE = re.compile(r"\d(?:[ .()-]*\d){6,}")


def _hash(*parts):
    return hashlib.sha256(json.dumps(parts,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()


def _key(v):
    return isinstance(v,str) and bool(re.fullmatch(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,11})",v))


def _text(x):
    return isinstance(x,str) and bool(_SAFE.fullmatch(x)) and not _RISK.search(x) and not _PHONE.search(x) and x==x.strip()


def _item(x,outer):
    if not isinstance(x,dict) or not _text(x.get("text")):
        return None
    box,ink=M._rect(x.get("box")),M._rect(x.get("textBox"))
    return (x["text"],box,ink) if box and ink and M._inside(outer,box) and M._inside(box,ink) else None


def _record(records,key=None):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,list) or len(records)>120:return None
    candidates=[s for s in records if isinstance(s,dict) and s.get("kind")==KIND and (key is None or s.get("key")==key)]
    if len(candidates)!=1:return None
    z=candidates[0]
    box=M._rect(z.get("box")); k=z.get("key"); stamp=z.get("stamp")
    cols=z.get("headers");rows=z.get("rows");btn=z.get("control")
    if (not box or not _key(k) or type(stamp) not in (float,int) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(cols,list) or not 2<=len(cols)<=6 or not isinstance(rows,list) or not 3<=len(rows)<=18 or
        not isinstance(btn,dict) or not _key(btn.get("key")) or k==btn.get("key") or not _text(btn.get("label")) or
        type(btn.get("column")) is not int or not 0<=btn["column"]<len(cols)):
        return None
    h=tuple(_item(x,box) for x in cols);c=btn["column"]; control=M._rect(btn.get("box"))
    sort=btn.get("ariaSort") or "none";hint=z.get("directionHint");interaction=btn.get("interaction","button")
    if (not all(h) or len({v[0].lower() for v in h})!=len(h) or not control or not M._inside(h[c][1],control) or
        sort not in ("none",*DIRECTIONS) or hint not in (None,*DIRECTIONS) or interaction not in ("button","table-header")):
        return None
    rowboxes=[]; parsed=[]; y=max(b[1]+b[3] for _,b,_ in h)
    for raw in rows:
        if not isinstance(raw,dict):return None
        rb=M._rect(raw.get("box"));cells=raw.get("cells")
        if not rb or not M._inside(box,rb) or rb[1]<y-2 or not isinstance(cells,list) or len(cells)!=len(h):return None
        entries=tuple(_item(x,rb) for x in cells)
        if not all(entries) or any(abs(e[1][0]-header[1][0])>4 or abs(e[1][2]-header[1][2])>8
                                for e,header in zip(entries,h)):return None
        y=rb[1]+rb[3];rowboxes.append(rb);parsed.append(entries)
    matrix=tuple(tuple(v[0] for v in row) for row in parsed)
    if order(matrix,col=c,direction="ascending") is None:return None
    return dict(key=k,stamp=stamp,box=box,header=h,rows=tuple(parsed),rowBoxes=tuple(rowboxes),matrix=matrix,
                button=btn["key"],buttonBox=control,label=btn["label"],column=c,sort=sort,hint=hint,interaction=interaction)


def _sig(s):
    return _hash(SCOPE,s["key"],s["button"],s["column"],tuple(c[0] for c in s["header"]),s["matrix"],s["sort"])


def _shape(a,b,*,observed_sort=False):
    from tools.native_table_sort_widgets import same_reflow_slot
    shift=observed_sort and a["interaction"]=="table-header" and b["interaction"]=="table-header"
    same=same_reflow_slot if shift else lambda x,y:M._near(x,y,4)
    return (all(a[x]==b[x] for x in ("key","button","column","interaction")) and
            re.sub(r" (?:ascending|descending)$","",a["label"],flags=re.I)==re.sub(r" (?:ascending|descending)$","",b["label"],flags=re.I) and
            tuple(x[0] for x in a["header"])==tuple(x[0] for x in b["header"]) and
            M._near(a["box"],b["box"],4) and same(a["buttonBox"],b["buttonBox"]) and
            all(same(x[1],y[1]) for x,y in zip(a["header"],b["header"])) and
            len(a["rows"])==len(b["rows"]) and
            all(M._near(x,y,4) for x,y in zip(a["rowBoxes"],b["rowBoxes"])))


def _direction(r):
    if r["hint"]:
        return r["hint"] if r["hint"]!=r["sort"] else None
    return "descending" if r["sort"]=="ascending" else "ascending"


def candidate_rows(page):
    from tools.native_table_sort_widgets import observe
    v=observe(page)
    try:r=_record(v)
    except (ValueError,TypeError,KeyError):return []
    if not r or not (d:=_direction(r)):
        return []
    if order(r["matrix"],col=r["column"],direction=d)==r["matrix"]:
        return []
    return [dict(i=SLOT,tag=KIND,type=KIND,id=r["button"],label=r["label"],hint="local sample table, explicit numeric column sort",
                 form=False,tableSortKey=r["key"],sortButtonKey=r["button"],sortDirection=d,box=list(r["buttonBox"]))]


def state_at(records,surface):
    try:
        r=_record(records,surface.get("key"))
        return _sig(r) if r and r["button"]==surface.get("buttonKey") and r["column"]==surface.get("column") else None
    except (ValueError,TypeError,KeyError):return None


def _glyph(frame,box):
    # Valid even for a single printed digit. Only original pixels in the
    # visible DOM Range enter this mask, not markup, metadata or a guess.
    q=M._crop(frame,box)
    if q.width<5 or q.height<9:return None
    p=q.histogram();den=q.width*q.height
    def qv(f):
        n=0
        for i,count in enumerate(p):
            n+=count
            if n>=f*den:return i
        return 255
    lo,hi=qv(.06),qv(.94)
    if hi-lo<44:return None
    corner=sorted(q.getpixel(x) for x in ((0,0),(0,q.height-1),(q.width-1,0),(q.width-1,q.height-1)))[2]
    cut=(lo+hi)//2
    mask=q.point(lambda v: 255 if (v<cut if corner>=cut else v>cut) else 0)
    bound=mask.getbbox()
    if not bound or mask.histogram()[-1] < max(7,den*.035) or bound[2]-bound[0]<3 or bound[3]-bound[1]<7:return None
    tight=ImageOps.contain(mask.crop(bound),(34,36),Image.Resampling.BILINEAR)
    out=Image.new("L",(42,44),0)
    out.paste(tight,((42-tight.width)//2,(44-tight.height)//2))
    return out.point(lambda n:255 if n>135 else 0)


def _registered_glyph(a,b):
    # Both masks are original pixels from the text ranges, normalized to
    # 42x44. Register at most 2 pixels per axis after a proved native reflow.
    # Do not optimize scale, rotate or synthesize any stroke.
    best=(0.,0.)
    for dx in range(-2,3):
        for dy in range(-2,3):
            q=Image.new("L",b.size,0)
            q.paste(b,(dx,dy))
            j=M._jaccard(a,q)
            if j<=best[0]:continue
            wa=a.filter(ImageFilter.MaxFilter(5));wb=q.filter(ImageFilter.MaxFilter(5))
            coverage=min(ImageChops.darker(a,wb).histogram()[-1]/max(1,a.histogram()[-1]),
                         ImageChops.darker(q,wa).histogram()[-1]/max(1,q.histogram()[-1]))
            best=j,coverage
    return best


def _native_migrated(a,old,actual,*,register):
    if not register:
        return min(M._jaccard(a,x) for x in actual)>=.64
    # Replicated outputs must match each other without registration. The
    # bounded tolerance applies only to the moved glyph across re-layout.
    if min(M._jaccard(actual[0],x) for x in actual[1:])<.76:
        return False
    for x in actual:
        same,coverage=_registered_glyph(a,x)
        alternate,_=_registered_glyph(old,x)
        if same-alternate<.15 or not (same>=.64 or same>=.55 and coverage>=.93):
            return False
    return True


def _paint(groups,changes,col):
    witnesses=[]
    for move in changes["moves"]:
        j,k=move["before"],move["after"]
        before,after=groups[1][0][0],groups[1][0][2]
        oldtext=before["matrix"][k][col]; newtext=after["matrix"][k][col]
        if oldtext==newtext:continue
        old=[]; migrated=[]; end=[]
        for i,(states,frames) in enumerate(groups):
            old.append(_glyph(frames[0],states[0]["rows"][k][col][2]))
            migrated.append(_glyph(frames[0],states[0]["rows"][j][col][2]))
            if i==0:
                old.extend(_glyph(frames[t],states[t]["rows"][k][col][2]) for t in (1,2))
            else:
                end.extend(_glyph(frames[t],states[t]["rows"][k][col][2]) for t in (1,2))
        if any(x is None for x in (*old,*migrated,*end)):continue
        register=(before["interaction"]=="table-header" and
                  not M._near(before["buttonBox"],after["buttonBox"],3))
        if (min(M._jaccard(old[0],x) for x in old[1:])<.65 or
            min(M._jaccard(migrated[0],x) for x in migrated[1:])<.64 or
            not _native_migrated(migrated[0],old[0],end,register=register) or
            max(M._jaccard(old[0],x) for x in end)>.94):
            continue
        roi=after["rows"][k][col][2];pix=_stable_changes(groups,after["rows"][k][col][1])
        if pix<max(10,round(roi[2]*roi[3]*.04)):continue
        witnesses.append(dict(slot=k,sourceSlot=j,before=oldtext,value=newtext,roi=M._roi([roi]),pixels=pix))
    if len(witnesses)<2:return [],0
    return witnesses,sum(x["pixels"] for x in witnesses)


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict) or plan[0].get("op")!=OP:return None,0
    a=plan[0];c=a.get("row");d=a.get("value")
    if not isinstance(c,dict) or d not in DIRECTIONS or c.get("sortDirection")!=d:return None,0
    key,button=c.get("tableSortKey"),c.get("sortButtonKey")
    if not _key(key) or not _key(button):return None,0
    try:
        from tools.committed_sort_import_proof import accepted_binding
        groups=[];stamps=set();first=None;positive=None;logical=None;bindings=[];negative_actions=set()
        for i,run in enumerate((negative,one,two)):
            q=run.get("tableSortReceipt"); v=run.get("surfaces")
            if (not isinstance(q,dict) or q.get("key")!=key or q.get("controlKey")!=button or
                q.get("probe")!=d or q.get("control") is not (i==0) or q.get("clicked") is not (i!=0)
                or q.get("sameDocument") is not True or not isinstance(v,list) or len(v)!=3):
                return None,0
            audit=run.get("intercepted") or run.get("routing") or {}
            if any(t for k,t in audit.items() if k.startswith("blocked_") or k in ("request_outside_origin","page_error")):return None,0
            seen=tuple(_record(s,key) for s in v)
            if not all(seen):return None,0
            old,early,end=seen; col=old["column"]
            if (old["stamp"] in stamps or q.get("stamp")!=old["stamp"] or q.get("column")!=col or
                _direction(old)!=d or any(s["stamp"]!=old["stamp"] for s in seen) or
                not all(_shape(old,s,observed_sort=bool(i)) for s in seen[1:]) or not _shape(early,end) or
                _sig(early)!=_sig(end) or not M._near(old["buttonBox"],M._rect(c.get("box")),4)):
                return None,0
            stamps.add(old["stamp"])
            action=q.get("negativeMethod")
            if action not in ("hover","hover-focus") or (old["interaction"]=="button" and action!="hover-focus"):
                return None,0
            negative_actions.add(action)
            bindings.append(accepted_binding(run,old))
            if first is None:first=old
            elif _sig(first)!=_sig(old) or not _shape(first,old):return None,0
            if not i:
                if _sig(old)!=_sig(end):return None,0
            else:
                result=ordered(old["matrix"],end["matrix"],col=col,direction=d)
                if not result or end["sort"] not in ("none",d) or (old["sort"]!="none" and end["sort"]!=d):
                    return None,0
                if positive is None:positive=end; logical=result
                elif _sig(positive)!=_sig(end) or not _shape(positive,end):return None,0
            frames=M._frames(run)
            if not frames:return None,0
            groups.append((seen,frames))
        if len(set(bindings))!=1 or len(negative_actions)!=1:return None,0
        witnesses,pixels=_paint(groups,logical,first["column"])
        if not witnesses:return None,pixels
        roi=M._roi([positive["box"]]);head=positive["header"][first["column"]]
        surface=dict(kind=KIND,scope=SCOPE,key=key,buttonKey=button,column=first["column"],basis=BASIS,probe=d,
                     columnLabel=head[0],beforeSig=_sig(first),afterSig=_sig(positive),resultROI=roi,
                     beforeRows=[list(r) for r in first["matrix"]],afterRows=[list(r) for r in positive["matrix"]],
                     rowCount=len(positive["matrix"]),changedRows=len(logical["movedSlots"]),nativeSortWitnesses=witnesses,
                     nativeColumnTitleROI=M._roi([head[2]]),negativeHoverKeptOrder=True,
                     negativeFocusKeptOrder=negative_actions=={"hover-focus"},negativeMethod=next(iter(negative_actions)),
                     independentTableSessions=2,
                     sameOriginalRows=True,persistenceProved=False,literalText=False)
        if bindings[0]:surface["committedExampleBinding"]=bindings[0]
        headline=f'{len(positive["matrix"])} original rows sorted {d} by {head[0]}'
        return dict(surface=surface,matched=[headline],region=roi,targetROI=roi,pixels=pixels),pixels
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError,IndexError):
        return None,0
