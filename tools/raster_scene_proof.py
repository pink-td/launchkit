"""Verify a fixed built-in raster in the native canvas and in original frames."""
from __future__ import annotations

import base64
import binascii
import math
import hashlib
import re
import secrets

from playwright.sync_api import Error as BrowserError

import numpy as np
from tools import local_image_sample
from tools.native_board_proof import _captures, _crop, _diff, _near, _rect, _roi

OP='raster_scene'
PROBES=('raster:import','raster:grayscale','raster:brightness')
SCOPE='synthetic-raster-affine-v1'
ASSET_SHA='558ffc3572722975327cbad5c529de4b9e96bbbd804fde19c70a51330565a963'
GRID=(256,192)
COLORS=np.asarray([(24,34,56),(241,105,53),(38,190,164),(116,82,213),(245,231,198)])
SHAPES=((45,51,145,133),(227,50,312,135),(70,165,131,215))
LANDMARKS=SHAPES+((232,170,308,209),(314,21,350,49),(19,8,44,33))
MIN_COVERAGE=.88
KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,7})')
JS=r"""
() => {
 if(window!==top||location.origin!=='https://preview.invalid'||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return [];
 const bad='form,dialog,[role=dialog],header,footer,nav,iframe,[hidden],[inert],[aria-hidden=true]';
 const trim=x=>String(x||'').trim().replace(/\s+/g,' ');
 function rect(x,y,w,h){
   return [x,y,w,h].every(Number.isFinite)&&x>=0&&y>=0&&w>=3&&h>=3&&x+w<=1600&&y+h<=1000?[x,y,w,h]:null;
 }
 function visible(e,b){
   if(!b||e.closest(bad))return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
    const s=getComputedStyle(n);
    if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.97||
       s.transform!=='none'||s.filter!=='none'||s.mixBlendMode!=='normal')return false;
   }
   const h=document.elementFromPoint(b[0]+b[2]*.5,b[1]+b[3]*.5);
   return !!h&&(h===e||e.contains(h));
 }
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.querySelectorAll('[id="'+e.id+'"]').length===1)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&p.length<8;n=n.parentElement){
    const i=[...n.parentElement.children].indexOf(n);
    if(i<0||i>999)return null;p.unshift(i);if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 const label=e=>trim(e.getAttribute('aria-label')||e.innerText||e.title||e.getAttribute('title'));
 const controls=[...document.querySelectorAll('button,label,[role=button],select,input[type=checkbox]')].slice(0,360).filter(e=>{
   const r=e.getBoundingClientRect();return visible(e,rect(r.x,r.y,r.width,r.height));
 });
 const gray=/^(?:gr[ae]yscale|black and white|black & white|monochrome)(?: (?:filter|mode|effect))?$/i;
 const processing=controls.filter(e=>!(e.tagName==='LABEL'&&e.control?.type==='range')&&
   (gray.test(label(e))||e.tagName==='SELECT'&&[...e.options].some(o=>gray.test(trim(o.text)))));
 const canvases=[...document.querySelectorAll('canvas')];
 if(!canvases.length||canvases.length>80)return [];
 const candidates=[];
 const restricted='form,dialog,[role=dialog],header,footer,nav,iframe,[inert],template,[contenteditable=true]';
 const risky=/(?:^|[^a-z])(?:avatar|profile|payment|billing|checkout|password|account|chat|remote|cloud|upload|camera|credential|auth|tracking|captcha|share|publish|accessibility|test|fixture)(?:[^a-z]|$)/i;
 function intentional(e){
   if(!e.isConnected||e.ownerDocument!==document||e.getRootNode()!==document||e.closest(restricted)||
      !(e instanceof HTMLCanvasElement)||!key(e))return null;
   let why=null;
   for(let n=e,i=0;n&&n!==document.documentElement&&i<12;n=n.parentElement,i++){
     const attrs=[n.id,n.getAttribute('aria-label'),n.getAttribute('title'),n.getAttribute('role')];
     if(attrs.some(v=>risky.test(String(v||'').slice(0,512))))return null;
     if(n.getAttribute('aria-hidden')==='true'&&!n.hasAttribute('hidden'))return null;
     const css=getComputedStyle(n);
     if(css.transform!=='none'||css.filter!=='none'||css.mixBlendMode!=='normal'||
        Number(css.opacity)<.97||css.position==='fixed'||css.position==='absolute'||
        css.visibility==='collapse'||css.clipPath&&css.clipPath!=='none')return null;
     if(n.getAttribute('hidden')==='until-found')return null;
     if(n.hasAttribute('hidden')&&css.display==='none')why='hidden-attribute';
     else if(!why&&css.display==='none')why='display-none';
     else if(!why&&css.visibility==='hidden')why='visibility-hidden';
   }
   return why;
 }
 if(canvases.length===1){
   const e=canvases[0],hiddenMode=intentional(e);
   if(hiddenMode)return [{kind:'native-raster-empty',key:key(e),documentStamp:performance.timeOrigin,hiddenMode}];
 }
 // Two distinct legacy controls are ambiguous; a range is independently
 // resolved and bound by its native label/role in Python, not a DOM guess.
 for(const e of canvases){
   const r=e.getBoundingClientRect(),s=getComputedStyle(e);
   const dim=(k)=>parseFloat(s[k])||0;
   const l=dim('borderLeftWidth')+dim('paddingLeft'),t=dim('borderTopWidth')+dim('paddingTop');
   const dr=dim('borderRightWidth')+dim('paddingRight'),db=dim('borderBottomWidth')+dim('paddingBottom');
   const box=rect(r.x+l,r.y+t,r.width-l-dr,r.height-t-db);
   if(!visible(e,box)||box[2]<150||box[3]<100||e.width<128||e.height<80||
      e.width>4096||e.height>4096||e.width*e.height>10000000||!key(e))continue;
   // Contain is only equivalent to fill when its painted backing has no
   // letterboxing. Do not guess a projection for a clipped/offset canvas.
   const exactContain=s.objectFit==='contain'&&
      Math.abs(box[2]-box[3]*e.width/e.height)<=.55&&
      Math.abs(box[3]-box[2]*e.height/e.width)<=.55;
   if(s.objectFit!=='fill'&&!exactContain)continue;
   if(![.08,.50,.92].every(x=>[.08,.50,.92].every(y=>
      document.elementFromPoint(box[0]+box[2]*x,box[1]+box[3]*y)===e)))continue;
   candidates.push({e,box,k:key(e)});
 }
 if(candidates.length!==1)return [];
 const {e,box,k}=candidates[0];
 try {
   const copy=document.createElement('canvas');copy.width=256;copy.height=192;
   const cx=copy.getContext('2d',{willReadFrequently:true});if(!cx)return [];
   cx.drawImage(e,0,0,256,192);
   const arr=cx.getImageData(0,0,256,192).data;
   let chunks=[];
   for(let i=0;i<arr.length;i+=4096)chunks.push(String.fromCharCode(...arr.subarray(i,i+4096)));
   return [{kind:'native-raster',key:k,documentStamp:performance.timeOrigin,box,size:[e.width,e.height],
            grid:[256,192],rgba:btoa(chunks.join('')),legacyGray:processing.length===1,
            grayAmbiguous:processing.length>1}];
 } catch (err){return [];}
}
"""


