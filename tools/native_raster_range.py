"""A deterministic native-only grayscale or brightness slider transition in a local preview."""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
import json
import math
import re
import time

from tools.numeric_panel_transport import Rejected, _locator

KIND = "native-grayscale-range"
TAG = "native-raster-range"
OP = "raster_grayscale_end"
INDEX = 70000
INDEX_BRIGHTNESS = 70001
KIND_BRIGHTNESS = "native-brightness-range"
_MODES = {"grayscale": (KIND, INDEX, 100, 0, 100, "End", "Grayscale"),
          "brightness": (KIND_BRIGHTNESS, INDEX_BRIGHTNESS, 200, 100, 80, "PageDown", "Brightness")}
URL = re.compile(r"https://preview\.invalid/(?!/)[^?#]{0,500}")
KEY = re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,8})")
NUM = re.compile(r"(?:[0-9]{1,3})(?:\.[0-9]{1,4})?")

OBSERVE_JS = r"""
(mode="grayscale")=>{
 if(!["grayscale","brightness"].includes(mode))return null;
 const brightness=mode==="brightness";
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1||
    Math.abs(scrollX)>.35||Math.abs(scrollY)>.35||!document.body)return null;
 const hidden='form,nav,dialog,[role=dialog],a[href],template,pre,code,[hidden],[inert],[aria-hidden=true],[aria-disabled=true]';
 const bad=['form','formaction','formtarget','formmethod','formenctype','formenctype','formnovalidate','href','target','commandfor','popovertarget','download'];
 const risk=/\b(?:password|passcode|security|otp|pin|credit|billing|checkout|bank account|credential|secret|token|unlock|login|sign[ -]?in|submit)\b/i;
 const text=e=>String(e||'').trim().replace(/\s+/g,' ');
 const namedBrightness=/^brightness(?:(?:[ ]*:[ ]*|[ ]+)(\d{1,3})[ ]*%)?$/i;
 const named=/^(gray(?:scale|[ -]scale)|grey(?:scale|[ -]scale)|black(?: and | & |[- ])white)(?:(?:[ ]*:[ ]*|[ ]+)(\d{1,3})(?:[ ]*%)?)?$/i;
 function identity(el){
  if(!el||el===document.body)return null;
  if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(el.id||'')){
    const nodes=document.querySelectorAll('[id="'+CSS.escape(el.id)+'"]');
    return nodes.length===1&&nodes[0]===el?'id:'+el.id:null;
  }
  const p=[];
  for(let n=el;n&&n!==document.body&&n.parentElement&&p.length<9;n=n.parentElement){
   const i=[...n.parentElement.children].indexOf(n);
   if(i<0||i>999)return null;
   p.unshift(i);if(n.parentElement===document.body)return 'dom:'+p.join('/');
  }
  return null;
 }
 function geometry(el,hit){
  if(!el||el.closest(hidden))return null;
  const b=el.getBoundingClientRect();
  if(!(b.x>=0&&b.y>=0&&b.right<=1600&&b.bottom<=1000&&b.width>=5&&b.height>=(hit&&brightness&&el instanceof HTMLInputElement?3:7)))return null;
  for(let n=el;n&&n!==document.documentElement;n=n.parentElement){
   const css=getComputedStyle(n);
   if(css.display==='none'||css.visibility!=='visible'||Number(css.opacity)<.8||
      css.filter!=='none'||css.transform!=='none'||css.contentVisibility==='hidden')return null;
   if(n!==el&&/(hidden|clip|auto|scroll)/.test(css.overflowX+' '+css.overflowY)){
    const p=n.getBoundingClientRect(),x=p.x+n.clientLeft,y=p.y+n.clientTop;
    if(b.x<x-.15||b.y<y-.15||b.right>x+n.clientWidth+.15||b.bottom>y+n.clientHeight+.15)return null;
   }
  }
  if(hit&&![.15,.50,.85].every(f=>{
    const h=document.elementFromPoint(b.x+b.width*f,b.y+b.height*.5);
    return h===el;
  }))return null;
  return [b.x,b.y,b.width,b.height];
 }
 function namedValue(label,current,needValue){
  const m=(brightness?namedBrightness:named).exec(text(label));
  return !!m&&(!needValue||m[2]!==undefined)&&(m[2]===undefined||Number(m[2])===current);
 }
 function pseudoPercent(e,current){
  if(!brightness||e.childElementCount||!geometry(e,true)||!/^brightness:?$/i.test(text(e.innerText)))return false;
  const css=getComputedStyle(e,'::after');
  const printed=/^"([0-9]{1,3})[ ]*%"$/.exec(css.content);
  return !!printed&&Number(printed[1])===current&&
       (css.position==='static'||css.position==='relative'&&[css.top,css.bottom,css.left,css.right].every(x=>x==='auto'||x==='0px'))&&
       css.display!=='none'&&css.visibility==='visible'&&Number(css.opacity)>=.8&&
       css.transform==='none'&&(css.clipPath==='none'||!css.clipPath)&&parseFloat(css.fontSize)>=8;
 }
 function hasPercent(e,current){
  if(!e.childElementCount)
    return !!geometry(e,true)&&((/%$/.test(text(e.innerText))&&namedValue(e.innerText,current,true))||pseudoPercent(e,current));
  const children=[...e.children].filter(n=>!n.childElementCount&&n.tagName==='SPAN'&&
      /^\d{1,3}[ ]*%$/.test(text(n.innerText))&&Number.parseInt(text(n.innerText),10)===current&&geometry(n,true));
  return children.length===1;
 }
 function bind(e,k,current){
  const owners=[];
  const aria=e.getAttribute('aria-label');
  if(aria!==null) {
   if(!namedValue(aria,current,false))return null;
   owners.push({key:k,by:'aria-label',livePercent:false});
  }
  if(e.hasAttribute('aria-labelledby')){
   const ids=text(e.getAttribute('aria-labelledby')).split(' ');
   if(ids.length!==1||!ids[0])return null;
   const el=document.getElementById(ids[0]),key=identity(el);
   if(!el||!geometry(el,false)||!key||!namedValue(el.innerText,current,false))return null;
   owners.push({key,by:'aria-labelledby',livePercent:hasPercent(el,current)});
  }
  for(const label of e.labels||[]){
   const key=identity(label);
   if(!key||label.control!==e||!geometry(label,false)||!namedValue(label.innerText,current,false))return null;
   owners.push({key,by:'native-label',livePercent:hasPercent(label,current)});
  }
  if(owners.length){
   if(new Set(owners.filter(x=>x.by!=='aria-label').map(x=>x.key)).size>1)return null;
   return owners.find(x=>x.by==='native-label')||owners[0];
  }
  const parent=e.parentElement;
  if(!parent||parent===document.body||parent.querySelectorAll('input,select,textarea,button,[role=slider]').length!==1)return null;
  const labels=[...parent.children].filter(n=>{
      if(n===e||!['LABEL','SPAN','DIV','P'].includes(n.tagName)||
         n.closest('a[href],button,[contenteditable]')||
         (n instanceof HTMLLabelElement&&n.control)||!geometry(n,false)||!identity(n))return false;
      if(!n.childElementCount)return namedValue(n.innerText,current,true)||
        (brightness&&['LABEL','P'].includes(n.tagName)&&pseudoPercent(n,current));
      if(!['LABEL','P'].includes(n.tagName)||n.childElementCount!==1)return false;
      const span=n.firstElementChild;
      if(!span||span.tagName!=='SPAN'||span.childElementCount||!geometry(span,false)||
         span.hasAttribute('role')||span.hasAttribute('tabindex')||span.hasAttribute('contenteditable'))return false;
      const v=/^(\d{1,3})[ ]*%$/.exec(text(span.innerText));
      const own=[...n.childNodes].filter(c=>c.nodeType===3).map(c=>c.nodeValue).join(' ').trim();
      const label=(brightness?namedBrightness:named).exec(text(own.replace(/[:]\s*$/,'')));
      return !!v&&Number(v[1])===current&&!!label&&label[2]===undefined;
  });
  if(labels.length!==1)return null;
  return {key:identity(labels[0]),by:'visible-sibling-number',livePercent:hasPercent(labels[0],current)};
 }
 function plainBrightness(e) {
   if(!brightness||window!==top||e.labels.length||e.hasAttribute('aria-label')||
      e.hasAttribute('aria-labelledby')||e.hasAttribute('aria-describedby')||
      e.hasAttribute('title')||e.hasAttribute('aria-valuetext')||e.hasAttribute('role'))return null;
   const p=e.parentElement;
   if(!p||!['DIV','SECTION','FIELDSET'].includes(p.tagName)||p.children.length!==2||
      p.children[1]!==e||p.hasAttribute('aria-label')||p.hasAttribute('aria-labelledby')||
      p.hasAttribute('title')||[...p.childNodes].some(n=>n.nodeType===3&&text(n.nodeValue)))return null;
   const l=p.children[0],k=identity(l);
   if(!['P','LABEL'].includes(l.tagName)||!k||l.childElementCount||
      l instanceof HTMLLabelElement&&(l.control||l.hasAttribute('for'))||
      l.hasAttribute('aria-label')||l.hasAttribute('aria-labelledby')||l.hasAttribute('title')||
      l.hasAttribute('role')||l.hasAttribute('tabindex')||!geometry(l,true)||
      !/^brightness:?$/i.test(text(l.innerText))||text(l.innerText)!==text(l.textContent))return null;
   if(['::before','::after'].some(s=>!['none','normal','""'].includes(getComputedStyle(l,s).content)))return null;
   return {key:k,by:'visible-sibling-plain-brightness',livePercent:false};
 }
 function competingBrightness(e){
   const p=e.parentElement;
   return (e.labels&&[...e.labels].some(l=>/^brightness\b/i.test(text(l.innerText)))||
      [e.getAttribute('aria-label'),e.title].some(s=>/^brightness\b/i.test(text(s)))||
      (e.hasAttribute('aria-labelledby')&&text(e.getAttribute('aria-labelledby')).split(' ').some(id=>{
        const n=document.getElementById(id);return n&&/^brightness\b/i.test(text(n.innerText));}))||
      (p&&[...p.children].some(n=>n!==e&&['P','LABEL','SPAN'].includes(n.tagName)&&
        /^brightness\b/i.test(text(n.innerText))&&geometry(n,false))));
 }
 const entries=[...document.querySelectorAll('input[type=range]')];
 if(entries.length>32||
    document.querySelector('input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]'))return null;
 const candidates=[];
 for(const e of entries){
  const box=geometry(e,true),key=identity(e);
  if(!box||!key||box[2]<(brightness?80:24)||box[3]<(brightness?3:8)||e.form||e.readOnly||e.matches(':disabled')||!
      e.validity.valid||bad.some(n=>e.hasAttribute(n))||risk.test([e.id,e.name,e.title].join(' ')))continue;
  const min=e.getAttribute('min'),max=e.getAttribute('max'),step=e.getAttribute('step')??'1';
  const high=brightness?200:100;
  const allowedMax=brightness?/^200(?:\.0+)?$/:/^100(?:\.0+)?$/;
  if(!/^(?:0)(?:\.0+)?$/.test(min||'')||!allowedMax.test(max||'')||
     (brightness?(step!=='1'):!/^[0-9]{1,3}(?:\.[0-9]{1,4})?$/.test(step)))continue;
  const value=e.valueAsNumber;
  if(!Number.isFinite(value)||value<0||value>high)continue;
  const old=bind(e,key,value);
  const b=old||plainBrightness(e);
  if(b?.by==='visible-sibling-plain-brightness'&&
     entries.some(other=>other!==e&&geometry(other,true)&&competingBrightness(other)))continue;
  if(b&&(!brightness||box[3]>=8||b.livePercent||b.by==='visible-sibling-plain-brightness'))candidates.push({key,box,kind:brightness?'native-brightness-range':'native-grayscale-range',
                        mode,stamp:performance.timeOrigin,labelKey:b.key,labelBoundBy:b.by,visibleLivePercent:b.livePercent,min:0,max:high,step,value});
 }
 return candidates.length===1?candidates[0]:null;
}
"""
_CHECK = r"""(e,p)=>{
 if(!(e instanceof HTMLInputElement)||e.type!=='range'||!e.isConnected||e.form||e.readOnly||
    e.matches(':disabled')||!e.validity.valid||location.href!==p.url||performance.timeOrigin!==p.stamp||
    e.closest('form,nav,dialog,[role=dialog],a[href],[hidden],[inert],[aria-hidden=true],[aria-disabled=true]')||
    ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','commandfor','popovertarget','download'].some(k=>e.hasAttribute(k)))return false;
 const b=e.getBoundingClientRect();
 const hits=[.15,.50,.85].every(f=>document.elementFromPoint(b.x+b.width*f,b.y+b.height/2)===e);
 return hits&&b.x>=0&&b.y>=0&&b.right<=1600&&b.bottom<=1000&&
        b.width>=(p.max===200?80:24)&&b.height>=(p.max===200?3:8)&&e.valueAsNumber===p.value&&Number(e.min)===0&&Number(e.max)===p.max&&
        (e.getAttribute('step')??'1')===p.step&&
        [b.x,b.y,b.width,b.height].every((n,i)=>Math.abs(n-p.box[i])<=2);
}"""


