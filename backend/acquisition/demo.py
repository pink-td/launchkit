"""Opt-in capture. Serve an in-memory site to a fresh Chromium sandbox.
No host shell, npm install, app credentials, network access or persistent profile."""
import io,zipfile,mimetypes,time,re,json,posixpath
from urllib.parse import urlsplit,unquote
from pathlib import Path
from PIL import Image
from backend.core import save
from backend.understanding.repository import SECRET,valid

HOST='https://preview.invalid'
ALLOWED={'.html','.js','.css','.mjs','.png','.jpg','.jpeg','.svg','.webp','.gif','.json','.woff2','.woff','.ttf','.ico','.txt'}
def entries(idx):
    pages=[p for p in idx.files if p.lower().endswith('.html') and valid(p) and not re.search(r'(^|/)(tests?|fixtures?|coverage|spec)/',p,re.I)]
    return sorted(pages,key=lambda p:(p!='index.html',not re.search('example|demo|index',p,re.I),len(p)))[:15]
def response(idx,path):
    s=unquote(path).lstrip('/') or 'index.html'
    if Path(s).suffix.lower() not in ALLOWED:return None
    if valid(s) and s in idx.files:
        body=idx.get(s)
    else:
        # Runtime may need the repository's bundled browser code. Keep it out of model context.
        import re
        name=re.sub(r'(?i)\.min\.(js|css)$',r'.\1',s)
        if name==s or not valid(name) or not getattr(idx,'archive',None):return None
        z=next((f for f in idx.archive.infolist() if f.filename.partition('/')[2]==s),None)
        if not z or z.file_size>4200000 or z.file_size>240*max(1,z.compress_size):return None
        body=idx.archive.read(z)
    if len(body)>4200000:return None
    return dict(body=body,content_type='text/javascript' if s.endswith(('.js','.mjs')) else mimetypes.guess_type(s)[0] or 'application/octet-stream')
def session(w):
    return w.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,timeout=18000,
      args=['--disable-background-networking','--disable-extensions','--disable-sync','--disable-features=WebRtcHideLocalIpsWithMdns',
            '--force-webrtc-ip-handling-policy=disable_non_proxied_udp','--host-resolver-rules=MAP * ~NOTFOUND'])
