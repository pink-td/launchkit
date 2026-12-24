"""Source-only comparison and opening lenses for real browser-film results.

Compositing never re-creates a control, value or interface. The two result
lenses preserve separate decoded source frame identity and geometric maps.
"""
from __future__ import annotations

import math
import re
from PIL import Image, ImageDraw, ImageFont, ImageStat

W, H = 1920, 1080
NATIVE = {'', 'native_capture', 'automatic_native_capture'}


def _clamp(x, lo, hi):
    return min(hi, max(lo, x))


def _ease(x):
    x = _clamp(x, 0.0, 1.0)
    return x*x*(3-2*x)


def _blend(a, b, w):
    return a+(b-a)*w


def _text(v):
    return " ".join(str(v or "").casefold().split())[:180]


def _roi(v):
    if not isinstance(v, (list, tuple)) or len(v)!=4 or any(
        type(n) not in (int,float) or not math.isfinite(n) for n in v
    ):
        return None
    x,y,w,h = v
    if min(w,h) <= 0 or x-w/2 < -.003 or y-h/2 < -.003 or x+w/2 > 1.003 or y+h/2 > 1.003:
        return None
    return float(x),float(y),float(w),float(h)


def _ltrb(r):
    x,y,w,h=r
    return x-w/2,y-h/2,x+w/2,y+h/2


def _association(a,b,minimum):
    l,t,r,k=_ltrb(a);al,at,ar,ab=_ltrb(b)
    shared=max(0,min(r,ar)-max(l,al))*max(0,min(k,ab)-max(t,at))
    denominator=min(a[2]*a[3], b[2]*b[3])
    return shared/denominator>=minimum and abs(a[0]-b[0])<=max(.045,.24*min(a[2],b[2])) and abs(a[1]-b[1])<=max(.045,.24*min(a[3],b[3]))



_GENERIC = re.compile(r"^(?:input|output|result|value|text|number|amount|quantity|select|selection|option|choose|apply|edit|update|calculate|calculate result|preview|change|control|字段|输入|输出|数值|选择|控件|应用|计算|结果)$",re.I)


def _clean_context(v,maxlen=38):
    if not isinstance(v,str):return ''
    x=" ".join(v.split()).strip(" :·")
    if not 1<=len(x)<=maxlen or x.casefold().startswith(("sample:","http://","https://")):
        return ''
    if re.search(r'[\x00-\x1f@<>]|(?:secret|password|api.?key|token)\s*[:=]',x,re.I):return ''
    return x


def specific_label(v):
    s=_clean_context(v)
    return '' if _GENERIC.fullmatch(s) else s


