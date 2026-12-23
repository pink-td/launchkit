"""Proof that a fixed probe changed a distinct native text result, not correctness."""
import hashlib
import json
import math
import re

from tools import markup_proof as M

KIND='native-live-text'
SCOPE='native-live-text/v1'
PROOF='closed-synthetic-native-transform'
OP='live_text_step'
FIRST='live-text:first'
CONTRAST='live-text:contrast'
A='Amber stone, Cedar leaf!'
B='Violet paper, Indigo shell!'
SAMPLES={FIRST:A,CONTRAST:B}
KEY=re.compile(r'[A-Za-z0-9._:/ -]{1,150}')
LABEL=re.compile(r'[^\x00-\x1f\x7f]{2,70}')
RISK=re.compile(r'\b(?:password|email|phone|account|credential|secret|token|payment|routing|login|error|warning|notice|status|notification)\b',re.I)


def _forms(s):
    words=re.findall(r'[A-Za-z]+',s)
    candidates={
        'case':(s.lower(),s.upper(),s.title(),s.capitalize(),s.swapcase()),
        'slug':tuple(sep.join(words).lower() if low else sep.join(words) for sep in ('-','_','.') for low in (True,False)),
        'identifier':(''.join(w.capitalize() for w in words),words[0].lower()+''.join(w.capitalize() for w in words[1:]),
                      '_'.join(words).upper()),
        'reverse':(s[::-1],' '.join(reversed(s.split()))),
    }
    return {value:mode for mode,variants in candidates.items() for value in variants
            if value and re.sub(r'\s','',value)!=re.sub(r'\s','',s)}


FORMS={s:_forms(s) for s in (A,B)}


