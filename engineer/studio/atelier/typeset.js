// Collect large title marks in screen coordinates. Preserve position and rotation
// unless separate phrases collide, then distribute the words along their shared baseline.
function titlePass(draw,s,u){
 if(s?.withdrawCopy){
   // A generated shot can draw words directly on the canvas, bypassing type().
   const fill=C.fillText,stroke=C.strokeText,count=glyphs.length;
   C.save();
   try{C.fillText=C.strokeText=()=>{};draw()}
   finally{C.fillText=fill;C.strokeText=stroke;glyphs.length=count;C.restore()}
   if(s.end===plan.frames){
     const pose=plan.treatments?.[s.id];
     C.save();C.shadowColor='rgba(0,0,0,.8)';C.shadowBlur=18;
     releaseMark(ramp(.05,.55,u),pose&&luminance(pose.base)>.7?'#141824':'#fff');
     C.restore()
   }
   return
 }
 const title=type, jobs=[], unit=out.width/W;
 type=function(str,x,y,size,ink,weight=800,align='center',width=1820){
   const m=C.getTransform(),p=m.transformPoint({x,y}),factor=Math.hypot(m.a,m.b)/unit;
   if(size*factor<82||align!=='center'||String(str).length<2)return title(...arguments);
   C.save(); displayFont(str,size,weight);
   const w=Math.min(width,C.measureText(String(str)).width)*factor;
   C.restore();
   jobs.push({m,args:[...arguments],alpha:C.globalAlpha,h:size*factor,w,x:p.x/unit,y:p.y/unit});
 };
 try{draw()}finally{type=title}
 const groups=[];
 for(const q of jobs){
   const g=groups.find(row=>row.some(j=>j.args[0]!==q.args[0]&&Math.abs(j.x-q.x)<(j.w+q.w)*.44&&Math.abs(j.y-q.y)<(j.h+q.h)*.45));
   if(g)g.push(q);else groups.push([q]);
 }
 for(const row of groups){
   const slot=j=>(j.w+Math.min(86,j.h*.42))*Math.sqrt(j.alpha);
   const length=row.reduce((a,q)=>a+slot(q),0);
   const k=Math.min(1,(W-130)/Math.max(1,length));
   let offset=(W-length*k)/2;
   for(const q of row){
     C.save();C.globalAlpha=q.alpha;
     if(row.length>1){
       const sz=k*Math.sqrt(q.alpha),w=slot(q)*k;
       C.setTransform(unit,0,0,unit,0,0);C.translate(offset+w/2,q.y);
       C.rotate(Math.atan2(q.m.b,q.m.a));C.scale(sz*Math.hypot(q.m.a,q.m.b)/unit,sz*Math.hypot(q.m.c,q.m.d)/unit);
       C.translate(-q.args[1],-q.args[2]);offset+=w;
     }else C.setTransform(q.m);
     title(...q.args);C.restore()
   }
 }
}
// A locked camera holds the framing, never the decoded source or the pointer.
// Share one view across consecutive locked actions in this scene.
function lockedView(s,index,paths){
 const fixed=i=>s.events[i] && paths[s.events[i].id]?.camera==="locked";
 let first=index,last=index;
 while(first>0 && fixed(first-1))first--;
 while(last+1<s.events.length && fixed(last+1))last++;
 let left=1536,top=864,right=0,bottom=0;
 function include(x,y,w=0,h=0){
   if(![x,y,w,h].every(Number.isFinite))return;
   left=Math.min(left,x);top=Math.min(top,y);
   right=Math.max(right,x+w);bottom=Math.max(bottom,y+h);
 }
 for(const e of s.events.slice(first,last+1)){
   if(e.bands?.length)for(const band of e.bands)include(...band);
   else include(...aperture(e));
   if(e.changed?.length===4){
     const [x,y,r,b]=e.changed;include(x,y,r-x,b-y);
   }
   include(e.x,e.y);include(e.x2,e.y2);
   for(const [,x,y] of e.pointerPath||[])include(x,y);
 }
 if(right<=left||bottom<=top)return [0,0,1536,864];
 const width=Math.min(1536,Math.max(480,right-left+112));
 const height=Math.min(864,Math.max(270,bottom-top+96));
 return [clamp((left+right-width)/2,0,1536-width),
         clamp((top+bottom-height)/2,0,864-height),width,height];
}
// Both projections sample the current native frame. Only the wide view owns input.
function landingPair(s,u,t,pose,copy,e){
 const bg=stageColor(pose),fg=luminance(bg)>.45?'#121522':'#fff';
 const sign=plan.typeMap?.[s.id]?.position==="bottom"?1:-1;
 const top=(H-648)/2+(copy?-sign*72:0);
 const x=clamp(e.x2-180,0,1536-360),y=clamp(e.y2-180,0,864-360);
 fill(bg);
 panel(s,t,[0,0,1536,864],[48,top,1152,648],0,true);
 panel(s,t,[x,y,360,360],[1224,top,648,648],0,false);
 liveLabel(s,u,t,copy,pose,fg,sign,0);
}
function pushFactor(e,t){
 const path=plan.paths?.[e.id];
 if(path?.camera!=="advance")return 1;
 const [start,end]=path.advance;
 const u=clamp((Math.round(t*30)-start)/(end-start));
 return mix(1/path.gain,1,u*u*(3-2*u));
}
function lockedRun(s,u,t,pose,copy,index){
 const box=lockedView(s,index,plan.paths);
 const end=s.end===plan.frames&&!s.attention?.readFrames;
 const text=end&&copy===plan.brand?'':copy;
 const sign=plan.typeMap?.[s.id]?.position==="bottom"?1:-1;
 // Leave 864 output pixels for an uncropped 1536 x 864 recording.
 const gutter=text?(s.attention?.readFrames?216:226):0;
 const room=H-gutter;
 const k=Math.min(W/box[2],room/box[3])*pushFactor(s.events[index],t);
 const w=box[2]*k,h=box[3]*k;
 const bg=stageColor(pose),fg=luminance(bg)>.45?'#121522':'#fff';
 fill(bg);
 panel(s,t,box,[(W-w)/2,(room-h)/2+(sign<0?gutter:0),w,h],0,true);
 const close=end?ramp(s.seconds-.91,s.seconds-.39,u*s.seconds):0;
 liveLabel(s,u,t,text,pose,fg,sign,close);
 if(close>0){
   C.save();C.globalAlpha=close;fill(bg);C.restore();
   releaseMark(close,fg);
 }
}
// Partition a moving shot into its media aperture and type-safe area.
// Coordinates are always in output space. Keep the authored timing and camera motion.
function composeLive(s,u,t,beat,D,draw) {
 const calls=[],words=[];
 const drawText=C.fillText,stroke=C.strokeText;
 const record=function(str,x,y){
   const m=C.getTransform(),p=m.transformPoint({x,y});
   words.push({x:p.x*W/out.width,y:p.y*W/out.width,alpha:C.globalAlpha,size:Math.hypot(m.a,m.b)*W/out.width*parseFloat(C.font.match(/[\d.]+(?=px)/)?.[0]||0)})
 };
 C.save();
 try{
   C.fillText=record;C.strokeText=record;
   D.take=(...args)=>calls.push(args);
   draw(s,u,t,beat,D)
 }finally{C.restore();C.fillText=drawText;C.strokeText=stroke}
 const text=String(s.words||'').trim();
 const last=s.end===plan.frames;
 const copy=last && !text.toLowerCase().includes(plan.brand.toLowerCase())?plan.brand:text;
 const a=calls.at(-1);
 if(!a)throw Error("missing live source");
 if(a.slice(0,7).some(n=>n!==undefined&&!Number.isFinite(n))||a[2]<=0||a[3]<=0)throw Error("invalid shot geometry");
 const pose=plan.treatments?.[s.id];
 const index=locate(s,t);
 if(s.attention?.landingDetail){
   if(!pose)throw Error("missing drag treatment");
   return landingPair(s,u,t,pose,copy,s.events[index]);
 }
 if(pose&&showSurface(s,u,t,beat,pose,a,copy))return;
 if(["locked","advance"].includes(plan.paths?.[s.events[index]?.id]?.camera)){
   if(!pose)throw Error("missing locked scene treatment");
   return lockedRun(s,u,t,pose,copy,index);
 }
 const safe=plan.typeMap?.[s.id]||{};
 const bottom=safe.position==='bottom';
 const size=copy?clamp((safe.size||100)*.72,64,104):0;
 const pad=copy?Math.min(188,size+60):0;
 const margin=bottom?0:pad;
 const room=H-pad;
 let [x=0,y=0,w=W,h=H,z=1,angle=0,r=0,focus]=a;
 if(![x,y,w,h,z,angle,r].every(Number.isFinite)||w<=0||h<=0)throw Error('invalid shot geometry');
 const e=s.events[locate(s,t)];
 if(!e)throw Error('missing capture clock');
 const clock=exposure(s,t,e);
 if(clock&&pose)return nativeRun(s,u,t,pose,e,a,copy,clock);
 const age=t-e.time,elapsed=(t-e.begin/30),length=(e.stop-e.begin)/30;
 const target=Number.isFinite(e.x)&&Number.isFinite(e.y);
 const manual=Array.isArray(focus)&&focus.length===3&&focus.every(Number.isFinite);
 const b=aperture(e);

 // Move from the action into its feedback in the same continuous source.
 const split=e.bands?.length===2;
 const root=split?e.bands[0]:b, result=split?e.bands[1]:b;
 const follow=ramp(length*.35,length*.35+Math.min(.42,length*.28),elapsed);
 const push=clamp(z,1,1.8);
 const fw=clamp(w,W*.68,W);
 const fh=clamp(h,room*.64,room);
 const ratio=fw/fh;
 const cx=clamp(x+w/2,fw/2,W-fw/2);
 const cy=margin+clamp((y+h/2)*room/H,fh/2,room-fh/2);
 const tilt=clamp(angle,-.034,.034);
 let sw=clamp(manual?focus[2]:Math.max(b[2],b[3]*ratio)/push,340,Math.min(1536,864*ratio));
 let sh=sw/ratio;
 let left=clamp((manual?focus[0]:b[0]+b[2]/2)-sw/2,0,1536-sw);
 let top=clamp((manual?focus[1]:b[1]+b[3]/2)-sh/2,0,864-sh);
 if(target&&age<.36){
   left=clamp(left,Math.max(0,e.x-sw*.91),Math.min(1536-sw,e.x-sw*.09));
   top=clamp(top,Math.max(0,e.y-sh*.89),Math.min(864-sh,e.y-sh*.11));
 }
 const region=follow<.5?root:result;
 const inFrame=region[0]>=left&&region[1]>=top&&region[0]+region[2]<=left+sw&&region[1]+region[3]<=top+sh;
 if(split&&(!manual||!inFrame||sw>region[2]*1.48)){
   // One moving aperture. Cut empty source space instead of panning the camera through blank rows.
   const k=mix(Math.min(fw/root[2],fh/root[3]),Math.min(fw/result[2],fh/result[3]),follow);
   const drive=ease(clamp(elapsed/length));
   const scale=k*mix(.89,.965,drive)*mix(.96,1.02,clamp((push-1)*1.4));
   const aw=scale*root[2],ah=scale*root[3],bh=scale*result[3];
   const cropH=mix(ah,bh,follow);
   const seam=-cropH/2+ah*(1-follow);
   local(cx,cy,1,tilt,()=>{
     C.save();rect(-aw/2,-cropH/2,aw,cropH,null,Math.min(32,Math.max(0,r)));C.clip();
     if(follow<1)panel(s,t,root,[-aw/2,seam-ah,aw,ah],0,target&&age<.36);
     if(follow>0)panel(s,t,result,[-aw/2,seam,aw,bh],0,false);
     C.restore()
   });
 }else{
   local(cx,cy,1,tilt,()=>{
     panel(s,t,[left,top,sw,sh],[-fw/2,-fh/2,fw,fh],Math.max(0,r),target&&age<.36);
   });
 }
 if(!copy||Math.round(t*30)<s.copyAt)return;
 const direction=bottom?1:-1;
 const y0=bottom?H-pad*.5:pad*.5;

 rect(0,bottom?H-pad:0,W,pad,'rgba(8,10,17,.88)');
 C.save();
 const titleAdvance=titleWidth(copy,size,800);
 const scale=Math.min(1,(W-182)/Math.max(1,titleAdvance));
 const enter=clamp((u*s.seconds-captionDelay(s))/.51),exit=last?0:ramp(s.seconds-.25,s.seconds,u*s.seconds);
 const slide=(1-ease(enter))*direction*34;
 const alignLeft=safe.align==='left',right=safe.align==='right';
 const tw=titleAdvance*scale;
 const x0=alignLeft?96+tw/2:right?W-96-tw/2:W/2;
 const rgb=(safe.ink||'#FFFFFF').match(/[0-9a-fA-F]{2}/g)?.map(x=>parseInt(x,16))||[255,255,255];
 const c=rgb[0]*.21+rgb[1]*.72+rgb[2]*.07<129?blendInk(safe.ink,'#ffffff',.48):safe.ink||'#fff';
 C.shadowColor='rgba(0,0,0,.8)';C.shadowBlur=14;
 local(x0,y0+slide,scale*(1-.05*exit),0,()=>{
   kinetic(copy,0,0,size,c,enter,28,.38,800)
 },1-exit);
 C.restore();
 marks.push({copy,source:'typeset',originalGlyphs:words.length,bounds:[x0-tw/2,y0-size/2,tw,size],aperture:[cx-fw/2,cy-fh/2,fw,fh]})
}
