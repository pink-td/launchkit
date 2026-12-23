"""Exact value-level evidence of duplicate reduction in a native authored table."""
import hashlib
import json
import math
import re

from tools import markup_proof as M

KIND='native-data-reduction'
SOURCE='native-data-table'
SCOPE='native-data-reduction/v1'
OP='data_reduction'
PROBE='deduplicate'
CELL=re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}')
KEY=re.compile(r'[A-Za-z0-9._:/ -]{1,150}')
SHA=re.compile(r'[0-9a-f]{64}')


def _hash(*v):
    return hashlib.sha256(json.dumps(v,ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _value(v):
    return isinstance(v,str) and CELL.fullmatch(v) and v==v.strip()


def _expected(o):
    if not isinstance(o,dict) or set(o)-{'headers','rows','sha256'}:return None
    h=o.get('headers'); rs=o.get('rows'); source=o.get('sha256')
    if (not isinstance(h,(list,tuple)) or not 2<=len(h)<=5 or not all(_value(x) for x in h) or len(set(h))!=len(h) or
        not isinstance(rs,(list,tuple)) or not 3<=len(rs)<=12 or
        any(not isinstance(r,(list,tuple)) or len(r)!=len(h) or not all(_value(x) for x in r) for r in rs) or
        source is not None and (not isinstance(source,str) or not SHA.fullmatch(source))):return None
    old=tuple(tuple(r) for r in rs); new=tuple(dict.fromkeys(old))
    if not 2<=len(new)<len(old):return None
    removed=[i for i,r in enumerate(old) if r in old[:i]]
    return tuple(h),old,new,removed,source


def _cells(xs,container,estimate):
    if not isinstance(xs,(list,tuple)) or not 2<=len(xs)<=5:return None
    result=[]; boxes=[]; glyphs=[]
    for x in xs:
        if not isinstance(x,dict) or not _value(x.get('value')):return None
        b=M._rect(x.get('box')); ink=M._rect(x.get('textBox'))
        if (not b or not ink or not M._inside(container,b) or not M._inside(b,ink) or
            boxes and b[0]<boxes[-1][0]+boxes[-1][2]-1 or
            estimate is not None and abs(b[0]-estimate[len(boxes)][0])>34):return None
        boxes.append(b);glyphs.append(ink);result.append(x['value'])
    y=[b[1]+b[3]/2 for b in glyphs]
    return (tuple(result),boxes,glyphs) if max(y)-min(y)<=8 else None


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)) or len(records)>120:return None
    hits=[x for x in records if isinstance(x,dict) and x.get('kind')==SOURCE and x.get('key')==key]
    if len(hits)!=1:return None
    t=hits[0];box=M._rect(t.get('box'));stamp=t.get('stamp');rows=t.get('rows')
    if (not box or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or t.get('truncated') or
        not isinstance(rows,list) or len(rows)>12):return None
    head=_cells(t.get('headers'),box,None)
    if not head:return None
    seen=set(); y=max(b[1]+b[3] for b in head[2]); matrix=[]; geometry=[]; glyph_boxes=[]
    for r in rows:
        if not isinstance(r,dict):return None
        rb=M._rect(r.get('box'));rk=r.get('key')
        if not rb or rb[1]<y-2 or not M._inside(box,rb):return None
        if rk is not None:
            if not isinstance(rk,str) or not KEY.fullmatch(rk) or rk in seen:return None
            seen.add(rk)
        values=_cells(r.get('cells'),rb,head[1])
        if not values or len(values[0])!=len(head[0]):return None
        y=rb[1]+rb[3]
        matrix.append(values[0]);geometry.append(values[1]);glyph_boxes.append(values[2])
    return dict(key=key,stamp=stamp,box=box,header=head[0],headerGeometry=head[1],headerGlyphBoxes=head[2],
                matrix=tuple(matrix),geometry=geometry,glyphBoxes=glyph_boxes)


def _sig(r):
    return _hash(SCOPE,r['key'],r['header'],r['matrix'])


def _absent_sig(key):
    return _hash(SCOPE,key,'no-native-table-observed')


def _candidates(records):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(tuple,list)) or len(records)>120:return None
    items=[x for x in records if isinstance(x,dict) and x.get('kind')==SOURCE]
    if any(not isinstance(x.get('key'),str) or not KEY.fullmatch(x['key']) for x in items):return None
    return items


def _receipt(run,probe,negative,asset,key=None):
    q=run.get('dataReductionReceipt')
    if not isinstance(q,dict):return None
    stamp=q.get('stamp'); sha=q.get('sampleSha256')
    if (type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or
        q.get('sameDocument') is not True or q.get('control') is not negative or q.get('probe')!=probe or
        q.get('fileDelivered') is not (probe=='import' and not negative) or
        not isinstance(sha,str) or not SHA.fullmatch(sha) or asset is not None and sha!=asset or
        probe==PROBE and q.get('tableKey')!=key):
        return None
    return stamp,sha


