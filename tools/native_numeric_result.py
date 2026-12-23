"""Proof of repeatable visible calculator output; does not certify arithmetic."""
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import re

from tools import markup_proof as M

KIND='native-numeric-panel'
SCOPE='native-numeric-panel/v1'
PROBES=('numeric:a','numeric:b')
LABEL=re.compile(r'[A-Za-z][A-Za-z0-9 ()%/_.-]{1,43}')
RISK=re.compile(r'\b(?:password|email|phone|account|credential|secret|token|payment|routing|login|error|invalid|warning)\b',re.I)
PASSIVE_PAYMENT=re.compile(r'(?:monthly|total) payment',re.I)
PASSIVE_AMOUNT=re.compile(r'[+-]?[$\u20ac\u00a3]?(?:0|[1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2})\.[0-9]{2}')
NUMBER=re.compile(r'(?P<sign>[+-])?(?P<currency>[$\u20ac\u00a3])? ?(?P<amount>(?:0|[1-9]\d{0,11}|[1-9]\d{0,2}(?:,\d{3}){1,3})(?:\.\d{1,8})?)(?P<unit>%| (?:units?|items?|hours?|minutes?|seconds?|days?|kg|g|km|m|cm|mm|mi|ft|in|lb|oz|l|ml|kwh|kw))?',re.I)

