"""Verify a native calendar marker and an independently replayed same-day readback."""
from datetime import date
import hashlib
import io
import json
import re
import math

from tools.native_board_proof import _captures, _crop, _roi

KIND='native-calendar'
SCOPE='studio/calendar/v1'
TITLE='Studio review block'


def _iso(v):
    try:return isinstance(v,str) and date.fromisoformat(v).isoformat()==v
    except ValueError:return False


def _box(v,minimum=2):
    if not isinstance(v,(list,tuple)) or len(v)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):return None
    x,y,w,h=v
    return (x,y,w,h) if x>=0 and y>=0 and w>=minimum and h>=minimum and x+w<=1600 and y+h<=1000 else None


def _near(a,b,tol=2):
    return bool(_box(a) and _box(b) and max(abs(x-y) for x,y in zip(a,b))<=tol)


def _inside(a,b):
    ax,ay,aw,ah=a; bx,by,bw,bh=b
    return ax>=bx and ay>=by and ax+aw<=bx+bw and ay+ah<=by+bh


def _records(obj,key):
    if isinstance(obj,dict):obj=[obj]
    if not isinstance(obj,(list,tuple)) or len(obj)>64:return None
    found=[r for r in obj if isinstance(r,dict) and r.get('kind')==KIND and r.get('key')==key]
    return found[0] if len(found)==1 else None


def _cell(r,d):
    cells=r.get('cells')
    if not isinstance(cells,list) or not 1<=len(cells)<=62:return None
    vals=[c for c in cells if isinstance(c,dict) and c.get('date')==d]
    if len(vals)!=1:return None
    c=vals[0]
    if type(c.get('ord')) is not int or c['ord']!=int(d[-2:]) or not _box(c.get('dayBox'),16):return None
    mb=c.get('markBox'); mk=c.get('markKey')
    if mb is None and mk is None:return c
    if not _box(mb) or not _inside(mb,c['dayBox']) or not isinstance(mk,str) or not re.fullmatch(r'[a-zA-Z0-9._:/ -]{1,100}',mk):return None
    if mb[2]*mb[3]>.30*c['dayBox'][2]*c['dayBox'][3]:return None
    return c


def _sig(key,d,kind,marker=None):
    return hashlib.sha256(json.dumps([SCOPE,key,d,kind,marker],separators=(',',':')).encode()).hexdigest()


def _surface(obj):
    if not isinstance(obj,dict):return {}
    s=obj.get('surface',obj)
    return s if isinstance(s,dict) and s.get('kind')==KIND and s.get('scope')==SCOPE else {}


def _day(r,d):
    a=_box(r.get('titleBox'),5); b=_box(r.get('headerBox'),5)
    return bool(r.get('date')==d and r.get('visibleTitle')==TITLE and a and b and
                (a[0]+a[2]<=b[0] or b[0]+b[2]<=a[0] or a[1]+a[3]<=b[1] or b[1]+b[3]<=a[1]))


def state_at(records,evidence):
    s=_surface(evidence); key=s.get('key'); d=s.get('date')
    r=_records(records,key)
    if not r or not _iso(d) or r.get('month')!=d[:7]:return None
    if r.get('stage')=='day' and _day(r,d):return _sig(key,d,'day',TITLE)
    if r.get('stage')=='grid':
        c=_cell(r,d)
        if c is not None:return _sig(key,d,'grid',c.get('markKey'))
    if r.get('stage')=='form' and r.get('date')==d:return _sig(key,d,'form')
    return None


def shows(records,evidence):
    s=_surface(evidence)
    return bool(s.get('afterSig') and state_at(records,s)==s['afterSig'])


def linked(first,second):
    a,b=map(_surface,(first,second))
    return bool(a.get('phase')=='calendar:commit' and b.get('phase')=='calendar:day' and
                a.get('key')==b.get('key') and a.get('date')==b.get('date') and
                a.get('afterSig')==b.get('beforeSig') and b.get('linkedCommit')==a.get('afterSig'))


def _original(run,key):
    v=run.get('calendarBefore')
    if isinstance(v,dict):return _records(v.get('record'),key),v.get('image')
    if isinstance(v,(list,tuple)) and len(v)==2:return _records(v[0],key),v[1]
    return None,None


def _image(raw):
    from PIL import Image
    if isinstance(raw,(list,tuple)) and len(raw)==2:raw=raw[1]
    if not isinstance(raw,bytes) or not 80<=len(raw)<=5_000_000:return None
    with Image.open(io.BytesIO(raw)) as im:
        if im.size!=(1600,1000) or im.format not in ('JPEG','PNG'):return None
        return im.convert('RGB')


def _mask(a,b,box):
    from PIL import ImageChops
    red,green,blue=ImageChops.difference(_crop(a,box),_crop(b,box)).split()
    return set(i for i,x in enumerate(ImageChops.lighter(red,ImageChops.lighter(green,blue)).getdata()) if x>=28)


