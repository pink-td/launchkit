"""Observe and activate a scoped native sort control on a public example table."""
from __future__ import annotations

import json
import re
import time

from tools.native_palette_action import URL, _box, _near, _key, _element
from tools.numeric_panel_transport import Rejected

TAG="native-table-sort"
OBSERVE_JS=r"""()=>{
 if(location.origin!=='https://preview.invalid'||window.top!==window||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||visualViewport?.offsetLeft!==0||visualViewport?.offsetTop!==0)return null;
 const norm=s=>String(s??'').replace(/\s+/g,' ').trim();
 const demo=/^(?:(?:sample|example|demo) (?:data|records|items|table|collection|products|tasks|inventory|dataset)|(?:inventory|product|task|score) (?:example|demo))$/i;
 const risky=/\b(?:name|e-?mail|id|password|account|user|login|address|phone|customer|client|person|employee|member|contact|secret|token|credential|private|url|link|profile|order|payment|balance)\b/i;
 const header=/^(?:item|title|product|task|category|status|type|group|priority|team|region|color|size|label|price|cost|score|rating|quantity|count|stock|units|value|points|weight|length)$/i;
 const sample=/^(?:Amber|Birch|Cedar|Dune|Dove|Violet|Indigo|Maple|Willow|Oak|Pine|Spruce|Aspen|Alpha|Beta|Gamma|Delta|Echo|Foxtrot|Red|Blue|Green|Orange|Yellow|Purple|Circle|Square|Triangle|Notebook|Pencil|Eraser|Ruler|Marker|Binder|Desk|Chair|Lamp|Shelf|Keyboard|Mouse|Monitor|Speaker|Bottle|Mug|Plate|Spoon|Apple|Banana|Pear|Lemon|Cherry|Peach|Plum|Grape|Bread|Milk|Rice|Tea|Coffee|North|South|East|West|Ready|Hold|Done|Open|Closed|Pending|Active|Inactive|Small|Medium|Large|High|Low|(?:Sample|Demo|Example|Item|Widget|Product|Task|Team|Type|Group) (?:[A-Z]|[1-9]\d?))$/i;
 const value=s=>s.length<=28&&!risky.test(s)&&(sample.test(s)||/^[$€£]?-?(?:0|[1-9]\d{0,3})(?:\.\d{1,3})?$/.test(s));
 const denied='form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],template,iframe';
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body;n=n.parentElement){
     if(!n.parentElement||n.parentElement.children.length>1000||p.length>=10)return null;
     p.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function visible(e){
   if(!e||e.closest(denied))return false;
   const editable=e.closest('[contenteditable]:not([contenteditable=false])');
   if(editable&&(editable.tagName!=='TD'||editable.getAttribute('contenteditable')!=='true'||
      editable.parentElement.closest('[contenteditable]:not([contenteditable=false])')))return false;
   for(let p=e;p&&p!==document.documentElement;p=p.parentElement){
      const s=getComputedStyle(p);
      if(s.visibility!=='visible'||s.display==='none'||s.contentVisibility==='hidden'||Number(s.opacity)<.9||s.transform!=='none')return false;
   }
   return true;
 }
 function rect(r){
   return r&&[r.x,r.y,r.width,r.height].every(Number.isFinite)&&r.left>=0&&r.top>=0&&r.width>=4&&r.height>=6&&r.right<=1600&&r.bottom<=1000?
          [r.x,r.y,r.width,r.height]:null;
 }
 function hit(e,b){
   return [.22,.5,.78].every(x=>{
     const n=document.elementFromPoint(b[0]+b[2]*x,b[1]+b[3]*.5);return n&&e.contains(n);
   });
 }
 const box=(e,hitCheck=true)=>visible(e)&&((b)=>b&&(!hitCheck||hit(e,b))?b:null)(rect(e.getBoundingClientRect()));
 const inside=(a,b)=>a[0]>=b[0]-1&&a[1]>=b[1]-1&&a[0]+a[2]<=b[0]+b[2]+1&&a[1]+a[3]<=b[1]+b[3]+1;
 function literal(e,b,check){
   const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   let node=null,word='',at=0,n=0;
   for(let x=w.nextNode();x;x=w.nextNode()){
     if(++n>16)return null;
     const s=x.nodeValue??'', t=s.trim();
     if(!t)continue;
     if(node||!visible(x.parentElement)||!check(t))return null;
     node=x;word=t;at=s.indexOf(t);
   }
   if(!node||at<0)return null;
   const r=document.createRange();r.setStart(node,at);r.setEnd(node,at+word.length);
   const rr=r.getClientRects(),g=rr.length===1&&rect(rr[0]);
   return g&&inside(g,b)&&hit(e,g)?{text:word,box:b,textBox:g}:null;
 }
 function marker(table){
   if(table.caption&&box(table.caption)&&demo.test(norm(table.caption.innerText)))return table;
   for(let e=table.parentElement;e&&e!==document.body;e=e.parentElement){
     if(!e.matches('main,section,article,[role=region],[data-sample],[data-demo]')||!box(e,false))continue;
     if(demo.test(norm(e.getAttribute('aria-label')))||[...e.children].some(h=>
           h.matches('h1,h2,h3,h4,[role=heading]')&&box(h)&&demo.test(norm(h.innerText))))return e;
   }
   return null;
 }
 function parse(table){
   const scope=marker(table), area=scope||table.closest('main,section,article,[role=main]'),b=box(table,false),k=key(table);
   if(!area||!box(area,false)||!b||!k||getComputedStyle(table).display!=='table'||table.querySelector('table,tfoot')||
      table.tBodies.length!==1||!table.tHead||table.tHead.rows.length!==1||
      table.hasAttribute('aria-rowcount')||area.querySelector('[aria-rowindex],[data-virtualized],[data-virtual],[rel=next],[rel=prev],[aria-label*="pagination" i],[class*="pagination" i],[draggable=true]'))return null;
   const head=table.tHead.rows[0],hb=box(head,false),rows=table.tBodies[0].rows;
   if(!hb||!inside(hb,b)||getComputedStyle(head).display!=='table-row'||head.cells.length<2||head.cells.length>6||
      rows.length<3||rows.length>18||table.rows.length!==rows.length+1)return null;
   const headers=[],controls=[];
   for(const [column,th] of [...head.cells].entries()){
      const bb=box(th,false);
      if(th.tagName!=='TH'||!bb||!inside(bb,hb)||th.colSpan!==1||th.rowSpan!==1||getComputedStyle(th).display!=='table-cell')return null;
      const h=literal(th,bb,s=>header.test(s)&&!risky.test(s));
      if(!h)return null;
      headers.push(h);
      const buttons=[...th.querySelectorAll('button')];
      if(!buttons.length){
         const declared=th.getAttribute('aria-sort'), raw=norm(th.getAttribute('aria-label')||th.getAttribute('title'));
         const subject=h.text.toLowerCase(), direction=norm(th.getAttribute('data-sort-direction'));
         const hint=new RegExp('^(?:sort (?:by )?'+subject+'(?: (?:ascending|descending))?|'+subject+' sort(?: (?:ascending|descending))?)$','i').test(raw);
         const css=getComputedStyle(th);
         const arrow=/[\u2191\u2193\u2195\u25B2\u25BC\u25B4\u25BE]/;
         const glyph=['::before','::after'].some(p=>arrow.test(getComputedStyle(th,p).content||''));
         const marked=th.classList.contains('sortable')&&norm(th.getAttribute('data-column')).toLowerCase()===subject&&
                      (css.cursor==='pointer'||glyph);
         if(!hint&&!marked&&declared===null)continue;
         if(!(hint||marked||/^(?:none|ascending|descending)$/.test(declared||''))||
            declared!==null&&!/^(?:none|ascending|descending)$/.test(declared)||
            direction&&!/^(?:ascending|descending)$/.test(direction)||
            declared&&declared!=='none'&&direction&&direction!==declared||
            th.closest('a[href],[contenteditable]:not([contenteditable=false])')||
            th.querySelector('a,button,input,select,textarea,summary,details,[role=button],[tabindex],[contenteditable]')||
            ['form','formaction','href','target','download','popovertarget','commandfor'].some(x=>th.hasAttribute(x)))return null;
         const ck=key(th);
         if(!ck||!hit(th,bb))return null;
         const ariaSort=declared&&declared!=='none'?declared:direction||'none';
         controls.push({key:ck,box:bb,column,ariaSort,label:hint?raw:'Sort by '+h.text,interaction:'table-header',
                        focusable:th.hasAttribute('tabindex')&&th.tabIndex>=0});
         continue;
      }
      if(buttons.length!==1)return null;
      const c=buttons[0],cb=box(c),ck=key(c),ariaSort=th.getAttribute('aria-sort')||'none';
      const label=norm(c.getAttribute('aria-label')||c.getAttribute('title')||c.innerText);
      const subject=h.text.toLowerCase();
      const explicit=new RegExp('^(?:sort (?:by )?'+subject+'(?: (?:ascending|descending))?|'+subject+' sort(?: (?:ascending|descending))?)$','i').test(label);
      const native=(th.hasAttribute('aria-sort')&&/^(?:none|ascending|descending)$/.test(ariaSort)&&label.toLowerCase()===subject);
      if(!cb||!inside(cb,bb)||!ck||!label||risky.test(label)||(!explicit&&!native)||
         !/^(?:none|ascending|descending)$/.test(ariaSort)||c.form||c.disabled||c.closest('a[href]')||
         ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'].some(x=>c.hasAttribute(x)))return null;
      controls.push({key:ck,box:cb,column,ariaSort,label,interaction:'button'});
   }
   if(!controls.length||new Set(headers.map(x=>x.text.toLowerCase())).size!==headers.length)return null;
   const r=[];
   let last=hb[1]+hb[3];
   for(const row of rows){
      const rb=box(row,false);
      if(!rb||!inside(rb,b)||rb[1]<last-1||getComputedStyle(row).display!=='table-row'||row.cells.length!==headers.length)return null;
      const cells=[];
      for(const [i,td] of [...row.cells].entries()){
         const q=box(td);
         if(td.tagName!=='TD'||!q||!inside(q,rb)||Math.abs(q[0]-headers[i].box[0])>3||td.colSpan!==1||td.rowSpan!==1||
            getComputedStyle(td).display!=='table-cell'||td.querySelector('a,button,input,textarea,select,img,canvas,svg,video,[hidden],[aria-hidden=true]'))return null;
         const c=literal(td,q,value);
         if(!c||norm(td.innerText)!==c.text)return null;
         cells.push(c);
      }
      r.push({box:rb,cells});last=rb[1]+rb[3];
   }
   const numeric=controls.filter(c=>r.every(z=>/^-?(?:0|[1-9]\d{0,3})(?:\.\d{1,3})?$/.test(z.cells[c.column].text)));
   const active=numeric.filter(c=>c.ariaSort!=='none');
   if(!numeric.length||active.length>1||(!scope&&r.some(z=>!z.cells.some(q=>sample.test(q.text)))))return null;
   const control=active[0]||numeric[0], ending=/ (ascending|descending)$/i.exec(control.label);
   return {kind:'native-table-sort',key:k,stamp:performance.timeOrigin,box:b,headers,rows:r,control,
           directionHint:ending?ending[1].toLowerCase():null};
 }
 const tables=[...document.querySelectorAll('table')];
 if(tables.length>24)return null;
 const matches=tables.map(parse).filter(Boolean);
 return matches.length===1?matches[0]:null;
}"""

