"""A readout ending that keeps the native label with its original value."""
from __future__ import annotations

import math
import re
from types import SimpleNamespace

from PIL import ImageDraw

from backend.cinema import complete_workflow_lens as workflow
from backend.cinema.comparison_lens import _bbox_px, _record, _union_roi, _view
from backend.cinema.default_native_hook import _binding, _meaningful_delta, _safe_roi
from backend.cinema.launch_art import _font

KIND='native-readout-linked-editorial'
OPENING='native-readout-original-opening'
ENDING='native-readout-original-ending'
HOLD_SEC=3.4
_HASH=re.compile(r'[a-f0-9]{64}\Z')
_CLEAN_LABEL=re.compile(r"[\w][\w .%()/'&+\-]{0,44}\Z",re.UNICODE)
_FAMILIES={
    'native-text-metrics':('text_metrics_step',('text-metrics:first','text-metrics:contrast'),
                           'same_text_metrics_update_for_a_new_example',('inputKey','resultKey','labelKey')),
    'native-live-text':('live_text_step',('live-text:first','live-text:contrast'),
                        'same_native_output_transforms_a_new_example',('inputKey','resultKey','labelKey')),
    'native-live-numeric':('live_numeric_step',('live-numeric:first','live-numeric:contrast'),
                           'same_live_readout_follows_a_new_native_setting',('resultKey','labelKey')),
    'native-numeric-panel':('numeric_panel',('numeric:a','numeric:b'),
                            'same_calculator_with_a_single_changed_example_input',('calculatorKey','slot','textKey')),
}


def _range(row):
    interval=row.get('sourceRange')
    if (not isinstance(interval,(list,tuple)) or len(interval)!=2 or
            any(type(v) not in (int,float) or not math.isfinite(v) for v in interval)
            or not 0<=interval[0]<interval[1]<=1):
        return None
    return tuple(interval)


def _string(value):
    return value if isinstance(value,str) and 0<len(value)<=150 else None


def _scope(row):
    s=row.get('surface')
    ctx=row.get('nativeResultContext')
    if not isinstance(s,dict) or not isinstance(ctx,dict):return None
    kind=s.get('kind')
    if kind not in _FAMILIES or s.get('scope')!=kind+'/v1' or s.get('literalText') is not True:
        return None
    label=s.get('resultLabel' if kind in ('native-live-text','native-text-metrics') else 'label')
    if not isinstance(label,str) or not _CLEAN_LABEL.fullmatch(label):return None
    label_roi, result_roi=_safe_roi(s.get('labelROI')),_safe_roi(s.get('resultROI'))
    if (label_roi is None or result_roi is None or _safe_roi(ctx.get('roi'))!=label_roi
            or ctx.get('kind')!='native-readonly-result-label' or ctx.get('visibleInResultFrame') is not True
            or ctx.get('label')!=label):
        return None
    before,after=s.get('beforeSig'),s.get('afterSig')
    if not all(isinstance(v,str) and _HASH.fullmatch(v) for v in (before,after)) or before==after:
        return None
    def identity(k):
        v=s.get(k)
        return v if k=='slot' and type(v) is int and 0<=v<=7 else _string(v) if k!='slot' else None
    own=tuple(identity(k) for k in ('key',)+_FAMILIES[kind][3])
    if any(v is None for v in own):return None
    return kind,own,label,label_roi,result_roi,before,after,s.get('probe')


