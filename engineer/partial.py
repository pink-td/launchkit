"""Recover code and manifests after archive timeout without checkout on the host."""
from source import *
import subprocess as sp,io
def supplement(row):
    _,repo,ref=row
    assert re.fullmatch(r'([0-9a-f]{40}|HEAD)',ref)
    root=DATA/'sources'/safe(repo)/ref
    info=load(root/'info.json')
    if info.get('hash') or ref=='HEAD':return
    bare=root/'db'
    def git(*args,stdin=None,timeout=45):
        return sp.run(['git','--no-lazy-fetch','-c','credential.helper=','-c','core.hooksPath=NUL','-c','fetch.recurseSubmodules=false',*args],input=stdin,capture_output=True,check=True,timeout=timeout,env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_NOSYSTEM':'1'}).stdout
    probe=DATA/'gitprobe'
    if probe.is_dir() and (probe/'FETCH_HEAD').read_text().startswith(ref):bare=probe
    else:
        git('init','--bare',str(bare))
        git('-C',str(bare),'fetch','--no-tags','--depth=1','--filter=blob:limit=96k','https://github.com/'+repo+'.git',ref,timeout=400)
    files=git('-C',str(bare),'ls-tree','-rz',ref).split(b'\0')
    entries=[]
    for file in filter(None,files):
        meta,raw=file.split(b'\t',1)
        mode,kind,oid=meta.split()
        name=raw.decode('utf-8','replace')
        if kind!=b'blob' or '\\' in name or name.startswith('/') or '..' in name.split('/'):continue
        entries.append((name,oid))
    if not 0<len(entries)<95000:raise ValueError('too many paths')
    missing=[]
    with zipfile.ZipFile(root/'new.zip','w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        z.comment=ref.encode()
        for i in range(0,len(entries),1300):
            pack=entries[i:i+1300]
            stream=io.BytesIO(git('-C',str(bare),'cat-file','--batch',stdin=b''.join(oid+b'\n' for _,oid in pack)))
            for name,oid in pack:
                h=stream.readline().split()
                assert h[0]==oid
                if h[-1]==b'missing':missing.append(name);continue
                blob=stream.read(int(h[-1]));assert stream.read(1)==b'\n'
                z.writestr('repo/'+name,blob)
        z.writestr('repo/.lk-omitted', '\n'.join(missing))
    path=root/'source.zip';(root/'new.zip').replace(path)
    save(root/'info.json',dict(info,ref=ref,bytes=path.stat().st_size,hash=sha(path),filtered=True,omitted=len(missing),files=len(entries)))
    print(repo,len(entries),len(missing),flush=True)
def attempt(row):
    try:supplement(row)
    except Exception as e:print(row[1],type(e).__name__,getattr(e,'stderr',b'')[-140:],flush=True)
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(6) as pool:list(pool.map(attempt,listing('cohort')))
