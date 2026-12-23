"""Repeatable native color-palette invariants without requiring identical RNG outputs."""
import hashlib
import io
import json
import math
import re

from tools import markup_proof as M

KIND='native-palette'
SCOPE='native-palette/v1'
GENERATE='palette:generate'
RESIZE='palette:resize'
KEY=re.compile(r'[A-Za-z0-9._:/ -]{1,140}')
HEX=re.compile(r'#[0-9a-fA-F]{6}')


def _hash(*v):
    return hashlib.sha256(json.dumps(v,ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _size(d):
    if not isinstance(d,dict) or not isinstance(d.get('key'),str) or not KEY.fullmatch(d['key']) or not M._rect(d.get('box')):return None
    lo,hi,step,n=(d.get(k) for k in ('min','max','step','value'))
    if not all(type(z) is int for z in (lo,hi,step,n)) or not 2<=lo<=n<=hi<=16 or not 1<=step<=4 or (n-lo)%step:return None
    return lo,hi,step,n


def _record(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)) or len(records)>120:return None
    f=[x for x in records if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(f)!=1:return None
    x=f[0]; box=M._rect(x.get('box')); stamp=x.get('stamp'); es=x.get('entries'); gen=x.get('generate'); size=x.get('size')
    if (not box or type(stamp) not in (float,int) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(es,list) or not 2<=len(es)<=16 or not isinstance(gen,dict) or
        not isinstance(gen.get('key'),str) or not KEY.fullmatch(gen['key']) or not M._rect(gen.get('box')) or
        not isinstance(gen.get('label'),str) or not 1<=len(gen['label'])<=75 or not _size(size) or size['value']!=len(es) or
        not isinstance(size.get('label'),str) or not 1<=len(size['label'])<=75 or gen['key']==size['key']):return None
    fixed=size.get('mode')=='observed-fixed-count'
    if (gen['key']==key or (fixed and (size['key']!=key or M._rect(size['box'])!=box or
            size.get('label')!='Observed swatch count' or not 3<=size['value']<=8 or
            size['min']!=size['max'] or size['step']!=1)) or
            (not fixed and ('mode' in size or size['key']==key or size['min']==size['max']))):return None
    keys={key,gen['key'],size['key']}; actual=[]; places=[]
    for e in es:
        if not isinstance(e,dict):return None
        k=e.get('key'); text=e.get('hex'); rgb=e.get('rgb')
        b, sb, lb=(M._rect(e.get(z)) for z in ('box','sampleBox','labelBox'))
        if (not isinstance(k,str) or not KEY.fullmatch(k) or k in keys or not isinstance(text,str) or not HEX.fullmatch(text) or
            not isinstance(rgb,(tuple,list)) or len(rgb)!=3 or any(type(n) is not int or not 0<=n<=255 for n in rgb) or
            text[1:].lower()!=''.join('%02x'%q for q in rgb) or not all((b,sb,lb)) or
            not M._inside(box,b) or not M._inside(b,sb) or not M._inside(b,lb) or min(sb[2:])<12 or
            any(M._overlaps(b,q) for q in places) or any(M._overlaps(b,M._rect(q['box'])) for q in ((gen,) if fixed else (gen,size)))):return None
        keys.add(k);places.append(b);actual.append(text.lower())
    if len(set(actual))<2:return None
    return x


def _colors(p):
    return tuple(e['hex'].lower() for e in p['entries'])


def _identity(p):
    g,s=p['generate'],p['size']
    return (p['key'],g['key'],g['label'],s['key'],s['label'],s['min'],s['max'],s['step'])


def _state(p):
    return _hash(SCOPE,_identity(p),p['size']['value'],_colors(p))


def _claim_state(p):
    return _hash(SCOPE,'structural-state',_identity(p),p['size']['value'])


def _claim(op,before,after):
    return _hash(SCOPE,'operation',op,before,after)


def _surface(e):
    if not isinstance(e,dict):return {}
    s=e.get('surface',e)
    return s if isinstance(s,dict) and s.get('kind')==KIND and s.get('scope')==SCOPE else {}


def _view(records,surface):
    s=_surface(surface);k=s.get('key')
    return _record(records,k) if isinstance(k,str) and KEY.fullmatch(k) else None


def state_at(records,surface):
    p=_view(records,surface)
    return _state(p) if p else None


def claim_at(records,surface):
    """Semantic layout/count only; a still cannot certify regeneration."""
    p=_view(records,surface)
    return _claim_state(p) if p else None


def _triple(run,k):
    if not isinstance(run,dict) or not isinstance(run.get('surfaces'),(list,tuple)) or len(run['surfaces'])!=3:return None
    r=[_record(v,k) for v in run['surfaces']]
    if not all(r) or any(z['stamp']!=r[0]['stamp'] or _identity(z)!=_identity(r[0]) for z in r):return None
    if any(not M._near(z['box'],r[0]['box'],7,height=False) or
           not M._near(z['generate']['box'],r[0]['generate']['box'],5) or
           not M._near(z['size']['box'],r[0]['size']['box'],5) for z in r):return None
    return r


def _same_slots(a,b,ids):
    if len(a['entries'])!=len(b['entries']):return False
    return all((not ids or x['key']==y['key']) and
               all(M._near(x[u],y[u],5) for u in ('box','sampleBox','labelBox')) for x,y in zip(a['entries'],b['entries']))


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


def _points(e):
    x,y,w,h=e['sampleBox'];l,t,u,v=e['labelBox']
    return [(round(x+w*a),round(y+h*b)) for a in (.16,.31,.47,.63,.79,.9) for b in (.16,.36,.56,.76,.88)
            if not (l-2<=x+w*a<=l+u+2 and t-2<=y+h*b<=t+v+2)]


def _paint_frames(frames,records):
    for im,p in zip(frames,records):
        for e in p['entries']:
            points=_points(e)
            if len(points)<12:return False
            native=sum(_distance(im.getpixel(q),e['rgb'])<=31 for q in points)
            if native*5<len(points)*4:return False
    return True


def _literal_glyphs(frames,records,min_count=2):
    late=records[-1]; early=records[1]; count=0
    for a,b in zip(early['entries'],late['entries']):
        u=M._glyph(M._crop(frames[1].convert('L'),a['labelBox']))
        v=M._glyph(M._crop(frames[2].convert('L'),b['labelBox']))
        if u is not None and v is not None and M._jaccard(u,v)>=.73:count+=1
    return count>=min_count


def _whole_palette(record,other,records,other_records,runs):
    # Random palettes need not have the same RGB across sessions. Each label
    # and its adjacent colour must be real in both independent recordings.
    for target,history,run in zip((record,other),(records,other_records),runs):
        entries=target['entries']
        if not 3<=len(entries)<=12 or len(set(_colors(target)))!=len(entries):return {}
        if any(M._overlaps(M._rect(e['sampleBox']),M._rect(e['labelBox'])) for e in entries):return {}
        frames=_frames(run)
        if not frames or not _literal_glyphs(frames,history,min_count=len(entries)):return {}
    es=record['entries']
    colors=[e['sampleBox'] for e in es];labels=[e['labelBox'] for e in es]
    def span(rects):
        l=min(r[0] for r in rects);t=min(r[1] for r in rects)
        r=max(r[0]+r[2] for r in rects);b=max(r[1]+r[3] for r in rects)
        return [l,t,r-l,b-t]
    if M._overlaps(span(colors),span(labels)):return {}
    return dict(colorROI=M._roi(colors),allNativeHexLabelsIndependentlyPainted=True,
                swatchWitnesses=[dict(hex=e['hex'].lower(),colorROI=M._roi([e['sampleBox']]),
                                      labelROI=M._roi([e['labelBox']])) for e in es])


def _visual_change(frames,records,probe):
    a,b,c=frames
    start,_,end=records
    changes=0
    if probe==GENERATE:
        confirmed=0
        for old,new in zip(start['entries'],end['entries']):
            if _distance(old['rgb'],new['rgb'])<24:continue
            qs=_points(new)
            hits=sum(min(_distance(a.getpixel(q),b.getpixel(q)),_distance(a.getpixel(q),c.getpixel(q)))>=23 and
                     _distance(b.getpixel(q),c.getpixel(q))<=27 for q in qs)
            if hits>=max(10,.55*len(qs)):
                changes+=hits
                confirmed+=1
        return changes if confirmed>=2 else 0
    ps=set(q for p in (start,end) for e in p['entries'] for q in _points(e))
    return sum(min(_distance(a.getpixel(q),b.getpixel(q)),_distance(a.getpixel(q),c.getpixel(q)))>=24 and
               _distance(b.getpixel(q),c.getpixel(q))<=27 for q in ps)


def _positive(run,key,probe,desired):
    records=_triple(run,key)
    if not records:return None
    a,b,c=records
    if _state(b)!=_state(c) or not _same_slots(b,c,True) or _state(a)==_state(c):return None
    old,new=a['size']['value'],c['size']['value']
    if probe==GENERATE:
        if old!=new or not _same_slots(a,c,True) or sum(_distance(x['rgb'],y['rgb'])>=24 for x,y in zip(a['entries'],c['entries']))<2:return None
    elif not (old!=new==desired and 1<=abs(old-new)<=8):
        return None
    fr=_frames(run)
    if not fr or not _paint_frames(fr,records) or not _literal_glyphs(fr,records):return None
    changed=_visual_change(fr,records,probe)
    if changed<(20 if probe==GENERATE else 16):return None
    return records,changed


def claim_replay(run,surface):
    """Camera-bound verification of the already independently calibrated action."""
    s=_surface(surface);k=s.get('key');op=s.get('probe')
    if not isinstance(k,str) or not KEY.fullmatch(k) or op not in (GENERATE,RESIZE):return None
    try:
        positive=_positive(run,k,op,s.get('count'))
        if not positive:return None
        a,_,c=positive[0];before=_claim_state(a);after=_claim_state(c)
        claim=_claim(op,before,after)
        roi=M._roi([e['box'] for e in c['entries']]); expected=s.get('resultROI')
        if not isinstance(expected,(tuple,list)) or len(expected)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in expected) or max(abs(x-y) for x,y in zip(expected,roi))>.015:return None
        return claim if before==s.get('beforeClaimSig') and after==s.get('claimStateSig') and claim==s.get('claimSig') else None
    except (ValueError,TypeError,KeyError,OverflowError,OSError,IndexError):
        return None


def verify(negative,one,two,plan,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=12 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');op=p.get('value')
    k=row.get('paletteKey') if isinstance(row,dict) else None
    if p.get('op')!='palette_step' or op not in (GENERATE,RESIZE) or not isinstance(k,str) or not KEY.fullmatch(k):return None,0
    intent=p.get('paletteIntent',row.get('paletteIntent')); desired=intent.get('count') if isinstance(intent,dict) else None
    if op==RESIZE and (type(desired) is not int or not 2<=desired<=16):return None,0
    try:
        n=_triple(negative,k);nf=_frames(negative)
        if (not n or not nf or any(_state(x)!=_state(n[0]) or not _same_slots(n[0],x,True) for x in n[1:]) or
            not _paint_frames(nf,n)):return None,0
        if _visual_change(nf,n,RESIZE)>=12:return None,0
        pos=[_positive(z,k,op,desired) for z in (one,two)]
        if not all(pos):return None,0
        (a,_,b),score=pos[0];(c,_,d),second=pos[1]
        if (len({n[0]['stamp'],a['stamp'],c['stamp']})!=3 or _claim_state(a)!=_claim_state(c) or
            _claim_state(a)!=_claim_state(n[0]) or _claim_state(b)!=_claim_state(d) or _colors(b)==_colors(d) or
            not _same_slots(a,c,False) or not _same_slots(a,n[0],False) or not _same_slots(b,d,False)):return None,0
        before=_claim_state(a);after=_claim_state(b);prev=_surface(prior)
        if prior is not None and (prev.get('key')!=k or prev.get('claimStateSig')!=before):return None,0
        roi=M._roi([e['box'] for e in b['entries']])
        label=M._roi([e['labelBox'] for e in b['entries']])
        s=dict(kind=KIND,key=k,scope=SCOPE,probe=op,beforeSig=_state(a),afterSig=_state(b),
               beforeClaimSig=before,claimStateSig=after,claimSig=_claim(op,before,after),
               beforeCount=a['size']['value'],count=b['size']['value'],
               sourceStamp=a['stamp'],literalText=False,observedNativeColors=list(_colors(b)),
               resultROI=roi,labelROI=label,persistenceProved=False)
        if op==GENERATE:
            s.update(_whole_palette(b,d,pos[0][0],pos[1][0],(one,two)))
        message='New native colors generated' if op==GENERATE else 'Native palette resized to '+str(s['count'])+' swatches'
        n=min(score,second)
        return dict(surface=s,matched=[message],visibleResult=message,resultIsLiteralText=False,
                    resultROI=roi,targetROI=roi,effect=roi,region=roi,pixels=n,independentReplays=2,hoverUnchanged=True),n
    except (ValueError,TypeError,KeyError,OverflowError,OSError,IndexError):
        return None,0
