"""Proof of an actual readonly native document title, never a save claim."""
import hashlib
import io
import json
import math
import re
from urllib.parse import urlsplit

from tools import markup_proof as M

KIND='native-document-title-preview'
SCOPE=KIND+'/v1'
OP='document_title_preview'
PROBE='document-title:preview'
SAMPLE='Launch notes preview'
_HASH=re.compile(r'[a-f0-9]{64}\Z')
_KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|semantic:(?:main-h1|article-h1|edit-preview-toggle))\Z')
_TEXT=re.compile(r"[\w][\w .?!&'’()-]{0,79}\Z",re.UNICODE)
_RISK=re.compile(r'\b(?:password|secret|account|credential|private|login|email|payment|token)\b',re.I)


def _key(v):
    return type(v) is str and bool(_KEY.fullmatch(v))


def _finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def _url(v):
    if type(v) is not str or len(v)>500:return False
    try:
        u=urlsplit(v)
        return u.scheme=='https' and u.netloc=='preview.invalid' and u.path.startswith('/') and not u.query and not u.fragment
    except ValueError:return False


def _record(v):
    if type(v) is not dict or v.get('kind')!=KIND:return None
    key,toggle,stamp,url=(v.get(k) for k in ('key','toggleKey','stamp','url'))
    head,ctx,edit=(v.get(k) for k in ('heading','contextSha256','editable'))
    box,glyph=M._rect(v.get('box')),M._rect(v.get('glyphBox'))
    if (not _key(key) or not _key(toggle) or key==toggle or not _finite(stamp) or stamp<=0 or not _url(url)
            or type(head) is not str or not _TEXT.fullmatch(head) or _RISK.search(head) or type(edit) is not bool
            or type(ctx) is not str or not _HASH.fullmatch(ctx) or not box or not glyph
            or not 24<=glyph[2]<=780 or not 10<=glyph[3]<=235 or glyph[2]*glyph[3]>135000):
        return None
    raw_lines=v.get('glyphLines',[glyph])
    if not isinstance(raw_lines,(list,tuple)) or not 1<=len(raw_lines)<=2:return None
    lines=tuple(M._rect(r) for r in raw_lines)
    if (not all(lines) or any(not 18<=l[2]<=780 or not 10<=l[3]<=125 or
        l[0]<box[0]-2 or l[0]+l[2]>box[0]+box[2]+2 or
        l[1]<box[1]-12 or l[1]+l[3]>box[1]+box[3]+12 for l in lines)
        or not M._near(_union(lines),glyph,.75)):
        return None
    if len(lines)==2:
        top,lower=lines
        dy=lower[1]-top[1]
        if not .68*min(top[3],lower[3])<=dy<=1.45*max(top[3],lower[3]):return None
    context=M._rect(v.get('contextBox'))
    if 'contextBox' in v and (not context or not 24<=context[2]<=760 or not 9<=context[3]<=90
                              or _overlap(context,glyph)):
        return None
    return dict(key=key,toggleKey=toggle,stamp=stamp,url=url,heading=head,contextSha256=ctx,editable=edit,
                box=box,glyph=glyph,lines=lines,context=context)


def _find(records,key):
    vals=[records] if isinstance(records,dict) else records
    if not isinstance(vals,(tuple,list)) or len(vals)>120:return None
    rows=[x for x in vals if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    return _record(rows[0]) if len(rows)==1 else None


def _identity(x):
    return tuple(x[k] for k in ('key','toggleKey','url','contextSha256'))


def _sig(x):
    b=json.dumps([SCOPE,_identity(x),x['heading'],x['editable']],ensure_ascii=True,separators=(',',':')).encode('ascii')
    return hashlib.sha256(b).hexdigest()


def state_at(records,surface):
    if not isinstance(surface,dict):return None
    s=surface.get('surface',surface)
    if not isinstance(s,dict) or s.get('kind')!=KIND or s.get('scope')!=SCOPE:return None
    r=_find(records,s.get('key'))
    return _sig(r) if r and r['toggleKey']==s.get('toggleKey') and r['contextSha256']==s.get('contextSha256') else None


def _frames(run):
    from PIL import Image
    raw=run.get('surfaceFrames')
    if raw is None:
        seq=run.get('frames')
        if not isinstance(seq,(list,tuple)) or len(seq)<3:return None
        raw=(seq[0],seq[-2],seq[-1])
    if not isinstance(raw,(list,tuple)) or len(raw)!=3:return None
    if any(not isinstance(r,(list,tuple)) or len(r)!=2 or not _finite(r[0])
           or type(r[1]) is not bytes or not 80<=len(r[1])<=5000000 for r in raw):
        return None
    clock=[r[0] for r in raw]
    if clock[1]-clock[0]<.12 or clock[2]-clock[1]<.15:return None
    frames=[]
    for _,data in raw:
        with Image.open(io.BytesIO(data)) as im:
            if im.size!=(1600,1000) or im.format not in ('PNG','JPEG'):return None
            frames.append(im.convert('RGB'))
    return clock,frames


def _mask(a,b):
    from PIL import ImageChops
    r,g,b=ImageChops.difference(a,b).split()
    return ImageChops.lighter(ImageChops.lighter(r,g),b).point(lambda d:255 if d>=27 else 0)


def _union(boxes):
    l=min(x for x,y,w,h in boxes);t=min(y for x,y,w,h in boxes)
    r=max(x+w for x,y,w,h in boxes);b=max(y+h for x,y,w,h in boxes)
    return l,t,r-l,b-t


def _overlap(a,b):
    return (min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0])>0
            and min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1])>0)


