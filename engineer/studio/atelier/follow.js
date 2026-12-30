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
function readingWindow(text,duration){
 // Count Latin words as groups. Reserve the fade inside the current shot.
 const units=titleRuns(text).reduce((sum,token)=>sum+(!token.trim()?0:
   latinToken.test(token)?Math.max(1.5,Array.from(token).length*.38):1),0);
 return Math.min(Math.max(.01,duration-.32),clamp(.48+units*.145,1.1,3.4));
}
function captionDelay(s){
 return Number.isInteger(s.copyAt)?Math.max(0,s.copyAt-s.start)/30:0;
}
function liveLabel(s,u,t,text,pose,baseInk,sign,close){
 if(!text || close>=1)return;
 const delay=captionDelay(s),duration=s.seconds-delay,elapsed=u*s.seconds-delay;
 if(Math.round(t*30)<s.copyAt)return;
 const safe=plan.typeMap?.[s.id]||{};
 const size=clamp(165-Array.from(text).length*5.7,71,148);
 const h=readingWindow(text,duration);
 const alpha=(1-ramp(h,Math.min(h+.28,duration),elapsed))*(1-close);
 if(alpha<=0)return;
 C.save();const titleAdvance=titleWidth(text,size,800);
 const tw=titleAdvance;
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
 C.save();const titleAdvance=titleWidth(plan.brand,256,800);
 const scale=Math.min(1,1580/Math.max(1,titleAdvance));
 local(960,540,scale*(.79+.21*ease(close)),0,()=>kinetic(plan.brand,0,0,256,fg,close,115,.36,800),close);
 C.restore()
}
function actorSurface(s,u,t,pose,copy,e,clock,paint,fg,close,geometry){
 const atlas=plan.details?.[e.id];if(!atlas)return false;
 const {begin,end,turn,push,pass,settle,ach,c,shock}=clock;
 const [[input,ink],[result,line]]=atlas;
 const text=copy===plan.brand&&s.end===plan.frames&&!s.attention?.readFrames?'':copy;
 const sign=(plan.typeMap?.[s.id]?.position==='bottom')?1:-1;
 const hold=captionDelay(s)+readingWindow(text||"",s.seconds-captionDelay(s));
 const lockedCamera=["locked","advance"].includes(plan.paths?.[e.id]?.camera);
 const gutter=text?230*(lockedCamera?1:1-ramp(hold,hold+.32,u*s.seconds)):0;
 const top=sign===-1?gutter:0,room=H-gutter;
 const width=a=>a[2],height=a=>a[3];
 const focal=(b,w,h)=>Math.min(w/b[2],h/b[3]);
 const draw=(layer,b,cx,cy,k,alpha,hand=false)=>{
   if(alpha<.005||close>=1)return;
   const w=b[2]*k,h=b[3]*k;
   const raw=frame;
   C.save();C.globalAlpha=clamp(alpha*(1-close));
   const markStart=marks.length;
   frame=paint.sheet;
   try {panel(s,t,b,[cx-w/2,cy-h/2,w,h],0,hand)}
   finally{frame=raw;C.restore()}
   if(pose.treatment==="ink"&&luminance(fg)>.5){
     for(let j=markStart;j<marks.length;j++)if(marks[j].projection===e.id)marks[j].lightInk=true;
   }
   marks.push({event:e.id,layer,rect:[cx-w/2,cy-h/2,w,h],weight:alpha});
 };
 const tool=Number.isFinite(e.x)&&Number.isFinite(e.y);
 if(lockedCamera){
   // Keep the native sheet, typography, lighting and source clock. Only the
   // two independent camera projections stay fixed throughout the action.
   const contains=(box,x,y)=>x>=box[0]&&x<=box[0]+box[2]&&y>=box[1]&&y<=box[1]+box[3];
   const focusBox=(box,detail)=>detail&&detail[2]>=28&&detail[3]>=8?detail:box;
   const trigger=tool?input:focusBox(input,ink);
   if(tool&&!contains(trigger,e.x,e.y))return false;
   let feedback=e.splitBySpace?result:focusBox(result,line);
   if(e.resultBox){
     const [x,y,right,bottom]=e.resultBox;
     if(!contains(feedback,x,y)||!contains(feedback,right,bottom)){
       const left=Math.min(feedback[0],x),top=Math.min(feedback[1],y);
       feedback=[left,top,Math.max(right,feedback[0]+feedback[2])-left,
                 Math.max(bottom,feedback[1]+feedback[3])-top];
     }
   }
   const fixed=(layer,b,y,share,hand)=>{
     const k=Math.min(8.5,focal(b,W*.86,room*share))*(hand||layer==="input"?1:pushFactor(e,t));
     const x=clamp(pose.x,.28,.72)*(W-b[2]*k-128)+64+b[2]*k/2;
     draw(layer,b,x,top+room*y,k,1,hand);
   };
   fixed("input",trigger,.23,.34,tool);
   fixed("result",feedback,.69,.46,false);
   liveLabel(s,u,t,text,pose,fg,sign,close);
   releaseMark(close,fg);
   return true;
 }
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
   const shot=responseShot(input,result,e,clock,room);
   const {x,y,k,alpha}=shot;
   const move=trackResponse(result,e,clock,room,t,shot);
   const {rx,ry,zoom,roll,entrance}=joinResponse(result,e,clock,top,t,move);
   draw('input',input,x,top+y,k,alpha*entrance,realPress&&t-e.time<.29);
   // The changed pixels cast light onto the stage. No independent decorative loop.
   if(e.liveSpan?.every(span=>span[2]) && pose.treatment==='native' && luminance(pose.base)<.29){
     C.save();
     C.globalCompositeOperation='screen';
     C.globalAlpha=.27*(1-close);
     C.filter='blur('+Math.max(8,88*out.width/W)+'px)';
     C.drawImage(paint.sheet,...result.map((v,i)=>v*(i%2?paint.sheet.height/864:paint.sheet.width/1536)),rx-result[2]*zoom/2,top+ry-result[3]*zoom*.59,
                 result[2]*zoom,result[3]*zoom*1.18);
     C.restore()
   }
   C.save();
   if(roll){
     C.translate(W*.5,top+ry);C.rotate(roll);C.translate(-W*.5,-top-ry)
   }
   draw('result',result,rx,top+ry,zoom,1);
   C.restore();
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
 const [atX,atY]=has?sourcePointer(e,serial):[x+w/2,y+h/2];
 const px=mix(atX,cx,drag?0:pass),py=mix(atY,cy,drag?0:pass);
 const left=clamp(px-clamp(focus[0],.32,.68)*sw,0,1536-sw);
 const high=clamp(py-clamp(focus[1],.30,.7)*sh,0,864-sh);
 const pointing=has&&(drag?Boolean(e.pointerPath?.length):t-e.time<.32&&pass<.33);
 panel(s,t,[left,high,sw,sh],[0,0,W,H],0,pointing);
 const close=s.end===plan.frames&&!s.attention?.readFrames?ramp(s.seconds-.91,s.seconds-.39,u*s.seconds):0;
 const sign=((py-high)/sh>.51)?-1:1;
 const text=s.end===plan.frames&&!s.attention?.readFrames&&copy===plan.brand?'':copy;
 if(text){
   const d=sign<0?0:H;
   C.save();C.globalAlpha=1-ramp(1.42,1.86,u*s.seconds-captionDelay(s));
   fill(grad(0,d,0,d-sign*369,'rgba(8,9,18,.94)','rgba(8,9,18,.68)','rgba(8,9,18,0)'));C.restore();
   liveLabel(s,u,t,text,pose,'#fff',sign,close)
 }
 if(close>0){C.save();C.globalAlpha=close;fill(stageColor(pose));C.restore();releaseMark(close,pose.treatment==='ink'?'white':'#16161e')}
}

