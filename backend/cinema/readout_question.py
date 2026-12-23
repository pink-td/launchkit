"""A grounded two-second question built only on the original native workspace."""
from __future__ import annotations

import math

from PIL import ImageDraw

from backend.cinema import complete_workflow_lens as workflow
from backend.cinema.comparison_lens import _bbox_px, _crop, _map, _record, _union_roi, _view
from backend.cinema.default_native_hook import _binding, _safe_roi
from backend.cinema.launch_art import _font

KIND='native-readout-original-opening'
MODE='native-readout-context-question-v1'
QUESTION=('Change one input.', 'What happens to the result?')
HOLD_SEC=2.0


def _control(row):
    raw=_safe_roi(row.get('control'))
    other=_safe_roi(row.get('controlROI'))
    return raw or other if not(raw and other and raw!=other) else None


def _label(row):
    ctx=row.get('nativeResultContext')
    state=row.get('surface')
    if (not isinstance(ctx,dict) or ctx.get('kind')!='native-readonly-result-label'
            or ctx.get('visibleInResultFrame') is not True or not isinstance(state,dict)
            or not isinstance(ctx.get('label'),str) or not ctx['label'].strip()
            or ctx['label']!=state.get('resultLabel' if state.get('kind') in ('native-live-text','native-text-metrics') else 'label')):
        return None
    region=_safe_roi(ctx.get('roi'))
    return region if region is not None and region==_safe_roi(state.get('labelROI')) else None


def _baseline(row,source_index):
    ctx=row.get('nativeBeforeValueContext')
    if (not isinstance(ctx,dict) or ctx.get('kind')!='native-readonly-before-label-value'
            or ctx.get('visibleInBeforeFrame') is not True or ctx.get('sourceFrame')!=source_index):
        return None
    return _safe_roi(ctx.get('roi'))


def _bound(clip,row,label_roi):
    source=_binding(row)
    origin=getattr(clip,'row',None)
    if not source or _binding(origin)!=source:return None
    control=_control(row)
    if not control or not label_roi or _label(row)!=label_roi or _label(origin)!=label_roi or _control(origin)!=control:
        return None
    label_text=row['nativeResultContext']['label']
    if origin['nativeResultContext']['label']!=label_text:return None
    baseline=_baseline(row,source[2])
    if baseline!=_baseline(origin,source[2]):baseline=None
    return source,control,label_roi,baseline


