const ctx=C;
// The same local-to-source affine transform drives the crop, pointer and annotations.
function locate(s,t){
 const i=Math.round(t*30);
 return s.events.findIndex(e=>i>=e.begin && i<e.stop)
}
function layer(s,t,id){
 const rows=s.layers[locate(s,t)]||[];
 return rows.find(x=>x[0]===id)?.slice(3)||null
}
function sourcePointer(e,index){
 let x=e.x,y=e.y,lag=null;
 for(const [i,px,py,dt] of e.pointerPath||[]){
   if(i>index)break;
   x=px;y=py;lag=dt
 }
 return [x,y,lag]
}
function panel(s,t,box,dest,r=0,pointer=true,overlay=null){
 let [sx,sy,sw,sh]=box,[x,y,w,h]=dest;
 if(![sx,sy,sw,sh,x,y,w,h,r].every(Number.isFinite))throw Error("invalid geometry");
 if(w<=0||h<=0||sw<=0||sh<=0)return;
 let k=Math.max(w/sw,h/sh);
 let dx=x+w*.5-k*(sx+sw*.5),dy=y+h*.5-k*(sy+sh*.5);
 C.save();rect(x,y,w,h,null,r);C.clip();
 C.translate(dx,dy);C.scale(k,k);
 let bounds=[(x-dx)/k,(y-dy)/k,w/k,h/k];
 image(...bounds,...bounds);
 const tr=C.getTransform(),scale=1920/out.width;
 const project=(a,b)=>[(tr.a*a+tr.c*b+tr.e)*scale,(tr.b*a+tr.d*b+tr.f)*scale];
 let ei=locate(s,t),e=s.events[ei];
 if(e)marks.push({projection:e.id,crop:bounds,frame:serial,
    matrix:[tr.a,tr.b,tr.c,tr.d,tr.e,tr.f].map(n=>n*scale)});
 if(overlay)overlay(e,project);
 if(pointer&&e&&Number.isFinite(e.x)&&
    (e.op!=="drag"||(e.pointerPath?.length&&serial<(e.cancelFrame??Infinity)))){
   let age=t-e.time;
   const [X,Y,lag]=sourcePointer(e,serial);
   marks.push({id:e.id,point:project(X,Y),source:[X,Y],lag,frame:serial,crop:bounds,inside:X>=bounds[0]&&Y>=bounds[1]&&X<=bounds[0]+bounds[2]&&Y<=bounds[1]+bounds[3]});
   if(X>=bounds[0]&&Y>=bounds[1]&&X<=bounds[0]+bounds[2]&&Y<=bounds[1]+bounds[3])cursor(t,X,Y,age,1.04/k);
 }
 C.restore()
}
function live(s,t,zoom=1,margin=0,radius=0){
 const i=locate(s,t),e=s.events[i];
 let b=e?.changed||[];
 let ax=Number.isFinite(e?.x)?e.x:b.length?(b[0]+b[2])/2:768;
 let ay=Number.isFinite(e?.y)?e.y:b.length?(b[1]+b[3])/2:432;
 let z=clamp(zoom,1,5),w=1536/z,h=864/z;
 panel(s,t,[clamp(ax-w/2,0,1536-w),clamp(ay-h/2,0,864-h),w,h],[margin,margin*9/16,W-2*margin,H-margin*9/8],radius)
}
const titleSegments=new Intl.Segmenter('und',{granularity:'grapheme'});
const latinToken=/^[\p{Script=Latin}\p{Number}\p{Mark}._+-]+$/u;
function titleRuns(str){
 const groups=[];
 for(const {segment} of titleSegments.segment(String(str))){
   if(groups.length && latinToken.test(segment) && latinToken.test(groups.at(-1)))groups[groups.length-1]+=segment;
   else groups.push(segment)
 }
 return groups
}
function titleLayout(str,size,weight){
 const mixed=/\p{Script=Han}/u.test(str);
 let width=0;
 const runs=titleRuns(str).map((text,index,all)=>{
   const prev=all[index-1]||'';
   if((latinToken.test(prev) && /\p{Script=Han}/u.test(text)) ||
      (latinToken.test(text) && /\p{Script=Han}/u.test(prev)))width+=size*.19;
   const em=mixed && latinToken.test(text)?size*1.06:size;
   const advance=displayFont(text,em,weight);
   const trim=/^[，。、；：！？]$/.test(text)?advance*.32:0;
   const x=width+advance/2-(/^[。、]$/.test(text)?0:trim*.35);
   width+=advance-trim;
   return {text,em,x,advance}
 });
 return {runs,width}
}
function titleWidth(str,size,weight){
 return titleLayout(str,size,weight).width
}
function kinetic(str,x,y,size,ink,u,travel=90,stagger=.36,weight=800){
 C.save();
 const {runs,width}=titleLayout(str,size,weight);
 for(let j=0;j<runs.length;j++){
  const {text,em,x:centre,advance}=runs[j];
  const p=clamp((u-stagger*j/runs.length)/(1-stagger)),d=1-ease(p);
  if(text.trim())local(x+centre-width/2,y+travel*d,1-d*.2,d*.08,
    ()=>type(text,0,0,em,ink,weight,'center',Math.max(1820,advance)),p*3);
 }
 C.restore()
}
function reveal(x,y,r,draw){
 C.save();C.beginPath();C.arc(x,y,Math.max(.0001,r),0,TAU);C.clip();draw();C.restore()
}
function aperture(e){
 let [a,b,c,d]=e.changed||[];
 const has=Number.isFinite(e.x)&&Number.isFinite(e.y);
 if(has&&e.op==='drag'&&Number.isFinite(e.x2)){
   // A status log below the drop target must not pull the camera away from the gesture.
   const dx=Math.abs(e.x2-e.x),dy=Math.abs(e.y2-e.y);
   const mx=Math.min(355,185+dx*.35),my=Math.min(235,110+dy*.44);
   a=Math.max(0,Math.min(e.x,e.x2)-mx);c=Math.min(1536,Math.max(e.x,e.x2)+mx);
   b=Math.max(0,Math.min(e.y,e.y2)-my);d=Math.min(864,Math.max(e.y,e.y2)+my);
 }
 if(!Number.isFinite(a)){
  if(!has)return [0,0,1536,864];
  a=e.x-225;b=e.y-120;c=e.x+225;d=e.y+120;
 }
 if(has){
  a=Math.min(a,e.x,e.x2??e.x);b=Math.min(b,e.y,e.y2??e.y);
  c=Math.max(c,e.x,e.x2??e.x);d=Math.max(d,e.y,e.y2??e.y)
 }
 let w=clamp(c-a+116,440,1536),h=clamp(d-b+120,216,864);
 return [clamp((a+c-w)/2,0,1536-w),clamp((b+d-h)/2,0,864-h),w,h]
}
function photograph(s,t,x=130,y=90,w=1660,h=900,zoom=1,angle=0,r=25){
 const j=locate(s,t),e=s.events[j];if(!e)return;
 let box=aperture(e);
 const previous=s.events[j-1];
 if(previous)box=box.map((v,k)=>mix(aperture(previous)[k],v,ramp(e.begin/30,e.time,t)));
 let [l,top,bw,bh]=box;
 let target=clamp(w/h,1,2.3);
 let sw=Math.min(1536,Math.max(bw,bh*target)),sh=Math.min(864,Math.max(bh,bw/target));
 const z=clamp(zoom,1,1.6);
 const ratio=Math.min(w/sw,h/sh);
 const width=sw*ratio,height=sh*ratio;
 const src=[clamp(l+bw/2-sw/(2*z),0,1536-sw/z),clamp(top+bh/2-sh/(2*z),0,864-sh/z),sw/z,sh/z];
 local(x+w/2,y+h/2,1,angle,()=>{
    C.save();C.shadowColor='rgba(10,6,33,.24)';C.shadowBlur=58;C.shadowOffsetY=28;
    rect(-width/2,-height/2,width,height,'white',r);C.restore();
    panel(s,t,src,[-width/2,-height/2,width,height],r,true)
 });
}
function paint(t,D){
 const i=Math.round(t*30);
 const s=plan.scenes.find(s=>i>=s.start&&i<s.end);
 const u=(i-s.start)/(s.end-s.start);
 const beat=t*plan.bpm/60;
 const tr=plan.actorTracks?.find(a=>a.mode==="liveLift"&&a.start<=i&&i<=a.end);
 if(tr){
   const active=s.events[locate(s,t)];
   panel(s,t,[0,0,1536,864],[0,0,W,H],0,active?.id!==tr.event||i>=tr.land,
         (_,project)=>liftControl(i,tr,project));
   return
 }
 const patch=Object.hasOwn(overrides,s.id)?overrides[s.id]:sequence;
 patch(s,u,t,beat)
}