def _box(v,mode="grayscale"):
    if not isinstance(v,(list,tuple)) or len(v)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):
        return False
    x,y,w,h=v
    return 0<=x<=1600-w and 0<=y<=1000-h and w>=(80 if mode=="brightness" else 24) and h>=(3 if mode=="brightness" else 8)


def _identity(r):
    return (r["kind"],r["key"],r["labelKey"],r["labelBoundBy"],r["min"],r["max"],r["step"])


def _fact(r,mode="grayscale"):
    if not isinstance(mode,str) or mode not in _MODES:
        return None
    kind,_,high,*_=_MODES[mode]
    if not isinstance(r,dict) or r.get("kind")!=kind or r.get("mode","grayscale")!=mode:
        return None
    if not all(isinstance(r.get(k),str) and KEY.fullmatch(r[k]) for k in ("key","labelKey")):
        return None
    role=r.get("labelBoundBy")
    if role not in ("aria-label","aria-labelledby","native-label","visible-sibling-number","visible-sibling-plain-brightness") or (
       (r["key"]==r["labelKey"]) is not (role=="aria-label")):
        return None
    if role=="visible-sibling-plain-brightness" and (mode!="brightness" or r.get("visibleLivePercent") is not False):
        return None
    epoch,value,step=r.get("stamp"),r.get("value"),r.get("step")
    if (not _box(r.get("box"),mode) or
        (mode=="brightness" and r["box"][3]<8 and
         role!="visible-sibling-plain-brightness" and (r.get("visibleLivePercent") is not True or role=="aria-label")) or type(epoch) not in (int,float) or not math.isfinite(epoch) or epoch<=0 or
        type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=high or
        type(r.get("min")) is not int or type(r.get("max")) is not int or (r["min"],r["max"])!=(0,high) or
        not isinstance(step,str) or not NUM.fullmatch(step) or (mode=="brightness" and step!="1")):
        return None
    s=Fraction(step)
    if not 0<s<=high or high%s!=0 or Fraction(str(value))%s!=0:
        return None
    identity=sha256(json.dumps(_identity(r),separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()
    fingerprint=sha256((identity+":"+str(Fraction(str(value)))).encode("ascii")).hexdigest()
    # No repository-authored labels or commands enter the receipt.
    return {k:r[k] for k in ("kind","key","stamp","box","value","step","min","max","labelKey","labelBoundBy")} | {
        "identityFingerprint":identity,"fingerprint":fingerprint,"mode":mode,"visibleLivePercent":r.get("visibleLivePercent") is True}


def observe(page,mode="grayscale"):
    if not isinstance(mode,str) or mode not in _MODES or not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    return _fact(page.evaluate(OBSERVE_JS,mode),mode)


def candidate_rows(page,mode="grayscale"):
    r=observe(page,mode)
    if not r:
        return []
    _,index,_,baseline,_,_,label=_MODES[mode]
    if r["value"]!=baseline:
        return []
    return [dict(i=index,id=r["key"],rasterRangeKey=r["key"],tag=TAG,type="range",
                 label=label,box=r["box"],form=False,rasterRangeMode=mode,
                 rasterRangeIdentity=r["identityFingerprint"])]


def _near(a,b,mode="grayscale"):
    return _box(a,mode) and _box(b,mode) and all(abs(x-y)<=2 for x,y in zip(a,b))


def perform(page,row,*,control=False,mode="grayscale"):
    if (not isinstance(row,dict) or type(control) is not bool or
        not isinstance(mode,str) or mode not in _MODES):
        raise Rejected("grayscale_bad_transport_request")
    url=page.url
    _,index,high,baseline,endpoint,press,_=_MODES[mode]
    start=observe(page,mode)
    if (not start or start["value"]!=baseline or row.get("i")!=index or row.get("tag")!=TAG or
        row.get("rasterRangeMode","grayscale")!=mode or
        row.get("type")!="range" or row.get("rasterRangeKey")!=start["key"] or row.get("id")!=start["key"] or
        row.get("rasterRangeIdentity")!=start["identityFingerprint"] or not _near(row.get("box"),start["box"],mode)):
        raise Rejected("grayscale_range_not_bound_at_zero")
    el=_locator(page,start["key"])
    if not el.evaluate(_CHECK,dict(url=url,stamp=start["stamp"],box=start["box"],step=start["step"],value=baseline,max=high)):
        raise Rejected("grayscale_real_range_identity_changed")
    at=time.monotonic()
    if control:
        el.hover(timeout=1450)
    else:
        el.press(press,timeout=1500)
    page.wait_for_timeout(160)
    end=observe(page,mode)
    expected=baseline if control else endpoint
    if (page.url!=url or not end or end["stamp"]!=start["stamp"] or not _near(end["box"],start["box"],mode) or
        end["identityFingerprint"]!=start["identityFingerprint"] or end["value"]!=expected):
        raise Rejected("grayscale_native_endpoint_not_observed")
    return dict(key=start["key"],stamp=start["stamp"],box=start["box"],control=control,applied=not control,
                before=baseline,after=expected,at=at,mode=mode,kind=start["kind"],identityFingerprint=start["identityFingerprint"],
                beforeFingerprint=start["fingerprint"],afterFingerprint=end["fingerprint"],
                labelKey=start["labelKey"],labelBoundBy=start["labelBoundBy"])
