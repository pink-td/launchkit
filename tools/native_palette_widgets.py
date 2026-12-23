"""Read only a uniquely identified native palette and its genuine visible swatches."""
from __future__ import annotations

import json
import math
import re

KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,9})')
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
HEX=re.compile(r'#[0-9a-f]{6}')
TAG='native-palette'
WIDTH,HEIGHT=1600,1000

OBSERVE_JS=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return null;
 const bad='dialog,[role=dialog],[hidden],[inert],[aria-hidden=true],a[href]';
 const risk=/\b(?:theme|account|profile|log[ -]?in|password|payment|upload|download|export|copy|system)\b/i;
 const clean=x=>String(x||'').trim().replace(/\s+/g,' ');
 const label=e=>clean(e.getAttribute('aria-label')||e.title||e.innerText||'');
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&p.length<10;n=n.parentElement){
    const i=[...n.parentElement.children].indexOf(n);
    if(i<0||i>999)return null;p.unshift(i);if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function rect(r,min=4){
   if(!r||![r.left,r.top,r.width,r.height].every(Number.isFinite)||r.left<0||r.top<0||
      r.right>1600||r.bottom>1000||r.width<min||r.height<min)return null;
   return [r.left,r.top,r.width,r.height];
 }
 function inside(a,b){
   return a&&b&&a[0]>=b[0]-.15&&a[1]>=b[1]-.15&&a[0]+a[2]<=b[0]+b[2]+.15&&a[1]+a[3]<=b[1]+b[3]+.15;
 }
 function own(e,x,y){
   const h=document.elementFromPoint(x,y);
   return !!h&&(h===e||e.contains(h));
 }
 function visible(e,b){
   if(!b||!e||e.closest(bad))return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
    const s=getComputedStyle(n);
    if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.98||
       s.filter!=='none'||s.mixBlendMode!=='normal'||s.transform!=='none')return false;
    if(n!==e&&/(hidden|clip|auto|scroll)/.test(s.overflowX+' '+s.overflowY)){
     const a=n.getBoundingClientRect();
     if(b[0]<a.left+n.clientLeft-.15||b[1]<a.top+n.clientTop-.15||
        b[0]+b[2]>a.left+n.clientLeft+n.clientWidth+.15||b[1]+b[3]>a.top+n.clientTop+n.clientHeight+.15)return false;
    }
   }
   return own(e,b[0]+b[2]/2,b[1]+b[3]/2);
 }
 function rgb(s){
   if(s.backgroundImage!=='none')return null;
   const m=/^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$/.exec(s.backgroundColor);
   return m&&m.slice(1).map(Number).every(n=>n<=255)?m.slice(1).map(Number):null;
 }
 function nearText(e){
   const out=[];
   for(const n of [e,...e.querySelectorAll('span,code,p,strong,small,div,[role=text]')].slice(0,75)){
    if(n.children.length)continue;
    const chunks=[...n.childNodes].filter(t=>t.nodeType===3&&t.nodeValue.trim());
    if(chunks.length!==1)continue;
    const t=chunks[0],v=t.nodeValue.trim();
    if(!/^#[0-9a-fA-F]{6}$/.test(v))continue;
    const d=t.nodeValue.indexOf(v),rg=document.createRange();
    rg.setStart(t,d);rg.setEnd(t,d+v.length);
    const b=rect(rg.getBoundingClientRect());
    if(rg.getClientRects().length!==1||!visible(n,b))continue;
    out.push({v,b});
   }
   return out.length===1?out[0]:null;
 }
 const cell=e=>/^(?:listitem|gridcell|option)$/.test(e.getAttribute('role')||'')||
          /(?:^|[\s_-])(?:swatch|color-tile|color-chip)(?=$|[\s_-])/i.test(String(e.className||''));
 function swatch(e){
   if(!cell(e)||!key(e))return null;
   const b=rect(e.getBoundingClientRect(),22);
   if(!visible(e,b))return null;
   const t=nearText(e);
   if(!t||!inside(t.b,b))return null;
   const v=t.v.toLowerCase(),expected=v.slice(1).match(/../g).map(h=>parseInt(h,16));
   const fills=[];
   for(const x of [e,...e.querySelectorAll('div,span,[role=img]')].slice(0,50)){
    const s=getComputedStyle(x),color=rgb(s),r=rect(x.getBoundingClientRect(),20);
    if(!visible(x,r)||!inside(r,b)||!color||color.some((c,i)=>c!==expected[i]))continue;
    const l=r[0]+(parseFloat(s.borderLeftWidth)||0),w=r[2]-(parseFloat(s.borderLeftWidth)||0)-(parseFloat(s.borderRightWidth)||0);
    const y=r[1]+(parseFloat(s.borderTopWidth)||0),h=r[3]-(parseFloat(s.borderTopWidth)||0)-(parseFloat(s.borderBottomWidth)||0);
    if(w<20||h<20)continue;
    const radius=Math.min(12,Math.floor(Math.min(w,h)*.12));
    if(radius<5)continue;
    for(const ky of [.24,.50,.76]){
      for(const kx of [.27,.55,.74]){
       const a=l+w*kx-radius,c=y+h*ky-radius,d=radius*2;
       if(a<t.b[0]+t.b[2]+2&&a+d+2>t.b[0]&&c<t.b[1]+t.b[3]+2&&c+d+2>t.b[1])continue;
       // Genuine unobstructed paint from this native element, not from text,
       // an overlaid background, or another descendant colour element.
       if([[.5,.5],[.18,.18],[.18,.82],[.82,.18],[.82,.82]].every(([i,j])=>
          document.elementFromPoint(a+d*i,c+d*j)===x)){fills.push({a:r[2]*r[3],sample:[a,c,d,d]});break;}
      }
      if(fills.length)break;
    }
   }
   fills.sort((x,y)=>y.a-x.a);
   return fills.length?{key:key(e),hex:v,hexText:t.v,rgb:expected,sampleBox:fills[0].sample,labelBox:t.b,box:b}:null;
 }
 const shape=e=>/\b(?:color |colour )?palette\b/i.test(label(e))||/(?:^|[\s_-])palette(?:[\s_-]|$)/i.test(String(e.className||''));
 const groups=[];
 for(const node of [...document.querySelectorAll('[role=list],[role=grid],[role=listbox],[aria-live],section,div,ul')].slice(0,1000)){
   if(!shape(node)||!key(node)||node.children.length<2||node.children.length>8)continue;
   const b=rect(node.getBoundingClientRect(),36);
   if(!visible(node,b))continue;
   const entries=[...node.children].map(swatch);
   if(entries.some(x=>!x||!inside(x.box,b))||new Set(entries.map(x=>x.hex)).size!==entries.length)continue;
   groups.push({node,b,entries,key:key(node)});
 }
 if(groups.length!==1)return null;
 const {node,b,entries,key:k}=groups[0];
 const heading=/^(?:color |colour )?palette(?: (?:generator|builder|designer|maker|studio))?[.!]?$/i;
 const generateName=/^(?:generate|randomize|shuffle|new)(?: (?:a |the )?(?:color |colour )?palette)?[.!]?$/i;
 const sizeName=/^(?:size|(?:color |colour )?palette size|(?:number of )?(?:colors|colours|swatches)(?: (?:per palette|count))?)$/i;
 function rangeName(e){
   const direct=clean(e.getAttribute('aria-label'));
   const names=[...e.labels||[]].filter(n=>visible(n,rect(n.getBoundingClientRect()))).map(n=>clean(n.innerText));
   const ids=(e.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean);
   for(const id of ids){const n=document.getElementById(id);if(n&&visible(n,rect(n.getBoundingClientRect())))names.push(clean(n.innerText));}
   return [direct,...names].find(s=>sizeName.test(s))||'';
 }
 for(let host=node,depth=0;host&&host!==document.body&&depth<7;host=host.parentElement,depth++){
   if(risk.test(label(host).slice(0,60))&&!shape(host))continue;
   if(!heading.test(clean(host.getAttribute('aria-label')))&&![...host.querySelectorAll('h1,h2,h3,[role=heading]')].slice(0,40)
      .some(e=>visible(e,rect(e.getBoundingClientRect()))&&heading.test(label(e))))continue;
   const gs=[...host.querySelectorAll('button')].slice(0,80).filter(e=>!e.form&&!e.matches(':disabled')&&
      !e.closest('form')&&[label(e),clean(e.innerText)].some(s=>generateName.test(s))&&
      ![label(e),clean(e.innerText)].some(s=>risk.test(s))&&visible(e,rect(e.getBoundingClientRect()))&&key(e));
   const ss=[...host.querySelectorAll('input[type=range]')].slice(0,40).filter(e=>!e.form&&!e.matches(':disabled')&&
      !e.closest('form')&&rangeName(e)&&visible(e,rect(e.getBoundingClientRect()))&&key(e));
   if(gs.length>1||ss.length>1)return null;
   if(gs.length!==1)continue;
   const g=gs[0],s=ss[0];
   if(!s){
     if(entries.length<3||document.querySelector('input[type=range],[role=slider]')||
        !(node.matches('ul,[role=list],[role=grid],[role=listbox],[aria-live],[aria-label]')||
          /(?:^|[\s_-])palette(?:[\s_-]|$)/i.test(String(node.className||''))))continue;
     const controls=document.querySelectorAll('button');
     if(controls.length>180)continue;
     const live=[...controls].filter(e=>[label(e),clean(e.innerText)].some(v=>generateName.test(v))&&
        visible(e,rect(e.getBoundingClientRect()))&&!e.matches(':disabled'));
     if(live.length!==1||live[0]!==g)continue;
     const suspects=host.querySelectorAll('input:not([type=hidden]),select,textarea,button,[role=button],[role=switch],[role=combobox],[role=spinbutton],[contenteditable=true],[aria-haspopup]');
     if(suspects.length>180||[...suspects].some(e=>{
       if(e===g)return false;
       const box=rect(e.getBoundingClientRect()); if(!visible(e,box))return false;
       if(e.matches('input,select,textarea,[role=combobox],[role=spinbutton],[role=switch],[contenteditable=true],[aria-haspopup]'))return true;
       return /\b(?:settings?|options?|preferences?|resize|size|count|columns?|swatches?)\b|^[+−-]$/i.test(label(e));
     }))continue;
     const n=entries.length;
     return {kind:'native-palette',key:k,stamp:performance.timeOrigin,box:b,entries,
             generate:{key:key(g),box:rect(g.getBoundingClientRect()),label:label(g)},
             size:{key:k,box:b,label:'Observed swatch count',mode:'observed-fixed-count',min:n,max:n,step:1,value:n}};
   }
   const v=[s.min,s.max,s.step||'1',s.value].map(t=>/^\d+$/.test(t)?Number(t):NaN);
   if(!v.every(Number.isInteger)||v[0]<2||v[1]>8||v[0]>=v[1]||v[2]<=0||v[3]<v[0]||v[3]>v[1]||
      (v[3]-v[0])%v[2]||v[3]!==entries.length||!s.validity.valid)return null;
   return {kind:'native-palette',key:k,stamp:performance.timeOrigin,box:b,entries,
           generate:{key:key(g),box:rect(g.getBoundingClientRect()),label:label(g)},
           size:{key:key(s),box:rect(s.getBoundingClientRect()),label:rangeName(s),min:v[0],max:v[1],step:v[2],value:v[3]}};
 }
 return null;
}
"""


def selector(key):
    if not isinstance(key,str) or not KEY.fullmatch(key):raise ValueError('native_palette_invalid_key')
    if key.startswith('id:'):return '[id='+json.dumps(key[3:])+']'
    return 'body'+''.join(f' > :nth-child({int(i)+1})' for i in key[4:].split('/'))


def _box(b):
    return (isinstance(b,list) and len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b) and
            min(b[:2])>=0 and min(b[2:])>=4 and b[0]+b[2]<=WIDTH and b[1]+b[3]<=HEIGHT)


def _inside(a,b):
    return a[0]>=b[0]-.15 and a[1]>=b[1]-.15 and a[0]+a[2]<=b[0]+b[2]+.15 and a[1]+a[3]<=b[1]+b[3]+.15


def _item(v):
    return (isinstance(v,dict) and isinstance(v.get('key'),str) and KEY.fullmatch(v['key']) and _box(v.get('box')))


def _validated(r):
    if (not _item(r) or r.get('kind')!=TAG or type(r.get('stamp')) not in (int,float) or
        not math.isfinite(r['stamp']) or r['stamp']<=0):return None
    g,s,es=r.get('generate'),r.get('size'),r.get('entries')
    if (not _item(g) or not _item(s) or not isinstance(es,list) or not 2<=len(es)<=8 or
        any(not isinstance(v.get('label'),str) or not 1<=len(v['label'])<=80 for v in (g,s)) or
        any(type(s.get(k)) is not int for k in ('min','max','step','value')) or
        not 2<=s['min']<=s['value']<=s['max']<=8 or not 1<=s['step']<=6 or
        (s['value']-s['min'])%s['step'] or len(es)!=s['value']):return None
    mode=s.get('mode')
    keys={r['key'],g['key'],s['key']}
    if mode=='observed-fixed-count':
        if (not 3<=s['min']==s['value']==s['max']<=8 or s['step']!=1 or len(keys)!=2 or
            s['key']!=r['key'] or s['box']!=r['box'] or s['label']!='Observed swatch count'):return None
    elif mode is not None or len(keys)!=3 or s['min']==s['max']:
        return None
    colors=set()
    for e in es:
        if (not _item(e) or e['key'] in keys or not _inside(e['box'],r['box']) or
            not isinstance(e.get('hex'),str) or not HEX.fullmatch(e['hex']) or e['hex'] in colors or
            not isinstance(e.get('hexText'),str) or e['hexText'].lower()!=e['hex'] or
            e.get('rgb')!=[int(e['hex'][i:i+2],16) for i in (1,3,5)] or
            any(not _box(e.get(k)) or not _inside(e[k],e['box']) for k in ('sampleBox','labelBox'))):return None
        keys.add(e['key']);colors.add(e['hex'])
    return r


def observe(page):
    before=str(page.url)
    if not URL.fullmatch(before):return None
    x=_validated(page.evaluate(OBSERVE_JS))
    return x if str(page.url)==before else None
