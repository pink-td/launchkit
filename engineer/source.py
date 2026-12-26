"""Immutable inputs. No repository code executes in this process."""
from pathlib import Path
import os,sys,json,re,time,zipfile,shutil,hashlib,concurrent.futures,httpx
BASE=Path(__file__).resolve().parent
DATA=Path(os.getenv('LK_DATA',BASE/'runs')).resolve()
def listing(name):
    return [l.split('\t') for l in (BASE/(name+'.tsv')).read_text('utf8').splitlines() if l]
def save(p,val):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.pending')
    tmp.write_text(json.dumps(val,ensure_ascii=False,indent=1),'utf8')
    tmp.replace(p)
def load(p):
    return json.loads(p.read_text('utf8')) if p.is_file() else {}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def safe(repo):
    if not re.fullmatch(r'[\w.-]{1,70}/[\w.-]{1,120}',repo,re.ASCII) or '..' in repo or '.' in repo.split('/'):raise ValueError('repository')
    return repo
def fetch(url,dst,limit,secs=210):
    start=time.monotonic()
    with httpx.stream('GET',url,headers={'User-Agent':'LaunchKit-workspace','Accept-Encoding':'identity'},timeout=40,follow_redirects=False) as r:
        r.raise_for_status()
        with dst.open('wb') as f:
            for chunk in r.iter_bytes(131072):
                if time.monotonic()-start>secs:raise TimeoutError('total')
                if len(chunk)+f.tell()>limit:raise ValueError('archive budget')
                f.write(chunk)
def get(row):
    group,repo,ref=row
    root=DATA/'sources'/safe(repo)/ref
    if not re.fullmatch(r'(HEAD|[0-9a-f]{40})',ref):raise ValueError('ref')
    root.mkdir(exist_ok=True,parents=True)
    zipfilep=root/'source.zip';info=root/'info.json'
    if zipfilep.exists() and load(info).get('hash')==sha(zipfilep):return root
    tmp=root/'job.part'
    errors=[]
    for attempt in range(2):
        try:
            if shutil.disk_usage(DATA).free<5*1024**3:raise OSError('storage floor')
            prev=Path(os.environ.get('LK_PREVIOUS',DATA))/'workspace/v4/sources8'/repo/ref/'full.zip'
            if not attempt and prev.is_file():shutil.copyfile(prev,tmp)
            else:fetch('https://codeload.github.com/'+repo+'/zip/'+ref,tmp,170*1024**2,280)
            with zipfile.ZipFile(tmp) as z:
                actual=z.comment.decode('ascii')
                if not re.fullmatch('[a-f0-9]{40}',actual) or ref not in ['HEAD',actual]:raise ValueError('incorrect revision')
                if sum(x.file_size for x in z.infolist())>1200*1024**2:raise ValueError('expanded size')
                if len(z.infolist())>95000:raise ValueError('entry count')
            tmp.replace(zipfilep)
            save(info,dict(repo=repo,ref=actual,bytes=zipfilep.stat().st_size,hash=sha(zipfilep),errors=errors))
            return root
        except Exception as e:
            errors.append(str(e)[:140]);tmp.unlink(missing_ok=True)
            if 'budget' in str(e) or 'expanded' in str(e):break
            time.sleep(1)
    save(info,dict(repo=repo,errors=errors))
    return root
def work(row):
    path=get(row);m=load(path/'info.json')
    print(row[1],m.get('bytes',m['errors']),flush=True)
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(7) as pool:
        list(pool.map(work,listing('probe')+listing('cohort')))