def state_at(records,surface):
    if not isinstance(surface,dict):return None
    s=surface.get('surface',surface)
    if not isinstance(s,dict) or s.get('kind')!=KIND or s.get('scope')!=SCOPE:return None
    key=s.get('key')
    if not isinstance(key,str) or not KEY.fullmatch(key):return None
    p=_rec(records,key)
    candidates=_candidates(records)
    return (_sig(p) if p else _absent_sig(key) if candidates is not None and
            not any(z['key']==key for z in candidates) else None)


def _layout(a,b):
    return (M._near(a['box'],b['box'],4) and len(a['geometry'])==len(b['geometry']) and
            all(M._near(x,y,4) for name in ('geometry','glyphBoxes') for p,q in zip(a[name],b[name]) for x,y in zip(p,q)))


def _delta_mask(frames,box):
    from PIL import ImageChops
    p=[M._crop(f,box) for f in frames]
    return [ImageChops.difference(p[0],q).point(lambda z:255 if z>=32 else 0) for q in p[1:]]


def _stable_changes(groups,box):
    from PIL import ImageChops
    a,b=_delta_mask(groups[0][1],box)
    noise=ImageChops.lighter(a,b)
    masks=[x for _,shots in groups[1:] for x in _delta_mask(shots,box)]
    stable=masks[0]
    for m in masks[1:]:stable=ImageChops.darker(stable,m)
    return ImageChops.subtract(stable,noise).histogram()[-1]


def _glyph(frame,box):
    return M._glyph(M._crop(frame,box))


def _replay_glyph(groups,snapshot,row,col):
    early=[]
    for r,frames in groups:
        ix=(0,) if snapshot=='before' else (1,2)
        for i in ix:
            v=r[i]
            box=v['headerGlyphBoxes'][col] if row is None else v['glyphBoxes'][row][col]
            q=_glyph(frames[i],box)
            if q is None:return False
            early.append(q)
    return all(M._jaccard(early[0],q)>=.68 for q in early[1:])


def verify(negative,one,two,plan,expected):
    prepared=_expected(expected)
    if not prepared or not isinstance(plan,list) or not 1<=len(plan)<=12 or not isinstance(plan[-1],dict):return None,0
    final=plan[-1]; row=final.get('row')
    key=row.get('dataReductionKey') if isinstance(row,dict) else None
    if final.get('op')!=OP or final.get('value')!=PROBE or not isinstance(key,str) or not KEY.fullmatch(key):return None,0
    control=M._rect(row.get('box'))
    if not control:return None,0
    headers,original,filtered,removed,asset=prepared
    st=set(); groups=[];before=after=None
    try:
        for k,r in enumerate((negative,one,two)):
            if not isinstance(r,dict) or not isinstance(r.get('surfaces'),(list,tuple)) or len(r['surfaces'])!=3:return None,0
            receipt=_receipt(r,PROBE,k==0,asset,key)
            if not receipt:return None,0
            stamp,asset=receipt
            views=[_rec(x,key) for x in r['surfaces']]
            if not all(views) or stamp in st or any(x['stamp']!=stamp for x in views):return None,0
            st.add(stamp)
            if before is None:before=views[0]
            for j,v in enumerate(views):
                active=bool(k and j)
                want=filtered if active else original
                if (v['header']!=headers or v['matrix']!=want or M._overlaps(v['box'],control) or
                    not M._near(v['box'],before['box'],4,height=False) or
                    any(not M._near(a,b,4) for field in ('headerGeometry','headerGlyphBoxes')
                        for a,b in zip(v[field],before[field]))):return None,0
                if active:
                    if after is None:after=v
                    if not _layout(after,v) or v['box'][3]>before['box'][3]+4:return None,0
                elif not _layout(before,v):return None,0
            frames=M._frames(r)
            if not frames:return None,0
            groups.append((views,frames))
        if any(not _replay_glyph(groups,'before',None,j) or not _replay_glyph(groups[1:],'after',None,j)
               for j in range(len(headers))):return None,0
        # Every final physical native row retains its own distinct glyph
        # witnesses in the two early and two settled independent captures.
        for i in range(len(filtered)):
            if sum(_replay_glyph(groups[1:],'after',i,j) for j in range(len(headers)))<2:return None,0
        # At the original duplicate positions require the just-changed
        # native row pixels in BOTH positives, minus matched hover changes.
        pixels=0
        for i in removed:
            evidence=[]
            for col,roi in enumerate(before['glyphBoxes'][i]):
                if not _replay_glyph(groups,'before',i,col):continue
                amount=_stable_changes(groups,roi)
                if amount>=max(9,round(roi[2]*roi[3]*.038)):evidence.append(amount)
            if len(evidence)<2:return None,0
            pixels+=sum(evidence)
        if pixels<max(20,16*len(removed)):return None,0
        roi=M._roi([*after['headerGlyphBoxes'],*(v for row0 in after['glyphBoxes'] for v in row0)])
        claim=f'{len(original)} rows to {len(filtered)} after duplicate removal'
        s=dict(kind=KIND,key=key,scope=SCOPE,probe=PROBE,beforeSig=_sig(before),afterSig=_sig(after),
               beforeCount=len(original),afterCount=len(filtered),removedCount=len(removed),
               datasetFingerprint=_hash(headers,original,asset),resultROI=roi,literalText=False,
               orderedValueDeduplication=True,persistenceProved=False)
        if asset is not None:s['sourceSampleSha256']=asset
        return dict(surface=s,matched=[claim],visibleResult=claim,resultIsLiteralText=False,resultROI=roi,
                    targetROI=roi,effect=roi,region=roi,pixels=pixels,independentReplays=2,hoverUnchanged=True),pixels
    except (ValueError,TypeError,OSError,KeyError,IndexError,OverflowError,AttributeError):
        return None,0

