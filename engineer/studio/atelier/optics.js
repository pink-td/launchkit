// Optical drawing primitives for the motion artist. Coordinates are in film pixels.
function atmosphere(a,b,c,t,s=1){
 fill(grad(20,40,1800,1300,a,b));
 C.save();C.globalCompositeOperation='screen';
 glow(960+880*Math.sin(t*.91),560-400*Math.cos(t*1.3),1250*s,c);
 glow(1640-930*Math.sin(t*.58),900+220*Math.sin(t*2),800*s,b);C.restore()
}
function spool(x,y,r,tilt,angle,ink,line,alpha=1){
 local(x,y,1,angle,()=>{
   C.scale(1,tilt);
   C.lineWidth=line;C.strokeStyle=ink;C.beginPath();C.arc(0,0,Math.max(1,r),0,TAU);C.stroke();
 },alpha)
}
function prism(x,y,r,a,b){
 let g=C.createRadialGradient(x-r*.38,y-r*.58,r*.08,x,y,r);
 for(let [v,c] of [[0,'#fff'],[.16,a],[.68,b],[.9,a],[1,'#fff']])g.addColorStop(v,c);
 disk(x,y,r,g)
}
function foil(s,x,y,size,a,b,depth=14,rot=0){
 local(x,y,1,rot,()=>{
    let opts=[s,0,0,size],base=grad(-size*.6,0,size*.6,size*.4,b,a,b);
    C.save();C.shadowColor='#15072944';C.shadowBlur=48;C.shadowOffsetY=45;
    type(s,0,depth,size,base,900,'center',1620);C.restore();
    for(let j=depth;j>0;j-=3)type(s,0,j,size,base,900,'center',1620);
    type(...opts,grad(-size*.8,-size*.4,size*.7,size*.48,'#ffffff',a,'#ffffff',a),900,'center',1620)
 })
}
function kinetic(s,x,y,size,ink,p,spread=25,theta=0){
 const letters=Array.from(s),w=size*(/^[\x00-\x7F]+$/.test(s) ? .62 : 1.02),scale=Math.min(1,1660/(letters.length*w));
 local(x,y,scale,theta,()=>{
   letters.forEach((c,j)=>{
     let k=clamp(p*1.5-.5*j/Math.max(1,letters.length-1)),u=ease(k);
     local((j-(letters.length-1)/2)*(w+spread*(1-u)),size*(1-u)*.64,.78+.22*u,.09*(1-u),()=>type(c,0,0,size,ink,900),k)
   })
 })
}
function silk(t,x,y,r,pitch,turn,colors){
 local(x,y,1,turn,()=>{
   for(let i=0;i<52;i++){
      let u=i/52;
      let a=t+u*2.4;
      const g=grad(-r,0,r,0,...colors);
      spool(r*Math.sin(a)*.17,r*Math.cos(a)*.15,r*(.67+.36*u),pitch+.17*Math.sin(a),.78*u+.22*Math.sin(a),g,3+u*2,.38+.62*u)
   }
 })
}
function wordmark(p,ink,paper,y=540){
 rect(0,0,W,H,paper);
 local(W/2,y-56,.82+.18*ease(p),0,()=>type(plan.brand,0,0,196,ink,900,'center',1520),ease(p));
 kinetic(plan.category,960,y+126,58,ink,clamp(p*1.3),26)
}