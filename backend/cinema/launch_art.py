"""Light and framing around untouched application pixels, never a rebuilt UI."""

import colorsys
import math
import random
import re
from PIL import Image, ImageDraw, ImageFont

W,H=1920,1080
SMALL=(240,135)


def _mix(a,b,t):
    return a+(b-a)*t


def _rgbmix(a,b,t):
    return tuple(int(_mix(x,y,t)+.5) for x,y in zip(a,b))


def _ease(x):
    x=min(1.,max(0.,x))
    return x*x*(3-2*x)


def _clamp(x,a,b):
    return min(b,max(a,x))


def _line(v,max_len):
    if not isinstance(v,str):return ''
    s=" ".join(v.split()).strip(" -*#")
    return s if 2<=len(s)<=max_len and not re.search(r'https?://|[@<>]|[\x00-\x1f]|(?:api[_ -]?key|token|password)\s*[:=]',s,re.I) else ''


def counter_journey(rows):
    # A portrait of one item counts only if both shots proved this exact object.
    # The observer, not the editor, supplies each native count and the association.
    if len(rows)!=2:return None
    a,b=rows;x,y=a.get('surface') or {},b.get('surface') or {}
    prev,nxt=y.get('before') or {},y.get('after') or {}
    name=_line(x.get('sampleName'),55)
    if not (name and y.get('sampleName')==name and x.get('sampleCode')==y.get('sampleCode') and
            x.get('sampleCode') and x.get('key') and x.get('key')==y.get('key') and
            x.get('kind')==y.get('kind')=='inventory' and
            x.get('afterSig') and x.get('afterSig')==y.get('beforeSig') and x.get('after')==prev and
            a.get('hash') and a.get('hash')==b.get('hash') and all(r.get('proved') and not r.get('mediaSource') for r in rows) and
            b.get('linkage')=='same_native_inventory_item_count_changed' and
            prev.get('present') is True and nxt.get('present') is True and
            type(prev.get('count')) is int and type(nxt.get('count')) is int and prev['count']!=nxt['count']):
        return None
    fields=(a.get('resultROI'),b.get('resultROI'),b.get('control'))
    if any(not isinstance(q,(list,tuple)) or len(q)!=4 or not all(type(t) in (int,float) and math.isfinite(t) for t in q) for q in fields):return None
    aa,bb,cc=fields
    if any(abs(aa[1]-q[1])>max(.02,aa[3]*.70) for q in (bb,cc)):return None
    x0=min(q[0]-q[2]/2 for q in fields);x1=max(q[0]+q[2]/2 for q in fields)
    y0=min(q[1]-q[3]/2 for q in fields);y1=max(q[1]+q[3]/2 for q in fields)
    if not (.02<=x0<x1<=.98 and .02<=y0<y1<=.98 and .10<=x1-x0<=.67 and .01<=y1-y0<=.18):return None
    return dict(object=name,copy="What's actually in stock?",endingWord="Count updated",
                beforeCount=prev['count'],afterCount=nxt['count'],variant="native-inventory-counter",
                identityROI=[(x0+x1)/2,(y0+y1)/2,x1-x0,y1-y0],
                basis="two native same-session states of one independently reopened inventory item")


def object_journey(rows):
    if counter:=counter_journey(rows):return counter
    if len(rows)<2 or rows[-1].get('linkage')!='newly_created_named_objects_own_native_control':return None
    target=' '.join(str(x.get('label','')) for x in rows[-1].get('actions',[]))
    for a in rows[0].get('actions',[]):
        name=_line(a.get('probe'),55)
        if a.get('op')!='fill' or not name or not re.search(r'(?<![\w-])'+re.escape(name)+r'(?![\w-])',target,re.I):continue
        result=rows[-1].get('after','')
        closed=bool(re.fullmatch(r"(?:complete|completed|done|已完成|完成)[.!。]?",result.strip(),re.I))
        recovery=not closed and bool(re.search(r"\b(?:find|filter|search|retrieve)\b|筛选|找回",target,re.I))
        premise=("What still needs doing?" if closed else "Can you find it again?" if recovery else
                 "Make room for the next item.")
        return dict(object=name,copy=premise,endingWord="Marked complete" if closed else "",
                    identityROI=named_identity_roi(rows),basis="verified creation and the same object's own native control")
    return None


