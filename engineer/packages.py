"""Host package gateway. GET only to fixed origins; no ambient credentials or redirects."""
import httpx,threading,re,os,hashlib,shutil,uuid
from urllib.parse import unquote,urlsplit
from source import DATA
HTTP=httpx.Client(timeout=20,trust_env=False,follow_redirects=False)
def target(raw):
    p=unquote(raw)
    if len(p)>340 or '..' in p or not re.fullmatch(r'/[a-zA-Z0-9@_+./~-]+',p):raise ValueError()
    if re.fullmatch(r'/npm/(?:@[\w.-]+/)?[\w.-]+(?:/-/[\w.+~-]+\.tgz)?',p):
        return 'https://registry.npmjs.org/'+raw[5:]
    if re.fullmatch('/simple/[a-zA-Z0-9._-]+/',p):return 'https://pypi.org'+p
    if re.fullmatch('/packages/[a-f0-9]+/[a-f0-9]+/[a-f0-9]+/[a-zA-Z0-9+._-]+',p):return 'https://files.pythonhosted.org'+p
    raise ValueError()
class Broker:
    def __init__(self):
        self.limit=450*1024**2;self.count=0
        self.cache=DATA/'packages';self.cache.mkdir(exist_ok=True,parents=True)
    def answer(self,path):
        try:
            url=target(path)
            self.count+=1
            if self.limit<0 or self.count>4400:raise ValueError()
            npm=path.startswith('/npm/')
            typ='application/octet-stream'
            if path.startswith('/simple/'):typ='text/html'
            elif npm and not path.endswith('.tgz'):typ='application/json'
            p=self.cache/hashlib.sha256(url.encode()).hexdigest()
            if p.exists():body=p.read_bytes()
            else:
                headers=dict(Accept='application/vnd.npm.install-v1+json' if npm else '*/*')
                with HTTP.stream('GET',url,headers=headers) as res:
                    if res.status_code!=200:return res.status_code,typ,b''
                    body=bytearray()
                    for b in res.iter_bytes(131072):
                        body.extend(b)
                        if len(body)>32*1024**2:raise ValueError()
                    body=bytes(body)
                if shutil.disk_usage(p.parent).free>6*1024**3:
                    tmp=p.with_suffix('.'+uuid.uuid4().hex)
                    tmp.write_bytes(body);tmp.replace(p)
            self.limit-=len(body)
            if typ=='application/json':body=body.replace(b'https://registry.npmjs.org/',b'http://127.0.0.1:8123/npm/')
            if typ=='text/html':body=body.replace(b'https://files.pythonhosted.org/',b'http://127.0.0.1:8123/')
            return 200,typ,body
        except Exception:return 403,'text/plain',b''