def _label(x):
    return isinstance(x,str) and LABEL.fullmatch(x) and x==x.strip() and any(z.isalpha() for z in x) and not RISK.search(x)


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)) or len(records)>120:return None
    hits=[x for x in records if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(hits)!=1:return None
    v=hits[0];outer=M._rect(v.get('box'));stamp=v.get('stamp');inp=v.get('input');out=v.get('result')
    if (not outer or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(inp,dict) or not isinstance(out,dict) or inp.get('tag') not in ('textarea','input') or
        not _label(inp.get('label')) or not _label(out.get('label')) or inp['label'].casefold()==out['label'].casefold()):return None
    keys=(key,inp.get('key'),out.get('key'),out.get('labelKey'))
    if not all(isinstance(k,str) and KEY.fullmatch(k) for k in keys) or len(set(keys))!=4:return None
    iv=inp.get('value');ov=out.get('value'); ib=M._rect(inp.get('box')); lb=M._rect(out.get('labelBox')); rb=M._rect(out.get('box'))
    if not isinstance(iv,str) or iv not in ('',A,B) or not isinstance(ov,str) or not ib or not lb or M._overlaps(ib,lb):return None
    if ov:
        if not rb or ov not in FORMS.get(iv,{}) or M._overlaps(ib,rb) or M._overlaps(lb,rb):return None
    elif out.get('box') is not None or iv:return None
    if any(not M._inside(outer,z) for z in (ib,lb,rb) if z):return None
    return v


def _identity(v):
    i,r=v['input'],v['result']
    return (v['key'],i['key'],i['tag'],i['label'],r['key'],r['labelKey'],r['label'])


def _sig(v):
    data=[SCOPE,_identity(v),v['input']['value'],v['result']['value']]
    return hashlib.sha256(json.dumps(data,ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _surface(e):
    if not isinstance(e,dict):return {}
    s=e.get('surface',e)
    return s if isinstance(s,dict) and s.get('kind')==KIND and s.get('scope')==SCOPE and s.get('proofKind')==PROOF else {}


def state_at(records,surface):
    s=_surface(surface);k=s.get('key')
    v=_rec(records,k) if isinstance(k,str) and KEY.fullmatch(k) else None
    if not v or v['input']['key']!=s.get('inputKey') or v['result']['key']!=s.get('resultKey'):return None
    return _sig(v)


def _receipt(run,probe,old,new,intent,control):
    r=run.get('liveTextReceipt')
    if not isinstance(r,dict):return False
    pt=r.get('point');at=r.get('at')
    if (r.get('op')!=OP or r.get('probe')!=probe or r.get('key')!=old['key'] or
        r.get('inputKey')!=intent['inputKey'] or r.get('resultKey')!=intent['resultKey'] or
        r.get('sameDocument') is not True or r.get('control') is not control or
        r.get('beforeValue')!=old['input']['value'] or r.get('afterValue')!=new['input']['value'] or
        r.get('targetValue')!=intent['targetValue'] or type(at) not in (int,float) or not math.isfinite(at) or at<0 or
        not isinstance(pt,(tuple,list)) or len(pt)!=2 or
        any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in pt)):return False
    x,y,w,h=old['input']['box']
    return x-2<=1600*pt[0]<=x+w+2 and y-2<=1000*pt[1]<=y+h+2


def _glyph(im,box):
    return M._glyph(M._crop(im,box)) if box else None


def _fit(a,b,axis):
    if not a or not b:return set()
    x,y,w,h=a;u,v,z,d=b
    if abs(y-v)>5 or abs(h-d)>6 or max(w,z)>4*min(w,z)+28:return set()
    return {q for q in axis if abs(x+w*q-u-z*q)<=5}


def verify(negative,one,two,plan,*,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=8 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');probe=p.get('value');k=row.get('liveTextKey') if isinstance(row,dict) else None
    if p.get('op')!=OP or probe not in SAMPLES or not isinstance(k,str) or not KEY.fullmatch(k):return None,0
    intent=p.get('liveTextIntent',row.get('liveTextIntent')); oldproof=_surface(prior)
    if (not isinstance(intent,dict) or set(intent)!={'beforeValue','targetValue','inputKey','resultKey'} or
        any(not isinstance(intent[q],str) or not KEY.fullmatch(intent[q]) for q in ('inputKey','resultKey')) or
        intent['targetValue']!=SAMPLES[probe] or intent['beforeValue']!=('' if probe==FIRST else A) or
        (prior is not None if probe==FIRST else oldproof.get('probe')!=FIRST)):return None,0
    runs=[];stamps=set();base=finish=None;alignment={0,.5,1}
    try:
        for j,g in enumerate((negative,one,two)):
            if not isinstance(g,dict) or not isinstance(g.get('surfaces'),(list,tuple)) or len(g['surfaces'])!=3:return None,0
            ps=[_rec(v,k) for v in g['surfaces']]
            if not all(ps) or ps[0]['stamp'] in stamps or any(q['stamp']!=ps[0]['stamp'] for q in ps):return None,0
            stamps.add(ps[0]['stamp'])
            if base is None:base=ps[0]
            if (_sig(ps[0])!=_sig(base) or ps[0]['input']['value']!=intent['beforeValue'] or
                ps[0]['input']['key']!=intent['inputKey'] or ps[0]['result']['key']!=intent['resultKey'] or
                not _receipt(g,probe,ps[0],ps[-1],intent,j==0) or any(
                _identity(q)!=_identity(base) or not M._near(q['input']['box'],base['input']['box'],4) or
                not M._near(q['result']['labelBox'],base['result']['labelBox'],4) for q in ps)):return None,0
            if base['result']['box'] and not M._near(ps[0]['result']['box'],base['result']['box'],4):return None,0
            if not j:
                if any(_sig(q)!=_sig(base) or base['result']['box'] and not M._near(q['result']['box'],base['result']['box'],4) for q in ps):return None,0
            else:
                if finish is None:finish=ps[1]
                for q in ps[1:]:
                    if (q['input']['value']!=intent['targetValue'] or not q['result']['value'] or
                        _sig(q)!=_sig(finish) or not M._near(q['result']['box'],finish['result']['box'],4)):return None,0
                    if base['result']['box']:
                        alignment=_fit(base['result']['box'],q['result']['box'],alignment)
                        if not alignment:return None,0
            fr=M._frames(g)
            if not fr:return None,0
            runs.append((ps,fr))
        old=base['result'];result=finish['result']; new=result['value']; mode=FORMS[intent['targetValue']].get(new)
        if not mode:return None,0
        if oldproof and (oldproof.get('key')!=k or oldproof.get('inputKey')!=intent['inputKey'] or
                         oldproof.get('resultKey')!=intent['resultKey'] or oldproof.get('afterSig')!=_sig(base) or
                         oldproof.get('conversionPattern')!=mode or old['value']==new):return None,0
        final_box=result['box']; old_box=old['box'] or final_box; control=runs[0][1]
        before_ink=_glyph(control[0],old_box)
        if bool(before_ink)!=bool(old['value']):return None,0
        if before_ink is not None and any((q:=_glyph(im,old_box)) is None or M._jaccard(q,before_ink)<.71 for im in control[1:]):return None,0
        ng=[M._crop(im,final_box) for im in control];noise=max(M._delta(ng[0],x) for x in ng[1:])
        scores=[];masks=[]
        for ps,frames in runs[1:]:
            bit=[M._crop(im,final_box) for im in frames]
            count=min(M._delta(bit[0],z) for z in bit[1:])
            local_old=_glyph(frames[0],ps[0]['result']['box'] or final_box)
            now,settled=(_glyph(im,p['result']['box']) for im,p in zip(frames[1:],ps[1:]))
            if count<max(32,noise*3+18,.04*bit[0].width*bit[0].height) or now is None or settled is None or M._jaccard(now,settled)<.73:return None,0
            if bool(local_old)!=bool(before_ink) or local_old is not None and (
                M._jaccard(local_old,before_ink)<.66 or M._jaccard(local_old,settled)>.78):return None,0
            scores.append(count);masks.append(settled)
        if M._jaccard(*masks)<.70:return None,0
        label_masks=[_glyph(frame,phase['result']['labelBox']) for ps,fr in runs for phase,frame in zip(ps,fr)]
        label=(M._roi([result['labelBox']]) if all(q is not None for q in label_masks) and
               min(M._jaccard(label_masks[0],q) for q in label_masks[1:])>=.68 else None)
        roi=M._roi([final_box]);pixels=min(scores)
        s=dict(kind=KIND,key=k,scope=SCOPE,proofKind=PROOF,probe=probe,inputKey=intent['inputKey'],
               resultKey=intent['resultKey'],labelKey=result['labelKey'],resultLabel=result['label'],
               conversionPattern=mode,beforeSig=_sig(base),afterSig=_sig(finish),value=new,literalText=True,
               resultROI=roi,labelROI=label,persistenceProved=False,conversionCorrectnessProved=False)
        return dict(surface=s,matched=[new],visibleResult=new,resultIsLiteralText=True,resultROI=roi,
                    targetROI=roi,effect=roi,region=roi,pixels=pixels,hoverUnchanged=True,independentReplays=2),pixels
    except (OSError,ValueError,TypeError,OverflowError,KeyError,IndexError):
        return None,0