def named_identity_roi(rows):
    # Proof has already associated the action with the newly created object.
    # Here we independently retain both its original row and the later status
    # when geometry confirms they still occupy the same on-screen line.
    a,b=rows[0],rows[-1]
    if a.get("resultKind")!="list" or not a.get("hash") or a.get("hash")!=b.get("hash") or not all(q.get("proved") for q in (a,b)):
        return None
    if a.get("mediaSource") or b.get("mediaSource"):return None
    boxes=[a.get("resultROI"),b.get("resultROI"),b.get("control")]
    if any(not isinstance(q,(list,tuple)) or len(q)!=4 or not all(isinstance(x,(int,float)) and math.isfinite(x) for x in q) for q in boxes):return None
    row,status,control=boxes
    if (not .18<=row[2]<=.80 or not .014<=row[3]<=.20 or
        any(abs(q[1]-row[1])>min(.072,row[3]*.62) or abs(q[0]-row[0])+q[2]/2>row[2]/2+.035 for q in (status,control))):
        return None
    x=min(q[0]-q[2]/2 for q in boxes);y=min(q[1]-q[3]/2 for q in boxes)
    r=max(q[0]+q[2]/2 for q in boxes);d=max(q[1]+q[3]/2 for q in boxes)
    if not (.01<=x<r<=.99 and .01<=y<d<=.99 and r-x<=.85):return None
    return [(x+r)/2,(y+d)/2,r-x,d-y]


def object_closing(art,clip,row,u):
    from backend.cinema.comparison_lens import _crop,_record,_view
    im,fr=clip.get(1);sw,sh=im.size;roi=row["resultROI"];j=art["journey"]
    identity=j.get("identityROI")
    x,y,w,h=identity or roi
    sourcebox=((x-w/2)*sw,(y-h/2)*sh,(x+w/2)*sw,(y+h/2)*sh)
    z=_ease(u);rect=(104,156,1712,682) if identity else (104,144,1712,728)
    center=(sw*_mix(.51,x,.95 if identity else .80+.08*z),sh*_mix(.53,y,.90 if identity else .77+.12*z))
    counter=j.get('variant')=='native-inventory-counter'
    if counter:
        rect=(107,271,1706,451)
        width=sw*max(w*1.27,.46-.028*z);center=(sw*x,sh*y)
    else:
        width=sw*max(w*1.11,.68-.045*z) if identity else sw*(.85-.16*z)
    extent=_crop(im.size,rect[2]/rect[3],center,width,sourcebox)
    base,tone=_surface(art,len(art['palettes'])-1,1)
    base.paste(_view(im,extent,rect),(rect[0],rect[1]))
    d=ImageDraw.Draw(base);j=art['journey'];ink=(240,239,230)
    d.text((104,85),art.get('brand',''),font=_font(30),fill=ink,anchor='lm')
    d.line((104,912,196,912),fill=_rgbmix(tone,(236,240,225),.6),width=3)
    d.text((104,970),j['object'],font=_font(47),fill=ink,anchor='lm')
    if j.get('endingWord'):d.text((1816,971),j['endingWord'],font=_font(31),fill=(199,212,199),anchor='rm')
    layer=_record(im,len(art['palettes'])-1,row,fr,extent,rect,1.,result=roi)
    identity_layer=_record(im,len(art["palettes"])-1,row,fr,extent,rect,1.,result=identity) if identity else None
    return base,dict(kind="named-object-native-ending",qualifiedForDecode=bool(layer.get("resultROI")),layers=[layer],
                     identityLayer=identity_layer)


