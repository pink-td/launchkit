"""Proof of a visibly created and extended native task interval."""
import hashlib
import io
import json
import math
import re
from statistics import median

from tools import markup_proof as M

KIND='native-interval-chart'
SCOPE='native-interval-chart/v2'
TITLE='Studio design review'
CREATE='interval:create'
EXTEND='interval:extend'
ROW_KEY=re.compile(r'[A-Za-z0-9_:. /-]{1,150}')
SAFE=re.compile(r'[^\x00-\x1f\x7f]{1,90}')


def _color(x):
    if isinstance(x,(tuple,list)) and len(x) in (3,4):
        return tuple(x[:3]) if all(type(v) is int and 0<=v<=255 for v in x[:3]) and (len(x)==3 or x[3]==255) else None
    if not isinstance(x,str):return None
    if re.fullmatch(r'#[0-9a-fA-F]{6}',x):return tuple(int(x[i:i+2],16) for i in (1,3,5))
    a=re.fullmatch(r'rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)',x,re.I)
    if a is None:a=re.fullmatch(r'rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*1(?:\.0+)?\s*\)',x,re.I)
    if not a:return None
    v=tuple(map(int,a.groups()))
    return v if all(0<=c<=255 for c in v) else None


def _layout_box(v):
    if (not isinstance(v,(tuple,list)) or len(v)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v)):return None
    x,y,w,h=v
    return tuple(v) if abs(x)<=40000 and abs(y)<=40000 and 4<=w<=40000 and 6<=h<=40000 else None


def _near_layout(a,b,tol=3):
    return bool(_layout_box(a) and _layout_box(b) and max(abs(x-y) for x,y in zip(a,b))<=tol)


def _visible_subject(row,chart):
    bar=row['bar'];clip=M._rect(row.get('box'));b=M._rect(bar.get('box'));l=M._rect(bar.get('labelBox'))
    return bool(bar.get('visible') is True and clip and b and l and
                all(M._inside(clip,z) and M._inside(chart,z) for z in (b,l)))


