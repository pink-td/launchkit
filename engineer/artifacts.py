"""Host fetches public releases and OCI blobs. Extraction is confined to the VM."""
import httpx,re,zipfile,os,hashlib,json,shutil,uuid,threading,concurrent.futures,subprocess as sp,time
from pathlib import Path
from urllib.parse import urlsplit,urljoin,quote
from source import DATA,sha,safe
HTTP=httpx.Client(timeout=26,trust_env=False)
locker=threading.Lock()
def download(url,path,headers,expected='',size=125*1024**2,limit=85):
    start=time.monotonic()
    if path.is_file() and (not expected or sha(path)==expected):return
    if shutil.disk_usage(DATA).free<5*1024**3:raise ValueError('disk budget')
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.'+uuid.uuid4().hex)
    try:
        for _ in range(4):
            with HTTP.stream('GET',url,headers=headers) as r:
                if r.is_redirect:
                    url=urljoin(url,r.headers['location'])
                    u=urlsplit(url)
                    if u.scheme!='https' or u.username or not re.fullmatch(r'([a-zA-Z0-9.-]+[.])?(githubusercontent[.]com|github[.]com|docker[.]com|cloudflarestorage[.]com|docker[.]io|ghcr[.]io)',u.hostname or ''):raise ValueError('unapproved archive host')
                    headers={}
                    continue
                if r.status_code!=200:raise ValueError('asset HTTP '+str(r.status_code))
                if int(r.headers.get('content-length') or 0)>size:raise ValueError('archive exceeds budget')
                with tmp.open('wb') as out:
                    for piece in r.iter_bytes(131072):
                        if out.tell()+len(piece)>size or time.monotonic()-start>limit:raise TimeoutError('asset transfer budget')
                        out.write(piece)
                if expected and expected!=sha(tmp):raise ValueError('artifact digest')
                tmp.replace(path)
                return
        raise ValueError('too many redirects')
    finally:tmp.unlink(missing_ok=True)