def _stable_marks(pairs,box,cell):
    hits=[]; x,y,w,h=cell
    ox,oy=math.floor(x),math.floor(y)
    full_width=math.ceil(x+w)-ox
    for before,early,late in pairs:
        one=_mask(before,early,box); two=_mask(before,late,box)
        hit=one & two
        if len(hit)<6 or len(hit)*100<max(len(one),len(two))*70:return 0
        outside=0
        bx,by,bw,bh=box
        for idx in _mask(before,late,cell):
            px=ox+idx%full_width; py=oy+idx//full_width
            if not (bx-2<=px<=bx+bw+2 and by-2<=py<=by+bh+2):outside+=1
        if outside>max(5,len(hit)//3):return 0
        hits.append(hit)
    both=hits[0]&hits[1]
    return len(both) if len(both)>=6 and len(both)*100>=max(map(len,hits))*65 else 0


def _params(plan):
    if not isinstance(plan,list) or not 1<=len(plan)<=7 or not isinstance(plan[-1],dict):return None
    p=plan[-1]; row=p.get('row')
    if p.get('op')!='calendar_step' or p.get('value') not in ('calendar:commit','calendar:day') or not isinstance(row,dict):return None
    k=row.get('calendarKey'); d=row.get('calendarDate')
    if not isinstance(k,str) or not re.fullmatch(r'/[A-Za-z0-9/_\-.]{0,150}',k) or not _iso(d):return None
    return k,d,p['value']


def verify(negative,one,two,plan,*,prior=None):
    args=_params(plan)
    if not args:return None,0
    key,d,phase=args; commit=phase=='calendar:commit'; prior=_surface(prior)
    if not commit and (prior.get('phase')!='calendar:commit' or prior.get('key')!=key or prior.get('date')!=d or not prior.get('afterSig')):return None,0
    groups=[]; pairs=[]; rois=[]; cellbox=None; marker=None
    try:
        for i,run in enumerate((negative,one,two)):
            if not isinstance(run,dict) or not isinstance(run.get('surfaces'),(list,tuple)) or len(run['surfaces'])!=3:return None,0
            rs=[_records(z,key) for z in run['surfaces']]
            if not all(rs) or any(r.get('month')!=d[:7] or r.get('stamp') is None or r.get('stamp')!=rs[0].get('stamp') for r in rs):return None,0
            if commit:
                original,raw=_original(run,key)
                if not original or original.get('stage')!='grid' or original.get('stamp')!=rs[0].get('stamp') or original.get('month')!=d[:7]:return None,0
                original_cell=_cell(original,d)
                if not original_cell or original_cell.get('markBox') is not None:return None,0
                if cellbox is None:cellbox=original_cell['dayBox']
                if not _near(cellbox,original_cell['dayBox']):return None,0
                if rs[0].get('stage')!='form' or rs[0].get('date')!=d:return None,0
                if i==0:
                    if any(q.get('stage')!='form' or q.get('date')!=d for q in rs[1:]):return None,0
                    continue # Overlay can obscure the grid: its pixels prove nothing.
                fr=_captures(run); old=_image(raw)
                if not fr or old is None:return None,0
                for q in rs[1:]:
                    c=_cell(q,d)
                    if q.get('stage')!='grid' or not c or not _near(cellbox,c['dayBox']) or not c.get('markBox'):return None,0
                    if marker is None:marker=c['markKey']
                    if c['markKey']!=marker:return None,0
                    rois.append(c['markBox'])
                pairs.append((old,fr[1],fr[2]))
            else:
                a=_cell(rs[0],d)
                if rs[0].get('stage')!='grid' or not a or not a.get('markBox') or _sig(key,d,'grid',a['markKey'])!=prior['afterSig']:return None,0
                fr=_captures(run)
                if not fr:return None,0
                if i==0:
                    if any(q.get('stage')!='grid' or not (c:=_cell(q,d)) or
                          c.get('markKey')!=a['markKey'] or not _near(a['dayBox'],c['dayBox']) for q in rs[1:]):return None,0
                    groups.append(fr); continue
                if any(q.get('stage')!='day' or not _day(q,d) for q in rs[1:]):return None,0
                rois.extend((q['titleBox'],q['headerBox']) for q in rs[1:])
                groups.append(fr)
        if commit:
            roi=rois[0]
            if any(not _near(roi,b,1) for b in rois):return None,0
            pixels=_stable_marks(pairs,roi,cellbox)
            before_sig=_sig(key,d,'form'); after_sig=_sig(key,d,'grid',marker)
            caption='Calendar event marker added'; literal=False
        else:
            roi,header=rois[0]
            if any(not _near(roi,u,1) or not _near(header,v,1) for u,v in rois):return None,0
            # Title and date must both produce stable localized native changes.
            scores=[]
            for b in (roi,header):
                n=groups[0]
                denied=_mask(n[0],n[1],b)|_mask(n[0],n[2],b)
                stable=[]
                for base,early,late in groups[1:]:
                    lo,hi=_crop(late,b).convert('L').getextrema()
                    if hi-lo<35:return None,0
                    a=_mask(base,early,b); z=_mask(base,late,b)
                    stable.append(a&z)
                    if len(_mask(early,late,b))*4>len(a&z):return None,0
                hits=(stable[0]&stable[1])-denied
                if len(hits)<max(12,len(denied)*2) or len(hits)*100<max(map(len,stable))*60:return None,0
                scores.append(len(hits))
            pixels=min(scores); before_sig=prior['afterSig']; after_sig=_sig(key,d,'day',TITLE)
            caption=TITLE;literal=True
        if not pixels:return None,0
    except (ValueError,TypeError,OSError,KeyError,IndexError):
        return None,0
    effect=_roi(roi)
    r=_roi(cellbox) if commit else effect
    s=dict(kind=KIND,key=key,scope=SCOPE,date=d,month=d[:7],phase=phase,beforeSig=before_sig,afterSig=after_sig,
           linkedCommit=None if commit else prior['afterSig'],resultROI=r,sameDocVerified=True)
    if commit:s['nativeDayBeforeROI']=_roi(cellbox)
    else:s['headerROI']=_roi(header)
    return dict(surface=s,matched=[caption],visibleResult=caption,resultIsLiteralText=literal,
                effect=effect,region=r,targetROI=r,resultROI=r,pixels=pixels,independentReplays=2,
                hoverUnchanged=True,persistenceProved=False),pixels
