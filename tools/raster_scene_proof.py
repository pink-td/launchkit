"""Verify a fixed built-in raster in the native canvas and in original frames."""
from __future__ import annotations

import base64
import binascii
import math
import hashlib
import re

import numpy as np
from tools import local_image_sample
from tools.native_board_proof import _captures, _crop, _diff, _near, _rect, _roi

OP='raster_scene'
PROBES=('raster:import','raster:grayscale')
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
 if(location.origin!=='https://preview.invalid'||innerWidth!==1600||innerHeight!==1000||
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
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.getElementById(e.id)===e)return 'id:'+e.id;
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
 const processing=controls.filter(e=>gray.test(label(e))||
   e.tagName==='SELECT'&&[...e.options].some(o=>gray.test(trim(o.text))));
 if(processing.length!==1)return [];
 const candidates=[];
 for(const e of [...document.querySelectorAll('canvas')].slice(0,80)){
   const r=e.getBoundingClientRect(),s=getComputedStyle(e);
   const dim=(k)=>parseFloat(s[k])||0;
   const l=dim('borderLeftWidth')+dim('paddingLeft'),t=dim('borderTopWidth')+dim('paddingTop');
   const dr=dim('borderRightWidth')+dim('paddingRight'),db=dim('borderBottomWidth')+dim('paddingBottom');
   const box=rect(r.x+l,r.y+t,r.width-l-dr,r.height-t-db);
   if(!visible(e,box)||box[2]<150||box[3]<100||e.width<128||e.height<80||
      e.width>4096||e.height>4096||e.width*e.height>10000000||!key(e)||s.objectFit!=='fill')continue;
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
            grid:[256,192],rgba:btoa(chunks.join(''))}];
 } catch (err){return [];}
}
"""


def observe(page):
    if not str(page.url).startswith('https://preview.invalid/'):return []
    candidates=local_image_sample.candidate_rows(page)
    if not isinstance(candidates,list) or len(candidates)!=1:return []
    records=page.evaluate(JS)
    return records if isinstance(records,list) and len(records)==1 and _valid(records[0]) else []


def _valid(r):
    return (isinstance(r,dict) and r.get('kind')=='native-raster' and KEY.fullmatch(str(r.get('key',''))) and
            _rect(r.get('box')) and type(r.get('documentStamp')) in (int,float) and
            math.isfinite(r['documentStamp']) and r['documentStamp']>0 and r.get('grid')==list(GRID) and
            isinstance(r.get('size'),list) and len(r['size'])==2 and
            all(type(x) is int and 80<=x<=4096 for x in r['size']) and r['size'][0]*r['size'][1]<=10000000 and
            isinstance(r.get('rgba'),str) and len(r['rgba'])==4*GRID[0]*GRID[1]*4//3)


def _pixels(r):
    return np.frombuffer(base64.b64decode(r['rgba'],validate=True),np.uint8).reshape(GRID[1],GRID[0],4)


def _group(run,key,permit_initial_resize=False):
    snaps=run.get('surfaces') if isinstance(run,dict) else None
    if not isinstance(snaps,list) or len(snaps)!=3:return None
    g=[]
    for s in snaps:
        if isinstance(s,dict):s=[s]
        if not isinstance(s,list):return None
        rr=[r for r in s if isinstance(r,dict) and r.get('kind')=='native-raster']
        if len(rr)!=1 or not _valid(rr[0]) or rr[0]['key']!=key:return None
        g.append(rr[0])
    if any(r['documentStamp']!=g[0]['documentStamp'] for r in g):return None
    shape=g[1:] if permit_initial_resize else g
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


def _expected(a,tf,screenshot=None,box=None,gray=False):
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
    g=_group(run,key,permit_initial_resize=(positive and phase==PROBES[0]))
    if not g:return None
    a=[_pixels(r) for r in g]
    imi=_captures(run) if verify_frames else [None]*3
    if not imi:return None
    if phase==PROBES[0]:
        if not positive:
            return (g,None,a,imi) if not any(_fit(p,r['box']) for p,r in zip(a,g)) and not _receipt(run) else None
        if not _receipt(run):return None
        t=_fit(a[2],g[2]['box'])
        if t is None or _fit(a[0],g[0]['box']) is not None:return None
        if not all(_expected(a[i],t,imi[i],g[i]['box']) for i in (1,2)):return None
        return g,t,a,imi
    t=_fit(a[0],g[0]['box'])
    if t is None or not _expected(a[0],t,imi[0],g[0]['box']):return None
    prev=run.get('previousRaster')
    if (not isinstance(prev,dict) or prev.get('kind')!='same-native-raster-import' or prev.get('key')!=key or
        prev.get('assetSha256')!=ASSET_SHA or prev.get('documentStamp')!=g[0]['documentStamp'] or prev.get('size')!=g[0]['size'] or
        not isinstance(prev.get('transform'),list) or not _same(t,prev['transform'])):return None
    if not all(_expected(a[i],t,imi[i],g[i]['box'],gray=positive) for i in (1,2)):return None
    return g,t,a,imi


def verify(negative,one,two,plan,*,prior=None):
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    p=plan[0];phase=p.get('value');row=p.get('row')
    if (p.get('op')!=OP or phase not in PROBES or not isinstance(row,dict) or
        not KEY.fullmatch(str(row.get('rasterKey','')))):return None,0
    key=row['rasterKey'];base=_phase(prior)
    if phase==PROBES[1] and prior is not None and (base.get('scope')!=SCOPE or base.get('key')!=key or
        base.get('phase')!=PROBES[0] or base.get('assetSha256')!=ASSET_SHA):return None,0
    try:
        n,x,y=(_run(r,key,phase,i>0) for i,r in enumerate((negative,one,two)))
        if not n or not x or not y:return None,0
        if len({z[0][0]['documentStamp'] for z in (n,x,y)})!=3:return None,0
        if not _same(x[1],y[1]) or x[0][-1]['size']!=y[0][-1]['size']:return None,0
        boxes=[_box(z[0][-1],z[1]) for z in (x,y)]
        delta=min(_diff(_crop(z[3][0],b),_crop(z[3][2],b)) for z,b in zip((x,y),boxes))
        if delta<90:return None,0
        negbox=_box(n[0][-1],n[1] or x[1])
        if _diff(_crop(n[3][0],negbox),_crop(n[3][2],negbox))>max(32,int(delta*.06)):return None,0
    except (TypeError,ValueError,OSError,binascii.Error):return None,0
    after=phase==PROBES[1];r=x[0][-1]
    roi=_roi(boxes[0])
    def sig(phase):return hashlib.sha256(f'{SCOPE}:{ASSET_SHA}:{phase}'.encode()).hexdigest()
    surface=dict(kind='native-raster',scope=SCOPE,key=key,phase=phase,assetSha256=ASSET_SHA,
                 beforeSig=sig('imported' if after else 'unloaded'),
                 afterSig=sig('neutral' if after else 'imported'),
                 transform=x[1],size=r['size'],documentStamp=r['documentStamp'],
                 projectedAssetRect=_box(r,x[1],projected=True),visibleAssetRect=boxes[0],
                 observedCoverage=round(_visible_projection(x[1])[1],4),blankMarginsOnly=True)
    text='Visible artwork converted to grayscale' if after else 'Built-in artwork visible on the canvas'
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
                    size=g[-1]['size'],transform=t,assetSha256=ASSET_SHA)
    except (ValueError,TypeError,OSError,binascii.Error):return None


def linked(run,prior,nextSurface):
    a,b=_phase(prior),_phase(nextSurface)
    return (a.get('scope')==b.get('scope')==SCOPE and (a.get('phase'),b.get('phase'))==PROBES and
            a.get('key')==b.get('key') and a.get('assetSha256')==b.get('assetSha256')==ASSET_SHA and
            a.get('afterSig')==b.get('beforeSig') and shows(run,-1,b))
