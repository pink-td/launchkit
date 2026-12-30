// Draw the recorded pixels themselves. Only remove a measured flat paper background.
// The texture is derived from one frame, never from the previous output canvas.
let materialCache;
function texture(ink,control=null,box=null) {
 const key=serial+':'+ink+':'+control+':'+box;
 if(materialCache?.key===key)return materialCache;
 const sheet=document.createElement('canvas');sheet.width=frame.width;sheet.height=frame.height;
 const g=sheet.getContext('2d',{willReadFrequently:true});
 g.drawImage(frame,0,0);
 const im=g.getImageData(0,0,sheet.width,sheet.height),p=im.data;
 const pigment=(control||ink).match(/[\da-f]{2}/ig).map(v=>parseInt(v,16));
 for(let i=0;i<p.length;i+=4){
    const r=p[i],v=p[i+1],b=p[i+2],lo=Math.min(r,v,b),hi=Math.max(r,v,b);
    // Preserve the actual accent hue and the browser selection. Bayer-free soft alpha edges.
    const a=clamp((248-lo)/218);
    const controlRow=box && i>=4*sheet.width*box[1]*sheet.height/864 && i<4*sheet.width*(box[1]+box[3])*sheet.height/864;
    if(ink==='#000000'&&!controlRow){p[i+3]=255*clamp(((control?237:250)-lo)/145)}else if(hi-lo<25){p[i]=pigment[0];p[i+1]=pigment[1];p[i+2]=pigment[2];p[i+3]=255*a}
    else p[i+3]=255*clamp(a*1.8);
 }
 g.putImageData(im,0,0);
 return materialCache={key,sheet};
}
function luminance(col){const rgb=col.match(/[\da-f]{2}/ig).map(x=>parseInt(x,16));return (rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722)/255}
function stageColor(shot){
 const dark=shot.treatment==='ink';
 return dark?(luminance(shot.base)<.33?shot.base:'#10121b'):'#fafafa'
}
function showSurface(s,u,t,beat,pose,geometry,copy){
 const j=locate(s,t),e=s.events[j];
 const quiet=["locked","advance"].includes(plan.paths?.[e?.id]?.camera);
 if(quiet && (!plan.details?.[e.id]||e.op==="drag"))return false;
 if(!e||!e.bands||e.bands.length!==2)return false;
 const sheet=plan.coverage?.[e.id];
 if(!sheet||sheet.paper<.8)return false;
 // A bright, detached subject can carry the art director's dark base.
 // Preserve source colours. Lift only the monochrome lettering of the control.
 const detached=pose.treatment==='native' && plan.paths?.[e.id] && e.splitBySpace &&
   e.liveSpan?.every(span=>span[2]) && luminance(pose.base)<.29;
 const ink=detached||pose.treatment==='ink',bg=detached?pose.base:stageColor(pose);
 const fg=ink?(luminance(pose.light)>.59?pose.light:'#f5f7fc'):'#121522';
 const part=(t*30-e.begin)/(e.stop-e.begin),age=t-e.time;
 const first=e.bands[0],second=e.bands[1];
 const revealAt=clamp(pose.reveal,.29,.71);
 const duration=(e.stop-e.begin)/30;
 const start=Math.max((e.time*30-e.begin)/(e.stop-e.begin)+.08,revealAt-.06);
 const clock=exposure(s,t,e);
 const k=clock?clock.pass:ramp(start,Math.min(.94,start+Math.min(.23,.31/duration)),part);
 const phase=ramp(0,.7,u);
 const hx=clamp(pose.x,.22,.78),hy=clamp(pose.y,.27,.73);
 const prev=plan.treatments[s.id-1];
 const bg0=prev&&prev.treatment!=='native'?stageColor(prev):bg;
 const native=pose.treatment==="native";
 const light=pose.light, base=pose.base;
 const locked=plan.sync?.includes(e.id);
 const punch=quiet?0:Math.exp(-Math.max(0,age)*7)*(age>=0?1:0)*(locked?1:.24);
 const prevLight=prev?.light||light;
 const rising=quiet?1:ramp(0,.32,u*s.seconds);
 const hue=mix(prevLight,light,rising);
 const tint=native?blendInk(hue,'#FFFFFF',.36):bg;
 const v=(quiet?s.start/30*plan.bpm/60:beat)*Math.PI*.5;
 const swatch=native?blendInk(luminance(base)<.33?base:hue,'#DEEDFF',.83):bg;
 const hx0=W*(.3+.37*hx+Math.sin(v*.28)*.24);
 const hy0=H*(.24+.53*hy-Math.cos(v*.27)*.28);
 // Preserve the source ink. Sweep light behind it, using the source palette and global beat.
 const edge=blendInk(hue,ink?base:'#fff',ink ? .78 : .82);
 const lake=ink?base:blendInk(hue,'#fff',.91);
 const radiant=ink?fg:blendInk(hue,'#6d70fa',.46);
 const sweep=(.5+.5*Math.sin(v*.22+.7));
 const origin=mix(-W*.37,W*.23,sweep);
 C.save();
 C.globalAlpha=clock?(ink?.94:.967):(ink ? .87 : .965);
 fill(grad(0,H,W,0,ink?base:edge,lake,ink?bg:'#fff',lake));
 C.globalAlpha=1;
 const field=(x,y,size,c)=>{
   const style=C.createRadialGradient(x,y,0,x,y,size);
   style.addColorStop(0,c);style.addColorStop(1,blendInk(c,c,1).replace(/,1[)]$/,',0)'));
   C.fillStyle=style;C.fillRect(0,0,W,H);
 };
 C.globalAlpha=detached?.055:ink ? .23:.22;
 field(hx0,hy0,1020+320*punch,hue);
 C.globalAlpha=detached?.06:ink ? .14:.23;
 field(1840-280*sweep,1180-220*sweep,1100,radiant);
 C.globalAlpha=detached?0:ink ? .23:.45;
 C.beginPath();C.moveTo(origin-200,H+100);
 C.bezierCurveTo(origin+960,H*.65,1750-230*sweep,930-200*(quiet?0:k),2280,-90);
 C.lineTo(2180,1200);C.closePath();
 C.fillStyle=grad(500,260,W,H,edge,ink?bg:'#fff',radiant);C.fill();
 if(clock&&!quiet){
   // Carry a coloured light along the gaze path. Its speed and falloff follow the action,
   // not an independent loop. Keep the high-energy edge clear of the recorded type.
   const vec=clock.focus;
   const vals=light.match(/[a-f0-9]{2}/gi).map(ch=>parseInt(ch,16));
   const hi=Math.max(...vals),lo=Math.min(...vals);
   const chroma=vals.map(value=>Math.round((value-lo)*230/Math.max(24,hi-lo)+16));
   const beam='rgb('+chroma.join(',')+')';
   const arc=ramp(clock.begin,clock.end,t);
   const spin=clamp(1-vec[0],.12,.9);
   C.globalAlpha=detached?.12:ink?.66:.33;
   C.globalCompositeOperation=ink?'screen':'multiply';
   field(W*spin+W*(clock.pass-.51)*.89,H*(1.23-.34*arc),990+270*clock.shock,beam);
   C.globalAlpha=detached?.07:ink?.37:.19;
   field(W*(1-spin),-H*.13+120*(1-clock.pass),990-300*clock.push,beam);
 }
 C.restore();
 const paint=detached?texture('#000000',fg,first):texture(native?'#000000':fg);
 const closing=s.end===plan.frames&&!s.attention?.readFrames&&u*s.seconds>s.seconds-1.15;
 const close=closing?ramp(s.seconds-1.15,s.seconds-.52,u*s.seconds):0;
 if(clock && actorSurface(s,u,t,pose,copy,e,clock,paint,fg,close,geometry))return true;
 if(quiet)return false;
 const z=clamp(geometry[4]||1,1,1.7);
 const tool=Number.isFinite(e.x);
 const horizontal=hx>.5?1:-1;
 const progress=clamp((t*30-e.begin)/(e.stop-e.begin));
 const travel=(1-ramp(0,.25,part))*.08;
 const text=String(copy||'').trim();
 const endTitle=s.end===plan.frames&&!s.attention?.readFrames&&text===plan.brand;
 const caption=text&&!endTitle;
 const top=caption&&hy>=.48;
 const viewH=H-(caption?202:0);
 const centerY=(top?190:0)+viewH*(.49+(hy-.5)*.32);
 const spread=clamp(.81+.08*(z-1)+.06*phase+.016*punch,.74,.96);
 const quick=duration<2.6;
 const both=(locked||(!quick&&Math.abs(hx-.5)>.08))&&first[3]+second[3]<660;
 // A single projection drives both the bitmap and the real pointer.
 function render(b,x,y,scale,alpha,hand){
   if(alpha<=.001)return;
   const raw=frame;
   const w=b[2]*scale,h=b[3]*scale;
   frame=paint.sheet;C.save();C.globalAlpha=alpha*(1-close);
   try{panel(s,t,b,[x,y,w,h],0,hand&&tool&&age<.42)}
   finally{frame=raw;C.restore()}
   marks.push({event:e.id,layer:hand?'input':'result',rect:[x,y,w,h],weight:alpha})
 }
 let settle=ramp(.08,.45,age);
 const push=tool?1-settle:0;
 const firstWeight=both?1-k*.23:1-ramp(.44,1,k);
 const centerScale=Math.min(spread*W/first[2],viewH*.91/first[3]);
 const camera=1-.13*Math.pow(1-clamp(progress),2)+.052*progress;
 const firstScale=mix(centerScale*camera,Math.min(5.25,centerScale*1.93,(viewH-60)/first[3]),push);
 const sizeA=mix(firstScale,Math.min(W*.42/first[2],viewH*.68/first[3]),both?k:0);
 const leftA=clamp((W-first[2]*sizeA)*(.5+hx-.5),100,W*.32);
 const clickX=clamp(W*.46-(e.x-first[0])*sizeA,W-first[2]*sizeA-80,140);
 const clickY=H*.45-(e.y-first[1])*sizeA;
 const xA=mix(mix(leftA,clickX||0,push),both?(horizontal===1?W*.545:W*.055):leftA+horizontal*W*.85,k)+travel*140;
 const yA=clamp(mix(centerY-first[3]*sizeA/2,clickY||0,push),caption&&top?202:0,H-((caption&&!top)?198:0)-first[3]*sizeA);
 render(first,xA,yA,sizeA,firstWeight,true);
 const finish=clamp((progress-revealAt)/(1-revealAt));
 const sizeB=Math.min(W*(both ? .47 : spread)/second[2],viewH*.88/second[3])*(.90+.14*finish);
 const xB=both?(horizontal===1?W*.025:W*.51):(W-second[2]*sizeB)*hx;
 const dyB=centerY-second[3]*sizeB*.5;
 if(ink&&k>.05){
   C.save();C.globalAlpha=.14*Math.sin(k*Math.PI);fill(pose.light);C.restore()
 }
 render(second,xB-(1-k)*W*.42*horizontal,dyB,sizeB,ramp(0,.72,k),false);
 if(caption&&!(Math.round(t*30)<s.copyAt)){
    const size=clamp(150-text.length*5,86,138);
    C.save();const titleAdvance=titleWidth(text,size,800);
    const tw=titleAdvance;
    const enter=clamp((u*s.seconds-captionDelay(s))/.43);
    const fade=(1-ramp(Math.min(captionDelay(s)+2.33,s.seconds-.4),Math.min(captionDelay(s)+2.65,s.seconds),u*s.seconds))*(1-close);
    const scale=Math.min(1,1660/tw);
    const x=mix(120+tw*scale/2,W-120-tw*scale/2,hx);
    local(x,top?108:H-119,scale,0,()=>kinetic(text,0,0,size,fg,enter,56,.46,800),fade);
    C.restore();
 }
 if(close>0){
    C.save();C.globalAlpha=close;
    const titleAdvance=titleWidth(plan.brand,248,800);
    const zoom=Math.min(1,1560/Math.max(1,titleAdvance));
    local(960,540,zoom*(.83+.17*ease(close)),0,()=>kinetic(plan.brand,0,0,248,fg,close,115,.4,800));
    C.restore()
 }
 return true;
}
