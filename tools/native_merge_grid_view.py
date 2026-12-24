"""Read only visible evidence from a native DOM 4 by 4 numeric-merge board."""
from __future__ import annotations

import json
import math
import re

from tools.native_palette_action import URL

TAG="native-merge-grid"
_KEY=re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,11})\Z")
OBSERVE_JS=r"""()=>{
 if(location.origin!=='https://preview.invalid'||window.top!==window||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||visualViewport?.offsetLeft!==0||visualViewport?.offsetTop!==0)return null;
 const unsafe='form,nav,[hidden],[inert],[aria-hidden=true],dialog,[role=dialog],template,[contenteditable=true],iframe';
 const reduced=/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/;
 function key(e){
   if(reduced.test(e.id)&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)return 'id:'+e.id;
   const parts=[];
   for(let n=e;n&&n!==document.body;n=n.parentElement){
      if(!n.parentElement||n.parentElement.children.length>1000||parts.length>=12)return null;
      parts.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
      if(n.parentElement===document.body)return 'dom:'+parts.join('/');
   }
   return null;
 }
 function box(r){
   const b=[r.x,r.y,r.width,r.height];
   return b.every(Number.isFinite)&&b[0]>=0&&b[1]>=0&&b[2]>=4&&b[3]>=6&&r.right<=1600&&r.bottom<=1000?b:null;
 }
 function physical(e){
   if(!(e instanceof HTMLElement)||e.closest(unsafe))return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
      const s=getComputedStyle(n);
      if(s.visibility!=='visible'||s.display==='none'||s.contentVisibility==='hidden'||Number(s.opacity)<.90)return false;
   }
   return true;
 }
 const rect=e=>physical(e)?box(e.getBoundingClientRect()):null;
 const within=(p,b,pad=0)=>p[0]>=b[0]-pad&&p[1]>=b[1]-pad&&p[0]+p[2]<=b[0]+b[2]+pad&&p[1]+p[3]<=b[1]+b[3]+pad;
 function owned(e,b){
   const hit=document.elementFromPoint(b[0]+.5*b[2],b[1]+.5*b[3]);
   return !!hit&&e.contains(hit);
 }
 function animated(e){
   return e.getAnimations().some(a=>a.playState==='running'||a.pending);
 }
 function matrix(list){
   if(list.length!==16)return null;
   const entries=list.map(e=>[e,rect(e)]);
   if(entries.some(([e,b])=>!b||e.matches('button,a,input,select,textarea,details,summary,[role=button]')||animated(e)))return null;
   entries.sort((a,b)=>a[1][1]-b[1][1]||a[1][0]-b[1][0]);
   const rows=[];
   for(let j=0;j<4;j++)rows.push(entries.slice(j*4,j*4+4).sort((a,b)=>a[1][0]-b[1][0]));
   const [x,y,w,h]=rows[0][0][1];
   if(w<32||h<32||w>150||h>150||Math.abs(w-h)>Math.max(3,w*.07))return null;
   const dw=rows[0][1][1][0]-x,dh=rows[1][0][1][1]-y;
   if(dw<w-1||dh<h-1||dw>w*1.5||dh>h*1.5||Math.abs(dw-dh)>4)return null;
   for(let i=0;i<4;i++)for(let j=0;j<4;j++){
      const b=rows[i][j][1];
      if(Math.abs(b[2]-w)>3||Math.abs(b[3]-h)>3||Math.abs(b[0]-x-j*dw)>3||Math.abs(b[1]-y-i*dh)>3)return null;
   }
   const end=rows[3][3][1];
   return {entries:rows.flat(), board:[x,y,end[0]+end[2]-x,end[1]+end[3]-y]};
 }
 function cells(e){
   const children=[...e.children];
   if(children.length===16)return children;
   if(children.length!==4||children.some(n=>n.children.length!==4))return [];
   return children.flatMap(n=>[...n.children]);
 }
 function power(v){
   if(!/^[1-9]\d{0,5}$/.test(v))return null;
   const n=Number(v);
   return n>=2&&n<=131072&&(n&(n-1))===0?n:null;
 }
 function snapshot(base,scope){
   const scopeBox=rect(scope);
   if(!scopeBox||!within(base.board,scopeBox,1)||scopeBox[2]>base.board[2]*1.40||
      scopeBox[3]>base.board[3]*1.40||animated(scope))return null;
   const walker=document.createTreeWalker(scope,NodeFilter.SHOW_TEXT);
   const known=new Map(), covered=new Map();
   function painted(owner,cell,opaque=false){
      let found=null;
      for(let p=owner;p&&p!==scope;p=p.parentElement){
         if(animated(p))return null;
         const pr=rect(p),s=getComputedStyle(p), bg=s.backgroundColor;
         if(s.fontSize==='0px'||['::before','::after'].some(q=>!['none','normal'].includes(getComputedStyle(p,q).content)))return null;
         if(pr&&within(pr,cell,3)&&within(cell,pr,4)&&
            (opaque ? /^rgb\(\s*\d{1,3},\s*\d{1,3},\s*\d{1,3}\)$/.test(bg)&&Number(s.opacity)===1&&
                s.backgroundImage==='none'&&s.mixBlendMode==='normal' : bg!=='rgba(0, 0, 0, 0)'&&bg!=='transparent')){
            found={element:p,box:pr};
            if(opaque)break;
         }
      }
      return found;
   }
   let scanned=0;
   for(let n=walker.nextNode();n;n=walker.nextNode()){
      if(++scanned>150)return null;
      const word=n.data.trim(),e=n.parentElement;
      if(!word||!physical(e))continue;
      const start=n.data.indexOf(word);
      const textRange=document.createRange();
      textRange.setStart(n,start);textRange.setEnd(n,start+word.length);
      const rr=textRange.getClientRects();
      if(rr.length!==1)continue;
      const g=box(rr[0]);
      if(!g||!within(g,base.board,2))continue;
      const idx=base.entries.findIndex(([,b])=>within(g,b,1));
      if(idx<0)return null;
      const [,b]=base.entries[idx],dx=Math.abs(g[0]+g[2]/2-b[0]-b[2]/2),dy=Math.abs(g[1]+g[3]/2-b[1]-b[3]/2);
      if(dx>Math.max(3,b[2]*.17)||dy>Math.max(3,b[3]*.17))continue;
      const value=power(word);
      if(!value||g[3]<10)return null;
      const cellLike=painted(e,b);
      if(!cellLike)return null;
      const hits=[[.18,.25],[.50,.25],[.82,.25],[.18,.75],[.50,.75],[.82,.75],[.50,.50]].map(([x,y])=>
         document.elementFromPoint(g[0]+g[2]*x,g[1]+g[3]*y));
      if(hits.some(h=>!h||!scope.contains(h)))return null;
      const owns=(hit)=>e.contains(hit)||hit.contains(e)&&cellLike.element.contains(hit);
      if(!hits.every(owns)){
         if(hits.some(owns))return null;
         const covering=hits.map(h=>painted(h,b,true));
         if(covering.some(c=>!c||c.element!==covering[0].element))return null;
         const top=covering[0];
         if(top.element.contains(e)||cellLike.element.contains(top.element)||!within(g,top.box))return null;
         if(covered.has(idx)&&covered.get(idx)!==top.element)return null;
         covered.set(idx,top.element);
         continue;
      }
      if(known.has(idx))return null;
      known.set(idx,{value,textBox:g,tileBox:cellLike.box,owner:e});
   }
   if(known.size<2||[...covered].some(([i,top])=>!known.has(i)||!top.contains(known.get(i).owner)))return null;
   const result=base.entries.map(([,b],i)=>{
     if(!owned(scope,b))return null;
     const item=known.get(i);
     return {row:Math.floor(i/4),col:i%4,box:b,value:item?.value??0,textBox:item?.textBox??null,tileBox:item?.tileBox??null};
   });
   return result.some(x=>!x)?null:result;
 }
 const all=[...document.querySelectorAll('main,section,article,div,[role=grid]')];
 if(all.length>1800)return null;
 const boards=[];
 for(const e of all){
   const children=cells(e);
   if(children.length!==16)continue;
   const base=matrix(children);
   if(!base)continue;
   // Flat cells and native row wrappers may share a visual matrix, but only
   // one original set of leaf cells may claim that square.
   for(const scope of [e,e.parentElement]){
      if(!scope||scope===document.body)continue;
      const values=snapshot(base,scope),k=key(scope);
      if(!values||!k)continue;
      boards.push({base,scope,k,values});
      break;
   }
 }
 if(boards.length!==1)return null;
 const {base,scope,k,values}=boards[0];
 const a=document.activeElement, body=a===document.body||a===document.documentElement;
 const focused=!body&&(a===scope||scope.contains(a))&&!a.matches('button,input,textarea,select,[contenteditable=true],a[href]');
 return {kind:'native-merge-grid',key:k,stamp:performance.timeOrigin,box:base.board,values:values.map(c=>c.value),cells:values,
         control:{key:k,box:rect(scope),focused,bodyFocused:body},score:null};
}"""