_CHECK=r"""(e,p)=>{
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||window.top!==window||
    !(p.interaction==='table-header'?e instanceof HTMLTableCellElement&&e.tagName==='TH':e instanceof HTMLButtonElement)||!e.isConnected||e.form||e.disabled||
    e.closest('form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],a[href]')||
    ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'].some(x=>e.hasAttribute(x)))return false;
 const th=e.closest('th'), table=th?.closest('table');
 if(!th||!table||th.cellIndex!==p.column)return false;
 const declared=th.getAttribute('aria-sort'), direction=th.getAttribute('data-sort-direction');
 const status=p.interaction==='table-header'&&(!declared||declared==='none')?direction||'none':declared||'none';
 if(status!==p.ariaSort||p.interaction==='table-header'&&(e!==th||
    th.closest('[contenteditable]:not([contenteditable=false])')||
    th.querySelector('a,button,input,select,textarea,summary,details,[role=button],[tabindex],[contenteditable]')))return false;
 const q=e.getBoundingClientRect(), b=[q.x,q.y,q.width,q.height], x=q.x+q.width/2,y=q.y+q.height/2;
 return b.every((n,i)=>Number.isFinite(n)&&Math.abs(n-p.box[i])<=3)&&e.contains(document.elementFromPoint(x,y))&&
        (!p.focused||document.activeElement===e);
}"""


