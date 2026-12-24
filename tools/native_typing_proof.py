"""Proof of native visible typing progress on an on-screen exercise prompt."""
from __future__ import annotations

import hashlib
import math
import re
from tools.native_board_proof import _captures, _crop, _diff, _near, _rect, _roi

OP='typing_exercise'
TAG='native-typing-field'
PROBES=('typing:begin','typing:continue')
WINDOW=6
CADENCE=105
SCOPE='visible-glyph-typing-v1'
SAFE_PROMPT=re.compile(r"""[A-Za-z ,.!?;:'"-]{14,260}""")
KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,7})')

JS=r"""
(contextOnly=false) => {
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return null;
 const clean=x=>String(x||'').trim().replace(/\s+/g,' ');
 const danger=/password|secret|token|credit|payment|login|log in|sign in|account|e[- ]?mail|enter (?:your|code)|address|phone|message|chat|comment|search/i;
 const excluded='form,dialog,[role=dialog],header,footer,nav,iframe,[hidden],[inert],[aria-hidden=true]';
 const rect=b=>b.width>=3&&b.height>=8&&b.left>=0&&b.top>=0&&b.right<=1600&&b.bottom<=1000?
   [b.left,b.top,b.width,b.height]:null;
 function visible(e,b,hit=true){
  if(!e||!b||e.closest(excluded))return false;
  for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
   const s=getComputedStyle(n);
   if(s.display==='none'||s.visibility!=='visible'||(+s.opacity<.55&&n!==e))return false;
  }
  const t=document.elementFromPoint(b[0]+b[2]/2,b[1]+b[3]/2);
  return !hit||!!t&&(t===e||e.contains(t));
 }
 function id(e){
  if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.getElementById(e.id)===e)return 'id:'+e.id;
  const p=[];
  for(let n=e;n&&n!==document.body&&n.parentElement&&p.length<8;n=n.parentElement){
   const q=Array.prototype.indexOf.call(n.parentElement.children,n);
   if(q<0||q>999)return null;p.unshift(q);
   if(n.parentElement===document.body)return 'dom:'+p.join('/');
  }
  return null;
 }
 function glyph(e){
  const t=e.firstChild;
  if(e.children.length||e.childNodes.length!==1||t?.nodeType!==3||typeof t.nodeValue!=='string'||t.nodeValue.length!==1)return null;
  const nbsp=t.nodeValue==='\u00a0';
  const c=nbsp?' ':t.nodeValue;
  if(!/[A-Za-z ,.!?;:'"-]/.test(c))return null;
  const q=document.createRange();q.selectNodeContents(e);
  const r=rect(q.getBoundingClientRect());
  // The animated cursor can blink. It is never itself evidence of a typed glyph.
  if((c!==' '||nbsp)&&!visible(e,r)||nbsp&&Number(getComputedStyle(e).opacity)<.55)return null;
  const state=[...e.classList,e.getAttribute('data-state')||'',e.getAttribute('data-status')||''].join(' ');
  const correct=/(?:^|\s)(?:correct|typed-correct|is-correct|is-typed|typed|matched)(?:\s|$)/i.test(state);
  const wrong=/(?:^|\s)(?:incorrect|wrong|error|mistake|typed-incorrect)(?:\s|$)/i.test(state);
  const css=getComputedStyle(e);
  return {c,mark:correct&&!wrong,wrong,r,style:[css.color,css.backgroundColor,css.textDecorationLine,css.fontWeight].join('|')};
 }
 function metric(root){
  const all=[];
  for(const label of [...root.querySelectorAll('div,span,p,label,small,dt,strong')].slice(0,850)){
   if(label.children.length)continue;
   const name=clean(label.textContent).toLowerCase();
   if(!/^(?:wpm|cpm|words per minute|characters per minute)$/.test(name)||!visible(label,rect(label.getBoundingClientRect())))continue;
   const group=label.parentElement;
   if(group.children.length!==2)continue;
   const other=[...group.children].find(e=>e!==label);
   if(other.children.length||!/^[0-9]{1,4}$/.test(clean(other.textContent)))continue;
   const rng=document.createRange();rng.selectNodeContents(other);
   const b=rect(rng.getBoundingClientRect());
   if(visible(other,b)&&id(other))all.push({key:id(other),name:/^(?:wpm|words)/.test(name)?'WPM':'CPM',value:Number(clean(other.textContent)),box:b});
  }
  return all.length===1?all[0]:null;
 }
 const result=[];
 for(const field of Array.from(document.querySelectorAll('textarea,input[type=text],input:not([type])')).slice(0,80)){
  const fieldBox=rect(field.getBoundingClientRect()), fieldKey=id(field);
  if(!fieldKey||!visible(field,fieldBox)||field.form||field.readOnly||field.disabled||field.maxLength>=0&&field.maxLength<24)continue;
  const name=clean([field.placeholder,field.getAttribute('aria-label'),...[...(field.labels||[])].map(e=>e.innerText)].join(' '));
  if(danger.test(name+' '+field.name+' '+field.id+' '+(field.getAttribute('autocomplete')||''))||
     !/\b(?:type|typing)\b/i.test(name)||!['','off'].includes(field.autocomplete))continue;
  for(let root=field.parentElement,d=0;root&&d<5;root=root.parentElement,d++){
   const heads=[...root.querySelectorAll('h1,h2,h3,[role=heading]')].slice(0,28).filter(h=>
     /^(?:(?:speed )?typing (?:test|practice|trainer|exercise|challenge)|practice typing|typing speed test)[! .]*$/i.test(clean(h.innerText))&&visible(h,rect(h.getBoundingClientRect())));
   if(heads.length!==1||root.querySelectorAll('textarea,input:not([type]),input[type=text]').length!==1)continue;
   const met=metric(root);
   if(!met)continue;
   if(contextOnly===true){result.push({id:fieldKey,box:fieldBox});break;}
   const ps=[];
   for(const pe of [...root.querySelectorAll('div,p,pre,[role=region]')].slice(0,400)){
    if(pe.children.length<14||pe.children.length>260||!id(pe))continue;
    const b=rect(pe.getBoundingClientRect());
    if(!visible(pe,b)||Math.abs(b[1]-fieldBox[1])>530)continue;
    const a=[...pe.children].map(glyph);
    if(a.some(x=>!x))continue;
    const txt=a.map(x=>x.c).join('');
    if(!/^[A-Za-z ,.!?;:'"-]{14,260}$/.test(txt)||!/[A-Za-z]{2,}\s+[A-Za-z]{2,}/.test(txt)||
       danger.test(txt)||a.slice(0,12).filter(g=>g.c!==' ').length<8)continue;
    ps.push({key:id(pe),txt,a});
   }
   if(ps.length!==1)continue;
   const p=ps[0];
   result.push({kind:'native-typing',key:fieldKey+'@'+p.key,fieldKey,fieldBox,name,
                documentStamp:performance.timeOrigin,focused:document.activeElement===field,entered:field.value===p.txt.slice(0,field.value.length)?field.value.length:-1,
                prompt:p.txt, marks:p.a.map(g=>g.mark?'1':g.wrong?'x':'0').join(''),
                glyphs:p.a.slice(0,24).map(g=>({box:g.r,style:g.style})),metric:met});
   break;
  }
 }
 return result.length===1?result[0]:null;
}
"""
class TypingRejected(ValueError):pass


