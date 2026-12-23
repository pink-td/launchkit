"""Static GitHub index. Never checkout, import or run repository content."""
import ast, re, zipfile, json
from backend.core import digest
SKIP=re.compile(r'(^|/)(\.|vendor/|dist/|build/|node_modules/|third.party/|generated/|__pycache__/|coverage/)|(\.min\.|\.lock$|credentials|password|\.pem$|private.key|secrets?\.)',re.I)
DOC=re.compile(r'(readme|changelog|\.(mdx?|rst|txt|adoc)$)',re.I)
CODE=re.compile(r'\.(py|[jm]sx?|ts|tsx|rs|go|java|scala|cs|php|rb|swift|kt|cpp|c|h|vue|svelte|html|sh|lua|proto|ex|dart|sql)$',re.I)
SECRET=re.compile(r"(?:[a-z0-9_]*(?:api[_-]?key|access[_-]?token|password|secret)[\s'\"]*[:=]\s*['\"][^'\"]{5,}|bearer\s+\S+|(?:sk-|ghp_|github_pat_)[a-zA-Z0-9_-]{12,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|https?://[^/\s]+:[^/\s]+@)",re.I)
from backend.understanding.github import acquire,public_get as fetch
def valid(p):
    return p and not SKIP.search(p) and '..' not in p and len(p)<260 and not any(c in p for c in '\\:\0') and not p.startswith('/')
