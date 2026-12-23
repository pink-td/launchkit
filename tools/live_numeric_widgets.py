"""Observe one visible labelled native slider and a distinct passive numeric result."""
from __future__ import annotations

import json
import math
import re

KIND='native-live-numeric'
KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,9})')
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
NUMBER=re.compile(r'[+-]?[$\u20ac\u00a3\u00a5]? ?(?:0|[1-9]\d{0,11}|[1-9]\d{0,2}(?:,\d{3}){1,3})(?:\.\d{1,8})?(?:%| (?:units?|years?|months?|weeks?|days?|hours?|minutes?|seconds?|kg|lb|km|cm|mi|m|ft|L))?',re.I)
OBSERVE_JS=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||innerWidth!==1600||
    innerHeight!==1000||visualViewport?.scale!==1||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return null;
 const hidden='[hidden],[inert],[aria-hidden=true],[aria-disabled=true],pre,code,template,dialog,[role=dialog]';
 const active='input,textarea,select,button,a[href],[role=link],[role=button],[role=textbox],[contenteditable]:not([contenteditable=false]),[tabindex]:not([tabindex="-1"])';
 const unsafe=/\b(?:user ?name|sign[ -]?(?:in|up)|log[ -]?in|password|passcode|e[- ]?mail|phone|address|credential|secret|token|account number|bank account|routing|billing|checkout|payment|transfer|application|social security|date of birth|your name)\b/i;
 const ctx=/\b(?:calculator|simulator|simulation|visualizer|visualiser|estimator|calculation tool)\b/i;
 const num=/^[+-]?[$\u20ac\u00a3\u00a5]? ?(?:0|[1-9]\d{0,11}|[1-9]\d{0,2}(?:,\d{3}){1,3})(?:\.\d{1,8})?(?:%| (?:units?|years?|months?|weeks?|days?|hours?|minutes?|seconds?|kg|lb|km|cm|mi|m|ft|L))?$/i;
 const units=/\b(?:length|height|width|distance|radius|diameter|volume|duration|time|years?|months?|weeks?|days?|hours?|minutes?|seconds?|amount|rate|speed|mass|weight|temperature|principal|investment|contribution|quantity|capacity|kilometers?|miles?|kg|km|cm|mm|lb)\b|[%\u00b0]/i;
 const clean=s=>String(s||'').trim().replace(/\s+/g,' ');
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&p.length<10;n=n.parentElement){
    const i=[...n.parentElement.children].indexOf(n);
    if(i<0||i>999)return null;p.unshift(i);if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function visible(e,r){
   if(!e||!r||![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<0||r.y<0||
      r.right>1600||r.bottom>1000||r.width<5||r.height<7||e.closest(hidden))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
    const x=getComputedStyle(n);
    if(x.display==='none'||x.visibility!=='visible'||Number(x.opacity)<.8||x.filter!=='none'||
       x.transform!=='none'||x.contentVisibility==='hidden')return null;
    if(n!==e&&/(hidden|clip|auto|scroll)/.test(x.overflowX+' '+x.overflowY)){
     const p=n.getBoundingClientRect();
     if(r.x<p.x+n.clientLeft-.15||r.y<p.y+n.clientTop-.15||
        r.right>p.x+n.clientLeft+n.clientWidth+.15||r.bottom>p.y+n.clientTop+n.clientHeight+.15)return null;
    }
   }
   if(![.23,.49,.77].every(f=>{
      const h=document.elementFromPoint(r.x+r.width*f,r.y+r.height*.5);
      return !!h&&(h===e||e.contains(h));
   }))return null;
   return [r.x,r.y,r.width,r.height];
 }
 function leaf(e){
   if(!e||e.children.length||e.closest(active)||e.closest('form'))return null;
   const ts=[...e.childNodes].filter(n=>n.nodeType===3&&n.nodeValue.trim());
   if(ts.length!==1)return null;
   const raw=ts[0].nodeValue,s=raw.trim();
   if(!s||s.length>64||clean(e.innerText||e.textContent)!==clean(s))return null;
   const idx=raw.indexOf(s),rg=document.createRange();
   rg.setStart(ts[0],idx);rg.setEnd(ts[0],idx+s.length);
   const box=rg.getClientRects().length===1&&visible(e,rg.getBoundingClientRect());
   return box&&key(e)?{s,box,k:key(e)}:null;
 }
 function stableLabel(raw,current){
   const label=clean(raw);
   const tail=/^(.+?)(?:\s*:\s*|\s+)(-?\d{1,6})(?:%|\s+(?:years?|months?|weeks?|days?|hours?|minutes?|seconds?|kilograms?|km|kg|lb|cm|mm|m|L))?$/i.exec(label);
   return clean(tail&&tail[2]===String(current)?tail[1]:label).replace(/:\s*$/,'');
 }
 function controlName(e){
   const a=[e.getAttribute('aria-label')];
   const ids=(e.getAttribute('aria-labelledby')||'').trim().split(/\s+/).filter(Boolean);
   for(const k of ids){const n=document.getElementById(k);if(n&&visible(n,n.getBoundingClientRect()))a.push(n.innerText);}
   for(const el of [...e.labels||[]]){
    if(visible(el,el.getBoundingClientRect()))a.push(el.innerText);
   }
   return [...new Set(a.map(s=>stableLabel(s,e.value)).filter(x=>x&&x.length<=55))];
 }
 function rank(s){
   s=clean(s).replace(/:\s*$/,'');
   if(unsafe.test(s))return 0;
   if(/^(?:final|calculated|estimated|projected|resulting|computed) (?:total(?: value| amount| cost)?|balance|result|output|amount|value|cost|length|distance|duration|time|volume|area|price|return|interest)$/i.test(s))return 3;
   if(/^(?:total (?:balance|result|value|amount|length|distance|duration|time|volume|area|cost)|calculation result|simulation result)$/i.test(s))return 2;
   if(/^(?:results?|outputs?|total)$/i.test(s))return 1;
   return 0;
 }
 function intersects(a,b){
   return a[0]<b[0]+b[2]&&a[0]+a[2]>b[0]&&a[1]<b[1]+b[3]&&a[1]+a[3]>b[1];
 }
 const headings=[...document.querySelectorAll('h1,h2,h3,[role=heading]')].slice(0,60).filter(e=>{
  const h=clean(e.innerText);return h.length<=100&&ctx.test(h)&&!unsafe.test(h)&&visible(e,e.getBoundingClientRect())&&key(e);
 });
 const title=clean(document.title);
 const meta=clean(document.querySelector('meta[name=description]')?.getAttribute('content'));
 if(!headings.length&&!([title,meta].some(t=>t.length<=280&&ctx.test(t)&&!unsafe.test(t))))return null;
 if(document.querySelector('form input[type=password],input[autocomplete^="cc-"],input[autocomplete="one-time-code"]'))return null;
 const controls=[];
 for(const e of [...document.querySelectorAll('input[type=range]')].slice(0,65)){
   const b=visible(e,e.getBoundingClientRect()),k=key(e);
   if(!b||!k||e.form||e.closest('form')||e.matches(':disabled')||!e.validity.valid)continue;
   const labs=controlName(e);
   if(unsafe.test([e.id,e.name,...labs].join(' '))||labs.length!==1||!units.test(labs[0]))continue;
   const v=[e.min,e.max,e.getAttribute('step')??'1',e.value].map(t=>/^-?\d{1,6}$/.test(t)?Number(t):NaN);
   if(!v.every(Number.isInteger)||Math.max(...v.map(Math.abs))>100000||v[2]<1||v[3]<v[0]||v[3]>v[1]||
      (v[3]-v[0])%v[2]||(v[1]-v[0])%v[2]||(v[1]-v[0])/v[2]<2||(v[1]-v[0])/v[2]>120)continue;
   controls.push({e,r:{key:k,box:b,label:labs[0],min:v[0],max:v[1],step:v[2],value:v[3]}});
 }
 if(controls.length!==1)return null;
 const {e,r}=controls[0],out=[];
 const resultNodes=[...document.querySelectorAll('output,dd,p,span,div,strong,b,h2,h3,h4,[role=status]')].slice(0,1450);
 for(const el of resultNodes){
   const q=leaf(el);if(!q||!num.test(q.s)||intersects(q.box,r.box)||!el.parentElement)continue;
   const choices=[];
   const owner=el.parentElement;
   if(owner.querySelector(active))continue;
   for(const lab of [...owner.children].slice(0,12)){
    if(lab===el)continue;
    const l=leaf(lab);if(!l)continue;
    const score=rank(l.s),terminal=el.tagName==='OUTPUT'||el.getAttribute('role')==='status'||
         owner.getAttribute('role')==='status'||/^(?:true|polite)$/.test(el.getAttribute('aria-live')||'');
    if(!score||score===1&&!terminal||intersects(l.box,r.box)||intersects(l.box,q.box)||
       Math.abs(l.box[1]-q.box[1])>115||Math.abs(l.box[0]-q.box[0])>440)continue;
    choices.push({l,score});
   }
   if(choices.length===1){
     const {l,score}=choices[0];
     out.push({score,owner,data:{key:q.k,box:q.box,labelKey:l.k,label:l.s,labelBox:l.box,value:q.s}});
   }
 }
 out.sort((a,b)=>b.score-a.score);
 if(!out.length||out[1]?.score===out[0].score)return null;
 const best=out[0];
 let container=e.parentElement;
 for(let i=0;i<10&&container&&!container.contains(best.owner);i++)container=container.parentElement;
 if(!container||container===document.documentElement||container.closest('form'))return null;
 if([...container.querySelectorAll('input,select,textarea,button,[contenteditable=true]')].slice(0,180).some(c=>{
    const names=[c.id,c.name,c.placeholder,c.getAttribute('autocomplete'),...controlName(c)];
    return /^(?:email|tel|password|file)$/i.test(c.type||'')||unsafe.test(names.join(' '))||c.form;
 }))return null;
 const k=(headings.length===1&&key(headings[0]))||key(container);
 if(!k||new Set([k,r.key,best.data.key,best.data.labelKey]).size!==4)return null;
 const parts=[r.box,best.data.box,best.data.labelBox];
 const x=Math.min(...parts.map(x=>x[0])),y=Math.min(...parts.map(x=>x[1]));
 const w=Math.max(...parts.map(x=>x[0]+x[2]))-x,h=Math.max(...parts.map(x=>x[1]+x[3]))-y;
 return {kind:'native-live-numeric',key:k,stamp:performance.timeOrigin,box:[x,y,w,h],range:r,result:best.data};
}
"""


def selector(key):
    if not isinstance(key,str) or not KEY.fullmatch(key):raise ValueError('live_numeric_invalid_key')
    return '[id='+json.dumps(key[3:])+']' if key.startswith('id:') else 'body'+''.join(
        f' > :nth-child({int(i)+1})' for i in key[4:].split('/'))


def _box(b):
    return (isinstance(b,list) and len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b) and
            min(b[:2])>=0 and b[2]>=5 and b[3]>=7 and b[0]+b[2]<=1600 and b[1]+b[3]<=1000)


def _item(v):
    return (isinstance(v,dict) and isinstance(v.get('key'),str) and KEY.fullmatch(v['key']) and _box(v.get('box')))


def _overlap(a,b):
    return a[0]<b[0]+b[2] and a[0]+a[2]>b[0] and a[1]<b[1]+b[3] and a[1]+a[3]>b[1]


def _validated(f):
    if (not _item(f) or f.get('kind')!=KIND or type(f.get('stamp')) not in (int,float) or
        not math.isfinite(f['stamp']) or f['stamp']<=0):return None
    r,o=f.get('range'),f.get('result')
    if (not _item(r) or not _item(o) or not isinstance(o.get('labelKey'),str) or not KEY.fullmatch(o['labelKey'])
        or not _box(o.get('labelBox')) or len({f['key'],r['key'],o['key'],o['labelKey']})!=4 or
        not isinstance(o.get('value'),str) or not NUMBER.fullmatch(o['value']) or
        any(not isinstance(v.get('label'),str) or not 1<=len(v['label'])<=64 for v in (r,o)) or
        any(type(r.get(a)) is not int for a in ('min','max','step','value'))):return None
    lo,hi,step,v=(r[k] for k in ('min','max','step','value'))
    if (max(map(abs,(lo,hi,step,v)))>100000 or step<1 or not lo<=v<=hi or (v-lo)%step or (hi-lo)%step or
        not 2<=(hi-lo)//step<=120 or _overlap(r['box'],o['box']) or _overlap(r['box'],o['labelBox']) or
        _overlap(o['box'],o['labelBox'])):return None
    return f


def observe(page):
    location=str(page.url)
    if not URL.fullmatch(location):return None
    result=_validated(page.evaluate(OBSERVE_JS))
    return result if str(page.url)==location else None