def _basis(rows,clips):
    if not isinstance(rows,(list,tuple)) or not isinstance(clips,(list,tuple)) or len(rows)!=2 or len(clips)!=2:return None
    out=[]
    for row,clip in zip(rows,clips):
        source=_binding(row)
        raw=getattr(clip,'row',None)
        if not source or _binding(raw)!=source:return None
        span,state,result,control=_range(row),_scope(row),_safe_roi(row.get('resultROI')),_safe_roi(row.get('control'))
        if (span is None or state is None or result is None or control is None or _range(raw)!=span
                or _scope(raw)!=state or _safe_roi(raw.get('resultROI'))!=result or _safe_roi(raw.get('control'))!=control
                or max(abs(a-b) for a,b in zip(state[4],result))>.015):
            return None
        op,_,_,_=_FAMILIES[state[0]]
        if row.get('op')!=op or row.get('value')!=state[7]:return None
        if max(_overlap(state[3],result),_overlap(state[3],state[4]))>.60:return None
        out.append((source,span,state,result,control))
    a,b=out
    sa,sb=a[2],b[2]
    if sa[:3]!=sb[:3]:return None
    _,expected,link,_=_FAMILIES[sa[0]]
    if (a[0][:2]!=b[0][:2] or a[0][3]>b[0][2] or a[1][1]>b[1][0]+1e-8
            or sa[6]!=sb[5] or {sa[7],sb[7]}!=set(expected) or rows[1].get('linkage')!=link
            or sa[0] in ('native-live-numeric','native-live-text','native-text-metrics') and (sa[7],sb[7])!=expected
            or max(abs(x-y) for x,y in zip(sa[3],sb[3]))>.02
            or max(abs(x-y) for x,y in zip(sa[4],sb[4]))>.06):
        return None
    return tuple(out)


def _overlap(a,b):
    l,t,r,d=_bbox_px(a,(1,1));x,y,u,v=_bbox_px(b,(1,1))
    joint=max(0.,min(r,u)-max(l,x))*max(0.,min(d,v)-max(t,y))
    return joint/min(a[2]*a[3],b[2]*b[3])


def _first(row,clip):
    normalized=dict(row,controlROI=row.get('control'))
    return normalized,SimpleNamespace(row=dict(clip.row,controlROI=clip.row.get('control')),get=clip.get)


def _legible_native_region(image,roi):
    l,t,r,b=tuple(round(x) for x in _bbox_px(roi,image.size))
    if r-l<8 or b-t<6:return False
    snippet=image.crop((l,t,r,b)).convert('L')
    hist=snippet.histogram()
    floor=max(5,(r-l)*(b-t)//85)
    active=[k for k,v in enumerate(hist) if v>=floor]
    # A differently antialiased native label still has real contrasting strokes.
    if active and active[-1]-active[0]>=30:return True
    return sum(hist[:112])>=floor and sum(hist[162:])>=floor


def _counter_pair(row,clip):
    s=row.get('surface') or {}
    raw=getattr(clip,'row',{}).get('surface') or {}
    if s.get('kind')!='native-text-metrics' or s!=raw or s.get('proofKind')!='native-word-and-character-glyphs':
        return None
    counts,raw_result,raw_label=(s.get(k) for k in ('metricValues','metricROIs','metricLabelROIs'))
    if not all(isinstance(x,dict) and set(x)=={'words','characters'} for x in (counts,raw_result,raw_label)):
        return None
    value=counts['characters'];value_roi=_safe_roi(raw_result['characters']);label_roi=_safe_roi(raw_label['characters'])
    if (not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,3}',value) or not value_roi or not label_roi or
            _safe_roi(raw_result['words'])!=_safe_roi(row['resultROI']) or
            _overlap(value_roi,label_roi)>.03 or _overlap(_safe_roi(raw_result['words']),value_roi)>.03):
        return None
    return value,value_roi,label_roi


