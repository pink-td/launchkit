// World-space object tracking. Only the primary take supplies pixels in this interval.
function lens(t,start,end){
 const e=plan.events,first=e[0],last=e.at(-1), key=plan.hot;
 let focus=plan.beforeFocus||[768,432,1.12];
 for(let j=0;j<e.length;j++){
   const p=e[j],n=e[j+1]||null;
   if(!Number.isFinite(p.x))continue;
   let z=p.op==='fill'?3.12:j===0?2.34:j===e.length-1?2.51:2.76;
   let enter=j===0?Math.max(start,p.time-.57):Math.max(e[j-1].time+.13,p.time-.52);
   let u=ramp(enter,Math.max(enter+.05,p.time-.055),t);
   focus=focus.map((v,i)=>mix(v,[p.x,p.y,z][i],u))
 }
 let fade=ramp(last.time+.11,last.time+.46,t);
 focus=focus.map((v,i)=>mix(v,[key[0],plan.beforeFocus?.[1]||key[1],1.68][i],fade));
 if(t>=plan.out)focus=[key[0],key[1],1.58+1.75*ease((t-plan.out)/1.26)];
 const [cx,cy,z]=focus;
 camera(t,cx,cy,z,0,0,W,H,0,t<last.time+.24);
 if(t>plan.out){
    let k=z*1.25,l=clamp(W/2-cx*k,W-1536*k,0),top=clamp(H/2-cy*k,H-864*k,0);
    let x=key[0]*k+l,y=key[1]*k+top,w=key[2]*k,h=key[3]*k;
    const u=ease((t-plan.out)/.52);
    C.save();C.globalAlpha=u;C.fillStyle='#101f391f';C.beginPath();C.rect(0,0,W,H);
    C.roundRect(x-w/2-10,y-h/2-16,w+20,h+32,16);C.fill('evenodd');
    let L=clamp(w*.36,68,310);rect(x-L/2,y+h/2+7,L*u,7,plan.accent,4);C.restore()
    if(plan.confirm){
      let u=ramp(plan.out+.21,plan.out+.55,t)*(1-ramp(end-.54,end-.24,t));
      local(960,y<670?855:182,.89+.11*ease(u),0,()=>{
        let width=Math.min(1580,70+Array.from(plan.confirm).length*78);
        rect(-width/2,-68,width,136,'#111317',68);
        type(plan.confirm,0,0,71,'white',800,'center',width-54)
      },u)
    }
    entity('subject','result',x-w/2,y-h/2,w,h,()=>{})
 }
}
function paint(t,D){
 const a=plan.in,b=plan.out+plan.hold;
 if(t<a+.26){
    C.save();intro(clamp(t/a),t,a);C.restore()
 }
 if(t>=a&&t<b){
    C.save();
    if(t<a+.26){let u=ease((t-a)/.26);rect(0,(1-u)*540,W,H*u,null,0);C.clip()}
    lens(t,a,b);C.restore()
 }
 if(t>=b-.24){
    C.save();
    let u=ease((t-b+.24)/.24);
    if(u<1){C.beginPath();C.moveTo(W*(1-u),0);C.lineTo(W,0);C.lineTo(W,H);C.lineTo((W+260)*(1-u),H);C.clip()}
    outro(clamp((t-b+.24)/(D-b+.24)),Math.max(0,t-b+.24),D-b+.24);C.restore()
 }
}