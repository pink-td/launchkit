"use strict";
const out=document.createElement('canvas'), C=out.getContext('2d',{alpha:false});
const W=1920,H=1080,PI=Math.PI,TAU=PI*2,clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)),
 mix=(a,b,u)=>Array.isArray(a)&&Array.isArray(b)?a.map((v,i)=>mix(v,b[i],u)):typeof a==='string' && typeof b==='string' ? blendInk(a,b,u) : a+(b-a)*u,smooth=x=>clamp(x)**2*(3-2*clamp(x)),
 ramp=(a,b,t)=>smooth((t-a)/(b-a)), ease=x=>1-(1-clamp(x))**4,
 spring=x=>1-Math.exp(-7*clamp(x))*Math.cos(10*clamp(x));
const fit=(x,a,b)=>clamp((x-a)/(b-a));
function blendInk(a,b,u){
 function rgba(v){
  checkedInk(v);
  if(v[0]==='#'){
   let h=v.slice(1);if(h.length<=4)h=h.split('').map(k=>k+k).join('');
   return [0,2,4,6].map(i=>i===6?(h.length===8?parseInt(h.slice(6),16)/255:1):parseInt(h.slice(i,i+2),16))
  }
  let q=v.match(/[.\d]+/g)?.map(Number)||[0,0,0];
  return [...q.slice(0,3),q[3]??1]
 }
 const r=rgba(a),s=rgba(b);
 return 'rgba('+r.map((v,i)=>v+(s[i]-v)*clamp(u)).join(',')+')'
}
// Canvas normally keeps the previous style or silently skips invalid coordinates.
let drawingOps=0;
function charge(){
 if(++drawingOps>50000)throw Error("frame drawing budget exceeded")
}
function checkedInk(value){
 if(typeof value==="string" && CSS.supports("color",value) &&
    !/var\(|currentcolor|inherit|initial|unset|revert/i.test(value))return;
 if(value instanceof CanvasGradient || value instanceof CanvasPattern)return;
 throw Error("invalid color "+String(value).slice(0,80))
}
for(const prop of ["fillStyle","strokeStyle","shadowColor"]){
 const slot=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(C),prop);
 Object.defineProperty(C,prop,{get(){return slot.get.call(C)},set(value){
  checkedInk(value);slot.set.call(C,value)
 }})
}
for(const name of ["translate","scale","rotate","transform","moveTo","lineTo","arc","arcTo",
 "bezierCurveTo","quadraticCurveTo","ellipse","rect","roundRect","fillRect","strokeRect",
 "clearRect","fillText","strokeText","drawImage","save","restore","fill","stroke","clip"]){
 const run=C[name].bind(C);
 C[name]=function(...args){
  charge();
  let start=["fillText","strokeText","drawImage"].includes(name)?1:0;
  if(!["fill","stroke","clip"].includes(name))for(let k=start;k<args.length;k++){
   const v=args[k];
   if((typeof v==="number" && (!Number.isFinite(v)||Math.abs(v)>1e7))||v===undefined)
    throw Error("invalid geometry "+name)
  }
  if((name==="fillText"||name==="strokeText") && plan.titleReview){
   if(plan.titleReview==="clean")return;
   if(C.globalAlpha>.01 && String(args[0]).trim()){
    const [text,x,y,limit]=args,m=C.measureText(text),matrix=C.getTransform();
    const scale=limit===undefined?1:Math.min(1,limit/Math.max(m.width,.001));
    const pad=name==="strokeText"?C.lineWidth/2:0;
    const points=[];
    for(const dx of [-m.actualBoundingBoxLeft-pad,m.actualBoundingBoxRight+pad])
     for(const dy of [-m.actualBoundingBoxAscent-pad,m.actualBoundingBoxDescent+pad])
      points.push(matrix.transformPoint({x:x+dx*scale,y:y+dy}));
    const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
    marks.push({title:String(text),paint:name,alpha:C.globalAlpha,font:C.font,
     bounds:[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]});
   }
  }
  return run(...args)
 }
}
let frame=new Image(), serial=-1, marks=[], seen=false, glyphs=[], objects={};
function color(c){C.fillStyle=c}
function rect(x,y,w,h,c,r=0){
 C.beginPath();C.roundRect(x,y,w,h,Math.max(0,r));if(c){color(c);C.fill()}
}
function disk(x,y,r,c){C.beginPath();C.arc(x,y,Math.max(0,r),0,TAU);color(c);C.fill()}
function fill(c){color(c);C.fillRect(0,0,W,H)}
function local(x,y,s,a,fn,alpha=1){
 C.save();C.globalAlpha*=clamp(alpha);C.translate(x,y);C.rotate(a);C.scale(s,s);fn();C.restore()
}
function grad(x,y,x1,y1,...colors){
 if(colors.length===1 && Array.isArray(colors[0]))colors=colors[0];
 let g=C.createLinearGradient(x,y,x1,y1);colors.forEach((c,i)=>Array.isArray(c)?g.addColorStop(c[0],c[1]):g.addColorStop(i/Math.max(1,colors.length-1),c));return g
}
function glow(x,y,r,c){
 if(r<=0)return;let g=C.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,c);g.addColorStop(1,'rgba(0,0,0,0)');disk(x,y,r,g)
}
function displayFont(text,size,weight){
 const latin=/^[\x20-\x7e]+$/.test(text);
 const bold=Number(weight)>=600||weight==="bold";
 C.font=(bold && (Number(weight)>=900 || size<52)?700:400)+' '+size+'px "Liberation Sans","WenQuanYi Zen Hei",sans-serif';
 C.fontKerning='normal';
 C.letterSpacing=(latin && size>=82 ? -Math.min(.033,.012+(size-82)/4000)*size : 0)+'px';
 return C.measureText(String(text)).width;
}
function type(s,x,y,size,ink='#12131b',weight=800,align='center',width=1820){
 C.save();
 try{
   const tw=displayFont(s,size,weight);
   const fit=Math.min(1,width/Math.max(1,tw));
   C.textAlign=align;C.textBaseline='middle';color(ink);
   C.translate(x,y);C.scale(fit,fit);
   const strength=Number(weight)|| (weight==='bold'?700:400);
   if(strength>=600 && size>=52 && C.strokeText){
     const cjk=/[\p{Script=Han}\u3000-\u303f\uff00-\uffef]/u.test(s);
     if(cjk || strength<900){
       C.strokeStyle=C.fillStyle;C.lineJoin='round';
       C.lineWidth=size*(cjk ? .023 : .018)*Math.min(1.15,strength/800);
       C.strokeText(String(s),0,0);
     }
   }
   C.fillText(String(s),0,0);
   glyphs.push([s,x,y,size*fit])
 }finally{C.restore()}
}
function entity(id,visual,x,y,w,h,fn){
 const a=C.getTransform(),p=a.transformPoint({x,y});
 objects[id+'/'+visual]=[p.x,p.y,w*a.a,h*a.d];C.save();fn();C.restore()
}
function keys(t,rows){
 let i=0;while(i<rows.length-2 && rows[i+1][0]<t)i++;
 if(rows.length==1)return rows[0].slice(1);
 let a=rows[i],b=rows[i+1],p=ramp(a[0],b[0],t);return a.slice(1).map((v,j)=>mix(v,b[j+1],p))
}
function image(sx=0,sy=0,sw=1536,sh=864,x=0,y=0,w=W,h=H){
 if(![sx,sy,sw,sh,x,y,w,h].every(Number.isFinite)||Math.min(sw,sh,w,h)<=0||sx>=1536||sy>=864||sx+sw<=0||sy+sh<=0)throw Error("invalid geometry image");
 seen=true;marks.push([sx,sy,sw,sh,x,y,w,h]);C.drawImage(frame,sx*frame.width/1536,sy*frame.height/864,sw*frame.width/1536,sh*frame.height/864,x,y,w,h)
}
function cursor(t,x,y,age,scale=1){
 local(x,y,scale,0,()=>{
 if(age>=0&&age<.45){C.strokeStyle='rgba(18,110,255,'+(1-age/.45)+')';C.lineWidth=5;C.beginPath();C.arc(0,0,12+42*ease(age/.45),0,TAU);C.stroke()}
 C.shadowColor='#06132770';C.shadowBlur=10;C.shadowOffsetY=5;
 C.beginPath();C.moveTo(0,0);for(let [x,y] of [[4,45],[15,34],[25,52],[34,47],[24,29],[40,27]])C.lineTo(x,y);
 C.closePath();C.lineJoin='round';C.lineWidth=5;C.strokeStyle='white';C.stroke();color('#10111b');C.fill()
 })
}
function camera(t,cx=768,cy=432,z=1,x=0,y=0,w=W,h=H,r=0,hand=true){
 C.save();rect(x,y,w,h,null,r);C.clip();let k=Math.max(w/1536,h/864)*Math.max(1,z);
 let L=clamp(w/2-cx*k,w-1536*k,0),T=clamp(h/2-cy*k,h-864*k,0);
 image(-L/k,-T/k,w/k,h/k,x,y,w,h);
 if(hand){
 let q=plan.events.filter(e=>Number.isFinite(e.x)),j=q.findIndex(e=>e.time>t);
 let a=q[j==-1?q.length-1:Math.max(0,j-1)],b=q[j==-1?q.length-1:j];
 if(a&&b&&t>=q[0].time-.55&&t<=q.at(-1).time+.8){
 let u=j<1?0:ramp(Math.max(a.time+.03,b.time-.4),b.time,t);
 cursor(t,x+L+k*mix(a.x,b.x,u),y+T+k*mix(a.y,b.y,u),t-a.time,clamp(k*.48,.8,1.75))
 }}
 C.restore()
}
async function decodeFrame(idx,data){
 frame.src="data:image/jpeg;base64,"+data;await frame.decode();serial=idx
}
async function snap(i,width,idx,data){
 if(data)await decodeFrame(idx,data);
 drawingOps=0;
 if(idx!==serial)throw Error("media cache");
 out.width=width;out.height=width*9/16;C.scale(width/W,width/W);C.imageSmoothingQuality='high';
 marks=[];seen=false;glyphs=[];objects={};let t=i/30;
 let seed=(i+1)*193;Math.random=()=>((seed=Math.imul(seed,1664525)+1013904223)>>>0)/4294967296;
 C.save();paint(t,plan.frames/30);C.restore();if(plan.actorTracks?.length)await paintActors(i);
 return [out.toDataURL("image/jpeg",.956).split(",")[1],seen,marks,glyphs,objects]
}
