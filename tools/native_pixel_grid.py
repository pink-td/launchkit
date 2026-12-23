"""Bounded native pixel drawing transport; no app canvas writes via JavaScript."""
from __future__ import annotations
import math
import re
import weakref
from urllib.parse import urlsplit

OP='pixel_grid'
TAG='native-pixel-grid'
INDEX=56000
PROBES=('grid:outline','grid:accent')
_PREPARED=weakref.WeakKeyDictionary()
_PALETTE=weakref.WeakKeyDictionary()
_KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,8})\Z')
SOURCE=r"""
(request)=>{
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000)return null;
 const blocked='form,nav,dialog,[role=dialog],iframe,[inert],[aria-hidden=true],[hidden],a[href]';
 const risk=/\b(?:sign[\s-]?(?:in|up)|login|account|password|checkout|billing|upload|delete|publish|token|private)\b/i;
 const clean=x=>String(x??'').trim().replace(/\s+/g,' ');
 const buttons=Array.from(document.querySelectorAll('button'));
 if(buttons.length>100||risk.test(clean(document.title)))return null;
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(e.id||'')&&
      document.querySelectorAll('#'+CSS.escape(e.id)).length===1)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&p.length<9;n=n.parentElement){
     if(!n.parentElement||n.parentElement.children.length>300)return null;
     p.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function box(e,skipHit=false){
   if(e.closest(blocked))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.65||s.transform!=='none')return null;
   }
   const r=e.getBoundingClientRect();
   if(![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<0||r.y<0||r.width<12||r.height<12||
      r.right>innerWidth||r.bottom>innerHeight)return null;
   const t=skipHit?e:document.elementFromPoint(r.x+r.width*.5,r.y+r.height*.5);
   return t&&(t===e||e.contains(t))?[r.x,r.y,r.width,r.height]:null;
 }
 function labelled(e){
   const aria=clean(e.getAttribute('aria-label'));
   if(aria)return aria;
   const refs=clean(e.getAttribute('aria-labelledby'));
   if(refs){
     const ids=refs.split(' '), nodes=ids.map(id=>document.getElementById(id));
     if(ids.length>2||nodes.some(n=>!n||!box(n,true)||document.querySelectorAll('#'+CSS.escape(n.id)).length!==1))return '';
     return clean(nodes.map(n=>n.innerText).join(' '));
   }
   const native=clean(Array.from(e.labels||[]).filter(x=>x.control===e&&box(x,true)).map(x=>x.innerText).join(' '));
   if(native)return native;
   let anchor=e, wrapped=false;
   const p=e.parentElement;
   if(e.type==='color'&&p?.tagName==='DIV'&&!p.matches('[tabindex],[role],[contenteditable]')
      && p.children.length<=2&&Array.from(p.children).every(c=>c===e||c.tagName==='DIV'&&
        !c.matches('[tabindex],[role],[contenteditable]')&&!c.children.length&&!clean(c.innerText))){
     if(!e.previousElementSibling?.matches('.label,.field-label,.control-label,.setting-label')){
       anchor=p;wrapped=true;
     }
   }
   const n=anchor.previousElementSibling;
   if(!n||n.parentElement!==anchor.parentElement||n.tagName!=='DIV'||
      !n.matches('.label,.field-label,.control-label,.setting-label')||
      n.querySelector('a,button,input,select,textarea,[tabindex],[role=button],[contenteditable]')||
      n.matches('[tabindex],[role=button],[contenteditable]'))return '';
   const t=clean(n.innerText), l=box(n,true), r=box(e);
   if(wrapped&&!/^custom color$/i.test(t))return '';
   if(!l||!r||!/^(?:(?:canvas|grid)(?: (?:size|dimensions))?|zoom|magnification|color|custom color|brush color)$/i.test(t))return '';
   const xo=Math.min(l[0]+l[2],r[0]+r[2])-Math.max(l[0],r[0]);
   const yo=Math.min(l[1]+l[3],r[1]+r[3])-Math.max(l[1],r[1]);
   const aboveGap=r[1]-l[1]-l[3], besideGap=r[0]-l[0]-l[2];
   return (aboveGap>=-1&&aboveGap<=32&&xo>=Math.min(12,l[2],r[2])||
           besideGap>=-1&&besideGap<=40&&yo>=Math.min(9,l[3],r[3]))?t:'';
 }
 if(Array.from(document.querySelectorAll('input[type=password],input[type=email]')).some(e=>box(e)))return null;
 const pens=buttons.filter(e=>!e.form&&!e.matches(':disabled')&&!e.hasAttribute('formaction')&&box(e)&&
     [e.getAttribute('aria-label'),e.getAttribute('title'),e.innerText].some(v=>/^(?:pencil|pen)(?: \([A-Za-z]\))?$/i.test(clean(v)))&&
     !risk.test([e.id,e.getAttribute('aria-label'),e.getAttribute('title'),e.innerText].map(clean).join(' ')));
 if(pens.length!==1)return null;
 const pen=pens[0],pid=key(pen);
 if(!pid)return null;
 const all=Array.from(document.querySelectorAll('canvas'));
 if(!all.length||all.length>12)return null;
 const visible=all.filter(e=>box(e,true));
 const hitLayers=visible.filter(e=>getComputedStyle(e).pointerEvents!=='none'&&box(e));
 if(hitLayers.length!==1)return null;
 const input=hitLayers[0], inputKey=key(input), inputBox=box(input);
 const competing=visible.filter(e=>e!==input&&getComputedStyle(e).pointerEvents!=='none');
 let cv=input, overlay=null;
 const overlayToken=/^(?:preview|(?:canvas[-_])?preview[-_](?:canvas|layer)|cursor[-_]layer|interaction[-_]layer)$/i;
 const tokens=e=>[e.id,e.getAttribute('role'),...Array.from(e.classList)];
 if(competing.length){
   if(visible.length!==2||competing.length!==1||!tokens(input).some(v=>overlayToken.test(v||''))||
      getComputedStyle(input).position!=='absolute')return null;
   cv=competing[0];overlay=input;
   const art=box(cv,true);
   if(!art||cv.parentElement!==input.parentElement||cv.width!==input.width||cv.height!==input.height||
      tokens(cv).some(v=>overlayToken.test(v||''))||art.some((v,i)=>Math.abs(v-inputBox[i])>1))return null;
 }
 const id=key(cv);
 if(!id||!inputKey)return null;
 const s=getComputedStyle(cv),border=['borderTopWidth','borderRightWidth','borderBottomWidth','borderLeftWidth','paddingTop','paddingRight','paddingBottom','paddingLeft'];
 const si=getComputedStyle(input);
 if(border.some(k=>parseFloat(s[k])!==0||parseFloat(si[k])!==0)||s.objectFit!=='fill'||si.objectFit!=='fill')return null;
 const cb=box(cv,true),d=/^([1-3]\d)\s*[×x]\s*([1-3]\d)$/i;
 function dimensions(v){
   const m=d.exec(clean(v));if(!m)return null;
   const w=Number(m[1]),h=Number(m[2]);return w>=12&&w<=32&&h>=12&&h<=32?[w,h]:null;
 }
 const sizes=[];
 const selects=Array.from(document.querySelectorAll('select')).filter(e=>!e.form&&box(e)&&!e.matches(':disabled'));
 for(const e of selects){
   if(!/^(?:(?:canvas|grid) (?:size|dimensions)|(?:canvas|grid))$/i.test(labelled(e)))continue;
   const opt=e.selectedOptions;
   if(opt.length!==1||!dimensions(opt[0].textContent))return null;
   sizes.push(dimensions(opt[0].textContent));
 }
 for(const e of Array.from(document.querySelectorAll('label,output,[role=status]')).slice(0,100)){
   if(!box(e)||e.control?.tagName==='SELECT')continue;
   const m=/^(?:canvas|grid) (?:size|dimensions)\s*:\s*(.+)$/i.exec(clean(e.innerText));
   if(m){const v=dimensions(m[1]);if(!v)return null;sizes.push(v);}
 }
 if(cv.width>=12&&cv.width<=32&&cv.height>=12&&cv.height<=32)sizes.push([cv.width,cv.height]);
 if(!sizes.length||sizes.some(x=>x.join(',')!==sizes[0].join(',')))return null;
 const [w,h]=sizes[0], px=cb[2]/w, py=cb[3]/h;
 if(px<3||py<3||px>32||py>32||Math.abs(px-py)>.25||
    cv.width<w||cv.height<h||cv.width>1200||cv.height>1200||
    cv.width%w!==0||cv.height%h!==0||cv.width/w!==cv.height/h)return null;
 let zoom=null;
 const magnifications=selects.filter(e=>/^(?:zoom|magnification)$/i.test(labelled(e))&&
    !e.hasAttribute('form')&&e.selectedOptions.length===1);
 if(magnifications.length===1){
   const z=magnifications[0],zid=key(z),entry=/^(\d{1,2})\s*[×x]$/i;
   const selected=entry.exec(clean(z.selectedOptions[0].textContent));
   const options=Array.from(z.options).slice(0,20).flatMap((o,i)=>{
      const m=entry.exec(clean(o.textContent)),v=Number(m?.[1]);
      return m&&!o.disabled&&!o.parentElement.matches('optgroup[disabled]')&&v>=8&&v<=16?
       [{index:i,factor:v}]:[];
   });
   if(zid&&selected&&Math.abs(Number(selected[1])-px)<.25&&options.length)
      zoom={id:zid,index:z.selectedIndex,factor:Number(selected[1]),options};
 }
 const colors=Array.from(document.querySelectorAll('input[type=color]')).filter(e=>
    !e.form&&!e.hasAttribute('form')&&!e.matches(':disabled')&&!e.readOnly&&box(e)&&
    !risk.test([e.id,e.getAttribute('name'),e.getAttribute('title'),labelled(e)].map(clean).join(' '))&&
    (/^(?:color|custom color|brush color)$/i.test(labelled(e))||/^custom color$/i.test(clean(e.getAttribute('title')))));
 const color=colors.length===1&&key(colors[0])?{id:key(colors[0]),box:box(colors[0])}:null;
 let rgba='';
 try{
   // Do not call getContext on the application's canvas: this private plane is readback only.
   if(overlay&&!request?.transient){
     const layer=document.createElement('canvas');layer.width=overlay.width;layer.height=overlay.height;
     const l=layer.getContext('2d',{willReadFrequently:true});l.drawImage(overlay,0,0);
     const raw=l.getImageData(0,0,layer.width,layer.height).data;
     for(let i=3;i<raw.length;i+=4)if(raw[i]!==0)return null;
   }
   const detached=document.createElement('canvas');detached.width=w;detached.height=h;
   const c=detached.getContext('2d',{willReadFrequently:true});c.imageSmoothingEnabled=false;
   c.drawImage(cv,0,0,w,h);
   const bytes=c.getImageData(0,0,w,h).data;
   rgba=Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('');
 }catch(_){return null;}
 return {kind:'native-pixel-grid',key:id,inputKey,inputBox,size:[w,h],box:cb,stamp:performance.timeOrigin,rgba,
         pencil:{id:pid,box:box(pen),active:pen.getAttribute('aria-pressed')==='true'||pen.classList.contains('active')},
         zoom,color};
}
"""
HIT=r"""
(arg)=>{
 if(location.origin!=='https://preview.invalid'||performance.timeOrigin!==arg.stamp)return false;
 let e=document.elementFromPoint(arg.x,arg.y);
 if(!e||e.tagName!=='CANVAS')return false;
 if(arg.key.startsWith('id:'))return e.id===arg.key.slice(3)&&
     document.querySelectorAll('#'+CSS.escape(e.id)).length===1;
 for(const i of arg.key.slice(4).split('/').reverse()){
   if(!e.parentElement||e.parentElement.children[Number(i)]!==e)return false;
   e=e.parentElement;
 }
 return e===document.body;
}
"""