def _letter_rect(box):
    # A hit-tested text Range can legitimately be narrower than a card.
    # Only these glyph subregions use the smaller native geometry; the
    # field, result metric and final pixel contrast gates are unchanged.
    if (not isinstance(box,(list,tuple)) or len(box)!=4 or
        any(type(v) not in (int,float) or not math.isfinite(v) for v in box)):return None
    x,y,w,h=box
    return tuple(box) if 0<=x and 0<=y and w>=3 and h>=8 and x+w<=1600 and y+h<=1000 else None


def _same_letter(a,b):
    return bool(_letter_rect(a) and _letter_rect(b) and max(abs(x-y) for x,y in zip(a,b))<=1.5)


def _fact(r):
    if not isinstance(r,dict) or r.get('kind')!='native-typing':return None
    stamp=r.get('documentStamp')
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0:return None
    key=r.get('key','');field=r.get('fieldKey','');prompt=r.get('prompt','')
    marks=r.get('marks','');met=r.get('metric');g=r.get('glyphs');enter=r.get('entered')
    if (not isinstance(key,str) or len(key.split('@'))!=2 or key.split('@')[0]!=field or
        not all(KEY.fullmatch(x) for x in key.split('@')) or
        not isinstance(marks,str) or not re.fullmatch(r'[01x]{14,260}',marks) or
        type(enter) is not int or not 0<=enter<=24 or not _rect(r.get('fieldBox')) or
        not isinstance(met,dict) or met.get('name') not in ('WPM','CPM') or not KEY.fullmatch(str(met.get('key',''))) or
        type(met.get('value')) is not int or not 0<=met['value']<=9999 or not _rect(met.get('box')) or
        not isinstance(g,list) or len(g)!=min(24,len(marks))):return None
    mask=r.get('letterMask');digest=r.get('promptSha256')
    if prompt:
        if not isinstance(prompt,str) or not SAFE_PROMPT.fullmatch(prompt) or len(prompt)!=len(marks):return None
        mask=''.join('0' if c==' ' else '1' for c in prompt[:24])
        digest=hashlib.sha256(prompt.encode('ascii')).hexdigest()
    if not re.fullmatch(r'[01]{'+str(min(24,len(marks)))+r'}',str(mask or '')) or not re.fullmatch(r'[a-f0-9]{64}',str(digest or '')):return None
    if any(not isinstance(z,dict) or not isinstance(z.get('style'),str) or
           (mask[i]=='1' and not _letter_rect(z.get('box'))) for i,z in enumerate(g)):return None
    return dict({k:v for k,v in r.items() if k!='prompt'},letterMask=mask,promptSha256=digest)


