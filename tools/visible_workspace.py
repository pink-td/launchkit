"""Bounded viewport readiness without relying on document body layout size."""
from urllib.parse import urlsplit

READY_JS=r"""
() => {
 if(location.origin!=='https://preview.invalid'||!document.documentElement?.isConnected||
    !document.body?.isConnected||innerWidth<160||innerHeight<100)return false;
 const hidden='[hidden],[inert],[aria-hidden=true],template,pre,code,noscript,script,style,head';
 const items='button,input:not([type=hidden]),select,textarea,summary,a[href],canvas,svg,img,'+
             'h1,h2,h3,p,span,label,output,li,td,main,section,div,[role=heading]';
 const native='button,input:not([type=hidden]):not([type=password]):not([type=email]),select,textarea,summary,a[href]';
 const secret=/\b(?:password|passcode|secret|token|login|sign in|credential|payment|email|account)\b/i;
 function hit(e,b,wmin,hmin){
   if(!b||![b.x,b.y,b.right,b.bottom].every(Number.isFinite))return false;
   const x=Math.max(0,b.x),y=Math.max(0,b.y),w=Math.min(innerWidth,b.right)-x,h=Math.min(innerHeight,b.bottom)-y;
   if(w<wmin||h<hmin)return false;
   for(let n=e,depth=0;n;n=n.parentElement){
     if(++depth>32)return false;
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.18||
        s.contentVisibility==='hidden')return false;
   }
   return [.25,.5,.75].every(t=>{
      const z=document.elementFromPoint(x+w*t,y+h*.5);
      return !!z&&(z===e||e.contains(z));
   });
 }
 const candidates=document.querySelectorAll(items);
 for(let i=0;i<Math.min(candidates.length,600);i++){
   const e=candidates[i];
   if(e===document.body||e===document.documentElement||!e.isConnected||e.closest(hidden))continue;
   const name=String(e.getAttribute('aria-label')||e.getAttribute('title')||e.getAttribute('alt')||'').trim();
   if(secret.test(name))continue;
   if(e.matches(native)&&!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&
      hit(e,e.getBoundingClientRect(),18,13))return true;
   if(e.matches('svg,canvas,img')&&name&&hit(e,e.getBoundingClientRect(),40,30)&&
     (e.matches('svg')&&!!e.querySelector('path,rect,circle,ellipse,polygon,polyline,text,line,g')||
      e.matches('canvas')&&e.width>=40&&e.height>=30||
      e.matches('img')&&e.complete&&e.naturalWidth>=24))return true;
   let count=0;
   for(const n of e.childNodes){
     if(++count>20)break;
     if(n.nodeType!==3)continue;
     const text=String(n.nodeValue||'').trim().slice(0,240);
     if(!(/[\p{L}\p{N}]{2}/u.test(text))||secret.test(text)||/(?:\{\{|\{%|<%=)/.test(text))continue;
     const range=document.createRange();range.selectNode(n);
     if(hit(e,range.getBoundingClientRect(),14,9))return true;
   }
 }
 return false;
}
"""


def _preview(value):
    if not isinstance(value,str):return False
    try:
        u=urlsplit(value)
        return u.scheme=='https' and u.netloc=='preview.invalid'
    except ValueError:
        return False


def wait(page,timeout_ms=2500):
    if type(timeout_ms) is not int or not 100<=timeout_ms<=5000:return False
    from playwright.sync_api import Error
    try:
        if not _preview(page.url):return False
        handle=page.wait_for_function(READY_JS,timeout=timeout_ms)
        try:
            return handle.json_value() is True and _preview(page.url)
        finally:
            handle.dispose()
    except Error:
        return False
