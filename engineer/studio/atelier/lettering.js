function intro(u){
 C.save();opening(u);C.restore()
 const a=1-ramp(.39,.52,u);
 if(a>0){
   let s=Array.from(plan.hook),k=Math.ceil(s.length/2);
   const q=s.findIndex((ch,i)=>i>=3&&i<=k+1&&'，。？'.includes(ch));
   if(q>0)k=q+1;
   let rows=s.length>6?[s.slice(0,k).join(''),s.slice(k).join('')]:[plan.hook];
   C.save();C.globalAlpha=a;let g=grad(0,0,1170,0,plan.paper,plan.paper+'f0',plan.paper+'00');rect(0,0,1180,H,g);
   rows.forEach((s,i)=>{
     const size=Math.min(185,853/s.length);
     let y=H/2+(i-(rows.length-1)*.5)*(size+16);
     local(96,y,1,0,()=>type(s,-48*(1-ease(u*6)),0,size,plan.ink,900,'left',860),.7+.3*ease(u*8))
   });C.restore()
 }
 if(u>.46){
   let k=ease((u-.46)/.2);
   local(960,540,.56+.44*spring((u-.46)/.38),0,()=>{
     C.shadowBlur=64;C.shadowColor=plan.paper;
     let size=Math.min(448,1460/Array.from(plan.token).length);
     C.font='900 '+size+'px "Arial","Noto Sans CJK SC",sans-serif';
     C.lineJoin='round';C.lineWidth=26;C.strokeStyle=plan.paper;C.textAlign='center';C.textBaseline='middle';C.strokeText(plan.token,0,0,1580);
     C.shadowBlur=0;
     type(plan.token,0,0,size,plan.ink,900,'center',1580)
   },k)
 }
}
function outro(u){
 C.save();closing(u);C.restore()
 let k=ease(u/.2),z=ramp(.48,.63,u);
 C.save();C.globalAlpha=(1-z)*k;
 rect(0,0,W,H,grad(0,0,0,H,'#00000000','#00000083','#00000000'));
 kinetic(plan.result,960,540,Math.min(186,1620/Array.from(plan.result).length),'white',u*6,26);C.restore()
 if(u>.52){
  let q=ease((u-.52)/.22);
  C.save();C.beginPath();C.arc(960,540,1150*q,0,TAU);C.clip();
  wordmark(clamp((u-.57)/.22),plan.ink,plan.paper);C.restore()
 }
}