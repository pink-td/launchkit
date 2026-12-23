"""Two authentic stages of one native palette; no generated swatch graphics."""
from __future__ import annotations
from collections import Counter
import math
import re
from types import SimpleNamespace

from PIL import Image, ImageDraw

from backend.cinema import complete_workflow_lens as workflow
from backend.cinema.comparison_lens import _bbox_px, _record, _union_roi, _view
from backend.cinema.default_native_hook import _binding, _meaningful_delta, _safe_roi
from backend.cinema.launch_art import _font

KIND='native-palette-linked-editorial'
OPENING='native-palette-original-opening'
ENDING='native-palette-original-ending'
HOLD_SEC=3.4
_LINK='same_native_palette_values_precede_a_real_count_transition'
_HASH=re.compile(r'[0-9a-f]{64}\Z')


def _range(row):
    raw=row.get('sourceRange')
    if (not isinstance(raw,(list,tuple)) or len(raw)!=2 or
            any(type(x) not in (int,float) or not math.isfinite(x) for x in raw) or not 0<=raw[0]<raw[1]<=1):
        return None
    return tuple(raw)


def _state(row):
    s=row.get('surface')
    if not isinstance(s,dict) or s.get('kind')!='native-palette' or s.get('scope')!='native-palette/v1':
        return None
    k,s1,s2,stamp=(s.get(x) for x in ('key','beforeSig','afterSig','sourceStamp'))
    old,n=s.get('beforeCount'),s.get('count')
    if (not isinstance(k,str) or not re.fullmatch(r'[A-Za-z0-9._:/ -]{1,140}',k)
            or not all(isinstance(x,str) and _HASH.fullmatch(x) for x in (s1,s2))
            or s1==s2 or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0
            or not all(type(v) is int and 2<=v<=16 for v in (old,n))):
        return None
    result,label=_safe_roi(s.get('resultROI')),_safe_roi(s.get('labelROI'))
    if result is None or label is None:return None
    return k,s1,s2,stamp,old,n,s.get('probe'),result,label


def _basis(rows,clips):
    if not isinstance(rows,(tuple,list)) or not isinstance(clips,(tuple,list)) or len(rows)!=2 or len(clips)!=2:return None
    out=[]
    for i,(row,clip) in enumerate(zip(rows,clips)):
        source=_binding(row)
        if not source:return None
        original=getattr(clip,'row',None)
        if _binding(original)!=source:return None
        w,other=_range(row),_range(original)
        state=_state(row)
        result=_safe_roi(row.get('resultROI'))
        if (not w or w!=other or not state or state!=_state(original) or not result
                or _safe_roi(original.get('resultROI'))!=result or max(abs(x-y) for x,y in zip(result,state[7]))>.015
                or row.get('op')!='palette_step' or row.get('value')!=state[6]
                or (i and row.get('linkage')!=_LINK)):
            return None
        control=_safe_roi(row.get('control'))
        if _safe_roi(original.get('control'))!=control:return None
        out.append((source,w,state,result,control))
    a,b=out
    sa,sb=a[2],b[2]
    if (a[0][:2]!=b[0][:2] or a[0][3]>b[0][2] or a[1][1]>b[1][0]+1e-8
            or sa[0]!=sb[0] or sa[2]!=sb[1] or sa[3]!=sb[3]
            or sa[6]!='palette:generate' or sb[6]!='palette:resize'
            or sa[4]!=sa[5] or sb[4]!=sa[5] or sb[4]==sb[5]):
        return None
    return tuple(out)


def _first(row,clip):
    normalized=dict(row,controlROI=row.get('control'))
    return normalized,SimpleNamespace(row=dict(clip.row,controlROI=clip.row.get('control')),get=clip.get)


