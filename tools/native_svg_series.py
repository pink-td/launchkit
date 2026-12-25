"""Read and interact with a single explicitly named SVG series control."""

from __future__ import annotations

import re
import time

OP = "svg_series"
PROBE = "svg:add-series"
INDEX = 72000
TAG = "native-svg-series"
_URL = re.compile(r"https://preview\.invalid/(?!/)[^?#\x00-\x20]{0,500}")
_KEY = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:/(?:0|[1-9][0-9]{0,3})){0,14}")
_STAMP = re.compile(r"[0-9]{9,16}(?:\.[0-9]{1,6})?")


class Rejected(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


DOM_JS = r"""
async ({url,buttonKey,svgKey,ownerKey,handle=false,expectedStamp})=>{
 const d=document,body=d.body,root=d.documentElement;
 if(!body||!root||location.origin!=="https://preview.invalid"||location.href!==url)return null;
 const stamp=String(performance.timeOrigin);
 if(!/^[0-9]{9,16}(?:\.[0-9]{1,6})?$/.test(stamp)||expectedStamp&&expectedStamp!==stamp)return null;
 const blocked="form,nav,footer,aside,dialog,[role=menu],[role=menubar],[role=dialog],[role=status],[role=alert],a[href],iframe,embed,object,[aria-live]:not([aria-live=off])";
 const hidden="[hidden],[inert],[aria-hidden=true],template";
 const unsafe=/\b(?:delete|remove|import|export|share|upload|download|login|password|account|billing|private|file|reset|menu|settings)\b|https?:|[@<>\\]/i;
 const action=/^(?:(?:add|new|create)(?: (?:a|an))? (?:wave(?:form)?|signal|series|trace|track|channel)|添加信号|新增信号|新建信号|添加轨道|新增轨道|新建轨道|添加序列|新增序列|新建序列|添加系列|新增系列|新建系列)$/i;
 const short=/^(?:add|new|create|\+|＋|添加|新增|新建|\+\s*(?:sig\.?|tr\.?|trk\.?|ser\.?))$/i;
 const normalize=t=>String(t||"").trim().replace(/\s+/g," ");
 function path(e){
   const a=[];
   for(let n=e;n&&n!==body&&a.length<15;n=n.parentElement){
     if(!n.parentElement)return null;
     const i=Array.prototype.indexOf.call(n.parentElement.children,n);
     if(i<0||i>9999)return null;
     a.unshift(i);if(n.parentElement===body)return a.join("/");
   }
   return null;
 }
 function b(e,min=3){
   if(!e||e.ownerDocument!==d)return null;
   const q=e.getBoundingClientRect();
   if(![q.x,q.y,q.width,q.height,q.right,q.bottom].every(Number.isFinite)||q.width<min||q.height<min||
      q.x<-.25||q.y<-.25||q.right>root.clientWidth+.25||q.bottom>root.clientHeight+.25)return null;
   const v=[q.x,q.y,q.width,q.height];
   if(e.closest(hidden))return null;
   for(let z=e;z&&z!==root;z=z.parentElement){
      const s=getComputedStyle(z);
      if(s.display==="none"||s.visibility!=="visible"||Number(s.opacity)<.15)return null;
   }
   return v;
 }
 function safe(e){
   if(e.closest(blocked))return false;
   for(let n=e;n&&n!==body;n=n.parentElement){
     if(n.form||Array.from(n.attributes||[]).some(a=>/^on/i.test(a.name)||
       /^(?:href|target|action|form|formaction|formmethod|formtarget|command|commandfor|popovertarget|data-url|data-href)$/i.test(a.name)))return false;
   }
   return true;
 }
 function at(e,box){
   return e.contains(d.elementFromPoint(box[0]+box[2]/2,box[1]+box[3]/2));
 }
 function label(e){
   const values=[e.innerText,e.getAttribute("aria-label"),e.getAttribute("title")].map(normalize).filter(Boolean);
   const full=values.filter(x=>action.test(x));
   if(!full.length||values.some(x=>x.length>55||unsafe.test(x)||!action.test(x)&&!short.test(x)))return null;
   const wanted={"sig":"signal","tr":"trace","trk":"track","ser":"series"};
   const n=t=>{
     const atom=t.toLowerCase().replace(/^(?:add|new|create)(?: (?:a|an))? /,"").replace(/^(?:添加|新增|新建)/,"");
     return ({"信号":"signal","轨道":"track","序列":"series","系列":"series"})[atom]||atom;
   };
   if(full.some(t=>n(t)!==n(full[0]))||values.some(t=>/^\+\s*[a-z]/i.test(t)&&wanted[t.slice(1).trim().toLowerCase().replace(/\.$/,"")]!==n(full[0])))return null;
   return {label:full[0],semantic:n(full[0])};
 }
 const buttonList=d.querySelectorAll("button");
 if(buttonList.length>600)return null;
 const matches=[];
 for(const e of buttonList){
   if(e.disabled||e.getAttribute("aria-disabled")==="true"||e.hasAttribute("aria-haspopup")||e.hasAttribute("aria-expanded")||
      e.hasAttribute("aria-pressed")||e.getAttribute("role")&&e.getAttribute("role")!=="button"||!safe(e))continue;
   const box=b(e),shown=label(e);
   if(box&&shown&&at(e,box)&&path(e))matches.push({e,box,...shown});
 }
 if(!matches.length||matches.length>12)return null;
 // Bounded deterministic choice among explicitly different operations in the
 // same authored toolbar; no tie-breaking between equivalent controls.
 const toolbar=e=>e.closest("[role=toolbar]")||e.parentElement;
 if(matches.some(q=>toolbar(q.e)!==toolbar(matches[0].e)))return null;
 const order=["signal","series","track","trace","waveform","wave","channel"];
 const kind=order.find(k=>matches.some(q=>q.semantic===k));
 const selected=matches.filter(q=>q.semantic===kind);
 if(selected.length!==1)return null;
 const pick=selected[0],bk=path(pick.e);
 if(buttonKey&&buttonKey!==bk)return null;
 const ns="http://www.w3.org/2000/svg";
 const tag=(e,t)=>e.namespaceURI===ns&&e.localName===t;
 const svgs=d.querySelectorAll("svg");
 if(svgs.length>350)return null;
 function color(v){
   const c=/^rgb\(\s*([0-9]{1,3})[ ,]+([0-9]{1,3})[ ,]+([0-9]{1,3})\s*\)$/.exec(v);
   if(!c)return null;const a=c.slice(1).map(Number);return a.every(x=>x<=255)?a:null;
 }
 function inside(a,x,y,pad=1){return x>=a[0]-pad&&y>=a[1]-pad&&x<=a[0]+a[2]+pad&&y<=a[1]+a[3]+pad;}
 const round=n=>Math.round(n*1000)/1000;
 function stroke(x,chart){
   const rect=b(x,0),style=getComputedStyle(x),rgb=color(style.stroke);
   if(!rect||!rgb||style.visibility!=="visible"||Number(style.strokeOpacity)<.6||style.strokeDasharray!=="none"||
      typeof x.getTotalLength!=="function"||typeof x.getPointAtLength!=="function")return null;
   try{
     const len=x.getTotalLength(),m=x.getScreenCTM();
     const rawWidth=/^([0-9.]+)px$/.exec(style.strokeWidth);
     if(!m||!rawWidth||!Number.isFinite(len)||len<=0||len>50000)return null;
     const sx=Math.hypot(m.a,m.b),sy=Math.hypot(m.c,m.d);
     if(Math.abs(sx-sy)>.025*Math.max(sx,sy))return null;
     const width=Number(rawWidth[1])*(style.vectorEffect==="non-scaling-stroke"?1:sx);
     if(!Number.isFinite(width)||width<.75||width>12)return null;
     const points=[],geom=[];
     for(let i=0;i<9;i++){
       const p=x.getPointAtLength(len*i/8),a=m.a*p.x+m.c*p.y+m.e,c=m.b*p.x+m.d*p.y+m.f;
       if(!Number.isFinite(a)||!Number.isFinite(c)||!inside(chart,a,c))return null;
       points.push([round(a),round(c)]);geom.push([round(p.x),round(p.y)]);
     }
     const xs=points.map(z=>z[0]),ys=points.map(z=>z[1]);
     const plottedWidth=Math.max(...xs)-Math.min(...xs);
     const plottedHeight=Math.max(...ys)-Math.min(...ys);
     if(Math.max(plottedWidth,plottedHeight)<2||plottedHeight>50)return null;
     const y=(Math.min(...ys)+Math.max(...ys))/2;
     return {strokeBox:rect,strokeColor:rgb,strokeWidth:round(width),points,
           strokeGeometry:x.localName+":"+JSON.stringify(geom),y,plottedWidth};
   }catch(_){return null;}
 }
 function read(s,chart){
   let list=[];
   const gs=s.querySelectorAll("g");
   if(gs.length>375)return null;
   for(const g of gs){
     if(g.closest("defs,clipPath,mask,pattern,symbol,marker,filter"))continue;
     const labels=Array.from(g.children).filter(x=>tag(x,"text")&&b(x));
     if(labels.length!==1)continue;
     const l=labels[0],labelBox=b(l),nm=normalize(l.textContent);
     if(!nm||nm.length>40||unsafe.test(nm)||!/^[-\p{L}\p{N} _#:.+]+$/u.test(nm)||
       !inside(chart,labelBox[0],labelBox[1])||!inside(chart,labelBox[0]+labelBox[2],labelBox[1]+labelBox[3]))continue;
     const lm=labelBox[1]+labelBox[3]/2;
     const candidates=g.querySelectorAll("line,path,polyline");
     if(candidates.length>50)continue;
     const own=Array.from(candidates).filter(x=>!x.closest("defs,clipPath,mask,pattern,symbol,marker,filter"))
       .map(x=>stroke(x,chart)).filter(q=>q&&Math.abs(q.y-lm)<=Math.min(34,Math.max(18, labelBox[3]*1.6)));
     if(own.length>24)return null;
     if(!own.length||!path(g))continue;
     const stable=({y,plottedWidth,...mark})=>mark;
     const key=q=>JSON.stringify(stable(q));
     own.sort((a,b)=>b.plottedWidth-a.plottedWidth||(key(a)<key(b)?-1:key(a)>key(b)?1:0));
     if(own[0].plottedWidth<Math.min(38,chart[2]*.13))continue;
     if(new Set(own.map(key)).size!==own.length)return null;
     const siblingStrokes=own.slice(1).sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0).map(stable);
     list.push({key:path(g),labelBox,...stable(own[0]),siblingStrokes,nm,ym:lm});
   }
   if(list.length<2||list.length>35)return null;
   // Product rows must be siblings apart from one geometrically passive g wrapper.
   const parents=new Set(list.map(q=>q.key.split("/").slice(0,-1).join("/")));
   if(parents.size!==1)return null;
   if(list.some((x,i)=>i&&x.ym-list[i-1].ym<Math.max(12,.75*x.labelBox[3]))||
      new Set(list.map(x=>x.nm)).size!==list.length)return null;
   return list;
 }
 const charts=[];
 for(const s of svgs){
    if(!tag(s,"svg")||s.ownerSVGElement||!safe(s))continue;
    const box=b(s),sk=path(s),v=s.viewBox?.baseVal;
    if(!box||box[2]<290||box[3]<100||!sk)continue;
    let owner=pick.e.parentElement,i=0;
    while(owner&&owner!==body&&!owner.contains(s)&&++i<7)owner=owner.parentElement;
    if(!owner||owner===body||!owner.contains(s)||!safe(owner)||!b(owner)||!path(owner))continue;
    const list=read(s,box);
    if(!list)continue;
    const vb=v&&[v.x,v.y,v.width,v.height].every(Number.isFinite)&&v.width>0&&v.height>0?
      [v.x,v.y,v.width,v.height]:[0,0,box[2],box[3]];
    charts.push({ownerKey:path(owner),svgKey:sk,stamp,box,viewBox:vb,list});
 }
 if(charts.length!==1)return null;
 const {list,...q}=charts[0];
 if(svgKey&&svgKey!==q.svgKey||ownerKey&&ownerKey!==q.ownerKey)return null;
 if(handle)return pick.e;
 const series=[];
 for(const {nm,ym,...mark} of list){
   const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(nm));
   const labelHash=Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join("");
   series.push({...mark,labelHash});
 }
 if(location.href!==url||String(performance.timeOrigin)!==stamp)return null;
 return {chart:{...q,series},button:{buttonKey:bk,box:pick.box,label:pick.label}};
}
"""


def _match(regex, value):
    return isinstance(value, str) and bool(regex.fullmatch(value))


def _url(page):
    url = page.url
    if not _match(_URL, url):
        raise Rejected("svg_series_document_not_isolated")
    return url


def _identity(data):
    if not isinstance(data, dict):
        return None
    chart, button = data.get("chart"), data.get("button")
    if not isinstance(chart, dict) or not isinstance(button, dict):
        return None
    ids = {"buttonKey": button.get("buttonKey"), "svgKey": chart.get("svgKey"),
           "ownerKey": chart.get("ownerKey")}
    if not all(_match(_KEY, v) for v in ids.values()) or not _match(_STAMP, chart.get("stamp")):
        return None
    return ids


def observe(page):
    # Optional chart discovery must not reject another native workspace.
    # Actual series operations still require the exact original no-fragment URL.
    now = page.url
    if not _match(_URL,now):
        return []
    raw = page.evaluate(DOM_JS, {"url": now})
    return [raw["chart"]] if _identity(raw) and page.url == now else []


def candidate_rows(page):
    # Optional chart discovery must not reject another native workspace.
    # Actual series operations still require the exact original no-fragment URL.
    now = page.url
    if not _match(_URL,now):
        return []
    raw = page.evaluate(DOM_JS, {"url": now})
    keys = _identity(raw)
    if not keys or page.url != now:
        return []
    btn = raw["button"]
    return [dict(i=INDEX, tag=TAG, type=TAG, role="button", label=btn["label"],
                 box=btn["box"], id="svg-series:" + keys["svgKey"] + ":" + keys["buttonKey"], **keys)]


def perform(page, row, probe, control=False):
    if not isinstance(row, dict) or row.get("i") != INDEX or row.get("tag") != TAG or probe != PROBE or type(control) is not bool:
        raise Rejected("svg_series_action_not_approved")
    keys = {k: row.get(k) for k in ("buttonKey", "svgKey", "ownerKey")}
    if not all(_match(_KEY, k) for k in keys.values()):
        raise Rejected("svg_series_identity_invalid")
    now = _url(page)
    before = page.evaluate(DOM_JS, {"url": now, **keys})
    if _identity(before) != keys or before["button"]["label"] != row.get("label"):
        raise Rejected("svg_series_action_changed")
    h = page.evaluate_handle(DOM_JS, {"url": now, **keys, "handle": True,
                                     "expectedStamp": before["chart"]["stamp"]})
    try:
        el = h.as_element()
        if el is None or page.url != now:
            raise Rejected("svg_series_action_changed")
        at = time.monotonic()
        try:
            if control:
                el.hover(timeout=1200)
            else:
                el.click(timeout=1200)
        except Exception:
            raise Rejected("svg_series_native_action_failed") from None
    finally:
        h.dispose()
    after = page.evaluate(DOM_JS, {"url": now, **keys})
    if (_identity(after) != keys or after["chart"]["stamp"] != before["chart"]["stamp"]
            or page.url != now):
        raise Rejected("svg_series_document_or_surface_changed")
    return {"at":at, "control":control, "chart":after["chart"]}
