"""Executed only in disposable browser. Never alter the recorded take."""
def separate_ui(x):
    def png():
        return base64.b64decode(cdp('Page.captureScreenshot',format='png')['data'])
    point=json.dumps(x.get('point',[]))
    slot=int(x.get("slot",0))
    target=js(r"""(()=>{
      const [x,y]=POINT;
      const hit=Number.isFinite(x)?document.elementFromPoint(x,y):document.activeElement;
      const primary=hit?.closest('[draggable=true],[contenteditable=true],button,input,textarea,[role=button],[role=row],li,svg,pre')||hit;
      let el=primary;
      if(SLOT===1)el=primary?.parentElement;
      if(SLOT===2)el=[...document.querySelectorAll('output,pre,code,[role=status], [aria-live]')].filter(e=>e.offsetHeight>4 && e.innerText?.trim()).sort((a,b)=>b.innerText.length-a.innerText.length)[0];
      if(!el||el===document.body||el===document.documentElement)return null;
      const r=el.getBoundingClientRect(),css=getComputedStyle(el);
      if(r.width<10||r.height<8||r.width*r.height>innerHeight*innerWidth*.64||r.x<0||r.y<0||r.right>innerWidth||r.bottom>innerHeight||css.display==='none')return null;
      window.__subject=el;
      const box=[r.left,r.top,r.right,r.bottom];
      return {box,label:(el.getAttribute('aria-label')||el.title||el.innerText||el.id||'').slice(0,80),tag:el.nodeName,viewport:[innerWidth,innerHeight]};
    })()""".replace('POINT',point).replace('SLOT',str(slot)))
    if not target:return dict(unavailable="no stable element")
    before=png()
    try:
        js("""(()=>{const s=document.createElement('style');s.textContent='[data-lk-take],[data-lk-take] * {visibility:hidden!important}';window.__mask=s;document.head.appendChild(s);window.__subject.setAttribute('data-lk-take','');return true})()""")
        plate=png()
        js("""(()=>{window.__mask.textContent='* {visibility:hidden!important} [data-lk-take], [data-lk-take] * {visibility:visible!important} html,body {background:transparent!important}';return true})()""")
        cdp('Emulation.setDefaultBackgroundColorOverride',color=dict(r=0,g=0,b=0,a=0))
        subject=png()
    finally:
        cdp('Emulation.setDefaultBackgroundColorOverride')
        js("""(()=>{window.__mask?.remove();window.__subject?.removeAttribute('data-lk-take');return true})()""")
    for k,content in zip(['before','plate','subject'],[before,plate,subject]):
        Path('/tmp/'+k+'.bin').write_bytes(content)
    return target
