"""Read-only native interval chart measurements for isolated browser demos.

No action, screenshot, rendering, DOM mutation or proof claim lives here.
"""
from __future__ import annotations
import math
import re
from urllib.parse import urlsplit

TAG='native-interval-chart'

OBSERVE_JS=r"""
(request)=>{
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000)return null;
 const banned='form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],iframe,a[href]';
 const risk=/\b(?:password|secret|account|profile|login|sign[\s-]?(?:in|up)|admin|email|phone|address|pay|billing|external|publish|upload|delete|api key|token|private|patient)\b/i;
 const transport=['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'];
 const clean=x=>String(x??'').trim().replace(/\s+/g,' ');
 const tokens=x=>clean(x).replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[_-]+/g,' ').toLowerCase();
 const validName=x=>x.length>=1&&x.length<=48&&/^[\p{L}\p{N}][\p{L}\p{N} &._'’()\/-]*$/u.test(x)&&
    !risk.test(x)&&!/\d{5}|:\/\/|[A-Za-z0-9_-]{20,}/.test(x);
 const timing=x=>x.length>=1&&x.length<=26&&/^[\p{L}\p{N}][\p{L}\p{N} :.,'’·\/+-]*$/u.test(x)&&!risk.test(x)&&!/:\/\/|\d{7}/.test(x);
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(e.id||'')&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&p.length<10;n=n.parentElement){
     if(!n.parentElement||n.parentElement.children.length>300)return null;
     p.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function clipping(e, b){
   let x=Math.max(0,b[0]),y=Math.max(0,b[1]),r=Math.min(innerWidth,b[0]+b[2]),d=Math.min(innerHeight,b[1]+b[3]);
   for(let n=e.parentElement;n&&n!==document.body;n=n.parentElement){
     const s=getComputedStyle(n),q=n.getBoundingClientRect();
     if(s.overflowX!=='visible'){
       x=Math.max(x,q.x+n.clientLeft);r=Math.min(r,q.x+n.clientLeft+n.clientWidth);
     }
     if(s.overflowY!=='visible'){
       y=Math.max(y,q.y+n.clientTop);d=Math.min(d,q.y+n.clientTop+n.clientHeight);
     }
   }
   return r-x>=5&&d-y>=4?[x,y,r-x,d-y]:null;
 }
 function box(e,mode='hit'){
   if(!e||e.closest(banned))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.55)return null;
   }
   const r=e.getBoundingClientRect();
   if(![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x < -20000||r.right>20000||
      r.y < -2000||r.bottom>3000||r.width<5||r.height<4)return null;
   const raw=[r.x,r.y,r.width,r.height];
   if(mode==='layout')return raw;
   const clip=clipping(e,raw);
   if(mode==='clipped')return clip;
   if(!clip||!within(clip,raw))return null;
   const t=document.elementFromPoint(r.x+r.width*.5,r.y+r.height*.5);
   return t&&(t===e||e.contains(t))?raw:null;
 }
 function union(base,b){
   if(!base)return b;
   const x=Math.min(base[0],b[0]),y=Math.min(base[1],b[1]);
   return [x,y,Math.max(base[0]+base[2],b[0]+b[2])-x,Math.max(base[1]+base[3],b[1]+b[3])-y];
 }
 function within(a,b){
   return b[0]>=a[0]-1&&b[1]>=a[1]-1&&b[0]+b[2]<=a[0]+a[2]+1&&b[1]+b[3]<=a[1]+a[3]+1;
 }
 function label(e){
   const ref=clean(e.getAttribute('aria-labelledby'));
   if(ref){
     const ids=ref.split(' '),els=ids.map(id=>document.getElementById(id));
     if(els.length>2||els.some(v=>!v||!box(v,'layout')||document.querySelectorAll('#'+CSS.escape(v.id)).length!==1))return '';
     return clean(els.map(v=>v.innerText).join(' '));
   }
   return clean(e.getAttribute('aria-label')||Array.from(e.labels||[]).filter(v=>
     v.control===e&&box(v,'layout')).map(v=>v.innerText).join(' ')||e.getAttribute('title'));
 }
 function which(e){
   const fields=[label(e),e.getAttribute('name'),e.getAttribute('data-field'),e.getAttribute('data-name')];
   const f=clean(e.getAttribute('data-f')).toLowerCase();
   if(['name','start','dur','duration'].includes(f))fields.push(f);
   const out=new Set();
   for(const v of fields.map(tokens)){
     if(/^(?:(?:task|item|event|activity) )?(?:name|title)$/.test(v))out.add('name');
     if(/^(?:(?:task|interval) )?start(?: (?:time|date|slot))?$/.test(v))out.add('start');
     if(/^(?:(?:task|interval) )?(?:dur|duration|length)(?: (?:minutes|hours|days|slots))?$/.test(v))out.add('duration');
   }
   return out.size===1?Array.from(out)[0]:null;
 }
 const rootSel='[role=row],tr,li,[role=listitem],.task-row,.timeline-row,.gantt-row,.row[data-task-id],.row[data-id]';
 const barSel='.timeline-bar,.task-bar,.gantt-bar,.bar';
 const context=/\b(?:timeline|gantt|schedule|planner|interval|task board|project plan)\b/i;
 const hostContext=e=>context.test(tokens([e.id,e.getAttribute('aria-label'),[...e.classList].join(' ')].join(' ')));
 if(risk.test(clean(document.title))||Array.from(document.querySelectorAll('input[type=password],input[type=email]')).some(e=>box(e)))return null;
 const allRows=Array.from(document.querySelectorAll(rootSel));
 if(allRows.length>80)return null;
 const adds=Array.from(document.querySelectorAll('button')).filter(e=>!e.form&&!e.matches(':disabled')&&
   !transport.some(k=>e.hasAttribute(k))&&box(e)&&
   [label(e),clean(e.innerText)].some(l=>/^(?:\+\s*(?:add\s+)?(?:task|interval|activity|item)|add (?:task|interval|activity|item)|new (?:task|interval|activity))$/i.test(l))&&
   !risk.test(label(e)+' '+clean(e.innerText)));
 if(adds.length!==1)return null;
 const add=adds[0],ak=key(add);
 if(!ak)return null;
 function readRow(e){
   const eb=box(e,'layout'), clipped=box(e,'clipped'), k=key(e);
   if(!eb||!clipped||!k||risk.test(tokens(e.getAttribute('aria-label'))))return null;
   const items=Array.from(e.querySelectorAll('input,select,textarea,button,a[href],[contenteditable]:not([contenteditable=false]),[role=button]'))
     .filter(c=>c.closest(rootSel)===e);
   if(items.length<3||items.length>9)return null;
   const cs={};let colors=0,progress=0,buttons=0;
   for(const c of items){
     const role=which(c),cb=box(c),ck=key(c);
     if(!role){
       if(c.form||transport.some(k=>c.hasAttribute(k))||!box(c,'layout'))return null;
       const passive=clean(c.getAttribute('data-f')||c.getAttribute('data-field')||label(c));
       if(c.tagName==='INPUT'&&c.type==='color'&&++colors===1)continue;
       if(c.tagName==='INPUT'&&(c.type==='number'||c.type==='range')&&++progress===1&&
          /^(?:progress|pct|percent|percentage|progress percent)$/i.test(passive)&&
          c.getAttribute('min')==='0'&&c.getAttribute('max')==='100')continue;
       const text=clean(c.innerText), action=label(c)||text;
       if(c.tagName==='BUTTON'&&(c.type==='button'||!c.hasAttribute('type'))&&++buttons<=3&&
          (/^(?:remove|delete|edit|move (?:up|down|left|right)|hapus|naik|turun)(?: (?:task|item))?$/i.test(action)||
           /^[↑↓←→▲▼◀▶×✕✖]$/u.test(text)&&(!label(c)||/^(?:remove|delete|move (?:up|down|left|right)|hapus|naik|turun)$/i.test(label(c)))))continue;
       return null;
     }
     if(cs[role]||!cb||!ck||!within(eb,cb)||c.form||c.matches(':disabled')||c.readOnly||
        transport.some(k=>c.hasAttribute(k))||risk.test(tokens([c.id,c.getAttribute('name'),label(c)].join(' '))))return null;
     cs[role]={c,box:cb,key:ck};
   }
   const {name,start,duration:dur}=cs;
   if(!name||!start||!dur||name.c.tagName!=='INPUT'||name.c.type!=='text'||
      start.c.tagName!=='SELECT'||start.c.multiple||dur.c.tagName!=='INPUT'||dur.c.type!=='number')return null;
   const nm=clean(name.c.value),d=dur.c.valueAsNumber;
   const draft=request?.allowDraft===true&&nm===''&&name.c.value==='';
   const validDuration=Number.isFinite(d)&&d>0&&d<=100000&&dur.c.validity.valid;
   if((!draft&&!validName(nm))||(!validDuration&&(!draft||dur.c.value!=='')))return null;
   const opts=Array.from(start.c.options);
   if(opts.length<2||opts.length>400||start.c.selectedIndex<0)return null;
   const choices=opts.flatMap((o,index)=>{
      const display=clean(o.textContent);
      return !o.disabled&&!o.parentElement.matches('optgroup[disabled]')&&timing(display)?[{index,display}]:[];
   });
   const selected=choices.find(x=>x.index===start.c.selectedIndex);
   if(!selected||new Set(choices.map(c=>c.display)).size!==choices.length)return null;
   const guide=choices.length<=64?choices:choices.filter(c=>c.index<12||c.index>=opts.length-12||
      Math.abs(c.index-selected.index)<=19);
   const common={key:k,name:nm,nameControl:{key:name.key,box:name.box},
     start:{key:start.key,box:start.box,index:selected.index,display:selected.display,count:opts.length,choices:guide},
     duration:validDuration?d:null,durationControl:{key:dur.key,box:dur.box,min:dur.c.getAttribute('min'),max:dur.c.getAttribute('max'),step:dur.c.getAttribute('step')},box:clipped,layoutBox:eb};
   if(draft)return common;
   const bars=Array.from(e.querySelectorAll(barSel)).filter(b=>b.closest(rootSel)===e&&box(b,'layout'));
   if(bars.length!==1)return null;
   const bar=bars[0],bb=box(bar,'layout'),st=getComputedStyle(bar),bk=key(bar);
   if(!bb||!bk||!within(eb,bb)||bb[2]<12||bb[3]<7||!/^rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)$|^rgba\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*1(?:\.0+)?\s*\)$/.test(st.backgroundColor))return null;
   const bc=clipping(bar,bb);
   const barFull=bc&&within(bc,bb);
   const paintHit=(b,node)=>{const h=document.elementFromPoint(b[0]+b[2]*.5,b[1]+b[3]*.5);
     return h&&(node.contains(h)||(getComputedStyle(node).pointerEvents==='none'&&
       e.contains(h)&&!h.closest('input,select,button,a[href]')));};
   const labelCandidates=[];
   const minText=b=>b[2]>=4&&b[3]>=4;
   const addLabel=(n,inside)=>{
      if(!n||clean(n.innerText??n.textContent)!==nm||n.closest(rootSel)!==e||
         n.querySelector('input,select,button,a[href]'))return;
      const b=box(n,'layout');
      if(!b||!within(eb,b)||(!inside&&Math.abs((b[1]+b[3]*.5)-(bb[1]+bb[3]*.5))>Math.max(18,bb[3])))return;
      labelCandidates.push({b,n});
   };
   for(const node of [...bar.children].slice(0,8))addLabel(node,true);
   const text=Array.from(bar.childNodes).filter(n=>n.nodeType===Node.TEXT_NODE&&clean(n.nodeValue)===nm);
   if(text.length===1){
     const rr=document.createRange();rr.selectNodeContents(text[0]);
     const q=rr.getBoundingClientRect(),b=[q.x,q.y,q.width,q.height];
     if(b.every(Number.isFinite)&&minText(b)&&within(eb,b)&&within(bb,b))labelCandidates.push({b,n:bar});
   }
   for(const peer of [bar.previousElementSibling,bar.nextElementSibling]){
     if(peer?.matches('.bar-label,.task-label,.timeline-label,.interval-label,[data-bar-label]'))addLabel(peer,false);
   }
   if(labelCandidates.length!==1)return null;
   const {b:lb,n:ln}=labelCandidates[0],lc=clipping(ln,lb);
   const visible=!!(barFull&&lc&&within(lc,lb)&&paintHit(bb,bar)&&paintHit(lb,ln));
   return {...common,bar:{key:bk,box:bb,color:st.backgroundColor,labelBox:lb,visible},barLabel:nm};
 }
 const out=[];
 for(const e of allRows){
   const r=readRow(e);
   if(r)out.push({e,r});
 }
 if(!out.length||out.length>16)return null;
 const group=out[0].e.parentElement;
 if(!out.every(x=>x.e.parentElement===group)||group===document.body)return null;
 const originals=Array.from(group.children).filter(e=>e.matches(rootSel)&&box(e,'clipped'));
 if(originals.length!==out.length)return null;
 let owner=null;
 for(let n=group,i=0;n&&n!==document.body&&i<6;n=n.parentElement,i++)
   if(n.contains(add)){owner=n;break;}
 // A chart and its one toolbar can be separate DOM branches. Require an
 // explicit unique visible chart heading and true native toolbar membership;
 // the chart's repeat-row group remains the stable scoping identity.
 if(!owner){
   const toolbar=add.closest('header,[role=toolbar],.toolbar,#toolbar');
   const headings=Array.from(document.querySelectorAll('h1,[role=heading][aria-level="1"]'))
       .filter(h=>box(h)&&context.test(clean(h.innerText)));
   if(!toolbar||toolbar.contains(group)||!box(toolbar,'clipped')||headings.length!==1||
      !context.test(clean(document.title))||!group.parentElement||group.parentElement===document.body)return null;
   owner=group;
 }
 if(!owner||(!hostContext(owner)&&!hostContext(group)&&!context.test(clean(document.title))&&
    !Array.from(owner.querySelectorAll('h1,h2,h3,[role=heading]')).slice(0,12).some(h=>box(h,'layout')&&context.test(clean(h.innerText)))))return null;
 const k=key(owner),ab=box(add);
 if(!k||!ab||(!group.matches('tbody,[role=rowgroup],[role=grid],[role=table],ul,ol,[role=list]')&&
     !out.every(({e})=>e.matches('.task-row,.timeline-row,.gantt-row,.row[data-task-id],.row[data-id]'))))return null;
 if(new Set(out.map(x=>x.r.name.toLowerCase())).size!==out.length)return null;
 const bounds=out.reduce((v,x)=>union(v,x.r.box),ab);
 const all=out.map((x,index)=>({...x.r,index})), draft=all.find(x=>x.name==='');
 return {kind:'native-interval-chart',key:k,stamp:performance.timeOrigin,box:bounds,
    add:{key:ak,box:ab,label:label(add)||clean(add.innerText)},rows:all.filter(x=>x!==draft),
    ...(draft?{draft}: {})};
}
"""
_KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,9})\Z')
_RISK=re.compile(r'\b(?:password|secret|account|profile|login|admin|email|phone|address|pay|billing|external|publish|upload|delete|api key|token|private|patient)\b',re.I)