def _context_roi(groups,toggles):
    all_states=[s for states,_ in groups for s in states]
    if not any(s['context'] for s in all_states):return None
    box=groups[1][0][-1]['context']
    if (not box or any(not M._near(s['context'],box,3) for s in all_states)
            or any(_overlap(box,s['glyph']) for s in all_states)
            or any(_overlap(box,tb) for tb in toggles)):
        raise ValueError('native title context not independently bound')
    crops=[M._crop(im,s['context']) for states,frames in groups for s,im in zip(states,frames)]
    glyphs=[M._glyph(im.convert('L')) for im in crops]
    if not all(glyphs) or min(M._jaccard(glyphs[0],g) for g in glyphs[1:])<.78:
        raise ValueError('native title context lacks stable visible glyphs')
    anchor=M._crop(groups[1][1][-1],box)
    for states,frames in groups:
        for frame in frames:
            reference=M._crop(frame,box)
            if _mask(anchor,reference).histogram()[-1]>max(8,round(box[2]*box[3]*.035)):
                raise ValueError('native title context pixels changed')
    return M._roi([box])


def _shape(before,after):
    return (_identity(before)==_identity(after) and before['stamp']==after['stamp']
            and abs(before['glyph'][0]-after['glyph'][0])<=18
            and abs(before['glyph'][1]-after['glyph'][1])<=12
            and abs(before['lines'][0][3]-after['lines'][0][3])<=10
            and M._near(before['box'],after['box'],18,height=False))


def _same_glyph(a,b):
    return (M._near(a['glyph'],b['glyph'],4) and len(a['lines'])==len(b['lines'])
            and all(M._near(x,y,4) for x,y in zip(a['lines'],b['lines'])))


def _outside(a,b,markers):
    from PIL import ImageDraw
    d=_mask(a,b)
    draw=ImageDraw.Draw(d)
    for x,y,w,h in markers:
        draw.rectangle((x-14,y-14,x+w+14,y+h+14),fill=0)
    return d.histogram()[-1]


def _visual(groups,toggles):
    from PIL import ImageChops
    markers=[s['glyph'] for states,frames in groups for s in states]+toggles
    n,nf=groups[0]
    # Both appearances of the original heading and both appearances of the
    # sampled heading must actually be present as stable visible glyphs.
    before_masks=[M._glyph(M._crop(f[0],s[0]['glyph']).convert('L')) for s,f in groups]
    negative_masks=[M._glyph(M._crop(im,s['glyph']).convert('L')) for im,s in zip(nf[1:],n[1:])]
    positives=[M._glyph(M._crop(im,s['glyph']).convert('L')) for v,f in groups[1:] for im,s in zip(f[1:],v[1:])]
    if not all(before_masks+negative_masks+positives):return 0
    if (min(M._jaccard(before_masks[0],m) for m in before_masks[1:]+negative_masks)<.68
            or min(M._jaccard(positives[0],m) for m in positives[1:])<.78
            or max(M._jaccard(negative_masks[0],m) for m in positives)>.73):
        return 0
    # No global theme switch, celebration or unrelated UI movement.
    for states,frames in groups:
        if (_outside(frames[0],frames[2],markers)>12000 or _outside(nf[2],frames[2],markers)>6000
                or _outside(frames[1],frames[2],markers)>4500):
            return 0
    box=_union([s['glyph'] for states,_ in groups for s in states])
    if box[2]*box[3]>135000:return 0
    masks=[_mask(M._crop(nf[j],box),M._crop(f[j],box)) for _,f in groups[1:] for j in (1,2)]
    stable=masks[0]
    for m in masks[1:]:stable=ImageChops.darker(stable,m)
    q=stable.getbbox();count=stable.histogram()[-1]
    return count if q and q[2]-q[0]>=12 and q[3]-q[1]>=7 and count>=max(45,round(box[2]*box[3]*.019)) else 0


