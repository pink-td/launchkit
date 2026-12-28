// Absolute-time camera animation. The source clock never depends on presentation time deltas.
function exposure(s,t,e){
 const m=plan.paths?.[e.id];if(!m)return null;
 const turn=m.turn/30,begin=e.begin/30,end=e.stop/30;
 const before=clamp((turn-begin)*.36,.09,.31),after=clamp((end-turn)*.33,.07,.34);
 const contact=Number.isFinite(e.x)?e.time:begin;
 const push=ramp(contact-.08,Math.min(turn,contact+.36),t);
 const pass=ramp(Math.max(contact+.02,turn-before),turn+after,t);
 const settle=ramp(turn,end,t);
 const [a,b,c]=m.poses;
 const pin=pass*pass*(3-2*pass);
 const ach=a.map((v,i)=>mix(v,b[i],push));
 return {turn,begin,end,before,after,pass,push,settle,ach,c,
   focus:ach.map((v,i)=>mix(v,c[i],pin)),shock:Math.exp(-Math.abs(t-turn)*13)}
}
function liveLabel(s,u,t,text,pose,baseInk,sign,close){
 if(!text || close>=1)return;
 const duration=s.seconds,elapsed=u*duration;
 const safe=plan.typeMap?.[s.id]||{};
 const size=clamp(165-Array.from(text).length*5.7,71,148);
 const h=clamp(.19+text.length*.105,.85,2.25);
 const alpha=(1-ramp(h,Math.min(h+.28,duration),elapsed))*(1-close);
 if(alpha<=0)return;
 C.save();C.font='800 '+size+'px Arial,"Noto Sans CJK SC",sans-serif';
 const tw=C.measureText(text).width;
 const scale=Math.min(1,1640/Math.max(1,tw));
 const y=sign<0?120:H-120;
 const dx=safe.align==='left'?128+tw*scale/2:safe.align==='right'?W-128-tw*scale/2:W/2;
 const enter=clamp((elapsed+.08)/.45);
 local(dx,y+sign*40*(1-alpha),scale,0,()=>{
    kinetic(text,0,0,size,baseInk,enter,-sign*68,.32,800)
 },alpha);
 C.restore()
}
function releaseMark(close,fg){
 if(close<=0)return;
 C.save();C.font='800 256px Arial,"Noto Sans CJK SC",sans-serif';
 const scale=Math.min(1,1580/Math.max(1,C.measureText(plan.brand).width));
 local(960,540,scale*(.79+.21*ease(close)),0,()=>kinetic(plan.brand,0,0,256,fg,close,115,.36,800),close);
 C.restore()
}
function actorSurface(s,u,t,pose,copy,e,clock,paint,fg,close,geometry){
 const atlas=plan.details?.[e.id];if(!atlas)return false;
 const {begin,end,turn,push,pass,settle,ach,c,shock}=clock;
 const [[input,ink],[result,line]]=atlas;
 const text=copy===plan.brand&&s.end===plan.frames?'':copy;
 const sign=(plan.typeMap?.[s.id]?.position==='bottom')?1:-1;
 const gutter=text?230*(1-ramp(clamp(.19+text.length*.105,.85,2.25),clamp(.19+text.length*.105,.85,2.25)+.32,u*s.seconds)):0;
 const top=sign===-1?gutter:0,room=H-gutter;
 const width=a=>a[2],height=a=>a[3];
 const focal=(b,w,h)=>Math.min(w/b[2],h/b[3]);
 const draw=(layer,b,cx,cy,k,alpha,hand=false)=>{
   if(alpha<.005||close>=1)return;
   const w=b[2]*k,h=b[3]*k;
   const raw=frame;
   C.save();C.globalAlpha=clamp(alpha*(1-close));
   frame=paint.sheet;
   try {panel(s,t,b,[cx-w/2,cy-h/2,w,h],0,hand)}
   finally{frame=raw;C.restore()}
   marks.push({event:e.id,layer,rect:[cx-w/2,cy-h/2,w,h],weight:alpha});
 };
 const tool=Number.isFinite(e.x)&&Number.isFinite(e.y);
 const lift=clamp((t-begin)/Math.max(.01,turn-begin));
 const z0=clamp(geometry[4]||1,1,1.55);
 const style=pose.treatment;
 const hx=clamp(ach[0]+(clamp((geometry[0]+geometry[2]/2)/W)-.5)*.31,.2,.8);
 const hy=clamp(ach[1],.18,.82);
 const size=focal(input,clamp(ach[2]*1.18,.75,.91)*W,.78*room);
 const locked=plan.sync.includes(e.id);
 const realPress=tool&&e.x>=input[0]&&e.x<=input[0]+input[2]&&e.y>=input[1]&&e.y<=input[1]+input[3];
 const impulse=realPress?1-ramp(.04,Math.max(.18,Math.min(.48,turn-e.time)),t-e.time):0;
 const velocity=clamp((t-begin)*4.7);
 const travel=clamp((end-begin)*.15,.06,.25);
 const magnification=(1+travel*ease(lift))*(1+.14*(z0-1));
 let scale=size*mix(.91,1.03,ease(velocity))*(1+.03*shock);
 if(realPress)scale=mix(scale,Math.min(7.4,size*1.92),impulse);
 else scale*=magnification;
 const keep=locked && turn-begin>.24 && end-turn>.42;
 if(e.splitBySpace){
   // Keep motion visible during contact. Both regions come from the same decoded instant.
   const aim=realPress?(e.x-input[0])/input[2]:.5;
   const k0=Math.min(6.6,W*.86/input[2],room*.26/input[3]);
   const k1=Math.min(4.25,W*(keep?.53:.4)/input[2],room*.154/input[3]);
   const k=mix(k0,k1,pass)*(1-.067*shock);
   const x=mix(W*.5,W*clamp(c[0],.38,.62),pass);
   const y=top+room*mix(.37,.23,pass);
   draw('input',input,x,y,k,1-.26*pass,realPress&&t-e.time<.29);
   const wide=result[2]/result[3];
   const focus=clamp(mix(aim,c[0],ease(settle)),.12,.88);
   const whole=Math.min(W*.93/result[2],room*.54/result[3]);
   const detail=Math.min(6.2,whole*clamp(wide*.24,1,2.35),room*.43/result[3]);
   const reveal=ramp(begin,Math.max(turn+.04,begin+.23),t);
   const zoom=mix(detail,whole,settle)*(.91+.09*reveal+.032*shock);
   const rx=W/2+(result[2]*zoom-W)*(.5-focus);
   const ry=top+room*(.67+.11*(1-reveal)-.056*settle);
   draw('result',result,rx,ry,zoom,.75+.25*reveal);
   liveLabel(s,u,t,text,pose,fg,sign,close);
   releaseMark(close,fg);
   return true;
 }
 const parity=pose.x<.5?-1:1;
 const center=(origin,span,margin,world)=>margin+span*.5+origin*(world-span-2*margin);
 const ax=center(hx,width(input)*scale,62,W),ay=top+center(hy,height(input)*scale,44,room);
 const clickX=clamp(pose.x,.25,.75)*W+(input[0]+input[2]/2-e.x)*scale;
 const clickY=top+room*.46+(input[1]+input[3]/2-e.y)*scale;
 const fromX=realPress?mix(ax,clickX,impulse):ax;
 const fromY=realPress?mix(ay,clickY,impulse):ay;
 const compact=keep&&ink&&ink[2]>48&&ink[3]>10;
 const folded=compact?input.map((v,i)=>mix(v,ink[i],ramp(.04,.96,pass))):input;
 const full=keep?Math.min(7.2,focal(folded,.83*W,.337*room)):scale;
 const destX=center(ach[0],folded[2]*full,68,W);
 const destY=top+.25*room;
 const slide=pass*pass;
 const k=mix(scale,full,pass);
 const by=mix(fromY,keep?destY:top-.58*height(input)*k,pass);
 draw('input',folded,mix(fromX,destX,pass),by,k,keep?1-.05*pass:1-ramp(.30,.93,pass),realPress&&t-e.time<.32&&pass<.4);
 // Reveal the actual changed line on the same exposure. Keep user text and UI glyphs unaltered.
 if(pass>.001){
   const tight=line&&line[2]>=28&&line[3]>8;
   const detail=tight?line:result;
   const targetHeight=room*(keep?.44:.77);
   const base=focal(result,W*clamp(c[2],.65,.91),targetHeight);
   const far=Math.min(8.5,focal(detail,.86*W,targetHeight*.83));
   const arc=tight?ramp(-.36,.48,settle+.24*(pass-1)):0;
   const sizeB=mix(base,far,arc)*(1-.072*(1-pass)+.032*shock);
   const b=detail.map((v,i)=>mix(result[i],v,arc));
   const tx=center(c[0],b[2]*sizeB,64,W);
   const ty=top+room*(keep?.673:clamp(c[1],.42,.58));
   const dir=(end-turn>.85?1:-1)*parity;
   const revealX=tx+dir*W*.24*(1-ease(pass));
   const revealY=ty+room*(keep?.33:.69)*(1-pass);
   C.save();
   rect(0,top+room*(keep?.41:0),W,room*(keep?.59:1));C.clip();
   draw('result',b,revealX,revealY,sizeB,ramp(.18,.81,pass));
   C.restore();
 }
 liveLabel(s,u,t,text,pose,fg,sign,close);
 releaseMark(close,fg);
 return true
}
// Dense application screens use one continuous source projection, with no window surround.
function nativeRun(s,u,t,pose,e,a,copy,clock){
 const {focus,push,pass,turn,settle,shock}=clock;
 const b=aperture(e),has=Number.isFinite(e.x)&&Number.isFinite(e.y);
 const [x,y,w,h]=b;
 const subject=e.changed?.length===4?e.changed:[x,y,x+w,y+h];
 const [l,top,r,bot]=subject;
 const cx=(l+r)/2,cy=(top+bot)/2;
 const zoom=clamp(a[4]||1,1,1.6);
 const dest=Math.max(446,(r-l+112),(bot-top+120)*W/H);
 const start=Math.max(w,h*W/H);
 const drag=e.op==='drag';
 const extent=drag?start:mix(Math.min(start,1024)/zoom,dest,pass);
 const sw=clamp(extent*(1.19-.21*focus[2]-.044*shock+.045*(1-settle)),402,1536);
 const sh=sw*H/W;
 const gesture=drag?clamp((t-e.time)/Math.max(.1,clock.end-e.time)):0;
 const atX=has?mix(e.x,e.x2??e.x,gesture):x+w/2,atY=has?mix(e.y,e.y2??e.y,gesture):y+h/2;
 const px=mix(atX,cx,drag?0:pass),py=mix(atY,cy,drag?0:pass);
 const left=clamp(px-clamp(focus[0],.32,.68)*sw,0,1536-sw);
 const high=clamp(py-clamp(focus[1],.30,.7)*sh,0,864-sh);
 const pointing=has&&t-e.time<.32&&pass<.33;
 panel(s,t,[left,high,sw,sh],[0,0,W,H],0,pointing);
 const close=s.end===plan.frames?ramp(s.seconds-.91,s.seconds-.39,u*s.seconds):0;
 const sign=((py-high)/sh>.51)?-1:1;
 const text=s.end===plan.frames&&copy===plan.brand?'':copy;
 if(text){
   const d=sign<0?0:H;
   C.save();C.globalAlpha=1-ramp(1.42,1.86,u*s.seconds);
   fill(grad(0,d,0,d-sign*369,'rgba(8,9,18,.94)','rgba(8,9,18,.68)','rgba(8,9,18,0)'));C.restore();
   liveLabel(s,u,t,text,pose,'#fff',sign,close)
 }
 if(close>0){C.save();C.globalAlpha=close;fill(stageColor(pose));C.restore();releaseMark(close,pose.treatment==='ink'?'white':'#16161e')}
}
