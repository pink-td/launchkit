// Persistent UI actors. Curves use absolute output frames, including during seeks.
const layersReady=Object.create(null);
async function decodeActor(tr){
 if(layersReady[tr.id])return;
 const art=plan.textures[tr.id];
 if(!art) throw Error('unavailable object');
 const pair=await Promise.all(art.map(async src=>{
    const img=new Image();img.src='data:image/png;base64,'+src;
    await img.decode();return img
 }));
 layersReady[tr.id]=pair;
}
function carry(i,tr) {
 const [plate,obj]=layersReady[tr.id], [l,y,r,b]=tr.bounds;
 const cx=(l+r)/2,cy=(y+b)/2;
 const phase=(i-tr.start)/(tr.end-tr.start);
 if(tr.end>plan.frames-32)return;
 const u=i<tr.cut?ramp(tr.start,tr.cut,i):1-ramp(tr.cut,tr.end,i);
 const k=W/plate.width;
 // Keep transparent glyphs on their real backing material. Zoom that material with them.
 const edge=Math.min(.82*W/obj.width,.63*H/obj.height);
 const large=clamp(Math.max(tr.scale*k,Math.min(9,260/obj.height)),k,edge);
 const zoom=mix(k,large,u);
 const x=mix(k*cx,clamp(tr.x, obj.width*zoom/2+30,W-obj.width*zoom/2-30),u);
 const dy=mix(k*cy,clamp(tr.y,obj.height*zoom/2+28,H-obj.height*zoom/2-28),u);
 const scale=out.width/W;
 C.save();C.setTransform(scale,0,0,scale,0,0);
 if(plan.paths){
    const pad=Math.min(8,11/zoom);
    const dw=obj.width*zoom,dh=obj.height*zoom;
    const travel=clamp(u);
    C.globalAlpha=ramp(.02,.52,travel);
    C.translate(x,dy);C.scale(zoom,zoom);
    C.shadowColor='rgba(0,0,0,.18)';C.shadowBlur=scale*22*travel;
    C.drawImage(plate,l-pad,y-pad,obj.width+pad*2,obj.height+pad*2,
        -obj.width/2-pad,-obj.height/2-pad,obj.width+pad*2,obj.height+pad*2);
    C.shadowBlur=0;C.drawImage(obj,-obj.width/2,-obj.height/2);
    C.restore();objects[tr.id]=[x,dy,dw,dh,phase];return
 }
 // A single travelling mask replaces the aperture. No transparent double exposure.
 const radius=Math.hypot(Math.max(x,W-x),Math.max(dy,H-dy))*ease(u);
 C.beginPath();C.arc(x,dy,Math.max(.001,radius),0,TAU);C.clip();
 C.fillStyle='#11131c';C.fillRect(0,0,W,H);
 const back=Math.max(k,zoom*.8);
 const x0=clamp(x-cx*back,W-back*plate.width,0);
 const y0=clamp(dy-cy*back,H-back*plate.height,0);
 C.drawImage(plate,x0,y0,plate.width*back,plate.height*back);
 C.fillStyle='rgba(14,19,36,'+(.48*u)+')';C.fillRect(0,0,W,H);
 C.translate(x,dy);C.scale(zoom,zoom);
 const pad=Math.min(20,34/zoom);
 C.save();C.shadowColor='rgba(4,7,24,.27)';C.shadowBlur=scale*32*u;C.shadowOffsetY=scale*14*u;
 C.beginPath(); C.roundRect(-obj.width/2-pad,-obj.height/2-pad,obj.width+2*pad,obj.height+2*pad,pad*.9);C.clip();
 const paperX=clamp(l-pad,0,plate.width-1),paperY=clamp(y-pad,0,plate.height-1);
 C.drawImage(plate,paperX,paperY,obj.width+pad*2,obj.height+pad*2,-obj.width/2-pad,-obj.height/2-pad,obj.width+pad*2,obj.height+pad*2);
 C.restore();
 C.drawImage(obj,-obj.width/2,-obj.height/2);
 C.restore();
 objects[tr.id]=[x,dy,obj.width*zoom,obj.height*zoom,phase]
}
async function paintActors(i){
 for(const tr of plan.actorTracks||[]) if(i>=tr.start&&i<=tr.end){
   if(tr.mode==="liveLift")continue;
   // A measured source projection already contains the moving control at this instant.
   if(marks.some(m=>(m.layer==='input'||m.layer==='result')&&m.weight>.1))continue;
   const active=plan.scenes.find(s=>s.start<=i&&i<s.end);
   if(active&&!active.events.length&&plan.paths)continue;
   await decodeActor(tr);carry(i,tr)
 }
}


// The parent camera and mask are already installed by panel. Sample live pixels
// rather than substituting the button state captured in a different replay.
function liftControl(i,tr,project){
 const [x,y,w,h]=tr.home;
 const [u,v,dw,dh]=tr.poses[i-tr.depart]||tr.home;
 if(i>tr.depart&&i<tr.land){
   C.save();
   C.fillStyle='rgb('+tr.paper.join(',')+')';
   C.fillRect(x-w/2-2,y-h/2-2,w+4,h+4);
   C.beginPath();C.rect(u-dw/2,v-dh/2,dw,dh);C.clip();
   C.drawImage(frame,(x-w/2)*frame.width/1536,(y-h/2)*frame.height/864,
     w*frame.width/1536,h*frame.height/864,u-dw/2,v-dh/2,dw,dh);
   C.restore()
 }
 const [cx,cy]=project(u,v),[right,bottom]=project(u+dw/2,v+dh/2);
 objects[tr.id]=[cx,cy,2*(right-cx),2*(bottom-cy),clamp((i-tr.depart)/(tr.land-tr.depart))];
}
