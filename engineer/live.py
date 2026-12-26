"""Single-user loopback viewer. No host URL forwarding, no new model requests on replay."""
from trial import Job
from machine import VM
from report import allrecords,summary,BASE,DATA,sha,load
from pathlib import Path
import json,threading,http.server,secrets,time,contextlib,urllib.parse,sys,re,hashlib
PORT=4339
LISTEN=f'127.0.0.1:{PORT}'
TOKEN=secrets.token_hex(24)
def records():
    return {k+'-'+p.name:(k,label,p,x) for k,label,p,x in allrecords()}
class Room:
    def __init__(self):
        self.demo=[];self.key='';self.vm=None;self.msg='选择已通过的任务';self.busy=False;self.frame=None;self.url=''
        self.lock=threading.Lock();self.last=time.time()
    def close(self):
        if self.vm:self.vm.close()
        self.demo=[];self.vm=None;self.key='';self.msg='已关闭';self.frame=None;self.url=''
    def frame_from(self,vm,steps):
        r=vm.rpc('browser',steps=steps)
        if not r.get('frame'):raise ValueError(str(r.get('error','未获得浏览器画面'))[:145])
        self.frame=r['frame'];self.url=r.get('url','')[:160];self.last=time.time()
        return r
    def play(self,key):
        with self.lock:
            try:
                self.close();self.busy=True;self.key=key;self.msg='正在分配独立虚拟机'
                a=records()[key];k,label,p,x=a
                if not summary(*a)['verified'] or label=='故障':raise ValueError('未通过')
                from source import safe
                if not re.fullmatch(r'HEAD|[a-f0-9]{40}',x['requestedRef']):raise ValueError('无效的源码版本')
                src=DATA/'sources'/safe(x['repo'])/x['requestedRef']/'source.zip'
                has_source=bool(x['source'].get('hash'))
                if not has_source and not x.get('assets'):raise ValueError('缺少可重放的发行物')
                if has_source and (not src.exists() or sha(src)!=x['source']['hash']):raise ValueError('本地缺少该版本源码')
                vm=self.vm=VM();vm.boot();vm.serve();self.msg='重新载入原始源码'
                result=vm.load(src) if has_source else {'status':0}
                if result.get('status')!=0:raise ValueError('未能加载此归档')
                from artifacts import Assets
                job=object.__new__(Job)
                job.assets=Assets(x['repo'],src,vm,dict(source=x['source']))
                job.vm=vm
                # Replay only inside a fresh VM. Never interpolate the agent shell into docker.
                last_setup=max((i for i,t in enumerate(x['tools']) if t['tool']=='browser' and any(
                    step.get('op')=='open' for step in t['args'].get('steps',[])) and '"frameIndex"' in t.get('result','')),default=-1)
                for i,t in enumerate(x['tools']):
                    self.msg='正在重放部署步骤 '+str(i+1)
                    if t['tool']=='browser':
                        op=next((s for s in t['args']['steps'] if s['op']=='open'),None)
                        if not op:continue
                        for attempt in range(5 if i==last_setup else 2):
                            if attempt:time.sleep(2)
                            try:
                                result=self.frame_from(vm,[op] if attempt==0 or not self.url.startswith('http') else [])
                            except ValueError:
                                continue
                            addr=urllib.parse.urlsplit(result.get('url',''))
                            if addr.hostname not in ('127.0.0.1','localhost'):continue
                            if result.get('error') or not (result.get('controls') or result.get('text')):continue
                            if i<last_setup and not any(s.get('op') in ('click','fill','type','drag','key') for t2 in x['tools'][i+1:] if t2['tool']=='browser' for s in t2['args'].get('steps',[])):continue
                            self.demo=[]
                            # Replay only same-page steps. A recorded deep link may contain transient state.
                            for step in x['tools'][i+1:]:
                                if step['tool']!='browser':continue
                                actions=step['args'].get('steps',[])
                                if any(a['op']=='open' for a in actions):break
                                self.demo.append(actions)
                            self.msg='运行中';return
                    if t['tool']=='release':
                        name=t['args'].get('name')
                        if not name:continue
                        obj=next((o for o in x.get('assets',[]) if o.get('url','').endswith('/'+name)),None)
                        if not obj:continue
                        f=DATA/'assets'/hashlib.sha256(obj['url'].encode()).hexdigest()
                        if not f.is_file() or sha(f)!=obj['digest']:raise ValueError('缺少原版发布包')
                        vm.upload(f,'/tmp/release')
                    if t['tool']=='image':
                        obj=next((o for o in x.get('assets',[]) if o.get('image')==t['args'].get('reference')),None)
                        if not obj:continue
                        job.execute('image',t['args'])
                        if job.assets.data['assets'][-1]['digest']!=obj['digest']:raise ValueError('镜像版本已经变化')
                    if t['tool'] in ('shell','retrieve'):
                        with contextlib.suppress(Exception):job.execute(t['tool'],t['args'])
                raise ValueError('原启动步骤无法再次打开工作页')
            except Exception as e:
                self.close();self.key=key;self.msg='重放失败 · '+str(e)[:90]
            finally:self.busy=False
    def interact(self,key,steps):
        if self.busy or not self.vm or key!=self.key:raise ValueError('当前任务未运行')
        permitted={'click','key','type','scroll','reload','drag'}
        if not isinstance(steps,list) or len(steps)>3 or any(a.get('op') not in permitted or 'id' in a for a in steps):raise ValueError('unsupported')
        with self.lock:
            if not self.vm or self.key!=key:raise ValueError('运行环境已切换')
            self.frame_from(self.vm,steps)
            if steps:self.demo=[]
    def advance(self,key):
        with self.lock:
            if not self.vm or self.key!=key or not self.demo:raise ValueError('没有可重放的操作')
            # The VM may hydrate later on a cold start than on the original run.
            required={str(a['id']) for a in self.demo[0] if 'id' in a}
            if required:
                for attempt in range(13):
                    observed=self.frame_from(self.vm,[])
                    found=set(re.findall(r'^(\d+)\s+\w+',observed.get('controls',''),re.M))
                    if required<=found:break
                    time.sleep(.25)
                else:
                    self.msg='目标控件尚未就绪，可稍后重试或手动操作'
                    return
            self.msg='运行中'
            r=self.frame_from(self.vm,self.demo.pop(0))
            if r.get('error'):
                self.demo=[]
                self.msg='页面状态已变化，请手动操作'
    def get(self):
        return dict(key=self.key,busy=self.busy,remaining=len(self.demo),message=self.msg,image=self.frame if not self.busy else None,url=self.url)