def _live(page):
    if not str(page.url).startswith('https://preview.invalid/'):return None,None
    raw=page.evaluate(JS)
    facts=_fact(raw)
    return facts,(raw.get('prompt') if facts else None)


def context_field(page):
    """Identify a unique typing-practice field without reading the shown exercise."""
    if not str(page.url).startswith('https://preview.invalid/'):return None
    x=page.evaluate(JS,True)
    if (not isinstance(x,dict) or set(x)!={'id','box'} or not isinstance(x['id'],str) or
        not KEY.fullmatch(x['id']) or not _rect(x['box'])):return None
    return dict(id=x['id'],box=list(x['box']))


def observe(page):
    return _live(page)[0]


def _row(f):
    phase=PROBES[1] if f['entered']==12 else PROBES[0]
    return dict(i=47000+PROBES.index(phase),id=f['fieldKey'],typingKey=f['key'],typingProbe=phase,
                label='Typing practice',tag=TAG,type=TAG,box=f['fieldBox'],form=False,hint='')


def candidate_rows(page):
    r=observe(page)
    return [_row(r)] if r and len(r['marks'])>=24 and r['entered'] in (0,12) and _prefix(r) else []


def _prefix(r):
    n=r['entered'];marks=r['marks']
    return ('x' not in marks and '1' not in marks[n:] and
            all(c=='0' or marks[i]=='1' for i,c in enumerate(r['letterMask'][:n])))