def _document(j,intent,rows):
    if journey:=object_journey(rows):return journey['copy'],dict(basis=journey['basis'],object=journey['object'])
    premise=j.get('editorialPremise') or {}
    if _line(premise.get('openingQuestion'),55) and len(premise.get('proofRefs',[]))==2:
        return premise['openingQuestion'],dict(basis='document-and-native-outcome editorial question',premise=premise)
    # Documentation remains visible to researchers but is not a narrator.
    # Use only the already replayed workflow to avoid implying the reverse
    # operation or another supported-looking feature that was never recorded.
    from backend.cinema.comparison_lens import context_pair,specific_label,selection_history
    pair=context_pair(rows);selected=selection_history(rows)
    if pair:
        a,b=pair
        if a['kind']=='select':
            cue="Selected: "+a['value']+" / "+b['value']
        elif a['kind']=='color':
            cue="Two input colors: "+a['value']+" / "+b['value']
        else:
            cue=a['head']+": "+a['value']+" / "+b['value']
        if len(selected)==1 and a['kind']!='select':
            picked=selected[0]['value']
            cue="Select "+picked+", then compare two inputs" if selected[0]['row']==0 else cue
        if len(cue)>76:
            cue="Compare two recorded selections" if a['kind']=='select' else "Compare two recorded inputs"
        return cue,dict(basis="two actually recorded settings",settings=pair,selectedEarlier=selected,doesNotDescribeOutputUnits=True)
    if selected:
        return "Recorded selection: "+selected[0]["value"],dict(basis="same-session visible option selected",selectedEarlier=selected,doesNotDescribeOutputUnits=True)
    for row in rows[:1]:
        for a in reversed(row.get("actions") or []):
            if not isinstance(a,dict):continue
            text=specific_label(a.get("label"))
            if text and not re.fullmatch(r'(?:press|click|tap|onchange|submit|keyboard|mouse).{0,5}',text,re.I):
                return text,dict(basis="recorded native control",field="first distinct verified action label")
        text=specific_label(row.get("label"))
        if text:return text,dict(basis="recorded native control",field="first distinct verified action label")
    return '',dict(basis="generic controls omitted; no narration inferred")

def _input_color(row):
    probes=[a.get("probe") for a in row.get("actions",[])]+[row.get("value")]
    for p in probes:
        if isinstance(p,str) and re.fullmatch(r'#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?',p):
            digits=p[1:]
            if len(digits)==3:digits=''.join(c*2 for c in digits)
            return tuple(int(digits[i:i+2],16) for i in (0,2,4))
    return None


def _roi_px(row,name,size):
    roi=row.get(name)
    if not isinstance(roi,(list,tuple)) or len(roi)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in roi):return None
    x,y,w,h=roi;sw,sh=size
    if min(w,h)<=0 or not (0<=x<=1 and 0<=y<=1):return None
    return _clamp(sw*(x-w/2),0,sw),_clamp(sh*(y-h/2),0,sh),_clamp(sw*(x+w/2),0,sw),_clamp(sh*(y+h/2),0,sh)


def _sample(im,region):
    # Restrict deliberate saturation to real native result/frame pixels.
    rgb=im.convert('RGB')
    if region and region[2]-region[0]>=10 and region[3]-region[1]>=8:
        rgb=rgb.crop(tuple(round(n) for n in region))
    pixels=list(rgb.resize((43,28),Image.Resampling.BOX).getdata())
    buckets={}
    for r,g,b in pixels:
        h,s,v=colorsys.rgb_to_hsv(r/255,g/255,b/255)
        if not (.16<v<.98 and s>.22):continue
        k=int(h*16)%16
        node=buckets.setdefault(k,[0.,0.,0.,0.]); weight=(s*.6+.4)*_mix(.6,1,v)
        node[0]+=weight
        for i,c in enumerate((r,g,b)):node[i+1]+=c*weight
    if not buckets:return None
    win=max(buckets.values(),key=lambda n:n[0])
    return tuple(int(c/win[0]+.5) for c in win[1:])


