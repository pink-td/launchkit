"""Proof of a downstream, visible live numeric change, not arithmetic validity."""
from decimal import Decimal
import hashlib
import json
import math
import re

from tools import markup_proof as M
from tools import native_numeric_result as N

KIND='native-live-numeric'
SCOPE='native-live-numeric/v1'
FIRST='live-numeric:first'
CONTRAST='live-numeric:contrast'
OP='live_numeric_step'
KEY=re.compile(r'[A-Za-z0-9._:/ -]{1,150}')
DEC=re.compile(r'-?(?:0|[1-9][0-9]{0,10})(?:\.[0-9]{1,8})?')
LABEL=re.compile(r'[^\x00-\x1f\x7f]{2,70}')
GENERIC=re.compile(r'^(?:value|number|slider(?: value)?|range(?: value)?|counter|input|control(?: value)?|output|setting|percent(?:age)?|progress|position)$',re.I)


def _decimal(x):
    if type(x) is int:x=str(x)
    if not isinstance(x,str) or not DEC.fullmatch(x):return None
    v=Decimal(x)
    return v


def _result(x):
    if not isinstance(x,str) or len(x)>36:return None
    m=N.NUMBER.fullmatch(x)
    if not m:return None
    value=Decimal((m['sign'] or '')+m['amount'].replace(',',''))
    return value,m['currency'] or '',(m['unit'] or '').strip().lower()