def _url(page):
    u=page.url
    try:
        p=urlsplit(u)
        return u if p.scheme=='https' and p.netloc=='preview.invalid' and p.path.startswith('/') else None
    except (TypeError,ValueError):
        return None


def _key(x):
    return isinstance(x,str) and bool(_KEY.fullmatch(x))


def _box(b):
    return (isinstance(b,list) and len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b)
            and min(b[:2])>=0 and min(b[2:])>=4 and b[0]+b[2]<=1600 and b[1]+b[3]<=1000)


def _layout_box(b):
    return (isinstance(b,list) and len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b)
            and min(b[2:])>=4 and -20000<=b[0] and b[0]+b[2]<=20000
            and -2000<=b[1] and b[1]+b[3]<=3000)


def _control(x):
    return isinstance(x,dict) and _key(x.get('key')) and _box(x.get('box'))


def _validated(raw,*,allow_draft=False):
    if (not isinstance(raw,dict) or raw.get('kind')!=TAG or not _key(raw.get('key')) or not _box(raw.get('box'))
            or type(raw.get('stamp')) not in (int,float) or not math.isfinite(raw['stamp']) or not _control(raw.get('add'))
            or not isinstance(raw.get('rows'),list)):
        return None
    draft=raw.get('draft')
    if draft is not None and (not allow_draft or not isinstance(draft,dict) or draft.get('name')!=''
                              or 'bar' in draft or 'barLabel' in draft):
        return None
    rows=raw['rows']+([draft] if draft is not None else [])
    if not 1<=len(rows)<=16 or any(not _control(row) or not _layout_box(row.get('layoutBox')) or type(row.get('index')) is not int for row in rows):
        return None
    keys={raw['key'],raw['add']['key']}; names=set()
    for i,row in enumerate(sorted(rows,key=lambda row:row['index'])):
        if row['index']!=i:return None
        name=row.get('name')
        if (not isinstance(name,str) or len(name)>48 or _RISK.search(name) or name.casefold() in names
                or (row is not draft and (not name or row.get('barLabel')!=name or not isinstance(row.get('bar'),dict)
                                          or not _key(row['bar'].get('key')) or not _layout_box(row['bar'].get('box'))))
                or any(not _control(row.get(c)) for c in ('nameControl','start','durationControl'))):
            return None
        names.add(name.casefold())
        objs=[row,row['nameControl'],row['start'],row['durationControl']]
        if row is not draft:
            bar=row['bar']
            if (not _layout_box(bar.get('labelBox')) or type(bar.get('visible')) is not bool or (bar['visible'] and
                    (not _box(bar['box']) or not _box(bar['labelBox']))) or not isinstance(bar.get('color'),str) or
                not re.fullmatch(r'rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)|rgba\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*1(?:\.0+)?\s*\)',bar['color'])):
                return None
            objs.append(bar)
        for obj in objs:
            if obj['key'] in keys:return None
            keys.add(obj['key'])
        start,dur=row['start'],row.get('duration')
        if ((not (row is draft and dur is None) and (type(dur) not in (int,float) or not 0<dur<=100000))
                or type(start.get('index')) is not int or type(start.get('count')) is not int
                or not 0<=start['index']<start['count']<=400
                or not isinstance(start.get('display'),str) or not 1<=len(start['display'])<=26
                or not isinstance(start.get('choices'),list) or not any(isinstance(c,dict) and
                    c.get('index')==start['index'] and c.get('display')==start['display'] for c in start['choices'])):
            return None
    return raw

def observe(page,*,allow_draft=False):
    before=_url(page)
    if not before:return None
    raw=_validated(page.evaluate(OBSERVE_JS,{'allowDraft':allow_draft is True}),allow_draft=allow_draft is True)
    return raw if _url(page)==before else None
