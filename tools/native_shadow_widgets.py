"""Read-only, literal CSS box-shadow generator widget measurements."""
from __future__ import annotations

import json
import math
import re

from tools.native_palette_action import URL

TAG="native-box-shadow"
_KEY=re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,11})\Z")
OBSERVE_JS=r"""()=>{
 if(location.origin!=='https://preview.invalid'||window.top!==window||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||visualViewport?.offsetLeft!==0||visualViewport?.offsetTop!==0)return null;
 const denied='[hidden],[inert],[aria-hidden=true],template,form,nav,dialog,[role=dialog]';
 const trim=s=>String(s??'').replace(/\s+/g,' ').trim();
 const appName=/^(?:CSS (?:Box )?Shadow Generator|Box(?:[- ]+)Shadow (?:CSS )?Generator)$/i;
 const controlName=/^(?:horizontal(?: shadow)? (?:offset|length)|(?:box )?shadow x(?: offset)?|offset x|x offset)$/i;
 const previewName=/^(?:(?:CSS )?(?:box )?shadow preview|preview (?:of )?(?:the )?(?:box )?shadow)$/i;
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)
     return 'id:'+e.id;
   const path=[];
   for(let n=e;n&&n!==document.body;n=n.parentElement){
     if(!n.parentElement||n.parentElement.children.length>1000||path.length>=12)return null;
     path.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return 'dom:'+path.join('/');
   }
   return null;
 }
 function physical(e){
   if(!e||e.closest(denied))return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.visibility!=='visible'||s.display==='none'||s.contentVisibility==='hidden'||Number(s.opacity)<.96||
        s.transform!=='none'||s.filter!=='none'||s.position==='fixed'&&n!==e)return false;
   }
   return true;
 }
 function viable(b){
   return b.length===4&&b.every(Number.isFinite)&&b[0]>=0&&b[1]>=0&&b[2]>=5&&b[3]>=7&&
          b[0]+b[2]<=1600&&b[1]+b[3]<=1000;
 }
 function hit(e,b){
   return [[.5,.5],[.20,.25],[.80,.25],[.20,.75],[.80,.75]].every(([x,y])=>{
     const h=document.elementFromPoint(b[0]+x*b[2],b[1]+y*b[3]);
     return !!h&&e.contains(h);
   });
 }
 function box(e,owned=true){
   if(!physical(e))return null;
   const r=e.getBoundingClientRect(), b=[r.x,r.y,r.width,r.height];
   return viable(b)&&(!owned||hit(e,b))?b:null;
 }
 function label(e){
   const candidates=[trim(e.getAttribute('aria-label')),trim(e.getAttribute('title'))].filter(Boolean);
   const ids=trim(e.getAttribute('aria-labelledby')).split(' ').filter(Boolean);
   if(ids.length>2)return null;
   for(const id of ids){
     const n=document.getElementById(id);
     if(!n||!box(n))return null;
     candidates.push(trim(n.innerText));
   }
   if(e.labels)for(const n of e.labels){
     if(!box(n))return null;
     candidates.push(trim(n.innerText));
   }
   if(!candidates.length)return null;
   const distinct=new Set(candidates.map(x=>x.toLowerCase()));
   return distinct.size===1?candidates[0]:null;
 }
 function color(s){
   if(/^#[0-9a-f]{6}$/i.test(s))return [1,3,5].map(i=>parseInt(s.slice(i,i+2),16)).concat(1);
   if(/^#[0-9a-f]{3}$/i.test(s))return [...s.slice(1)].map(c=>parseInt(c+c,16)).concat(1);
   const m=/^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})(?:\s*,\s*(0(?:\.\d{1,6})?|1(?:\.0{1,6})?|\.\d{1,6}))?\s*\)$/i.exec(s);
   if(!m)return null;
   const rgb=m.slice(1,4).map(Number),a=m[4]===undefined?1:Number(m[4]);
   return rgb.every(c=>c<=255)&&a>=0&&a<=1?[...rgb,a]:null;
 }
 function shadow(s){
   if(s.length>180||/inset|none|[\n\r]/i.test(s))return null;
   const colors=[...s.matchAll(/rgba?\([^)]{1,64}\)|#[0-9a-fA-F]{6}(?![0-9a-fA-F])|#[0-9a-fA-F]{3}(?![0-9a-fA-F])/g)];
   if(colors.length!==1)return null;
   const m=colors[0], c=color(m[0]);
   if(!c||c[3]<.10)return null;
   const left=s.slice(0,m.index), right=s.slice(m.index+m[0].length);
   if(left.trim()&&right.trim())return null;
   const parts=trim(left+right).split(' ');
   if(parts.length<2||parts.length>4||parts.some(p=>!/^-?(?:0|[1-9]\d{0,2})(?:\.\d{1,3})?px$|^0$/.test(p)))
     return null;
   const a=parts.map(p=>Number(p.replace(/px$/,'')));
   while(a.length<4)a.push(0);
   if(Math.abs(a[0])>120||Math.abs(a[1])>120||a[2]<0||a[2]>100||Math.abs(a[3])>60)return null;
   return [...a,...c];
 }
 function glyph(e,value,b){
   const walker=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   let match=null,at=0,i=0;
   for(let n=walker.nextNode();n;n=walker.nextNode()){
     if(++i>12)return null;
     const s=n.nodeValue??'';
     if(!s.trim())continue;
     if(match||s.trim()!==value)return null;
     match=n;at=s.indexOf(value);
   }
   if(!match||at<0||!physical(match.parentElement))return null;
   for(let p=match.parentElement;p&&e.contains(p);p=p.parentElement)
     if(['::before','::after'].some(k=>!['none','normal'].includes(getComputedStyle(p,k).content)))return null;
   const r=document.createRange();
   r.setStart(match,at);r.setEnd(match,at+value.length);
   const rects=r.getClientRects();
   if(rects.length!==1)return null;
   const q=rects[0],g=[q.x,q.y,q.width,q.height];
   return viable(g)&&g[0]>=b[0]-1&&g[1]>=b[1]-1&&q.right<=b[0]+b[2]+1&&q.bottom<=b[1]+b[3]+1&&hit(e,g)?g:null;
 }
 const titles=[...document.querySelectorAll('h1,h2,[role=heading]')].filter(e=>appName.test(trim(e.innerText))&&box(e));
 const ranges=[...document.querySelectorAll('input[type=range]')].filter(e=>!e.form&&!e.disabled&&!e.readOnly&&box(e)&&controlName.test(label(e)||''));
 const previews=[...document.querySelectorAll('section,figure,[role=region],[aria-label],[aria-labelledby]')].filter(e=>{
   if(!box(e,false))return false;
   if(previewName.test(label(e)||''))return true;
   return ['SECTION','FIGURE'].includes(e.tagName)&&[...e.children].some(h=>
      ['FIGCAPTION','H2','H3','H4','LEGEND'].includes(h.tagName)&&box(h)&&previewName.test(trim(h.innerText)));
 });
 if(titles.length!==1||ranges.length!==1||previews.length!==1)return null;
 const range=ranges[0],preview=previews[0], stamp=performance.timeOrigin;
 const num=s=>/^-?(?:0|[1-9]\d{0,2})(?:\.\d{1,3})?$/.test(s)?Number(s):null;
 const min=num(range.getAttribute('min')||''),max=num(range.getAttribute('max')||'');
 const step=num(range.getAttribute('step')??'1'),value=range.valueAsNumber;
 if(min===null||max===null||step===null||!(min>=-120&&max<=120&&min<=value&&value<=max&&step>0&&step<=10)||
    max-min<2*step||!range.validity.valid||
    ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href'].some(k=>range.hasAttribute(k)))return null;
 const candidates=[preview,...preview.querySelectorAll('*')];
 if(candidates.length>120)return null;
 const targets=[];
 for(const e of candidates){
   if(!(e instanceof HTMLElement)||e.children.length||e.closest('button,a,input,select,textarea,[contenteditable]'))continue;
   const p=getComputedStyle(e), a=shadow(p.boxShadow);
   if(!a)continue;
   const b=box(e),c=color(p.backgroundColor);
   if(!b||!c||c[3]!==1||p.backgroundImage!=='none'||p.mixBlendMode!=='normal'||
      b[2]<30||b[3]<30||b[2]>550||b[3]>460)continue;
   const [dx,dy,blur,spread]=a;
   if(b[2]+2*spread<=6||b[3]+2*spread<=6)continue;
   const pad=Math.max(0,2*blur+spread), x=Math.min(b[0],b[0]+min-pad),y=Math.min(b[1],b[1]+dy-pad);
   const paintBox=[x,y,Math.max(b[0]+b[2],b[0]+b[2]+max+pad)-x,Math.max(b[1]+b[3],b[1]+b[3]+dy+pad)-y];
   if(!viable(paintBox))continue;
   targets.push({key:key(e),box:b,paintBox,shadow:a});
 }
 const output=[];
 for(const e of document.querySelectorAll('code,output')){
   if(preview.contains(e)||e.closest('input,textarea,[contenteditable]'))continue;
   const value=trim(e.innerText),m=/^box-shadow:\s*([^;]+);?$/i.exec(value);
   if(!m||trim(e.textContent)!==value)continue;
   const a=shadow(m[1]),b=box(e), textBox=b&&glyph(e,value,b);
   if(a&&textBox)output.push({key:key(e),box:b,textBox,value,shadow:a,element:e});
 }
 if(targets.length!==1||output.length!==1)return null;
 const [target]=targets,[result]=output;
 if(target.shadow[0]!==value||!target.shadow.every((v,i)=>Math.abs(v-result.shadow[i])<=(i===7?.002:.001)))return null;
 const rangeKey=key(range), k=key(preview), pbox=box(preview,false);
 let scope=preview.parentElement;
 while(scope&&scope!==document.documentElement&&
   (!scope.contains(titles[0])||!scope.contains(range)||!scope.contains(result.element)))scope=scope.parentElement;
 const scopeBox=box(scope,false);
 if(!k||!rangeKey||!target.key||!result.key||!pbox||!scopeBox||new Set([rangeKey,target.key,result.key]).size!==3||k===rangeKey||k===result.key)return null;
 delete result.element;
 return {kind:'native-box-shadow',key:k,stamp,box:scopeBox,previewBox:pbox,
         range:{key:rangeKey,box:box(range),label:label(range),min,max,step,value},target,result};
}"""