def verify_import(negative,one,two,plan,expected):
    prepared=_expected(expected)
    if not prepared or not isinstance(plan,list) or not 1<=len(plan)<=12 or not isinstance(plan[-1],dict):return None,0
    final=plan[-1]; row=final.get('row')
    if final.get('op')!='choose_sample' or final.get('value')!='sample:csv-dedup' or not isinstance(row,dict):return None,0
    control=M._rect(row.get('box'))
    if not control:return None,0
    headers,original,_,duplicates,asset=prepared
    groups=[];stamps=set()
    try:
        model=None; key=None
        for k,r in enumerate((negative,one,two)):
            if not isinstance(r,dict) or not isinstance(r.get('surfaces'),(list,tuple)) or len(r['surfaces'])!=3:return None,0
            receipt=_receipt(r,'import',k==0,asset)
            if not receipt:return None,0
            stamp,asset=receipt
            if stamp in stamps:return None,0
            stamps.add(stamp)
            stages=[]
            for j,r0 in enumerate(r['surfaces']):
                candidates=_candidates(r0)
                if candidates is None:return None,0
                tables=[_rec(r0,x['key']) for x in candidates]
                if not all(tables) or any(v['stamp']!=stamp for v in tables):return None,0
                true=[v for v in tables if v['header']==headers and v['matrix']==original]
                if k and j:
                    if len(true)!=1 or M._overlaps(true[0]['box'],control):return None,0
                    found=true[0]
                    if key is None:key=found['key'];model=found
                    if found['key']!=key or not _layout(model,found) or any(
                        not M._near(a,b,4) for field in ('headerGeometry','headerGlyphBoxes')
                        for a,b in zip(model[field],found[field])):return None,0
                elif true:return None,0
                stages.append(tables)
            fr=M._frames(r)
            if not fr:return None,0
            groups.append((stages,fr))
        typed=[]
        for views,fr in groups:
            typed.append(([next((x for x in xs if x['key']==key),None) for xs in views],fr))
        starts=[*typed[0][0],typed[1][0][0],typed[2][0][0]]
        raw=_sig(starts[0]) if starts[0] else _absent_sig(key)
        if any((_sig(p) if p else _absent_sig(key))!=raw for p in starts):return None,0
        if row.get('dataReductionKey',key)!=key:return None,0
        # The original camera must contain the actual header, first row, and
        # every repeated authored row, not a new status line or an upload name.
        pixels=0
        for idx in [None,0,*duplicates]:
            local=[]
            geometry=model['headerGlyphBoxes'] if idx is None else model['glyphBoxes'][idx]
            for col,box in enumerate(geometry):
                if not _replay_glyph(typed[1:],'after',idx,col):continue
                amount=_stable_changes(typed,box)
                if amount>=max(9,round(box[2]*box[3]*.035)):local.append(amount)
            if len(local)<min(2,len(headers)):return None,0
            pixels+=sum(local)
        if pixels<35:return None,0
        roi=M._roi([*model['headerGlyphBoxes'],*(b for q in model['glyphBoxes'] for b in q)])
        claim=f'{len(original)} authored rows imported, including duplicates'
        s=dict(kind=KIND,key=key,scope=SCOPE,probe='import',beforeSig=raw,afterSig=_sig(model),
               beforeCount=len(starts[0]['matrix']) if starts[0] else 0,afterCount=len(original),
               datasetFingerprint=_hash(headers,original,asset),sourceSampleSha256=asset,
               resultROI=roi,literalText=False,authoredDuplicatesVisible=True,persistenceProved=False)
        return dict(surface=s,matched=[claim],visibleResult=claim,resultIsLiteralText=False,resultROI=roi,
                    targetROI=roi,effect=roi,region=roi,pixels=pixels,independentReplays=2,hoverUnchanged=True),pixels
    except (ValueError,TypeError,OSError,KeyError,IndexError,OverflowError,AttributeError):
        return None,0
