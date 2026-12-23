"""In-memory mirror for small public single-platform images behind a Desktop proxy."""
import tarfile,hashlib,io,json,re,shutil,httpx
from concurrent.futures import ThreadPoolExecutor
def load(ref,dc,cache,notify):
    name,tag=ref.split(':')
    if not re.fullmatch('[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*',name):raise ValueError('仅支持公开 Hub 镜像')
    with httpx.Client(timeout=26,follow_redirects=True) as c:
        token=c.get('https://auth.docker.io/token',params={'service':'registry.docker.io','scope':'repository:'+name+':pull'}).raise_for_status().json()['token']
        headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'}
        url='https://registry-1.docker.io/v2/'+name+'/'
        def get(k):
            r=c.get(url+'manifests/'+k,headers=headers).raise_for_status()
            if k.startswith('sha256:') and k!='sha256:'+hashlib.sha256(r.content).hexdigest():raise ValueError('清单校验失败')
            return r.json()
        m=get(tag)
        if 'manifests' in m:m=get(next(x['digest'] for x in m['manifests'] if x.get('platform',{}).get('architecture')=='amd64' and x['platform'].get('os')=='linux'))
        items=[m['config']]+m['layers'];amount=sum(x['size'] for x in items)
        if amount>68*1024**2 or len(items)>42 or shutil.disk_usage(cache).free<360*1024**2+4*amount:raise ValueError('镜像大小或系统空间超限')
        notify('校验并下载公开运行映像 '+ref+' · '+str(amount//1048576)+' MB')
        def fetch(x):
            key=x['digest']
            if not re.fullmatch('sha256:[0-9a-f]{64}',key):raise ValueError('镜像摘要无效')
            for trial in range(3):
                try:
                    raw=bytearray()
                    with c.stream('GET',url+'blobs/'+key,headers=headers) as response:
                        response.raise_for_status()
                        for data in response.iter_raw():
                            raw.extend(data)
                            if len(raw)>x['size']:raise ValueError('镜像长度超限')
                    if key!='sha256:'+hashlib.sha256(raw).hexdigest():raise ValueError('镜像内容校验失败')
                    return raw
                except (httpx.HTTPError,ValueError):
                    if trial==2:raise ValueError('公开镜像分层下载失败') from None
        with ThreadPoolExecutor(4) as pool:parts=list(pool.map(fetch,items))
        buf=io.BytesIO()
        with tarfile.open(fileobj=buf,mode='w') as z:
            def put(n,b):
                k=tarfile.TarInfo(n);k.size=len(b);z.addfile(k,io.BytesIO(b))
            put('config.json',parts[0])
            layers=[]
            for i,b in enumerate(parts[1:]):
                key='layer'+str(i)+'.tar.gz'
                put(key,b);layers.append(key)
            alias='lk-verified/'+name+':'+tag
            put('manifest.json',json.dumps([dict(Config='config.json',RepoTags=[alias],Layers=layers)]).encode())
        dc('load',stdin=buf.getvalue(),timeout=110)
        return alias