def selector(key):
    if not isinstance(key,str) or not _KEY.fullmatch(key):
        return None
    if key.startswith("id:"):
        return "[id="+json.dumps(key[3:])+"]"
    return "body"+"".join(f" > :nth-child({int(i)+1})" for i in key[4:].split("/"))


def _box(b):
    return (isinstance(b,list) and len(b)==4 and all(type(x) in (int,float) and math.isfinite(x) for x in b) and
            b[0]>=0 and b[1]>=0 and b[2]>=4 and b[3]>=6 and b[0]+b[2]<=1600 and b[1]+b[3]<=1000)


def _value(n):
    return type(n) is int and (n==0 or 2<=n<=131072 and n&(n-1)==0)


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
        cells,values,control=r.get("cells"),r.get("values"),r.get("control")
        if (not isinstance(cells,list) or len(cells)!=16 or not isinstance(values,list) or len(values)!=16 or
            not all(_value(x) for x in values) or sum(bool(v) for v in values)<2 or
            not isinstance(control,dict) or control.get("key")!=r["key"] or not _box(control.get("box")) or
            type(control.get("focused")) is not bool or type(control.get("bodyFocused")) is not bool):
            return None
        for i,c in enumerate(cells):
            if (not isinstance(c,dict) or c.get("row")!=i//4 or c.get("col")!=i%4 or c.get("value")!=values[i] or
                not _box(c.get("box")) or (not all(_box(c.get(k)) for k in ("textBox","tileBox")) if values[i] else
                   any(c.get(k) is not None for k in ("textBox","tileBox")))):
                return None
        return r
    except (AttributeError,TypeError,ValueError):
        return None
