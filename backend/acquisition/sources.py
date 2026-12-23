"""Bounded discovery from docs, public release metadata, supplied images and video."""
import json, re, io, time, ssl,socket,ipaddress,http.client,mimetypes,zipfile,subprocess,tempfile
from pathlib import Path
from urllib.parse import urlsplit,urljoin,quote
from PIL import Image
from backend.acquisition.capture import picture
from backend.acquisition.footage import retain
from backend.core import DATA,save
from backend.understanding.repository import SECRET
UPLOADS=DATA/'workspace'/'uploads'
def fetch(url,limit=5500000,timeout=5):
    # Validate each hop and pin the address for the TLS connection.
    for _ in range(4):
        u=urlsplit(url);host=u.hostname
        if not host or u.scheme!='https' or u.username or u.password or u.port not in (None,443) or not re.fullmatch(r'[a-zA-Z0-9.-]+',host):raise ValueError('expected public https')
        ip=ipaddress.ip_address(socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM)[0][4][0])
        if not ip.is_global or ip.is_multicast:raise ValueError('not public')
        c=http.client.HTTPSConnection(host,443,timeout=timeout)
        try:
            raw=socket.create_connection((str(ip),443),timeout=timeout)
            c.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=host)
            c.request('GET',quote(u.path or '/',safe='/%-_.~:@')+('?' + u.query if u.query else ''),headers={'User-Agent':'LaunchKit-public-asset/1','Accept-Encoding':'identity'})
            resp=c.getresponse()
            if resp.status in (301,302,303,307,308):url=urljoin(url,resp.getheader('location') or '');continue
            if resp.status!=200 or int(resp.getheader('content-length') or 0)>limit:raise ValueError('unavailable')
            content=resp.read(limit+1)
            if len(content)>limit:raise ValueError('too large')
            return content,resp.getheader('content-type','').split(';')[0],url
        finally:c.close()
    raise ValueError('redirects')
