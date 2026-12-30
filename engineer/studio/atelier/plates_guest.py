# Shared by observation and independent replay. No DOM ordinals in persistent keys.
SEMANTIC_MAP = r"""(target=>{
 const attr=e=>['data-key','data-id','data-row-key','id','aria-label','name'].map(k=>{
   const v=e.getAttribute(k);return v&&v.length<=100?k+'='+v:null;
 }).find(Boolean);
 const key=e=>{
   const text=(e.innerText||'').trim().replace(/\s+/g,' ');
   return attr(e)||(text&&text.length<=80?'text='+text:null);
 };
 const selector='[data-id],[data-key],[data-row-key],button,input,textarea,[draggable=true],[role],li,output,pre,code,[aria-live],svg,[contenteditable=true],dialog,[id]';
 const route=location.pathname+location.hash.split('?')[0];
 const result=[],elements=[];
 const candidates=document.querySelectorAll(selector);
 if(candidates.length>4000)return target?null:[];
 for(const el of candidates){
   if(el===document.body||el===document.documentElement||el.type==='password')continue;
   const r=el.getBoundingClientRect();
   if(r.width<2||r.height<2||r.bottom<=0||r.right<=0||r.top>=innerHeight||r.left>=innerWidth)continue;
   const css=getComputedStyle(el);
   if(css.visibility!=='visible'||css.display==='none'||Number(css.opacity)===0)continue;
   const id=key(el);if(!id)continue;
   let clip=[0,0,innerWidth,innerHeight],group=[],transforms=[];
   for(let p=el.parentElement;p;p=p.parentElement){
     const s=getComputedStyle(p),b=p.getBoundingClientRect();
     if(s.overflowX!=='visible'){clip[0]=Math.max(clip[0],b.left);clip[2]=Math.min(clip[2],b.right)}
     if(s.overflowY!=='visible'){clip[1]=Math.max(clip[1],b.top);clip[3]=Math.min(clip[3],b.bottom)}
     if(s.transform!=='none')transforms.push(s.transform);
     const k=attr(p);
     if(k)group.push([p.nodeName,k]);
     else if(p.matches('dialog,[role=dialog]'))group.push([p.nodeName,'dialog']);
   }
   const identity=JSON.stringify([route,group,el.nodeName,el.getAttribute('role'),id]);
   const box=[r.left,r.top,r.right,r.bottom];
   result.push({identity,group,box,clip,transforms:[css.transform,...transforms]});
   elements.push(el);
   if(result.length>160)return target?null:[];
 }
 const counts=new Map();
 for(const v of result)counts.set(v.identity,1+(counts.get(v.identity)||0));
 const unique=v=>v&&counts.get(v.identity)===1;
 if(!target)return result.filter(unique);
 const v=result[elements.indexOf(target)];
 return unique(v)?v:null;
})"""


"""Executed only in disposable browser. Never alter the recorded take."""
_replay_hover=None


def release_replay_hover():
    global _replay_hover
    for node in _replay_hover or ():
        cdp("CSS.forcePseudoState",nodeId=node,forcedPseudoClasses=[])
    _replay_hover=None


