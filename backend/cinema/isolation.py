"""Docker engine for published Linux applications. No published ports, no host network or credentials."""
import re,os,json,subprocess,time,shutil,secrets,tempfile,threading,io,http.client
from pathlib import Path
from urllib.parse import urlsplit,quote
from backend.core import CACHE
from .environment import update
LOCK=threading.Lock()
HELPER='busybox:1.37.0-musl'
def engine():
    return shutil.which('docker') or str(Path(os.getenv('LOCALAPPDATA',''))/'Programs/DockerDesktop/resources/bin/docker.exe')
def dc(*args,stdin=None,timeout=15,allow=False):
    raise ValueError('Docker is disabled in the offline review branch')

def image_meta(name):
    raw=dc('image','inspect',name,allow=True)
    data=json.loads(raw or b'[]')
    return data[0] if data else None
def documented(idx,discovery):
    docs='\n'.join(idx.lines(idx.readme)[:700])
    refs=[]
    for line in docs.replace(chr(92)+chr(10),' ').splitlines():
        if not re.search(r'\bdocker\s+(run|pull)\b',line):continue
        for hit in re.findall(r'(?:^|\s)((?:ghcr\.io/)?[a-z0-9][a-z0-9._-]+/[a-z0-9][a-z0-9._-]+(?::[\w.-]+)?)(?=\s|$)',line):
            if ':' not in hit:hit+=':latest'
            if hit not in refs:refs.append(hit)
    for name in discovery['images']:
        if name.startswith('-') or '..' in name:continue
        m=re.search(r'(?<![\w./-])'+re.escape(name)+r':([\w][\w.-]{0,60})',docs)
        ref=name+':'+(m[1] if m else 'latest')
        if ref not in refs:refs.append(ref)
    for d in re.findall(r'(?:image:\s*|^\s{2,})((?:ghcr\.io/)?[a-z0-9][a-z0-9._-]+/[a-z0-9][a-z0-9._-]+:[\w.-]+)(?:\s|$)',docs,re.M):
        if d.split('/')[-1].split(':')[0].lower()==idx.repo.split('/')[-1].lower() and d not in refs:refs.append(d)
    return refs[:3]
def ensure(ref,run):
    if not re.fullmatch(r'(?:ghcr\.io/)?[a-z0-9][\w.-]*/[a-z0-9][\w.-]*:[\w.-]+',ref):raise ValueError('未知镜像源')
    meta=image_meta(ref) or image_meta('lk-verified/'+ref)
    if meta:return meta
    if ref.startswith('ghcr.io/') or run.config.get('LK_AUTO_PULL','1')!='1':raise ValueError('需要本地镜像 '+ref)
    from .registry import load
    with LOCK:
        alias=load(ref,dc,CACHE,lambda msg:update(run,'build',msg))
        return image_meta(alias)
def helper():
    folder=CACHE/'helpers';folder.mkdir(exist_ok=True)
    filename=folder/'http-musl'
    with LOCK:
        if not filename.is_file():
            if not image_meta(HELPER):dc('pull',HELPER,timeout=135)
            identity=dc('create','--network=none',HELPER,'true').decode().strip()
            try:
                dc('cp',identity+':/bin/busybox',str(filename.with_suffix('.tmp')))
                filename.with_suffix('.tmp').replace(filename)
            finally:dc('rm','-f',identity,allow=True)
    return filename.resolve()
class Stream:
    def __init__(self,buf):self.buf=buf
    def makefile(self,*args,**kw):return self.buf