class PixelGridRejected(ValueError):
    pass


def _url(page):
    u=page.url
    try:
        p=urlsplit(u)
        return u if p.scheme=='https' and p.netloc=='preview.invalid' and p.path.startswith('/') else None
    except (TypeError,ValueError):
        return None


def _id(value):
    return isinstance(value,str) and bool(_KEY.fullmatch(value))


def _bounds(b):
    return (isinstance(b,list) and len(b)==4 and all(type(x) in (int,float) and math.isfinite(x) for x in b)
            and min(b[:2])>=0 and min(b[2:])>=12 and b[0]+b[2]<=1600 and b[1]+b[3]<=1000)


def cells(size,probe):
    if (not isinstance(size,(list,tuple)) or len(size)!=2
            or not all(type(d) is int and 12<=d<=32 for d in size) or probe not in PROBES):
        return ()
    w,h=size
    x,y=(w-1)//2,(h-1)//2
    if probe=='grid:accent':
        return ((x,y),(x+1,y),(x,y+1))
    r=2 if min(size)<16 else 3
    # Closed symmetric discrete diamond, clockwise from its upper vertex.
    return tuple([(x+k,y-r+k) for k in range(r)]+[(x+r-k,y+k) for k in range(r)]
                 +[(x-k,y+r-k) for k in range(r)]+[(x-r+k,y-k) for k in range(r)])


