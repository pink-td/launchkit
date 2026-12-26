const canvas=document.createElement('canvas');canvas.width=1920;canvas.height=1080;document.body.appendChild(canvas);
const ctx=canvas.getContext('2d',{alpha:false}),mix=(a,b,p)=>typeof a==="string"&&a[0]==="#"?"#"+[1,3,5].map(i=>Math.round(parseInt(a.slice(i,i+2),16)*(1-p)+parseInt(b.slice(i,i+2),16)*p).toString(16).padStart(2,"0")).join(""):a+(b-a)*p,clamp=p=>Math.min(1,Math.max(0,p));
function ease(a,b,t){let u=clamp((t-a)/(b-a));return u*u*(3-2*u)}
function out(a,b,t){return 1-(1-clamp((t-a)/(b-a)))**4}
function box(x,y,w,h,r,f,s,l=1){ctx.beginPath();ctx.roundRect(x,y,w,h,Math.max(0,r||0));if(f){ctx.fillStyle=f;ctx.fill()}if(s){ctx.strokeStyle=s;ctx.lineWidth=l;ctx.stroke()}}
function dot(x,y,r,c){ctx.beginPath();ctx.arc(x,y,Math.max(0,r),0,Math.PI*2);ctx.fillStyle=c;ctx.fill()}
function line(x,y,X,Y,c,w=2){ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(X,Y);ctx.strokeStyle=c;ctx.lineWidth=w;ctx.stroke()}
function txt(s,x,y,z,c,w=600,a='left',m=1200){ctx.save();ctx.fillStyle=c;ctx.font=w+' '+z+'px "Liberation Sans","WenQuanYi Zen Hei",sans-serif';ctx.textAlign=a;ctx.textBaseline='middle';ctx.fillText(s,x,y,m);ctx.restore()}
function light(x,y,r,c){let g=ctx.createRadialGradient(x,y,0,x,y,Math.max(1,r));g.addColorStop(0,c);g.addColorStop(1,/^#[0-9a-f]{6,8}$/i.test(c)?c.slice(0,7)+'00':'transparent');ctx.fillStyle=g;ctx.fillRect(x-r,y-r,2*r,2*r)}
function bg(t,a,b,c){ctx.save();let g=ctx.createLinearGradient(0,0,1250,720);g.addColorStop(0,a);g.addColorStop(1,b);ctx.fillStyle=g;ctx.fillRect(0,0,1280,720);light(660+380*Math.sin(t*.46),300+200*Math.cos(t*.6),790,c);ctx.restore()}
function glass(x,y,w,h,r,c){ctx.save();ctx.shadowColor='#11153438';ctx.shadowBlur=54;ctx.shadowOffsetY=23;box(x,y,w,h,r,c);ctx.shadowBlur=0;box(x,y,w,h,r,null,'#ffffff80',1.3);ctx.restore()}
function pointer(x,y,d=0){ctx.save();ctx.translate(x,y);let z=1-d*.21;ctx.scale(z,z);ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(31,23);ctx.lineTo(17,25);ctx.lineTo(10,39);ctx.closePath();ctx.lineJoin='round';ctx.shadowBlur=9;ctx.shadowColor='#09152f66';ctx.shadowOffsetY=4;ctx.fillStyle='#12151f';ctx.fill();ctx.lineWidth=2.6;ctx.strokeStyle='#fff';ctx.stroke();ctx.restore()}
function snap(t,D){ctx.reset();ctx.scale(1.5,1.5);draw(ctx,t,D);return canvas.toDataURL('image/jpeg',.94).split(',')[1]}
