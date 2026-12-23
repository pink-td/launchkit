"""Exact ordered visible subset evidence for an anonymous local sample collection."""
import hashlib
import json
import math
import re

from tools import markup_proof as M
from tools.data_reduction_proof import _stable_changes

KIND='native-collection-filter'
SCOPE='native-collection-filter/v1'
OP='filter_step'
FIRST='filter:first'
CONTRAST='filter:contrast'
KEY=re.compile(r'[A-Za-z0-9._:/ -]{1,150}')
CELL=re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._()-]{0,59}')
SAFE_OPT=re.compile(r'[a-z][a-z0-9 _-]{0,30}',re.I)
RISK=re.compile(r'\b(?:email|e-mail|phone|mobile|address|account|password|credential|secret|token|member|customer|patient|identity|username|personal data|user id|ip address)\b',re.I)
PHONE=re.compile(r'(?:\d[ .()-]*){7,}')
PUBLIC={
    'category':frozenset(('books','music','movies','games','food','tools','travel','sports','science','art','design','math','history',
                          'hardware','software','office','home','garden','outdoor','electronics','clothing','accessories',
                          'fruit','vegetables','stationery','technology','education','general','news','resources','photos','videos')),
    'status':frozenset(('active','inactive','open','closed','new','pending','ready','hold','on hold','draft','done','completed',
                        'complete','planned','in progress','available','unavailable','todo','to do','not started','blocked','archived')),
    'type':frozenset(('article','video','image','document','note','book','music','audio','task','event','software','hardware',
                      'physical','digital','free','standard','basic','premium','public','general','template','tutorial','guide')),
    'group':frozenset(('north','south','east','west','central','alpha','beta','gamma','delta','red','blue','green','yellow',
                       'group a','group b','group c','group d','team a','team b','team c','team d')),
    'priority':frozenset(('low','medium','high','urgent','normal','critical','minor','major')),
}
LABEL=re.compile(r'(?:filter|search)(?:\s+(?:by|for|within))?(?:\s+(?:the )?(?:category|status|type|group|priority|items|table|list|records))?\s*:?',re.I)


def _plain(s):
    return isinstance(s,str) and bool(CELL.fullmatch(s)) and s==s.strip() and not RISK.search(s) and not PHONE.search(s)


def _key(s):
    return isinstance(s,str) and bool(KEY.fullmatch(s))


def _normalize(s):
    return s.strip().casefold()


def _option(s):
    return ' '.join(_normalize(s).replace('-',' ').replace('_',' ').split())


def _leaf(x,outer):
    if not isinstance(x,dict) or not _plain(x.get('text')):return None
    b=M._rect(x.get('box')); ink=M._rect(x.get('textBox'))
    if not b or not ink or not M._inside(outer,b) or not M._inside(b,ink):return None
    return x['text'],b,ink


def _cells(values,outer,width):
    if not isinstance(values,list) or len(values)!=width:return None
    data=[_leaf(x,outer) for x in values]
    if not all(data):return None
    if any(data[i][1][0]+data[i][1][2]>data[i+1][1][0]+1 for i in range(width-1)):return None
    centers=[z[2][1]+z[2][3]/2 for z in data]
    return tuple(data) if max(centers)-min(centers)<=9 else None


def _field(raw,col):
    if not isinstance(raw,dict) or not _key(raw.get('key')) or not M._rect(raw.get('box')):return None
    typ=raw.get('type');tag=raw.get('tag');label=raw.get('label'); v=raw.get('value'); opts=raw.get('options')
    if (not isinstance(label,str) or len(label)>55 or
        not (LABEL.fullmatch(label) or _normalize(label).rstrip(':')==col) or
        not isinstance(v,str) or len(v)>32 or not isinstance(opts,list) or len(opts)>24):return None
    norm=[]
    if tag=='input' and typ in ('text','search'):
        if opts or v and (not SAFE_OPT.fullmatch(v) or _normalize(v) not in PUBLIC[col]):return None
    elif tag=='select' and typ in ('select-one','select',''):
        if not 3<=len(opts)<=24:return None
        for q in opts:
            if not isinstance(q,dict):return None
            a,b=q.get('value'),q.get('label')
            if (not isinstance(a,str) or not isinstance(b,str) or len(a)>32 or len(b)>45 or
                (a and not SAFE_OPT.fullmatch(a)) or RISK.search(b)):return None
            norm.append((a,b))
        if len(set(k for k,_ in norm))!=len(norm) or v not in {k for k,_ in norm}:return None
    else:return None
    return dict(key=raw['key'],box=M._rect(raw['box']),label=label,tag=tag,type=typ,value=v,options=tuple(norm))