def selector(key):
    if not isinstance(key,str) or not _KEY.fullmatch(key):
        return None
    if key.startswith("id:"):
        return "[id="+json.dumps(key[3:])+"]"
    return "body"+"".join(f" > :nth-child({int(i)+1})" for i in key[4:].split("/"))


def _finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def _box(v):
    return (isinstance(v,list) and len(v)==4 and all(map(_finite,v)) and min(v[:2])>=0 and
            v[2]>=5 and v[3]>=7 and v[0]+v[2]<=1600 and v[1]+v[3]<=1000)


def _shadow(v):
    return (isinstance(v,list) and len(v)==8 and all(map(_finite,v)) and
            abs(v[0])<=120 and abs(v[1])<=120 and 0<=v[2]<=100 and abs(v[3])<=60 and
            all(type(c) is int and 0<=c<=255 for c in v[4:7]) and .10<=v[7]<=1)


def observe(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    try:
        a=page.evaluate(OBSERVE_JS)
        if not isinstance(a,dict) or a.get("kind")!=TAG or not selector(a.get("key")) or not _box(a.get("box")) or not _box(a.get("previewBox")):
            return None
        stamp=a.get("stamp")
        if not _finite(stamp) or stamp<=0:
            return None
        r,t,d=(a.get(k) for k in ("range","target","result"))
        if any(not isinstance(v,dict) or not selector(v.get("key")) or not _box(v.get("box")) for v in (r,t,d)):
            return None
        if (len({r["key"],t["key"],d["key"]})!=3 or a["key"] in (r["key"],d["key"]) or
            not _box(t.get("paintBox")) or not _box(d.get("textBox")) or
            not _shadow(t.get("shadow")) or not _shadow(d.get("shadow"))):
            return None
        lo,hi,step,value=(r.get(k) for k in ("min","max","step","value"))
        if not all(map(_finite,(lo,hi,step,value))) or not -120<=lo<=value<=hi<=120 or not 0<step<=10 or hi-lo<2*step:
            return None
        if (not isinstance(r.get("label"),str) or not isinstance(d.get("value"),str) or
            len(r["label"])>80 or len(d["value"])>180 or t["shadow"][0]!=value or
            any(abs(u-v)>(.002 if i==7 else .001) for i,(u,v) in enumerate(zip(t["shadow"],d["shadow"])))):
            return None
        return a
    except (AttributeError,TypeError,ValueError):
        return None
