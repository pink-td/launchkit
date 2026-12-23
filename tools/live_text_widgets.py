"""Read native facts for one clearly indicated, local live text converter."""
from __future__ import annotations

import json
import math
import re

KIND='native-live-text'
SAMPLES=('Amber stone, Cedar leaf!','Violet paper, Indigo shell!')
KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,9})')
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
SAFE_RESULT=re.compile(r"""[A-Za-z ,.'"`_!/():;\[\]{}-]{1,76}""")
WORDS=[re.findall(r'[a-z]+',s.lower()) for s in SAMPLES]

OBSERVE_JS=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return null;
 const allowed=['Amber stone, Cedar leaf!','Violet paper, Indigo shell!'];
 const avoid=/\b(?:account|sign[ -]?(?:in|up)|log[ -]?in|password|credential|security|encrypt(?:ion)?|decrypt(?:ion)?|cryptograph\w*|crypto|hash(?:ing)?|checksum|sha-?\d+|md5|pgp|aes|rsa|token|secret|oauth|login|e[- ]?mail|phone|payment|checkout|upload|search|find and replace|chat|messag(?:e|ing)|prompt|ai(?:-powered)?|api|editor|write code|compose|publish|server|online service|translate|translation)\b/i;
 const ctx=/\b(?:case converter|slug (?:generator|converter|formatter)|text[- ]to[- ]slug|(?:text|string) (?:case )?(?:converter|transformer|formatter|normalizer|normaliser|transform(?:ation)?|formatting)|convert (?:case|text)|format text|uppercase(?: and|\/| or)? lowercase)\b/i;
 const textName=/^(?:input(?: text|string)?|source(?: text|string)?|original(?: text|string)?|text(?: to (?:convert|format|transform))?|your text|enter (?:your )?text|text input|string input)[ :.!]*$/i;
 const outName=/^(?:output(?: text|string)?|result(?: text|string)?|(?:converted|formatted|transformed|normalized|normalised) (?:text|string|result)|slug|generated slug|conversion result)[ :.!]*$/i;
 const placeholder=/^(?:(?:your |the )?(?:output|result|converted text) (?:will )?appear(?:s)? here|enter text to see (?:the )?(?:result|output)|(?:no|empty) (?:result|output)(?: yet)?)[ .!]*$/i;
 const forbid='[hidden],[inert],[aria-hidden=true],[aria-disabled=true],template,dialog,[role=dialog],nav,aside';
 const active='button,a[href],select,[role=button],[role=link],[contenteditable]:not([contenteditable=false])';
 const clean=x=>String(x||'').trim().replace(/\s+/g,' ');
 const same=(a,b)=>a.length===b.length&&a.every((x,i)=>b[i]===x);
 function safeResult(s){
   if(!s)return true;
   if(!/^[A-Za-z ,.'"`_!/():;\[\]{}-]{1,76}$/.test(s))return false;
   const words=s.toLowerCase().match(/[a-z]+/g)||[], chars=words.join('');
   if(!chars)return false;
   return allowed.some(a=>{
    const sample=a.toLowerCase().match(/[a-z]+/g), flat=sample.join('');
    return chars===flat||chars===[...flat].reverse().join('')||same([...words].sort(),[...sample].sort());
   });
 }
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const r=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&r.length<10;n=n.parentElement){
    const i=[...n.parentElement.children].indexOf(n);
    if(i<0||i>999)return null;r.unshift(i);if(n.parentElement===document.body)return 'dom:'+r.join('/');
   }
   return null;
 }
 function geom(e,r){
   if(!e||!r||![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<0||r.y<0||r.right>1600||
      r.bottom>1000||r.width<4||r.height<7||e.closest(forbid))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.8||s.filter!=='none'||
        s.transform!=='none'||s.contentVisibility==='hidden')return null;
     if(n!==e&&/(hidden|clip|auto|scroll)/.test(s.overflowX+' '+s.overflowY)){
      const p=n.getBoundingClientRect();
      if(r.x<p.x+n.clientLeft-.15||r.y<p.y+n.clientTop-.15||
         r.right>p.x+n.clientLeft+n.clientWidth+.15||r.bottom>p.y+n.clientTop+n.clientHeight+.15)return null;
     }
   }
   if(![.25,.5,.75].every(x=>{
     const h=document.elementFromPoint(r.x+r.width*x,r.y+r.height*.5);
     return !!h&&(h===e||e.contains(h));
   }))return null;
   return [r.x,r.y,r.width,r.height];
 }
 function ink(e){
   if(!e||e.closest(active)||e.closest('form'))return null;
   const nodes=[...e.childNodes].filter(n=>n.nodeType===3&&n.nodeValue.trim());
   if(nodes.length!==1)return null;
   const text=nodes[0].nodeValue,s=text.trim();
   if(!s||s.length>100)return null;
   const begin=text.indexOf(s),r=document.createRange();
   r.setStart(nodes[0],begin);r.setEnd(nodes[0],begin+s.length);
   const b=r.getClientRects().length===1&&geom(e,r.getBoundingClientRect());
   return b&&key(e)?{s,b,k:key(e)}:null;
 }
 function labels(e){
   const a=[...e.labels||[]];
   for(const k of (e.getAttribute('aria-labelledby')||'').trim().split(/\s+/).filter(Boolean)){
     const n=document.getElementById(k);if(n)a.push(n);
   }
   return [...new Set(a)];
 }
 function safeInput(e){
   const b=geom(e,e.getBoundingClientRect()),k=key(e);
   if(!b||!k||e.form||e.readOnly||e.matches(':disabled')||e.closest('form')||
      (e.maxLength>=0&&e.maxLength<allowed[1].length)||(!allowed.includes(e.value)&&e.value!==''))return null;
   if(avoid.test([e.id,e.name,e.placeholder,e.getAttribute('autocomplete')].join(' '))||
      !['','off'].includes(e.getAttribute('autocomplete')||''))return null;
   const named=labels(e).map(ink).filter(x=>x&&textName.test(x.s)).map(x=>clean(x.s));
   const aria=clean(e.getAttribute('aria-label'));
   if(textName.test(aria))named.push(aria);
   const uniq=[...new Set(named.map(x=>x.replace(/[:.!]+$/,'').trim()))];
   return uniq.length===1?{key:k,box:b,label:uniq[0],value:e.value,tag:e.tagName==='TEXTAREA'?'textarea':'input'}:null;
 }
 function overlap(a,b){
   return a[0]<b[0]+b[2]&&a[0]+a[2]>b[0]&&a[1]<b[1]+b[3]&&a[1]+a[3]>b[1];
 }
 function paintReadonly(e,raw){
   const s=getComputedStyle(e), r=e.getBoundingClientRect();
   if(!raw||s.direction!=='ltr'||s.writingMode!=='horizontal-tb'||s.textTransform!=='none'||
      !['left','start','center','right','end'].includes(s.textAlign)||Number(e.scrollLeft)||Number(e.scrollTop)||
      !['normal','0px'].includes(s.letterSpacing)||s.textIndent!=='0px'||s.textOverflow==='ellipsis')return null;
   const fontSize=parseFloat(s.fontSize), line=s.lineHeight==='normal'?fontSize*1.20:parseFloat(s.lineHeight);
   if(!Number.isFinite(fontSize)||fontSize<10||fontSize>52||!Number.isFinite(line)||line<fontSize||line>fontSize*1.7)return null;
   const K=k=>parseFloat(s[k])||0;
   const l=K('borderLeftWidth')+K('paddingLeft'),t=K('borderTopWidth')+K('paddingTop');
   const aw=r.width-l-K('borderRightWidth')-K('paddingRight'),ah=r.height-t-K('borderBottomWidth')-K('paddingBottom');
   const c=document.createElement('canvas').getContext('2d');if(!c)return null;
   c.font=[s.fontStyle,s.fontWeight,s.fontSize,s.fontFamily].join(' ');
   const m=c.measureText(raw);
   if(![m.width,m.actualBoundingBoxAscent,m.actualBoundingBoxDescent].every(Number.isFinite)||
      m.width<12||m.width+4>aw||line>ah)return null;
   const x=r.x+l+(s.textAlign==='center'?(aw-m.width)/2:['right','end'].includes(s.textAlign)?aw-m.width:0);
   const y=r.y+t+(e.tagName==='INPUT'?(ah-line)/2:0);
   const rr={x,y,width:m.width,height:line,right:x+m.width,bottom:y+line};
   return geom(e,rr);
 }
 function namedOutput(el){
   const parent=el.parentElement;if(!parent)return null;
   const name=clean(el.getAttribute('aria-label'));
   if(avoid.test([el.id,name].join(' ')))return null;
   const l=labels(el);
   for(const q of [...parent.children].slice(0,12))if(q!==el)l.push(q);
   if(parent.children.length===1&&parent.parentElement){
     for(const q of [...parent.parentElement.children].slice(0,10))if(q!==parent)l.push(q);
   }
   const labelsOut=[...new Set(l)].map(ink).filter(x=>x&&outName.test(x.s));
   if(labelsOut.length!==1||name&&!outName.test(name))return null;
   return labelsOut[0];
 }
 const context=[...document.querySelectorAll('h1,h2,h3,[role=heading]')].slice(0,65).filter(e=>
   key(e)&&ctx.test(clean(e.innerText))&&!avoid.test(clean(e.innerText))&&geom(e,e.getBoundingClientRect()));
 const title=clean(document.title),meta=clean(document.querySelector('meta[name=description]')?.getAttribute('content'));
 if(avoid.test(title)||(!context.length&&![title,meta].some(x=>x.length<280&&ctx.test(x)&&!avoid.test(x))))return null;
 if(document.querySelector('input[type=password],input[type=file],input[type=email],input[type=tel]'))return null;
 const inputs=[...document.querySelectorAll('textarea:not([readonly]),input[type=text]:not([readonly]),input:not([type]):not([readonly])')].slice(0,65)
              .filter(e=>geom(e,e.getBoundingClientRect()));
 if(inputs.length!==1)return null;
 const e=inputs[0],input=safeInput(e);if(!input)return null;
 const outputs=[];
 for(const el of [...document.querySelectorAll('output,pre,code,p,div,span,textarea[readonly],input[readonly],[role=status]')].slice(0,1300)){
   if(el===e||el.contains(e)||e.contains(el)||el.closest(active)||el.closest('form')||
      !key(el)||!geom(el,el.getBoundingClientRect()))continue;
   const ro=el instanceof HTMLInputElement||el instanceof HTMLTextAreaElement;
   if(ro?(!el.readOnly||el.form||el instanceof HTMLInputElement&&el.type!=='text'||el.matches(':disabled')):el.children.length)continue;
   const lab=namedOutput(el);if(!lab)continue;
   const resultInk=ro?null:ink(el);
   const shown=ro?el.value:(resultInk?.s||'');
   if(!ro&&!shown&&clean(el.innerText))continue;
   const value=placeholder.test(shown)?'':shown;
   if(!safeResult(value))continue;
   // Unlexical empty divs are not output surfaces just because a caption is nearby.
   const explicit=ro||el.tagName==='OUTPUT'||el.getAttribute('role')==='status'||el.hasAttribute('aria-live')||
       outName.test(clean(el.getAttribute('aria-label')))||/(?:^|[\s_-])(?:output|result|converted)(?=$|[\s_-])/i.test(String(el.className||''));
   if(!value&&!explicit)continue;
   const box=value?(ro?paintReadonly(el,value):resultInk?.b):null;
   if(value&&!box||overlap(lab.b,input.box)||box&&(overlap(box,input.box)||overlap(box,lab.b)))continue;
   const area=box||geom(el,el.getBoundingClientRect());
   if(!area||Math.abs(area[1]-lab.b[1])>155||Math.abs(area[0]-lab.b[0])>500)continue;
   outputs.push({el,record:{key:key(el),box,labelKey:lab.k,label:lab.s,labelBox:lab.b,value}});
 }
 if(outputs.length!==1)return null;
 const {el,record:result}=outputs[0];
 let host=e.parentElement;
 for(let i=0;i<10&&host&&!host.contains(el);i++)host=host.parentElement;
 if(!host||host===document.documentElement||host.closest('form')||
    [...host.querySelectorAll('input,textarea,button,select,[contenteditable=true]')].slice(0,180).some(n=>{
      if(n===e||n===el)return false;
      const label=clean(n.getAttribute('aria-label')||n.title||n.innerText||n.name);
      return !!n.form||avoid.test(label);
    }))return null;
 const k=(context.length===1&&key(context[0]))||key(host);
 if(!k||new Set([k,input.key,result.key,result.labelKey]).size!==4)return null;
 const parts=[input.box,result.labelBox,result.box].filter(Boolean);
 const x=Math.min(...parts.map(x=>x[0])),y=Math.min(...parts.map(x=>x[1]));
 const w=Math.max(...parts.map(x=>x[0]+x[2]))-x,h=Math.max(...parts.map(x=>x[1]+x[3]))-y;
 return {kind:'native-live-text',key:k,stamp:performance.timeOrigin,box:[x,y,w,h],input,result};
}
"""


def selector(key):
    if not isinstance(key,str) or not KEY.fullmatch(key):raise ValueError('live_text_invalid_key')
    return '[id='+json.dumps(key[3:])+']' if key.startswith('id:') else 'body'+''.join(
        f' > :nth-child({int(i)+1})' for i in key[4:].split('/'))


def _box(b):
    return (isinstance(b,list) and len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b) and
            min(b[:2])>=0 and b[2]>=4 and b[3]>=7 and b[0]+b[2]<=1600 and b[1]+b[3]<=1000)


def _key(x):
    return isinstance(x,str) and bool(KEY.fullmatch(x))


def _overlap(a,b):
    return a[0]<b[0]+b[2] and a[0]+a[2]>b[0] and a[1]<b[1]+b[3] and a[1]+a[3]>b[1]


def _safe_result(value):
    if value=='':return True
    if not isinstance(value,str) or not SAFE_RESULT.fullmatch(value):return False
    w=re.findall('[a-z]+',value.lower())
    flat=''.join(w)
    return bool(flat and any(flat in (''.join(s),''.join(s)[::-1]) or sorted(w)==sorted(s) for s in WORDS))


def _validated(f):
    if (not isinstance(f,dict) or not _key(f.get('key')) or not _box(f.get('box')) or f.get('kind')!=KIND or
        type(f.get('stamp')) not in (int,float) or not math.isfinite(f['stamp']) or f['stamp']<=0):return None
    a,b=f.get('input'),f.get('result')
    if (not isinstance(a,dict) or not isinstance(b,dict) or not _key(a.get('key')) or not _key(b.get('key')) or
        not _key(b.get('labelKey')) or len({f['key'],a['key'],b['key'],b['labelKey']})!=4 or not _box(a.get('box')) or
        not _box(b.get('labelBox')) or a.get('tag') not in ('input','textarea') or a.get('value') not in ('',*SAMPLES) or
        not _safe_result(b.get('value')) or any(not isinstance(v.get('label'),str) or not 1<=len(v['label'])<=64 for v in (a,b)) or
        _overlap(a['box'],b['labelBox'])):return None
    if b['value']:
        if not _box(b.get('box')) or _overlap(a['box'],b['box']) or _overlap(b['labelBox'],b['box']):return None
    elif b.get('box') is not None:return None
    return f


def observe(page):
    location=str(page.url)
    if not URL.fullmatch(location):return None
    result=_validated(page.evaluate(OBSERVE_JS))
    return result if str(page.url)==location else None
