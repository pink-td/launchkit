"""Bounded static hosting, source bundling, and runtime discovery."""
from pathlib import Path
from urllib.parse import urlsplit,unquote
import hashlib,json,re,os,shutil,subprocess,tempfile,time,mimetypes
from backend.core import ROOT,save
from backend.acquisition.demo import ALLOWED,entries
from backend.understanding.repository import SECRET

def update(run,stage,text,**kw):
    b=run.j.setdefault('builder',{'events':[]})
    b.update(stage=stage,**kw)
    b['events'].append(dict(step=stage,message=text))
    b['events']=b['events'][-48:]
    save(run.path/'builder.json',b)
    run.log('Demo Builder · '+text,'directing',max(3,run.j.get('percent',0)))

def safe_path(s):
    return (bool(s) and len(s)<219 and not re.search(r'(^|/)(\.|node_modules/|__MACOSX/|(?:con|prn|aux|nul|com\d|lpt\d)(?:[./]|$))|[:\\\x00-\x1f<>*?"|]|\.\.|[. ](/|$)|password|secret|credentials',s,re.I)
            and not s.startswith('/'))

def archive(idx):
    if not getattr(idx,'archive',None):return {}
    return {s:z for z in idx.archive.infolist() if not z.is_dir() and (s:=z.filename.partition('/')[2]) and safe_path(s) and z.file_size<12000000 and z.file_size<max(1,z.compress_size)*240}

def discover(idx):
    files=archive(idx)
    pages=list(dict.fromkeys(entries(idx)+[p for p in files if re.search(r'(^|/)(?:dist|build|public)/index.html$',p,re.I)]))
    manifests=[p for p in files if p.endswith(('package.json','Dockerfile','compose.yaml','docker-compose.yml','go.mod','pyproject.toml','Cargo.toml'))]
    docs='\n'.join(idx.lines(idx.readme)[:700])
    images=[]
    for link in re.findall(r'(?:hub\.docker\.com/r/|docker\s+pull\s+|docker\s+run\s+(?:--?[\w-]+\s+)*)([a-z0-9_.-]+/[a-z0-9_.-]+)',docs):
        if link not in images and re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,49}/[a-z0-9][a-z0-9_.-]{0,59}',link):images.append(link)
    for link in re.findall(r'\b(ghcr\.io/[a-z0-9_.-]+/[a-z0-9_.-]+)',docs.lower()):
        if link not in images:images.append(link)
    ports=[int(p) for p in re.findall(r'(?:localhost:|127\.0\.0\.1:|(?:-p|--publish)\s+\d+:)(\d+)',docs) if 1<=int(p)<=65535]
    return dict(pages=pages[:15],manifests=manifests[:18],images=images[:3],ports=list(dict.fromkeys(ports))[:5],archive=bool(files))

class Site:
    isolated=False
    def __init__(self,idx,entry):
        self.idx=idx;self.files=archive(idx);self.entry=entry
        self.root=entry.rpartition('/')[0];self.overlay={}
        self.meta=dict(kind='static',entry=entry,revision=idx.ref)
        self.entrypoint='/'+entry.rsplit('/',1)[-1]
        if self.entrypoint=='/index.html':self.entrypoint='/'
    def read(self,p):
        return self.idx.archive.read(self.files[p])
    def resolve(self,s):
        return next((p for root in (self.root,self.root+'/public','') if (p:=(root+'/'+s).lstrip('/')) in self.files),None)
    def build(self,run):
        html=self.read(self.entry).decode('utf8','replace')
        scripts=re.findall(r'<script\b[^>]*\bsrc=["\']([^"\']+)',html,re.I)
        for url in scripts:
            s=urlsplit(url)
            if s.netloc or s.scheme:
                # Map an external library reference only to an existing identical filename in the archive.
                filename=s.path.rsplit('/',1)[-1]
                found=[f for f in self.files if f.rsplit('/',1)[-1]==filename]
                if len(found)==1 and filename.endswith('.js'):
                    self.overlay['_vendored/'+filename]=self.read(found[0])
                    html=html.replace(url,'/_vendored/'+filename)
                    self.overlay[self.entrypoint[1:] or 'index.html']=html.encode()
                continue
            path=self.resolve(s.path.lstrip('/').removeprefix('./'))
            if not path:continue
            body=self.read(path)[:65000].decode('utf8','replace')
            if path.endswith(('.tsx','.ts','.jsx')) or re.search(r'\b(?:from|import)\s*["\'][@\w]',body):
                update(run,'build','编译前端入口 '+path)
                self.bundle(run,path)
                html=html.replace(url,'/app.js')
                if 'app.css' in self.overlay:html=html.replace('</head>','<link rel="stylesheet" href="/app.css"></head>')
                self.overlay[self.entrypoint[1:] or 'index.html']=html.encode()
                self.meta['kind']='esbuild'
                break
    def bundle(self,run,entry):
        # Source only. No OS commands are accepted from any repository or from the model.
        node=shutil.which('node')
        if not node:raise ValueError('缺少 Node.js')
        home=Path(os.environ.get('LK_NODE_ROOT') or os.environ.get('LK_CONFIG',ROOT/'.env')).resolve()
        if home.is_file():home=home.parent
        if not (home/'node_modules/esbuild').is_dir():home=ROOT
        total=0
        with tempfile.TemporaryDirectory(dir=run.path) as tmp:
            where=Path(tmp)
            for k,z in self.files.items():
                if not k.endswith(('.ts','.tsx','.js','.jsx','.json','.css','.png','.svg','.jpeg','.jpg','.webp','.gif','.ttf','.woff','.woff2','.mjs')) or k.endswith(('package.json','tsconfig.json','jsconfig.json')):continue
                f=(where/k).resolve()
                if not f.is_relative_to(where) or len(str(f))>248:continue
                total+=z.file_size
                if total>75000000:raise ValueError('前端构建超过 75 MB 本地预算')
                f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(self.read(k))
            env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','TEMP','SYSTEMROOT','TMP','WINDIR','PATHEXT')}
            p=subprocess.run([node,str(Path(__file__).with_name('compile.cjs')),str(home),str(where),entry,self.root],cwd=home,env=env,timeout=27,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if p.returncode:
                misses=re.findall(r'Could not resolve "([^"]+)"',p.stderr.decode('utf8','replace'))
                raise ValueError('需要预构建应用或缺失前端依赖 '+', '.join(dict.fromkeys(misses[:6]))[:115])
            for f in (where/'_output').rglob('*'):
                if f.is_file():self.overlay[f.relative_to(where/'_output').as_posix()]=f.read_bytes()
    def request(self,req):
        if req.method!='GET':return
        s=unquote(urlsplit(req.url).path).lstrip('/') or 'index.html'
        if not safe_path(s):return
        name=s
        if s in self.overlay:data=self.overlay[s]
        elif Path(s).suffix.lower() in ALLOWED|{'.avif','.wasm','.webmanifest'} and (p:=self.resolve(s)):data=self.read(p)
        elif req.resource_type=='document':
            name='index.html';data=self.overlay.get(name) or self.read(self.entry)
        else:return
        mt={'.mjs':'application/javascript','.js':'application/javascript','.css':'text/css','.html':'text/html'}.get(Path(name).suffix) or mimetypes.guess_type(name)[0] or 'application/octet-stream'
        return (200,{'content-type':mt},data)
    def close(self):pass