def _interact(page,row,value,checkpoint,positive):
    old,prompt=_live(page)
    if value not in PROBES:raise TypingRejected('invalid_typing_probe')
    base=12*PROBES.index(value)
    if (not old or old['entered']!=base or not _prefix(old) or not isinstance(row,dict) or
        any(_row(old)[k]!=row.get(k) for k in ('tag','type','id','typingKey','typingProbe')) or
        not _near(row.get('box'),old['fieldBox'])):raise TypingRejected('native_typing_target_changed')
    x,y,w,h=old['fieldBox']
    if positive and base==0:page.mouse.click(x+w/2,y+h/2)
    elif not positive:page.mouse.move(x+w/2,y+h/2)
    for start in (base,base+WINDOW):
        seen=observe(page)
        if (not seen or seen['key']!=old['key'] or seen['promptSha256']!=old['promptSha256'] or
            seen['entered']!=(start if positive else base)):raise TypingRejected('native_typing_continuity_changed')
        if positive:
            if not seen.get('focused'):raise TypingRejected('native_typing_focus_changed')
            page.keyboard.type(prompt[start:start+WINDOW],delay=CADENCE)
        else:
            page.wait_for_timeout(CADENCE*WINDOW)
        if start==base and checkpoint is not None:checkpoint()
    return True


def apply(page,row,value,checkpoint=None):return _interact(page,row,value,checkpoint,True)
def hover(page,row,value,checkpoint=None):return _interact(page,row,value,checkpoint,False)


def _facts(run,key):
    if not isinstance(run,dict):return None
    ss=run.get('surfaces')
    if not isinstance(ss,list) or len(ss)!=3:return None
    result=[]
    for snap in ss:
        a=[snap] if isinstance(snap,dict) else snap
        if not isinstance(a,list):return None
        c=[_fact(z) for z in a if isinstance(z,dict) and z.get('kind')=='native-typing' and z.get('key')==key]
        if len(c)!=1 or c[0] is None:return None
        result.append(c[0])
    begin=result[0]
    if any(z['promptSha256']!=begin['promptSha256'] or z['documentStamp']!=begin['documentStamp'] or z['metric']['key']!=begin['metric']['key'] or
           not _near(z['fieldBox'],begin['fieldBox']) for z in result):return None
    return result


def _changed(f,b,c,imgs,i):
    # Only the registered same-character patch, never a caret or another glyph.
    x,y,w,h=b['glyphs'][i]['box']
    if b['glyphs'][i]['style']==c['glyphs'][i]['style'] or not _same_letter(b['glyphs'][i]['box'],c['glyphs'][i]['box']):return 0
    delta=_diff(_crop(imgs[f],(x,y,w,h)),_crop(imgs[f+1],(x,y,w,h)))
    return delta if delta>=max(6,int(w*h*.07)) else 0