def _record(raw,key):
    if isinstance(raw,dict):raw=[raw]
    if not isinstance(raw,(list,tuple)) or len(raw)>120:return None
    hit=[x for x in raw if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(hit)!=1:return None
    r=hit[0]; box=M._rect(r.get('box')); stamp=r.get('stamp'); rows=r.get('rows')
    if (not box or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(rows,list) or len(rows)>32):return None
    keys=set(); names=set(); controls=set(); old=[]
    for x in rows:
        if not isinstance(x,dict):return None
        k=x.get('key');name=x.get('name'); control=x.get('nameControl'); start=x.get('start'); duration=x.get('duration');bar=x.get('bar')
        if (not isinstance(k,str) or not ROW_KEY.fullmatch(k) or k in keys or not isinstance(name,str) or
            not SAFE.fullmatch(name) or name.strip()!=name or name.casefold() in names or
            not isinstance(control,dict) or not isinstance(start,dict) or not isinstance(bar,dict) or
            type(duration) is not int or not 1<=duration<=365):return None
        ck=control.get('key'); cb=_layout_box(control.get('box')); rb=M._rect(x.get('box')); full=_layout_box(x.get('layoutBox',rb))
        bb=_layout_box(bar.get('box')); lb=_layout_box(bar.get('labelBox')); bk=bar.get('key')
        si=start.get('index'); display=start.get('display'); count=start.get('count',400)
        if (not isinstance(ck,str) or not ROW_KEY.fullmatch(ck) or ck in controls or not all((cb,rb,full,bb,lb)) or
            (bk is not None and (not isinstance(bk,str) or not ROW_KEY.fullmatch(bk))) or
            not M._inside(box,rb) or not M._inside(full,rb) or not M._inside(full,bb) or not M._inside(full,lb) or not M._inside(full,cb) or
            any(M._overlaps(rb,z) for z in old) or type(bar.get('visible')) is not bool or
            type(si) is not int or type(count) is not int or not 0<=si<count<=400 or not isinstance(display,str) or not SAFE.fullmatch(display) or
            _color(bar.get('color')) is None):return None
        keys.add(k);names.add(name.casefold());controls.add(ck);old.append(rb)
    return r


def _row_tuple(row):
    return [row['name'],row['start']['index'],row['start']['display'],row['duration']]


def _sig(r):
    return hashlib.sha256(json.dumps([SCOPE,r['key'],[_row_tuple(x) for x in r['rows']]],
                                     ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _surface(s):
    if not isinstance(s,dict):return {}
    v=s.get('surface',s)
    return v if isinstance(v,dict) and v.get('kind')==KIND and v.get('scope')==SCOPE else {}


def state_at(records,surface):
    s=_surface(surface);key=s.get('key')
    p=_record(records,key) if isinstance(key,str) and M.KEY.fullmatch(key) else None
    return _sig(p) if p else None


def _same(g,h,*,ids=True):
    gb,hb=g['bar'],h['bar']
    return ((not ids or (g['key'],g['nameControl']['key'],gb.get('key'))==(h['key'],h['nameControl']['key'],hb.get('key'))) and
            _row_tuple(g)==_row_tuple(h) and _color(gb['color'])==_color(hb['color']) and gb['visible']==hb['visible'] and
            all(_near_layout(a,b) for a,b in ((g['box'],h['box']),(gb['box'],hb['box']),(gb['labelBox'],hb['labelBox']),
                                             (g.get('layoutBox',g['box']),h.get('layoutBox',h['box'])),
                                             (g['nameControl']['box'],h['nameControl']['box']))))


def _named(p):
    items=[x for x in p['rows'] if x['name']==TITLE]
    return items[0] if len(items)==1 else None


def _label_link(old,new):
    a,b=(r['bar']['labelBox'] for r in (old,new));u,v=(r['bar']['box'] for r in (old,new))
    if M._inside(u,a) and M._inside(v,b) and M._near(a,b,4):return True
    gap=a[0]-u[0]-u[2]; next_gap=b[0]-v[0]-v[2]
    return (-2<=gap<=42 and -2<=next_gap<=42 and abs(next_gap-gap)<=3 and
            all(abs(a[i]-b[i])<=4 for i in (1,2,3)) and
            abs((a[1]+a[3]/2)-(u[1]+u[3]/2))<=max(12,u[3]/2) and
            abs((b[1]+b[3]/2)-(v[1]+v[3]/2))<=max(12,v[3]/2))


def _extend(old,new):
    a=old['bar']['box']; b=new['bar']['box']; n=old['duration']; m=new['duration']
    return (old['key']==new['key'] and old['nameControl']['key']==new['nameControl']['key'] and
            old['bar'].get('key')==new['bar'].get('key') and
            all(old['start'].get(k)==new['start'].get(k) for k in ('key','index','display','count')) and 1<=m-n<=30 and m<=n*3 and
            M._near(old['box'],new['box'],3) and _near_layout(old['nameControl']['box'],new['nameControl']['box']) and
            all(abs(a[i]-b[i])<=3 for i in (0,1,3)) and a[2]>=14 and b[2]-a[2]>=8 and
            abs(b[2]-a[2]*m/n)<=max(4,.10*(b[2]-a[2])) and
            _color(old['bar']['color'])==_color(new['bar']['color']))


def _frames(run):
    a=run.get('surfaceFrames')
    if a is None:
        a=run.get('frames')
        if not isinstance(a,(list,tuple)) or len(a)<3:return None
        a=(a[0],a[-2],a[-1])
    if not isinstance(a,(list,tuple)) or len(a)!=3:return None
    from PIL import Image
    out=[];last=None
    for f in a:
        if (not isinstance(f,(list,tuple)) or len(f)!=2 or type(f[0]) not in (int,float) or not math.isfinite(f[0]) or
            (last is not None and f[0]-last<.10) or not isinstance(f[1],bytes) or not 80<=len(f[1])<=5_000_000):return None
        last=f[0]
        with Image.open(io.BytesIO(f[1])) as im:
            if im.size!=(1600,1000) or im.format!='JPEG':return None
            out.append(im.convert('RGB'))
    return out


def _distance(a,b):
    return max(abs(x-y) for x,y in zip(a,b))


def _patch(im,cx,cy):
    x=round(cx);y=round(cy)
    if not 1<=x<=1598 or not 1<=y<=998:raise ValueError()
    z=[im.getpixel((x+i,y+j)) for i in (-1,0,1) for j in (-1,0,1)]
    return tuple(round(median(p[c] for p in z)) for c in range(3))


def _extension_lane(left, right, top, height, labels):
    # A right-aligned title can cover every standard fractional sample on a
    # short extension even though part of its new fill is visible. Preserve the
    # same 3x3 patch checks. Seek one column with two disjoint interior patches
    # clear of BOTH frames' label bounds, not samples on the reflowed text.
    ys=[round(top+height*f) for f in (.22,.78)]
    if ys[1]-ys[0]<4 or any(not top+2<=y<=top+height-2 for y in ys):
        return []
    options=[]
    for x in range(math.ceil(left+2),math.floor(right-2)+1):
        clearance=min(x-left,right-x)
        for y in ys:
            for a,b,w,h in labels:
                if b-2<=y<=b+h+2:
                    clearance=min(clearance,max(a-x,x-a-w))
        if clearance>2:
            options.append((clearance,x))
    if not options:return []
    _,x=max(options)
    return [(x,y) for y in ys]


def verify(negative,one,two,plan,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=20 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');probe=p.get('value')
    key=row.get('intervalChartKey') if isinstance(row,dict) else None
    if p.get('op')!='interval_task' or probe not in (CREATE,EXTEND) or not isinstance(key,str) or not M.KEY.fullmatch(key):return None,0
    intent=p.get('intervalIntent',row.get('intervalIntent'))
    if intent is not None and (not isinstance(intent,dict) or intent.get('name',TITLE)!=TITLE or
       any(k not in ('name','startIndex','duration') for k in intent) or
       any(type(intent[k]) is not int for k in ('startIndex','duration') if k in intent)):return None,0
    create=probe==CREATE; prev=_surface(prior)
    stamps=set();groups=[];baseline=finished=selected=None
    try:
        for i,g in enumerate((negative,one,two)):
            if not isinstance(g,dict) or not isinstance(g.get('surfaces'),(list,tuple)) or len(g['surfaces'])!=3:return None,0
            rs=[_record(x,key) for x in g['surfaces']]
            if not all(rs) or rs[0]['stamp'] in stamps or any(x['stamp']!=rs[0]['stamp'] for x in rs):return None,0
            stamps.add(rs[0]['stamp'])
            if baseline is None:baseline=rs[0]
            if _sig(baseline)!=_sig(rs[0]) or not all(_same(a,b,ids=False) for a,b in zip(baseline['rows'],rs[0]['rows'])):return None,0
            if any(not M._near(x['box'],baseline['box'],4,height=False) for x in rs):return None,0
            old=_named(rs[0])
            if create and old or not create and (not old or not _visible_subject(old,rs[0]['box'])):return None,0
            if prior is not None and (prev.get('probe')!=CREATE or prev.get('key')!=key or prev.get('afterSig')!=_sig(rs[0])):return None,0
            target=None
            for x in rs[1:]:
                new=_named(x)
                if i==0:
                    if _sig(x)!=_sig(rs[0]) or not all(_same(a,b) for a,b in zip(x['rows'],rs[0]['rows'])):return None,0
                    continue
                if not new or new.get('barLabel')!=TITLE or not _visible_subject(new,x['box']):return None,0
                if intent and any(intent[k]!=(new['start']['index'] if k=='startIndex' else new['duration'])
                                  for k in ('startIndex','duration') if k in intent):return None,0
                a=[q for q in rs[0]['rows'] if q['name']!=TITLE];b=[q for q in x['rows'] if q['name']!=TITLE]
                if len(a)!=len(b) or not all(_same(u,v) for u,v in zip(a,b)):return None,0
                if create:
                    if any(new['key']==q['key'] or new['nameControl']['key']==q['nameControl']['key'] for q in rs[0]['rows']):return None,0
                elif (rs[0]['rows'].index(old)!=x['rows'].index(new) or not _extend(old,new) or old.get('barLabel')!=TITLE or
                      not _label_link(old,new)):return None,0
                if target is None:target=new
                if not _same(target,new):return None,0
                if finished is None:finished=x;selected=new
                if (_sig(x)!=_sig(finished) or not _same(selected,new,ids=False) or
                    not M._near(selected['bar']['labelBox'],new['bar']['labelBox'],4)):return None,0
            fr=_frames(g)
            if not fr:return None,0
            groups.append(fr)
        box=M._rect(selected['bar']['box']);label=M._rect(selected['bar']['labelBox'])
        color=_color(selected['bar']['color'])
        a,b,w,h=box
        old_bar=_named(baseline)['bar']['box'] if not create else None
        old_label=_named(baseline)['bar']['labelBox'] if not create else label
        left=(old_bar[0]+old_bar[2]) if old_bar else a
        right=a+w
        if right-left<8:return None,0
        points=[(left+(right-left)*fraction,b+h*height) for fraction in (.28,.52,.76) for height in (.22,.78)]
        points=[(x,y) for x,y in points if not any(q[0]-2<=x<=q[0]+q[2]+2 and q[1]-2<=y<=q[1]+q[3]+2 for q in (label,old_label))]
        if len(points)<2 and old_bar:
            points=_extension_lane(left,right,b,h,(label,old_label))
        if len(points)<2:return None,0
        stable=0
        for x,y in points:
            ng=[_patch(f,x,y) for f in groups[0]]
            if max(_distance(ng[0],z) for z in ng[1:])>23:continue
            if all((lambda z:max(_distance(q,color) for q in z[1:])<=43 and _distance(z[1],z[2])<=22 and
                          min(_distance(z[0],q) for q in z[1:])>=28)([_patch(f,x,y) for f in fr]) for fr in groups[1:]):
                stable+=1
        if stable<max(2,math.ceil(len(points)*.67)):return None,0
        lneg=[M._crop(f.convert('L'),old_label) for f in groups[0]]
        if not create:
            neg_masks=[M._glyph(f) for f in lneg]
            if any(q is None for q in neg_masks) or min(M._jaccard(neg_masks[0],q) for q in neg_masks[1:])<.69:return None,0
        masks=[]; label_changes=[]
        for fr in groups[1:]:
            old,early,late=[M._crop(f.convert('L'),b) for f,b in zip(fr,(old_label,label,label))]
            local=[M._glyph(q) for q in (old,early,late)]; q,r=local[1:]
            if q is None or r is None or M._jaccard(q,r)<.72:return None,0
            masks.append(r)
            if create:
                diff=min(M._delta(old,z) for z in (early,late))
                if diff<max(32,3*max(M._delta(lneg[0],z) for z in lneg[1:])+20) or local[0] is not None and M._jaccard(local[0],r)>.62:return None,0
                label_changes.append(diff)
            elif local[0] is None or M._jaccard(local[0],r)<.63:return None,0
        if M._jaccard(*masks)<.69:return None,0
        pixels=stable*9+(min(label_changes) if label_changes else 0)
        roi=M._roi([box,label]);bar_roi=M._roi([box]); label_roi=M._roi([label]); effect=M._roi([(left,b,right-left,h)])
        s=dict(kind=KIND,key=key,scope=SCOPE,probe=probe,name=TITLE,startIndex=selected['start']['index'],
               duration=selected['duration'],beforeSig=_sig(baseline),afterSig=_sig(finished),barROI=bar_roi,labelROI=label_roi,
               resultROI=roi,literalText=False,persistenceProved=False)
        name='Named task placed on timeline' if create else 'The same named task interval extended'
        return dict(surface=s,matched=[name],visibleResult=name,resultIsLiteralText=False,pixels=pixels,
                    resultROI=roi,targetROI=roi,effect=effect,region=roi,hoverUnchanged=True,independentReplays=2),pixels
    except (ValueError,TypeError,OverflowError,OSError,KeyError,IndexError):
        return None,0
