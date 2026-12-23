"""A static native terminal outcome, not a title-card or fabricated product UI."""
from __future__ import annotations

from functools import lru_cache
import math
import re

from PIL import Image, ImageDraw

from backend.cinema.comparison_lens import _bbox_px, _crop, _record, _union_roi, _view
from backend.cinema.default_native_hook import _binding, _meaningful_delta, _safe_roi
from backend.cinema.launch_art import _font

KIND = 'native-complete-workflow-ending'
HOLD_SEC = 3.0
SIZE = (1920, 1080)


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


def _palette(image, roi):
    # Downsample only to measure real UI color; blurred product shapes are
    # not composited as substitute footage or fake backgrounds.
    small=image.convert('RGB').resize((32,18),Image.Resampling.BOX)
    result=_bbox_px(roi,small.size)
    samples=[small.getpixel((x,y)) for y in range(0,18,2) for x in range(0,32,2)
             if not(result[0]<=x+.5<=result[2] and result[1]<=y+.5<=result[3])]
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


def _identity(row):
    return _safe_roi(row.get('verifiedIdentityROI')) if row.get('identityVerified') is True else None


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
            if combined and sc(combined)>=sc(placement)*.78:
                placement=combined
            else:
                identity=None
        crop,rect=placement
        return dict(kind=KIND,sourceBinding=source,sourceSize=after.size,sourceResultROI=result,
                    identityROI=identity,crop=crop,rect=rect,palette=_palette(after,result),holdSec=HOLD_SEC)
    except (ArithmeticError,TypeError,ValueError,OSError,KeyError):
        return None


def _title(value):
    if not isinstance(value,str):return ''
    value=' '.join(value.split())
    if len(value)>34 or not re.fullmatch(r"[\w][\w .+&'()\-]{0,33}",value,re.UNICODE):
        return ''
    return value


def frame(clip,row,plan,u,product=''):
    """Return the same legible native terminal frame at any point in the hold."""
    basis=_compatible(row,clip)
    if (not basis or not isinstance(plan,dict) or plan.get('kind')!=KIND
            or plan.get('sourceBinding')!=basis[0] or plan.get('sourceResultROI')!=basis[1]):
        raise ValueError('unbound complete workflow ending')
    image,fr=clip.get(1)
    if fr!=basis[0][3] or image.size!=plan.get('sourceSize'):
        raise ValueError('native terminal frame changed')
    identity=plan.get('identityROI')
    if identity and (identity!=_identity(row) or identity!=_identity(clip.row)):
        raise ValueError('native identity binding changed')
    expected=_placement(image.size,basis[1],identity)
    if expected!=(plan.get('crop'),plan.get('rect')):
        raise ValueError('native terminal crop was altered')
    crop,rect=expected
    layer=_record(image,0,row,fr,crop,rect,1.,result=basis[1])
    if not layer['resultROI']:
        raise ValueError('native terminal proof region was lost')
    identity_layer=_record(image,0,row,fr,crop,rect,1.,result=identity) if identity else None
    if identity and not identity_layer['resultROI']:
        raise ValueError('native terminal identity region was lost')
    base=_ground(plan['palette']).copy()
    x,y,w,h=rect
    base.paste(_view(image,crop,rect),(x,y))
    title=_title(product)
    if title:
        # Both label and contrast are outside the genuine UI rectangle.
        tone=tuple(round(.17*v+191) for v in plan['palette'][2])
        ImageDraw.Draw(base).text((x+w//2,y+h+29),title,font=_font(26),fill=tone,anchor='mt')
    return base,dict(kind=KIND,qualifiedForDecode=True,holdSec=HOLD_SEC,layers=[layer],identityLayer=identity_layer)