def _label(x):
    return isinstance(x,str) and LABEL.fullmatch(x) and x==x.strip() and any(c.isalpha() for c in x) and not N.RISK.search(x)


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)) or len(records)>120:return None
    candidates=[x for x in records if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(candidates)!=1:return None
    o=candidates[0];box=M._rect(o.get('box'));stamp=o.get('stamp');r=o.get('range');z=o.get('result')
    if (not box or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(r,dict) or not isinstance(z,dict) or not _label(r.get('label')) or
        not (_label(z.get('label')) or isinstance(z.get('label'),str) and N.PASSIVE_PAYMENT.fullmatch(z['label'])
             and isinstance(z.get('value'),str) and N.PASSIVE_AMOUNT.fullmatch(z['value'])) or
        r['label'].casefold()==z['label'].casefold() or GENERIC.fullmatch(z['label'])):return None
    ids=(key,r.get('key'),z.get('key'),z.get('labelKey'))
    if not all(isinstance(x,str) and KEY.fullmatch(x) for x in ids) or len(set(ids))!=len(ids):return None
    rb,zb,lb=(M._rect(x) for x in (r.get('box'),z.get('box'),z.get('labelBox')))
    if (not all((rb,zb,lb)) or any(not M._inside(box,x) for x in (rb,zb,lb)) or
        any(M._overlaps(x,y) for x,y in ((rb,zb),(rb,lb),(zb,lb))) or not _result(z.get('value'))):return None
    lo,hi,step,value=map(_decimal,(r.get('min'),r.get('max'),r.get('step'),r.get('value')))
    if None in (lo,hi,step,value) or not lo<=value<=hi or hi<=lo or not 0<step<=hi-lo or (value-lo)%step:return None
    return o


def _identity(a):
    r=a['range'];s=a['result']
    return (a['key'],r['key'],r['label'],*(str(_decimal(r[k]).normalize()) for k in ('min','max','step')),
            s['key'],s['labelKey'],s['label'])


def _sig(p):
    r=p['range'];z=p['result']
    raw=json.dumps([SCOPE,_identity(p),str(_decimal(r['value']).normalize()),z['value']],ensure_ascii=True,separators=(',',':'))
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def _surface(s):
    if not isinstance(s,dict):return {}
    x=s.get('surface',s)
    return x if isinstance(x,dict) and x.get('kind')==KIND and x.get('scope')==SCOPE else {}


def state_at(records,surface):
    s=_surface(surface); key=s.get('key')
    o=_rec(records,key) if isinstance(key,str) and KEY.fullmatch(key) else None
    if not o or o['range']['key']!=s.get('rangeKey') or o['result']['key']!=s.get('resultKey'):return None
    return _sig(o)


def _anchor(a,b,options):
    x,y,w,h=a; u,v,c,d=b
    if abs(y-v)>4 or abs(h-d)>4 or abs(w-c)>130 or max(w,c)>min(w,c)*3.5+18:return set()
    return {j for j in options if abs(x+j*w-u-j*c)<=4}


def _receipt(run,probe,key,old,new,target,control):
    r=run.get('liveNumericReceipt')
    if not isinstance(r,dict):return False
    before=old['range']; after=new['range']; stamp=r.get('at'); pt=r.get('point')
    if (r.get('op')!=OP or r.get('probe')!=probe or r.get('key')!=key or
        r.get('resultKey')!=old['result']['key'] or r.get('sameDocument') is not True or
        r.get('control') is not control or _decimal(r.get('beforeValue'))!=_decimal(before['value']) or
        _decimal(r.get('afterValue'))!=_decimal(after['value']) or _decimal(r.get('targetValue'))!=target or
        r.get('beforeResult')!=old['result']['value'] or r.get('afterResult')!=new['result']['value'] or
        type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<0 or
        not isinstance(pt,(list,tuple)) or len(pt)!=2 or
        any(type(v) not in (int,float) or not math.isfinite(v) for v in pt)):return False
    x,y,w,h=before['box']
    return (0<=pt[0]<=1 and 0<=pt[1]<=1 and
            x-2<=1600*pt[0]<=x+w+2 and y-2<=1000*pt[1]<=y+h+2)


def verify(negative,one,two,plan,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=8 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');probe=p.get('value')
    key=row.get('liveNumericKey') if isinstance(row,dict) else None
    if p.get('op')!=OP or probe not in (FIRST,CONTRAST) or not isinstance(key,str) or not KEY.fullmatch(key):return None,0
    intent=p.get('liveNumericIntent',row.get('liveNumericIntent'));prev=_surface(prior)
    if not isinstance(intent,dict) or not isinstance(intent.get('resultKey'),str) or not KEY.fullmatch(intent['resultKey']):return None,0
    before,target=map(_decimal,(intent.get('beforeValue'),intent.get('targetValue')))
    if before is None or target is None or before==target or (probe==CONTRAST and prev.get('probe')!=FIRST) or (probe==FIRST and prior is not None):return None,0
    groups=[];stamps=set();baseline=end=None; anchor={0,.5,1}
    try:
        for i,run in enumerate((negative,one,two)):
            if not isinstance(run,dict) or not isinstance(run.get('surfaces'),(list,tuple)) or len(run['surfaces'])!=3:return None,0
            rs=[_rec(x,key) for x in run['surfaces']]
            if not all(rs) or rs[0]['stamp'] in stamps or any(x['stamp']!=rs[0]['stamp'] for x in rs):return None,0
            stamps.add(rs[0]['stamp'])
            if baseline is None:baseline=rs[0]
            if (any(_identity(x)!=_identity(baseline) or abs(x['box'][1]-baseline['box'][1])>5 or abs(x['box'][3]-baseline['box'][3])>5 or
                    not M._near(x['range']['box'],baseline['range']['box'],4) or
                    not M._near(x['result']['labelBox'],baseline['result']['labelBox'],4) for x in rs) or
                rs[0]['result']['key']!=intent['resultKey'] or _sig(rs[0])!=_sig(baseline) or
                _decimal(rs[0]['range']['value'])!=before or not _receipt(run,probe,key,rs[0],rs[-1],target,i==0)):return None,0
            for x in rs:
                z=x['result']
                if _result(z['value'])[1:]!=_result(baseline['result']['value'])[1:]:return None,0
                anchor=_anchor(baseline['result']['box'],z['box'],anchor)
                if not anchor:return None,0
            if i==0:
                if any(_sig(x)!=_sig(baseline) or not M._near(x['result']['box'],baseline['result']['box'],3) for x in rs):return None,0
            else:
                if end is None:end=rs[1]
                for x in rs[1:]:
                    if _decimal(x['range']['value'])!=target or _sig(x)!=_sig(end) or not M._near(x['result']['box'],end['result']['box'],3):return None,0
            fr=M._frames(run)
            if not fr:return None,0
            groups.append((rs,fr))
        if prev and (prev.get('key')!=key or prev.get('rangeKey')!=baseline['range']['key'] or
                     prev.get('resultKey')!=intent['resultKey'] or prev.get('afterSig')!=_sig(baseline) or
                     _decimal(prev.get('targetValue'))!=before):return None,0
        value=end['result']['value']; output=_result(value)
        if (_result(baseline['result']['value'])[0]==output[0] or
            N._equiv(value)&{target,before} or
            (output[2]=='%' and (output[0]/100 in {target,before} or output[0]*100 in {target,before}))):return None,0
        box=end['result']['box']; old_box=baseline['result']['box']; label=end['result']['labelBox']
        n=groups[0][1];control=[M._crop(im,box) for im in n]
        base_mask=M._glyph(M._crop(n[0],old_box))
        if base_mask is None:return None,0
        noise=max(M._delta(control[0],x) for x in control[1:])
        if any((m:=M._glyph(M._crop(x,old_box))) is None or M._jaccard(m,base_mask)<.73 for x in n[1:]):return None,0
        masks=[]; scores=[]
        for states,fr in groups[1:]:
            a,b,c=(M._crop(im,box) for im in fr)
            g,h=(M._glyph(M._crop(fr[i],states[i]['result']['box'])) for i in (1,2))
            prior_glyph=M._glyph(M._crop(fr[0],states[0]['result']['box']))
            changed=min(M._delta(a,b),M._delta(a,c))
            if (changed<max(30,.055*a.width*a.height,noise*3+16) or not all((g,h,prior_glyph)) or
                M._jaccard(g,h)<.73 or M._jaccard(prior_glyph,h)>.78 or
                M._jaccard(prior_glyph,base_mask)<.68):return None,0
            masks.append(h); scores.append(changed)
        if M._jaccard(*masks)<.70:return None,0
        roi=M._roi([box]); lr=M._roi([label]); pixels=min(scores)
        s=dict(kind=KIND,key=key,scope=SCOPE,probe=probe,beforeSig=_sig(baseline),afterSig=_sig(end),
               rangeKey=end['range']['key'],resultKey=end['result']['key'],labelKey=end['result']['labelKey'],
               targetValue=str(target),beforeValue=str(before),value=value,currency=output[1],unit=output[2],
               label=end['result']['label'],literalText=True,arithmeticCertified=False,persistenceProved=False,
               resultROI=roi,labelROI=lr)
        return dict(surface=s,matched=[value],visibleResult=value,resultIsLiteralText=True,resultROI=roi,
                    targetROI=roi,effect=roi,region=roi,pixels=pixels,hoverUnchanged=True,independentReplays=2),pixels
    except (OSError,ValueError,TypeError,OverflowError,ArithmeticError,KeyError,IndexError):
        return None,0
