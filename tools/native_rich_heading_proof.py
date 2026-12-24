"""Prove only an original formatted heading's first native text line changed."""
import hashlib
import json
import re

from tools import markup_proof as M
from tools import native_document_title_proof as D

KIND='native-rich-heading-preview'
SCOPE=KIND+'/v1'
OP='rich_heading_preview'
PROBE='rich-heading:preview'
SAMPLE='Draft for launch'
_KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|semantic:(?:(?:section|main|article)-rich-heading|rich-edit-toggle))\Z')


def _key(x):
    return type(x) is str and bool(_KEY.fullmatch(x))


def _record(v):
    if type(v) is not dict or v.get('kind')!=KIND:return None
    k,t,stamp,url=(v.get(x) for x in ('key','toggleKey','stamp','url'))
    text,ctx,struct,edit=(v.get(x) for x in ('heading','contextSha256','structureSha256','editable'))
    box,glyph,band=(M._rect(v.get(x)) for x in ('box','glyphBox','contextBox'))
    if (not _key(k) or not _key(t) or k==t or not D._finite(stamp) or stamp<=0 or not D._url(url)
            or type(text) is not str or not D._TEXT.fullmatch(text) or D._RISK.search(text)
            or not all(type(x) is str and D._HASH.fullmatch(x) for x in (ctx,struct))
            or type(edit) is not bool or not box or not glyph or not band
            or not 24<=glyph[2]<=1000 or not 10<=glyph[3]<=125 or glyph[2]*glyph[3]>135000
            or glyph[0]<box[0]-2 or glyph[0]+glyph[2]>box[0]+box[2]+2
            or glyph[1]<box[1]-16 or glyph[1]+glyph[3]>box[1]+box[3]+16
            or not 24<=band[2]<=900 or not 9<=band[3]<=90
            or band[1]<glyph[1]+glyph[3] or D._overlap(glyph,band)):
        return None
    return dict(key=k,toggleKey=t,stamp=stamp,url=url,heading=text,editable=edit,box=box,glyph=glyph,
                context=band,contextSha256=ctx,structureSha256=struct)


def _find(records,key):
    records=[records] if isinstance(records,dict) else records
    if not isinstance(records,(tuple,list)) or len(records)>120:return None
    r=[v for v in records if isinstance(v,dict) and v.get('kind')==KIND and v.get('key')==key]
    return _record(r[0]) if len(r)==1 else None


def _identity(r):
    return tuple(r[k] for k in ('key','toggleKey','url','contextSha256','structureSha256'))