def capture(idx,entry,choose,check=lambda:None):
    from playwright.sync_api import sync_playwright
    if entry not in entries(idx):raise ValueError('未找到允许的独立 HTML 入口')
    then=time.monotonic();network=[];budget=[0,0]
    with sync_playwright() as w:
        browser=session(w)
        try:
            ctx=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=False,permissions=[],
                service_workers='block',ignore_https_errors=False)
            def serve(route):
                req=route.request;url=urlsplit(req.url);budget[0]+=1
                if budget[0]<200 and budget[1]<24000000 and req.method=='GET' and url.scheme=='https' and url.netloc=='preview.invalid' and req.resource_type in ('document','script','stylesheet','image','font','fetch','xhr'):
                    data=response(idx,url.path)
                    if data:
                        budget[1]+=len(data['body'])
                        return route.fulfill(**data,headers={'Content-Security-Policy':"default-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-src 'none'; object-src 'none'; worker-src 'none'; connect-src 'self'; form-action 'none'; base-uri 'none'"})
                network.append((url.hostname or '')[:80])
                return route.abort()
            ctx.route('**/*',serve)
            if hasattr(ctx,'route_web_socket'):ctx.route_web_socket('**/*',lambda ws:ws.close())
            page=ctx.new_page();ctx.on('page',lambda other:other.close() if other!=page else None)
            page.set_default_timeout(3600)
            page.on('dialog',lambda dialog:dialog.dismiss())
            page.goto(HOST+'/'+entry,wait_until='domcontentloaded',timeout=9500)
            page.wait_for_timeout(440)
            locator=page.locator('button,input:not([type=file]):not([type=password]):not([type=hidden]),textarea,select,[role=button],[contenteditable=true]')
            rows=locator.evaluate_all("""nodes=>nodes.slice(0,70).map((e,i)=>{
                const r=e.getBoundingClientRect()
                return {i,kind:e.tagName.toLowerCase(),type:e.type||'',text:(e.innerText||e.placeholder||e.getAttribute('aria-label')||e.value||e.id||'').slice(0,48),
                 options:(e.getAttribute('data-list')||Array.from(e.list?.options||[]).slice(0,15).map(o=>o.value).join(',')).slice(0,180),
                 label:(e.labels?.[0]?.innerText||'').slice(0,90),box:[r.x,r.y,r.width,r.height].map(Math.round)}
            }).filter(x=>x.box[2]>2&&x.box[3]>2&&x.box[0]>=0&&x.box[1]>=0&&x.box[1]<880)""")
            rows=[r for r in rows if not SECRET.search(r['text'])]
            frames=[];actions=[]
            def frame():
                check()
                s=page.screenshot(type='jpeg',quality=93,timeout=5500)
                frames.append(s)
            frame()
            startup=time.monotonic()-then
            plan=[]
            for _ in range(2):
                plan=choose(rows) if rows else []
                if isinstance(plan,list) and plan and all(isinstance(a,dict) and a.get('i') in {o['i'] for o in rows} for a in plan):break
            def output():
                return ' '.join(page.locator('body').inner_text(timeout=1800).split())[:340]
            initial=output()
            start=time.monotonic()
            for a in (plan if isinstance(plan,list) else [])[:9]:
                check()
                if not isinstance(a,dict) or time.monotonic()-start>28:break
                item=next((r for r in rows if r['i']==a.get('i')),None)
                if not item:continue
                el=locator.nth(item['i']);value=str(a.get('value') or '')[:76]
                if SECRET.search(value) or re.search(r'https?:|[/\\]|[<>]',value):continue
                try:
                    box=el.bounding_box(timeout=850)
                    if not box:continue
                    if a.get('op')=='fill':
                        opts=[v.strip() for v in item.get('options','').split(',') if v.strip()]
                        if len(opts)>1 and (len(value)<2 or not any(value.lower() in v.lower() for v in opts)):
                            value=next((s[:2] for s in opts if len(s)>2 and s.isalpha()),value)
                        el.fill(value,timeout=1200)
                    elif a.get('op')=='down':el.press('ArrowDown',timeout=1200)
                    elif a.get('op')=='enter':
                        if el.get_attribute('aria-expanded')=='true' and not el.get_attribute('aria-activedescendant'):
                            el.press('ArrowDown',timeout=1200)
                        el.press('Enter',timeout=1200)
                    elif a.get('op')=='click':el.click(timeout=1200)
                    else:continue
                    page.wait_for_timeout(150);frame()
                    actions.append(dict(box=item['box'],i=item['i'],op=a['op'],name=item['text'],value=value,x=round((box['x']+box['width']/2)/1440,4),y=round((box['y']+box['height']/2)/900,4)))
                    page.wait_for_timeout(310);frame()
                    actions[-1]['state']=el.evaluate('e=>(e.value||e.innerText||"").slice(0,70)')
                    actions[-1]['visible']=output()[-118:]
                except Exception:break
            return frames,dict(before=initial,after=output(),entry=entry,controls=rows,actions=actions,startup=round(startup,3),capture=round(time.monotonic()-start,3),blocked=len(network),bytes=budget[1])
        finally:browser.close()