def blank_grid(size,rgba):
    if (not cells(size,'grid:outline') or not isinstance(rgba,str)
            or len(rgba)!=8*math.prod(size) or not re.fullmatch(r'[0-9a-f]+',rgba)):
        return False
    w,h=size
    values=tuple(rgba[i:i+8] for i in range(0,len(rgba),8))
    tones=set(values)
    if len(tones)==1:return True
    if len(tones)!=2:return False
    even,odd=values[:2]
    if even==odd:return False
    colors=[bytes.fromhex(v) for v in (even,odd)]
    if any(c[3]!=255 or max(c[:3])-min(c[:3])>3 for c in colors):return False
    if not 24<=abs(sum(colors[0][:3])-sum(colors[1][:3]))<=330:return False
    return all(values[y*w+x]==(odd if (x+y)%2 else even) for y in range(h) for x in range(w))


def _observe(page,*,transient=False):
    u=_url(page)
    if not u:return None
    r=page.evaluate(SOURCE,{'transient':transient})
    if (not isinstance(r,dict) or r.get('kind')!=TAG or _url(page)!=u or not _id(r.get('key'))
            or not _id(r.get('inputKey')) or not _bounds(r.get('inputBox'))
            or not cells(r.get('size'),'grid:outline') or not _bounds(r.get('box'))
            or any(abs(x-y)>1 for x,y in zip(r['box'],r['inputBox']))
            or type(r.get('stamp')) not in (int,float) or not math.isfinite(r['stamp'])
            or not isinstance(r.get('rgba'),str) or len(r['rgba'])!=8*math.prod(r['size'])
            or not re.fullmatch(r'[0-9a-f]+',r['rgba'])):
        return None
    p=r.get('pencil')
    return r if isinstance(p,dict) and _id(p.get('id')) and _bounds(p.get('box')) and type(p.get('active')) is bool else None