def _light(color,side):
    # Synthetic lighting/grain is applied solely outside the source rectangle.
    w,h=SMALL;rng=random.Random(1851)
    ink=_rgbmix((15,20,23),color,.075);light=_rgbmix((105,113,117),color,.64)
    points=[]
    for y in range(h):
        yf=y/(h-1)
        for x in range(w):
            xf=x/(w-1)
            d=((xf-side)*1.12)**2+((yf-.22)*1.35)**2
            key=.63*math.exp(-3.9*d)
            bounce=.18*math.exp(-7.7*((xf-(1-side)*.89)**2+(yf-.89)**2))
            l=(_clamp(key+bounce-.105*(yf-.42),0.,.83))
            grain=(rng.random()-.5)*4.0
            points.append(tuple(int(_clamp(_mix(a,b,l)+grain,0,255)) for a,b in zip(ink,light)))
    out=Image.new('RGB',SMALL);out.putdata(points);return out


def prepare(j,intent,rows,clips):
    shade=[];reported=[];journey=object_journey(rows)
    for i,(row,clip) in enumerate(zip(rows,clips)):
        before,_=clip.get(0);after,_=clip.get(1)
        start=_sample(before,_roi_px(row,'control',before.size)) or _sample(before,None)
        end=_input_color(row)
        basis="literal hexadecimal input"
        if end is None:
            end=_sample(after,_roi_px(row,'resultROI',after.size))
            basis="dominant saturated original result pixels"
        if end is None:
            end=_sample(after,None)
            basis="dominant saturated original application pixels"
        if end is None:
            end=(119,146,153);basis="neutral art fallback; not a product color"
        if start is None:start=_rgbmix((103,116,125),end,.24)
        left=.29 if i%2==0 else .68
        shade.append((_light(start,left),_light(end,1-left),start,end))
        reported.append(dict(row=i,source=basis,rgb=list(end),onlyOutsideNativeImage=True))
    if not shade:
        shade=[(_light((119,146,153),.3),_light((119,146,153),.7),(119,146,153),(119,146,153))]
    copy,origin=_document(j,intent,rows)
    import unicodedata
    raw_brand=j.get("productTitle") or ''
    raw_brand=''.join(c for c in raw_brand if unicodedata.category(c) not in ('So','Cf','Sk') and c not in '\ufe0f\ufe0e')
    brand=_line(raw_brand,45)
    from backend.cinema.comparison_lens import context_pair,select
    paired=context_pair(rows)
    color_show=bool(select(rows) and paired and all(step.get("kind")=="color" and step.get("color") for step in paired))
    ink=len(rows)==2 and all(r.get('resultKind')=='ink-canvas' and r.get('proved') for r in rows) and rows[-1].get('linkage')=='second_stroke_on_same_canvas_preserved_first_stroke'
    return dict(palettes=shade,reported=reported,copy=copy,copySource=origin,brand=brand,
                journey=journey,openingStyle="finished-ink-teaser" if ink else "chromatic-side-light" if color_show else "native-counter-premise" if (journey or {}).get('variant')=='native-inventory-counter' else "named-object" if journey else "stable-centered-setup",
                colorInputs=paired if color_show else [],ink=bool(ink))


def _fit(size,extent,required=None):
    sw,sh=size;l,t,r,b=extent
    if not all(math.isfinite(x) for x in extent) or not (r>l and b>t):return (0.,0.,float(sw),float(sh))
    ratio=(r-l)/(b-t)
    if required:
        # Avoid an artificially narrow committed lens when the real result is wide.
        rw=(required[2]-required[0]);rh=(required[3]-required[1])
        low,high=rw/max(1,sh),sw/max(1,rh)
        if low*1.06<=high*.945:low,high=low*1.06,high*.945
        ratio=_clamp(ratio,max(.001,low),max(.001,high))
    cap=min(sw,sh*ratio)
    minimum=max(required[2]-required[0],(required[3]-required[1])*ratio) if required else 0
    width=min(cap,max(minimum*1.085,r-l,1));height=width/ratio
    x=_clamp((l+r-width)/2,0,sw-width);y=_clamp((t+b-height)/2,0,sh-height)
    if required and minimum<=cap+.01:
        limitx=(max(0.,required[2]-width),min(required[0],sw-width))
        limity=(max(0.,required[3]-height),min(required[1],sh-height))
        if limitx[0]<=limitx[1]:x=_clamp(x,*limitx)
        if limity[0]<=limity[1]:y=_clamp(y,*limity)
    return x,y,x+width,y+height


