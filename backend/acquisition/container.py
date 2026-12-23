"""Offline CLI demos, only when Docker and a preloaded runtime are explicitly enabled."""
import shutil,subprocess,io,zipfile,base64,sys,re,secrets,os,json
from backend.understanding.repository import SECRET
from backend.core import save
RUNNER="""import io,sys,json,zipfile,base64,subprocess
q=json.load(sys.stdin)
z=zipfile.ZipFile(io.BytesIO(base64.b64decode(q['zip'])))
z.extractall('/tmp/demo')
p=subprocess.run(q['argv'],cwd='/tmp/demo',stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12)
if p.returncode:sys.exit(p.returncode)
sys.stdout.buffer.write(p.stdout[:2400])
"""
def available():
    if not shutil.which('docker'):return False
    try:
        p=subprocess.run(['docker','image','inspect','python:3.12-slim','--format','{{.Id}}'],capture_output=True,timeout=3,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return p.returncode==0
    except (OSError,subprocess.TimeoutExpired):return False
def cli(run,idx,agent,previous=None):
    if not available():raise ValueError('Docker 引擎或本地离线镜像未就绪，未执行仓库示例')
    paths=[p for p in idx.paths if re.search(r'\.py$',p) and re.search(r'(^|/)(example|demo|sample|__main__|main)',p)][:35]
    if not paths:raise ValueError('未找到可离线运行的 Python 示例')
    choice=agent.ask('MOTION','请选一个无副作用的官方 Python 示例及普通短参数。与之前结果构成对照，不要重复同一命令。禁止外部服务、删除、安装、账号操作。只返回 JSON {"entry":"给出的路径或空","args":[]}。',dict(entries=paths,previous=[r['command'] for r in (previous or [])],goal=run.j['brief']['promise']),'制片 · 选择容器示例',420)
    if choice.get('entry') not in paths:raise ValueError('没有安全示例')
    argv=['python','./'+choice['entry']]+[a for a in choice.get('args',[])[:5] if isinstance(a,str) and re.fullmatch(r'[\w .-]{1,36}',a)]
    buf=io.BytesIO();total=0
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for k in idx.files:
            if not re.fullmatch(r'[\w./-]+\.(py|json|txt|csv)',k) or k.startswith('/') or '..' in k:continue
            content=idx.get(k);total+=len(content)
            if total>16000000:raise ValueError('示例超过隔离配额')
            z.writestr(k,content)
    name='lk-'+secrets.token_hex(9)
    cmd=['docker','run','-i','--rm','--pull=never','--name',name,'--network=none','--read-only','--user=65534:65534','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=42','--memory=384m','--cpus=1','--tmpfs=/tmp:rw,noexec,nosuid,size=48m','python:3.12-slim','python','-I','-c',RUNNER]
    try:p=subprocess.run(cmd,input=json.dumps({'zip':base64.b64encode(buf.getvalue()).decode(),'argv':argv}).encode(),capture_output=True,timeout=29,check=True)
    except subprocess.TimeoutExpired:
        subprocess.run(['docker','kill',name],timeout=5,capture_output=True)
        raise ValueError('隔离演示超时')
    if len(p.stdout)>650:raise ValueError('示例标准输出过长')
    output=p.stdout.decode('utf8','replace').strip()
    if not output or SECRET.search(output):raise ValueError('示例输出不可展示')
    result={'command':' '.join(argv),'output':output}
    save(run.path/'cli.json',result)
    return result