def _union(a,b):
    x,y=min(a[0],b[0]),min(a[1],b[1])
    return x,y,max(a[0]+a[2],b[0]+b[2])-x,max(a[1]+a[3],b[1]+b[3])-y


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    p=plan[0];row=p.get('row')
    phase=p.get('value')
    if p.get('op')!=OP or phase not in PROBES or not isinstance(row,dict) or row.get('tag')!=TAG:return None,0
    base=12*PROBES.index(phase)
    g=[_facts(r,row.get('typingKey')) for r in (negative,one,two)]
    if not all(g):return None,0
    pixels=[]; verified_boxes=[]
    try:
        for k,(r,st) in enumerate(zip((negative,one,two),g)):
            ims=_captures(r)
            if not ims or not _near(row.get('box'),st[0]['fieldBox']):return None,0
            enter=[t['entered'] for t in st]; speed=[t['metric']['value'] for t in st]
            text=st[0]['letterMask']
            if enter!=([base]*3 if k==0 else [base,base+WINDOW,base+2*WINDOW]):return None,0
            if (base==0 and speed[0]!=0) or (base and min(speed)<1):return None,0
            for t,cut in zip(st,enter):
                if ('x' in t['marks'] or '1' in t['marks'][cut:] or
                    any(t['marks'][i]!='1' for i in range(cut) if text[i]=='1')):return None,0
            metric_box=_union(st[0]['metric']['box'],st[2]['metric']['box'])
            metric_pixels=_diff(_crop(ims[0],metric_box),_crop(ims[-1],metric_box))
            if not k:
                if base==0 and (speed!=[0,0,0] or metric_pixels>5):return None,0
                for j in range(2):
                    if sum(bool(_changed(j,st[j],st[j+1],ims,i)) for i,c in enumerate(text) if base<=i<base+12 if c=='1')>1:return None,0
            else:
                if min(speed[1:])<=0 or (base==0 and metric_pixels<14):return None,0
                diffs=[]
                for j in range(2):
                    changed=[(i,_changed(j,st[j],st[j+1],ims,i)) for i in range(base+j*WINDOW,base+(j+1)*WINDOW) if text[i]=='1']
                    changed=[(i,p) for i,p in changed if p]
                    if len(changed)<3:return None,0
                    if k==1:verified_boxes.extend(st[-1]['glyphs'][i]['box'] for i,_ in changed)
                    diffs.extend(p for _,p in changed)
                pixels.append(metric_pixels if not base else sum(diffs))
    except (OSError,ValueError,TypeError):return None,0
    end=g[1][-1]
    m=end['metric']; result=('Practice started: 12 characters registered' if not base else 'Practice continued: 24 characters registered')
    band=verified_boxes[0]
    for b in verified_boxes[1:]:band=_union(band,b)
    roi=_roi(m['box']); key=end['key']
    def sig(stage):return hashlib.sha256(f'{SCOPE}:{key}:{stage}'.encode()).hexdigest()
    surface=dict(kind='native-typing',scope=SCOPE,key=key,phase=phase,metric=m['name'],observedMetric={'value':m['value'],'label':m['name']},glyphROI=_roi(band),promptSha256=_digest(end),
                 beforeSig=sig(str(base)),afterSig=sig(str(base+12)),verifiedGlyphCount=base+12)
    return dict(matched=[result],visibleResult=str(m['value']),resultIsLiteralText=True,
                surface=surface,region=roi,effect=roi,targetROI=roi,resultROI=roi,
                pixels=min(pixels),independentReplays=2,hoverUnchanged=True,negativeControlPassed=True),min(pixels)




def _digest(record):
    return record['promptSha256']


def _surface(v):
    return v.get('surface',v) if isinstance(v,dict) else {}


def shows(run,phaseIndex,surface):
    s=_surface(surface);phase=s.get('phase')
    if (s.get('kind')!='native-typing' or s.get('scope')!=SCOPE or phase not in PROBES or
        phaseIndex not in (1,2,-1)):return False
    base=12*PROBES.index(phase)
    g=_facts(run,s.get('key'))
    return bool(g and [v['entered'] for v in g]==[base,base+6,base+12] and
                all(_prefix(v) for v in g) and g[phaseIndex]['metric']['value']>0)


def present(run,check_or_surface):
    s=_surface(check_or_surface)
    if s.get('phase')!=PROBES[0] or not shows(run,-1,s):return None
    g=_facts(run,s.get('key'))
    if not g or not _prefix(g[-1]) or g[-1]['entered']!=12:return None
    t=g[-1]
    return dict(key=t['key'],promptSha256=_digest(t),entered=12,documentStamp=t['documentStamp'])


def linked(run,previous,nextSurface):
    a,b=_surface(previous),_surface(nextSurface)
    if ((a.get('phase'),b.get('phase'))!=PROBES or a.get('scope')!=SCOPE or b.get('scope')!=SCOPE or
        a.get('key')!=b.get('key') or a.get('afterSig')!=b.get('beforeSig') or
        not shows(run,-1,b)):return False
    g=_facts(run,b['key'])
    p=run.get('previousTyping')
    t=g[0]
    return (isinstance(p,dict) and p.get('key')==t['key'] and type(p.get('entered')) is int and
            p['entered']==t['entered']==12 and p.get('promptSha256')==_digest(t) and
            type(p.get('documentStamp')) in (int,float) and p['documentStamp']==t['documentStamp'])