def _rec(records,key=None):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(tuple,list)) or len(records)>120:return None
    src=[v for v in records if isinstance(v,dict) and v.get('kind')==KIND and (key is None or v.get('key')==key)]
    if len(src)!=1:return None
    r=src[0]; col=r.get('collection'); stamp=r.get('stamp'); outer=M._rect(r.get('box'))
    if not _key(r.get('key')) or not outer or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or not isinstance(col,dict):return None
    head=col.get('headers'); data=col.get('rows'); idx=col.get('column'); cb=M._rect(col.get('box'))
    total=col.get('totalBodyRows'); hidden=col.get('hiddenBodyRows',0)
    if (not _key(col.get('key')) or not cb or not M._inside(outer,cb) or not isinstance(head,list) or not 2<=len(head)<=7 or
        type(idx) is not int or not 0<=idx<len(head) or type(total) is not int or type(hidden) is not int or hidden<0 or
        not isinstance(data,list) or not 2<=len(data)<=total<=18 or total!=len(data)+hidden):return None
    headers=_cells(head,cb,len(head))
    if not headers:return None
    labels=tuple(v[0] for v in headers); names=tuple(map(_normalize,labels)); cat=names[idx]
    if cat not in PUBLIC or len(set(names))!=len(names):return None
    if any(v in ('name','full name','owner','manager','assignee','contact','person','address','author','created by','user') for v in names):return None
    f=_field(r.get('field'),cat)
    if not f or f['key']==col['key'] or not M._inside(outer,f['box']) or M._overlaps(cb,f['box']):return None
    named=set(re.findall(r'[a-z]+',f['label'].casefold()))&set(PUBLIC)
    if named and named!={cat} or not named and sum(v in PUBLIC for v in names)!=1:return None
    rows=[]; boxes=[]; y=max(t[2][1]+t[2][3] for t in headers)
    for item in data:
        if not isinstance(item,dict):return None
        rb=M._rect(item.get('box'))
        if not rb or not M._inside(cb,rb) or rb[1]<y-2:return None
        values=_cells(item.get('cells'),rb,len(headers))
        if not values or any(abs(a[1][0]-b[1][0])>24 for a,b in zip(values,headers)):return None
        start=_normalize(values[idx][0])
        if start not in PUBLIC[cat]:return None
        y=rb[1]+rb[3];rows.append(values);boxes.append(rb)
    return dict(key=r['key'],stamp=stamp,field=f,identity=col['key'],box=cb,column=idx,category=cat,
                headers=headers,rows=tuple(rows),rowBoxes=tuple(boxes),total=total,hidden=hidden,
                matrix=tuple(tuple(c[0] for c in x) for x in rows))


def _neutral(f):
    if f['tag']=='input':return f['value']==''
    return any(a==f['value'] and _option(a) in ('','all','any') and
               re.fullmatch(r'(?:all|any)(?: (?:items|categories|statuses|types|groups|priorities|records))?',_normalize(b))
               for a,b in f['options'])


