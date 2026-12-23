"""Evidence for one actual translated native horizontal box shadow."""
from decimal import Decimal
import hashlib
import json
import math
import re
from statistics import median

from tools import markup_proof as M
from tools.native_palette_proof import _frames

KIND='native-box-shadow'
SCOPE='native-box-shadow/v1'
OP='shadow_step'
FIRST='shadow:first'
CONTRAST='shadow:contrast'
KEY=re.compile(r'[A-Za-z0-9._:/ -]{1,150}')
NUMBER=r'[+-]?(?:(?:0|[1-9][0-9]{0,3})(?:\.[0-9]{1,4})?|\.[0-9]{1,4})'
NUM=re.compile(NUMBER)
COL=re.compile(r'rgba?\(\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})(?:\s*,\s*('+NUMBER+r'))?\s*\)',re.I)
X_LABEL=re.compile(r'(?:x(?:[- ]axis)?(?: offset)?|(?:horizontal|x) (?:shadow )?offset(?: \(px\))?)',re.I)


def _n(x):
    if type(x) in (int,float):x=str(x)
    return Decimal(x) if isinstance(x,str) and NUM.fullmatch(x) else None


def _shadow(parts):
    if not isinstance(parts,(tuple,list)) or len(parts)!=8:return None
    vals=tuple(map(_n,parts))
    if None in vals:return None
    x,y,blur,spread,r,g,b,a=vals
    if (max(abs(x),abs(y))>130 or not 0<=blur<=48 or not -16<=spread<=30 or not Decimal('.14')<=a<=Decimal('.92') or
        any(not 0<=v<=255 or v!=int(v) for v in (r,g,b))):return None
    return vals


def _css(s):
    if not isinstance(s,str) or not 15<=len(s)<=145:return None
    raw=re.sub(r'^box-shadow\s*:\s*','',s.strip(),count=1,flags=re.I).removesuffix(';').strip()
    match=COL.search(raw)
    if not match or match.start()!=0 and match.end()!=len(raw):return None
    coords=(raw[match.end():] if match.start()==0 else raw[:match.start()]).strip().split()
    if not 2<=len(coords)<=4 or any(not q.endswith('px') and q!='0' for q in coords):return None
    nums=[q.removesuffix('px') for q in coords]+['0']*(4-len(coords))
    return _shadow([*nums,*match.groups()[:3],match.group(4) or '1'])


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(tuple,list)) or len(records)>120:return None
    found=[q for q in records if isinstance(q,dict) and q.get('kind')==KIND and q.get('key')==key]
    if len(found)!=1:return None
    p=found[0];outer=M._rect(p.get('box')); preview=M._rect(p.get('previewBox')); stamp=p.get('stamp')
    if not outer or not preview or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0:return None
    r,t,o=(p.get(k) for k in ('range','target','result'))
    if not all(isinstance(q,dict) for q in (r,t,o)):return None
    ids=(key,r.get('key'),t.get('key'),o.get('key'))
    if not all(isinstance(v,str) and KEY.fullmatch(v) for v in ids) or len(set(ids))!=4:return None
    label=r.get('label')
    if not isinstance(label,str) or not X_LABEL.fullmatch(label.strip()):return None
    rb,core,paint,ob,text=(M._rect(v) for v in (r.get('box'),t.get('box'),t.get('paintBox'),o.get('box'),o.get('textBox')))
    if (not all((rb,core,paint,ob,text)) or min(core[2:])<36 or min(paint[2:])<100 or max(paint[2:])>1000 or
        not M._inside(paint,core) or not M._inside(preview,paint) or not M._inside(ob,text) or
        not all(M._inside(outer,b) for b in (rb,preview,ob)) or
        any(M._overlaps(a,b) for a,b in ((rb,paint),(rb,ob),(paint,ob)))):return None
    lo,hi,step,value=map(_n,(r.get('min'),r.get('max'),r.get('step'),r.get('value')))
    shadow=_shadow(t.get('shadow'))
    if (None in (lo,hi,step,value) or not -130<=lo<=value<=hi<=130 or not 0<step<=hi-lo or (value-lo)%step or
        not shadow or shadow[0]!=value or shadow!=_shadow(o.get('shadow')) or shadow!=_css(o.get('value'))):return None
    return p


def _id(p):
    r=p['range']
    return (p['key'],r['key'],r['label'],tuple(str(_n(r[x]).normalize()) for x in ('min','max','step')),
            p['target']['key'],p['result']['key'])


