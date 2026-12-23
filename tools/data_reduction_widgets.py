"""Observe only the approved local CSV example in a fully visible native table."""
from __future__ import annotations

import math
import re

from tools.native_palette_action import URL

TAG = "native-data-table"
_HEADERS = ("Item","Team","Status")
_CELLS = (frozenset(("Amber","Birch","Cedar","Dune")),frozenset(("North","East","West")),frozenset(("Ready","Hold")))
_KEY = re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,11})\Z")

OBSERVE_JS = r"""()=>{
 if(location.origin!=='https://preview.invalid'||window!==window.top||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||visualViewport?.offsetLeft!==0||visualViewport?.offsetTop!==0)return [];
 const M=[['Amber','Birch','Cedar','Dune'],['North','East','West'],['Ready','Hold']];
 const N=['Item','Team','Status'];
 const unsafe='[hidden],[inert],[aria-hidden=true],dialog,[role=dialog],form,nav,template';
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
 function box(e,display,hit=false){
   if(!e||e.closest(unsafe)||getComputedStyle(e).display!==display)return null;
   const r=e.getBoundingClientRect(),v=[r.x,r.y,r.width,r.height];
   if(v.some(x=>!Number.isFinite(x))||r.left<0||r.top<0||r.right>1600||r.bottom>1000||r.width<8||r.height<9)return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||s.contentVisibility==='hidden'||Number(s.opacity)<.86||
        (s.transform!=='none'&&n!==document.body))return null;
   }
   if(hit)for(const [a,b] of [[.17,.23],[.83,.23],[.5,.5],[.17,.77],[.83,.77]]){
     const h=document.elementFromPoint(r.x+a*r.width,r.y+b*r.height);
     if(!h||!e.contains(h))return null;
   }
   return v;
 }
 function inside(inner,outer){
   return inner[0]>=outer[0]-1&&inner[1]>=outer[1]-1&&
          inner[0]+inner[2]<=outer[0]+outer[2]+1&&inner[1]+inner[3]<=outer[1]+outer[3]+1;
 }
 const trim=s=>s.replace(/[\t\r\n ]+/g,' ').trim();
 function glyph(el,word,cellBox){
   const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
   let match=null, start=0, n=0;
   for(let node=walker.nextNode();node;node=walker.nextNode()){
     if(++n>12)return null;
     const raw=node.nodeValue??'', exact=raw.trim();
     if(!exact)continue;
     if(match||exact!==word)return null;
     match=node;start=raw.indexOf(word);
   }
   if(!match||start<0)return null;
   const owner=match.parentElement;
   for(let e=owner;e&&el.contains(e);e=e.parentElement){
     const style=getComputedStyle(e);
     if(e.matches(unsafe)||style.visibility!=='visible'||style.display==='none'||
        style.contentVisibility==='hidden'||Number(style.opacity)<.86||
        style.fontSize==='0px'||['::before','::after'].some(p=>{
          const content=getComputedStyle(e,p).content;
          return content!=='none'&&content!=='normal';
        }))return null;
   }
   const range=document.createRange();
   range.setStart(match,start);range.setEnd(match,start+word.length);
   const rects=range.getClientRects();
   if(rects.length!==1)return null;
   const q=rects[0], b=[q.x,q.y,q.width,q.height];
   if(b.some(v=>!Number.isFinite(v))||b[0]<0||b[1]<0||b[2]<=4||b[3]<=6||
      q.right>1600||q.bottom>1000||!inside(b,cellBox))return null;
   for(const x of [.22,.50,.78]){
     const h=document.elementFromPoint(q.x+x*q.width,q.y+.5*q.height);
     if(!h||!(h===owner||owner.contains(h))||!el.contains(h))return null;
   }
   return b;
 }
 function cell(el,table,outer,want,tag){
   if(el.tagName!==tag||el.closest('table')!==table||el.colSpan!==1||el.rowSpan!==1||
      el.querySelector('a,button,input,textarea,select,img,canvas,svg,video,[contenteditable],[hidden],[aria-hidden=true]'))return null;
   // Check only exact literals and never serialize any out-of-scope text.
   const shown=trim(el.innerText), actual=trim(el.textContent);
   if(shown!==actual||!want.includes(shown))return null;
   const b=box(el,'table-cell',true);
   if(!b||!inside(b,outer))return null;
   const textBox=glyph(el,shown,b);
   return textBox?{value:shown,box:b,textBox}:null;
 }
 function parse(table){
   if(table.querySelector('table')||table.querySelector('tfoot')||
      table.tBodies.length!==1||!table.tHead||table.tHead.rows.length!==1)return null;
   if([...table.children].some(e=>!['THEAD','TBODY','COLGROUP','CAPTION'].includes(e.tagName)))return null;
   const b=box(table,'table'), k=key(table);
   const n=table.tBodies[0].rows.length;
   if(!b||!k||n<4||n>5||table.rows.length!==n+1)return null;
   const h=table.tHead.rows[0], hb=box(h,'table-row');
   if(h.cells.length!==3||!hb||!inside(hb,b))return null;
   const headers=Array.from(h.cells,(e,i)=>cell(e,table,hb,[N[i]],'TH'));
   if(headers.some(x=>!x))return null;
   const rows=[], seen=new Set(), ids=new Set();
   let bottom=hb[1]+hb[3];
   for(const row of table.tBodies[0].rows){
     const rb=box(row,'table-row'), rk=key(row);
     if(!rb||!rk||ids.has(rk)||row.cells.length!==3||!inside(rb,b)||rb[1]<bottom-1)return null;
     const cells=Array.from(row.cells,(e,i)=>cell(e,table,rb,M[i],'TD'));
     if(cells.some(x=>!x)||cells.some((c,i)=>Math.abs(c.box[0]-headers[i].box[0])>3||
                           Math.abs(c.box[2]-headers[i].box[2])>3))return null;
     rows.push({key:rk,box:rb,cells});ids.add(rk);seen.add(cells.map(c=>c.value).join('|'));
     bottom=rb[1]+rb[3];
   }
   if(seen.size!==4||new Set(rows.map(r=>r.cells[0].value)).size!==4)return null;
   return {kind:'native-data-table',key:k,stamp:performance.timeOrigin,box:b,headers,rows};
 }
 const all=Array.from(document.querySelectorAll('table'));
 if(all.length>16)return [];
 const eligible=all.map(parse).filter(Boolean);
 return eligible.length===1?eligible:[];
}"""