def _hash(*values):
    return hashlib.sha256(json.dumps(values,ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def _sig(r):
    return _hash(SCOPE,_identity(r),r['heading'],r['editable'])


def state_at(records,surface):
    if not isinstance(surface,dict):return None
    s=surface.get('surface',surface)
    if not isinstance(s,dict) or s.get('kind')!=KIND or s.get('scope')!=SCOPE:return None
    r=_find(records,s.get('key'))
    return _sig(r) if r and all(r[k]==s.get(k) for k in ('toggleKey','contextSha256','structureSha256')) else None


def _same_geometry(a,b):
    return M._near(a['glyph'],b['glyph'],4) and M._near(a['context'],b['context'],3)


def _shape(a,b):
    return (_identity(a)==_identity(b) and a['stamp']==b['stamp']
            and abs(a['glyph'][0]-b['glyph'][0])<=14 and abs(a['glyph'][1]-b['glyph'][1])<=12
            and abs(a['glyph'][3]-b['glyph'][3])<=10 and M._near(a['context'],b['context'],3)
            and M._near(a['box'],b['box'],18,height=False))


def verify(negative,one,two,plan):
    if not isinstance(plan,(list,tuple)) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    p=plan[0];row=p.get('row')
    if (p.get('op')!=OP or p.get('value')!=PROBE or not isinstance(row,dict)
            or not _key(row.get('richHeadingKey')) or not _key(row.get('richToggleKey'))):return None,0
    k,t=row['richHeadingKey'],row['richToggleKey']
    groups=[];stamps=set();open_boxes=[];toggle_boxes=[];baseline=None
    try:
        for i,run in enumerate((negative,one,two)):
            if not isinstance(run,dict):return None,0
            rec=run.get('richHeadingReceipt');surface=run.get('surfaces')
            if not isinstance(rec,dict) or not isinstance(surface,(tuple,list)) or len(surface)!=3:return None,0
            states=[_find(x,k) for x in surface]
            a,b,c=(_record(rec.get(x)) for x in ('before','started','after'))
            clocks=[rec.get(x) for x in ('openedAt','at','previewAt')]
            ob,tb=(M._rect(rec.get(x)) for x in ('openBox','toggleBox'))
            decoded=D._frames(run)
            if (not all(states) or not all((a,b,c,ob,tb,decoded)) or not all(map(D._finite,clocks))
                    or rec.get('modeOnlyControl') is not (i==0) or rec.get('sameElementBeforeAfter') is not True
                    or rec.get('originalStructureKept') is not True or rec.get('savesClaimed') is not False):
                return None,0
            times,frames=decoded
            if (not times[0]-.10<=clocks[0]<clocks[1]<clocks[2]<=times[1]+.10
                    or clocks[1]-clocks[0]<.145 or clocks[2]-clocks[1]<.175):return None,0
            start,early,end=states
            if (start['stamp'] in stamps or start['toggleKey']!=t or start['heading']==SAMPLE
                    or any(x['editable'] for x in (*states,a,c)) or b['editable'] is not True
                    or _sig(start)!=_sig(a) or _sig(end)!=_sig(c) or b['heading']!=start['heading']
                    or not all(_shape(start,x) for x in (a,b,c,early,end))
                    or not _same_geometry(start,a) or not _same_geometry(start,b) or not _same_geometry(end,c)
                    or not _same_geometry(early,end) or
                    any(D._overlap(x,q) for x in (start['glyph'],end['glyph'],start['context']) for q in (ob,tb))):
                return None,0
            if baseline is None:baseline=start
            if _sig(start)!=_sig(baseline) or not _same_geometry(start,baseline):return None,0
            if open_boxes and (not M._near(ob,open_boxes[0],5) or not M._near(tb,toggle_boxes[0],5)):
                return None,0
            want=start['heading'] if i==0 else SAMPLE
            if early['heading']!=want or end['heading']!=want:return None,0
            if i==2 and not _same_geometry(end,groups[1][0][-1]):return None,0
            groups.append((states,frames));stamps.add(start['stamp']);open_boxes.append(ob);toggle_boxes.append(tb)
        markers=open_boxes+toggle_boxes
        pixels=D._visual(groups,markers)
        context=D._context_roi(groups,markers)
        if not pixels or not context:return None,0
        start,_,end=groups[1][0]
        region=M._roi([end['glyph']]); start_sig,end_sig=_sig(start),_sig(end)
        surface=dict(kind=KIND,scope=SCOPE,probe=PROBE,key=k,toggleKey=t,heading=SAMPLE,value=SAMPLE,
            originalHeading=start['heading'],resultROI=region,contextROI=context,
            contextSha256=end['contextSha256'],structureSha256=end['structureSha256'],beforeSig=start_sig,
            afterSig=end_sig,claimSig=_hash(SCOPE,start_sig,end_sig,PROBE),literalText=True,
            originalHeadingIdentityKept=True,originalStructureKept=True,editingActivationVerified=True,
            viewerModeConfirmed=True,modeOnlyControlKeptTitle=True,savesClaimed=False,persistenceProved=False,
            independentPreviewSessions=2)
        return dict(matched=[SAMPLE],visibleResult=SAMPLE,region=region,targetROI=region,resultROI=region,effect=region,
                    pixels=pixels,resultIsLiteralText=True,surface=surface,independentReplays=2,
                    negativeTitleUnchanged=True),pixels
    except (ArithmeticError,ValueError,TypeError,OSError,KeyError,IndexError):
        return None,0