def select(rows,clips):
    basis=_basis(rows,clips)
    if not basis:return None
    fr,fc=_first(rows[0],clips[0])
    op=workflow.select(fr,fc)
    if not op:return None
    try:
        first,f0=clips[0].get(0)
        prior,f1=clips[1].get(0)
        end,f2=clips[1].get(1)
        if ((f0,f1,f2)!=(basis[0][0][2],*basis[1][0][2:]) or not first.size==prior.size==end.size
                or not _meaningful_delta(prior,end,_bbox_px(basis[1][3],end.size))):
            return None
        labels=tuple(x[2][3] for x in basis)
        results=tuple(x[3] for x in basis)
        extras=tuple(_counter_pair(row,clip) for row,clip in zip(rows,clips))
        joined=tuple(_union_roi(_union_roi(x[3],x[2][4]),x[2][3]) for x in basis)
        if all(extras):
            earlier,_=clips[0].get(1)
            if (extras[0][0]!=extras[1][0] and
                    all(_legible_native_region(v,q) for v,e in zip((earlier,end),extras) for q in e[1:])):
                joined=tuple(_union_roi(_union_roi(primary,e[1]),e[2]) for primary,e in zip(joined,extras))
            else:extras=()
        else:extras=()
        joints=joined
        if not (_legible_native_region(first,labels[0]) and _legible_native_region(prior,labels[1])
                and _legible_native_region(end,labels[1]) and _legible_native_region(end,results[1])):
            return None
        placement=workflow._placement(end.size,results[1],joints[1])
        if not placement:return None
        return dict(kind=KIND,basis=basis,opening=op,referenceSize=end.size,
                    labelROIs=labels,resultROIs=results,jointROIs=joints,secondary=extras,placement=placement,
                    endingMatte=workflow._palette(end,joints[1]),holdSec=HOLD_SEC)
    except (ArithmeticError,TypeError,ValueError,OSError,KeyError):
        return None


def opening(clips,rows,plan,u):
    basis=_basis(rows,clips)
    if not basis or not isinstance(plan,dict) or plan.get('kind')!=KIND or plan.get('basis')!=basis:
        raise ValueError('unbound native readout opening')
    row,clip=_first(rows[0],clips[0])
    image,mapping=workflow.opening(clip,row,plan['opening'],u)
    return image,dict(mapping,kind=OPENING)


def ending(clips,rows,plan,u,product=''):
    basis=_basis(rows,clips)
    if not basis or not isinstance(plan,dict) or plan.get('kind')!=KIND or plan.get('basis')!=basis:
        raise ValueError('unbound native readout ending')
    image,fr=clips[1].get(1)
    source,_,state,result,_=basis[1]
    if fr!=source[3] or image.size!=plan.get('referenceSize'):
        raise ValueError('native readout terminal frame changed')
    label=state[3]
    joined=_union_roi(_union_roi(result,state[4]),label)
    secondary=plan.get('secondary') or ()
    if secondary:
        if secondary[1]!=_counter_pair(rows[1],clips[1]):raise ValueError('secondary native statistic changed')
        joined=_union_roi(_union_roi(joined,secondary[1][1]),secondary[1][2])
    if joined!=plan['jointROIs'][1]:raise ValueError('native readout final joint geometry changed')
    placement=workflow._placement(image.size,result,joined)
    if not placement or placement!=plan.get('placement'):
        raise ValueError('native readout crop changed')
    crop,rect=placement
    value_layer=_record(image,1,rows[1],fr,crop,rect,1.,result=result)
    label_layer=_record(image,1,rows[1],fr,crop,rect,1.,result=label)
    joint_layer=_record(image,1,rows[1],fr,crop,rect,1.,result=joined)
    if not all(x['resultROI'] for x in (value_layer,label_layer,joint_layer)):
        raise ValueError('native readout label or value left the image')
    second_layers={}
    if secondary:
        for index,key in ((1,'secondaryValueLayer'),(2,'secondaryLabelLayer')):
            exact=secondary[1][index];layer=_record(image,1,rows[1],fr,crop,rect,1.,result=exact)
            if not layer.get('resultROI'):raise ValueError('secondary native statistic left the image')
            second_layers[key]=layer
    base=workflow._ground(plan['endingMatte']).copy()
    x,y,w,h=rect
    base.paste(_view(image,crop,rect),(x,y))
    title=workflow._title(product)
    if title:
        tone=tuple(round(191+.17*v) for v in plan['endingMatte'][2])
        ImageDraw.Draw(base).text((x+w//2,y+h+29),title,font=_font(26),fill=tone,anchor='mt')
    return base,dict(kind=ENDING,qualifiedForDecode=True,sourceRole='original-terminal-readout',
                    sourceFrame=fr,sourceResultROI=list(result),holdSec=HOLD_SEC,layers=[value_layer],
                    labelLayer=label_layer,identityLayer=label_layer,jointLayer=joint_layer,**second_layers)