def _key(value):
    return isinstance(value,str) and bool(_KEY.fullmatch(value))


def _box(value):
    return (isinstance(value,list) and len(value)==4 and
            all(type(x) in (int,float) and math.isfinite(x) for x in value) and
            min(value[:2])>=0 and min(value[2:])>=8 and value[0]+value[2]<=1600 and value[1]+value[3]<=1000)


def _entry(value, allowed):
    if (not isinstance(value,dict) or not isinstance(value.get("value"),str) or
        value["value"] not in allowed or not _box(value.get("box"))):
        return False
    b=value.get("textBox")
    if (not isinstance(b,list) or len(b)!=4 or
        not all(type(x) in (int,float) and math.isfinite(x) for x in b) or
        b[0]<0 or b[1]<0 or b[2]<=4 or b[3]<=6 or b[0]+b[2]>1600 or b[1]+b[3]>1000):
        return False
    x,y,w,h=value["box"]
    return b[0]>=x-1 and b[1]>=y-1 and b[0]+b[2]<=x+w+1 and b[1]+b[3]<=y+h+1


def observe(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return []
    try:
        out=page.evaluate(OBSERVE_JS)
    except Exception:
        return []
    if not isinstance(out,list) or len(out)!=1 or not isinstance(out[0],dict):
        return []
    record=out[0]
    stamp=record.get("stamp")
    hs,rows=record.get("headers"),record.get("rows")
    if (record.get("kind")!=TAG or not _key(record.get("key")) or not _box(record.get("box")) or
        type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(hs,list) or len(hs)!=3 or
        not all(_entry(x,(name,)) for x,name in zip(hs,_HEADERS)) or
        not isinstance(rows,list) or not 4<=len(rows)<=5):
        return []
    clean=[]
    seen=set()
    for row in rows:
        if (not isinstance(row,dict) or not _key(row.get("key")) or row["key"] in seen or
            row["key"]==record["key"] or not _box(row.get("box"))):
            return []
        cells=row.get("cells")
        if not isinstance(cells,list) or len(cells)!=3 or not all(_entry(c,v) for c,v in zip(cells,_CELLS)):
            return []
        seen.add(row["key"])
        clean.append(dict(key=row["key"],box=row["box"],cells=[dict(value=c["value"],box=c["box"],textBox=c["textBox"]) for c in cells]))
    if (len({tuple(c["value"] for c in row["cells"]) for row in clean})!=4 or
        len({row["cells"][0]["value"] for row in clean})!=4):
        return []
    return [dict(kind=TAG,key=record["key"],stamp=stamp,box=record["box"],
                 headers=[dict(value=c["value"],box=c["box"],textBox=c["textBox"]) for c in hs],rows=clean)]