OBSERVE_JS=r"""
() => {
 if(location.origin!=='https://preview.invalid'||innerWidth!==1600||innerHeight!==1000||
    !document.body?.isConnected||visualViewport?.scale!==1)return [];
 const hidden='[hidden],[inert],[aria-hidden=true],template,pre,code,script,noscript,dialog,[role=dialog],nav,aside';
 const interactive='input,textarea,select,button,a[href],[contenteditable]:not([contenteditable=false]),[role=button],[role=link],[role=textbox],[tabindex]:not([tabindex="-1"])';
 const unsafe=/\b(?:password|email|phone|account|credential|secret|token|payment|routing|login|error|invalid|warning)\b/i;
 const panelName=/^(?:(?:[A-Za-z][A-Za-z0-9-]{0,17} ){0,3}(?:results?|summary|outputs?)|calculated values)$/i;
 const badName=/\b(?:apply|application|submit|billing|invoice|exchange|transfer|checkout|settings|profile|security)\b/i;
 const passivePayment=/^(?:monthly|total) payment$/i;
 const passiveAmount=/^[+-]?[$\u20ac\u00a3]?(?:0|[1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2})\.[0-9]{2}$/;
 const value=/^[+-]?[$\u20ac\u00a3]? ?(?:0|[1-9]\d{0,11}|[1-9]\d{0,2}(?:,\d{3}){1,3})(?:\.\d{1,8})?(?:%| (?:units?|items?|hours?|minutes?|seconds?|days?|kg|g|km|m|cm|mm|mi|ft|in|lb|oz|l|ml|kwh|kw))?$/i;
 const label=/^[A-Za-z][A-Za-z0-9 ()%/_.-]{1,43}$/;
 const clean=t=>String(t||'').trim().replace(/\s+/g,' ');
 function id(e){
   if(e.id&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const out=[];
   for(let n=e;n&&n!==document.body&&out.length<7;n=n.parentElement){
     const p=n.parentElement;
     if(!p||p.children.length>9999)return null;
     out.unshift(Array.prototype.indexOf.call(p.children,n));
     if(p===document.body)return 'dom:'+out.join('/');
   }
   return null;
 }
 function geometry(e,r,hit=true){
   if(!r||![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<0||r.y<0||r.right>1600||r.bottom>1000||
      r.width<6||r.height<7||e.closest(hidden))return null;
   for(let n=e,z=0;n;n=n.parentElement){
     if(++z>30)return null;
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.3||s.contentVisibility==='hidden')return null;
   }
   if(hit&&!([.3,.5,.7].every(a=>{const h=document.elementFromPoint(r.x+r.width*a,r.y+r.height*.5);return h&&(h===e||e.contains(h));})))return null;
   return [r.x,r.y,r.width,r.height];
 }
 function leaf(e){
   if(!e||e.children.length||e.closest(interactive))return null;
   const ns=Array.from(e.childNodes);
   if(ns.length>7)return null;
   const a=ns.filter(n=>n.nodeType===3&&clean(n.nodeValue));
   if(a.length!==1)return null;
   const t=clean(a[0].nodeValue);
   if(!t||t.length>44||t!==clean(e.innerText))return null;
   const before=a[0].nodeValue.length-a[0].nodeValue.trimStart().length;
   const after=a[0].nodeValue.trimEnd().length;
   const range=document.createRange();range.setStart(a[0],before);range.setEnd(a[0],after);
   if(range.getClientRects().length!==1)return null;
   const b=geometry(e,range.getBoundingClientRect());
   return b?{t,b}:null;
 }
 const venues=document.querySelectorAll('section,article,aside,output,dl,[role=region],[role=status],[aria-label],[aria-labelledby],div:has(> h2),div:has(> h3)');
 if(venues.length>1200)return [];
 const found=[];
 for(const e of venues){
   if(e.closest(interactive)||e.querySelector(interactive)||e.closest('form'))continue;
   const ident=id(e), b=geometry(e,e.getBoundingClientRect());
   if(!ident||!b||b[2]<75||b[3]<28)continue;
   const labelId=clean(e.getAttribute('aria-labelledby'));
   const ext=labelId&&/^[a-zA-Z][a-zA-Z0-9_.:-]{0,63}$/.test(labelId)?leaf(document.getElementById(labelId)):null;
   const heads=Array.from(e.children).slice(0,12).filter(n=>n.matches('h1,h2,h3,h4,legend,[role=heading]')).map(leaf).filter(Boolean);
   const div=e.matches('div');
   const name=clean(div?(heads.length===1&&heads[0].t)||'':e.getAttribute('aria-label')||(ext&&ext.t)||(heads.length===1&&heads[0].t)||'');
   if(name.length>68||!panelName.test(name)||unsafe.test(name)||badName.test(name))continue;
   if(div&&(b[2]>1200||b[3]>650||b[2]*b[3]>640000))continue;
   const candidates=e.querySelectorAll('dd,output,span,strong,b,p,div,[role=status]');
   if(candidates.length>250)continue;
   const rows=[];
   for(const v of candidates){
     const l=v.previousElementSibling;
     if(!l||!l.matches('dt,span,label,strong,b,p,div')||l.parentElement!==v.parentElement)continue;
     if(v.matches('dd')&&(!l.matches('dt')||!v.closest('dl')))continue;
     const a=leaf(l), z=leaf(v);
     if(!a||!z||!label.test(a.t)||badName.test(a.t)||!value.test(z.t)||
        (unsafe.test(a.t)&&!(passivePayment.test(a.t)&&passiveAmount.test(z.t))))continue;
     if(Math.abs(a.b[0]-z.b[0])>600||Math.abs(a.b[1]-z.b[1])>115||
        rows.some(r=>r.label.toLowerCase()===a.t.toLowerCase())){rows.length=0;break;}
     const textKey=id(v), labelKey=id(l);
     if(!textKey||textKey===ident||rows.some(r=>r.textKey===textKey)){rows.length=0;break;}
     rows.push({slot:rows.length,label:a.t,value:z.t,textKey,box:z.b,labelKey,labelBox:a.b});
     if(rows.length>8){rows.length=0;break;}
   }
   if(rows.length>=2)found.push({kind:'native-numeric-panel',key:ident,stamp:performance.timeOrigin,box:b,rows,div});
   if(found.length>8)return [];
 }
 if(found.length>1&&found.some(p=>p.div))return [];
 return found.map(({div,...p})=>p);
}
"""