def video(run,blob,assets,origin,label):
    import imageio_ffmpeg
    with tempfile.TemporaryDirectory(dir=run.path) as d:
        folder=Path(d);f=folder/'media'
        f.write_bytes(blob)
        cmd=[run.config.get('FFMPEG') or imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm,gif,avi','-max_pixels','16000000','-i',str(f),'-an','-t','20','-vf',"fps=10,scale='min(iw,1440)':'min(ih,1080)':force_original_aspect_ratio=decrease",'-q:v','3','-frames:v','200',str(folder/'%04d.jpg')]
        subprocess.run(cmd,timeout=42,stdin=subprocess.DEVNULL,capture_output=True,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        files=sorted(folder.glob('*.jpg'))
        if len(files)<3:return
        old=len(assets)
        with Image.open(files[len(files)//2]) as im:picture(run.path,im,assets,origin,'',label)
        if len(assets)==old:return
        with zipfile.ZipFile(run.path/(Path(assets[-1]['name']).stem+'.clip'),'w') as z:
            for i,p in enumerate(files):z.write(p,str(i)+'.jpg')
        assets[-1]['footage']=dict(times=[i/10 for i in range(len(files))],duration=len(files)/10)
def ingest(run,assets,blob,origin,label,mime='',url=''):
    if len(assets)>=12:return
    if mime.startswith('video/') or re.search(r'\.(mp4|mov|webm)$',label,re.I) or blob[4:8]==b'ftyp' or blob[:4]==b'\x1aE\xdf\xa3':
        return video(run,blob,assets,origin,label)
    if b'<svg' in blob[:400] and origin!='upload':
        from playwright.sync_api import sync_playwright
        from backend.acquisition.demo import session
        with sync_playwright() as w:
            b=session(w)
            try:
                page=b.new_page(java_script_enabled=False,viewport={'width':1440,'height':900})
                page.route('**/*',lambda r:r.fulfill(body=blob,content_type='image/svg+xml') if r.request.url=='https://preview.invalid/image.svg' else r.abort())
                page.goto('https://preview.invalid/image.svg',timeout=6000)
                blob=page.screenshot(timeout=3500)
            finally:b.close()
    with Image.open(io.BytesIO(blob)) as im:
        if im.format not in ('PNG','GIF','WEBP','JPEG') or im.width*im.height>16000000:return
        old=len(assets);im.seek(min(80,getattr(im,'n_frames',1)//2))
        picture(run.path,im,assets,origin,url,label)
        if len(assets)>old:retain(im,assets[-1],run.path)
def links(idx):
    docs=[idx.readme]+[x for x in idx.paths if re.search(r'(^|/)(demo|examples?|usage|screenshots?|getting.started)\.md$',x,re.I)][:5]
    result=[]
    for f in docs:
        for line in idx.lines(f)[:400]:
            if SECRET.search(line):continue
            for url in re.findall(r'https://[^\s<>)"\'\]]+',line):
                u=urlsplit(url);p=u.path.lower()
                if any(k in url.lower() for k in ('badge','shields.io','donate','sponsor','avatar','logo','tracking','visitor','utm_')):continue
                if u.hostname=='github.com' and not p.startswith('/user-attachments/'):continue
                if u.hostname=='raw.githubusercontent.com' and p.startswith('/'+idx.repo.lower()+'/'):continue
                if re.search(r'\.(png|gif|jpe?g|webp|mp4|mov|webm|svg)$',p) or 'user-attachments' in url:kind='file'
                elif re.search('demo|playground|try it|live preview|homepage|official site|官网|演示|文档|documentation|github.io',line,re.I):kind='page'
                else:continue
                if not u.query and (kind,url) not in result:result.append((kind,url))
    return result[:22]
def extras(run,idx,assets):
    status=[]
    def attempt(data,kind,label,mime='',url=''):
        before=len(assets)
        try:ingest(run,assets,data,kind,label,mime,url)
        except Exception as e:status.append([label[:90],type(e).__name__]);return
        status.append([label[:90],'ok' if len(assets)>before else 'skip'])
    for id in run.q.get('uploads',[]):
        if re.fullmatch('[a-f0-9]{32}',id):
            p=UPLOADS/id
            if p.is_file():attempt(p.read_bytes(),'upload','用户提供 '+id[:6])
    for f in [x for x in idx.files if re.search(r'\.(mp4|webm|mov)$|(?:sample|demo|screen|usage|preview).*\.svg$',x,re.I)][:3]:
        if len(assets)>=11:break
        try:attempt(idx.get(f),'repo',f)
        except OSError:continue
    candidates=links(idx)
    if run.q.get('capture',True) and run.q.get('external'):
        deadline=time.monotonic()+31
        if not assets:
            try:
                raw,_,_=fetch('https://api.github.com/repos/'+idx.repo+'/releases/latest',512000)
                release=json.loads(raw)
                for a in release.get('assets',[])[:25]:
                    if a.get('content_type','').startswith(('image/','video/')) and a.get('size',0)<12500000:candidates.insert(0,('file',a['browser_download_url']))
            except Exception:pass
        for kind,url in candidates[:6]:
            if time.monotonic()>deadline or len(assets)>=11:break
            run.check()
            try:
                body,mime,final=fetch(url,12000000)
                if mime=='text/html':
                    html=body.decode('utf8','ignore')
                    imgs=re.findall(r'<(?:img|video|source)\b[^>]*?\s(?:src|poster)=["\']([^"\']+)',html,re.I)
                    for ref in [i for i in imgs if re.search(r'demo|preview|product|screen|example|\.webm|\.gif|\.mp4',i,re.I)][:2]:
                        link=urljoin(final,ref)
                        if time.monotonic()>deadline or urlsplit(link).query:break
                        data,mt,_=fetch(link,12000000)
                        attempt(data,'site',urlsplit(link).path,mt,link)
                else:attempt(body,'external',urlsplit(url).path,mime,url)
            except Exception as e:status.append([url[:100],type(e).__name__])
    save(run.path/'discovery.json',dict(links=candidates,decisions=status))
    return candidates