def bound_extent(source_image,extent,row,u):
    """Caller owns this exact extent for independent encoded-frame proof."""
    size=source_image.size
    required=_roi_px(row,'resultROI' if u>=.55 else 'control',size)
    return _fit(size,extent,required)


def _stage(im,extent,width,height,cx,cy):
    l,t,r,b=extent
    ratio=(r-l)/(b-t)
    h=max(1,min(height,int(round(width/ratio))))
    w=max(1,min(width,int(round(h*ratio))))
    x=int(round(_clamp(cx-w/2,10,W-w-10)))
    y=int(round(_clamp(cy-h/2,10,H-h-10)))
    return x,y,w,h


def _surface(art,i,blend):
    a,b,seed,target=art['palettes'][min(i,len(art['palettes'])-1)]
    return Image.blend(a,b,float(blend)).resize((W,H),Image.Resampling.BICUBIC),_rgbmix(seed,target,blend)


def _plate(out,image,extent,rect,tone):
    x,y,w,h=rect
    draw=ImageDraw.Draw(out)
    for radius,alpha in ((13,.2),(7,.34),(3,.52)):
        edge=out.getpixel((x,min(H-1,y+h+radius//2)))
        draw.rounded_rectangle((x-radius,y-radius//2,x+w+radius,y+h+radius),radius=max(3,radius),fill=_rgbmix(edge,(9,13,15),alpha))
    # Constant aspect, no blend with the light field, and nothing on top.
    native=image.convert('RGB').transform((w,h),Image.Transform.EXTENT,tuple(extent),resample=Image.Resampling.BICUBIC)
    out.paste(native,(x,y))
    return out


def compose_action(art,source_image,source_extent_ltrb,row,index,u,role,*,light_progress=None):
    """Return the styled stage and the target rect of its unchanged source pixels."""
    shift=_ease((u-.34)/.36)
    out,tone=_surface(art,index,shift if light_progress is None else _clamp(light_progress,0,1))
    # One restrained lateral transfer of focus; no repeated expansion/contraction.
    wide=int(_mix(1760,1872,shift));high=int(_mix(946,1000,shift))
    x=W/2+((-21 if index%2 else 21)*(1-shift));y=_mix(537,536,shift)
    rect=_stage(source_image,source_extent_ltrb,wide,high,x,y)
    _plate(out,source_image,source_extent_ltrb,rect,tone)
    xx,yy,w,h=rect
    # Accent lives on the stage floor only and never touches the original pixels.
    d=ImageDraw.Draw(out);py=min(H-14,yy+h+22)
    if py>=yy+h+5:
        line=int(_mix(48,164,shift))
        d.line((xx,py,xx+line,py),fill=_rgbmix(tone,(209,215,205),.28),width=2)
    return out,rect


def _font(size):
    try:
        from backend.cinema.reel_render import font
        return font(size,False)
    except Exception:
        return ImageFont.load_default(size=size)


def _placed(roi,extent,rect):
    if not roi:return None
    l,t,r,b=extent;x,y,w,h=rect
    if roi[0]<l-.1 or roi[1]<t-.1 or roi[2]>r+.1 or roi[3]>b+.1:return None
    return [x+(roi[0]-l)*w/(r-l),y+(roi[1]-t)*h/(b-t),(roi[2]-roi[0])*w/(r-l),(roi[3]-roi[1])*h/(b-t)]


def _chromatic_opening(art,image,frame_id,row,u):
    sw,sh=image.size;ctrl=_roi_px(row,'control',image.size);z=_ease(u)
    native_ratio=1.49
    bw=sw*_mix(.91,.72,z);bh=bw/native_ratio
    x,y=(sw*.47,sh*.43) if not ctrl else (_mix(sw*.5,(ctrl[0]+ctrl[2])/2,.66),_mix(sh*.43,(ctrl[1]+ctrl[3])/2,.49))
    extent=_fit(image.size,(x-bw/2,y-bh/2,x+bw/2,y+bh/2),ctrl)
    l,r=art['colorInputs']
    left,lt=_surface(art,0,.23+.63*z);right,rt=_surface(art,1,.32+.62*z)
    # Only the exposed material can take colored light. The browser plate stays literal.
    out=Image.blend(left,right,.24+.27*z)
    x,y,w,h=_stage(image,extent,1318,988,715,540)
    rect=(x,y,w,h);_plate(out,image,extent,rect,lt)
    rail=max(1384,x+w+37);d=ImageDraw.Draw(out)
    sub=(191,204,200);ink=(245,244,233)
    if art.get('brand'):
        brand=art['brand'];f=_font(33)
        if d.textlength(brand,font=f)<=W-rail-35:
            d.text((rail,269),brand,font=f,fill=ink,anchor='lt')
    # A short viewing question sets up the choice, while the following scenes supply the actual answer.
    # Keep it beside the native viewport; never put a simulated ratio on top of the application.
    q=(art.get('copySource',{}).get('premise') or {})
    if q.get('motif')=='color-choice':
        d.text((rail,330),"Which color",font=_font(49),fill=ink,anchor='lt')
        d.text((rail,393),"reads better?",font=_font(49),fill=ink,anchor='lt')
    else:d.text((rail,352),"Two colors",font=_font(27),fill=sub,anchor='lt')
    for i,value in enumerate((l,r)):
        col=value['color'];label=value['value'];arrive=_ease((u-.12-i*.11)/.36)
        if arrive<=0:continue
        yy=int((535 if q.get('motif')=='color-choice' else 431)+i*124+31*(1-arrive));wide=int(103+92*arrive)
        fill=col if len(col)==7 else '#'+''.join(k*2 for k in col[1:])
        d.rectangle((rail,yy,rail+wide,yy+36),fill=fill)
        d.text((rail+wide+18,yy+18),label,font=_font(27),fill=ink,anchor='lm')
    layer=dict(row=0,sourceFrame=frame_id,sourceCrop=list(extent),sourceSize=list(image.size),targetRect=list(rect),opacity=1,
               controlROI=_placed(ctrl,extent,rect),sourceControlROI=row.get('control'),
               sourceFile=row.get('file'),sourceSha256=row.get('hash'))
    return out,dict(kind="chromatic-original-before-action",qualifiedForDecode=False,copySource=art['copySource'],
                    colorInputs=art['colorInputs'],colorInputsAreNotOutcomes=True,layers=[layer])


def _object_opening(art,image,frame_id,row,u):
    """The target of the story is a proved object, not a narrated click prompt."""
    sw,sh=image.size;ctrl=_roi_px(row,'control',image.size)
    z=_ease(u);out,tone=_surface(art,0,.09+.32*z)
    journey=art['journey'];d=ImageDraw.Draw(out)
    ink=(243,244,232);muted=_rgbmix(tone,(219,232,208),.67)
    d.text((106,56),art.get('brand') or 'Product',font=_font(27),fill=muted,anchor='lt')
    headline=journey["copy"]
    # The first frame is the unaltered application before the project is entered.
    # The headline describes the whole proved sequence; it is never drawn inside that app.
    d.text((98,101),headline,font=_font(73),fill=ink,anchor="lt")
    context=journey.get("identityROI")
    w=context[2] if context else .62
    width=sw*_mix(max(.70,w*1.31),max(.64,w*1.24),z);height=width/1.93
    cx=sw*(context[0] if context else .50)
    cy=sh*(_mix((ctrl[1]+ctrl[3])/(2*sh),context[1],.31) if ctrl and context else .46)
    extent=_fit(image.size,(cx-width/2,cy-height/2,cx+width/2,cy+height/2),ctrl)
    rect=_stage(image,extent,1808,766,960,648)
    _plate(out,image,extent,rect,tone)
    layer=dict(row=0,sourceFrame=frame_id,sourceCrop=list(extent),sourceSize=list(image.size),targetRect=list(rect),opacity=1,controlROI=_placed(ctrl,extent,rect),sourceControlROI=row.get('control'),sourceFile=row.get('file'),sourceSha256=row.get('hash'))
    return out,dict(kind='named-object-before-creation',qualifiedForDecode=False,copySource=art['copySource'],layers=[layer])

def _counter_opening(art,image,frame_id,row,u):
    # The real empty/initial form carries the viewer's problem. No fictitious
    # commerce footage, enlarged counter, or graphic pretending to be native UI.
    a=_roi_px(row,'control',image.size);sw,sh=image.size
    if not a:return _object_opening(art,image,frame_id,row,u)
    rois=[a]
    for step in (row.get("sourceClock") or {}).get("setup",[])[:3]:
        if b:=_roi_px({'roi':step.get('roi')},'roi',image.size):rois.append(b)
    box=(min(r[0] for r in rois),min(r[1] for r in rois),max(r[2] for r in rois),max(r[3] for r in rois))
    z=_ease(u);cx=(box[0]+box[2])/2;cy=(box[1]+box[3])/2-.054*sh
    width=max((box[2]-box[0])*1.27,sw*_mix(.56,.48,z))
    height=width/1.35
    scope=_fit(image.size,(cx-width/2,cy-height/2,cx+width/2,cy+height/2),box)
    out,tone=_surface(art,0,.10+.28*z)
    rt=_stage(image,scope,1126,805,1293,529)
    _plate(out,image,scope,rt,tone)
    d=ImageDraw.Draw(out);ink=(245,242,227)
    if art.get('brand'):
        d.text((102,209),art['brand'],font=_font(29),fill=_rgbmix(tone,ink,.77),anchor='lt')
    d.line((101,342,101+int(_mix(82,185,z)),342),fill=_rgbmix(tone,ink,.55),width=3)
    for i,words in enumerate(("What's actually","in stock?")):
        f=_font(68 if i==0 else 101)
        d.text((97,410+i*107+int(12*(1-z))),words,font=f,fill=ink,anchor='lt')
    layer=dict(row=0,sourceFrame=frame_id,sourceCrop=list(scope),sourceSize=list(image.size),
               targetRect=list(rt),opacity=1,controlROI=_placed(a,scope,rt),sourceControlROI=row['control'],
               sourceFile=row.get('file'),sourceSha256=row.get('hash'))
    return out,dict(kind="counter-story-native-before-creation",qualifiedForDecode=False,
                    copySource=art['copySource'],layers=[layer])


def opening(art,clip,row,u):
    """Use the original before frame. Native control and surrounding context are first."""
    image,frame_id=clip.get(0);sw,sh=image.size
    if art.get("openingStyle")=="chromatic-side-light":return _chromatic_opening(art,image,frame_id,row,u)
    if art.get("openingStyle")=="native-counter-premise":return _counter_opening(art,image,frame_id,row,u)
    if art.get("openingStyle")=="named-object" and art.get("journey"):return _object_opening(art,image,frame_id,row,u)
    control=_roi_px(row,'control',image.size)
    result=_roi_px(row,'resultROI',image.size)
    cx,cy=sw*.5,sh*.5
    if control:
        cx,cy=(control[0]+control[2])/2,(control[1]+control[3])/2
        if result:cx=_mix(cx,(result[0]+result[2])/2,.33);cy=_mix(cy,(result[1]+result[3])/2,.36)
    # Keep the real app dominant. A modest cropping out of off-product whitespace
    # is preferable to placing an animated substitute in its place.
    z=_ease(u);bw=sw*_mix(.92,.835,z);bh=bw/1.76
    center=(_mix(sw*.5,cx,.81),_mix(sh*.44,cy,.66))
    raw=(center[0]-bw/2,center[1]-bh/2,center[0]+bw/2,center[1]+bh/2)
    extent=_fit(image.size,raw,control)
    out,tone=_surface(art,0,.075+.10*z)
    brand=art['brand'];story=art['copy']
    rect=_stage(image,extent,1810,937 if not (brand or story) else 894,960,526)
    _plate(out,image,extent,rect,tone)
    x,y,w,h=rect;baseline=min(1021,y+h+51);draw=ImageDraw.Draw(out)
    if baseline>=y+h+35:
        lead=brand or '';detail=story if story.casefold()!=lead.casefold() else ''
        f=_font(30);bf=_font(24)
        accent=_rgbmix(tone,(239,241,222),.52)
        if lead:
            draw.text((x,baseline),lead,font=bf,fill=accent,anchor='lm')
        if detail:
            loc=x+(int(draw.textlength(lead,font=bf))+38 if lead else 0)
            if loc+draw.textlength(detail,font=f)<x+w-9:
                draw.text((loc,baseline),detail,font=f,fill=(239,241,236),anchor='lm')
    return out,dict(kind="original-before-action-on-light-field",qualifiedForDecode=False,copySource=art['copySource'],
                    layers=[dict(row=0,sourceFrame=frame_id,sourceCrop=list(extent),sourceSize=list(image.size),targetRect=list(rect),opacity=1,
                                 controlROI=_placed(control,extent,rect),sourceControlROI=row.get('control'),
                                 sourceFile=row.get('file'),sourceSha256=row.get('hash'))])


def drawing_frame(art,clip,rows,u,role):
    """Finished marks only; both layers refer to the same observed final raw frame."""
    from backend.cinema.comparison_lens import _crop,_record,_view
    image,f=clip.get(1);sw,sh=image.size
    first,last=rows;roi=[first['resultROI'],last['resultROI']]
    native=[_roi_px(r,'resultROI',image.size) for r in rows]
    if not all(native):raise ValueError("Drawing crop does not bind actual marks")
    region=(min(r[0] for r in native),min(r[1] for r in native),max(r[2] for r in native),max(r[3] for r in native))
    x=(region[0]+region[2])/2;y=(region[1]+region[3])/2
    z=_ease(u)
    # The opening is intentionally a close, word-light visual result. The
    # actions following it reset to their verified before frames; the ending
    # opens the field to show both marks survived on one native canvas.
    if role=='hook':
        rect=(103,68,1714,903); width=max(sw*(.57-.05*z),region[2]-region[0]+110)
    else:
        rect=(157,127,1606,742);width=max(sw*(.64+.05*z),region[2]-region[0]+124)
    box=_crop(image.size,rect[2]/rect[3],(x,y),width,region)
    out,light=_surface(art,len(art['palettes'])-1,.60 if role=='hook' else 1.)
    out.paste(_view(image,box,rect),(rect[0],rect[1]))
    d=ImageDraw.Draw(out);anchor=rect[0]; # labels never overlap the product image
    if role=='hook':
        d.text((anchor,1020),art.get('brand',''),font=_font(24),fill=(230,235,225),anchor='lm')
    else:
        d.line((anchor,919,anchor+74,919),fill=_rgbmix(light,(235,234,225),.64),width=3)
        d.text((anchor,983),art.get('brand',''),font=_font(38),fill=(242,241,228),anchor='lm')
        d.text((1764,984),'Both marks, one canvas',font=_font(26),fill=(227,231,226),anchor='rm')
    previous=dict(last,resultROI=roi[0])
    # Both records point at the final source clip and known original regions,
    # rather than a comparison collage or a recreated stroke.
    layers=[_record(image,1,r,f,box,rect,1.,result=q) for r,q in ((previous,roi[0]),(last,roi[1]))]
    return out,dict(kind='same-canvas-final-both-marks',qualifiedForDecode=all(l.get('resultROI') for l in layers),layers=layers,
                    playOrder='verified result teaser before the observed drawing sequence' if role=='hook' else 'observed final canvas')
    
def evidence(art):
    return dict(direction="material light field follows native control then observed outcome",
                openingStyle=art["openingStyle"],modeFromTwoVerifiedInputs=True,
                nativePixels="unchanged source frame, BICUBIC geometric placement only",
                colorSources=art['reported'],openingCopy=art['copy'] or None,openingCopySource=art['copySource'],
                layering="light, grain and identifying words remain outside the native image",
                trackedIdentityROI=(art.get("journey") or {}).get("identityROI"),
                newBusinessClaims=False)