def _contexts(row):
    observed=row.get('selectionContext') or {}
    choices=[]
    action=row.get("actions") or []
    for a in action:
        if not isinstance(a,dict):continue
        val=_clean_context(a.get('probe'))
        mode=a.get('op');name=_clean_context(a.get('label'))
        if mode in ('select','choose') and val:
            # Select indices and machine identifiers are not display labels.
            trusted=(observed if isinstance(observed,dict) and observed.get('value')==a.get('probe') and observed.get('basis')=='recorded visible option' else {})
            label=_clean_context(trusted.get('optionLabel'))
            if not label and mode=='choose' and a.get('label')==a.get('probe'):
                label=_clean_context(a.get('label'))
            if label and not re.fullmatch(r'[-+.\d]+',label):
                choices.append(dict(kind='select',head='Selection',value=label,source="same-session visible option selected",tag="Selected"))
        elif mode in ('fill','adjust','toggle') and val not in ('','ArrowLeft','ArrowRight','Enter'):
            color=val if re.fullmatch(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?',val) else ''
            choices.append(dict(kind='color' if color else mode,head='Input color' if color else specific_label(name) or 'Input',
                                value=val,color=color,source="value sent to recorded native control",tag="Input"))
    if choices:return choices
    val=_clean_context(row.get('value'));l=specific_label(row.get('label'))
    if val and not action:
        color=val if re.fullmatch(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?',val) else ''
        return [dict(kind='color' if color else 'fill',head='Input color' if color else l or 'Input',
                     value=val,color=color,source="recorded native input value",tag="Input")]
    return []


def context_pair(rows):
    """Choose the corresponding parameter that really changed, never infer a unit."""
    if len(rows)!=2:return []
    a,b=map(_contexts,rows)
    pairs=[]
    for x in a:
        for y in b:
            if x['kind']==y['kind'] and _text(x['head'])==_text(y['head']) and _text(x['value'])!=_text(y['value']):
                pairs.append((x,y))
    if pairs:
        score=lambda p:({'color':5,'select':4,'fill':2,'toggle':1,'adjust':1}.get(p[0]['kind'],0),bool(specific_label(p[0]['head'])))
        return list(max(pairs,key=score))
    return []


def selection_history(rows):
    picks=[]
    for i,r in enumerate(rows):
        for x in _contexts(r):
            if x['kind']=='select' and x['value'] not in [p['value'] for p in picks]:
                picks.append(dict(row=i,value=x['value'],source=x['source']))
    return picks[:3]


def _unit_context(row,result):
    ctx=row.get("nativeResultContext") or {}
    if not isinstance(ctx,dict) or ctx.get("kind") not in ("native-unit-label","native-readonly-result-label") or ctx.get("visibleInResultFrame") is not True:
        return None
    context=_roi(ctx.get("roi"))
    if context is None:return None
    # A nearby native label can share the lens, but not at the expense of
    # legible result digits. Never create a glyph or extrapolate its unit.
    if abs(context[0]-result[0])>.26 or abs(context[1]-result[1])>max(.10,(context[3]+result[3])*.75):
        return None
    return context


def _union_roi(a,b):
    if not b:return a
    x,y,r,t=_ltrb(a);u,v,s,w=_ltrb(b)
    l,bottom,h,top=min(x,u),min(y,v),max(r,s),max(t,w)
    return ((l+h)*.5,(bottom+top)*.5,h-l,top-bottom)


def _action(row):
    stream=row.get('actions') or []
    if not isinstance(stream,list) or any(not isinstance(a,dict) for a in stream):
        return None
    if stream:
        last=stream[-1]
        op,label=last.get('op'),_text(last.get('label'))
        # Ordered, real preparatory input(s) belong to the same control.
        probes=tuple((a.get('op'),_text(a.get('label')),_text(a.get('probe'))) for a in stream if a.get('probe') and not (a.get('setupOnly') and a.get('op') in ('choose','select')) and not (a.get('op')=='enter' and a.get('probe')=='Enter'))
        keys=tuple((item[0],item[1]) for item in probes)
    else:
        op,label=row.get('op'),_text(row.get('label'))
        probes=(("lead",label,_text(row.get('value'))),) if row.get('value') else ()
        keys=tuple((item[0],item[1]) for item in probes)
    return op,label,keys,tuple(item[2] for item in probes)


def _claimed(row):
    s=row.get('surface') or {}
    if isinstance(s,dict) and s.get('afterSig'):
        return (_text(s.get('kind')),_text(s.get('key')),_text(s.get('afterSig')))
    value=_text(row.get('after') or row.get('visibleResult'))
    if value:
        return ('result',_text(row.get('resultKind')),value)
    return None


def select(rows):
    """Select only comparable different inputs and real outcomes from one capture."""
    if not isinstance(rows,(list,tuple)) or len(rows)!=2 or any(not isinstance(r,dict) for r in rows):
        return None
    a,b=rows
    sha=a.get("hash")
    if (not isinstance(sha,str) or not re.fullmatch("[a-f0-9]{64}",sha)
        or not isinstance(a.get("file"),str) or not a["file"].endswith(".clip")
        or b.get("file")!=a["file"] or b.get("hash")!=sha):
        return None
    if any(r.get("mediaSource","") not in NATIVE or r.get("proved") is not True for r in rows):
        return None
    starts=[r.get("sourceFrames") for r in rows]
    if all(isinstance(s,(tuple,list)) and len(s)==2 and all(type(i) is int for i in s) for s in starts):
        if not 0<=starts[0][0]<starts[0][1]<=starts[1][0]<starts[1][1]:
            return None
    left,right=(r.get("surface") or {} for r in rows)
    if (left.get("kind")=="native-table-import" and right.get("kind")=="native-table-sort" and
        (a.get("op"),b.get("op"))==("table_import_step","table_sort_step") and
        b.get("linkage")=="same_imported_original_rows_reordered_in_the_same_native_table"):
        example=left.get("sourceExample") or {}; bounds=tuple(_roi(r.get("resultROI")) for r in rows)
        if (not all(bounds) or not _association(*bounds,.76) or not all(starts) or
            left.get("key")!=right.get("key") or left.get("buttonKey")!=right.get("buttonKey") or
            not example.get("bindingSha256") or example["bindingSha256"]!=right.get("committedExampleBinding") or
            example.get("rows")!=right.get("beforeRows") or right.get("sameOriginalRows") is not True):
            return None
        return dict(kind="native-imported-table-order",rows=[0,1],sourceSha256=sha,sourceFile=a["file"],
                    nativeResultROIs=[list(v) for v in bounds],sourceExampleBinding=example["bindingSha256"],
                    settingsAreNotOutputUnits=True)
    a_action,b_action=map(_action,rows)
    if (not a_action or not b_action or a_action[0] not in ("fill","select","choose","click","enter","adjust","toggle","numeric_panel","filter_step")
        or not a_action[1] or a_action[:3]!=b_action[:3]
        or not a_action[3] or not b_action[3] or a_action[3]==b_action[3]):
        return None
    calculated=a_action[0]=="numeric_panel"
    if calculated:
        left,right=(r.get("surface") or {} for r in rows)
        keys=("kind","calculatorKey","slot","label")
        if (left.get("kind")!="native-numeric-panel" or not left.get("calculatorKey") or
                any(left.get(k)!=right.get(k) for k in keys) or
                any(s.get("syntheticInputs") is not True for s in (left,right)) or
                tuple(q[0] for q in a_action[2][:-1]) not in (("fill","fill"),("fill","fill","fill"),("fill","fill","fill","fill")) or
                {a_action[3][-1],b_action[3][-1]}!={"numeric:a","numeric:b"} or
                sum(x!=y for x,y in zip(a_action[3][:-1],b_action[3][:-1]))!=1):
            return None
    filtered=a_action[0]=='filter_step'
    if filtered:
        first,second=(r.get('surface') or {} for r in rows)
        if (first.get('kind')!='native-collection-filter' or
            any(not first.get(k) or first[k]!=second.get(k) for k in ('kind','key','collectionKey','fieldKey','baselineSig')) or
            first.get('probe')!='filter:first' or second.get('probe')!='filter:contrast' or
            first.get('afterSig')!=second.get('beforeSig') or
            any(not isinstance(x.get('retainedRowROIs'),list) or len(x['retainedRowROIs'])!=2 or
                not all(_roi(v) for v in x['retainedRowROIs']) for x in (first,second))):
            return None
    outcomes=tuple(map(_claimed,rows))
    if not all(outcomes) or outcomes[0][:2]!=outcomes[1][:2] or outcomes[0][-1]==outcomes[1][-1]:
        return None
    outputs=tuple(_roi(r.get("resultROI")) for r in rows)
    controls=tuple(_roi(r.get("control")) for r in rows)
    if not all(outputs+controls) or not _association(*outputs,.40) or not _association(*controls,.50):
        return None
    return {"kind":"native-filtered-collection" if filtered else "native-different-inputs", "rows":[0,1], "sourceSha256":sha,
            "sourceFile":a["file"],"control":{"op":a_action[0],"label":a_action[1]},
            "nativeResultROIs":[list(r) for r in outputs],
            "recordedSettingContext":context_pair(rows),"selectionHistory":selection_history(rows),
            "settingsAreNotOutputUnits":True,**({"syntheticCalculationExamples":True} if calculated else {})}


def _bbox_px(roi, size):
    if roi is None:
        return None
    w,h=size;l,t,r,b=_ltrb(roi)
    return _clamp(l*w,0,w),_clamp(t*h,0,h),_clamp(r*w,0,w),_clamp(b*h,0,h)


def _crop(size, aspect, center, width, must=None):
    sw,sh=size
    cap=min(sw,sh*aspect)
    required=max(must[2]-must[0],(must[3]-must[1])*aspect) if must else 0
    bw=_clamp(max(width,required),1,cap)
    bh=bw/aspect
    x=_clamp(center[0]-bw/2,0,sw-bw)
    y=_clamp(center[1]-bh/2,0,sh-bh)
    if must and required<=cap+.00001:
        # Shift rather than crop a required feature at a source edge.
        xl,xh=max(0,must[2]-bw),min(must[0],sw-bw)
        yl,yh=max(0,must[3]-bh),min(must[1],sh-bh)
        if xl<=xh:x=_clamp(x,xl,xh)
        if yl<=yh:y=_clamp(y,yl,yh)
    return max(0.,x),max(0.,y),min(float(sw),x+bw),min(float(sh),y+bh)


def _map(must, crop, rect):
    if not must:
        return None
    l,t,r,b=crop;dx,dy,dw,dh=rect
    x0,y0,x1,y1=must
    if x0<l-.5 or y0<t-.5 or x1>r+.5 or y1>b+.5:
        return None
    x=_clamp(dx+(x0-l)*dw/(r-l),dx,dx+dw)
    y=_clamp(dy+(y0-t)*dh/(b-t),dy,dy+dh)
    rr=_clamp(dx+(x1-l)*dw/(r-l),dx,dx+dw)
    bb=_clamp(dy+(y1-t)*dh/(b-t),dy,dy+dh)
    return [x,y,rr-x,bb-y]


def _record(im, i, row, fr, crop, rect, opacity, result=None, control=None):
    return dict(row=i, sourceFrame=fr, sourceSize=list(im.size), sourceFile=row.get('file'),
                sourceSha256=row.get('hash'), sourceCrop=list(crop), targetRect=list(rect),
                sourceResultROI=list(result) if result else None,
                resultROI=_map(_bbox_px(result,im.size),crop,rect), opacity=opacity,
                sourceControlROI=list(control) if control else None,
                controlROI=_map(_bbox_px(control,im.size),crop,rect))


def _view(im, crop, rect):
    return im.convert("RGB").transform((rect[2],rect[3]),Image.Transform.EXTENT,crop,resample=Image.Resampling.BICUBIC)


def opening_frame(clip,row,u,product,colors):
    """Start on the genuine first frame, showing the control and its context."""
    im,fr=clip.get(0)
    sw,sh=im.size
    ctrl=_roi(row.get('control'))
    result=_roi(row.get('resultROI'))
    cx,cy=(ctrl or result or (.50,.50))[:2]
    if result and ctrl:
        cx=_blend(cx,result[0],.29);cy=_blend(cy,result[1],.29)
    z=_ease(u)
    x=_blend(sw*.50,sw*cx,.54+.25*z)
    y=_blend(sh*.48,sh*cy,.47+.26*z)
    aim=_bbox_px(ctrl,im.size)
    crop=_crop(im.size,W/H,(x,y),sw*(.985-.135*z),aim)
    rect=(0,0,W,H)
    frame=_view(im,crop,rect)
    return frame,dict(kind="opening-native-before-action", qualifiedForDecode=False,
                      layers=[_record(im,0,row,fr,crop,rect,1,control=ctrl)])


def _box(im, r, width,max_height=888):
    """The more expansive the real result, the shorter its result close-up."""
    sw,sh=im.size
    rw=max(1,r[2]*sw);rh=max(1,r[3]*sh)
    preferred=width/max_height
    # Ensure both source-frame boundaries and this outcome can fit at 1:1 aspect.
    lower=rw/sh
    upper=sw/rh
    aspect=_clamp(preferred,max(.77,lower),max(max(.77,lower),upper))
    height=min(max_height,max(1,int(round(width/aspect))))
    fitted=min(width,max(1,int(round(height*aspect))))
    return fitted,height


def _color_pair(images,colors):
    def pixel_band(im):
        w,h=im.size
        bg=ImageStat.Stat(im.convert('RGB').crop((max(0,w//12),0,max(1,w*11//12),max(1,h//14)))).median
        return tuple(int(v) for v in bg)
    a,b=map(pixel_band,images)
    base=tuple(int(_clamp(15+.115*(a[i]+b[i]),15,70)) for i in range(3))
    accent=(222,234,211)
    if isinstance(colors,(tuple,list)) and len(colors)>=1 and isinstance(colors[0],(list,tuple)) and len(colors[0])==3:
        if all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=255 for x in colors[0]):
            accent=tuple(int(_blend(base[i],colors[0][i],.76)) for i in range(3))
    return base,accent


def _label(base,product,foreground):
    # Restrained signature only in the matte, never over either native pane.
    if not isinstance(product,str) or not product.strip():
        return
    try:
        d=ImageDraw.Draw(base);title=" ".join(product.split())[:58]
        font=ImageFont.load_default(size=31)
        if d.textlength(title,font=font)>680:return
        d.text((49,40),title,font=font,fill=foreground,anchor="lm")
    except (TypeError,UnicodeError,OSError):
        return



def _caption_font(size):
    try:
        from backend.cinema.reel_render import font
        return font(size,False)
    except (ImportError,OSError,TypeError):
        return ImageFont.load_default(size=size)


def _context_rail(visual,layer,context,accent):
    x,y,w,h=layer['targetRect'];yy=y+h+17
    if yy+36>H-17:return
    d=ImageDraw.Draw(visual)
    if not context:
        minimal="First recorded setting" if layer['row']==0 else "Second recorded setting"
        d.text((x+2,yy),minimal,font=_caption_font(24),fill=(174,183,180),anchor='lt')
        return
    label=context['tag']
    val=context['value']
    if context['kind']=='color':label="Input color"
    elif context['tag']=='Input' and specific_label(context['head']):label=context['head']
    tag_font,value_font=_caption_font(24),_caption_font(36)
    tag_width=d.textlength(label,font=tag_font)
    swatch=context.get('color')
    value_x=x+2+tag_width+20
    if value_x+d.textlength(val,font=value_font)+(46 if swatch else 0)>x+w-6:
        value_font=_caption_font(27)
    if value_x+d.textlength(val,font=value_font)+(46 if swatch else 0)>x+w-6:return
    d.text((x+2,yy+6),label,font=tag_font,fill=(173,185,180),anchor='lt')
    if swatch:
        if len(swatch)==4:swatch='#'+''.join(k*2 for k in swatch[1:])
        # Swatch is a label of the actual input and is outside original pixels.
        d.rounded_rectangle((value_x,yy+6,value_x+22,yy+28),radius=4,fill=swatch,outline=accent,width=1)
        value_x+=32
    d.text((value_x,yy),val,font=value_font,fill=(244,244,234),anchor='lt')



def _tone(hex_value):
    s=hex_value.lstrip('#')
    if len(s)==3:s=''.join(c*2 for c in s)
    return tuple(int(s[i:i+2],16) for i in (0,2,4))


def _band_ground(settings,ratio):
    # A light field afterimage, not a replacement chart or duplicated UI.
    a,b=map(lambda x:_tone(x['color']),settings)
    canvas=Image.new('RGB',(1,96))
    coords=[]
    for z in range(96):
        v=z/95.;t=_ease((v-.36)*3.3)
        c=tuple(_blend(x,y,t) for x,y in zip(a,b))
        strength=(.24+.16*abs(v-.50))*ratio
        coords.append(tuple(int(_blend(x,y,strength)) for x,y in zip((14,20,23),c)))
    canvas.putdata(coords)
    return canvas.resize((W,H),Image.Resampling.BICUBIC)


def _band_rail(visual,layer,setting):
    x,y,w,h=layer['targetRect'];x0=47;y0=y+max(46,round(h*.27))
    d=ImageDraw.Draw(visual);c=setting['color']
    if len(c)==4:c='#'+''.join(k*2 for k in c[1:])
    d.rectangle((x0,y0,x0+154,y0+14),fill=c)
    d.text((x0,y0+40),"Input color",font=_caption_font(23),fill=(182,201,191),anchor='lt')
    d.text((x0,y0+73),setting['value'],font=_caption_font(39),fill=(241,241,229),anchor='lt')
    d.line((x0,y+h-26,x-24,y+h-26),fill=(144,162,151),width=1)


def comparison_frame(clips,rows,plan,u,product,colors,*,matte=None):
    """Track matched source crops into a synchronized, visibly distinct native comparison.

    Only mapping.qualifiedForDecode frames expose both original result ROIs with
    no overlap, no transparency and no graphic overlays.
    """
    if not plan or plan.get("rows") != [0,1] or len(clips)!=2 or len(rows)!=2:
        raise ValueError("No certified pair of native results")
    rois=tuple(_roi(r.get('resultROI')) for r in rows)
    if not all(rois):
        raise ValueError("No certified pair of native result regions")
    raws=[c.get(1) for c in clips]
    images=[pair[0] for pair in raws]
    cw=920
    base,accent=_color_pair(images,colors)
    settings=context_pair(rows)
    if plan.get('syntheticCalculationExamples') is True:
        if len(settings)!=2:raise ValueError("Calculator comparison requires one visible changed example setting")
        settings=[dict(setting,tag='Example input') for setting in settings]
    if plan.get('kind')=='native-markdown-layouts':
        names={'markup:heading':'Heading + emphasis','markup:list':'Heading + list'}
        proofs=plan.get('layoutProbes')
        if not isinstance(proofs,list) or len(proofs)!=2 or not all(k in names for k in proofs):raise ValueError("Unverified document layout caption")
        settings=[dict(kind="markup",tag="Recorded",value=names[k],source="observed native parsed structure") for k in proofs]
    if plan.get('kind')=='native-imported-table-order':
        settings=[dict(kind='table-stage',tag='Original',value='As loaded'),
                  dict(kind='table-stage',tag='Result',value='Sorted')]
    filter_stack=plan.get("kind")=="native-filtered-collection"
    stacked=filter_stack or (plan.get("kind")=="native-imported-table-order" and max(r[2] for r in rois)>.62)
    bands=bool(settings and all(s['kind']=='color' and s.get('color') for s in settings))
    if matte and plan.get('kind')=='native-imported-table-order':
        from backend.cinema.native_state_matte import paint
        visual=paint(matte,(W,H),1.,.60+.40*u)
    else:visual=_band_ground(settings,.65+.35*_ease(u)) if bands else Image.new("RGB",(W,H),base)
    if u>=.22:
        _label(visual,product,(236,241,232))
    history=selection_history(rows)
    visible_history=[]
    if not bands and u>=.54 and history and not (settings and settings[0]['kind']=='select'):
        d=ImageDraw.Draw(visual);f=_caption_font(23)
        first=history[0]
        lead="Earlier selection: " if first['row']==0 else "Recorded selection: "
        text=lead+first['value']
        if d.textlength(text,font=f)<=720:
            d.text((W-45,40),text,font=f,fill=(181,194,185),anchor='rm')
            visible_history=[first]
    specs=[]
    split=_ease((u-.024)/.395)
    for i,(im,fr) in enumerate(raws):
        result=rois[i]
        unit=_roi(rows[i].get('control')) if filter_stack else _unit_context(rows[i],result)
        framing=_union_roi(result,unit)
        sw,sh=im.size;must=_bbox_px(framing,im.size)
        if stacked:
            aw=1770;pw,ph=_box(im,framing,aw,390)
            fixed=(75+(aw-pw)//2,(102 if i==0 else 572)+(390-ph)//2,pw,ph)
        elif bands:
            aw=1528;pw,ph=_box(im,framing,aw,394)
            fixed=(338+(aw-pw)//2,(106 if i==0 else 584)+(394-ph)//2,pw,ph)
        else:
            pw,ph=_box(im,framing,cw)
            fixed=(38+i*924+(cw-pw)//2,(H-ph)//2+16,pw,ph)
        if i==0:
            rect=tuple(int(round(_blend(a,b,split))) for a,b in zip((0,0,W,H),fixed))
            opacity=1.
        else:
            show=_ease((u-.37)/.148)
            if show<=0:continue
            if bands or stacked:
                dy=min(H-ph,int(round(fixed[1]+78*(1-show))))
                rect=(fixed[0],dy,pw,ph)
            else:
                dx=min(W-pw,int(round(fixed[0]+49*(1-show))))
                rect=(dx,fixed[1],pw,ph)
            opacity=show
        zoom=_ease((u-.25)/.47)
        # Frame the actual outcome, not a thumbnail of the entire interface. Large
        # charts/grids keep their native extent; one short value retains local context.
        settled=_clamp(max(framing[2]*3.25,framing[3]*2.7*(sh/sw)*rect[2]/rect[3]),.25,.73)
        lens_width=sw*(_blend(.93,settled,zoom) if i==0 else _blend(.86,settled,zoom))
        cx,cy=framing[:2]
        x=_blend(sw*.5,sw*cx,.63+.37*zoom)
        y=_blend(sh*.5,sh*cy,.63+.37*zoom)
        crop=_crop(im.size,rect[2]/rect[3],(x,y),lens_width,must)
        patch=_view(im,crop,rect)
        if opacity<1.:
            underneath=visual.crop((rect[0],rect[1],rect[0]+rect[2],rect[1]+rect[3]))
            patch=Image.blend(underneath,patch,opacity)
        visual.paste(patch,rect[:2])
        layer=_record(im,i,rows[i],fr,crop,rect,opacity,result=result,control=unit if filter_stack else None)
        if unit:
            visible_context=_map(_bbox_px(unit,im.size),crop,rect)
            if visible_context:
                layer.update(nativeUnitLabelROI=visible_context,sourceNativeUnitLabelROI=list(unit))
        specs.append(layer)
    clear=False
    if len(specs)==2 and all(s["resultROI"] and s["opacity"]==1 and (not filter_stack or s["controlROI"]) for s in specs):
        a,b=(s['targetRect'] for s in specs)
        clear=(a[1]+a[3]<=b[1]) if bands or stacked else (a[0]+a[2]<=b[0])
    if clear:
        # Subtle source framing accents; every annotated pixel remains off-image.
        d=ImageDraw.Draw(visual)
        for layer in specs:
            x,y,_,_=layer["targetRect"]
            d.line((x,y-7,x+52,y-7),fill=accent,width=2)
            if bands:_band_rail(visual,layer,settings[layer['row']])
            else:_context_rail(visual,layer,settings[layer['row']] if settings else None,accent)
    return visual,dict(kind="two-native-chromatic-bands" if bands else "two-native-results-compare",qualifiedForDecode=clear,layers=specs,
                       settingCaptions=settings if clear else [],earlierSelections=visible_history,
                       settingsAreNotOutputUnits=True)
