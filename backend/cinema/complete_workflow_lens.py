"""A camera on the verified native terminal frame, never a fabricated UI."""
from __future__ import annotations

from functools import lru_cache
import math
import re

from PIL import Image, ImageDraw, ImageChops

from backend.cinema.comparison_lens import _bbox_px, _crop, _map, _record, _union_roi, _view
from backend.cinema.default_native_hook import _binding, _meaningful_delta, _safe_roi
from backend.cinema.launch_art import _font

KIND = 'native-complete-workflow-ending'
HOLD_SEC = 3.3
ENTRANCE_SETTLE = .52
SIGNOFF_SEC = 1.4
OPENING_KIND = 'native-complete-workflow-opening'
SIGNOFF_KIND = 'native-palette-signoff'
SIZE = (1920, 1080)


_FULL_STATE = frozenset(("native-merge-grid","native-table-sort","native-table-import"))


def full_state(row):
    return (row.get("proved") is True and row.get("resultKind") in _FULL_STATE and
            (row.get("surface") or {}).get("kind")==row.get("resultKind"))


def local_record_reveal(row):
    s=row.get("surface") or {}
    if not (row.get("proved") is True and s.get("kind")==row.get("resultKind")):return False
    return (s.get("kind")=="native-persisted-record" and s.get("scope") in ("same-local-owner-record-reopened/v1","same-named-container-record-reopened/v1") and
            s.get("persistedAfterIndependentReopens") is True or
            s.get("kind")=="native-workspace-article" and s.get("scope")=="native-workspace-article/v1" and
            s.get("persistedAfterIndependentReopens") is True and s.get("nativeArticle") is True or
            s.get("kind")=="inventory" and s.get("materializedRecord")=="retained-local-record/v1" and s.get("scope")=="retained")


def series_reveal_witnesses(row):
    s=row.get("surface") or {}
    if (row.get("proved") is not True or row.get("resultKind")!=s.get("kind") or s.get("kind")!="native-svg-series" or
            s.get("scope")!="native-named-svg-series-append/v1" or s.get("nativePaintedSeries") is not True or
            s.get("hoverUnchanged") is not True or s.get("persistenceProved") is not False or
            type(s.get("independentReplays")) is not int or s["independentReplays"]!=2):
        return {}
    expected={"svg-series-name":_safe_roi(s.get("labelROI")),"svg-series-painted-trace":_safe_roi(s.get("strokeROI"))}
    seen={role:roi for role,roi,literal,value in _witnesses(row) if literal is False and value==""}
    return expected if all(expected.values()) and seen==expected else {}


def native_result_reveal(row):
    return local_record_reveal(row) or bool(series_reveal_witnesses(row))


def rich_heading_state(row):
    s=row.get("surface") or {}
    kind="native-rich-heading-preview"
    return (row.get("proved") is True and row.get("resultKind")==s.get("kind")==kind and
            s.get("editingActivationVerified") is True and s.get("originalStructureKept") is True and
            s.get("viewerModeConfirmed") is True)


def rich_heading_bounds(row):
    if not rich_heading_state(row):return None
    a=row.get("actions")
    original=(a or [])[:3]
    if (not isinstance(a,list) or len(a)!=3 or not all(isinstance(x,dict) for x in a) or
            [x.get("op") for x in a]!=["click","fill","rich_heading_preview"] or
            [x.get("setupOnly") for x in a]!=[True,True,False]):
        raise ValueError("The original rich heading action sequence was not bound")
    origin,field,preview=(_safe_roi(x.get("nativeControlROI")) for x in original)
    result=_safe_roi(row.get("resultROI"))
    fmt=_safe_roi((row.get("surface") or {}).get("contextROI"))
    identity=_identity(row)
    if (not all((origin,field,preview,result,fmt,identity)) or fmt!=identity or
            preview!=_safe_roi(row.get("controlROI"))):
        raise ValueError("Missing original heading, styled text, or mode controls")
    subject=_union_roi(_union_roi(field,result),fmt)
    scene=_union_roi(_union_roi(subject,origin),preview)
    return subject,scene


