"""Read only scoped native tables explicitly marked as containing example data."""
from __future__ import annotations

import json
import math
import re

from tools.native_palette_action import URL

TAG="native-collection-filter"
_KEY=re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,11})\Z")
_SAFE=re.compile(r"[A-Za-z][A-Za-z -]{0,25}\Z")
_FORBIDDEN=re.compile(r"\b(?:e-?mail|id|password|account|user|login|address|phone|customer|client|person|employee|member|contact|secret|token|credential|private|api|url|link|profile)\b",re.I)
OBSERVE_JS=r"""()=>{
 if(location.origin!=='https://preview.invalid'||window.top!==window||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||visualViewport?.offsetLeft!==0||visualViewport?.offsetTop!==0)return null;
 const norm=s=>String(s??'').replace(/\s+/g,' ').trim();
 const demo=/^(?:sample|example|demo) (?:data|records|items|table|collection|products|tasks|inventory|dataset)$/i;
 const ranked=/^(?:category|status|type|group|priority)$/i;
 const bad=/\b(?:e-?mail|id|password|account|user|login|address|phone|customer|client|person|employee|member|contact|secret|token|credential|private|api|url|link|profile)\b/i;
 const knownHeader=/^(?:item|title|product|task|category|status|type|group|priority|team|color|size|label)$/i;
 const safe=s=>/^[A-Za-z][A-Za-z -]{0,25}$/.test(s)&&!bad.test(s);
 const knownItem=/^(?:Amber|Birch|Cedar|Dune|Violet|Indigo|Maple|Willow|Oak|Pine|Spruce|Aspen|Alpha|Beta|Gamma|Delta|Echo|Foxtrot|Red|Blue|Green|Orange|Yellow|Purple|Circle|Square|Triangle|Notebook|Pencil|Eraser|Ruler|Marker|Binder|Desk|Chair|Lamp|Shelf|Keyboard|Mouse|Monitor|Speaker|Bottle|Mug|Plate|Spoon|Apple|Banana|Pear|Lemon|Cherry|Peach|Plum|Grape|Bread|Milk|Rice|Tea|Coffee|(?:Sample|Demo|Example|Item|Widget|Product|Task) [A-Z])$/i;
 const baseDenied='[hidden],[inert],[aria-hidden=true],template,form,nav,dialog,[role=dialog]';
 const scoped='main,section,article,[role=region],[data-example],[data-demo]';
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)
      return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body;n=n.parentElement){
      if(!n.parentElement||n.parentElement.children.length>1000||p.length>=12)return null;
      p.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
      if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function css(e,display){
   if(!e||e.closest(baseDenied))return false;
   if(display&&getComputedStyle(e).display!==display)return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
      const s=getComputedStyle(n);
      if(s.visibility!=='visible'||s.display==='none'||s.contentVisibility==='hidden'||Number(s.opacity)<.82||s.transform!=='none')return false;
   }
   return true;
 }
 function rect(q){
   const b=[q.x,q.y,q.width,q.height];
   return b.every(Number.isFinite)&&b[0]>=0&&b[1]>=0&&b[2]>=4&&b[3]>=6&&q.right<=1600&&q.bottom<=1000?b:null;
 }
 function hit(e,b){
   return [.22,.50,.78].every(x=>{
     const n=document.elementFromPoint(b[0]+x*b[2],b[1]+.5*b[3]);return n&&e.contains(n);
   });
 }
 function box(e,display,owned=true){
   if(!css(e,display))return null;
   const b=rect(e.getBoundingClientRect());return b&&(!owned||hit(e,b))?b:null;
 }
 function inside(p,q){
   return p[0]>=q[0]-1&&p[1]>=q[1]-1&&p[0]+p[2]<=q[0]+q[2]+1&&p[1]+p[3]<=q[1]+q[3]+1;
 }
 function named(e){
   const aria=norm(e.getAttribute('aria-label'));if(aria)return aria;
   const raw=norm(e.getAttribute('aria-labelledby'));
   if(raw){
     const ids=raw.split(' ');if(ids.length!==1)return '';
     const n=document.getElementById(ids[0]);return n&&box(n)?norm(n.innerText):'';
   }
   if(e.labels&&e.labels.length===1&&box(e.labels[0]))return norm(e.labels[0].innerText);
   return '';
 }
 function glyph(e,word,b){
   const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   let node=null,at=0,count=0;
   for(let n=w.nextNode();n;n=w.nextNode()){
     if(++count>12)return null;
     const s=n.nodeValue??'';if(!s.trim())continue;
     if(node||s.trim()!==word||!css(n.parentElement))return null;
     node=n;at=s.indexOf(word);
   }
   if(!node||at<0)return null;
   for(let n=node.parentElement;n&&e.contains(n);n=n.parentElement){
     if(['::before','::after'].some(p=>!['none','normal'].includes(getComputedStyle(n,p).content)))return null;
   }
   const r=document.createRange();r.setStart(node,at);r.setEnd(node,at+word.length);
   const rr=r.getClientRects(), t=rr.length===1&&rect(rr[0]);return t&&inside(t,b)&&hit(e,t)?t:null;
 }
 function workspace(table){
   for(let n=table.parentElement;n&&n!==document.body;n=n.parentElement){
     if(!n.matches(scoped)||!box(n,null,false))continue;
     if(demo.test(named(n))||[...n.children].some(h=>h.matches('h1,h2,h3,h4,[role=heading],legend')&&box(h)&&demo.test(norm(h.innerText))))return n;
   }
   return null;
 }
 const all=[...document.querySelectorAll('table')];
 if(all.length>24)return null;
 const tables=all.map(e=>[e,workspace(e)]).filter(([e,n])=>n&&box(e,'table',false));
 if(tables.length!==1)return null;
 const [table,zone]=tables[0];
 if(table.querySelector('table')||table.querySelector('tfoot')||table.tBodies.length!==1||
    !table.tHead||table.tHead.rows.length!==1||
    zone.querySelector('[aria-rowcount],[aria-rowindex],[aria-owns],[data-virtualized],[data-virtual],[rel=next],[rel=prev],[aria-label*="pagination" i],[class*="pagination" i]')||
    table.hasAttribute('aria-rowcount')||table.tBodies[0].rows.length>12)return null;
 const head=table.tHead.rows[0], names=[...head.cells].map(e=>norm(e.innerText));
 if(names.length<2||names.length>4||!names.every(x=>knownHeader.test(x))||
    new Set(names.map(x=>x.toLowerCase())).size!==names.length)return null;
 const controls=[];
 for(const field of zone.querySelectorAll('input[type=search],input[type=text],select')){
   if(field.form||field.readOnly||field.disabled||field.multiple||!box(field)||
      ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href'].some(x=>field.hasAttribute(x)))continue;
   const label=named(field), m=/^(?:filter by (category|status|type|group|priority)|(category|status|type|group|priority) (?:filter|search))$/i.exec(label);
   if(!m)continue;
   const column=names.findIndex(x=>x.toLowerCase()===(m[1]||m[2]).toLowerCase());
   if(column<0||!ranked.test(names[column]))continue;
   const ref=norm(field.getAttribute('aria-controls'));
   if(ref&&(!table.id||ref!==table.id||document.getElementById(ref)!==table||!key(table)?.startsWith('id:')))continue;
   if(!ref&&[...zone.querySelectorAll('table')].filter(e=>box(e,'table',false)).length!==1)continue;
   const options=[];
   if(field.tagName==='SELECT'){
     if(field.options.length<2||field.options.length>14)continue;
     for(const o of field.options){
       const value=o.value,label=norm(o.textContent);
       if(o.disabled||o.parentElement?.disabled||o.hidden||!((!value&&/^all(?: [a-z]+)?$/i.test(label))||(safe(value)&&safe(label)&&value.toLowerCase()===label.toLowerCase()))){
         options.length=0;break;
       }
       options.push({value,label});
     }
     if(!options.length||new Set(options.map(o=>o.value)).size!==options.length)continue;
   }
   const value=field.value;
   if(value&&!safe(value))continue;
   if(field.tagName==='SELECT'&&!options.some(o=>o.value===value))continue;
   controls.push({field,column,label,value,options});
 }
 if(controls.length!==1)return null;
 const {field,column,label,value,options}=controls[0], b=box(table,'table',false), hb=box(head,'table-row',false);
 function cell(e,owner,tag,word){
   if(e.tagName!==tag||e.closest('table')!==table||e.colSpan!==1||e.rowSpan!==1||
      e.querySelector('a,button,input,textarea,select,img,canvas,svg,video,[contenteditable],[hidden],[aria-hidden=true]'))return null;
   const text=norm(e.innerText), c=box(e,'table-cell');
   if(!c||!inside(c,owner)||text!==norm(e.textContent)||text!==word)return null;
   const textBox=glyph(e,text,c);
   return textBox?{text,box:c,textBox}:null;
 }
 if(!b||!hb||!inside(hb,b))return null;
 const headers=[...head.cells].map((e,i)=>cell(e,hb,'TH',names[i]));
 if(headers.some(h=>!h))return null;
 const rows=[],known=new Set(),hidden=[];
 let bottom=hb[1]+hb[3];
 function safeRow(row,base){
   if(row.cells.length!==names.length)return null;
   const out=[];
   for(let i=0;i<names.length;i++){
     const el=row.cells[i], text=norm(el.textContent);
     if(!safe(text)||(/^(?:item|title|product|task|label)$/i.test(names[i])&&!knownItem.test(text)))return null;
     if(base){
       const c=cell(el,base,'TD',text);
       if(!c||Math.abs(c.box[0]-headers[i].box[0])>3)return null;
       out.push(c);
     }else{
       if(el.tagName!=='TD'||el.colSpan!==1||el.rowSpan!==1||el.childElementCount)return null;
       out.push(text);
     }
   }
   return out;
 }
 for(const row of table.tBodies[0].rows){
   const rs=getComputedStyle(row);
   if(rs.display==='none'){
     if(!value||row.hasAttribute('inert')||row.getClientRects().length)return null;
     const data=safeRow(row,null);
     if(!data||data[column].toLowerCase()===value.toLowerCase())return null;
     hidden.push(data);continue;
   }
   const rb=box(row,'table-row',false);
   if(!rb||!inside(rb,b)||rb[1]<bottom-1)return null;
   const cells=safeRow(row,rb);
   if(!cells||value&&cells[column].text.toLowerCase()!==value.toLowerCase())return null;
   const sig=cells.map(c=>c.text.toLowerCase()).join('|');
   if(known.has(sig))return null;
   rows.push({box:rb,cells});known.add(sig);bottom=rb[1]+rb[3];
 }
 if(!value?(rows.length<4||rows.length>12):(rows.length<2||rows.length>11))return null;
 const tk=key(table),fk=key(field),zk=key(zone);
 if(!tk||!fk||!zk||tk===fk||tk===zk)return null;
 return {kind:'native-collection-filter',key:zk,stamp:performance.timeOrigin,box:box(zone,null,false),
       field:{key:fk,box:box(field),label,tag:field.tagName.toLowerCase(),type:field.type,value,options},
       collection:{key:tk,box:b,column,headers,rows,totalBodyRows:table.tBodies[0].rows.length,hiddenBodyRows:hidden.length}};
}"""


