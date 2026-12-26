const track=/*TRACK*/;
function draw(ctx,t,D){
 window.assetUse=0;
 window.labels=[];
 const paintText=ctx.fillText.bind(ctx);
 if(window.traceLabels)ctx.fillText=(text,x,y,...args)=>{
   if(ctx.globalAlpha>.45&&window.labels.length<28){
     const m=ctx.getTransform(),size=ctx.measureText(String(text));
     const width=Math.min(size.width,args[0]??Infinity);
     const anchor=ctx.textAlign==='center'?.5:['right','end'].includes(ctx.textAlign)?1:0;
     const p=m.transformPoint({x:x-anchor*width,y}),q=m.transformPoint({x:x+(1-anchor)*width,y});
     const h=(size.actualBoundingBoxAscent+size.actualBoundingBoxDescent)*Math.hypot(m.c,m.d);
     if(h>=14&&Math.max(p.x,q.x)>0&&Math.min(p.x,q.x)<1920&&p.y>=0&&p.y<1080)
       window.labels.push([String(text).slice(0,48),...[p.x,p.y,q.x,h].map(v=>Math.round(v/1.5))]);
   }
   return paintText(text,x,y,...args);
 };
 const native=ctx.drawImage.bind(ctx);
 ctx.drawImage=(img,...args)=>{native(img,...args);if(stills.includes(img)&&img.naturalWidth&&ctx.globalAlpha>.05)window.assetUse++};
 const frame=Math.round(t*30);
 let i=track.findIndex(s=>frame<s.to);if(i<0)i=track.length-1;
 const s=track[i],u=clamp((frame-s.from)/Math.max(1,s.to-s.from));
 const save0=ctx.save.bind(ctx),restore0=ctx.restore.bind(ctx);
 save0();
 let depth=0;
 ctx.save=()=>{depth++;save0()};
 ctx.restore=()=>{if(depth>0){depth--;restore0()}};
 try{shot(ctx,i,u,t,D)}
 finally{while(depth-->0)restore0();restore0();delete ctx.save;delete ctx.restore;delete ctx.drawImage;delete ctx.fillText}
}