def _lane(src, required, lane):
    x,y,maxw,maxh=lane
    l,t,r,b=_bbox_px(required,src)
    sw,sh=src
    width=min(sw,(r-l)*1.10+20)
    height=min(sh,(b-t)*1.12+19)
    scale=min(maxw/width,maxh/height,2.25)
    w,h=int(width*scale),int(height*scale)
    if min(w,h)<100:return None
    rect=(x+(maxw-w)//2,y+(maxh-h)//2,w,h)
    cp=_crop(src,w/h,((l+r)*.5,(t+b)*.5),width,(l,t,r,b))
    if not _map((l,t,r,b),cp,rect):return None
    return cp,rect


def _contrast(src, result, identity, witnesses):
    all_required=_union_roi(result,identity)
    before=_lane(src,result,(64,181,462,700))
    after=_lane(src,all_required,(568,124,1290,820))
    if not before or not after:return None
    l=_map(_bbox_px(result,src),*before); r=_map(_bbox_px(result,src),*after)
    if min(l or [0])<=0 or min(r or [0])<=0 or min(l[2:])<138 or min(r[2:])<192:
        return None
    cp,rect=after
    # Don't downgrade a witness into tiny type just to fit the comparison plate.
    for _,roi,_,_ in witnesses or ():
        q=_map(_bbox_px(roi,src),cp,rect)
        if not q or q[2]<24.1 or q[3]<15.5:return None
    return before,after


def scoped_action(clip,row,plan,pos,phase,*,matte=None,progress=0.,balance=0.):
    basis=_compatible(row,clip)
    if (not basis or not (full_state(row) or rich_heading_state(row)) or plan.get('sourceBinding')!=basis[0] or
            plan.get('sourceResultROI')!=basis[1]):
        raise ValueError('Unbound whole-workflow action view')
    img,_=clip.get(pos)
    if img.size!=plan.get('sourceSize'):raise ValueError('Native action viewport changed')
    control=_control_roi(row,clip)
    if control is None and _safe_roi(row.get('control'))==_safe_roi(clip.row.get('control')):
        control=_safe_roi(row.get('control'))
    workspace=rich_heading_bounds(row)
    if workspace and row.get("actions")!=clip.row.get("actions"):
        raise ValueError("The original heading action points do not match the browser source")
    required=workspace[1] if workspace else _union_roi(basis[1],control)
    layout=_placement(img.size,required)
    if not layout:raise ValueError("The editor cannot retain every original action and both heading lines")
    crop,rect=layout
    bx,by,w,h=rect
    p=min(1.,max(0.,phase));f=p*p*(3.-2.*p)
    # Move the intact surface, not the cells or glyphs inside it.
    scale=.91+.09*f if matte else 1.
    x=round(bx+w*(1-scale)*.5+10*f);y=round(by+h*(1-scale)*.5-9*f)
    w,h=round(w*scale),round(h*scale);target=x,y,w,h
    if matte:
        from backend.cinema.native_state_matte import paint
        out=paint(matte,SIZE,balance,progress)
    else:out=Image.blend(_opening_ground(plan['openingPalette']),_ground(plan['palette']),.91*f)
    native=_view(img,crop,target)
    d=ImageDraw.Draw(out)
    d.rounded_rectangle((x-9,y-7,x+w+9,y+h+9),radius=12,
                        fill=tuple(round(v*.61) for v in plan['palette'][0]))
    out.paste(native,(x,y))
    l,t,r,b=crop
    sx,sy=(r-l)/w,(b-t)/h
    return out,(l-x*sx,t-y*sy,SIZE[0]*sx,SIZE[1]*sy)


def _intersection(a, b):
    return max(0., min(a[2], b[2])-max(a[0], b[0]))*max(0., min(a[3], b[3])-max(a[1], b[1]))


def _placement(src, result, identity=None):
    sw,sh=src
    native=_bbox_px(result,src)
    must=_bbox_px(_union_roi(result,identity),src)
    l,t,r,b=must
    if min(native[2]-native[0],native[3]-native[1])<4:
        return None
    rw,rh=r-l,b-t
    cw=min(sw,max(rw*1.12,min(sw*.30,380),rh*.75))
    ch=min(sh,max(rh*1.14,min(sh*.17,166),cw*.28))
    scale=min(1700/cw,860/ch,3.25)
    tw,th=int(cw*scale),int(ch*scale)
    if min(tw,th)<80:
        return None
    rect=((SIZE[0]-tw)//2,(1010-th)//2,tw,th)
    cp=_crop(src,tw/th,((l+r)/2,(t+b)/2),cw,must)
    if cp[0]>l+1e-6 or cp[1]>t+1e-6 or cp[2]<r-1e-6 or cp[3]<b-1e-6:
        return None
    if _intersection(cp,must)+1e-5 < rw*rh:
        return None
    return cp,rect


def _ending_placement(src,result,identity,row,witnesses):
    normal=_placement(src,result,identity)
    if row.get("resultKind")!="native-paired-table-compare" or not witnesses:
        return normal
    def legible(chosen):
        if not chosen:return False
        crop,rect=chosen
        for _,roi,_,_ in witnesses:
            m=_strictly_mapped(_bbox_px(roi,src),crop,rect)
            # Reserve a fraction of a pixel for the actual encoded comparison
            # check, not less than it. Never drop a small sign or a value.
            if not m or m[2]<24.35 or m[3]<14.35:return False
        return True
    if legible(normal):return normal
    # A spread-out row with tiny original glyphs needs more horizontal native
    # space, rather than deleting identity or using a synthetic result card.
    sw,sh=src
    must=_bbox_px(_union_roi(result,identity),src)
    l,t,r,b=must
    cw=min(sw,max(380,r-l+16,(r-l)*1.03))
    ch=min(sh,max(156,b-t+18,cw*.27))
    scale=min(1840/cw,860/ch,3.5)
    w,h=int(cw*scale),int(ch*scale)
    if min(w,h)<100:return None
    rect=((SIZE[0]-w)//2,(1010-h)//2,w,h)
    crop=_crop(src,w/h,((l+r)/2,(t+b)/2),cw,must)
    chosen=(crop,rect)
    return chosen if legible(chosen) else None


def _palette(image, roi):
    # Downsample only to measure real UI color; blurred product shapes are
    # not composited as substitute footage or fake backgrounds.
    small=image.convert('RGB').resize((32,18),Image.Resampling.BOX)
    result=_bbox_px(roi,small.size)
    samples=[small.getpixel((x,y)) for y in range(0,18,2) for x in range(0,32,2)
             if result is None or not(result[0]<=x+.5<=result[2] and result[1]<=y+.5<=result[3])]
    if not samples:
        samples=list(small.getdata())
    level=lambda c: (3*c[0]+6*c[1]+c[2])/10
    tones=sorted(samples,key=level)
    dark=tones[len(tones)//6]
    mid=tones[len(tones)//2]
    accent=sorted(tones,key=lambda c:max(c)-min(c))[int((len(tones)-1)*.80)]
    def shade(c,f):
        return tuple(round(v*f) for v in c)
    ground=tuple(round(.8*a+.2*b) for a,b in zip(shade(dark,.27),shade(mid,.22)))
    reflected=tuple(round(.76*a+.24*b) for a,b in zip(ground,shade(accent,.40)))
    edge=shade(ground,.68)
    return edge,ground,reflected


@lru_cache(maxsize=16)
def _ground(palette):
    edge,middle,lit=palette
    low=Image.new('RGB',(64,36))
    def dot(x,y):
        dx=(x-25)/44
        dy=(y-14)/29
        fall=max(0.,1.-math.sqrt(dx*dx+dy*dy))
        weight=fall*fall
        return tuple(round(a*(1-fall)+b*(fall-weight)+c*weight) for a,b,c in zip(edge,middle,lit))
    low.putdata([dot(x,y) for y in range(36) for x in range(64)])
    return low.resize(SIZE,Image.Resampling.BICUBIC)


@lru_cache(maxsize=12)
def _opening_ground(palette):
    base=_ground(palette).copy()
    # Quiet paper grain. Its strength stays within the measured native palette.
    shift=max(0,min(3,(max(palette[2])-min(palette[0]))//16))
    if not shift:return base
    grain=Image.new('L',(157,89))
    grain.putdata([max(0,min(255,128+((x*37+y*73+x*y*11)%17-8)*shift//8))
                   for y in range(89) for x in range(157)])
    # The only textured pixels are the matte; native image is pasted on top.
    return ImageChops.add(base,grain.resize(SIZE,Image.Resampling.BILINEAR).convert('RGB'),offset=-128)


def _control_roi(row,clip):
    if row.get('resultKind')=='native-fixed-lane-task':
        # The commit button only exists after opening the editor. Ground the
        # authentic pre-action shot in the board's recorded native opener.
        def opener(x):
            a=x.get('actions')
            if (x.get('proved') is not True or x.get('resultKind')!='native-fixed-lane-task' or
                not isinstance(a,list) or not all(isinstance(v,dict) for v in a) or
                [v.get('op') for v in a]!=['click','fill','fill','fixed_lane_task_create'] or
                [v.get('setupOnly') for v in a]!=[True,True,True,False] or a[0].get('probe')!=''):
                return None
            return _safe_roi(a[0].get('nativeControlROI'))
        anchor=opener(row)
        return anchor if anchor and opener(clip.row)==anchor else None
    control=_safe_roi(row.get('controlROI'))
    return control if control and _safe_roi(clip.row.get('controlROI'))==control else None


def _opening_placement(size, control, u):
    sw,sh=size
    factor=min(1810/sw,992/sh)
    w,h=round(sw*factor),round(sh*factor)
    rect=((SIZE[0]-w)//2,(SIZE[1]-h)//2,w,h)
    if control is None or u<=.15:
        return (0.,0.,float(sw),float(sh)),rect
    l,t,r,b=_bbox_px(control,size)
    if min(r-l,b-t)<4:
        return (0.,0.,float(sw),float(sh)),rect
    waist=max(.67,min(.88,max((r-l)/sw,(b-t)/sh)*1.33))
    v=max(0.,min(1.,(u-.15)/.81))
    ease=v*v*(3.-2.*v)
    cx=sw*.5+((l+r)*.5-sw*.5)*ease
    cy=sh*.5+((t+b)*.5-sh*.5)*ease
    width=sw*(1.-(1.-waist)*ease)
    return _crop(size,w/h,(cx,cy),width,(l,t,r,b)),rect


def _identity(row):
    return _safe_roi(row.get('verifiedIdentityROI')) if row.get('identityVerified') is True else None


def _witnesses(row):
    if 'singleNativeWitnesses' not in row:return None
    items=row['singleNativeWitnesses']
    paired=None
    if row.get('resultKind')=="native-paired-table-compare":
        from tools.native_paired_table_compare import DIGESTS,NUMERIC_DIGESTS,KIND,ROLES,SCOPE,terminal_texts
        state=row.get("surface") or {}
        mode=state.get("mode")
        labels=terminal_texts(state)
        digests=NUMERIC_DIGESTS if mode=="numeric-delta" else DIGESTS
        if (not labels or state.get("kind")!=KIND or state.get("scope")!=SCOPE or not isinstance(mode,str) or mode not in ROLES or
                state.get("nativeExactDelta") is not True or state.get("negativeNoCommit") is not True or
                state.get("independentReplays")!=2 or state.get("syntheticInputDigests")!=list(digests) or
                not isinstance(state.get("witnesses"),list) or
                [x.get("role") if isinstance(x,dict) else None for x in state["witnesses"]]!=list(ROLES[mode])):
            raise ValueError('unbound paired table terminal witnesses')
        paired={x["role"]:(_safe_roi(x.get("roi")),x["role"] in labels,labels.get(x["role"],"")) for x in state["witnesses"]}
    if type(items) is not list or not (len(items)==len(paired) if paired is not None else 1<=len(items)<=3):
        raise ValueError('invalid native witness list')
    witnesses={}
    for item in items:
        if type(item) is not dict or set(item)!={'role','roi','literalText','value'}:
            raise ValueError('invalid native witness shape')
        role,roi,literal,value=(item[k] for k in ('role','roi','literalText','value'))
        roi=_safe_roi(roi)
        if (not isinstance(role,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,49}',role)
                or role in witnesses or not roi or type(literal) is not bool or not isinstance(value,str)
                or len(value)>240 or any(ord(c)<32 for c in value) or (literal and not value.strip())):
            raise ValueError('invalid native witness metadata')
        witnesses[role]=(roi,literal,value)
    if paired is not None and witnesses!=paired:
        raise ValueError('paired table terminal witness changed')
    return tuple((role,*facts) for role,facts in sorted(witnesses.items()))


def _bound_witnesses(row,origin):
    witnesses=_witnesses(row)
    if witnesses!=_witnesses(origin):
        raise ValueError('native witness binding changed')
    if witnesses:
        union=None
        for _,roi,_,_ in witnesses:union=roi if union is None else _union_roi(union,roi)
        identity=_identity(row)
        if identity is None or identity!=_identity(origin) or any(abs(x-y)>1e-8 for x,y in zip(identity,union)):
            raise ValueError('native witness union was not verified')
    return witnesses


def _witness_layers(image,row,fr,crop,rect,witnesses):
    out={}
    for role,roi,literal,value in witnesses or ():
        source=_bbox_px(roi,image.size)
        layer=_record(image,0,row,fr,crop,rect,1.,result=roi)
        mapped=layer['resultROI']
        if (not mapped or min(source[2]-source[0],source[3]-source[1])<3 or min(mapped[2:])<4
                or any(crop[i]>source[i]+1e-6 for i in (0,1))
                or any(crop[i]<source[i]-1e-6 for i in (2,3))):
            raise ValueError('native witness proof region was lost')
        out[role]=dict(layer,literalText=literal,value=value)
    return out


def _strictly_mapped(source,crop,rect):
    if any(crop[i]>source[i]+1e-6 for i in (0,1)) or any(crop[i]<source[i]-1e-6 for i in (2,3)):
        return None
    return _map(source,crop,rect)


def _entrance_protection(size,result,identity,witnesses,canonical,rect,row):
    probes=((result,row.get('resultIsLiteralText',True)),)
    if identity:probes+=((identity,False),)
    probes+=tuple((roi,literal) for _,roi,literal,_ in witnesses or ())
    limits=[]
    for roi,literal in probes:
        src=_bbox_px(roi,size)
        old=_strictly_mapped(src,canonical,rect)
        if not old:return None
        # Do not shrink a legible witness down to a token outline.
        width,height=(38.,24.) if literal else (42.,28.)
        floor=(max(width,.79*old[2]),max(height,.79*old[3]))
        if old[2]<floor[0] or old[3]<floor[1]:return None
        limits.append((src,floor))
    return tuple(limits)


def _safe_entrance(crop,rect,limits):
    if not limits:return False
    for source,(w,h) in limits:
        px=_strictly_mapped(source,crop,rect)
        if not px or px[2]+1e-6<w or px[3]+1e-6<h:return False
    return True


def _ease_carve(start,end,u):
    t=max(0.,min(1.,u/ENTRANCE_SETTLE))
    # C2 ease: the exact close and existing comparison are at rest.
    f=t*t*t*(10.+t*(-15.+6.*t))
    return tuple(a+(b-a)*f for a,b in zip(start,end))


def _entrance(size,result,identity,witnesses,canonical,rect,row):
    kind=row.get('resultKind')
    scope=(row.get('surface') or {}).get('kind')
    if not (identity or isinstance(kind,str) and kind.startswith('native-') and kind==scope):
        return None
    limits=_entrance_protection(size,result,identity,witnesses,canonical,rect,row)
    if not limits:return None
    l,t,r,b=canonical
    sw,sh=size
    needed=_bbox_px(_union_roi(result,identity),size)
    width=r-l
    base_center=((l+r)/2,(t+b)/2)
    subject=((needed[0]+needed[2])/2,(needed[1]+needed[3])/2)
    center=(base_center[0]+max(-.09*width,min(.09*width,(sw/2-subject[0])*.12)),
            base_center[1]+max(-.07*(b-t),min(.07*(b-t),(sh*.49-subject[1])*.09)))
    for wider in (1.37,1.30,1.24,1.18,1.12):
        start=_crop(size,width/(b-t),center,width*wider,needed)
        if start[2]-start[0]<1.105*width:continue
        if all(_safe_entrance(_ease_carve(start,canonical,u),rect,limits)
               for u in (0.,.1,.2,.34,.47,ENTRANCE_SETTLE)):
            return start
    return None


def _compatible(row,clip):
    source=_binding(row)
    origin=getattr(clip,'row',None)
    if not source or _binding(origin)!=source:
        return None
    result=_safe_roi(row.get('resultROI'))
    if not result or _safe_roi(origin.get('resultROI'))!=result:
        return None
    return source,result


def select(row, clip):
    """Select a genuine settled frame from a proved clip, never a generated card."""
    basis=_compatible(row,clip)
    if not basis:return None
    source,result=basis
    try:
        witnesses=_bound_witnesses(row,clip.row)
        before,start=clip.get(0)
        after,finish=clip.get(1)
        if ((start,finish)!=source[2:] or before.size!=after.size
                or not _meaningful_delta(before,after,_bbox_px(result,after.size))):
            return None
        placement=_placement(after.size,result)
        if not placement:return None
        identity=_identity(row)
        if identity!=_identity(clip.row):
            identity=None
        if identity:
            combined=_placement(after.size,result,identity)
            sc=lambda p:p[1][2]/(p[0][2]-p[0][0])
            if combined and (witnesses or sc(combined)>=sc(placement)*.78):
                placement=combined
            elif witnesses:
                return None
            else:
                identity=None
        placement=_ending_placement(after.size,result,identity,row,witnesses)
        if not placement:return None
        crop,rect=placement
        if witnesses:_witness_layers(after,row,finish,crop,rect,witnesses)
        control=_control_roi(row,clip)
        plan=dict(kind=KIND,sourceBinding=source,sourceSize=after.size,sourceResultROI=result,
                  identityROI=identity,crop=crop,rect=rect,palette=_palette(after,result),holdSec=HOLD_SEC,
                  openingControlROI=control,openingPalette=_palette(before,control),openingKind=OPENING_KIND)
        if witnesses:plan['witnesses']=witnesses
        if native_result_reveal(row):
            # A straight cut into the real newly visible region, wide enough to
            # keep surrounding product context, tight enough to read its label.
            l,t,r,b=crop; natural=(r-l)/(b-t)
            must=_bbox_px(_union_roi(result,identity),after.size)
            limits=_entrance_protection(after.size,result,identity,witnesses,crop,rect,row)
            for multiplier in (1.38,1.30,1.23,1.16,1.08):
                context=_crop(after.size,natural,((l+r)/2,(t+b)/2),(r-l)*multiplier,must)
                if _safe_entrance(context,rect,limits):
                    plan['recordRevealCrop']=context
                    break
            else:plan['recordRevealCrop']=crop
        wide=_entrance(after.size,result,identity,witnesses,crop,rect,row)
        if wide:plan['entranceCrop']=wide
        if full_state(row):
            pair=_contrast(after.size,result,identity,witnesses)
            if pair:plan['originalContrast']=pair
        return plan
    except (ArithmeticError,TypeError,ValueError,OSError,KeyError):
        return None


def sparse_result_preview(row, clip, plan):
    """Only put a real verified result first when the recorded start is mostly empty."""
    basis=_compatible(row,clip)
    if (not basis or not plan or plan.get('sourceBinding')!=basis[0] or full_state(row) or
            row.get('mediaSource','') not in ('','native_capture','automatic_native_capture')):
        return None
    _,_,w,h=basis[1]
    if w*h>.24:
        return None
    image,index=clip.get(0)
    if image.size!=plan.get('sourceSize') or index!=basis[0][2]:
        return None
    reduced=image.convert('L').resize((200,120),Image.Resampling.BILINEAR)
    values=list(reduced.tobytes())
    occupied=0
    for y in range(0,120,20):
        for x in range(0,200,20):
            edges=sum(max(abs(values[k]-values[k+1]),abs(values[k]-values[k+200]))>=16
                      for j in range(y,y+19) for k in range(j*200+x,j*200+x+19))
            occupied+=edges>=10
    # All-zero content is not an identifiable original workspace. Dense
    # interfaces already make a useful first shot (e.g. an instrument panel).
    if not 2<=occupied<=14:
        return None
    from backend.cinema.default_native_hook import select as verified_result
    return verified_result(row,clip)


def preview_window(frames,fps):
    if type(frames) is not int or type(fps) is not int or fps<10 or frames<math.ceil(1.45*fps):
        return 0
    # Preserve an equally real opening control view before any action appears.
    return min(round(.82*fps), int(.46*frames))


def record_input_binding(row):
    """Pick a recorded original pre-commit frame, not a terminal title crop."""
    if not local_record_reveal(row):return None
    clock=row.get("sourceClock") or {}
    actions=row.get("actions") or []
    record=row.get("surface") or {}
    value=record.get("value")
    if not isinstance(value,str) or value!=row.get("after") or not 3<=len(value)<=65:return None
    if not 3<=len(actions)<=6 or actions[-1].get("setupOnly") is not False:return None
    typed=[a for a in actions[:-1] if a.get("op")=="fill" and a.get("setupOnly") is True and a.get("probe")==value]
    if len(typed)!=1 or typed[0] is not actions[-2]:return None
    field=_safe_roi(typed[0].get("nativeControlROI"));commit=_safe_roi(actions[-1].get("nativeControlROI"))
    if not field or not commit or commit!=_safe_roi(row.get("control")) or field==commit:return None
    if _intersection(_bbox_px(field,(1600,1000)),_bbox_px(commit,(1600,1000)))>1:return None
    try:
        span=float(clock["recordedSeconds"]);a=float(clock["act"]);t=float(typed[0]["atSec"])
        zero=float(actions[-1]["atSec"])-a*span
        fill=(t-zero)/span
        sr,er=map(float,row["sourceRange"]);times=row["times"]
        if not .65<=span<=12 or not 0<fill<a<.86 or er<=sr:return None
        i,z=row["sourceFrames"]
        if not 0<=i<z<len(times):return None
        candidates=[(k,(float(times[k])-sr)/(er-sr)) for k in range(i+1,z)
                    if fill+.012/span<=(float(times[k])-sr)/(er-sr)<=a-.012/span]
        if not candidates:return None
        source,at=candidates[-1]
        if not a-at<.22/span:return None
        return dict(field=field,commit=commit,typedAt=fill,sourcePosition=at+.00000001,sourceIndex=source,
                    firstAction=(float(actions[0]["atSec"])-zero)/span)
    except (TypeError,ValueError,KeyError,IndexError,ArithmeticError):
        return None


def record_input_shot(clip,row,plan,position,stage,*,matte=None,progress=0.):
    binding=record_input_binding(row)
    if (not binding or _compatible(row,clip) is None or not isinstance(plan,dict) or
            not local_record_reveal(row) or stage not in ("input","submit") or
            row.get("actions")!=clip.row.get("actions")):
        raise ValueError("Unbound original record input shot")
    native,k=clip.get(position)
    if native.size!=plan.get("sourceSize"):raise ValueError("Record input changed viewport")
    if stage=="input" and k!=binding["sourceIndex"]:
        raise ValueError("Record input held a different original source frame")
    src=binding["field"] if stage=="input" else binding["commit"]
    placement=_placement(native.size,src,_union_roi(binding["field"],binding["commit"]))
    if not placement:raise ValueError("Original input or submit control is off camera")
    crop,rect=placement;x,y,w,h=rect
    if matte:
        base=paint(matte,SIZE,.15 if stage=="input" else .32,min(1.,progress))
    else:base=_ground(plan["openingPalette"]).copy()
    base.paste(_view(native,crop,rect),(x,y))
    l,t,r,b=crop;sx,sy=(r-l)/w,(b-t)/h
    return base,(l-x*sx,t-y*sy,SIZE[0]*sx,SIZE[1]*sy),src


def record_reveal(clip,row,plan,position,*,verify=False,matte=None,progress=0.):
    """Frame from the same continuous clip, never a replay or replacement still."""
    basis=_compatible(row,clip)
    if (not native_result_reveal(row) or not basis or plan.get("sourceBinding")!=basis[0] or
            "recordRevealCrop" not in plan or position<=0):
        raise ValueError("Native record reveal has no verified original result region")
    native,index=clip.get(position)
    crop=plan["recordRevealCrop"];rect=plan["rect"]
    if native.size!=plan.get("sourceSize"):
        raise ValueError("Native record reveal changed viewport")
    target=basis[1]
    if verify:
        crop_box=tuple(round(v) for v in _bbox_px(target,native.size))
        before,_=clip.get(0)
        after,final_index=clip.get(1)
        if not basis[0][2]<index<=final_index or not _meaningful_delta(before,native,crop_box):
            raise ValueError("The claimed reveal is earlier than the first original result")
        from backend.cinema.frame_check import compare
        compare(after.crop(crop_box),native.crop(crop_box))
        series=series_reveal_witnesses(row)
        for role,roi,literal,_ in plan.get("witnesses",()):
            if not literal and role not in series:continue
            original=tuple(round(v) for v in _bbox_px(roi,native.size))
            compare(after.crop(original),native.crop(original))
    # The motion/texture lives entirely outside the original browser image.
    if matte:
        from backend.cinema.native_state_matte import paint
        base=paint(matte,SIZE,.96,min(1.,progress))
    else:base=_ground(plan["palette"]).copy()
    x,y,w,h=rect
    base.paste(_view(native,crop,rect),(x,y))
    l,t,r,b=crop; sx,sy=(r-l)/w,(b-t)/h
    return base,(l-x*sx,t-y*sy,SIZE[0]*sx,SIZE[1]*sy)


def _title(value):
    if not isinstance(value,str):return ''
    value=' '.join(value.split())
    if len(value)>34 or not re.fullmatch(r"[\w][\w .+&'()\-]{0,33}",value,re.UNICODE):
        return ''
    return value


def _typing_demo_label(base,row,rect):
    if row.get('resultKind')!='native-typing-completion' or (row.get('surface') or {}).get('syntheticPerformance') is not True:
        return
    x,y,w,h=rect
    # This is an editorial label, never part of the native proof region.
    if y>=38:
        where,anchor=(x+w*.5,y-14),'ms'
    elif y+h+29<=SIZE[1]:
        where,anchor=(x+w*.5,y+h+10),'mt'
    else:
        return
    ImageDraw.Draw(base).text(where,'AUTOMATED PRACTICE DEMO',font=_font(21),fill=(219,224,218),anchor=anchor)


def frame(clip,row,plan,u,product='',*,signoff_alpha=1.,matte=None,matte_progress=0.):
    """Use only the terminal native frame; ease from workspace into an exact close."""
    basis=_compatible(row,clip)
    if (not basis or not isinstance(plan,dict) or plan.get('kind')!=KIND
            or plan.get('sourceBinding')!=basis[0] or plan.get('sourceResultROI')!=basis[1]):
        raise ValueError('unbound complete workflow ending')
    image,fr=clip.get(1)
    if fr!=basis[0][3] or image.size!=plan.get('sourceSize'):
        raise ValueError('native terminal frame changed')
    identity=plan.get('identityROI')
    witnesses=_bound_witnesses(row,clip.row)
    if witnesses!=plan.get('witnesses') or (witnesses and identity!=_identity(row)):
        raise ValueError('native terminal witness plan changed')
    if identity and (identity!=_identity(row) or identity!=_identity(clip.row)):
        raise ValueError('native identity binding changed')
    expected=_ending_placement(image.size,basis[1],identity,row,witnesses)
    if not expected or expected!=(plan.get('crop'),plan.get('rect')):
        raise ValueError('native terminal crop was altered')
    crop,rect=expected
    earlier=None
    intro=plan.get('entranceCrop')
    if intro is not None:
        if intro!=_entrance(image.size,basis[1],identity,witnesses,crop,rect,row):
            raise ValueError('native terminal entrance crop was altered')
        if type(u) in (float,int) and math.isfinite(u) and 0.<=u<ENTRANCE_SETTLE:
            limits=_entrance_protection(image.size,basis[1],identity,witnesses,crop,rect,row)
            view=_ease_carve(intro,crop,u)
            if _safe_entrance(view,rect,limits):crop=view
    if full_state(row) and plan.get('originalContrast') and u>=.59:
        pair=_contrast(image.size,basis[1],identity,witnesses)
        if pair!=plan['originalContrast']:raise ValueError('Native comparison layout changed')
        earlier,(crop,rect)=pair
    layer=_record(image,0,row,fr,crop,rect,1.,result=basis[1])
    if not layer['resultROI']:
        raise ValueError('native terminal proof region was lost')
    identity_layer=_record(image,0,row,fr,crop,rect,1.,result=identity) if identity else None
    if identity and not identity_layer['resultROI']:
        raise ValueError('native terminal identity region was lost')
    if matte:
        from backend.cinema.native_state_matte import paint
        base=paint(matte,SIZE,1.,matte_progress)
    else:base=_ground(plan['palette']).copy()
    x,y,w,h=rect
    base.paste(_view(image,crop,rect),(x,y))
    _typing_demo_label(base,row,rect)
    first=None
    if earlier:
        old, old_index=clip.get(0)
        if old_index!=basis[0][2] or old.size!=image.size:
            raise ValueError('Native before plate is from the wrong browser frame')
        cp,rc=earlier
        first=_record(old,0,row,old_index,cp,rc,1.,result=basis[1])
        if not first.get('resultROI'):raise ValueError('The native before plate lost its result context')
        base.paste(_view(old,cp,rc),(rc[0],rc[1]))
        labels=ImageDraw.Draw(base)
        for stage,box in (('BEFORE',rc),('AFTER',rect)):
            xx,yy,ww,_=box
            labels.text((xx+ww*.5,yy-29),stage,font=_font(23),fill=(225,230,225),anchor='ms')
    title=_title(product)
    if title and signoff_alpha>0.:
        # Only the wordmark fades, in the matte. Never blend the native plate.
        tone=tuple(round(.17*v+191) for v in plan['palette'][2])
        opacity=round(255*min(1.,signoff_alpha))
        ImageDraw.Draw(base,'RGBA').text((x+w//2,y+h+29),title,font=_font(26),
                                        fill=(*tone,opacity),anchor='mt')
    result=dict(kind=KIND,qualifiedForDecode=True,holdSec=HOLD_SEC,layers=[layer],identityLayer=identity_layer)
    if witnesses:result['witnessLayers']=_witness_layers(image,row,fr,crop,rect,witnesses)
    if first:result['originalContrastBefore']=first
    return base,result


def _context(image,crop,rect,control):
    # Measure edges in the genuine pre-action source, not the final composite.
    l,t,r,b=crop
    iw,ih=image.size
    source=image.convert('L').transform((64,40),Image.Transform.EXTENT,crop,resample=Image.Resampling.BILINEAR)
    data=list(source.getdata())
    sw,sh=30,18
    points=[(x,y) for y in (0,10,22) for x in (0,17,34)]
    if control:
        cx,cy=control[:2]
        x=round((cx*iw-l)*64/(r-l)-sw/2)
        y=round((cy*ih-t)*40/(b-t)-sh/2)
        points.insert(0,(max(0,min(64-sw,x)),max(0,min(40-sh,y))))
    def energy(x,y):
        ds=[max(abs(data[i]-data[i+1]),abs(data[i]-data[i+64]))
            for j in range(y,y+sh-1) for i in range(j*64+x,j*64+x+sw-1)]
        return sum(min(48,d) for d in ds) if sum(d>=8 for d in ds)>=5 else 0
    best=max(points,key=lambda xy:energy(*xy))
    if control and energy(*points[0])>=max(60,energy(*best)*.36):best=points[0]
    if not energy(*best):return None,None
    x,y=best
    left=l+x*(r-l)/64;top=t+y*(b-t)/40
    right=left+sw*(r-l)/64;bottom=top+sh*(b-t)/40
    # Context is measured from this original frame but may lie against the
    # crop edge. A one-pixel inset avoids fractional ROI round-trip drift
    # falsely reading it as clipped. Keep the decoder gate itself exact.
    pad_x=min(1.,(r-l)/100)
    pad_y=min(1.,(b-t)/100)
    left,top=max(left,l+pad_x),max(top,t+pad_y)
    right,bottom=min(right,r-pad_x),min(bottom,b-pad_y)
    if not (r>right>left>l and b>bottom>top>t):return None,None
    normalized=[(left+right)/2/iw,(top+bottom)/2/ih,(right-left)/iw,(bottom-top)/ih]
    return normalized,_map((left,top,right,bottom),crop,rect)


def opening(clip,row,plan,u,product='',*,matte=None):
    """Wide authentic original pre-action frame; never use final pixels here."""
    basis=_compatible(row,clip)
    if (not basis or not isinstance(plan,dict) or plan.get('kind')!=KIND or plan.get('openingKind')!=OPENING_KIND
            or plan.get('sourceBinding')!=basis[0] or plan.get('sourceResultROI')!=basis[1]
            or plan.get('openingControlROI')!=_control_roi(row,clip)):
        raise ValueError('unbound original native opening')
    before,fr=clip.get(0)
    if fr!=basis[0][2] or before.size!=plan.get('sourceSize'):
        raise ValueError('native original opening frame changed')
    control=plan.get('openingControlROI')
    progress=min(1.,max(0.,float(u)))
    workspace=rich_heading_bounds(row)
    context=workspace[1] if workspace else _union_roi(control,basis[1]) if full_state(row) else control
    crop,rect=_opening_placement(before.size,context,progress)
    layer=_record(before,0,row,fr,crop,rect,1.,control=control)
    if row.get('resultKind')=='native-fixed-lane-task':
        sr=control
        dr=_strictly_mapped(_bbox_px(sr,before.size),crop,rect) if sr else None
        if not dr:raise ValueError('original fixed-board opener was lost')
    else:
        sr,dr=_context(before,crop,rect,control)
    layer.update(sourceNativeContextROI=sr,nativeContextROI=dr)
    x,y,_,_=rect
    if matte:
        from backend.cinema.native_state_matte import paint
        base=paint(matte,SIZE,0.,progress*.40)
    else:base=_opening_ground(plan['openingPalette']).copy()
    base.paste(_view(before,crop,rect),(x,y))
    _typing_demo_label(base,row,rect)
    return base,dict(kind=OPENING_KIND,qualifiedForDecode=False,sourceRole='original-pre-action',
                    sourceFrame=fr,sourceNativeContextROI=sr,nativeContextROI=dr,layers=[layer])


def signoff(plan,u,product):
    """Optional separately timed wordmark, never mapped as native outcome evidence."""
    title=_title(product)
    if not isinstance(plan,dict) or plan.get('kind')!=KIND or not title or not plan.get('palette'):
        return None
    base=_ground(plan['palette']).copy()
    ink=tuple(round(.18*v+190) for v in plan['palette'][2])
    ImageDraw.Draw(base).text((SIZE[0]//2,SIZE[1]//2),title,font=_font(64),fill=ink,anchor='mm')
    return base,dict(kind=SIGNOFF_KIND,qualifiedForDecode=False,holdSec=SIGNOFF_SEC,layers=[])



def sidebar_capture_points(step, clip, read_frame):
    """Authorize optional editorial cuts only from exact explicit same-take frames."""
    try:
        a=step["actions"]; proof=step["proof"]; rw=step["nativeSaveReadback"]
        bind=rw.get("cameraFrames")
        if not bind:return None # cached older original has no allowed cut
        t=clip["seconds"]; tags=clip["frameSources"]; pos=clip["times"]
        start,end=step["beginFrameIndex"],step["resultFrameIndex"]
        parts=("beforeSave","saved","reopened")
        if (step["resultKind"]!="native-note-sidebar" or rw.get("sameEntry") is not True or
            rw.get("sameBrowserContext") is not True or proof.get("independentReplays")!=2 or
            proof.get("separateReopenWitnesses")!=2 or proof.get("negativeHoverFocusDidNotProduceResult") is not True or
            proof.get("separateLiveReplayMatchedContinuousTake") is not True or
            set(bind)!=set(parts) or len(a)!=4 or
            [x["op"] for x in a]!=["fill","fill","local_note_sidebar_create","local_note_sidebar_readback"] or
            [x["setupOnly"] for x in a]!=[True,True,True,False] or
            not 0<=start<end<len(t)==len(tags)==len(pos) or
            len(t)>135 or pos[end]<=pos[start]):
            return None
        def rate(seconds):return (seconds-t[start])/(t[end]-t[start])
        def norm(k):return (pos[k]-pos[start])/(pos[end]-pos[start])
        actual=[x["atSec"] for x in a]
        stable=step["firstResultSec"]
        reopen=rw["reopenAtSec"]
        pre,saved,back=(bind[k]["index"] for k in parts)
        if not all(type(k) is int for k in (pre,saved,back)) or not start<pre<saved<back<end:return None
        if not (t[start]<actual[0]<actual[1]<t[pre]<actual[2]<t[saved]<reopen<t[back]<actual[3]<stable<=t[end]):
            return None
        if any(not math.isfinite(v) for v in (*actual,stable,reopen,*t,*pos)) or any(x>=y for x,y in zip(t,t[1:])):
            return None
        # Chronology and explicit screenshot hashes must both match the same
        # continuous ZIP. Do not derive a reload witness from nearby CDP pixels.
        from hashlib import sha256
        for k,i in zip(parts,(pre,saved,back)):
            e=bind[k]
            if (set(e)!={"index","sec","sha256"} or tags[i]!="screenshot" or e["sec"]!=t[i] or
                not re.fullmatch(r"[0-9a-f]{64}",e["sha256"]) or sha256(read_frame(i)).hexdigest()!=e["sha256"]):
                return None
        movement=[i for i in range(pre+1,saved+1) if actual[2]<t[i]<=t[saved]]
        after=[i for i in range(back+1,end+1) if actual[3]<t[i]<stable]
        verified=[i for i in range(back+1,end+1) if t[i]==stable and tags[i]=="screenshot"]
        if not movement or not after or len(verified)!=1:return None
        settle=verified[0]
        controls=[_safe_roi(x["nativeControlROI"]) for x in a]
        if not all(controls):return None
        return dict(schema="same-take-note-sidebar-camera/v1",
                    positions=[norm(i) for i in (pre,saved,back,settle)],
                    indices=[pre,saved,back,settle], actionPositions=[rate(x) for x in actual],
                    afterSave=norm(movement[0]),afterClick=norm(after[0]), controls=[list(roi) for roi in controls])
    except (KeyError,TypeError,IndexError,ValueError,ZeroDivisionError,OSError,OverflowError):
        return None


def sidebar_action(clip,row,plan,position,*,expected=None):
    """One intact native workspace; no zoom can lose bottom Save or sidebar."""
    q=row.get("noteSidebarCamera")
    if (not q or q!=clip.row.get("noteSidebarCamera") or not _compatible(row,clip) or
        row.get("actions")!=clip.row.get("actions") or plan.get("sourceSize") is None):
        raise ValueError("Unbound original save/reopen/select camera")
    im,index=clip.get(position)
    if im.size!=plan["sourceSize"] or expected is not None and index!=expected:
        raise ValueError("Sidebar action lost its exact original screenshot")
    crop,rect=_opening_placement(im.size,None,0)
    x,y,w,h=rect
    out=_opening_ground(plan["openingPalette"]).copy()
    out.paste(_view(im,crop,rect),(x,y))
    sw,sh=im.size
    return out,(position,(-x*sw/w,-y*sh/h,SIZE[0]*sw/w,SIZE[1]*sh/h))