// Keep contact and feedback on one source clock. Follow the changed span
// in close-up, then resolve to the complete row before the next action.
function responseShot(input,result,e,clock,room){
 const {ach,c,pass,turn,end,settle}=clock;
 const [l,,w,h]=result;
 const [left,,right]=e.changed||[l,0,l+w];
 const contact=clamp((e.x-input[0])/input[2]);
 const focus=clamp(((left+right)/2-l)/w);
 const span=clamp((right-left)/w);
 const fit=(p,d)=>W/2+clamp((p-.5)*W,-Math.max(0,(W-d)/2-48),Math.max(0,(W-d)/2-48));
 const k=Math.min(7,clamp(ach[2],.2,.94)*W/input[2],room*.24/input[3]);
 const x=fit(ach[0],input[2]*k);
 const y=room*clamp(ach[1]-.18,.17,.33);
 const alpha=1-ramp(.02,.73,pass);
 const spans=e.liveSpan;
 const arrive=ramp(.13,.82,settle);
 const extent=spans?mix(spans[0].slice(0,2),spans[1].slice(0,2),arrive):[0,1];
 const fraction=clamp(extent[1]-extent[0],.18,1);
 const whole=Math.min(clamp(c[2],.2,.94)*W/(w*fraction),.56*room/h,7);
 // Short chained gestures need the whole result immediately.
 const roomForDetail=ramp(.6,1.23,end-turn);
 const detail=Math.min(8.4,(.46+.31*ramp(.41,.96,pass))*room/h,W/w*(1.65+span*3.5));
 const arc=roomForDetail*(1-ramp(.18,.91,settle));
 // End a reordering on the live detail. Expansion and contraction need the full outline.
 const stability=spans?1-ramp(.02,.19,Math.abs(spans[0][1]-spans[1][1])):0;
 const hold=e.responsePath?.length?0:roomForDetail*stability*.45;
 const zoom=mix(whole,Math.max(whole,detail),arc+hold*(1-arc));
 const centre=(extent[0]+extent[1])/2;
 const aim=mix(mix(contact,focus,ease(pass)),centre,arrive);
 const width=w*zoom;
 const visible=width*fraction;
 const target=fit(c[0],visible)+width*(.5-centre);
 const follow=W*mix(ach[0],c[0],pass)+width*(.5-aim);
 const rx=visible>W?clamp(follow,target-(visible-W)/2,target+(visible-W)/2):target;
 const margin=h*zoom/2+14;
 const ry=clamp(room*mix(.719,clamp(c[1],.31,.69),ramp(.38,1,pass)),margin,room-margin);
 return {x,y,k,alpha,rx,ry,zoom}
}