def selector(key):
    if not isinstance(key,str) or not _KEY.fullmatch(key):
        return None
    if key.startswith("id:"):
        return "[id="+json.dumps(key[3:])+"]"
    return "body"+"".join(f" > :nth-child({int(i)+1})" for i in key[4:].split("/"))


def _box(v):
    return (isinstance(v,list) and len(v)==4 and all(type(n) in (int,float) and math.isfinite(n) for n in v) and
            min(v[:2])>=0 and v[2]>=4 and v[3]>=6 and v[0]+v[2]<=1600 and v[1]+v[3]<=1000)


def _clean(s):
    return isinstance(s,str) and _SAFE.fullmatch(s) and not _FORBIDDEN.search(s)


def observe(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    try:
        r=page.evaluate(OBSERVE_JS)
        if not isinstance(r,dict) or r.get("kind")!=TAG or not selector(r.get("key")) or not _box(r.get("box")):
            return None
        stamp=r.get("stamp")
        if type(stamp) not in (float,int) or not math.isfinite(stamp) or stamp<=0:
            return None
        f,c=r.get("field"),r.get("collection")
        if any(not isinstance(x,dict) or not selector(x.get("key")) or not _box(x.get("box")) for x in (f,c)):
            return None
        value=f.get("value")
        if value!="" and not _clean(value):
            return None
        rows,heads,column=c.get("rows"),c.get("headers"),c.get("column")
        if not isinstance(heads,list) or not 2<=len(heads)<=4 or type(column) is not int or not 0<=column<len(heads):
            return None
        if not isinstance(rows,list) or not (4 if not value else 2)<=len(rows)<=(12 if not value else 11):
            return None
        def cells(arr):
            return isinstance(arr,list) and len(arr)==len(heads) and all(
                isinstance(g,dict) and _clean(g.get("text")) and _box(g.get("box")) and _box(g.get("textBox")) for g in arr)
        if not cells(heads):
            return None
        if any(not isinstance(row,dict) or not _box(row.get("box")) or not cells(row.get("cells")) for row in rows):
            return None
        if value and any(row["cells"][column]["text"].lower()!=value.lower() for row in rows):
            return None
        n,h=c.get("totalBodyRows"),c.get("hiddenBodyRows")
        if type(n) is not int or type(h) is not int or not 0<=h<=10 or n!=len(rows)+h or n>12 or not value and h:
            return None
        return r
    except (AttributeError,TypeError,ValueError):
        return None