def observe(page):
    return _observe(page)


def _row(r):
    return dict(i=INDEX,tag=TAG,type=TAG,id=r['key'],label='Pencil pixel grid',hint='',box=r['box'],
                pixelGridKey=r['key'],pixelGridInputKey=r['inputKey'],inputKey=r['inputKey'],pixelGridSize=r['size'],op=OP)


def candidate_rows(page):
    r=observe(page)
    return [_row(r)] if r else []


def _bound(page,row,*,transient=False):
    r=_observe(page,transient=transient)
    if not r or not isinstance(row,dict) or any(row.get(k)!=_row(r)[k] for k in
                 ('i','tag','type','id','pixelGridKey','pixelGridInputKey','pixelGridSize')):
        raise PixelGridRejected('native grid identity or dimensions changed')
    return r


def _stable(page,row,before,url,allow_geometry=False,*,transient=False):
    fresh=_bound(page,row,transient=transient)
    if (_url(page)!=url or fresh['stamp']!=before['stamp'] or fresh['pencil']['id']!=before['pencil']['id']
            or (not allow_geometry and (fresh['box']!=before['box'] or fresh['inputBox']!=before['inputBox']))):
        raise PixelGridRejected('native grid left its bound document or geometry')
    return fresh


def _selector(key):
    if not _id(key):raise PixelGridRejected('unsupported native control identity')
    if key.startswith('id:'):return '#'+key[3:]
    return 'body'+''.join(' > :nth-child('+str(int(i)+1)+')' for i in key[4:].split('/'))