// An optical move only. Never rearrange, duplicate or synthesize product pixels.
function trackResponse(result,e,clock,room,t,shot){
 const path=e.responsePath;
 if(!path?.length||clock.end-clock.turn<.72)return shot;
 const [,,w,h]=result;
 const [aim,spread]=keys(t*30,path);
 const enter=ramp(.15,.92,clock.pass);
 const release=ramp(.48,.93,clock.settle);
 const weight=enter*(1-release);
 if(weight<=0)return shot;
 const vector=path.at(-1)[1]-path[0][1];
 const tilt=clamp(vector*.65,-.19,.19);
 const roll=tilt*weight;
 const view=clamp(3.3*spread,.17,.52);
 const near=Math.min(room*.62/h,W/(w*view),6.25);
 const zoom=mix(shot.zoom,Math.max(near,shot.zoom),weight);
 const visible=W/(2*w*zoom);
 const anchor=clamp(aim,Math.min(.5,visible),Math.max(.5,1-visible));
 const center=.5+(W*.5-shot.rx)/(shot.zoom*w);
 const rx=W*.5+(.5-mix(center,anchor,weight))*zoom*w;
 const ry=mix(shot.ry,room*.51,weight);
 return {rx,ry,zoom,roll}
}


// Share a projection only across a verified time overlap and the same source window.
// No pixels are held over the edit. Each side reads the current decoded source frame.
function joinResponse(result,e,clock,top,t,move){
 const i=Math.round(t*30);
 for(const seam of plan.sourceJoins||[]){
   const [left,right]=seam.events;
   const arriving=e.id===right && i>=seam.cut;
   if(!arriving && (e.id!==left || i>=seam.cut))continue;
   const other=arriving?left:right;
   const peer=plan.details?.[other]?.[1]?.[0];
   if(!peer || !plan.paths?.[other] || !result.every((v,n)=>v===peer[n]))continue;
   const peerEvent=plan.scenes.flatMap(s=>s.events).find(row=>row.id===other);
   const nextTurn=plan.paths?.[right]?.turn;
   if(!peerEvent?.splitBySpace || !Number.isFinite(nextTurn) ||
      seam.cut-1-seam.first<3 || nextTurn-seam.cut<3 || seam.last<=seam.cut)continue;
   const a=arriving?seam.cut:Math.max(seam.first,seam.cut-13);
   const b=arriving?Math.min(seam.cut+17,Math.floor(nextTurn)):seam.cut-1;
   if(b-a<3 || i<a || i>b)continue;
   const weight=arriving?1-ramp(a,b,i):ramp(a,b,i);
   const target=Math.min(W*.86/result[2],H*.28/result[3],7);
   const zoom=Math.exp(mix(Math.log(move.zoom),Math.log(target),weight));
   const offset=(move.rx-W/2)/move.zoom;
   const entrance=arriving?ramp(a,Math.min(a+5,seam.last),i):1;
   return {rx:W/2+offset*zoom*(1-weight),ry:mix(top+move.ry,H*.62,weight)-top,
           roll:(move.roll||0)*(1-weight),zoom,entrance};
 }
 return {...move,entrance:1}
}