_LOOKUP_JS=r"""
k=>{
 if(window!==top||location.origin!=='https://preview.invalid')return null;
 let n=null;
 if(k.startsWith('id:')){
   const hits=document.querySelectorAll('[id="'+k.slice(3)+'"]');
   if(hits.length===1)n=hits[0];
 } else {
   n=document.body;
   for(const i of k.slice(4).split('/'))n=n?.children[Number(i)]||null;
 }
 return n instanceof HTMLCanvasElement&&n.ownerDocument===document&&n.isConnected&&n.getRootNode()===document?n:null;
}
"""
_MATCH_JS='([left,right])=>left instanceof HTMLCanvasElement && left===right && left.isConnected'


def _bound(page, record, registered):
    """Compare actual ElementHandles, not site-supplied attributes or selectors alone."""
    same=(isinstance(registered,tuple) and len(registered)==4 and
          registered[:2]==(record['key'],record['documentStamp']))
    current=None
    try:
        current=page.evaluate_handle(_LOOKUP_JS,record['key'])
        if current.as_element() is None:return None
        if same and page.evaluate(_MATCH_JS,[current,registered[2]]):
            return registered
        if isinstance(registered,tuple):registered[2].dispose()
        identity=(record['key'],record['documentStamp'],current,secrets.token_hex(12))
        setattr(page,'_studio_raster_canvas_anchor',identity)
        current=None
        return identity
    except BrowserError:return None
    finally:
        if current is not None:
            try:current.dispose()
            except BrowserError:pass


