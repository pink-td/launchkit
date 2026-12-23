"""Read true native word and character readouts in a local text counter."""
from __future__ import annotations

import math
import re

from tools.live_text_widgets import URL, _box, _key, _overlap, selector

KIND='native-text-metrics'
SAMPLES=('Amber stone, Cedar leaf!','Violet paper sits beside the Indigo shell.')
DIGITS=re.compile(r'(?:0|[1-9][0-9]{0,2})')
LABELS={
    'words':re.compile(r'(?:words?|word count|total words)\s*[:.]?',re.I),
    'characters':re.compile(r'(?:characters?|character count|total characters)(?:\s*\(with spaces\))?\s*[:.]?',re.I),
}
OBSERVE_JS=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return null;
 const allowed=['','Amber stone, Cedar leaf!','Violet paper sits beside the Indigo shell.'];
 const forbidden='[hidden],[inert],[aria-hidden=true],[aria-disabled=true],template,dialog,[role=dialog],nav,aside';
 const active='button,a[href],select,input,textarea,[role=button],[role=link],[contenteditable]:not([contenteditable=false])';
 const avoid=/\b(?:account|sign[ -]?(?:in|up)|log[ -]?in|password|credential|security|encrypt(?:ion)?|decrypt(?:ion)?|cryptograph\w*|crypto|hash(?:ing)?|checksum|sha-?\d+|md5|pgp|aes|rsa|access token|secret|oauth|login|e[- ]?mail|phone|payment|checkout|upload|search|find and replace|chat|messag(?:e|ing)|prompt|ai(?:-powered)?|api|code|publish|server|online service|translate|translation)\b/i;
 const context=/\b(?:word(?:s)? (?:and character(?:s)? )?counter|character(?:s)? (?:and word(?:s)? )?counter|(?:word|character|text) (?:count(?:er|ing)?|statistics|metrics|analysis)|count (?:words|characters)|wordCounter)\b/i;
 const inputDescribed=/^(?:(?:input |source |original |your )?(?:text|string)(?: input| to (?:count|analy[sz]e))?|(?:enter|paste|type) (?:or paste )?(?:your )?text(?: here)?|start typing(?: here)?(?: or paste (?:your )?text(?: here)?)?|type or paste (?:your )?text(?: here)?)[ .:!?]*$/i;
 const clean=x=>String(x||'').trim().replace(/\s+/g,' ');
 function safePlaceholder(raw){
   if(typeof raw!=='string'||!raw||raw.length>192||avoid.test(raw)||/\b(?:html|script|url|link|browser permission)\b/i.test(raw)||
      !/^[A-Za-z0-9 ,.:!?\r\n\t\u2022\u00b7\u2728\ufe0f\u2026-]+$/.test(raw))return null;
   const normalized=raw.replace(/\r\n/g,'\n').replace(/\u2026/g,'...');
   if(normalized.includes('\r'))return null;
   const lines=normalized.split('\n').map(clean).filter(Boolean);
   if(!lines.length||lines.length>3||lines.some(l=>l.length>85))return null;
   const ordinary=/^(?:type or paste|paste or type|start typing(?: here)? or paste|enter or paste) (?:your )?(?:text|content|string)(?: here)?[ .:!?]*$/i;
   if(!inputDescribed.test(lines[0])&&!ordinary.test(lines[0]))return null;
   for(const line of lines.slice(1)){
     const s=line.replace(/^(?:[\u2022\u00b7-]|\u2728\ufe0f?)\s*/,'');
     if(!/^(?:(?:live )?stats|(?:live )?statistics|counts|word and character counts) update(?:s)? as you type[ .!?]*$/i.test(s))return null;
   }
   return lines[0].replace(/[.:!?]+$/,'').trim();
 }
 function kind(x){
   const t=clean(x);
   if(/^(?:words?|word count|total words)\s*[:.]?$/i.test(t))return 'words';
   if(/^(?:characters?|character count|total characters)(?:\s*\(with spaces\))?\s*[:.]?$/i.test(t))return 'characters';
   return '';
 }
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&p.length<10;n=n.parentElement){
     const j=[...n.parentElement.children].indexOf(n);
     if(j<0||j>999)return null;p.unshift(j);if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function shown(e,r){
   if(!e||!r||![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<0||r.y<0||r.right>1600||
      r.bottom>1000||r.width<4||r.height<7||e.closest(forbidden))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
    const s=getComputedStyle(n);
    if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.8||s.filter!=='none'||
       s.transform!=='none'||s.contentVisibility==='hidden')return null;
    if(n!==e&&/(hidden|clip|auto|scroll)/.test(s.overflowX+' '+s.overflowY)){
     const a=n.getBoundingClientRect();
     if(r.x<a.x+n.clientLeft-.15||r.y<a.y+n.clientTop-.15||
        r.right>a.x+n.clientLeft+n.clientWidth+.15||r.bottom>a.y+n.clientTop+n.clientHeight+.15)return null;
    }
   }
   if(![.25,.5,.75].every(i=>{const h=document.elementFromPoint(r.x+r.width*i,r.y+r.height*.5);return !!h&&(h===e||e.contains(h));}))return null;
   return [r.x,r.y,r.width,r.height];
 }
 function ink(e){
   if(!e||e.closest(active)||e.closest('form'))return null;
   const text=[...e.childNodes].filter(n=>n.nodeType===3&&n.nodeValue.trim());
   if(text.length!==1)return null;
   const raw=text[0].nodeValue,s=raw.trim();
   if(!s||s.length>55)return null;
   const offset=raw.indexOf(s),r=document.createRange();
   r.setStart(text[0],offset);r.setEnd(text[0],offset+s.length);
   const b=r.getClientRects().length===1&&shown(e,r.getBoundingClientRect());
   return b&&key(e)?{s,b,k:key(e)}:null;
 }
 function overlap(a,b){
   return a[0]<b[0]+b[2]&&a[0]+a[2]>b[0]&&a[1]<b[1]+b[3]&&a[1]+a[3]>b[1];
 }
 function choosePair(candidates){
   function lineage(node){
     const q=[];
     for(let n=node;n&&n!==document.body&&q.length<=4;n=n.parentElement)q.push(n);
     return q;
   }
   const options=[];
   for(const a of candidates.filter(p=>p.metric==='words')){
     for(const c of candidates.filter(p=>p.metric==='characters')){
       if(a.owner===c.owner||new Set([a.key,a.labelKey,c.key,c.labelKey]).size!==4||
          [a.box,a.labelBox].some(x=>[c.box,c.labelBox].some(y=>overlap(x,y))))continue;
       const aa=lineage(a.owner),cc=lineage(c.owner);
       const da=aa.findIndex(n=>cc.includes(n));if(da<1)continue;
       const host=aa[da],dc=cc.indexOf(host);
       if(dc<1||Math.abs(da-dc)>1||host.closest('form')||host.querySelector(active))continue;
       const boxes=[a.box,a.labelBox,c.box,c.labelBox];
       const dx=Math.max(...boxes.map(b=>b[0]+b[2]))-Math.min(...boxes.map(b=>b[0]));
       const dy=Math.max(...boxes.map(b=>b[1]+b[3]))-Math.min(...boxes.map(b=>b[1]));
       if(dx>1020||dy>310)continue;
       // Structural proximity outranks incidental physical distance. Never
       // resolve duplicate equally coherent dashboard cards by DOM/x ordering.
       options.push({a,c,score:(da+dc)*10+Math.abs(da-dc)});
     }
   }
   options.sort((a,b)=>a.score-b.score);
   return options.length&&options[1]?.score!==options[0].score?options[0]:null;
 }
 const title=clean(document.title);
 const heads=[...document.querySelectorAll('h1,h2,h3,[role=heading]')].slice(0,75).filter(e=>
   key(e)&&context.test(clean(e.innerText))&&!avoid.test(clean(e.innerText))&&shown(e,e.getBoundingClientRect()));
 if(avoid.test(title)||(heads.length<1&&(!context.test(title)||title.length>120)))return null;
 if(document.querySelector('input[type=password],input[type=file],input[type=email],input[type=tel]'))return null;
 const ins=[...document.querySelectorAll('textarea:not([readonly]),input[type=text]:not([readonly]),input:not([type]):not([readonly])')].slice(0,60)
           .filter(e=>shown(e,e.getBoundingClientRect()));
 if(ins.length!==1)return null;
 const e=ins[0], k=key(e), b=shown(e,e.getBoundingClientRect());
 if(!k||!b||e.form||e.closest('form')||e.matches(':disabled')||!allowed.includes(e.value)||
    e.maxLength>=0&&e.maxLength<allowed[2].length||!['','off'].includes(e.getAttribute('autocomplete')||'')||
    avoid.test([e.name,e.id,e.getAttribute('aria-label'),e.getAttribute('placeholder')].join(' ')))return null;
 const aria=clean(e.getAttribute('aria-label'));
 if(aria&&!inputDescribed.test(aria))return null;
 const names=[aria];
 const linked=[...e.labels||[]];
 for(const vk of (e.getAttribute('aria-labelledby')||'').trim().split(/\s+/).filter(Boolean)){
   const n=document.getElementById(vk);if(n)linked.push(n);
 }
 for(const n of linked){const t=ink(n);if(t)names.push(clean(t.s));}
 const labels=[...new Set(names.filter(x=>x&&inputDescribed.test(x)).map(x=>x.replace(/[.:!?]+$/,'').trim()))];
 if(labels.length>1)return null;
 const phr=e.getAttribute('placeholder');
 const ph=phr?safePlaceholder(phr):null;
 if(phr&&!ph)return null;
 const inputLabel=labels[0]||ph;
 if(!inputLabel)return null;
 const input={key:k,box:b,label:inputLabel,value:e.value,tag:e.tagName==='TEXTAREA'?'textarea':'input'};
 const found=[];
 const els=[...document.querySelectorAll('output,dd,div,p,span,strong,b,small,h2,h3,h4,[role=status]')].slice(0,1600);
 for(const v of els){
   if(v.children.length||v===e||v.contains(e)||e.contains(v))continue;
   const p=ink(v), parent=v.parentElement;
   if(!p||!/^(?:0|[1-9][0-9]{0,2})$/.test(p.s)||Number(p.s)>128||!parent||parent.querySelector(active))continue;
   const own=[];
   for(const q of [...parent.children].slice(0,16)){
     if(q===v)continue;
     const l=ink(q);if(!l)continue;
     const m=kind(l.s);
     if(m&&!overlap(l.b,p.b)&&!overlap(l.b,b)&&!overlap(p.b,b)&&Math.abs(l.b[0]-p.b[0])<=380&&Math.abs(l.b[1]-p.b[1])<=105)
       own.push({key:p.k,box:p.b,labelKey:l.k,label:l.s,labelBox:l.b,value:p.s,metric:m,owner:parent});
   }
   if(own.length===1)found.push(own[0]);
 }
 const pair=choosePair(found);
 if(!pair)return null;
 const {a,c}=pair;
 if(new Set([input.key,a.key,a.labelKey,c.key,c.labelKey]).size!==5||
    [a.box,a.labelBox].some(q=>[c.box,c.labelBox].some(z=>overlap(q,z)))||
    (!input.value&&(a.value!=='0'||c.value!=='0')))return null;
 let host=e.parentElement;
 for(let depth=0;depth<10&&host&&(!host.contains(a.owner)||!host.contains(c.owner));depth++)host=host.parentElement;
 if(!host||host===document.documentElement||host.closest('form')||
    [...host.querySelectorAll('input,textarea,button,select,[contenteditable=true]')].slice(0,160).some(z=>z!==e&&
      (z.form||avoid.test([z.getAttribute('aria-label'),z.title,z.name,z.innerText].join(' ')))))return null;
 const id=(heads.length===1&&key(heads[0]))||key(host);
 if(!id||[input.key,a.key,a.labelKey,c.key,c.labelKey].includes(id))return null;
 const {owner:aOwner,...aw}=a,{owner:cOwner,...cw}=c;
 const {metric,...result}=aw;
 const boxes=[b,aw.box,aw.labelBox,cw.box,cw.labelBox];
 const x=Math.min(...boxes.map(z=>z[0])),y=Math.min(...boxes.map(z=>z[1]));
 const w=Math.max(...boxes.map(z=>z[0]+z[2]))-x,h=Math.max(...boxes.map(z=>z[1]+z[3]))-y;
 return {kind:'native-text-metrics',key:id,stamp:performance.timeOrigin,box:[x,y,w,h],input,result,metrics:[aw,cw]};
}
"""


def _validated(f):
    if (not isinstance(f,dict) or f.get('kind')!=KIND or not _key(f.get('key')) or not _box(f.get('box')) or
        type(f.get('stamp')) not in (int,float) or not math.isfinite(f['stamp']) or f['stamp']<=0):return None
    a,m,p=f.get('input'),f.get('metrics'),f.get('result')
    if (not isinstance(a,dict) or not _key(a.get('key')) or not _box(a.get('box')) or a.get('value') not in ('',*SAMPLES) or
        not isinstance(a.get('label'),str) or not 1<=len(a['label'])<=72 or a.get('tag') not in ('input','textarea') or
        not isinstance(m,list) or len(m)!=2 or not isinstance(p,dict)):return None
    keys={f['key'],a['key']}
    boxes=[a['box']]
    if len(keys)!=2:return None
    for item,kind in zip(m,('words','characters')):
        if (not isinstance(item,dict) or item.get('metric')!=kind or not _key(item.get('key')) or
            not _key(item.get('labelKey')) or item['key']==item['labelKey'] or
            item['key'] in keys or item['labelKey'] in keys or not _box(item.get('box')) or
            not _box(item.get('labelBox')) or not isinstance(item.get('label'),str) or
            not LABELS[kind].fullmatch(item['label']) or not isinstance(item.get('value'),str) or
            not DIGITS.fullmatch(item['value']) or int(item['value'])>128 or not a['value'] and item['value']!='0'):
            return None
        for b in (item['box'],item['labelBox']):
            if any(_overlap(x,b) for x in boxes):return None
            boxes.append(b)
        keys.update((item['key'],item['labelKey']))
    if p!={k:v for k,v in m[0].items() if k!='metric'}:return None
    return f


def observe(page):
    u=str(page.url)
    if not URL.fullmatch(u):return None
    f=_validated(page.evaluate(OBSERVE_JS))
    return f if str(page.url)==u else None