def verify(negative,one,two,plan):
    """Two true preview replays and the same mode switch without typing."""
    if not isinstance(plan,(list,tuple)) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    p=plan[0]; row=p.get('row')
    if (p.get('op')!=OP or p.get('value')!=PROBE or not isinstance(row,dict)
            or not _key(row.get('documentTitleKey')) or not _key(row.get('titleToggleKey'))):return None,0
    key,toggle=row['documentTitleKey'],row['titleToggleKey']
    groups=[];stamps=set();toggles=[];baseline=None
    try:
        for i,run in enumerate((negative,one,two)):
            if not isinstance(run,dict):return None,0
            receipt=run.get('documentTitleReceipt')
            snapshots=run.get('surfaces')
            if not isinstance(receipt,dict) or not isinstance(snapshots,(list,tuple)) or len(snapshots)!=3:return None,0
            states=[_find(v,key) for v in snapshots]
            b=_record(receipt.get('before'));a=_record(receipt.get('after'));tb=M._rect(receipt.get('toggleBox'))
            ra,pa=receipt.get('at'),receipt.get('previewAt')
            decoded=_frames(run)
            if (not all(states) or not b or not a or not tb or not decoded or not _finite(ra) or not _finite(pa)
                    or receipt.get('modeOnlyControl') is not (i==0)
                    or receipt.get('sameElementBeforeAfter') is not True or receipt.get('savesClaimed') is not False):
                return None,0
            times,frames=decoded
            if not times[0]-.10<=ra<=pa<=times[1]+.10:return None,0
            initial,early,end=states
            if (initial['stamp'] in stamps or initial['toggleKey']!=toggle or initial['heading']==SAMPLE
                    or initial['editable'] is not True or any(v['editable'] is not False for v in (early,end,a))
                    or b['editable'] is not True or _sig(b)!=_sig(initial) or _sig(a)!=_sig(end)
                    or (b['context']!=initial['context'] and not M._near(b['context'],initial['context'],3))
                    or (a['context']!=end['context'] and not M._near(a['context'],end['context'],3))
                    or not all(_shape(initial,v) for v in (b,early,end,a))):
                return None,0
            if baseline is None:baseline=initial
            if (_sig(initial)!=_sig(baseline) or not _same_glyph(initial,baseline)
                    or not _same_glyph(early,end) or not _same_glyph(a,end)
                    or not _same_glyph(b,initial) or (toggles and not M._near(tb,toggles[0],5))):
                return None,0
            want=initial['heading'] if i==0 else SAMPLE
            if early['heading']!=want or end['heading']!=want:return None,0
            if any(M._inside(box,tb) for box in (initial['box'],end['box'])):return None,0
            if i==2 and not _same_glyph(end,groups[1][0][-1]):return None,0
            stamps.add(initial['stamp']);toggles.append(tb);groups.append((states,frames))
        count=_visual(groups,toggles)
        if not count:return None,0
        start,_,end=groups[1][0]
        roi=M._roi([end['glyph']])
        context_roi=_context_roi(groups,toggles)
        surface=dict(kind=KIND,scope=SCOPE,probe=PROBE,key=key,toggleKey=toggle,beforeSig=_sig(start),
                     afterSig=_sig(end),resultROI=roi,contextSha256=end['contextSha256'],heading=SAMPLE,value=SAMPLE,originalHeading=start['heading'],
                     literalText=True,viewerModeConfirmed=True,modeOnlyControlKeptTitle=True,
                     originalHeadingIdentityKept=True,savesClaimed=False,persistenceProved=False,
                     independentPreviewSessions=2)
        if context_roi:surface['contextROI']=context_roi
        return dict(matched=[SAMPLE],visibleResult=SAMPLE,region=roi,targetROI=roi,resultROI=roi,effect=roi,
                    pixels=count,resultIsLiteralText=True,surface=surface,independentReplays=2,
                    negativeTitleUnchanged=True),count
    except (ArithmeticError,ValueError,TypeError,OSError,KeyError,IndexError):
        return None,0