def _probes(base):
    f=base['field']; idx=base['column']; data=base['matrix']; options={}
    if not _neutral(f) or len(data)<4 or base['hidden'] or base['total']!=len(data):return []
    for row in data:
        label=row[idx]
        value=label
        if f['tag']=='select':
            candidates=[a for a,b in f['options'] if a and _option(a)==_normalize(label)==_normalize(b)]
            if len(candidates)!=1:continue
            value=candidates[0]
        wanted=_normalize(label)
        found=tuple(j for j,v in enumerate(data) if _normalize(v[idx])==wanted)
        if not 2<=len(found)<=len(data)-2:continue
        if wanted not in options:options[wanted]=(label,value,found)
    chosen=[options[k] for k in sorted(options)][:2]
    if len(chosen)!=2 or chosen[0][2]==chosen[1][2]:return []
    return [dict(key=stage,label=label,value=value,indices=idxs) for stage,(label,value,idxs) in zip((FIRST,CONTRAST),chosen)]


def probes(baseline):
    r=_rec(baseline)
    return [{k:x[k] for k in ('key','label','value')} for x in _probes(r)] if r else []


def _identity(r):
    f=r['field']
    return (r['key'],r['identity'],r['column'],tuple(x[0] for x in r['headers']),
            f['key'],f['label'],f['tag'],f['type'],f['options'])