def _range(page,mode='grayscale'):
    try:
        from tools import native_raster_range
    except ImportError:
        return None
    return native_raster_range.observe(page,mode=mode)


def observe(page):
    if not str(page.url).startswith('https://preview.invalid/'):return []
    registered=getattr(page,'_studio_raster_canvas_anchor',None)
    candidates=local_image_sample.candidate_rows(page)
    if not isinstance(candidates,list) or len(candidates)>1 or not candidates and not registered:
        return []
    records=page.evaluate(JS)
    if not isinstance(records,list) or len(records)!=1 or not isinstance(records[0],dict):return []
    record=records[0]
    hidden=record.get('kind')=='native-raster-empty'
    if hidden:
        if not _empty(record,require_stamp=False) or not candidates:return []
    elif not _valid(record):
        return []
    identity=_bound(page,record,registered)
    if not identity or not candidates and identity is not registered:return []
    record['elementStamp']=identity[3]
    if not hidden:
        slider=_range(page)
        if slider:
            record['grayRange']=slider
            if record.get('legacyGray') is True:record['grayAmbiguous']=True
        bright=_range(page,mode='brightness')
        if bright:record['brightnessRange']=bright
        # Screen import is probed separately. Never require or execute a future
        # effect control to authenticate this same native canvas and source.
    return [record]