room=Room()
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,data,mime='application/json',status=200):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('host')!=LISTEN:return self.reply({},status=403)
        if self.path=='/':
            body=(DATA/'index.html').read_bytes().replace(b'\ntoken="__TOKEN__"',b'\ntoken="'+TOKEN.encode()+b'"',1)
            return self.reply(body,'text/html; charset=utf-8')
        if self.path=='/audit.csv':return self.reply((DATA/'audit.csv').read_bytes(),'text/csv')
        if self.path=='/room':return self.reply(room.get())
        if re.fullmatch(r'/tests/(?:first|first-cold|faults-2|validation|local)/[0-9]{3,9}/frame-[0-9]{2,4}\.jpg',self.path):
            f=(DATA/self.path[1:]).resolve()
            if f.is_relative_to(DATA) and f.is_file() and f.suffix=='.jpg':return self.reply(f.read_bytes(),'image/jpeg')
        self.reply({},status=404)
    def do_POST(self):
        if self.headers.get('host')!=LISTEN or self.headers.get('Origin')!='http://'+LISTEN or self.headers.get('X-Session')!=TOKEN:return self.reply({},status=403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<9000:raise ValueError()
            x=json.loads(self.rfile.read(n));key=x.get('key')
            if room.busy:raise ValueError('busy')
            if self.path=='/launch' and key in records():
                room.busy=True;threading.Thread(target=room.play,args=(key,),daemon=True).start()
            elif self.path=='/advance':room.advance(key)
            elif self.path=='/act':room.interact(key,x['steps'])
            elif self.path=='/close':
                with room.lock:room.close()
            else:raise ValueError('operation')
            self.reply(room.get())
        except Exception as e:self.reply(dict(error=str(e)[:140]),status=400)
if __name__=='__main__':
    from report import publish
    publish()
    with http.server.ThreadingHTTPServer(('127.0.0.1',PORT),Handler) as app:
        print('http://'+LISTEN,flush=True)
        def expire():
            while True:
                time.sleep(60)
                if room.vm and not room.busy and time.time()-room.last>3600:
                    with room.lock:
                        if not room.busy and time.time()-room.last>3600:room.close()
        threading.Thread(target=expire,daemon=True).start()
        if len(sys.argv)>1:threading.Thread(target=room.play,args=(sys.argv[1],),daemon=True).start()
        try:app.serve_forever()
        finally:room.close()