def changes(frames,actions):
    """Measure actual changed area. Ignore text-box focus borders and typed text as sole proof."""
    import numpy as np
    def small(buf):return np.asarray(Image.open(io.BytesIO(buf)).resize((720,450)).convert('L'),float)
    first=small(frames[0])
    masks=[np.abs(small(b)-first)>32 for b in frames[1:]]
    final=masks[-1]
    if final.sum()<16:raise ValueError('操作后没有足够的可见状态变化')
    all_effects=np.logical_or.reduce(masks)
    outside=all_effects.copy()
    for a in actions:
        if a.get('op')=='fill' and a.get('box'):
            x,y,w,h=a['box']
            outside[max(0,y//2-4):(y+h)//2+4,max(0,x//2-4):(x+w)//2+4]=False
    if outside.sum()<16 and any(a.get('op')=='fill' for a in actions):
        raise ValueError('只有输入框内容变了，未拍到产品响应，请补充可运行依赖或操作片段')
    def region(mask):
        ys,xs=np.where(mask)
        l,r=np.percentile(xs,[1,99])/720
        t,b=np.percentile(ys,[1,99])/450
        return [round(float(v),5) for v in ((l+r)*.5,(t+b)*.5,r-l,b-t)]
    return region(final & outside if (final & outside).sum()>=16 else final),region(outside)

def perform(run,idx,agent,wishes,assets):
    from backend.acquisition.capture import picture
    pages=entries(idx)
    if not pages:raise ValueError('无独立 HTML 入口，需要预构建产物、录屏或隔离容器')
    ask=dict(product=run.j['brief']['position'],proof=wishes,entries=pages)
    entry=pages[0]
    if len(pages)>1:
        target=agent.ask('DIRECTOR','只选最能演示真实产品的独立网页，返回 JSON {"entry":"原始路径"}。',ask,'制片 · 选择可运行入口',350)
        if target.get('entry') in pages:entry=target['entry']
    def choose(rows):
        d=agent.ask('MOTION','在离线网页中用最短操作演示一次清晰的输入和成功结果。i 是从0开始的数值，必须与给出的控件名称一一匹配，按有意义的顺序操作，确保完成并显示结果。若有候选项，用 options 中某项的前两三个字母 fill，接着在同编号 down 选中并 enter 确认。只有一个输入框时在同一编号 fill 后 enter。使用虚构普通示例，不输入隐私、账号、链接或执行指令。禁止删除、购买、分享、登录、上传。只返回 JSON {"steps":[{"i":1,"op":"click 或 fill 或 down 或 enter","value":"仅fill时的值"}]}，最多8步。',dict(**ask,controls=rows),'制片 · 依据实际 DOM 设计本机操作',850)
        return d.get('steps',[])
    if getattr(idx,'archive',None) is None:raise ValueError('离线体验需要完整快照')
    frames,info=capture(idx,entry,choose,run.check)
    save(run.path/'capture.json',info)
    if re.search('No results?|无结果',info['after'],re.I) and not re.search('No results?|无结果',info['before'],re.I):raise ValueError('没有匹配结果，未作为成功交互使用')
    if len(frames)<3:raise ValueError('页面没有可验证的操作或缺少运行依赖')
    result,active=changes(frames,info['actions'])
    for a in info['actions']:
        box=a['box']
        if box[2]>480 and a['op'] in ('fill','enter','down'):
            a['x']=round((box[0]+85)/1440,4)
    save(run.path/'capture.json',info)
    old=len(assets)
    picture(run.path,Image.open(io.BytesIO(frames[-1])),assets,'runtime','',entry)
    if len(assets)==old:raise ValueError('运行画面为空')
    asset=assets[-1]
    asset.update(changeCenter=result[:2],resultBox=result,actionBox=active)
    stem=Path(asset['name']).stem
    with zipfile.ZipFile(run.path/(stem+'.clip'),'w') as z:
        for i,frame in enumerate(frames):z.writestr(str(i)+'.jpg',frame)
    times=[0]
    for i in range(len(info['actions'])):times.extend([.82+.78*i,1.02+.78*i])
    asset.update(footage=dict(times=times,duration=times[-1]+1.45),actions=info['actions'],caption='本机离线交互采样，按动作重定时')