def _valid(r):
    return (isinstance(r,dict) and r.get('kind')=='native-raster' and KEY.fullmatch(str(r.get('key',''))) and
            _rect(r.get('box')) and type(r.get('documentStamp')) in (int,float) and
            math.isfinite(r['documentStamp']) and r['documentStamp']>0 and r.get('grid')==list(GRID) and
            isinstance(r.get('size'),list) and len(r['size'])==2 and
            all(type(x) is int and 80<=x<=4096 for x in r['size']) and r['size'][0]*r['size'][1]<=10000000 and
            isinstance(r.get('rgba'),str) and len(r['rgba'])==4*GRID[0]*GRID[1]*4//3)


def _empty(r,require_stamp=True):
    fields={'kind','key','documentStamp','hiddenMode'}
    if require_stamp:fields.add('elementStamp')
    return (isinstance(r,dict) and set(r)==fields and r.get('kind')=='native-raster-empty' and
            _doc(r) and r.get('hiddenMode') in ('hidden-attribute','display-none','visibility-hidden') and
            (not require_stamp or _element(r)))


def _doc(r):
    return (KEY.fullmatch(str(r.get('key',''))) is not None and
            type(r.get('documentStamp')) in (int,float) and
            math.isfinite(r['documentStamp']) and r['documentStamp']>0)


def _element(r):
    return isinstance(r.get('elementStamp'),str) and re.fullmatch('[0-9a-f]{24}',r['elementStamp']) is not None


def _pixels(r):
    return np.frombuffer(base64.b64decode(r['rgba'],validate=True),np.uint8).reshape(GRID[1],GRID[0],4)


def _group(run,key,permit_initial_resize=False,permit_hidden=False,positive=False):
    snaps=run.get('surfaces') if isinstance(run,dict) else None
    if not isinstance(snaps,list) or len(snaps)!=3:return None
    g=[]
    for s in snaps:
        if isinstance(s,dict):s=[s]
        if not isinstance(s,list):return None
        rr=[r for r in s if isinstance(r,dict) and r.get('kind') in ('native-raster','native-raster-empty')]
        if len(rr)!=1 or not (_valid(rr[0]) or permit_hidden and _empty(rr[0])) or rr[0]['key']!=key:return None
        g.append(rr[0])
    if any(r['documentStamp']!=g[0]['documentStamp'] for r in g):return None
    empty=[r.get('kind')=='native-raster-empty' for r in g]
    if any(r.get('elementStamp') is not None for r in g):
        if any(not _element(r) or r['elementStamp']!=g[0].get('elementStamp') for r in g):return None
    if any(empty):
        if not permit_hidden or empty!=([True,False,False] if positive else [True,True,True]):return None
        if not all(_element(r) for r in g):return None
        if not positive and len({r['hiddenMode'] for r in g})!=1:return None
    shape=[r for r in (g[1:] if permit_initial_resize else g) if r['kind']=='native-raster']
    if any(r['size']!=shape[-1]['size'] or not _near(r['box'],shape[-1]['box']) for r in shape):return None
    return g


def _label(x,y):
    if 45<=x<145 and 51<=y<133:return 1
    if (x-269)**2+(y-92)**2<=42**2:return 2
    if 70<=x<131 and 165<=y<215:return 3
    if ((232<=x<308 and 170<=y<209) or (314<=x<322 and 21<=y<49) or
        (314<=x<350 and 41<=y<49)):return 4
    return 0


def _sample_points():
    a=[]
    for x in range(7,384,9):
        for y in range(8,256,9):
            c=_label(x,y)
            if all(_label(x+dx,y+dy)==c for dx,dy in ((3,3),(-3,-3),(3,-3),(-3,3))):
                a.append((x+.5,y+.5,c))
    for x,y in [(317,24),(317,31),(317,38),(321,44),(331,44),(343,44),(330,36),(309,37),(342,35)]:
        a.append((x+.5,y+.5,_label(x,y)))
    return np.asarray(a)


SAMPLES=_sample_points()
WEIGHTS=np.asarray([(.2126,.7152,.0722),(.299,.587,.114),(.333333,.333333,.333334),(.25,.65,.10)])


def _fit(a,box):
    px=a[:,:,:3].astype(np.int16)
    opaque=a[:,:,3]>=245
    src=[];obs=[]
    for i,p in enumerate(SHAPES,1):
        y,x=np.nonzero(opaque&(np.max(np.abs(px-COLORS[i]),axis=2)<=13))
        if x.size<90:return None
        l,t,r,b=p
        src.append([l,t,r,b]);obs.append([x.min(),y.min(),x.max()+1,y.max()+1])
    src,obs=np.asarray(src),np.asarray(obs)
    X=src[:,::2].reshape(-1);Y=src[:,1::2].reshape(-1)
    P=obs[:,::2].reshape(-1);Q=obs[:,1::2].reshape(-1)
    sx,tx=np.polyfit(X,P,1);sy,ty=np.polyfit(Y,Q,1)
    tf=[float(sx),float(sy),float(tx),float(ty)]
    if (min(384*sx,256*sy)<68 or not _visible_projection(tf) or
        np.max(np.abs(P-(X*sx+tx)))>2.2 or np.max(np.abs(Q-(Y*sy+ty)))>2.2):return None
    ratio=(sx*box[2]/GRID[0])/(sy*box[3]/GRID[1])
    return tf if .82<=ratio<=1.20 else None


def _visible_projection(tf):
    sx,sy,tx,ty=tf
    if min(sx,sy)<=0:return None
    right,bottom=tx+384*sx,ty+256*sy
    l,t,r,b=max(0.,tx),max(0.,ty),min(GRID[0],right),min(GRID[1],bottom)
    w,h=r-l,b-t
    if min(w,h)<=0:return None
    coverage=w*h/(384*sx*256*sy)
    if coverage<MIN_COVERAGE:return None
    if any(not (0<=tx+x*sx<tx+xx*sx<=GRID[0] and 0<=ty+y*sy<ty+yy*sy<=GRID[1])
           for x,y,xx,yy in LANDMARKS):return None
    return (l,t,w,h),coverage


def _expected(a,tf,screenshot=None,box=None,gray=False,brightness=False):
    sx,sy,tx,ty=tf
    x,y,k=SAMPLES.T;k=k.astype(np.intp)
    if not _visible_projection(tf):return False
    u=x*sx+tx;v=y*sy+ty
    keep=(u>=0)&(v>=0)&(u<GRID[0])&(v<GRID[1])
    if np.any(k[~keep]!=0) or not np.all(keep[-9:]):return False
    x,y,k,u,v=x[keep],y[keep],k[keep],u[keep].astype(np.intp),v[keep].astype(np.intp)
    rr=a[v,u].astype('float')
    if np.min(rr[:,3])<244:return False
    actual=rr[:,:3]
    screen=None
    if screenshot is not None:
        l,t,w,h=box
        pix=np.asarray(screenshot)
        xi=(l+(x*sx+tx)*w/GRID[0]).astype(np.intp)
        yi=(t+(y*sy+ty)*h/GRID[1]).astype(np.intp)
        if min(xi.min(),yi.min())<0 or xi.max()>=pix.shape[1] or yi.max()>=pix.shape[0]:return False
        screen=pix[yi,xi,:3].astype('float')
        if np.quantile(np.max(abs(screen-actual),axis=1),.97)>23:return False
    if brightness:
        # Require a true per-color transformation. The fixed sample's channels
        # and shaped landmarks must all survive, not a dark rectangle/matte.
        encoded=COLORS.astype('float')/255
        linear=np.where(encoded<=.04045,encoded/12.92,((encoded+.055)/1.055)**2.4)*.8
        transfer=np.where(linear<=.0031308,12.92*linear,1.055*(linear**(1/2.4))-.055)
        med=np.array([np.median(actual[k==c],axis=0) for c in range(5)])
        for ideal in (COLORS*.8,transfer*255):
            errors=np.max(abs(actual-ideal[k]),axis=1)
            if (all(np.quantile(errors[k==c],.96)<=9 for c in range(5)) and np.max(errors[-9:])<=13 and
                np.max(abs(med-ideal))<=6 and np.all(np.max(COLORS-med,axis=1)>6) and
                min(np.linalg.norm(med[i]-med[j]) for i in range(5) for j in range(i))>25):
                return True
        return False
    if not gray:
        errors=np.max(abs(actual-COLORS[k]),axis=1)
        return all(np.quantile(errors[k==c],.96)<=17 for c in range(5)) and np.max(errors[-9:])<=24
    if np.quantile(np.ptp(actual,axis=1),.99)>9 or np.max(np.ptp(actual[-9:],axis=1))>9:return False
    r=actual.mean(axis=1)
    for w in WEIGHTS:
        ideal=(COLORS@w)[k]
        d=abs(ideal-r)
        if all(np.quantile(d[k==c],.96)<=12 for c in range(5)) and np.max(d[-9:])<=15:
            med=[np.median(r[k==c]) for c in range(5)]
            if min(abs(med[i]-med[j]) for i,j in ((0,1),(0,4),(1,4),(2,3),(3,4)))>=14:return True
    return False


def _box(r,tf,*,projected=False):
    x,y,w,h=r['box'];sx,sy,tx,ty=tf
    dx,dy,dw,dh=(tx,ty,384*sx,256*sy) if projected else _visible_projection(tf)[0]
    return [x+dx*w/GRID[0],y+dy*h/GRID[1],dw*w/GRID[0],dh*h/GRID[1]]


def _same(a,b):
    return (len(a)==len(b)==4 and abs(a[2]-b[2])<=2 and abs(a[3]-b[3])<=2 and
            abs((a[2]+384*a[0])-(b[2]+384*b[0]))<=2 and
            abs((a[3]+256*a[1])-(b[3]+256*b[1]))<=2)


def _receipt(run):
    r=run.get('sceneReceipt')
    return isinstance(r,dict) and r.get('nativeChooser') is True and r.get('sha256')==ASSET_SHA


def _phase(v):
    return v.get('surface',v) if isinstance(v,dict) else {}


def _run(run,key,phase,positive,verify_frames=True):
    is_import=phase==PROBES[0]
    g=_group(run,key,permit_initial_resize=positive and is_import,permit_hidden=is_import,positive=positive)
    if not g:return None
    a=[_pixels(r) if r['kind']=='native-raster' else None for r in g]
    imi=_captures(run) if verify_frames else [None]*3
    if not imi:return None
    if phase==PROBES[0]:
        if not positive:
            # A no-op may not have invoked *any* chooser, even with wrong bytes.
            return (g,None,a,imi) if not any(_fit(p,r['box']) for p,r in zip(a,g) if p is not None) and run.get('sceneReceipt') is None else None
        if not _receipt(run):return None
        t=_fit(a[2],g[2]['box'])
        if t is None or a[0] is not None and _fit(a[0],g[0]['box']) is not None:return None
        if not all(_expected(a[i],t,imi[i],g[i]['box']) for i in (1,2)):return None
        if a[0] is None and verify_frames and _expected(a[2],t,imi[0],g[2]['box']):return None
        return g,t,a,imi
    t=_fit(a[0],g[0]['box'])
    if t is None or not _expected(a[0],t,imi[0],g[0]['box']):return None
    prev=run.get('previousRaster')
    if (not isinstance(prev,dict) or prev.get('kind')!='same-native-raster-import' or prev.get('key')!=key or
        prev.get('assetSha256')!=ASSET_SHA or prev.get('documentStamp')!=g[0]['documentStamp'] or prev.get('size')!=g[0]['size'] or
        prev.get('elementStamp')!=g[0].get('elementStamp') or
        not isinstance(prev.get('transform'),list) or not _same(t,prev['transform'])):return None
    bright=phase==PROBES[2]
    if bright:
        if not _range_phase(run,g,positive,mode='brightness'):return None
    else:
        if any(r.get('grayAmbiguous') is True for r in g):return None
        if any(r.get('grayRange') is not None for r in g):
            if not _range_phase(run,g,positive):return None
        elif run.get('rasterRangeReceipt') is not None:
            return None # do not fall through to the old grayscale-chooser pathway
        elif any('legacyGray' in r and r['legacyGray'] is not True for r in g):
            return None # real observer saw no legacy control; old fixtures have no field
    if not all(_expected(a[i],t,imi[i],g[i]['box'],gray=positive and not bright,
                         brightness=positive and bright) for i in (1,2)):return None
    return g,t,a,imi


def verify(negative,one,two,plan,*,prior=None):
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    p=plan[0];phase=p.get('value');row=p.get('row')
    if (p.get('op')!=OP or phase not in PROBES or not isinstance(row,dict) or
        not KEY.fullmatch(str(row.get('rasterKey','')))):return None,0
    key=row['rasterKey'];base=_phase(prior)
    if phase!=PROBES[0] and prior is not None and (base.get('scope')!=SCOPE or base.get('key')!=key or
        base.get('phase')!=PROBES[0] or base.get('assetSha256')!=ASSET_SHA):return None,0
    try:
        n,x,y=(_run(r,key,phase,i>0) for i,r in enumerate((negative,one,two)))
        if not n or not x or not y:return None,0
        if len({z[0][0]['documentStamp'] for z in (n,x,y)})!=3:return None,0
        if not _same(x[1],y[1]) or x[0][-1]['size']!=y[0][-1]['size']:return None,0
        if phase!=PROBES[0]:
            role='brightnessRange' if phase==PROBES[2] else 'grayRange'
            knobs=[z[0][0].get(role) for z in (n,x,y)]
            if any(knobs) and (not all(knobs) or len({k.get('identityFingerprint') for k in knobs})!=1):
                return None,0
        boxes=[_box(z[0][-1],z[1]) for z in (x,y)]
        hidden=[z[0][0]['kind']=='native-raster-empty' for z in (n,x,y)]
        if len(set(hidden))!=1:return None,0
        delta=min(_diff(_crop(z[3][0],b),_crop(z[3][2],b)) for z,b in zip((x,y),boxes))
        if delta<90:return None,0
        bound=max(32,int(delta*.06))
        if hidden[0]:
            if not _near(boxes[0],boxes[1]):return None,0
            for z,b in zip((x,y),boxes):
                if any(_expected(z[2][-1],z[1],frame,z[0][-1]['box']) for frame in n[3]):return None,0
                if any(_diff(_crop(n[3][0],b),_crop(frame,b))>bound for frame in n[3][1:]):return None,0
        else:
            negbox=_box(n[0][-1],n[1] or x[1])
            if _diff(_crop(n[3][0],negbox),_crop(n[3][2],negbox))>bound:return None,0
    except (TypeError,ValueError,OSError,binascii.Error):return None,0
    after=phase!=PROBES[0];bright=phase==PROBES[2];r=x[0][-1]
    roi=_roi(boxes[0])
    def sig(phase):return hashlib.sha256(f'{SCOPE}:{ASSET_SHA}:{phase}'.encode()).hexdigest()
    surface=dict(kind='native-raster',scope=SCOPE,key=key,phase=phase,assetSha256=ASSET_SHA,
                 beforeSig=sig('imported' if after else 'unloaded'),
                 afterSig=sig('brightness-80' if bright else 'neutral' if after else 'imported'),
                 transform=x[1],size=r['size'],documentStamp=r['documentStamp'],
                 projectedAssetRect=_box(r,x[1],projected=True),visibleAssetRect=boxes[0],
                 observedCoverage=round(_visible_projection(x[1])[1],4),blankMarginsOnly=True,
                 baselineVisibility='explicitly-hidden-native-canvas' if hidden[0] else 'visible')
    if _element(r):surface['elementStamp']=r['elementStamp']
    if after and not bright and r.get('grayRange'):
        surface['grayscaleControl']='native-range-0-to-100'
    if bright:surface['brightnessControl']='native-range-100-to-80'
    text=('Visible artwork darkened' if bright else 'Visible artwork converted to grayscale' if after
          else 'Built-in artwork visible on the canvas')
    return dict(matched=[text],visibleResult=text,resultIsLiteralText=False,surface=surface,
                region=roi,effect=roi,resultROI=roi,targetROI=roi,pixels=delta,independentReplays=2,
                hoverUnchanged=True,negativeControlPassed=True),delta


def shows(run,index,surface):
    s=_phase(surface);phase=s.get('phase')
    if (index not in (1,2,-1) or s.get('scope')!=SCOPE or phase not in PROBES or s.get('assetSha256')!=ASSET_SHA):return False
    try:return bool(_run(run,s.get('key'),phase,True))
    except (ValueError,TypeError,OSError,binascii.Error):return False


def present(run,check):
    s=_phase(check)
    if s.get('phase')!=PROBES[0] or not shows(run,-1,s):return None
    try:
        g,t,_,_=_run(run,s['key'],PROBES[0],True)
        return dict(kind='same-native-raster-import',key=s['key'],documentStamp=g[0]['documentStamp'],
                    size=g[-1]['size'],transform=t,assetSha256=ASSET_SHA,
                    elementStamp=g[-1].get('elementStamp'))
    except (ValueError,TypeError,OSError,binascii.Error):return None


def _range_phase(run,g,positive,mode='grayscale'):
    from tools import native_raster_range
    actor=run.get('rasterRangeReceipt')
    if not isinstance(actor,dict) or actor.get('mode', 'grayscale')!=mode:return False
    bright=mode=='brightness'
    role='brightnessRange' if bright else 'grayRange'
    metadata=[r.get(role) for r in g]
    if any(not isinstance(z,dict) or native_raster_range._fact(z,mode=mode)!=z for z in metadata):return False
    initial,early,finished=metadata
    start=100 if bright else 0
    end=(80 if bright else 100) if positive else start
    area=actor.get('box')
    if bright:
        if (not isinstance(area,(tuple,list)) or len(area)!=4 or
            any(type(v) not in (int,float) or not math.isfinite(v) for v in area)):return False
        x0,y0,w,h=area
        if w<80 or h<3 or not (0<=x0<=1600-w and 0<=y0<=1000-h):return False
    elif not _rect(area):return False
    if (actor.get('control') is not (not positive) or actor.get('applied') is not positive or
        type(actor.get('before')) is not int or actor['before']!=start or
        type(actor.get('after')) is not int or actor['after']!=end or
        [z['value'] for z in metadata]!=[start,end,end] or
        type(actor.get('at')) not in (int,float) or not math.isfinite(actor['at']) or actor['at']<=0):return False
    if any(z['stamp']!=g[0]['documentStamp'] or actor.get('stamp')!=z['stamp'] or
           max(abs(a-b) for a,b in zip(z['box'],area))>2 or
           any(z[k]!=actor.get(k) for k in ('key','identityFingerprint','labelKey','labelBoundBy'))
           for z in metadata):return False
    return (actor.get('beforeFingerprint')==initial['fingerprint'] and
            actor.get('afterFingerprint')==early['fingerprint']==finished['fingerprint'])


def linked(run,prior,nextSurface):
    a,b=_phase(prior),_phase(nextSurface)
    return (a.get('scope')==b.get('scope')==SCOPE and a.get('phase')==PROBES[0] and b.get('phase') in PROBES[1:] and
            a.get('key')==b.get('key') and a.get('assetSha256')==b.get('assetSha256')==ASSET_SHA and
            a.get('afterSig')==b.get('beforeSig') and shows(run,-1,b))