def _sig(r):
    raw=[SCOPE,_identity(r),r['field']['value'],r['total'],r['hidden'],r['matrix']]
    return hashlib.sha256(json.dumps(raw,ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _surface(s):
    if not isinstance(s,dict):return {}
    v=s.get('surface',s)
    return v if isinstance(v,dict) and v.get('kind')==KIND and v.get('scope')==SCOPE else {}


def state_at(records,surface):
    s=_surface(surface);k=s.get('key')
    r=_rec(records,k) if _key(k) else None
    if not r or r['identity']!=s.get('collectionKey') or r['field']['key']!=s.get('fieldKey'):return None
    return _sig(r)


def _shape(base,state):
    return (_identity(base)==_identity(state) and
            M._near(base['box'],state['box'],4,height=False) and
            M._near(base['field']['box'],state['field']['box'],4) and
            all(M._near(a[j],b[j],4) for a,b in zip(base['headers'],state['headers']) for j in (1,2)))


def _layout(a,b):
    return (M._near(a['box'],b['box'],5) and len(a['rows'])==len(b['rows']) and
            all(M._near(x[j],y[j],4) for ar,br in zip(a['rows'],b['rows']) for x,y in zip(ar,br) for j in (1,2)))


def _glyph(im,b):
    return M._glyph(M._crop(im,b))


def _visual(groups,start,end):
    witnesses=[]
    for row,items in enumerate(end['rows']):
        proven=[]
        for c,(_,_,_) in enumerate(items):
            marks=[_glyph(im,st['rows'][row][c][2]) for states,fr in groups[1:] for st,im in zip(states[1:],fr[1:])]
            if all(m is not None for m in marks) and min(M._jaccard(marks[0],m) for m in marks[1:])>=.70:
                proven.append(items[c][2])
        if len(proven)>=2:witnesses.append(M._roi(proven))
    if len(witnesses)<2:return None,0
    drops=[]
    for i,old in enumerate(start['matrix']):
        if old in end['matrix']:continue
        evidence=[]
        for c,(_,_,where) in enumerate(start['rows'][i]):
            old_masks=[_glyph(fr[0],states[0]['rows'][i][c][2]) for states,fr in groups]
            if not all(m is not None for m in old_masks) or min(M._jaccard(old_masks[0],m) for m in old_masks[1:])<.66:continue
            n=_stable_changes(groups,where)
            if n>=max(9,round(where[2]*where[3]*.035)):evidence.append((where,n))
        if len(evidence)>=2:drops.append((evidence,sum(n for _,n in evidence)))
    if not drops:return None,0
    proofs,pixels=max(drops,key=lambda item:item[1])
    return (witnesses[:2],M._roi([b for b,_ in proofs])),pixels


def verify(negative,one,two,plan,*,prior=None):
    if not isinstance(plan,list) or not 1<=len(plan)<=8 or not isinstance(plan[-1],dict):return None,0
    p=plan[-1];row=p.get('row');k=row.get('filterKey') if isinstance(row,dict) else None; stage=p.get('value')
    old=_surface(prior)
    if (p.get('op')!=OP or stage not in (FIRST,CONTRAST) or not _key(k) or
        (prior is not None if stage==FIRST else old.get('probe')!=FIRST)):return None,0
    baseline=start=end=None;prepared=None; stamps=set();groups=[]
    try:
        for i,r in enumerate((negative,one,two)):
            if not isinstance(r,dict) or not isinstance(r.get('surfaces'),(tuple,list)) or len(r['surfaces'])!=3:return None,0
            receipt=r.get('filterReceipt')
            if not isinstance(receipt,dict):return None,0
            stamp=receipt.get('stamp')
            if (type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or stamp in stamps or
                receipt.get('sameDocument') is not True or receipt.get('control') is not (i==0) or
                receipt.get('key')!=k or receipt.get('phase')!=stage):return None,0
            stamps.add(stamp)
            base=_rec(receipt.get('baseline'),k); v=[_rec(q,k) for q in r['surfaces']]
            if (not base or not all(v) or base['stamp']!=stamp or
                any(x['stamp']!=stamp or not _shape(base,x) or
                    x['hidden'] and x['total']!=len(base['matrix']) for x in v) or
                row.get('box') is not None and not M._near(M._rect(row.get('box')),base['field']['box'],4)):return None,0
            if baseline is None:
                baseline=base
                prepared=_probes(base)
            if _sig(base)!=_sig(baseline) or not _layout(base,baseline) or not prepared:return None,0
            first,contrast=prepared
            choice=first if stage==FIRST else contrast
            before_value=base['field']['value'] if stage==FIRST else first['value']
            before_rows=base['matrix'] if stage==FIRST else tuple(base['matrix'][j] for j in first['indices'])
            after_rows=tuple(base['matrix'][j] for j in choice['indices'])
            if (receipt.get('valueBefore')!=before_value or receipt.get('valueAfter')!=(choice['value'] if i else before_value) or
                receipt.get('probeValue')!=choice['value'] or receipt.get('probeLabel')!=choice['label']):return None,0
            if start is None:start=v[0]
            for j,x in enumerate(v):
                positive=bool(i and j)
                if (x['matrix']!=(after_rows if positive else before_rows) or
                    x['field']['value']!=(choice['value'] if positive else before_value) or
                    x['box'][3]>base['box'][3]+4):return None,0
                if positive:
                    if end is None:end=x
                    if _sig(end)!=_sig(x) or not _layout(end,x):return None,0
                elif _sig(start)!=_sig(x) or not _layout(start,x):return None,0
            fr=M._frames(r)
            if not fr:return None,0
            groups.append((v,fr))
        if old and (old.get('key')!=k or old.get('collectionKey')!=start['identity'] or
                    old.get('fieldKey')!=start['field']['key'] or old.get('baselineSig')!=_sig(baseline) or
                    old.get('afterSig')!=_sig(start)):return None,0
        finding,pixels=_visual(groups,start,end)
        if not finding or pixels<18:return None,0
        retained,removed=finding; roi=M._roi([*(x[2] for x in end['headers']),*(c[2] for a in end['rows'] for c in a)])
        s=dict(kind=KIND,key=k,scope=SCOPE,probe=stage,collectionKey=end['identity'],fieldKey=end['field']['key'],
               baselineSig=_sig(baseline),beforeSig=_sig(start),afterSig=_sig(end),beforeCount=len(start['rows']),
               baselineCount=len(baseline['rows']),afterCount=len(end['rows']),resultROI=roi,retainedRowROIs=retained,
               removedRowWitnessROI=removed,literalText=False,persistenceProved=False)
        text=f'{len(end["rows"])} matching rows remain in the same native collection'
        return dict(surface=s,matched=[text],visibleResult=text,resultIsLiteralText=False,resultROI=roi,
                    targetROI=roi,effect=roi,region=roi,pixels=pixels,independentReplays=2,hoverUnchanged=True),pixels
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,AttributeError,OSError):
        return None,0