def _equiv(value):
    if not isinstance(value,str) or len(value)>36:return None
    m=NUMBER.fullmatch(value)
    if not m:return None
    try: val=Decimal((m['sign'] or '')+m['amount'].replace(',',''))
    except InvalidOperation:return None
    return {val,val/100} if m['unit']=='%' else {val}


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(tuple,list)) or len(records)>120:return None
    hits=[x for x in records if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(hits)!=1:return None
    p=hits[0]; rows=p.get('rows'); box=M._rect(p.get('box')); stamp=p.get('stamp')
    if (not box or type(stamp) not in (float,int) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(rows,list) or not 2<=len(rows)<=8):return None
    labels=set(); places=[]; keys=set()
    for i,r in enumerate(rows):
        if not isinstance(r,dict) or type(r.get('slot')) is not int or r['slot']!=i:return None
        lab=r.get('label'); place=M._rect(r.get('box')); text_key=r.get('textKey')
        if not isinstance(text_key,str) or not M.KEY.fullmatch(text_key) or text_key==key or text_key in keys:return None
        keys.add(text_key)
        if (not isinstance(lab,str) or not LABEL.fullmatch(lab) or (RISK.search(lab) and not (
            PASSIVE_PAYMENT.fullmatch(lab) and isinstance(r.get('value'),str) and PASSIVE_AMOUNT.fullmatch(r['value']))) or lab.lower() in labels or
            not place or not M._inside(box,place) or any(M._overlaps(z,place) for z in places) or not _equiv(r.get('value'))):return None
        labels.add(lab.lower());places.append(place)
    return p


def _sig(p):
    values=[(r['textKey'],r['label'],r['value']) for r in p['rows']]
    return hashlib.sha256(json.dumps([SCOPE,p['key'],values],separators=(',',':')).encode()).hexdigest()


def _surface(s):
    if not isinstance(s,dict):return {}
    s=s.get('surface',s)
    return s if isinstance(s,dict) and s.get('kind')==KIND and s.get('scope')==SCOPE else {}


def state_at(records,surface):
    s=_surface(surface);key=s.get('key')
    p=_rec(records,key) if isinstance(key,str) and M.KEY.fullmatch(key) else None
    return _sig(p) if p else None


def preserved(before,after,surface):
    s=_surface(surface)
    earlier=state_at(before,s); later=state_at(after,s)
    return bool(earlier and earlier==later==s.get('afterSig'))


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or not 1<=len(plan)<=8 or not all(isinstance(x,dict) and isinstance(x.get('row'),dict) for x in plan):
        return None,0
    p=plan[-1];row=p['row'];key=row.get('numericPanelKey'); slot=row.get('numericSlot')
    inputs=p.get('numericInputs',row.get('numericInputs'))
    if (p.get('value') not in PROBES or not isinstance(key,str) or not M.KEY.fullmatch(key) or
        type(slot) is not int or not 0<=slot<=7 or not isinstance(inputs,(list,tuple)) or
        not 1<=len(inputs)<=8 or any(not _equiv(x) for x in inputs)):return None,0
    submitted=set().union(*map(_equiv,inputs))
    action_boxes=[M._rect(x['row'].get('box')) for x in plan]
    field_boxes=p.get('numericFieldBoxes',row.get('numericFieldBoxes'))
    if field_boxes is not None:
        if not isinstance(field_boxes,(list,tuple)) or not len(inputs)<=len(field_boxes)<=12:return None,0
        action_boxes.extend(M._rect(b) for b in field_boxes)
    if not all(action_boxes):return None,0
    captures=[]; stamps=set(); old=new=None; align=None; label_anchor=None
    try:
        for k,run in enumerate((negative,one,two)):
            if not isinstance(run,dict) or not isinstance(run.get('surfaces'),(list,tuple)) or len(run['surfaces'])!=3:return None,0
            rs=[_rec(x,key) for x in run['surfaces']]
            if not all(rs):return None,0
            if rs[0]['stamp'] in stamps or any(x['stamp']!=rs[0]['stamp'] for x in rs):return None,0
            stamps.add(rs[0]['stamp'])
            if old is None:old=rs[0]
            oi=old['rows']
            if slot>=len(oi):return None,0
            if align is None:
                align=[{0,.5,1} for _ in oi]
                r=oi[slot]; label_box=M._rect(r.get('labelBox')); lk=r.get('labelKey')
                if label_box and isinstance(lk,str) and M.KEY.fullmatch(lk) and lk!=r['textKey']:
                    label_anchor=(lk,label_box)
            for x in rs:
                if (len(x['rows'])!=len(oi) or not M._near(old['box'],x['box'],4) or
                    any(M._overlaps(b,x['box']) for b in action_boxes)):return None,0
                for j,(y,z) in enumerate(zip(x['rows'],oi)):
                    dx,dy,dw,dh=map(float,y['box']); bx,by,bw,bh=map(float,z['box'])
                    if (y['label']!=z['label'] or y['textKey']!=z['textKey'] or abs(dy-by)>4 or abs(dh-bh)>4 or
                        abs(dw-bw)>145 or max(dw,bw)>3.5*min(dw,bw)+18):return None,0
                    align[j]={a for a in align[j] if abs((dx+a*dw)-(bx+a*bw))<=4}
                    if not align[j]:return None,0
                if label_anchor:
                    q=x['rows'][slot]; b=M._rect(q.get('labelBox'))
                    if (q.get('labelKey')!=label_anchor[0] or not b or not M._near(b,label_anchor[1],3)
                        or not M._inside(x['box'],b) or any(M._overlaps(b,z['box']) for z in x['rows'])
                        or any(M._overlaps(b,z) for z in action_boxes)):label_anchor=None
            if _sig(rs[0])!=_sig(old):return None,0
            if not k:
                if any(_sig(x)!=_sig(old) for x in rs):return None,0
            else:
                if new is None:new=rs[1]
                if any(_sig(x)!=_sig(new) or not M._near(x['rows'][slot]['box'],new['rows'][slot]['box'],3)
                       for x in rs[1:]):return None,0
            fr=M._frames(run)
            if not fr:return None,0
            captures.append(fr)
        prev=old['rows'][slot]; result=new['rows'][slot]; values=[_equiv(x['value']) for x in new['rows']]
        want=values[slot]
        if (want & _equiv(prev['value']) or want & submitted or
            all(want & x for x in values) or any(want & _equiv(x['value']) for x in old['rows'])):return None,0
        box=result['box']
        control=[M._crop(im,box) for im in captures[0]]
        baseline=M._glyph(control[0]); masks=[]; scores=[]
        noise=max(M._delta(control[0],z) for z in control[1:])
        for frames in captures[1:]:
            a,b,c=(M._crop(im,box) for im in frames)
            diff=min(M._delta(a,b),M._delta(a,c))
            gb,gc=M._glyph(b),M._glyph(c)
            if (diff<max(32,.055*a.width*a.height,noise*3+16) or gb is None or gc is None or M._jaccard(gb,gc)<.75 or
                baseline is not None and M._jaccard(baseline,gc)>.78):return None,0
            masks.append(gc);scores.append(diff)
        if M._jaccard(*masks)<.72:return None,0
        roi=M._roi([box]); pixels=min(scores)
        s=dict(kind=KIND,key=key,scope=SCOPE,slot=slot,label=result['label'],probe=p['value'],
               beforeSig=_sig(old),afterSig=_sig(new),literalText=True,value=result['value'],
               arithmeticCertified=False,resultROI=roi,textKey=result['textKey'])
        if label_anchor:s['labelROI']=M._roi([label_anchor[1]])
        return dict(surface=s,matched=[result['value']],visibleResult=result['value'],resultIsLiteralText=True,
                    region=roi,effect=roi,resultROI=roi,targetROI=roi,pixels=pixels,independentReplays=2,hoverUnchanged=True),pixels
    except (ValueError,TypeError,OverflowError,OSError):
        return None,0