def separate_ui(x):
    global _replay_hover
    def png():
        return base64.b64decode(cdp('Page.captureScreenshot',format='png')['data'])
    point=json.dumps(x.get('point',[]))
    change=json.dumps(x.get("change",[]))
    slot=int(x.get("slot",0))
    target=js(r"""(()=>{
      const [x,y]=POINT;
      const hit=Number.isFinite(x)?document.elementFromPoint(x,y):document.activeElement;
      const primary=hit?.closest('[draggable=true],[contenteditable=true],button,input,textarea,[role=button],[role=row],li,svg,pre')||hit;
      let el=primary;
      if(SLOT===1)el=primary?.parentElement;
      if(SLOT===2){const options=[...document.querySelectorAll('output,pre,code,[role=status], [aria-live]')].filter(e=>e.offsetHeight>4 && e.innerText?.trim());
        const [l,t,r,b]=CHANGED;
        const hits=options.filter(node=>{const rect=node.getBoundingClientRect();
          return rect.left<r&&rect.right>l&&rect.top<b&&rect.bottom>t});
        if(hits.length>1||(!hits.length&&options.length>1))return null;
        el=hits[0]||options[0];
      }
      if(SLOT===2&&!el){
        const [l,t,r,b]=CHANGED;
        if(r>l && b>t){
          const result=document.elementFromPoint((l+r)/2,(t+b)/2);
          for(let p=result;p&&p!==document.body;p=p.parentElement){
            const box=p.getBoundingClientRect();
            if(box.width*box.height>innerWidth*innerHeight*.48)break;
            const cover=Math.max(0,Math.min(r,box.right)-Math.max(l,box.left))*Math.max(0,Math.min(b,box.bottom)-Math.max(t,box.top));
            if(cover>.76*(r-l)*(b-t)&&!p.contains(primary)){el=p;break}
          }
        }
      }
      if(!el||el===document.body||el===document.documentElement)return null;
      const r=el.getBoundingClientRect(),css=getComputedStyle(el);
      if(r.width<10||r.height<8||r.width*r.height>innerHeight*innerWidth*.64||r.x<0||r.y<0||r.right>innerWidth||r.bottom>innerHeight||css.display==='none')return null;
      const semantic=SEMANTIC(el);
      if(!semantic)return null;
      const clip=semantic.clip;
      if(r.left<clip[0]||r.top<clip[1]||r.right>clip[2]||r.bottom>clip[3])return null;
      const covers=new Set();
      for(const fx of [.08,.25,.5,.75,.92])for(const fy of [.08,.25,.5,.75,.92]){
        const top=document.elementFromPoint(r.left+fx*r.width,r.top+fy*r.height);
        if(!top||top===el||el.contains(top)||top.contains(el))continue;
        covers.add(top.closest('dialog,[role=dialog],[role=tooltip],[data-id],[data-key],[id]')||top);
      }
      if(covers.size>1)return null;
      const cover=[...covers][0];
      const front=cover?SEMANTIC(cover):null;
      if(cover&&(!front||cover.contains(el)))return null;
      if(document.querySelector('[data-lk-take],[data-lk-front]'))return null;
      window.__front=cover;
      window.__subject=el;
      const box=[r.left,r.top,r.right,r.bottom];
      return {box,semantic,front,hover:el.matches(':hover'),label:(el.getAttribute('aria-label')||el.title||el.innerText||el.id||'').slice(0,80),tag:el.nodeName,viewport:[innerWidth,innerHeight]};
    })()""".replace('POINT',point).replace('SLOT',str(slot)).replace('CHANGED',change).replace('SEMANTIC',SEMANTIC_MAP))
    if not target:return dict(unavailable="no stable element")
    js("""(()=>{window.__paused=document.getAnimations().filter(a=>a.playState==='running');window.__paused.forEach(a=>a.pause());return true})()""")
    try:
        before=png()
        # One recorded instant may require several passes. A mask changes hit
        # testing, so preserve the whole existing hover chain until the next step.
        if _replay_hover is None:
            cdp("DOM.enable")
            cdp("CSS.enable")
            root=cdp("DOM.getDocument",depth=0)["root"]["nodeId"]
            _replay_hover=cdp("DOM.querySelectorAll",nodeId=root,selector=":hover")["nodeIds"]
            for node in _replay_hover:
                cdp("CSS.forcePseudoState",nodeId=node,forcedPseudoClasses=["hover"])
        js("""(()=>{const s=document.createElement('style');s.textContent='*{transition-property:none!important} [data-lk-take],[data-lk-take] *,[data-lk-front],[data-lk-front] * {visibility:hidden!important}';window.__mask=s;document.head.appendChild(s);window.__subject.setAttribute('data-lk-take','');window.__front?.setAttribute('data-lk-front','');return true})()""")
        plate=png()
        js("""(()=>{window.__mask.textContent='* {transition-property:none!important;visibility:hidden!important} ::-webkit-scrollbar{visibility:hidden!important;opacity:0!important} [data-lk-take], [data-lk-take] * {visibility:visible!important} html,body {background:transparent!important}';return true})()""")
        cdp('Emulation.setDefaultBackgroundColorOverride',color=dict(r=0,g=0,b=0,a=0))
        subject=png()
        if target.get("front"):
            js("""(()=>{window.__mask.textContent=window.__mask.textContent.replaceAll('data-lk-take','data-lk-front');return true})()""")
            Path('/tmp/front.bin').write_bytes(png())
    finally:
        cdp('Emulation.setDefaultBackgroundColorOverride')
        js("""(()=>{window.__mask?.remove();window.__front?.removeAttribute('data-lk-front');window.__subject?.removeAttribute('data-lk-take');window.__paused.forEach(a=>a.play());return true})()""")
    for k,content in zip(['before','plate','subject'],[before,plate,subject]):
        Path('/tmp/'+k+'.bin').write_bytes(content)
    return target
