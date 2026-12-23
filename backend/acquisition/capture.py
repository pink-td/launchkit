"""Public assets only. No session import, clicks, form submits or untrusted URLs."""
from backend.core import save,load
from PIL import Image,ImageOps
import io,re,warnings
from pathlib import Path
Image.MAX_IMAGE_PIXELS=22000000
def picture(root,img,assets,kind,url,label,regions=None):
    if img.width<325 or img.height<245 or max(img.size)<540 or img.width/img.height>9 or img.width/img.height<.34:return
    img.thumbnail((2800,2150),Image.Resampling.LANCZOS)
    if img.convert('L').getextrema()[1]-img.convert('L').getextrema()[0]<25:return
    name='asset'+str(len(assets))+'.img'
    img.convert('RGB').save(root/name,format='PNG')
    assets.append(dict(name=name,kind=kind,url=url,path=label,width=img.width,height=img.height,regions=regions or []))
def discover(idx,root,language='中文',initial=None):
    """Pair product images with captions; a filename alone cannot establish a workflow."""
    from pathlib import PurePosixPath
    from urllib.parse import unquote
    captions={}
    for doc in [idx.readme]+[x for x in idx.paths if x.endswith('.md')][:18]:
        lines=idx.lines(doc)
        heading=''
        for line in lines[:450]:
            if line.startswith('#'):heading=line.strip('# ')[:70]
            for alt,url in re.findall(r'!\[([^\]]*)\]\(([^ )]+)',line)+[(a.group(1) if (a:=re.search(r'alt=["\']([^"\']+)',tag)) else '',x) for tag,x in re.findall(r'(<img[^>]+src=["\']([^"\']+)[^>]*>)',line)]:
                path=unquote(url.split('?')[0]).strip('/')
                for prefix in ('https://github.com/'+idx.repo+'/raw/','https://raw.githubusercontent.com/'+idx.repo+'/','https://github.com/'+idx.repo+'/blob/'):
                    if path.startswith(prefix):path=path[len(prefix):].partition('/')[2]
                if '://' in path:continue
                import posixpath
                local=posixpath.normpath(str(PurePosixPath(doc).parent/path))
                captions[local if local in idx.files else path]=(alt[:100] or heading).strip()
    out=initial if initial is not None else [];seen=set()
    def rank(path):
        match=re.search(r'[-_.](zh|en|cn)(?:[-_](?:cn|us))?\.',path.lower())
        locale=0 if not match else -1 if (match[1]=='en')==(language=='English') else 1
        return (path not in captions,locale,list(captions).index(path) if path in captions else len(path))
    for p in sorted(idx.files,key=rank):
        if len(out)>=(12 if initial is None else 9):break
        if not re.search(r'\.(png|jpe?g|webp|gif)$',p,re.I):continue
        if p not in captions and not re.search('screenshot|preview|demo|screen|dashboard|example|workspace|interface',p,re.I):continue
        if re.search(r'(?:^|[-_/])(ad|ads|job|hiring|donate|partner)(?:[-_.]|$)',p,re.I):continue
        if re.search('avatar|logo|icon|fixture|snapshot|badge|banner|sponsor|architecture|diagram|workflow|donat|buyme|qrcode|test/',p,re.I):continue
        try:
            with Image.open(io.BytesIO(idx.get(p))) as im:
                if im.width*im.height>16000000:continue
                im.seek(min(100,getattr(im,'n_frames',1)//2))
                signature=im.convert('L').resize((20,20)).tobytes()
                if signature in seen:continue
                seen.add(signature)
                old=len(out)
                picture(root,im,out,'repo','https://github.com/'+idx.repo+'/blob/'+idx.ref+'/'+p,p)
                if old<len(out) and sum('footage' in item for item in out)<3:
                    from backend.acquisition.footage import retain
                    retain(im,out[-1],root)
                if old<len(out):out[-1].update(caption=captions.get(p,''),use='只展示所附产品画面，禁止点击或声称实测')
        except (OSError,ValueError,EOFError,Image.DecompressionBombError):continue
    return out
def capture(run,index):
    root=run.path
    from backend.acquisition.regions import locate
    assets=discover(index,root,run.q['language'])
    locate(root,assets,run)
    b=run.j['brief']
    content=' '.join([b['position'],b['promise'],b['object']]+[x['step'] for x in b['route']])
    repo=index.repo
    pages=[]
    if run.q.get('capture',True) and re.search(r'github',content,re.I) and re.search(r'\bpull requests?\b|\bPR\b|拉取请求|合并请求',content,re.I):
        pages.append(('/pulls','pulls','GitHub · Pull requests'))
    if pages:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as w:
                browser=w.chromium.launch(channel='msedge',headless=True)
                ctx=browser.new_context(viewport={'width':1392,'height':860},color_scheme='light',device_scale_factor=2,accept_downloads=False,service_workers='block',java_script_enabled=False)
                def guard(route):
                    from urllib.parse import urlsplit
                    u=urlsplit(route.request.url)
                    if route.request.method=='GET' and u.scheme=='https' and (u.hostname=='github.com' or u.hostname=='github.githubassets.com') and route.request.resource_type in ['document','stylesheet','font']:
                        return route.continue_()
                    return route.abort()
                ctx.route('**/*',guard)
                page=ctx.new_page()
                for suffix,kind,label in pages:
                    run.check()
                    try:
                        url='https://github.com/'+repo+suffix
                        response=page.goto(url,wait_until='domcontentloaded',timeout=26000)
                        if not response or response.status!=200 or 'github.com/'+repo.lower() not in page.url.lower():continue
                        page.wait_for_timeout(400)
                        if not page.locator('main').count():continue
                        # Preserve the rendered interface. Only retain public controls & landmarks.
                        regions=[]
                        for key,selector in [('create','a[href*="/compare"]')]:
                            obj=page.locator(selector).first
                            if obj.count() and obj.is_visible():
                                b=obj.bounding_box()
                                if b and 8<b['width']<1310 and 0<b['y']<845:regions.append(dict(label=key,x=round((b['x']+b['width']/2)/1392,4),y=round((b['y']+b['height']/2)/860,4)))
                        if kind=='pulls':
                            # Public metadata only; never assign project authorship to an unrelated PR.
                            links=page.locator('a[href*="/pull/"]')
                            if links.count()==0:run.log('当前公开 PR 列表没有可核实的评论素材。')
                        buf=page.screenshot(timeout=8500)
                        picture(root,Image.open(io.BytesIO(buf)),assets,kind,url,label,regions)
                    except Exception as e:run.log('页面未收录 '+label+' · '+type(e).__name__)
                browser.close()
        except Exception as e:run.log('独立浏览器不可用 · '+type(e).__name__)
    run.j['repo']['media']=assets
    save(root/'assets.json',assets)
    run.log('素材登记 · '+str(len(assets))+' 份，无法核实的操作仅作示意')
    return assets