class Container:
    isolated=True
    entrypoint='/'
    def __init__(self,run,ref,ports):
        self.name='lk-'+secrets.token_hex(10);self.run=run;self.ref=ref
        image=ensure(ref,run)
        config=image['Config'];self.port=next(iter(ports),None) or int(next(iter(config.get('ExposedPorts') or {'80/tcp':None})).split('/')[0])
        self.meta=dict(kind='docker',image=ref,digest=image['Id'],port=self.port,revision='发行镜像',network='none')
        self.cmd=['run','-d','--pull=never','--rm','--name',self.name,'--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=110','--memory=480m','--cpus=1.6','--log-driver=local','--log-opt=max-size=2m','--log-opt=max-file=2',
                '--mount','type=bind,source='+str(helper())+',target=/opt/lk/busybox,readonly']
        if config.get('User','') in ('','root','0'):
            self.cmd.extend(['--cap-add=SETUID','--cap-add=SETGID','--cap-add=CHOWN','--cap-add=DAC_OVERRIDE'])
        mounts=['/tmp','/run','/var/cache/nginx','/var/log/nginx']+list(config.get('Volumes') or {})
        docs=run.j.get('deploymentPaths',[])
        mounts+=docs[:3]
        for dest in dict.fromkeys(mounts):
            if re.fullmatch(r'/(?:tmp|run|var/[\w/-]+|data|app/data|config)',dest) and '..' not in dest:
                self.cmd+=['--tmpfs',dest+':nosuid,nodev,noexec,rw,mode=1777,size=64m']
    def start(self):
        update(self.run,'build','启动临时容器 · '+self.ref,environment=self.meta)
        dc(*self.cmd,self.meta['digest'],timeout=24)
        for i in range(15):
            self.run.check();time.sleep(.45)
            if i in (1,5,10):
                if not dc('inspect','--format','{{.State.Running}}',self.name,allow=True).startswith(b'true'):break
            try:
                code,_,_=self.exchange('GET','/',{},b'')
                if 100<=code<500:return
            except Exception:continue
        raise ValueError('容器页面无法就绪，可能需要数据库、写入目录或不同的运行端口')
    def close(self):
        try:dc('rm','-f','-v',self.name,timeout=12,allow=True)
        except ValueError:pass
    def exchange(self,method,path,headers,data):
        if len(data)>1800000 or len(path)>3000 or re.search('[\r\n]',path):raise ValueError('请求超出限制')
        host='127.0.0.1:'+str(self.port)
        lines=[method+' '+path+' HTTP/1.1','Host: '+host,'Connection: close','Accept-Encoding: identity','Content-Length: '+str(len(data))]
        for k,v in headers.items():
            if k.lower() in ('accept','content-type','authorization','cookie','accept-language','connect-protocol-version','x-grpc-web','x-user-agent','x-csrf-token') and not re.search('[\r\n]',v):lines.append(k+': '+v)
        # Do not half-close the request stream. Some servers cancel the request context on FIN.
        packet=('\r\n'.join(lines)+'\r\n\r\n').encode()+data
        proc=subprocess.Popen([engine(),'exec','-i',self.name,'/opt/lk/busybox','nc','-w','9','127.0.0.1',str(self.port)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        timer=threading.Timer(12,proc.kill);timer.daemon=True;timer.start()
        try:
            proc.stdin.write(packet);proc.stdin.flush()
            reader=http.client.HTTPResponse(Stream(proc.stdout))
            reader.begin()
            if reader.length is not None and reader.length>18000000:raise ValueError('响应超限')
            body=reader.read(18000001) if method!='HEAD' and reader.status not in (204,304) else b''
            if len(body)>18000000:raise ValueError('响应过大')
        finally:
            timer.cancel()
            if proc.poll() is None:proc.kill()
            proc.wait()
            try:proc.stdin.close()
            except OSError:pass
            proc.stdout.close()
        safe={k.lower():v for k,v in reader.getheaders() if k.lower() in ('content-type','content-encoding','set-cookie','content-language','grpc-status','grpc-message')}
        redirect=reader.getheader('location','')
        if redirect.startswith('/') and not redirect.startswith('//'):safe['location']=redirect
        return reader.status,safe,body
    def request(self,req):
        if req.method not in ('GET','POST','PATCH','PUT','OPTIONS','HEAD'):return
        p=urlsplit(req.url)
        return self.exchange(req.method,p.path+('?'+p.query if p.query else ''),req.all_headers(),req.post_data_buffer or b'')
