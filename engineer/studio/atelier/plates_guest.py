"""Executed only in disposable browser. Never alter the recorded take."""
def separate_ui(x):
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
      if(SLOT===2)el=[...document.querySelectorAll('output,pre,code,[role=status], [aria-live]')].filter(e=>e.offsetHeight>4 && e.innerText?.trim()).sort((a,b)=>b.innerText.length-a.innerText.length)[0];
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
      window.__subject=el;
      const box=[r.left,r.top,r.right,r.bottom];
      return {box,label:(el.getAttribute('aria-label')||el.title||el.innerText||el.id||'').slice(0,80),tag:el.nodeName,viewport:[innerWidth,innerHeight]};
    })()""".replace('POINT',point).replace('SLOT',str(slot)).replace('CHANGED',change))
    if not target:return dict(unavailable="no stable element")
    js("""(()=>{window.__paused=document.getAnimations().filter(a=>a.playState==='running');window.__paused.forEach(a=>a.pause());return true})()""")
    try:
        before=png()
        js("""(()=>{const s=document.createElement('style');s.textContent='*{transition-property:none!important} [data-lk-take],[data-lk-take] * {visibility:hidden!important}';window.__mask=s;document.head.appendChild(s);window.__subject.setAttribute('data-lk-take','');return true})()""")
        plate=png()
        js("""(()=>{window.__mask.textContent='* {transition-property:none!important;visibility:hidden!important} ::-webkit-scrollbar{visibility:hidden!important;opacity:0!important} [data-lk-take], [data-lk-take] * {visibility:visible!important} html,body {background:transparent!important}';return true})()""")
        cdp('Emulation.setDefaultBackgroundColorOverride',color=dict(r=0,g=0,b=0,a=0))
        subject=png()
    finally:
        cdp('Emulation.setDefaultBackgroundColorOverride')
        js("""(()=>{window.__mask?.remove();window.__subject?.removeAttribute('data-lk-take');window.__paused.forEach(a=>a.play());return true})()""")
    for k,content in zip(['before','plate','subject'],[before,plate,subject]):
        Path('/tmp/'+k+'.bin').write_bytes(content)
    return target