def prepare(page,row,*,zoom=False,probe=None):
    url=_url(page)
    r=_bound(page,row)
    if zoom and r['box'][2]/r['size'][0]<8:
        z=r.get('zoom')
        if isinstance(z,dict) and _id(z.get('id')) and type(z.get('index')) is int and isinstance(z.get('options'),list):
            options=[item for item in z['options'] if isinstance(item,dict) and type(item.get('index')) is int
                     and 0<=item['index']<20 and type(item.get('factor')) is int and 8<=item['factor']<=16
                     and item['factor']>z.get('factor',16)]
            if options:
                choice=min(options,key=lambda item:(abs(item['factor']-12),-item['factor'],item['index']))
                page.locator(_selector(z['id'])).select_option(index=choice['index'],timeout=900)
                after=_stable(page,row,r,url,allow_geometry=True)
                zm=after.get('zoom')
                if (not isinstance(zm,dict) or zm.get('id')!=z['id'] or zm.get('index')!=choice['index']
                        or zm.get('factor')!=choice['factor'] or after['rgba']!=r['rgba']):
                    raise PixelGridRejected('zoom did not preserve exact same native grid')
                r=after
    marker=(url,r['stamp'],r['key'],r['inputKey'],r['pencil']['id'],tuple(r['box']))
    if not r['pencil']['active'] and _PREPARED.get(page)!=marker:
        x,y,w,h=r['pencil']['box']
        page.mouse.click(x+w*.5,y+h*.5)
        after=_stable(page,row,r,url)
        if after['rgba']!=r['rgba']:
            raise PixelGridRejected('pencil setup changed native artwork')
        r=after
    _PREPARED[page]=marker
    if probe=='grid:accent':
        color=r.get('color')
        if isinstance(color,dict) and _id(color.get('id')) and _bounds(color.get('box')):
            w,_=r['size']
            ink=[bytes.fromhex(r['rgba'][8*(y*w+x):8*(y*w+x)+6])
                 for x,y in cells(r['size'],'grid:outline')]
            choices=('#ff5a36','#18c6ff')
            def contrast(code):
                rgb=bytes.fromhex(code[1:])
                return min(max(abs(x-y) for x,y in zip(rgb,pixel)) for pixel in ink)
            selected=max(choices,key=contrast)
            if contrast(selected)<=27:
                raise PixelGridRejected('no built-in accent safely contrasts with the native outline')
            color_marker=marker+(color['id'],selected)
            if _PALETTE.get(page)!=color_marker:
                el=page.locator(_selector(color['id']))
                el.fill(selected,timeout=900)
                if el.input_value(timeout=900).lower()!=selected:
                    raise PixelGridRejected('native color control did not accept the exact selected swatch')
                after=_stable(page,row,r,url)
                if after.get('color')!=color or after['rgba']!=r['rgba']:
                    raise PixelGridRejected('native accent setup changed existing art or control scope')
                _PALETTE[page]=color_marker
                r=after
    return r


def perform(page,row,value,control=False):
    url=_url(page)
    if value not in PROBES:raise PixelGridRejected('unsupported built-in grid gesture')
    r=prepare(page,row,probe=value)
    points=cells(r['size'],value)
    if not points:raise PixelGridRejected('unsupported built-in grid gesture')
    if value=='grid:outline' and not blank_grid(r['size'],r['rgba']):
        raise PixelGridRejected('starting grid was not uniform or an exact empty checkerboard')
    bx,by,bw,bh=r['box'];gw,gh=r['size']
    def hit(x,y):
        return page.evaluate(HIT,dict(x=x,y=y,key=r['inputKey'],stamp=r['stamp'])) is True
    for ix,iy in points:
        x=bx+(ix+.5)*bw/gw;y=by+(iy+.5)*bh/gh
        _stable(page,row,r,url,transient=True)
        if not hit(x,y) or _url(page)!=url:
            raise PixelGridRejected('native cell was covered or document changed')
        if control:page.mouse.move(x,y)
        else:page.mouse.click(x,y)
    if r['inputKey']!=r['key']:
        # Move to a point certainly outside both canvas planes to clear the native cursor preview.
        x,y,w,h=r['inputBox']
        outside=next(((u,v) for u,v in ((2,2),(1598,2),(2,998),(1598,998))
                      if not (x-1<=u<=x+w+1 and y-1<=v<=y+h+1)),None)
        if not outside:raise PixelGridRejected('no safe outside point to clear cursor preview')
        page.mouse.move(*outside)
        for attempt in range(5):
            _stable(page,row,r,url,transient=True)
            end=observe(page)
            if end is not None:break
            if attempt<4:page.wait_for_timeout(35)
    end=_stable(page,row,r,url)
    return dict(key=r['key'],inputKey=r['inputKey'],size=r['size'],stamp=r['stamp'],probe=value,cells=points,
                control=bool(control),before=r['rgba'],after=end['rgba'])