def _detail(image, roi, threshold):
    l,t,r,b=(round(v) for v in _bbox_px(roi,image.size))
    if r-l<7 or b-t<5:return False
    thumb=image.crop((l,t,r,b)).convert('L')
    thumb.thumbnail((144,70))
    data=list(thumb.getdata())
    w,h=thumb.size
    return sum(max(abs(data[i]-data[i+1]),abs(data[i]-data[i+w]))>=threshold
               for y in range(h-1) for i in range(y*w,(y+1)*w-1))>=max(5,(w*h)//300)


def _stage(size):
    sw,sh=size
    factor=min(1780/sw,900/sh)
    w,h=round(sw*factor),round(sh*factor)
    return ((1920-w)//2,24+(900-h)//2,w,h)


def _solve(size,rect,joint):
    sw,sh=size
    bounds=_bbox_px(joint,size)
    l,t,r,b=bounds
    # Keep some breathing room for the true chart/panel surrounding the
    # question, rather than using a tight collage of proof rectangles.
    aim=max(sw*.65,(r-l)*1.25,(b-t)*rect[2]/rect[3]*1.24)
    if aim>sw*.90:return None
    crop=_crop(size,rect[2]/rect[3],((l+r)*.5,(t+b)*.5),aim,bounds)
    return crop if _map(bounds,crop,rect) else None


def _camera(size,rect,joint,late,u):
    if u<=.30:return (0.,0.,float(size[0]),float(size[1]))
    e=(u-.30)/.70
    e=e*e*(3.-2.*e)
    before=(0.,0.,float(size[0]),float(size[1]))
    result=tuple(a+(b-a)*e for a,b in zip(before,late))
    return result if _map(_bbox_px(joint,size),result,rect) else before


def _arrangement(image, control, label, baseline, label_text):
    rect=_stage(image.size)
    focus=_union_roi(control,label)
    if baseline:focus=_union_roi(focus,baseline)
    late=_solve(image.size,rect,focus)
    if late is None:return None
    def legible(c,pair):
        xy=[_map(_bbox_px(r,image.size),c,rect) for r in (control,label)]
        return all(x and x[2]>=w and x[3]>=h for x,(w,h) in zip(xy,pair))
    full=(0.,0.,float(image.width),float(image.height))
    # A five-character native label needs less absolute width than a long caption.
    # Keep the full late readability threshold and the actual decoded ROI height.
    early_label_width=min(46,max(32,7.7*len(label_text)))
    if not legible(full,((28,14),(early_label_width,14))) or not legible(late,((32,14),(58,18))):
        return None
    for frame in (full,late):
        sr,dr=workflow._context(image,frame,rect,control)
        if not sr or not dr:return None
    return rect,focus,late


def select(clip,row,labelROI):
    """Ground this short treatment or return None so Director keeps its wide shot."""
    label=_safe_roi(labelROI)
    bound=_bound(clip,row,label)
    if not bound:return None
    source,control,label,baseline=bound
    try:
        image,fr=clip.get(0)
        if fr!=source[2] or not (_detail(image,control,10) and _detail(image,label,13)):
            return None
        if baseline and not _detail(image,baseline,13):baseline=None
        layout=_arrangement(image,control,label,baseline,row["nativeResultContext"]["label"])
        if layout is None and baseline:
            baseline=None
            layout=_arrangement(image,control,label,None,row["nativeResultContext"]["label"])
        if layout is None:return None
        return dict(kind=KIND,mode=MODE,binding=source,controlROI=control,labelROI=label,
                    beforeValueROI=baseline,size=image.size,layout=layout,
                    palette=workflow._palette(image,control),holdSec=HOLD_SEC)
    except (ArithmeticError,TypeError,ValueError,OSError,KeyError):return None


def opening(clip,row,plan,u,*,placement=None):
    """0-.6 s wide, then a true-camera 1.4 s move; native pixels remain opaque."""
    if not isinstance(plan,dict) or plan.get('kind')!=KIND or plan.get('mode')!=MODE or placement not in (None,'center'):
        raise ValueError('unbound native opening question')
    label=plan.get('labelROI')
    bound=_bound(clip,row,label)
    if not bound or bound[:3]!=(plan.get('binding'),plan.get('controlROI'),label):
        raise ValueError('native opening question changed its source')
    image,fr=clip.get(0)
    if fr!=bound[0][2] or image.size!=plan.get('size') or not isinstance(u,(int,float)) or not math.isfinite(u):
        raise ValueError('wrong raw before frame for native question')
    baseline=plan.get('beforeValueROI')
    if baseline and baseline!=bound[3]:
        raise ValueError('before value was not bound to this original native frame')
    rect,focus,late=plan['layout']
    if rect!=_stage(image.size) or focus!=_union_roi(_union_roi(bound[1],label),baseline) or late!=_solve(image.size,rect,focus):
        raise ValueError('native opening crop was altered')
    progress=max(0.,min(1.,float(u)))
    cp=_camera(image.size,rect,focus,late,progress)
    native=_record(image,0,row,fr,cp,rect,1.,control=bound[1])
    ctrl=_record(image,0,row,fr,cp,rect,1.,control=bound[1])
    name=_record(image,0,row,fr,cp,rect,1.,result=label)
    val=_record(image,0,row,fr,cp,rect,1.,result=baseline) if baseline else None
    if not ctrl['controlROI'] or not name['resultROI'] or (val and not val['resultROI']):
        raise ValueError('native opening question lost a grounded region')
    sr,dr=workflow._context(image,cp,rect,bound[1])
    if not sr or not dr:
        raise ValueError('original native opening lacks visible context')
    native.update(sourceNativeContextROI=sr,nativeContextROI=dr)

    base=workflow._opening_ground(plan['palette']).copy()
    x,y,w,h=rect
    base.paste(_view(image,cp,rect),(x,y))
    # The question lives exclusively in the reserved matte. It is language,
    # not a reconstructed output label or a surrogate result.
    y0=y+h+22
    caption_rect=[0,y0-4,1920,84]
    if caption_rect[1]<y+h or caption_rect[1]+caption_rect[3]>1080:
        raise ValueError('opening question has no room outside source')
    ink=tuple(round(193+.17*v) for v in plan['palette'][2])
    draw=ImageDraw.Draw(base)
    for i,line in enumerate(QUESTION):
        draw.text((960,y0+i*31),line,anchor='mt',font=_font(24 if i==0 else 28),fill=ink)
    return base,dict(kind=KIND,mode=MODE,qualifiedForDecode=False,sourceRole='original-pre-action',
                     sourceFrame=fr,layers=[native],controlLayer=ctrl,labelLayer=name,baselineValueLayer=val,
                     sourceNativeContextROI=sr,nativeContextROI=dr,captionRect=caption_rect,holdSec=HOLD_SEC)