def _accent(image,roi):
    x,y,r,b=_bbox_px(roi,image.size)
    if min(r-x,b-y)<16:return None
    cut=image.convert('RGB').crop(tuple(round(v) for v in (x,y,r,b))).resize((64,32),Image.Resampling.BOX)
    clear=[p for p in cut.getdata() if max(p)-min(p)>=30 and 32<=sum(p)/3<=224]
    if len(clear)<max(32,(64*32)//16):return None
    bins=Counter(tuple(v//24 for v in p) for p in clear)
    group,n=bins.most_common(1)[0]
    if n<max(14,len(clear)*.08):return None
    sw=[p for p in clear if tuple(v//24 for v in p)==group]
    return tuple(round(sum(p[i] for p in sw)/len(sw)) for i in range(3))


def _matte(default,accent):
    if accent is None:return default
    # A small real chromatic reflection outside the opaque source crop.
    return (default[0],default[1],tuple(round(.63*b+.37*v*.46) for b,v in zip(default[2],accent)))


def select(rows,clips):
    basis=_basis(rows,clips)
    if not basis:return None
    fr,fc=_first(rows[0],clips[0])
    op=workflow.select(fr,fc)
    if not op:return None
    try:
        before,a=clips[0].get(0)
        immediately_before,prev=clips[1].get(0)
        final,b=clips[1].get(1)
        if ((a,prev,b)!=(basis[0][0][2],*basis[1][0][2:]) or
            not before.size==immediately_before.size==final.size or
            not _meaningful_delta(immediately_before,final,_bbox_px(basis[1][3],final.size))):
            return None
        state=basis[1][2]
        extent=_union_roi(state[7],state[8])
        placement=workflow._placement(final.size,basis[1][3],extent)
        if not placement:return None
        # Use the result coordinates solely as a measurement window on each
        # actual endpoint, never copy the terminal RGB to the opening.
        opening_matte=_matte(op['openingPalette'],_accent(before,basis[0][3]))
        closing_matte=_matte(workflow._palette(final,basis[1][3]),_accent(final,state[7]))
        return dict(kind=KIND,basis=basis,opening=op,openingMatte=opening_matte,
                    endingMatte=closing_matte,sourceSize=final.size,placement=placement,holdSec=HOLD_SEC)
    except (ArithmeticError,TypeError,ValueError,OSError,KeyError):
        return None


def opening(clips,rows,plan,u):
    if not isinstance(plan,dict) or plan.get('kind')!=KIND or not plan.get('basis') or _basis(rows,clips)!=plan['basis']:
        raise ValueError('unbound native palette opening')
    row,clip=_first(rows[0],clips[0])
    op=dict(plan['opening'],openingPalette=plan['openingMatte'])
    image,m=workflow.opening(clip,row,op,u)
    return image,dict(m,kind=OPENING)


def ending(clips,rows,plan,u,product=''):
    basis=_basis(rows,clips)
    if not basis or not isinstance(plan,dict) or plan.get('kind')!=KIND or basis!=plan.get('basis'):
        raise ValueError('unbound native palette ending')
    final,i=clips[1].get(1)
    source,_,state,result,_=basis[1]
    if i!=source[3] or final.size!=plan.get('sourceSize'):
        raise ValueError('native palette terminal frame changed')
    result_extent=_union_roi(state[7],state[8])
    placed=workflow._placement(final.size,result,result_extent)
    if not placed or placed!=plan.get('placement'):
        raise ValueError('native palette ending crop changed')
    crop,rect=placed
    result_layer=_record(final,1,rows[1],i,crop,rect,1.,result=result)
    label_layer=_record(final,1,rows[1],i,crop,rect,1.,result=state[8])
    if not result_layer.get('resultROI') or not label_layer.get('resultROI'):
        raise ValueError('native palette swatches or hex labels lost')
    x,y,w,h=rect
    base=workflow._ground(plan['endingMatte']).copy()
    base.paste(_view(final,crop,rect),(x,y))
    title=workflow._title(product)
    if title:
        tone=tuple(round(191+.17*v) for v in plan['endingMatte'][2])
        ImageDraw.Draw(base).text((x+w//2,y+h+29),title,font=_font(26),fill=tone,anchor='mt')
    return base,dict(kind=ENDING,qualifiedForDecode=True,sourceRole='original-terminal-palette',
                     sourceFrame=i,sourceResultROI=list(result),holdSec=HOLD_SEC,layers=[result_layer],
                     identityLayer=label_layer,nativeHexLayer=label_layer)
