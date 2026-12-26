const art=/*PLAN*/;
function draw(ctx,t,D){
const {colors:c,keys:k,hook,brand,win,tag}=art,u=t/D;
const e=ease,o=out;
function spline(q,j){
 let a=0;while(a<k.length-2&&k[a+1][0]<=q)a++;
 let A=k[a],B=k[a+1],h=B[0]-A[0],s=clamp((q-A[0])/h);
 function v(i){if(i<=0||i>=k.length-1)return 0;
 let l=(k[i][j]-k[i-1][j])/(k[i][0]-k[i-1][0]),r=(k[i+1][j]-k[i][j])/(k[i+1][0]-k[i][0]);return l*r<=0?0:2*l*r/(l+r)}
 return mix(A[j],B[j],s*s*(3-2*s))+h*s*(1-s)*((1-s)*v(a)-s*v(a+1))
}
const q=clamp((u-.12)/.72),p=mix(art.in,art.end,clamp((spline(q,1)-k[0][1])/Math.max(.1,k[k.length-1][1]-k[0][1])));
const intro=e(.078,.147,u),finish=e(.804,.865,u),settle=o(.842,.925,u),wave=Math.sin(t*.76);
ctx.fillStyle='#101324';ctx.fillRect(0,0,1280,720);
ctx.save();ctx.globalAlpha=.87-.39*finish;
bg(t,c[0],c[1],c[2]);ctx.restore();
ctx.save();ctx.globalCompositeOperation='screen';
light(220+300*wave,100+120*Math.cos(.68*t),640,'#ffeefc87');
light(1200-260*wave,740,670,'#ffddca56');ctx.restore();
const fade=ctx.createLinearGradient(0,0,1000,640);fade.addColorStop(0,'#000826aa');fade.addColorStop(1,'#15052911');
ctx.fillStyle=fade;ctx.fillRect(0,0,1280,720);
ctx.save();ctx.translate(640,360);ctx.rotate(.28*wave-.42);ctx.scale(1.6,.36);
light(290*Math.sin(t*.56),550,760,'#cfffff52');ctx.restore();
const mode=art.intro,opening=mode==='macro'?1.74:mode==='rise'?1.08:.78;const startZ=opening+u*.9,zoom=mix(startZ,Math.max(.96,Math.min(2.1,spline(q,4))),intro);
const winShow=e(.705,.756,u)*(1-e(.805,.832,u));
if(finish<1){
ctx.save();ctx.globalAlpha=(1-finish)*(mode==='type'?intro:1);
let z=zoom*(1-.13*winShow)*(1-.3*finish);
const X=spline(q,2),Y=spline(q,3),tx=mix(mode==='split'?1000-560*u:640,640,intro),ty=360+(mode==='rise'?275:0)*(1-intro)-46*winShow+340*finish;
ctx.translate(tx,ty);ctx.rotate((-.087+.04*wave)*(1-intro)+.018*Math.sin(t*1.26)*intro-.075*finish);
ctx.scale(z,z);
ctx.translate(-mix(640,X,intro),-mix(360,Y,intro));
glass(89,59,1102,602,27,'#162038');
ctx.save();ctx.beginPath();ctx.roundRect(90,60,1100,600,26);ctx.clip();
product(ctx,p);
ctx.restore();
box(90,60,1100,600,26,null,'#ffffff70',1.4);
ctx.restore();
}
function words(str,x,y,size,max,phase,align='center'){
 const arr=Array.from(str),a=ctx; a.save();a.font='700 '+size+'px "Liberation Sans","WenQuanYi Zen Hei",sans-serif';
 let widths=arr.map(m=>a.measureText(m).width),w=widths.reduce((a,b)=>a+b,0);
 a.translate(x,y);let scale=Math.min(1,max/w);a.scale(scale,scale);
 let r=align==='center'?-w/2:0;
 for(let i=0;i<arr.length;i++){
 let v=o(.027*i,.53+.027*i,phase);a.save();a.globalAlpha*=v;
 a.shadowColor='#0c163235';a.shadowBlur=12;
 txt(arr[i],r,55*(1-v),size,finish>.01&&art.closing==='pearl'?'#19192d':'#ffffff',700);a.restore();r+=widths[i]}
 a.restore()
}
if(intro<1){
 ctx.save();ctx.globalAlpha=1-intro;
 if(mode!=='split'){
 let y=mode==='rise'?152:mode==='macro'?546:360;
 if(mode==='macro'){let shade=ctx.createLinearGradient(0,260,0,720);shade.addColorStop(0,'#08071700');shade.addColorStop(1,'#09071bf9');ctx.fillStyle=shade;ctx.fillRect(0,260,1280,460)}
 ctx.translate(640,y);let grow=1+intro*.34+.06*(1-o(0,.85,t));ctx.scale(grow,grow);
 words(hook,0,0,mode==='type'?130:82,1100,t+.27);
 }else{
 let x=70-400*intro;
 txt(brand,x,213,29,'#ffffffda',700,'left',434);
 line(x,251,x+72*o(0,.7,t),251,'#bdfaff',5);
 let s=hook.replace(/[，。？！]/g,''),m=Math.ceil(s.length/2);while(m<s.length-1&&/[A-Za-z]/.test(s[m-1])&&/[A-Za-z]/.test(s[m]))m++;
 words(s.slice(0,m),x,335,83,433,t+.19,'left');words(s.slice(m),x,441,83,433,t+.04,'left');}
 ctx.restore()
}
if(winShow>0){ctx.save();ctx.globalAlpha=winShow;words(win,640,647,50,1020,(u-.704)*21);ctx.restore()}
if(finish>0){
 ctx.save();ctx.globalAlpha=finish;
 if(art.closing==='pearl')bg(t,'#f5f7fa','#e5eaff','#ffffff');
 if(art.closing==='ink'){ctx.fillStyle='#070912';ctx.fillRect(0,0,1280,720);ctx.save();ctx.globalAlpha*=.24;light(650,960,870,c[1]);ctx.restore()}
 ctx.translate(640,360);ctx.scale(1.09-.09*settle,1.09-.09*settle);ctx.translate(-640,-360);
 words(brand,640,320,138,1080,(u-.824)*20);
 words(tag,640,458,39,1000,(u-.851)*16);ctx.restore()
}
}