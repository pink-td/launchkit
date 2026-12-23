"""Verify a deterministic pattern in both native raster and raw camera pixels."""
import re
import hashlib
import io
import json
import math
from statistics import median

from tools import markup_proof as M

KIND='native-pixel-grid'
SCOPE='native-pixel-grid/v1'
OUTLINE='grid:outline'
ACCENT='grid:accent'


def _load_raster(x,w,h):
    raw=x.get('rgba')
    if not isinstance(raw,str) or len(raw)!=8*w*h or not re.fullmatch(r'[0-9a-f]+',raw):return None
    return bytes.fromhex(raw)


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)) or len(records)>120:return None
    f=[x for x in records if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(f)!=1:return None
    x=f[0];size=x.get('size'); box=M._rect(x.get('box')); stamp=x.get('stamp'); input_key=x.get('inputKey')
    if (not isinstance(size,(list,tuple)) or len(size)!=2 or any(type(v) is not int or not 8<=v<=96 for v in size) or
        not box or type(stamp) not in (float,int) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(input_key,str) or not M.KEY.fullmatch(input_key)):return None
    w,h=size; cw,ch=box[2]/w,box[3]/h
    if not 7.85<=cw<=16.15 or not 7.85<=ch<=16.15 or abs(cw-ch)>.65:return None
    data=_load_raster(x,w,h)
    if data is None:return None
    return (tuple(size),box,stamp,data,input_key)


def _digest(key,size,data):
    return hashlib.sha256(json.dumps([SCOPE,key,size],separators=(',',':')).encode('ascii')+b'\0'+data).hexdigest()


def _surface(s):
    if not isinstance(s,dict):return {}
    s=s.get('surface',s)
    return s if isinstance(s,dict) and s.get('kind')==KIND and s.get('scope')==SCOPE else {}


def state_at(records,surface):
    s=_surface(surface);k=s.get('key')
    if not isinstance(k,str) or not M.KEY.fullmatch(k):return None
    info=_rec(records,k)
    if not info or list(info[0])!=s.get('size') or info[4]!=s.get('inputKey',k):return None
    return _digest(k,info[0],info[3])


def _points(probe,size):
    from tools import native_pixel_grid as G
    return tuple(tuple(p) for p in G.cells(size,probe))


def _index(data,w,x,y):
    i=4*(y*w+x)
    return data[i:i+4]


def _changed(a,b,w):
    return {(i%w,i//w) for i in range(len(a)//4) if a[4*i:4*i+4]!=b[4*i:4*i+4]}


def _mark(key,size,coords,data):
    material=[(x,y,list(_index(data,size[0],x,y))) for x,y in sorted(coords)]
    return hashlib.sha256(json.dumps([SCOPE,key,size,material],separators=(',',':')).encode('ascii')).hexdigest()


def mark_at(records,surface):
    s=_surface(surface);key=s.get('key');probe=s.get('probe')
    if not isinstance(key,str) or not M.KEY.fullmatch(key) or probe not in (OUTLINE,ACCENT):return None
    v=_rec(records,key)
    if not v or list(v[0])!=s.get('size') or v[4]!=s.get('inputKey',key):return None
    try:return _mark(key,v[0],_points(probe,v[0]),v[3])
    except (ValueError,TypeError,IndexError):return None


def _frames(run):
    a=run.get('surfaceFrames')
    if a is None:
        a=run.get('frames')
        if not isinstance(a,(list,tuple)) or len(a)<3:return None
        a=(a[0],a[-2],a[-1])
    if not isinstance(a,(list,tuple)) or len(a)!=3:return None
    from PIL import Image
    out=[]; last=None
    for f in a:
        if (not isinstance(f,(list,tuple)) or len(f)!=2 or type(f[0]) not in (int,float) or not math.isfinite(f[0])
            or (last is not None and f[0]-last<.10) or not isinstance(f[1],bytes) or not 80<=len(f[1])<=5_000_000):return None
        last=f[0]
        with Image.open(io.BytesIO(f[1])) as im:
            if im.size!=(1600,1000) or im.format!='JPEG':return None
            out.append(im.convert('RGB'))
    return out


def _patch(im,box,size,point):
    w,h=size; x,y=point;bx,by,bw,bh=box
    px=math.floor(bx+(x+.5)*bw/w);py=math.floor(by+(y+.5)*bh/h)
    return tuple(im.getpixel((px+i,py+j)) for j in (-1,0,1) for i in (-1,0,1))


def _distance(a,b):
    return max(abs(x-y) for x,y in zip(a,b))


def _color(patch):
    return tuple(round(median(p[i] for p in patch)) for i in range(3))


def _roi(box,size,points):
    x,y,w,h=box; cw,ch=w/size[0],h/size[1]
    a=min(p[0] for p in points);b=min(p[1] for p in points)
    c=max(p[0] for p in points)+1;d=max(p[1] for p in points)+1
    return M._roi([(x+a*cw,y+b*ch,(c-a)*cw,(d-b)*ch)])


def verify(negative,one,two,plan,*,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=48 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');probe=p.get('value')
    key=row.get('pixelGridKey') if isinstance(row,dict) else None
    if (p.get('op')!='pixel_grid' or probe not in (OUTLINE,ACCENT) or not isinstance(key,str) or not M.KEY.fullmatch(key) or
        row.get('tag')!=KIND or row.get('type')!=KIND):return None,0
    input_key=row.get('pixelGridInputKey',key)
    if not isinstance(input_key,str) or not M.KEY.fullmatch(input_key):return None,0
    prev=_surface(prior)
    groups=[]; stamps=set(); base=after=None
    try:
        for k,run in enumerate((negative,one,two)):
            if not isinstance(run,dict) or not isinstance(run.get('surfaces'),(list,tuple)) or len(run['surfaces'])!=3:return None,0
            rs=[_rec(x,key) for x in run['surfaces']]
            if not all(rs) or rs[0][2] in stamps or any(x[2]!=rs[0][2] or x[4]!=input_key for x in rs):return None,0
            stamps.add(rs[0][2])
            if base is None:base=rs[0]
            if (rs[0][3]!=base[3] or any(q[0]!=base[0] or not M._near(q[1],base[1],1.5) for q in rs)):return None,0
            if not k:
                if any(q[3]!=base[3] for q in rs):return None,0
            else:
                if after is None:after=rs[1][3]
                if any(q[3]!=after for q in rs[1:]):return None,0
            frames=_frames(run)
            if not frames:return None,0
            groups.append((rs,frames))
        size,box,_,before,_=base
        w,h=size
        if not isinstance(row.get('pixelGridSize'),(tuple,list)) or tuple(row['pixelGridSize'])!=size:return None,0
        outline=set(_points(OUTLINE,size)); accent=set(_points(ACCENT,size))
        if (not 4<=len(outline)<=48 or not 1<=len(accent)<=16 or outline & accent or
            any(len(q)!=2 or not all(type(z) is int for z in q) or
                not (0<=q[0]<w and 0<=q[1]<h) for q in outline|accent)):return None,0
        chosen=outline if probe==OUTLINE else accent
        if probe==OUTLINE:
            from tools.native_pixel_grid import blank_grid
            if not blank_grid(size,before.hex()):return None,0
        if _changed(before,after,w)!=chosen:return None,0
        expected={_index(after,w,*q) for q in chosen}
        if len(expected)!=1:return None,0
        paint=next(iter(expected))
        if paint[3]<245:return None,0
        if probe==ACCENT:
            held={_index(before,w,*q) for q in outline}
            if len(held)!=1:return None,0
            held_color=next(iter(held))
            if held_color[3]<245 or _distance(held_color[:3],paint[:3])<27:return None,0
            for phases,frames in groups:
                for q in outline:
                    screen=[_color(_patch(img,v[1],size,q)) for v,img in zip(phases,frames)]
                    if any(_distance(z,held_color[:3])>34 for z in screen) or _distance(screen[0],screen[-1])>20:return None,0
            if prior is not None and (prev.get('probe')!=OUTLINE or prev.get('inputKey',key)!=input_key or prev.get('afterSig')!=_digest(key,size,before) or
                                     prev.get('markSig')!=_mark(key,size,outline,before)):return None,0
        scores=[]
        # All intended cells must be supported by the actual JPEG centers in
        # both independent captures, and the same matched hover must stay quiet.
        for q in chosen:
            local=[]
            no,shots=groups[0]
            idle=[_color(_patch(img,v[1],size,q)) for v,img in zip(no,shots)]
            noise=max(_distance(idle[0],z) for z in idle[1:])
            if noise>19:return None,0
            for phases,frames in groups[1:]:
                patches=[_patch(img,v[1],size,q) for v,img in zip(phases,frames)]
                old,early,late=map(_color,patches)
                if any(_distance(z,paint[:3])>34 for z in (early,late)) or _distance(early,late)>19:return None,0
                if min(_distance(old,early),_distance(old,late))<max(24,noise*2+10):return None,0
                diff=sum(_distance(a,b)>=20 and _distance(a,c)>=20 and _distance(b,c)<=28
                         for a,b,c in zip(*patches))
                if diff<6:return None,0
                local.append(diff)
            scores.append(min(local))
        # Probe unchanged logical cells as a coarse guard against a fake whole
        # canvas screen overlay, separately from exact backing equality.
        unchanged=[(x,y) for y in range(h) for x in range(w) if (x,y) not in chosen]
        points=unchanged[::max(1,len(unchanged)//36)][:42]
        for phases,frames in groups:
            moved=0
            for q in points:
                patch=[_color(_patch(img,b[1],size,q)) for b,img in zip(phases,frames)]
                if min(_distance(patch[0],patch[1]),_distance(patch[0],patch[2]))>=37:moved+=1
            if moved>max(2,len(points)//12):return None,0
        effect=_roi(box,size,chosen)
        roi=_roi(box,size,outline|accent) if probe==ACCENT else effect
        caption='Pixel outline drawn' if probe==OUTLINE else 'Pixel accents added'
        s=dict(kind=KIND,key=key,inputKey=input_key,scope=SCOPE,probe=probe,size=list(size),occupiedCells=[list(x) for x in sorted(chosen)],
               beforeSig=_digest(key,size,before),afterSig=_digest(key,size,after),markSig=_mark(key,size,chosen,after),
               targetROI=roi,resultROI=roi,literalText=False,persistenceProved=False)
        if probe==ACCENT:s['retainedOutlineMarkSig']=_mark(key,size,outline,after)
        return dict(surface=s,matched=[caption],visibleResult=caption,resultIsLiteralText=False,resultROI=roi,
                    targetROI=roi,effect=effect,region=roi,pixels=sum(scores),hoverUnchanged=True,independentReplays=2),sum(scores)
    except (ValueError,TypeError,OverflowError,OSError,IndexError):
        return None,0
