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
 if(!a)return;
 const safe=plan.typeMap?.[s.id]||{};
 const bottom=safe.position==='bottom';
 const size=copy?clamp(safe.size||126,84,162):0;
 const pad=copy?size+108:0;
 const margin=bottom?0:pad;
 const room=H-pad;
 let [x=80,y=60,w=W-160,h=H-120,z=1,angle=0,r=25]=a;
 if(![x,y,w,h,z,angle,r].every(Number.isFinite))throw Error('invalid shot geometry');
 const ratio=Math.min(1.15,(W-68)/Math.max(1,w),(room-60)/Math.max(1,h));
 const fw=clamp(w*ratio,620,W-60),fh=clamp(h*ratio,360,room-52);
 const cx=clamp(x+w/2,fw/2+26,W-fw/2-26);
 const cy=margin+clamp((y+h/2)*room/H,fh/2+26,room-fh/2-26);
 const tilt=clamp(angle,-.045,.045);
 const e=s.events[locate(s,t)];
 if(e?.bands?.length===2){
   const [a,b]=e.bands;
   const separation=clamp(fh*.06,26,63);
   const k=Math.min(fw/Math.max(a[2],b[2]),(fh-separation)/(a[3]+b[3]));
   const total=k*(a[3]+b[3])+separation;
   const kick=1-ramp(0,.36,Math.max(0,t-e.time));
   function piece(src,y,offset,alpha) {
     const w=k*src[2],h=k*src[3];
     local(cx+offset,y,1,tilt*.44,()=>{
       C.save();C.shadowColor='#0005';C.shadowBlur=32;C.shadowOffsetY=14;
       rect(-w/2,-h/2,w,h,'#fff',r);C.restore();
       panel(s,t,src,[-w/2,-h/2,w,h],r,false);
     },alpha)
   }
   piece(a,cy-total/2+a[3]*k/2,-kick*27,1);
   piece(b,cy+total/2-b[3]*k/2,kick*27,1-.18*kick);
 }else photograph(s,t,cx-fw/2,cy-fh/2,fw,fh,z,tilt,r);
 if(!copy)return;
 const direction=bottom?1:-1;
 const y0=bottom?H-pad*.5:pad*.5;
 const tint=bottom?grad(0,H,0,H-pad,'rgba(5,7,19,.86)','rgba(5,7,19,0)'):grad(0,0,0,pad,'rgba(5,7,19,.86)','rgba(5,7,19,0)');
 rect(0,bottom?H-pad:0,W,pad,tint);
 C.save();
 C.font='800 '+size+'px Arial,"Noto Sans CJK SC",sans-serif';
 const scale=Math.min(1,(W-182)/Math.max(1,C.measureText(copy).width));
 const enter=clamp(u*s.seconds/.51),exit=last?0:ramp(s.seconds-.25,s.seconds,u*s.seconds);
 const slide=(1-ease(enter))*direction*34;
 const left=safe.align==='left',right=safe.align==='right';
 const tw=C.measureText(copy).width*scale;
 const x0=left?96+tw/2:right?W-96-tw/2:W/2;
 const c=safe.ink||'#FFF';
 C.shadowColor='rgba(0,0,0,.8)';C.shadowBlur=14;
 local(x0,y0+slide,scale*(1-.05*exit),0,()=>{
   kinetic(copy,0,0,size,c,enter,28,.38,800)
 },1-exit);
 C.restore();
 marks.push({copy,source:'typeset',originalGlyphs:words.length,bounds:[x0-tw/2,y0-size/2,tw,size],aperture:[cx-fw/2,cy-fh/2,fw,fh]})
}