def _sig(p):
    data=[SCOPE,_id(p),[str(v.normalize()) for v in _shadow(p['target']['shadow'])],p['result']['value']]
    return hashlib.sha256(json.dumps(data,ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _surface(e):
    if not isinstance(e,dict):return {}
    s=e.get('surface',e)
    return s if isinstance(s,dict) and s.get('kind')==KIND and s.get('scope')==SCOPE else {}


def state_at(records,surface):
    s=_surface(surface);key=s.get('key')
    p=_rec(records,key) if isinstance(key,str) and KEY.fullmatch(key) else None
    if not p or any(p[x]['key']!=s.get(x+'Key') for x in ('range','target','result')):return None
    return _sig(p)


def _receipt(run,key,probe,stamp,control,old,new,target):
    r=run.get('shadowReceipt')
    return (isinstance(r,dict) and r.get('sameDocument') is True and r.get('control') is control and
            type(r.get('stamp')) in (int,float) and r['stamp']==stamp and r.get('key')==key and r.get('phase')==probe and
            _n(r.get('oldX'))==old and _n(r.get('newX'))==new and _n(r.get('wantedX'))==target)


def _dist(a,b):
    return max(abs(x-y) for x,y in zip(a,b))


def _patch(im,x,y):
    x=round(x);y=round(y)
    if not 1<=x<1599 or not 1<=y<999:raise ValueError()
    z=[im.getpixel((x+i,y+j)) for j in (-1,0,1) for i in (-1,0,1)]
    return tuple(round(median(q[c] for q in z)) for c in range(3))


def _within(b,x,y,pad):
    return b[0]+pad<=x<=b[0]+b[2]-pad and b[1]+pad<=y<=b[1]+b[3]-pad


def _contrast(im,x,y,base,direction,den):
    p=_patch(im,x,y)
    t=sum((u-v)*d for u,v,d in zip(p,base,direction))/den
    if max(abs((u-v)-t*d) for u,v,d in zip(p,base,direction))>19:return None
    return t


def _strip_check(groups,core,paint,shadow,dx):
    x,y,w,h=core; a,b,c,d=paint
    margins=[(a+c*u,b+d*v) for u in (.05,.95) for v in (.07,.93)]
    centers=[(x+w*u,y+h*v) for u in (.25,.5,.75) for v in (.24,.5,.76)]
    image0=groups[0][1][0]
    papers=[_patch(image0,*q) for q in margins]; paper=tuple(round(median(q[i] for q in papers)) for i in range(3))
    originals=[_patch(image0,*q) for q in centers]
    if any(_dist(z,paper)>8 for z in papers) or max(_dist(z,paper) for z in originals)<28:return 0,None
    for _,fr in groups:
        for im in fr:
            if (any(_dist(_patch(im,*q),paper)>10 for q in margins) or
                any(_dist(_patch(im,*q),z)>12 for q,z in zip(centers,originals))):return 0,None
    direct=tuple(float(c)-v for c,v in zip(shadow[4:7],paper));den=sum(z*z for z in direct)
    if den<55**2:return 0,None
    reach=max(12,min(100,int(float(abs(shadow[0])+abs(shadow[3]))+abs(dx)+1.35*float(shadow[2])+9)))
    ys=max(b+4,y-reach); ye=min(b+d-4,y+h+reach)
    xs=max(a+4,x-reach); xe=min(a+c-4,x+w+reach)
    domain=[(i,j) for j in range(math.ceil(ys),math.floor(ye)+1,4) for i in range(math.ceil(xs),math.floor(xe)+1,4)
            if all(_within(paint,q,j,4) and not _within(core,q,j,-3) for q in (i-dx,i,i+dx))]
    if len(domain)<60:return 0,None
    control=groups[0][1]
    stats=[]; seen_pts=[]
    for _,frames in groups[1:]:
        old=frames[0]; actual=[]
        for im in frames[1:]:
            e=[]; gains=[];losses=[]
            for i,j in domain:
                q=_contrast(im,i,j,paper,direct,den)
                ref=[_contrast(old,x0,j,paper,direct,den) for x0 in (i-dx,i,i+dx)]
                if q is None or any(t is None for t in ref):continue
                if max(q,*ref)<.085 or max(q,*ref)>float(shadow[-1])+.13:continue
                cv=[_contrast(z,i,j,paper,direct,den) for z in control]
                if any(u is None for u in cv) or max(abs(u-cv[0]) for u in cv[1:])>.065:continue
                e.append(tuple(abs(q-r) for r in ref))
                if abs(q-ref[0])<=.07:
                    if q-ref[1]>.09:gains.append((i,j))
                    if ref[1]-q>.09:losses.append((i,j))
            if len(e)<24 or min(len(gains),len(losses))<7:return 0,None
            shifted,stationary,opposite=[sum(v)/len(e) for v in zip(*e)]
            if (shifted>.070 or shifted>=.58*min(stationary,opposite) or
                min(stationary,opposite)-shifted<.027 or
                (median(i for i,_ in gains)-median(i for i,_ in losses))*dx<=0):return 0,None
            actual.append((set(gains),set(losses))); seen_pts.extend(gains)
        for u,v in zip(actual[0],actual[1]):
            if len(u&v)<max(5,.62*max(len(u),len(v))):return 0,None
        stats.append(sum(len(u&v) for u,v in zip(actual[0],actual[1])))
    if not seen_pts:return 0,None
    x0=min(x for x,_ in seen_pts)-2;y0=min(y for _,y in seen_pts)-2
    x1=max(x for x,_ in seen_pts)+2;y1=max(y for _,y in seen_pts)+2
    return min(stats),M._roi([(x0,y0,x1-x0,y1-y0)])


def verify(negative,one,two,plan,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=8 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');key=row.get('shadowKey') if isinstance(row,dict) else None; probe=p.get('value')
    prev=_surface(prior)
    if (p.get('op')!=OP or probe not in (FIRST,CONTRAST) or not isinstance(key,str) or not KEY.fullmatch(key) or
        (prior is not None if probe==FIRST else prev.get('probe')!=FIRST)):return None,0
    stamps=set();groups=[];base=end=None
    try:
        for k,r in enumerate((negative,one,two)):
            if not isinstance(r,dict) or not isinstance(r.get('surfaces'),(tuple,list)) or len(r['surfaces'])!=3:return None,0
            v=[_rec(q,key) for q in r['surfaces']]
            if not all(v) or v[0]['stamp'] in stamps or any(x['stamp']!=v[0]['stamp'] for x in v):return None,0
            stamps.add(v[0]['stamp'])
            if base is None:base=v[0]
            old=_shadow(base['target']['shadow'])
            now=_shadow(v[-1]['target']['shadow'])
            receipt=r.get('shadowReceipt')
            want=_n(receipt.get('wantedX')) if isinstance(receipt,dict) else None
            lo,hi=(_n(base['range'][x]) for x in ('min','max'))
            if want not in (lo,hi) or want==old[0] or not _receipt(r,key,probe,v[0]['stamp'],k==0,old[0],now[0],want):return None,0
            if (any(_id(x)!=_id(base) or not all(M._near(t,u,3) for t,u in (
                (x['box'],base['box']),(x['previewBox'],base['previewBox']),
                (x['range']['box'],base['range']['box']),(x['target']['box'],base['target']['box']),
                (x['target']['paintBox'],base['target']['paintBox']),(x['result']['box'],base['result']['box']))) for x in v) or
                _sig(v[0])!=_sig(base)):return None,0
            if not k:
                if any(_sig(q)!=_sig(base) for q in v):return None,0
                intended=want
            else:
                if end is None:end=v[1]
                if (want!=intended or now[0]!=want or now[1:]!=old[1:] or
                    any(_sig(x)!=_sig(end) or not M._near(x['result']['textBox'],end['result']['textBox'],4) for x in v[1:])):return None,0
            fr=_frames(r)
            if not fr:return None,0
            groups.append((v,fr))
        if prev and (prev.get('key')!=key or prev.get('afterSig')!=_sig(base)):return None,0
        current=_shadow(end['target']['shadow']); old=_shadow(base['target']['shadow']); move=current[0]-old[0]
        if move!=int(move) or not 6<=abs(move)<=95:return None,0
        # Every original CSS output independently shows native glyphs, not merely
        # the model/readout, before and after the calibrated single gesture.
        ob=base['result']['textBox'];nb=end['result']['textBox']; masks=[]; changes=[]
        control=[M._crop(im.convert('L'),nb) for im in groups[0][1]]
        noise=max(M._delta(control[0],v) for v in control[1:])
        held=[M._glyph(M._crop(im.convert('L'),ob)) for im in groups[0][1]]
        if not all(held) or min(M._jaccard(held[0],q) for q in held[1:])<.68:return None,0
        for v,fr in groups[1:]:
            g=[M._glyph(M._crop(im.convert('L'),q['result']['textBox'])) for q,im in zip(v,fr)]
            z=[M._crop(im.convert('L'),nb) for im in fr]; dd=min(M._delta(z[0],q) for q in z[1:])
            if not all(g) or M._jaccard(g[0],held[0])<.66 or M._jaccard(g[1],g[2])<.72 or dd<max(14,noise*3+10):
                return None,0
            masks.append(g[-1]);changes.append(dd)
        if M._jaccard(*masks)<.70:return None,0
        pixels,effect=_strip_check(groups,base['target']['box'],base['target']['paintBox'],old,int(move))
        if not pixels:return None,0
        paint=M._roi([end['target']['paintBox']]); css=M._roi([nb]); roi=M._roi([end['target']['paintBox'],nb])
        s=dict(kind=KIND,key=key,scope=SCOPE,probe=probe,beforeSig=_sig(base),afterSig=_sig(end),
               rangeKey=end['range']['key'],targetKey=end['target']['key'],resultKey=end['result']['key'],
               oldX=str(old[0]),newX=str(current[0]),value=end['result']['value'],paintROI=paint,cssROI=css,
               resultROI=roi,literalText=False,persistenceProved=False,horizontalTranslationProved=True)
        message='Native shadow moved horizontally'
        return dict(surface=s,matched=[message],visibleResult=message,resultIsLiteralText=False,resultROI=roi,
                    targetROI=roi,effect=effect,region=roi,pixels=pixels+min(changes),hoverUnchanged=True,independentReplays=2),pixels+min(changes)
    except (OSError,ValueError,TypeError,ArithmeticError,KeyError,IndexError,OverflowError):
        return None,0