class Assets:
    def __init__(self,repo,src,machine,data):
        self.repo=safe(repo);self.vm=machine;self.data=data;self.rel=None
        self.paths='';self.pulls=0;self.omitted=None
        if src.is_file():
            with zipfile.ZipFile(src) as z:
                if data.get('source',{}).get('filtered') and 'repo/.lk-omitted' in z.namelist():
                    self.omitted=set(z.read('repo/.lk-omitted').decode().splitlines())
                for p in z.infolist():
                    if p.file_size<200000 and re.search(r'/(?:readme[^/]*|[^/]*compose[^/]*ya?ml|docker[^/]*md|install[^/]*md)$',p.filename,re.I):
                        self.paths+=z.read(p).decode('utf8','ignore').lower()+'\n'
                        if len(self.paths)>1300000:break
    def retrieve(self,path):
        # Authorize individual large objects only from the immutable tree of this job.
        ref=self.data["source"].get("ref","")
        if not re.fullmatch("[0-9a-f]{40}",ref) or self.omitted is None or path not in self.omitted:raise ValueError("not in omitted list")
        if len(self.data.get("retrieved",[]))>=12:raise ValueError("selective download budget")
        url="https://raw.githubusercontent.com/"+self.repo+"/"+ref+"/"+quote(path)
        p=DATA/"assets"/hashlib.sha256(url.encode()).hexdigest()
        download(url,p,{},size=24*1024**2,limit=50)
        self.vm.upload(p,"/tmp/fetched")
        import shlex
        dest=shlex.quote("/work/"+path)
        r=self.vm.shell("install -D -m 644 /tmp/fetched "+dest)
        self.data.setdefault("retrieved",[]).append(dict(path=path,digest=sha(p)))
        return r
    def release(self,name=''):
        if self.rel is None:
            r=HTTP.get('https://api.github.com/repos/'+self.repo+'/releases/latest')
            if r.status_code!=200:raise ValueError('release API status '+str(r.status_code))
            self.rel={v['name']:v for v in r.json()['assets'] if v['size']<=180*1024**2 and not re.search('darwin|macos|arm64|i386|windows|\\.exe$|\\.apk$|\\.dmg$',v['name'],re.I)}
        if name not in self.rel:return dict(available={k:v['size'] for k,v in list(self.rel.items())[:55]})
        obj=self.rel[name];url=obj['browser_download_url']
        if not url.startswith('https://github.com/'+self.repo+'/releases/download/'):raise ValueError('release owner')
        p=DATA/'assets'/hashlib.sha256(url.encode()).hexdigest()
        download(url,p,{},(obj.get('digest') or '').removeprefix('sha256:'),180*1024**2)
        self.vm.upload(p,'/tmp/release')
        self.data.setdefault('assets',[]).append(dict(url=url,digest=sha(p)))
        return dict(path='/tmp/release',name=name,bytes=p.stat().st_size)
    def image(self,reference):
        ref=reference.lower().removeprefix('docker.io/')
        if not re.fullmatch('(?:ghcr.io/)?[a-z0-9._-]+/[a-z0-9._-]+(?::[a-zA-Z0-9_.-]+)?',ref):raise ValueError('use publisher/app:tag or ghcr.io/publisher/app:tag')
        if '..' in ref:raise ValueError('reference')
        name,_,tag=ref.partition(':');tag=tag or 'latest'
        if name not in self.paths and name.removeprefix('ghcr.io/')!=self.repo.lower():raise ValueError('image needs to be referenced by the project')
        self.pulls+=1
        if self.pulls>3:raise ValueError('image attempts')
        if name.startswith('ghcr.io/'):
            reg='https://ghcr.io';name=name[8:];auth=reg+'/token';service='ghcr.io'
        else:reg='https://registry-1.docker.io';auth='https://auth.docker.io/token';service='registry.docker.io'
        token=HTTP.get(auth,params=dict(service=service,scope='repository:'+name+':pull')).json().get('token')
        if not token:raise ValueError('no anonymous pull')
        base=reg+'/v2/'+name+'/'
        hdr={'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json'}
        def manifest(v):
            if not re.fullmatch('[a-zA-Z0-9_.:-]{1,150}',v):raise ValueError()
            r=HTTP.get(base+'manifests/'+v,headers=hdr)
            if r.status_code!=200:raise ValueError('manifest HTTP '+str(r.status_code))
            if v.startswith('sha256:') and hashlib.sha256(r.content).hexdigest()!=v[7:]:raise ValueError('invalid manifest')
            return r.json(),hashlib.sha256(r.content).hexdigest()
        m,dig=manifest(tag)
        if 'manifests' in m:
            pick=next((v for v in m['manifests'] if v.get('platform',{}).get('architecture')=='amd64' and v['platform']['os']=='linux'),None)
            if not pick:raise ValueError('no linux/amd64')
            m,dig=manifest(pick['digest'])
        layers=m['layers']
        if sum(t['size'] for t in layers)>420*1024**2 or len(layers)>70:raise ValueError('image exceeds guest disk budget')
        def blob(t):
            d=t['digest']
            if not re.fullmatch('sha256:[a-f0-9]{64}',d):raise ValueError()
            dst=DATA/'blobs'/d[7:]
            download(base+'blobs/'+d,dst,hdr,d[7:],420*1024**2,100)
            return dst
        cfg=json.loads(blob(m['config']).read_bytes())['config']
        with concurrent.futures.ThreadPoolExecutor(6) as pool:parts=list(pool.map(blob,layers))
        self.vm.shell('mkdir -p /opt/image')
        for part in parts:
            self.vm.upload(part,'/tmp/layer.gz')
            r=self.vm.shell("""tar xf /tmp/layer.gz -C /opt/image --exclude=dev --exclude=proc --exclude=sys --no-overwrite-dir 2>/tmp/image.log || tail -3 /tmp/image.log""",58)
            if r['status']!=0:raise ValueError('extraction '+str(r['status']))
        info={k:cfg.get(k) for k in ('Entrypoint','Cmd','WorkingDir','User','ExposedPorts','Env')}
        self.vm.shell('mkdir -p /opt/image/{dev,proc,sys,tmp}; for p in dev proc sys; do mount --bind /$p /opt/image/$p; done')
        self.data.setdefault('assets',[]).append(dict(image=reference,digest=dig))
        return dict(location='/opt/image',config=info,how='rootfs 解包至 VM 内 /opt/image。按配置用 chroot 执行入口，设置必要 ENV，处理工作目录和数据权限。')
