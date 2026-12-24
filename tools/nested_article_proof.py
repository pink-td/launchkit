"""Proof for an anonymous native article in the same named local workspace lane."""
from __future__ import annotations

import hashlib
import json
import re

from backend.cinema.surface_proof import _box, _contains, _frames, _near, _norm, _open_jpeg
from tools.inventory_native_proof import _joint, _overlap, _same_image_set, _text_patch

KIND = "native-workspace-article"
SCOPE = "native-workspace-article/v1"
OP = "nested_article"
PROBE = "Pack color swatches"
WORKSPACE = "Paper lantern planning"
_STAMP = re.compile(r"[0-9]{9,16}(?:\.[0-9]{1,9})?\Z")
_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _./:#-]{0,116}\Z")
_HEADING = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{0,47}\Z")
_UNSAFE = re.compile(r"\b(?:account|address|billing|credentials?|email|login|medical|pass(?:word|code)|payment|phone|private|secret|tokens?)\b", re.I)


def _safe_key(x):
    return isinstance(x, str) and bool(_KEY.fullmatch(x)) and ".." not in x and not _UNSAFE.search(x)


def _heading(x):
    return isinstance(x,str) and bool(_HEADING.fullmatch(x)) and x == " ".join(x.split()) and not _UNSAFE.search(x)


def _digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()


def _stamp(value):
    if isinstance(value, str) and _STAMP.fullmatch(value):
        # Numeric browser epochs can encode the same instant with trailing zeros.
        return value.rstrip("0").rstrip(".") if "." in value else value
    return None


def _state(record):
    if not isinstance(record, dict) or type(count:=record.get("count")) is not int or count not in (0,1):
        return None
    stamp=_stamp(record.get("stamp"))
    if not stamp:
        return None
    if count == 0:
        if record.get("roi") is not None or record.get("box") is not None:
            return None
        return stamp, count, None, None
    roi, box = _box(record.get("roi")), _box(record.get("box"))
    if (not roi or not box or not 25<=roi[2]<=420 or not 8<=roi[3]<=60 or box[2]>850 or box[3]>390
        or not _contains(box, roi, pad=1.) or box[2]<45 or box[3]<13):
        return None
    return stamp,count,roi,box


def _signature(key,column,heading_hash,count):
    return _digest([SCOPE,key,column,WORKSPACE,heading_hash,count,PROBE if count else None])


def _receipt(d,key,negative):
    if (not isinstance(d,dict) or d.get("protocol")!=SCOPE or d.get("key")!=key
        or d.get("workspaceTitle")!=WORKSPACE or d.get("negative") is not negative
        or not _safe_key(d.get("columnKey")) or not _heading(d.get("heading"))):
        return None
    four=[_state(d.get(k)) for k in ("before","early","settled","retained")]
    if not all(four) or [x[1] for x in four]!=([0,0,0,0] if negative else [0,1,1,1]):
        return None
    if not (four[0][0]==four[1][0]==four[2][0] and four[3][0]!=four[0][0]):
        return None
    controls=d.get("controlBoxes")
    if not isinstance(controls,(list,tuple)) or not 1<=len(controls)<=10 or not all(_box(x) for x in controls):
        return None
    if not negative and not (_near(four[1][2],four[2][2],2.) and _near(four[1][3],four[2][3],3.)):
        return None
    return d["columnKey"],_digest(d["heading"]),four,[tuple(c) for c in controls]


def verify(negative, one, two, plan):
    """Confirm native title pixels after two isolated commits and two reloads."""
    try:
        if not isinstance(plan,(tuple,list)) or len(plan)!=1 or not isinstance(plan[0],dict):
            return None,0
        spec=plan[0]; row=spec.get("row")
        if spec.get("op")!=OP or spec.get("value")!=PROBE or not isinstance(row,dict):
            return None,0
        key=row.get("nestedArticleKey")
        if not _safe_key(key):return None,0
        metrics=[];images=[]
        for i,run in enumerate((negative,one,two)):
            if not isinstance(run,dict):return None,0
            record=_receipt(run.get("nestedArticle"),key,i==0)
            frames=_frames(run)
            if not record or not frames:return None,0
            metrics.append(record)
            images.append([_open_jpeg(x) for x in frames])
        if len({m[2][idx][0] for m in metrics for idx in (0,3)})!=6:return None,0
        lane,h=metrics[0][:2]
        if any(m[:2]!=(lane,h) for m in metrics):return None,0
        if any(im.size!=images[0][0].size for g in images for im in g) or images[0][0].size!=(1600,1000):return None,0
        area=metrics[1][2][2][2]; card=metrics[1][2][2][3]
        if any(not _near(a[2],area,2.) or not _near(a[3],card,3.) for m in metrics[1:] for a in m[2][1:3]):
            return None,0
        if any(_overlap(area,c) for m in metrics for c in m[3]):
            return None,0
        shapes=[_text_patch(seq[i],area) for seq in images[1:] for i in (1,2)]
        if not _same_image_set(shapes,min_ink=55):return None,0
        pixels=_joint(images,area)
        if pixels<45:return None,pixels
        roi=_norm(area)
        surface=dict(kind=KIND,key=key,scope=SCOPE,columnKey=lane,headingHash=h,value=PROBE,resultROI=roi,
                     beforeSig=_signature(key,lane,h,0),afterSig=_signature(key,lane,h,1),beforeCount=0,afterCount=1,
                     independentReplays=2,separateReopenWitnesses=2,persistedAfterIndependentReopens=True,
                     nativeExactTitle=True,nativeArticle=True,syntheticTitle=True,negativeNoCommit=True,literalText=True)
        return dict(ok=True,kind=KIND,matched=[PROBE],visibleResult=PROBE,region=roi,effect=roi,resultROI=roi,
                    targetROI=roi,pixels=pixels,resultIsLiteralText=True,surface=surface,
                    independentReplays=2,negativeExcluded=True),pixels
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError):
        return None,0


def state_at(receipt,surface):
    if (not isinstance(receipt,dict) or not isinstance(surface,dict) or surface.get("kind")!=KIND
        or surface.get("scope")!=SCOPE or surface.get("value")!=PROBE):
        return None
    d=receipt.get("nestedArticle", receipt)
    key,lane,h=(surface.get(k) for k in ("key","columnKey","headingHash"))
    if not _safe_key(key) or not _safe_key(lane) or not isinstance(d,dict) or type(d.get("negative")) is not bool:
        return None
    checked=_receipt(d,key,d["negative"])
    if not checked or checked[:2]!=(lane,h):
        return None
    return _signature(key,lane,h,checked[2][2][1])