def tokens(q):return list(dict.fromkeys(re.findall(r'[a-z_][a-z0-9_]{1,}|[\u4e00-\u9fff]{2,8}',q.lower())))[:14]
class Index:
    def __init__(self,repo,ref,path):
        self.repo=repo;self.ref=ref;self.archive=zipfile.ZipFile(path)
        self.files={}
        for z in self.archive.infolist():
            p=z.filename.partition('/')[2]
            if valid(p) and not z.is_dir() and z.file_size<=7500000 and z.file_size<250*max(1,z.compress_size):self.files[p]=z
        self.start()
    def get(self,p):return self.archive.read(self.files[p])
    def close(self):self.archive.close()
    def start(self):
        self.facts={};self.visited=set();self.texts={};self.terms={};self.total=0
        self.paths=[p for p in self.files if CODE.search(p) or DOC.search(p) or p.endswith(('package.json','pyproject.toml','Cargo.toml','go.mod'))]
        self.paths.sort(key=lambda p:(0 if re.match('^readme',p,re.I) else 1,p.count('/'),len(p),p))
        if not self.paths:raise ValueError('没有找到可读文档或源文件。')
        self.readme=next((p for p in self.paths if 'readme' in p.lower()),self.paths[0])
    def lines(self,p):
        if p not in self.files or p not in self.paths:return []
        if p not in self.texts:
            if self.total>90*1024**2 or len(self.texts)>3600:return []
            if getattr(self.files[p],'file_size',0)>1100000:return []
            data=self.get(p)[:1000000];self.total+=len(data)
            self.texts[p]=data.decode('utf-8','replace').splitlines()[:15000] if b'\0' not in data[:500] else []
        return self.texts[p]
    def row(self,p,i,s):
        s=" ".join(s.split())[:310]
        if len(s)<3 or SECRET.search(s):return
        tag='doc' if DOC.search(p) else 'example' if re.search(r'test|demo|example|fixture|spec\.',p,re.I) else 'implementation'
        key="E"+str(len(self.facts)+1)
        if (p,i) not in self.terms:
            self.terms[p,i]=key;self.facts[key]=dict(id=key,file=p,line=i,text=s,kind=tag)
        self.visited.add(p)
        return self.terms[p,i]
    def read(self,path,at=1,count=18):
        return [k for n,s in enumerate(self.lines(path)[at-1:at-1+count],at) if (k:=self.row(path,n,s))]
    def overview(self):
        keys=[]
        for n,line in enumerate(self.lines(self.readme)[:240],1):
            if len(keys)>=25:break
            if re.match(r'\s*(?:!|<|https?:|\[!|---|#\s*$|\x60{3}$)',line) or len(line)>460:continue
            if k:=self.row(self.readme,n,line):keys.append(k)
        if not keys:keys=self.read(self.readme,1,42)
        return {"repo":self.repo,"version":self.ref[:9],"total_files":len(self.paths),"root":list(dict.fromkeys(p.split('/')[0] for p in self.paths))[:45],"intro":self.view(keys),"paths":self.paths[:22]}
    def view(self,ids):
        return [[i,self.facts[i]['file'],self.facts[i]['line'],self.facts[i]['text']] for i in dict.fromkeys(ids) if i in self.facts]
    def ranked(self,q):
        t=tokens(q)
        return sorted(self.paths,key=lambda p:(-sum(1 for a in t if a in p.lower()),p.count('/'),len(p)))
    def search(self,q,kind="search",path=''):
        terms=tokens(q)
        if not terms:return []
        results=[]
        for p in self.ranked(q)[:getattr(self,'scan',1200)]:
            if path and path.lower() not in p.lower():continue
            if kind=='docs' and not DOC.search(p):continue
            if kind not in ('docs','search') and DOC.search(p):continue
            hits=[]
            for i,l in enumerate(self.lines(p),1):
                if len(l)>520 or len(l)<4 or SECRET.search(l):continue
                low=l.lower()
                k=sum(3 for x in terms if x in low)
                if not k:continue
                if kind=='definition' and not re.search(r'\b(def|class|fn|func|function|const|interface|struct|export|public)\b',low):continue
                if kind=='callers' and '(' not in low:continue
                k+=sum(1 for x in terms if x in p.lower())+int(bool(re.search(r'\b(return|await|send|yield|export|emit|render)\b',low)))
                if l.lstrip().startswith(('#','//','*')):k-=1
                hits.append((-k,p,i,l))
            results.extend(sorted(hits)[:3])
        return [k for _,p,i,l in sorted(results)[:10] if (k:=self.row(p,i,l))]
    def tool(self,action):
        tool=str(action.get("tool",""));q=str(action.get('query',''))[:150];p=str(action.get('path',''))[:260]
        try:line=max(1,min(15000,int(action.get("line",1))))
        except Exception:line=1
        if tool=='files':return self.ranked(q)[:26]
        if tool=='read':ids=self.read(p,line,22)
        elif tool=='function' and p.endswith('.py'):
            try:
                tree=ast.parse('\n'.join(self.lines(p)))
                fn=next(x for x in ast.walk(tree) if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==q)
                ids=self.read(p,fn.lineno,min(36,fn.end_lineno-fn.lineno+1))
            except (SyntaxError,ValueError,StopIteration):ids=self.search(q,'definition',p)
        elif tool in ('search','docs','definition','callers','function'):ids=self.search(q,tool,p)
        else:return []
        return self.view(ids)[:24]
    def report(self):
        return dict(repo=self.repo,name=self.repo.split('/')[1],ref=self.ref,facts=list(self.facts.values()),media=[],notices=[],
            coverage=dict(files=sorted(self.visited),indexed=len(self.paths),searched=len(self.texts),implementation=sum(f["kind"]=='implementation' for f in self.facts.values()),examples=sum(f['kind']=='example' for f in self.facts.values())))
class Sparse(Index):
    scan=12
    def __init__(self,repo,ref,d):
        self.repo=repo;self.ref=ref;self.directory=d;self.fetches=0
        tree=json.loads(fetch(f'https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1',20000000))
        self.files={i['path']:None for i in tree['tree'] if i['type']=='blob' and valid(i['path']) and i.get('size',0)<5000000}
        self.start()
    def close(self):pass
    def get(self,p):
        from urllib.parse import quote
        f=self.directory/digest(p)
        if f.exists():return f.read_bytes()
        if self.fetches>=30:return b''
        self.fetches+=1
        try:
            data=fetch(f"https://raw.githubusercontent.com/{self.repo}/{self.ref}/"+quote(p),5500000,9)
            f.write_bytes(data);return data
        except Exception:return b''

