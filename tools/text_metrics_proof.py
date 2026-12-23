"""Evidence that two native text counters match bounded synthetic inputs."""
import hashlib
import json
import math
import re
from statistics import median

from tools import live_text_proof as T
from tools import markup_proof as M

KIND='native-text-metrics'
SCOPE='native-text-metrics/v1'
PROOF='native-word-and-character-glyphs'
OP='text_metrics_step'
FIRST='text-metrics:first'
CONTRAST='text-metrics:contrast'
A='Amber stone, Cedar leaf!'
B='Violet paper sits beside the Indigo shell.'
LABELS={
    'words':re.compile(r'^(?:words?|word count|total words|number of words):?$',re.I),
    'characters':re.compile(r'^(?:characters?|character count|total characters|number of characters)(?: \((?:with|including) spaces\))?:?$',re.I),
}
DIGITS=re.compile(r'(?:0|[1-9][0-9]{0,2})')
NAMES=('words','characters')


def expected(text):
    if text not in ('',A,B):return None
    return {'words':len(text.split()), 'characters':len(text)}


def _metrics(v):
    return {q['metric']:q for q in v['metrics']}


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)) or len(records)>120:return None
    matches=[x for x in records if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(matches)!=1:return None
    r=matches[0];outer=M._rect(r.get('box')); stamp=r.get('stamp'); inp=r.get('input'); result=r.get('result'); metrics=r.get('metrics')
    if (not outer or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(inp,dict) or not isinstance(result,dict) or not isinstance(metrics,list) or len(metrics)!=2 or
        not T._label(inp.get('label')) or inp.get('tag') not in ('textarea','input') or not isinstance(inp.get('value'),str) or
        inp['value'] not in ('',A,B)):return None
    ik=inp.get('key'); ib=M._rect(inp.get('box'))
    if not isinstance(ik,str) or not T.KEY.fullmatch(ik) or ik==key or not ib or not M._inside(outer,ib):return None
    names=set(); keys=set((key,ik)); regions=[ib]
    exp=expected(inp['value'])
    for m in metrics:
        if not isinstance(m,dict):return None
        n=m.get('metric'); key0=m.get('key');key1=m.get('labelKey');label=m.get('label');value=m.get('value')
        b=M._rect(m.get('box')); L=M._rect(m.get('labelBox'))
        if (not isinstance(n,str) or n not in LABELS or n in names or not isinstance(label,str) or not LABELS[n].fullmatch(label) or
            not isinstance(value,str) or not DIGITS.fullmatch(value) or int(value)!=exp[n] or
            not all(isinstance(z,str) and T.KEY.fullmatch(z) and z not in keys for z in (key0,key1)) or key0==key1 or
            not b or not L or not M._inside(outer,b) or not M._inside(outer,L) or M._overlaps(b,L) or
            any(M._overlaps(a,z) for a in regions for z in (b,L))):return None
        names.add(n);keys.update((key0,key1));regions.extend((b,L))
    word=_metrics(r)['words']
    for k in ('key','labelKey','label','value'):
        if result.get(k)!=word[k]:return None
    if not all(M._near(result.get(k),word[k],.25) for k in ('box','labelBox')):return None
    return r


def _identity(r):
    i=r['input']; z=_metrics(r)
    return (r['key'],i['key'],i['tag'],i['label'],*((z[n]['key'],z[n]['labelKey'],z[n]['label']) for n in NAMES))


def _sig(r):
    z=_metrics(r)
    return hashlib.sha256(json.dumps([SCOPE,_identity(r),r['input']['value'],[z[n]['value'] for n in NAMES]],
                                     ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _surface(s):
    if not isinstance(s,dict):return {}
    v=s.get('surface',s)
    return v if isinstance(v,dict) and v.get('kind')==KIND and v.get('scope')==SCOPE and v.get('proofKind')==PROOF else {}


def state_at(records,surface):
    s=_surface(surface);key=s.get('key')
    r=_rec(records,key) if isinstance(key,str) and T.KEY.fullmatch(key) else None
    if not r or r['input']['key']!=s.get('inputKey') or r['result']['key']!=s.get('resultKey') or r['result']['labelKey']!=s.get('labelKey'):
        return None
    return _sig(r)


def _receipt(run,probe,a,b,intent,control):
    receipt=run.get('liveTextReceipt')
    if not isinstance(receipt,dict) or receipt.get('op')!=OP:return False
    # Same actor wire schema, after requiring this transport's exact own op.
    return T._receipt({'liveTextReceipt':dict(receipt,op=T.OP)},probe,a,b,intent,control)


def _digit_glyph(frame,box):
    from PIL import Image
    crop=M._crop(frame,box)
    w,h=crop.size
    if w<4 or h<8 or w>180 or h>95:return None
    border=([crop.getpixel((x,0)) for x in range(w)]+[crop.getpixel((x,h-1)) for x in range(w)]+
            [crop.getpixel((0,y)) for y in range(h)]+[crop.getpixel((w-1,y)) for y in range(h)])
    paper=median(border)
    diff=crop.point(lambda v:255 if abs(v-paper)>=max(36,.42*max(paper,255-paper)) else 0)
    b=diff.getbbox()
    if not b or not max(5,round(w*h*.04))<=diff.histogram()[-1]<=w*h*.70 or b[2]-b[0]<2 or b[3]-b[1]<max(5,h*.28):
        return None
    return diff.crop(b).resize((28,32),Image.Resampling.NEAREST)


def verify(negative,one,two,plan,*,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=8 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');probe=p.get('value');key=row.get('textMetricsKey') if isinstance(row,dict) else None
    if p.get('op')!=OP or probe not in (FIRST,CONTRAST) or not isinstance(key,str) or not T.KEY.fullmatch(key):return None,0
    intent=p.get('textMetricsIntent',row.get('textMetricsIntent')); previous=_surface(prior)
    target=A if probe==FIRST else B
    if (not isinstance(intent,dict) or set(intent)!={'beforeValue','targetValue','inputKey','resultKey'} or
        any(not isinstance(intent[x],str) or not T.KEY.fullmatch(intent[x]) for x in ('inputKey','resultKey')) or
        intent['targetValue']!=target or intent['beforeValue']!=('' if probe==FIRST else A) or
        (prior is not None if probe==FIRST else previous.get('probe')!=FIRST)):return None,0
    captures=[]; seen=set();base=end=None; anchors={x:{0,.5,1} for x in NAMES}
    try:
        for index,run in enumerate((negative,one,two)):
            if not isinstance(run,dict) or not isinstance(run.get('surfaces'),(list,tuple)) or len(run['surfaces'])!=3:return None,0
            states=[_rec(v,key) for v in run['surfaces']]
            if not all(states) or states[0]['stamp'] in seen or any(x['stamp']!=states[0]['stamp'] for x in states):return None,0
            seen.add(states[0]['stamp'])
            if base is None:base=states[0]
            if (_sig(states[0])!=_sig(base) or states[0]['input']['value']!=intent['beforeValue'] or
                states[0]['input']['key']!=intent['inputKey'] or states[0]['result']['key']!=intent['resultKey'] or
                not _receipt(run,probe,states[0],states[-1],intent,index==0)):return None,0
            for step,q in enumerate(states):
                if _identity(q)!=_identity(base) or not M._near(base['input']['box'],q['input']['box'],4):return None,0
                ms=_metrics(q)
                for n in NAMES:
                    old=_metrics(base)[n]
                    anchors[n]=T._fit(old['box'],ms[n]['box'],anchors[n])
                    if not anchors[n] or not M._near(old['labelBox'],ms[n]['labelBox'],4):return None,0
                if index and step:
                    if end is None:end=q
                    if q['input']['value']!=target or _sig(q)!=_sig(end) or any(
                        not M._near(_metrics(end)[n]['box'],ms[n]['box'],3) for n in NAMES):return None,0
                elif _sig(q)!=_sig(base) or any(not M._near(_metrics(base)[n]['box'],ms[n]['box'],3) for n in NAMES):return None,0
            frames=M._frames(run)
            if not frames:return None,0
            captures.append((states,frames))
        if previous and (previous.get('inputKey')!=intent['inputKey'] or previous.get('resultKey')!=intent['resultKey'] or
                         previous.get('labelKey')!=base['result']['labelKey'] or previous.get('afterSig')!=_sig(base)):return None,0
        scores=[];result_rois={};label_rois={}
        for n in NAMES:
            old=_metrics(base)[n]; new=_metrics(end)[n]; ob=old['box']; nb=new['box']
            if old['value']==new['value']:return None,0
            control=captures[0][1]; stable=[_digit_glyph(im,ob) for im in control]
            if not all(stable) or min(M._jaccard(stable[0],q) for q in stable[1:])<.72:return None,0
            control_crop=[M._crop(im,nb) for im in control]
            noise=max(M._delta(control_crop[0],q) for q in control_crop[1:])
            replay=[];verified=[]
            for states,frames in captures[1:]:
                before,early,late=(_digit_glyph(im,_metrics(q)[n]['box']) for q,im in zip(states,frames))
                crop=[M._crop(im,nb) for im in frames]; diff=min(M._delta(crop[0],z) for z in crop[1:])
                if (not all((before,early,late)) or M._jaccard(before,stable[0])<.68 or
                    M._jaccard(early,late)<.74 or M._jaccard(before,late)>.84 or
                    diff<max(9,noise*3+5,.061*crop[0].width*crop[0].height)):return None,0
                replay.append(late);verified.append(diff)
            if M._jaccard(*replay)<.72:return None,0
            scores.append(min(verified));result_rois[n]=M._roi([nb])
            lm=[T._glyph(im,_metrics(q)[n]['labelBox']) for states,frames in captures for q,im in zip(states,frames)]
            if all(lm) and min(M._jaccard(lm[0],u) for u in lm[1:])>=.66:
                label_rois[n]=M._roi([new['labelBox']])
        word=end['result'];roi=result_rois['words'];pixels=min(scores)
        values={n:_metrics(end)[n]['value'] for n in NAMES}
        labels={n:_metrics(end)[n]['label'] for n in NAMES}
        s=dict(kind=KIND,key=key,scope=SCOPE,proofKind=PROOF,probe=probe,inputKey=intent['inputKey'],resultKey=intent['resultKey'],
               labelKey=word['labelKey'],resultLabel=word['label'],beforeSig=_sig(base),afterSig=_sig(end),value=word['value'],
               metricValues=values,metricLabels=labels,metricROIs=result_rois,metricLabelROIs=label_rois,
               literalText=True,resultROI=roi,labelROI=label_rois.get('words'),persistenceProved=False)
        return dict(surface=s,matched=[word['value']],visibleResult=word['value'],resultIsLiteralText=True,
                    resultROI=roi,targetROI=roi,effect=roi,region=roi,pixels=pixels,hoverUnchanged=True,independentReplays=2),pixels
    except (OSError,ValueError,TypeError,OverflowError,KeyError,IndexError,AttributeError):
        return None,0