function studyImage(s,u,i,x,y,w,angle=0,opacity=1){
 const region=s.study?.boxes?.[i];
 if(!region||!Number.isInteger(i)||s.events.length||s.study.frame!==serial)
   throw Error("unavailable opening fragment");
 if(![x,y,w,angle,opacity].every(Number.isFinite)||w<=0)
   throw Error("invalid geometry study");
 if(opacity<=0)return;
 const h=w*region[3]/region[2];
 // Resolve screen-space crowding in a dense study after the initial camera move.
 // Work in output coordinates, then restore the artist's local transform.
 C.save();
 if(s.words && s.study.boxes.length>=6){
   const basis=C.getTransform(), q=basis.transformPoint({x,y});
   const unit=out.width/W, dx=q.x/unit-W/2, dy=q.y/unit-H/2;
   const length=Math.hypot(dx,dy)||1;
   const k=ramp(.05,.36,u)*(1-.22*ramp(.76,1,u));
   const squeeze=1-k*.34;
   const radius=Math.hypot(w,h)*Math.hypot(basis.a,basis.b)*.5/unit*squeeze;
   const edge=1/Math.max(1/620,Math.hypot(dx/length/620,dy/length/165));
   const push=k*Math.max(0,edge+radius-length);
   const px=dx/length*push,py=(dx===0&&dy===0?-1:dy/length)*push;
   C.setTransform(unit,0,0,unit,0,0);
   C.translate(q.x/unit+px,q.y/unit+py);C.scale(squeeze,squeeze);
   C.rotate(Math.atan2(basis.b,basis.a)+angle+.12*Math.sin(u*PI)*Math.sign(dx));
   const z=Math.hypot(basis.a,basis.b)/unit;
   C.scale(z,z);
   C.globalAlpha*=clamp(opacity)*(1-.22*k);
   image(...region,-w/2,-h/2,w,h);
 }else local(x,y,1,angle,()=>image(...region,-w/2,-h/2,w,h),opacity);
 C.restore();
 marks.push({fragment:i,sourceFrame:serial,illustrative:true})
}
