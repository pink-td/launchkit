"""Private KVM guest per task. No code or credentials are mounted into the worker."""
import subprocess as sp,os,uuid,time,threading,sys,struct,shutil,json,base64,contextlib,queue,re
from pathlib import Path
from source import BASE,DATA
IMAGE='launchkit/worker:kvm1'
def cmd(*a,**kw):
    return sp.run(['docker',*a],capture_output=True,timeout=kw.pop('timeout',15),**kw)
def run(*a):
    return sp.Popen(['docker',*a],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,bufsize=262144,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
class VM:
    def __init__(self,memory=1312):
        self.name='lkeng-'+uuid.uuid4().hex[:14]
        self.lock=threading.RLock()
        self.memory=memory;self.workers=[]
        self.dead=False
    def boot(self):
        self.proc=run('run','--rm','-i','--name',self.name,'--label','launchkit=engineer','--pull=never',
        '--network','none','--read-only','--cap-drop','ALL','--device','/dev/kvm','--security-opt','no-new-privileges',
        '--pids-limit','256','--cpus','2','--memory',str(self.memory+1900)+'m','--memory-swap',str(self.memory+1900)+'m',
        '--tmpfs','/tmp:rw,noexec,nosuid,size=1550m','-e','MEM='+str(self.memory),IMAGE)
        payload=(BASE/'vm/guest.py').read_bytes()
        self.proc.stdin.write(struct.pack('>I',len(payload))+payload)
        self.proc.stdin.flush()
        info=self.rpc('status',timeout=72)
        if 'version' not in info:raise RuntimeError('no kernel')
        return info
    def rpc(self,op,timeout=82,stream=None,**kw):
        with self.lock:
            if self.dead:raise RuntimeError('closed VM')
            p=self.proc
            watchdog=threading.Timer(timeout,self.close);watchdog.daemon=True;watchdog.start()
            try:
                p.stdin.write(json.dumps(dict(op=op,**kw)).encode()+b'\n')
                if stream:shutil.copyfileobj(stream,p.stdin,262144)
                p.stdin.flush()
                buf=p.stdout.readline(5000000)
                if not buf:
                    try:p.wait(timeout=3)
                    except sp.TimeoutExpired:raise RuntimeError('guest connection lost')
                    raise RuntimeError('KVM '+p.stderr.read()[-1300:].decode(errors='replace'))
                return json.loads(buf)
            finally:watchdog.cancel()
    def shell(self,command,seconds=12,background=False):
        return self.rpc('shell',command=command,seconds=seconds,background=background)
    def upload(self,path,dest):
        with path.open('rb') as f:return self.rpc('push',stream=f,dest=dest,size=path.stat().st_size,timeout=155)
    def load(self,src):
        import zipfile
        from source import save,sha
        with zipfile.ZipFile(src) as archive:
            entries = archive.infolist()
            expanded = sum(item.file_size for item in entries)
            if expanded > 1200*1024**2 or len(entries) > 95000:
                raise ValueError("checkout expansion budget")
            journal = getattr(getattr(self,"broker",None),"journal",None)
            if journal:
                save(journal.with_name("checkout.json"),dict(sha256=sha(src),size=src.stat().st_size,
                     entries=len(entries),expanded=expanded,maxEntries=95000,maxExpanded=1200*1024**2))
        self.upload(src,'/tmp/source.zip')
        # Extract in the untrusted guest only. No paths or symlinks are copied back.
        return self.shell("unzip -qo /tmp/source.zip -d /tmp/checkout && cp -a /tmp/checkout/*/. /work/ && rm /tmp/source.zip && chown -R pilot:pilot /work && ls -A | head -80",62)
    def serve(self,journal=None):
        from packages import Broker
        self.broker=Broker()
        self.broker.journal=journal
        def worker():
            p=run('exec','-i',self.name,'python','-u','/bridge.py','cache')
            self.workers.append(p)
            try:
                while not self.dead:
                    path=p.stdout.readline(600)
                    if not path:break
                    code,mime,data=self.broker.answer(json.loads(path))
                    p.stdin.write(json.dumps([code,mime,len(data)]).encode()+b'\n')
                    p.stdin.write(data);p.stdin.flush()
            except (BrokenPipeError,OSError,ValueError):pass
            finally:
                with contextlib.suppress(Exception):p.stdin.close()
        for _ in range(5):threading.Thread(target=worker,daemon=True).start()
    def close(self):
        if self.dead:return
        self.dead=True
        if hasattr(self,"broker"):self.broker.closed.set()
        with contextlib.suppress(Exception):cmd('rm','-f','-v',self.name)
        for p in self.workers+[self.proc]:
            with contextlib.suppress(Exception):
                if p.poll() is None:p.terminate()
                p.wait(3)
                for f in (p.stdin,p.stdout,p.stderr):f.close()
    def __enter__(self):
        try:self.info=self.boot();return self
        except BaseException:self.close();raise
    def __exit__(self,*a):self.close()
if __name__=='__main__':
    with VM() as m:
        print(m.info,m.shell('id; uname -a; ip addr; node -v; php -v; python -V; df -h /; ls /dev/kvm; ls -ld /dev/shm; chromium-headless-shell --version'))
        m.shell("cd /tmp; echo '<h1>test</h1><button>inspect</button>' > index.html; python -m http.server 8000",background=True)
        r=m.rpc('browser',steps=[dict(op='open',url='http://127.0.0.1:8000')])
        print('frame',len(r.pop('frame','')),r)
