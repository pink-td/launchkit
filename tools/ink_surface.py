"""Proof for real local drawing surfaces; no source, transport or export access.

Capture and reference replays must be provided by the caller's isolated browser.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import math

# Twice the source sampling on each axis, not a larger physical pen lane.
RW, RH = 192, 144
SCOPE = 'two-fixed-stroke-tubes-192x144'
SHAPE_VERSION = 'studio/ink-shape/v2'
RASTER_B64_BYTES = RW*RH*4
VALUES = ('ink-a', 'ink-b')
PATHS = {
    'ink-a': ((.22,.28),(.26,.29),(.30,.33),(.33,.38),(.36,.42),(.40,.44),(.43,.43)),
    'ink-b': ((.62,.74),(.64,.70),(.67,.65),(.70,.61),(.73,.59),(.76,.60),(.79,.64)),
}
CLAIMS = {'ink-a':'The left brush stroke appears on the canvas',
          'ink-b':'A distinct right brush stroke appears on the same canvas'}

OBSERVE_JS = r"""
(withPixels) => {
 const PW=__INK_WIDTH__, PH=__INK_HEIGHT__;
 const cs = [...document.querySelectorAll('canvas')];
 if (!cs.length || cs.length > 12 || window.visualViewport?.scale !== 1) return [];
 const clip = (v) => (typeof v==='string'?v.slice(0,140):'').replace(/\s+/g,' ').trim();
 const skill = /\b(?:brush(?:es)?|pencil|pen tool|draw(?:ing)?|paint(?:ing)?|sketch(?:ing)?|handwrit(?:e|ing)|freehand)\b|画笔|畫筆|绘画|繪畫|手绘|手繪|描画|描畫|涂鸦|塗鴉|手写|手寫/i;
 const danger = /\b(?:upload|publish|share|sign[ -]?in|log[ -]?in|pay(?:ment)?|credential|password)\b|上传|分享|登录|购买|支付/i;
 const instruction = /\b(?:draw|paint|sketch|handwrite)\b.{0,42}\b(?:canvas|mouse|stylus|touch|here|brush)\b|\b(?:canvas|mouse|stylus|touch|brush)\b.{0,45}\b(?:draw|paint|sketch|handwrite)\b|(?:画布|畫布|鼠标|滑鼠|手指).{0,12}(?:绘制|繪製|画图|畫圖|作画|作畫)|(?:在此|在画布|在畫布).{0,12}(?:画|畫|绘|繪)/i;
 const tool = /^(?:brush|pencil|freehand|pen|draw|paint|sketch|handwrite)(?:\b|[ _-])|^(?:画笔|畫筆|铅笔|鉛筆|绘制|繪製|手绘|手繪|画图|畫圖|涂鸦|塗鴉)/i;
 function visible(e) {
    if (!e || e.closest('form,iframe,dialog,[role=dialog],[role=alertdialog],[aria-hidden=true],[inert],[hidden]')) return false;
    const b=e.getBoundingClientRect(), s=getComputedStyle(e);
    return b.width>5 && b.height>5 && b.right>0 && b.bottom>0 && b.x<innerWidth && b.y<innerHeight
      && s.visibility==='visible' && s.display!=='none' && Number(s.opacity)>.9;
 }
 function covered(e,x,y) {
    const z=document.elementFromPoint(x,y);
    return z!==e;
 }
 function activeEditorRibbon(e,b,label) {
     // An app-wide editor ribbon often lives next to, not inside, the
     // viewport's main landmark. Never find a pen across arbitrary sections.
     if (!/^(?:whiteboard|drawing|painting|sketch(?:ing)?|handwriting|freehand) canvas$/i.test(label) ||
         getComputedStyle(e).cursor!=='crosshair') return false;
     const main=e.closest('main,[role=main],[role=application]');
     if(!main) return false;
     for(let branch=main,n=0; n<=2&&branch.parentElement&&branch.parentElement!==document.body; n++,branch=branch.parentElement){
        const parent=branch.parentElement;
        if (parent.querySelectorAll('main,[role=main],[role=application]').length!==1) return false;
        const before=branch.previousElementSibling;
        if(!before||!before.matches('header,[role=toolbar],[role=banner]')) continue;
        const p=before.getBoundingClientRect();
        if(!visible(before)||p.bottom>b.y+4||b.y-p.bottom>118||
           Math.min(p.right,b.right)-Math.max(p.x,b.x)<Math.min(210,b.width*.55)) return false;
        const selected=[...before.querySelectorAll('button[aria-pressed=true]')];
        if(!selected.length||selected.length>25) return false;
        const tools=selected.filter(c=>{
           const name=clip(c.getAttribute('aria-label')||c.innerText||c.getAttribute('title'));
           if (!visible(c)||c.disabled||c.form||c.type==='reset'||c.getAttribute('aria-disabled')==='true'||
               c.closest('form,nav,a[href],footer,[role=navigation]')||
               ['formaction','formtarget','popovertarget','command','commandfor','download'].some(k=>c.hasAttribute(k))||
               danger.test(name)||!/^(?:brush|pencil|freehand|pen|draw|paint|sketch)(?: tool)?(?: \([A-Z]\))?$/i.test(name)) return false;
           const q=c.getBoundingClientRect();
           if(q.left<Math.max(0,p.left)||q.right>Math.min(innerWidth,p.right)||q.bottom>p.bottom+1||q.y<p.y-1||
              ![.35,.5,.65].every(k=>c.contains(document.elementFromPoint(q.x+q.width*k,q.y+q.height*.5))))return false;
           const panel=c.closest('[role=tabpanel]');
           if(!panel)return true;
           const tabs=[...before.querySelectorAll('[role=tab][aria-selected=true]')];
           return !!panel.id&&tabs.length===1&&panel.getAttribute('aria-labelledby')===tabs[0].id&&
                  tabs[0].getAttribute('aria-controls')===panel.id&&visible(tabs[0]);
        });
        return tools.length===1?before:null;
     }
     return null;
 }
 function visibleBrushRail(e,b) {
    if(getComputedStyle(e).cursor!=='crosshair'||danger.test(document.title)||
       !/\b(?:drawing|sketch ?pad|paint ?pad|whiteboard|handwriting)\b/i.test(document.title))return false;
    const fields=[...document.querySelectorAll('input[type=range],input[type=color]')];
    if(fields.length<2||fields.length>22)return false;
    function valid(x){
       const r=x.getBoundingClientRect();
       return visible(x)&&!x.disabled&&!x.form&&!x.closest('nav,a[href],form,dialog')&&
           r.x>=0&&r.y>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&
           x.contains(document.elementFromPoint(r.x+r.width*.5,r.y+r.height*.5));
    }
    const matches=fields.filter(x=>{
       if(x.type!=='range'||!valid(x)||!x.hasAttribute('min')||!x.hasAttribute('max')||
          !x.validity.valid||!Number.isFinite(x.valueAsNumber)||x.valueAsNumber<.7||x.valueAsNumber>28)return false;
       const n=clip(x.getAttribute('aria-label')||x.title||[...x.labels||[]].map(y=>y.innerText).join(' ')||x.id||x.name)
          .replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[_-]/g,' ');
       return /^(?:pen|brush|stroke) (?:size|width)$/i.test(n);
    });
    if(matches.length!==1)return false;
    for(let rail=matches[0].parentElement,k=0;rail&&rail!==document.body&&k<3;rail=rail.parentElement,k++){
       if(rail.contains(e))return false;
       const colors=fields.filter(x=>x.type==='color'&&rail.contains(x)&&valid(x));
       if(colors.length>1)return false;
       if(colors.length!==1)continue;
       if(rail.querySelectorAll('input:not([type=range],[type=color]),textarea,select,[contenteditable=true]').length)return false;
       const q=rail.getBoundingClientRect();
       return (q.right<=b.x+2&&b.x-q.right<=45&&Math.min(q.bottom,b.bottom)-Math.max(q.y,b.y)>80&&q.width<=180)||
              (q.bottom<=b.y+2&&b.y-q.bottom<=90&&Math.min(q.right,b.right)-Math.max(q.x,b.x)>130&&q.height<=130);
    }
    return false;
 }
 function ribbonStatus(header){
    if(!header)return [];
    const out=[];
    for(const name of ['Undo','Select all']){
      const matches=[...header.querySelectorAll('button')].filter(c=>{
        const label=clip(c.getAttribute('aria-label')||c.innerText||c.getAttribute('title'));
        const b=c.getBoundingClientRect(),s=getComputedStyle(c);
        return label.toLowerCase()===name.toLowerCase() && /^[a-z][a-z0-9_-]{0,50}$/i.test(c.id) &&
               document.querySelectorAll('[id="'+CSS.escape(c.id)+'"]').length===1 &&
               !c.form&&!c.closest('nav,a[href],form,iframe,[hidden],[inert],[aria-hidden=true]')&&
               s.display!=='none'&&s.visibility==='visible'&&Number(s.opacity)>=(c.disabled ? .28 : .9)&&
               b.x>=0&&b.y>=0&&b.right<=innerWidth&&b.bottom<=innerHeight&&
               b.width>=15&&b.width<=72&&b.height>=14&&b.height<=64;
      });
      if(matches.length!==1)continue;
      const c=matches[0],b=c.getBoundingClientRect();
      const hit=document.elementFromPoint(b.x+b.width*.5,b.y+b.height*.5);
      if(!hit||!c.contains(hit)&&(!c.disabled||!header.contains(hit)||hit.closest('button,a[href]')))continue;
      out.push({name,key:c.id,box:[b.x,b.y,b.width,b.height],disabled:c.disabled});
    }
    return out;
 }
 function paperWindow(b,g){
    // Inspect a detached thumbnail of the native canvas, not page internals.
    // Find a large coherent, nearly rectangular bright sheet with genuine
    // margins on all sides; a uniformly white canvas remains on the old path.
    const a=g.getImageData(0,0,PW,PH).data,xs=PW,ys=PH;
    const mark=new Uint8Array(xs*ys), queue=new Int32Array(mark.length);
    const white=i=>a[i*4]>=245&&a[i*4+1]>=245&&a[i*4+2]>=245;
    let best=null;
    for(let i=0;i<mark.length;i++){
      if(mark[i]||!white(i))continue;
      let head=0,tail=1,l=xs,t=ys,r=0,z=0;
      queue[0]=i;mark[i]=1;
      function add(k){if(k>=0&&k<mark.length&&!mark[k]&&white(k)){mark[k]=1;queue[tail++]=k;}}
      while(head<tail){
        const k=queue[head++],x=k%xs,y=Math.floor(k/xs);
        l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);z=Math.max(z,y);
        if(x>0)add(k-1);if(x+1<xs)add(k+1);if(y>0)add(k-xs);if(y+1<ys)add(k+xs);
      }
      const w=r-l+1,h=z-t+1;
      if(l<6||t<5||r>=xs-6||z>=ys-5||w<36||h<39||tail<.95*w*h||tail>.77*mark.length)continue;
      const nw=w*b.width/xs, nh=h*b.height/ys;
      if(nw<280||nh<245||nw>nh*3.5||nh>nw*3.5)continue;
      const perimeter=[];
      for(let x=l;x<=r;x++){perimeter.push((t-3)*xs+x,(z+3)*xs+x);}
      for(let y=t;y<=z;y++){perimeter.push(y*xs+l-3,y*xs+r+3);}
      if(perimeter.filter(k=>Math.max(a[k*4],a[k*4+1],a[k*4+2])<=239).length<.87*perimeter.length)continue;
      if(best)return null;
      best=[l+2,t+2,r-1,z-1];
    }
    if(!best)return null;
    const [left,top,right,bottom]=best;
    return [left/xs,top/ys,(right-left)/xs,(bottom-top)/ys];
 }
 function help(e,b,ribbon) {
    const scope=e.closest('section,article,main,[role=main],[role=application]') || document.body;
    const label=clip(e.getAttribute('aria-label') || e.getAttribute('title'));
    if (danger.test(label)) return false;
    const candidates=[...scope.querySelectorAll('button,[role=button],[role=radio],input[type=radio],label,legend,h1,h2,h3,p')].slice(0,72);
    let painted=false, directed=false, headed=false;
    for(const c of candidates) {
      if (!visible(c) || c.closest('nav,footer,[role=navigation],pre,code')) continue;
      const r=c.getBoundingClientRect();
      if (r.right < b.x-300 || r.left > b.right+300 || r.bottom < b.y-190 || r.top > b.bottom+190) continue;
      const hit=document.elementFromPoint(Math.max(1,Math.min(innerWidth-2,r.x+r.width/2)),
                                          Math.max(1,Math.min(innerHeight-2,r.y+r.height/2)));
      if (!hit || (hit!==c && !c.contains(hit))) continue;
      const shown=clip(c.innerText), name=shown || clip(c.getAttribute('aria-label') || c.getAttribute('title'));
      if (danger.test(name)) continue;
      if (c.matches('button,[role=button],[role=radio],input[type=radio],label') &&
          !c.disabled && c.getAttribute('aria-disabled')!=='true' && tool.test(name)) painted=true;
      if (instruction.test(shown)) directed=true;
      if (c.matches('h1,h2,h3,legend') && /\b(?:drawing|painting|sketch ?pad|paint ?pad|draw ?pad|whiteboard|handwriting)\b|画板|畫板|绘画|繪畫|手写板|手寫板/i.test(shown)) headed=true;
    }
    return directed || painted || (headed && getComputedStyle(e).cursor==='crosshair') || (skill.test(label) && candidates.some(c=>visible(c) &&
      c.matches('h1,h2,h3,legend') && skill.test(clip(c.innerText)) && !danger.test(clip(c.innerText)) &&
      Math.abs(c.getBoundingClientRect().bottom-b.y)<155)) || !!ribbon || visibleBrushRail(e,b);
 }
 let result=[];
 for (let i=0;i<cs.length;i++) {
    const c=cs[i], outer=c.getBoundingClientRect(), s=getComputedStyle(c);
    const inset=(d)=>parseFloat(s['padding'+d])+parseFloat(s['border'+d+'Width']);
    const [l,r,t,m]=['Left','Right','Top','Bottom'].map(inset);
    if ([l,r,t,m].some(k=>!Number.isFinite(k)||k<0||k>5)) continue;
    const b={x:outer.x+l,y:outer.y+t,width:outer.width-l-r,height:outer.height-t-m,
             right:outer.right-r,bottom:outer.bottom-m};
    if (!visible(c) || b.width<225 || b.height<145 || b.x<0 || b.y<0 ||
        b.right>innerWidth || b.bottom>innerHeight || !Number.isInteger(c.width) || !Number.isInteger(c.height) ||
        c.width<160 || c.height<100 || c.width>3840 || c.height>3000 || c.width*c.height>8500000 ||
        s.transform!=='none' || s.filter!=='none' || s.pointerEvents==='none' ||
        s.mixBlendMode!=='normal' || s.objectFit!=='fill' || Number(s.opacity)<.99) continue;
     const label=clip(c.getAttribute('aria-label') || c.getAttribute('title'));
     const ribbon=activeEditorRibbon(c,b,label);
     if (!help(c,b,ribbon)) continue;
     const physicalBox=[b.x,b.y,b.width,b.height], q={kind:'ink-canvas',key:'canvas-'+i+'-'+c.width+'x'+c.height,
              canvasIndex:i,box:physicalBox,size:[c.width,c.height],viewport:[innerWidth,innerHeight],grid:[PW,PH]};
     if (withPixels || ribbon) {
       try {
        // Only the detached sampler gets a new context; don't reset or initialize
        // the app canvas, draw into it, inspect its JS, or call its task methods.
        const copy=document.createElement('canvas');copy.width=PW;copy.height=PH;
        const g=copy.getContext('2d',{alpha:false,willReadFrequently:true});
        let backdrop='rgb(255,255,255)';
        for (let p=c;p;p=p.parentElement) {
          const base=getComputedStyle(p).backgroundColor;
          if (/^rgb\(\d{1,3},\s*\d{1,3},\s*\d{1,3}\)$/.test(base)) {backdrop=base;break;}
        }
         g.fillStyle=backdrop;g.fillRect(0,0,PW,PH);
         g.drawImage(c,0,0,PW,PH);
         const window=ribbon?paperWindow(b,g):null;
         if(window){
           const [x,y,w,h]=window;
           q.box=[b.x+x*b.width,b.y+y*b.height,w*b.width,h*b.height];
           q.physicalBox=physicalBox;
           q.cameraBasis='isolated-editor-sheet';
           if(withPixels){
             g.fillRect(0,0,PW,PH);
             g.drawImage(c,x*c.width,y*c.height,w*c.width,h*c.height,0,0,PW,PH);
           }
         }
         if(ribbon)q.ribbonStatus=ribbonStatus(ribbon);
         if(withPixels){
           const rgba=g.getImageData(0,0,PW,PH).data;
           let bytes='';
           for (let k=0;k<rgba.length;k+=4) bytes+=String.fromCharCode(rgba[k],rgba[k+1],rgba[k+2]);
           q.raster=btoa(bytes);
         }
       } catch (_) { continue; }
     }
     const [x,y,w,h]=q.box;
     if([[.22,.28],[.28,.35],[.34,.4],[.4,.44],[.43,.43],[.62,.74],[.67,.65],[.74,.59],[.79,.64],[.5,.5]]
        .some(([u,v])=>covered(c,x+w*u,y+h*v)))continue;
     result.push(q);
 }
 return result.length===1?result:[];
}
""".replace("__INK_WIDTH__",str(RW)).replace("__INK_HEIGHT__",str(RH))

HIT_JS = r"""
(a) => {
 if (!Array.isArray(a) || a.length<10 || a.length>24) return false;
 let [i,w,h,vw,vh,bx,by,bw,bh,...points]=a;
 const c=document.querySelectorAll('canvas')[i];
 if(!c || c.width!==w || c.height!==h || innerWidth!==vw || innerHeight!==vh ||
    window.visualViewport?.scale!==1) return false;
 const out=c.getBoundingClientRect(),s=getComputedStyle(c);
 const inset=(d)=>parseFloat(s['padding'+d])+parseFloat(s['border'+d+'Width']);
 const [l,r,t,b]=['Left','Right','Top','Bottom'].map(inset);
 const x0=out.x+l,y0=out.y+t,x1=out.right-r,y1=out.bottom-b;
 if (!([x0,y0,x1-x0,y1-y0].every((v,k)=>Number.isFinite(v)&&Math.abs(v-[bx,by,bw,bh][k])<=1)) ||
     x0<0 || y0<0 || x1>vw || y1>vh || s.transform!=='none' || s.pointerEvents==='none') return false;
 return points.every(([x,y])=>x>x0+1&&x<x1-1&&y>y0+1&&y<y1-1&&document.elementFromPoint(x,y)===c);
}
"""


class InkRejected(ValueError):
    """A native stroke target changed or cannot be operated safely."""


def observe(page):
    rows=page.evaluate(OBSERVE_JS,True)
    return rows if isinstance(rows,list) and len(rows)==1 and _raster(rows[0]) is not None else []


def candidate_rows(page):
    """Real visible canvas candidates; reserve 20000+ for indices if combined."""
    rows=observe(page)
    if not rows:return []
    c=rows[0]
    return [{'i':20000+c['canvasIndex'],'tag':'canvas','type':'canvas','form':False,
             'id':c['key'],'inkKey':c['key'],'canvasIndex':c['canvasIndex'],
             'label':'Drawing canvas','box':c['box'],'hint':'',
             **({k:c[k] for k in ('physicalBox','cameraBasis')} if c.get('cameraBasis') else {})}]


def _locate(page,row,value):
    seq=PATHS.get(value)
    if not seq or row.get('tag')!='canvas' or row.get('inkKey',row.get('id'))!=row.get('id'):
        raise InkRejected('unapproved_stroke_target')
    live=page.evaluate(OBSERVE_JS,False)
    if not isinstance(live,list) or len(live)!=1 or not _shape(live[0]):
        raise InkRejected('drawing_canvas_not_visible_or_unique')
    c=live[0]
    if (c['key']!=row.get('id') or not _near(c['box'],row.get('box')) or
            c.get('cameraBasis')!=row.get('cameraBasis') or
            c.get('cameraBasis') and not _near(c.get('physicalBox'),row.get('physicalBox'))):
        raise InkRejected('drawing_canvas_identity_changed')
    x,y,w,h=c['box']
    coarse=[(round(x+u*w,1),round(y+v*h,1)) for u,v in seq]
    track=[coarse[0]]
    # Check and dispatch each actual waypoint; do not depend on an opaque
    # multi-step mouse animation when a toolbar can appear during the stroke.
    for p,q in zip(coarse,coarse[1:]):
        track.extend((((p[0]+q[0])/2,(p[1]+q[1])/2),q))
    args=[c['canvasIndex'],*c['size'],*c['viewport'],*c.get('physicalBox',c['box'])]
    if not page.evaluate(HIT_JS,[*args,*track]):raise InkRejected('drawing_path_is_obstructed')
    return track,args

def _walk(page,args,track,reason):
    for i,p in enumerate(track[1:],1):
        if not page.evaluate(HIT_JS,[*args,track[i-1],p]):raise InkRejected(reason)
        page.mouse.move(*p)
        if i%2==0:page.wait_for_timeout(24)
    if not page.evaluate(HIT_JS,[*args,track[-1]]):raise InkRejected(reason)


def apply_ink(page,row,value):
    """One bounded low-risk drag using trusted native browser mouse inputs."""
    track,args=_locate(page,row,value)
    mouse=page.mouse
    mouse.move(*track[0])
    if not page.evaluate(HIT_JS,[*args,*track]):raise InkRejected('drawing_path_changed_on_hover')
    mouse.down(button='left')
    try:
        _walk(page,args,track,'drawing_path_moved_during_stroke')
    finally:
        mouse.up(button='left')
    return True


def hover_ink(page,row,value):
    """Traverse identical coordinates without pressing; timing mirrors treatment."""
    track,args=_locate(page,row,value)
    page.mouse.move(*track[0])
    _walk(page,args,track,'drawing_hover_path_moved')
    return True


def _near(a,b):
    return (isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)) and len(a)==len(b)==4
            and all(type(u) in (int,float) and type(v) in (int,float) and
                    math.isfinite(u) and math.isfinite(v) and abs(u-v)<=1 for u,v in zip(a,b)))


def _shape(r):
    if not isinstance(r,dict) or r.get('kind')!='ink-canvas':return False
    i=r.get('canvasIndex'); size=r.get('size'); view=r.get('viewport'); box=r.get('box')
    if (type(i) is not int or not 0<=i<12 or not isinstance(size,list) or len(size)!=2
        or any(type(v) is not int for v in size) or not 160<=size[0]<=3840 or not 100<=size[1]<=3000
        or size[0]*size[1]>8500000 or r.get('key')!=f'canvas-{i}-{size[0]}x{size[1]}'
        or not isinstance(view,list) or len(view)!=2 or any(type(v) is not int or not 640<=v<=2560 for v in view)
        or not _near(box,box)):return False
    x,y,w,h=box
    if not (225<=w<=view[0] and 145<=h<=view[1] and 0<=x<=view[0]-w and 0<=y<=view[1]-h):
        return False
    basis=r.get('cameraBasis')
    if basis is None:return 'physicalBox' not in r
    physical=r.get('physicalBox')
    if basis!='isolated-editor-sheet' or not _near(physical,physical):return False
    a,b,p,q=physical
    return 0<=a<x<x+w<a+p<=view[0] and 0<=b<y<y+h<b+q<=view[1]


def _raster(r):
    if (not _shape(r) or r.get('grid')!=[RW,RH] or not isinstance(r.get('raster'),str)
        or len(r['raster'])!=RASTER_B64_BYTES):return None
    try:
        b=base64.b64decode(r['raster'],validate=True)
        return b if len(b)==RW*RH*3 else None
    except (ValueError,binascii.Error):
        return None


def _record(rows,key):
    if not isinstance(rows,list) or len(rows)>90:return None
    matches=[r for r in rows if isinstance(r,dict) and r.get('kind')=='ink-canvas']
    return matches[0] if len(matches)==1 and matches[0].get('key')==key and _shape(matches[0]) else None


def state_at(records,surface):
    if (surface or {}).get('scope')!=SCOPE:return None
    r=_record(records,surface.get('key'))
    data=_raster(r)
    return _fingerprint(data,ALL_TUBES) if data is not None else None


def _dist_sq(x,y,a,b):
    ax,ay=a;bx,by=b
    fx,fy=bx-ax,by-ay
    k=max(0.,min(1.,((x-ax)*fx+(y-ay)*fy)/(fx*fx+fy*fy)))
    return (x-ax-k*fx)**2+(y-ay-k*fy)**2


def _tube(value):
    p=[(x*RW,y*RH) for x,y in PATHS[value]]
    pairs=list(zip(p,p[1:]))
    segments=[set() for _ in pairs]
    radius=3.2*RW/96
    # Avoid work outside the mathematical envelope of the fixed path.
    left=max(0,math.floor(min(x for x,_ in p)-radius))
    right=min(RW,math.ceil(max(x for x,_ in p)+radius)+1)
    top=max(0,math.floor(min(y for _,y in p)-radius))
    bottom=min(RH,math.ceil(max(y for _,y in p)+radius)+1)
    for y in range(top,bottom):
        for x in range(left,right):
            s,d=min(enumerate(_dist_sq(x+.5,y+.5,a,b) for a,b in pairs),key=lambda z:z[1])
            if d<=radius**2:segments[s].add(y*RW+x)
    return segments


TUBES={value:_tube(value) for value in VALUES}
PATH_PIXELS={value:set.union(*TUBES[value]) for value in VALUES}
ALL_TUBES=set.union(*PATH_PIXELS.values())


def _halo(tube,margin):
    return {y*RW+x for i in tube for x in range(max(0,i%RW-margin),min(RW,i%RW+margin+1))
                    for y in range(max(0,i//RW-margin),min(RH,i//RW+margin+1))}


NATIVE_HALO={p:_halo(tube,2)-ALL_TUBES for p,tube in PATH_PIXELS.items()}
JPEG_HALO={p:_halo(tube,4)-ALL_TUBES for p,tube in PATH_PIXELS.items()}


def _fingerprint(data,tube):
    return hashlib.sha256(b''.join(data[i*3:i*3+3] for i in sorted(tube))).hexdigest()


def mark_at(records,surface):
    value=(surface or {}).get('inkPath')
    if value not in PATHS or surface.get('scope')!=SCOPE:return None
    r=_record(records,surface.get('key'))
    data=_raster(r)
    return _fingerprint(data,PATH_PIXELS[value]) if data is not None else None


def _delta(a,b,i):
    p=i*3
    return tuple(b[p+k]-a[p+k] for k in range(3))


def _mag(d):
    return max(abs(v) for v in d)


def _like(a,b):
    return sum(x*y for x,y in zip(a,b)) >= .48*math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))


def _difference(a,b,bar):
    return {i:d for i in range(len(a)//3) if _mag(d:=_delta(a,b,i))>=bar}


def _local_hover(phases,w,h):
    ids=set().union(*(set(d) for d in phases))
    if not ids:return True
    xs=[i%w for i in ids];ys=[i//w for i in ids]
    dx=max(xs)-min(xs)+1;dy=max(ys)-min(ys)+1
    return (len(ids)<=max(3,int(.009*w*h)) and
            (dx<=.25*w and dy<=.11*h or dx<=.11*w and dy<=.25*h))


def _unexplained(actual,control,ignore=(),error=18):
    # An offset or a merely similar bounding box is not sufficient. The
    # same sample must have changed in the same observed control phase.
    return {i for i,delta in actual.items() if i not in ignore and not (
           i in control and _like(delta,control[i]) and
           max(abs(a-b) for a,b in zip(delta,control[i]))<=error)}


def _phases(states,cut):
    return [_difference(states[0],states[k],cut) for k in (1,2)]




_SHAPE_JACCARD=.57
_COLOR_COS=.78


def _pixels(raw,mask):
    return b''.join(raw[i*3:i*3+3] for i in sorted(mask))


def _profile(before,after,mask):
    return {i:v for i in mask if _mag(v:=_delta(before,after,i))>=24}


def _coherent(a,b):
    ma,mb=_mag(a),_mag(b)
    if not (ma and mb and min(ma,mb)>=.44*max(ma,mb)):return False
    return sum(x*y for x,y in zip(a,b))>=_COLOR_COS*math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))


def _same_stroke(a,b,path,jaccard=_SHAPE_JACCARD):
    tube=PATH_PIXELS[path]
    if any(not 11<=len(table)<=len(tube)*.84 or any(not(set(table)&span) for span in TUBES[path])
           for table in (a,b)):
        return set(),0.
    shared=set(a)&set(b)
    agreement=len(shared)/max(1,len(set(a)|set(b)))
    if agreement<jaccard:return set(),agreement
    core={i for i in shared if _coherent(a[i],b[i])}
    if len(core)<max(11,.75*len(shared)) or any(not (core&span) for span in TUBES[path]):
        return set(),agreement
    return core,agreement


def _geometry_matches(record,surface):
    return (record.get('key')==surface.get('key') and record.get('viewport')==surface.get('viewport')
            and _near(record.get('box'),surface.get('box'))
            and record.get('cameraBasis')==surface.get('cameraBasis')
            and (not surface.get('cameraBasis') or _near(record.get('physicalBox'),surface.get('physicalBox'))))


def _shape_template(surface):
    if not isinstance(surface,dict) or surface.get('kind')!='ink-canvas' or surface.get('inkPath') not in VALUES:
        return None
    ink_path=surface['inkPath'];tube=PATH_PIXELS[ink_path]
    d=surface.get('shapeTemplate')
    if (surface.get('scope')!=SCOPE or not isinstance(d,dict)
        or d.get('schema')!=SHAPE_VERSION or d.get('grid')!=[RW,RH]):return None
    initial,support,cap=(d.get(k) for k in ('initial','support','maxSupport'))
    if (not isinstance(initial,str) or len(initial)!=4*len(tube) or not isinstance(support,list) or type(cap) is not int
        or not 11<=len(support)<=cap<=len(tube)*.84):return None
    try:before=base64.b64decode(initial,validate=True)
    except (ValueError,binascii.Error):return None
    if len(before)!=3*len(tube) or hashlib.sha256(before).hexdigest()!=surface.get('markBeforeSig'):return None
    changes={}
    for p in support:
        if (not isinstance(p,list) or len(p)!=4 or any(type(v) is not int for v in p) or p[0] not in tube
            or p[0] in changes or any(not -255<=k<=255 for k in p[1:]) or _mag(p[1:])<22):
            return None
        changes[p[0]]=tuple(p[1:])
    return ink_path,before,changes,cap


def _matches_pixels(data,surface):
    record=_shape_template(surface)
    if record is None or data is None:return False
    path,before,expected,cap=record
    current={}
    for start,i in enumerate(sorted(PATH_PIXELS[path])):
        raw=i*3;k=start*3
        v=tuple(data[raw+j]-before[k+j] for j in range(3))
        if _mag(v)>=24:current[i]=v
    if len(current)>cap*1.32:return False
    core,_=_same_stroke(current,expected,path)
    return bool(core and len(core)>=.72*len(expected))


def state_matches(records,surface):
    """Does a new native raster preserve this bounded brush result? Not exact bytes."""
    if not isinstance(surface,dict):return False
    r=_record(records,surface.get('key'))
    return bool(r and _geometry_matches(r,surface) and _matches_pixels(_raster(r),surface))


def compatible(first,second):
    """Are two witnessed templates allowed to describe the same observed stroke?"""
    a,b=_shape_template(first),_shape_template(second)
    if not a or not b or a[:2]!=b[:2] or not _geometry_matches(first,second):return False
    cores,_=_same_stroke(a[2],b[2],a[0])
    return bool(cores and len(cores)>=.64*max(len(a[2]),len(b[2])))


def _screens(run,box,view):
    from PIL import Image
    shots=run.get('frames')
    if not isinstance(shots,list) or len(shots)!=3:return None
    x,y,w,h=box
    crop=(round(x),round(y),round(x+w),round(y+h))
    output=[]
    for frame in shots:
        if not isinstance(frame,(list,tuple)) or len(frame)<2:return None
        raw=frame[1]
        if not isinstance(raw,bytes) or len(raw)>3_500_000:return None
        with Image.open(io.BytesIO(raw)) as im:
            if im.size!=tuple(view):return None
            im=im.convert('RGB')
            output.append((im.crop(crop).resize((RW,RH),Image.Resampling.BILINEAR).tobytes(),
                           im.resize((320,200),Image.Resampling.BILINEAR).tobytes()))
    return output


def _outside_canvas(shots,shape):
    x,y,w,h,vw,vh=shape
    x0=max(0,math.floor(x*320/vw)-1); x1=min(320,math.ceil((x+w)*320/vw)+1)
    y0=max(0,math.floor(y*200/vh)-1); y1=min(200,math.ceil((y+h)*200/vh)+1)
    return [{i:d for i,d in phase.items() if not(x0<=i%320<x1 and y0<=i//320<y1)}
            for phase in _phases([f[1] for f in shots],36)]


def _ribbon_enablement(sequences,canvas,view):
    # A native brush may enable its original Undo/Select all on any new
    # object. Ignore only those exact original button rectangles when both
    # positive runs made the same still-visible disabled→enabled transition,
    # and even the last hover frame stayed disabled.
    x,y,w,h=canvas
    vw,vh=view
    patches=[]
    for name in ('Undo','Select all'):
        readings=[]
        for seq in sequences:
            for frame in seq:
                found=[q for q in frame if isinstance(q,dict) and q.get('name')==name] if isinstance(frame,list) else []
                readings.append(found[0] if len(found)==1 else None)
        if len(readings)!=9 or not all(readings):continue
        first=readings[0];box=first.get('box')
        if not _near(box,box) or not isinstance(first.get('key'),str) or not first['key']:continue
        a,b,p,q=box
        if not (0<=a<a+p<=vw and 0<=b<b+q<=y and 15<=p<=72 and 14<=q<=64):continue
        expected=(True,True,True,True,False,False,True,False,False)
        if any(t.get('key')!=first['key'] or not _near(box,t.get('box')) or t.get('disabled') is not e
               for t,e in zip(readings,expected)):continue
        left=max(0,math.floor(a*320/vw)-1);right=min(320,math.ceil((a+p)*320/vw)+1)
        top=max(0,math.floor(b*200/vh)-1);bottom=min(200,math.ceil((b+q)*200/vh)+1)
        patches.append({u+320*v for v in range(top,bottom) for u in range(left,right)})
    return tuple(patches)


def verify(negative,one,two,plan,*,prior=None):
    """Require repeatable native raster and visible screenshot changes on the same drag path."""
    if not isinstance(plan,list) or len(plan)!=1:return None,0
    step=plan[0]
    if not isinstance(step,dict) or step.get('op')!='ink' or step.get('value') not in PATHS:return None,0
    row=step.get('row')
    if not isinstance(row,dict) or row.get('tag')!='canvas' or row.get('inkKey',row.get('id'))!=row.get('id'):
        return None,0
    path=step['value'];key=row.get('id');ref=None; captures=[]; ribbon_sequences=[]
    for run in (negative,one,two):
        states=run.get('surfaces')
        if not isinstance(states,list) or len(states)!=3:return None,0
        records=[_record(r,key) for r in states]
        if any(r is None for r in records):return None,0
        native=[_raster(r) for r in records]
        if any(b is None for b in native):return None,0
        ref=ref or records[0]
        if (not _near(ref['box'],row.get('box')) or ref.get('cameraBasis')!=row.get('cameraBasis') or
                ref.get('cameraBasis') and not _near(ref.get('physicalBox'),row.get('physicalBox')) or
                any(not _geometry_matches(r,ref) or r['size']!=ref['size'] for r in records)):
            return None,0
        try:video=_screens(run,ref['box'],ref['viewport'])
        except (ImportError,OSError,ValueError,OverflowError):return None,0
        if video is None:return None,0
        captures.append((native,video))
        ribbon_sequences.append([frame.get('ribbonStatus',[]) for frame in records])
    n,a,b=(r[0] for r in captures)
    tube=PATH_PIXELS[path];other=ALL_TUBES-tube
    # Negative and every repeat must keep their own other lane byte exact.
    # The new lane always starts from exactly the same native raster across
    # cold starts, and each treatment must settle to the same raster it painted.
    for run in (n,a,b):
        if any(_fingerprint(run[i],other)!=_fingerprint(run[0],other) for i in (1,2)):
            return None,0
    ns,as_,bs=([_fingerprint(frame,tube) for frame in run] for run in (n,a,b))
    if not (ns[0]==ns[1]==ns[2]==as_[0]==bs[0] and as_[1]==as_[2] and bs[1]==bs[2] and as_[0]!=as_[2] and bs[0]!=bs[2]):
        return None,0
    prior_stated=isinstance(prior,dict)
    if prior_stated and (prior.get('key')!=key or prior.get('inkPath') not in VALUES or prior.get('inkPath')==path):
        return None,0
    if not (_fingerprint(n[0],other)==_fingerprint(a[0],other)==_fingerprint(b[0],other)) or prior_stated:
        if not prior_stated or not _geometry_matches(ref,prior) or not all(
            _matches_pixels(src[0],prior) for src in (n,a,b)):
            return None,0
    if any(set(_difference(n[0],source[0],24))-ALL_TUBES for source in (a,b)):
        return None,0
    native_control=_phases(n,24)
    if not _local_hover(native_control,RW,RH):return None,0
    ap,bp=(_profile(source[0],source[2],tube) for source in (a,b))
    core,agreement=_same_stroke(ap,bp,path)
    if not core:return None,len(set(ap)&set(bp))
    for source,interest in ((a,ap),(b,bp)):
        for pos,neg in zip(_phases(source,24),native_control):
            extra=_unexplained(pos,neg,ALL_TUBES)
            if len(extra)>max(2,len(interest)//14) or not extra<=NATIVE_HALO[path]:
                return None,len(core)
    control_shots=captures[0][1]
    screen_control=_phases([f[0] for f in control_shots],18)
    if any(set(phase)&ALL_TUBES for phase in screen_control) or not _local_hover(screen_control,RW,RH):
        return None,0
    marks=set(core)
    x,y,w,h=ref['box'];vw,vh=ref['viewport']
    outer_control=_outside_canvas(control_shots,(x,y,w,h,vw,vh))
    if not _local_hover(outer_control,320,200):return None,0
    allowed=()
    if ref.get('cameraBasis')=='isolated-editor-sheet':
        allowed=_ribbon_enablement(ribbon_sequences,ref['physicalBox'],ref['viewport'])
    for (_,frames),own in zip(captures[1:],(ap,bp)):
        earlier,settled=_phases([f[0] for f in frames],18)
        if any(set(pos)&other for pos in (earlier,settled)):return None,0
        for pos,neg in zip((earlier,settled),screen_control):
            extra=_unexplained(pos,neg,ALL_TUBES,error=22)
            if len(extra)>max(12,len(own)//3) or not extra<=JPEG_HALO[path]:
                return None,0
        outer=_outside_canvas(frames,(x,y,w,h,vw,vh))
        for pos,neg in zip(outer,outer_control):
            extra=_unexplained(pos,neg,error=22)
            if extra and not (len(extra)<=30 and extra<=set().union(*allowed) and
                              all(len(extra&patch)<=17 for patch in allowed)):
                return None,0
        marks&={i for i in marks if i in earlier and i in settled and
                _like(own[i],earlier[i]) and _like(earlier[i],settled[i])}
    if len(marks)<max(9,.48*max(len(ap),len(bp))) or sum(bool(marks&s) for s in TUBES[path])<5:
        return None,len(marks)
    left=max(0,min(i%RW for i in marks)-2);right=min(RW,max(i%RW for i in marks)+3)
    top=max(0,min(i//RW for i in marks)-2);bottom=min(RH,max(i//RW for i in marks)+3)
    roi=[(x+w*(left+right)/(2*RW))/vw,(y+h*(top+bottom)/(2*RH))/vh,
         w*(right-left)/RW/vw,h*(bottom-top)/RH/vh]
    surface={'kind':'ink-canvas','key':key,'inkPath':path,'beforeSig':_fingerprint(a[0],ALL_TUBES),
             'afterSig':_fingerprint(a[2],ALL_TUBES),'scope':SCOPE,
             'markBeforeSig':as_[0],'markAfterSig':as_[2],'box':ref['box'],'viewport':ref['viewport'],
             'shapeTemplate':{'schema':SHAPE_VERSION,'grid':[RW,RH],'initial':base64.b64encode(_pixels(a[0],tube)).decode('ascii'),
                              'support':[[i,*[round((u+v)/2) for u,v in zip(ap[i],bp[i])]] for i in sorted(core)],
                              'maxSupport':max(len(ap),len(bp))}}
    if ref.get('cameraBasis'):
        surface.update(cameraBasis=ref['cameraBasis'],physicalBox=ref['physicalBox'])
    return {'matched':[CLAIMS[path]],'visibleResult':CLAIMS[path],'resultIsLiteralText':False,
            'surface':surface,'region':roi,'effect':roi,'targetROI':roi,'resultROI':roi,'pixels':len(marks),
            'independentReplays':2,'hoverUnchanged':True,'nativeStrokeJaccard':round(agreement,4),
            'sameDirectionNativeSamples':len(core)},len(marks)