def selector(key):
    if not _key(key):
        return None
    if key.startswith("id:"):
        return "[id="+json.dumps(key[3:])+"]"
    return "body"+"".join(f" > :nth-child({int(i)+1})" for i in key[4:].split("/"))


def observe(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    try:
        r=page.evaluate(OBSERVE_JS)
        if not isinstance(r,dict) or r.get("kind")!=TAG or not _key(r.get("key")) or not _box(r.get("box")):
            return None
        if type(r.get("stamp")) not in (float,int) or not 0<r["stamp"]<1e15:
            return None
        c=r.get("control")
        if (not isinstance(c,dict) or not _key(c.get("key")) or not _box(c.get("box")) or
            c.get("ariaSort") not in ("none","ascending","descending") or type(c.get("column")) is not int):
            return None
        return r
    except (AttributeError,ValueError,TypeError):
        return None


def _facts(d):
    c=d["control"]
    return (d["key"],d["stamp"],c["key"],c["column"],c["ariaSort"],c["label"],d["directionHint"],
            tuple(h["text"] for h in d["headers"]),tuple(tuple(x["text"] for x in r["cells"]) for r in d["rows"]))


def same_reflow_slot(x,y):
    """A real native header may resize when its own sort indicator changes."""
    if not _box(x) or not _box(y) or min(x[2],y[2])<24:return False
    a,b=x,y
    l,r=a[0],a[0]+a[2]; u,v=b[0],b[0]+b[2]
    cap=min(32,max(3.,.075*min(a[2],b[2])))
    overlap=max(0.,min(r,v)-max(l,u))
    return (abs(a[1]-b[1])<=3 and abs(a[3]-b[3])<=3 and
            max(abs(l-u),abs(r-v))<=cap and overlap>=.90*max(a[2],b[2]))


def perform(page,row,direction,*,control):
    if not isinstance(row,dict) or type(control) is not bool or direction not in (
        "ascending","descending","sort:ascending","sort:descending"):
        raise Rejected("native_sort_invalid_probe")
    after_target=direction.rsplit(":",1)[-1]
    original=observe(page)
    if not original:
        raise Rejected("native_sort_missing_scope")
    c=original["control"]
    if (row.get("tableSortKey")!=original["key"] or row.get("sortButtonKey")!=c["key"] or
        row.get("id")!=c["key"] or row.get("i")!=66000 or
        row.get("tag")!=TAG or row.get("type")!=TAG or not _near(row.get("box"),c["box"])):
        raise Rejected("native_sort_candidate_changed")
    status=c["ariaSort"]
    wanted=original["directionHint"] or ("descending" if status=="ascending" else "ascending")
    if after_target!=wanted or status==wanted:
        raise Rejected("native_sort_direction_not_scoped")
    stamp,url=original["stamp"],page.url
    interaction=c.get("interaction","button")
    focus_required=interaction=="button" or c.get("focusable") is True
    payload=dict(url=url,stamp=stamp,column=c["column"],ariaSort=status,box=c["box"],focused=False,interaction=interaction)
    el=_element(page,c["key"])
    try:
        if not el.evaluate(_CHECK,payload):
            raise Rejected("native_sort_button_invalid")
        el.hover(timeout=1200)
        if focus_required:
            el.focus()
        checked=observe(page)
        if (not checked or page.url!=url or _facts(checked)!=_facts(original) or
            not _near(checked["control"]["box"],c["box"]) or not el.evaluate(_CHECK,dict(payload,focused=focus_required))):
            raise Rejected("native_sort_hover_or_focus_changed_scene")
        at=time.monotonic()
        if not control:
            el.click(timeout=1200)
        if page.url!=url or page.evaluate("() => performance.timeOrigin")!=stamp:
            raise Rejected("native_sort_left_original_focus_or_document")
        if interaction=="button":
            if not el.evaluate("(e)=>e.isConnected&&document.activeElement===e"):
                raise Rejected("native_sort_left_original_focus_or_document")
        elif not control:
            reopened=observe(page)
            if reopened is None:
                page.wait_for_timeout(120)
                reopened=observe(page)
            new=reopened.get("control",{}) if reopened else {}
            if (not reopened or reopened["key"]!=original["key"] or reopened["stamp"]!=stamp or
                any(new.get(k)!=c.get(k) for k in ("interaction","key","column")) or
                re.sub(r" (ascending|descending)$","",new.get("label",""),flags=re.I)!=
                re.sub(r" (ascending|descending)$","",c["label"],flags=re.I) or
                not _near(reopened.get("box"),original["box"]) or
                not same_reflow_slot(new.get("box"),c["box"]) or page.url!=url):
                raise Rejected("native_sort_header_identity_changed")
        return dict(key=original["key"],controlKey=c["key"],column=c["column"],probe=direction,
                    control=control,clicked=not control,sameDocument=True,stamp=stamp,at=at,
                    negativeMethod="hover-focus" if focus_required else "hover")
    finally:
        el.dispose()
