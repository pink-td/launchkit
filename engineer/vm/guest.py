"""Executed only inside the disposable Linux guest."""
import base64,http.server,io,json,os,queue,re,signal,socket,struct,subprocess as sp,sys,threading,time,traceback,urllib.request,zipfile
from pathlib import Path
from urllib.parse import urlsplit
os.environ.update(HOME='/root',LANG='C.UTF-8',PATH='/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/bin:/sbin',
 PIP_DISABLE_PIP_VERSION_CHECK='1',PIP_INDEX_URL='http://127.0.0.1:8123/simple/',PIP_TRUSTED_HOST='127.0.0.1',
 npm_config_registry='http://127.0.0.1:8123/npm/',npm_config_audit='false',npm_config_fund='false',
 npm_config_fetch_retries='1',npm_config_fetch_timeout='25000',TERM='dumb',CI='1',DEBIAN_FRONTEND='noninteractive')
os.chdir('/work')
Path('/etc/hosts').write_text('127.0.0.1 localhost studio\n::1 localhost\n')
Path('/etc/hostname').write_text('studio\n')
Path('/proc/sys/kernel/hostname').write_text('studio\n')
Path('/dev/shm').mkdir(exist_ok=True)
q=queue.Queue(maxsize=96)
class Packages(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        try:
            if len(self.path)>340:raise ValueError()
            answer=queue.Queue()
            q.put((self.path,answer),timeout=2)
            code,mime,buf=answer.get(timeout=75)
            self.send_response(code)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(buf)))
            self.end_headers()
            self.wfile.write(buf)
        except Exception:self.send_error(503)
def package_tunnel():
    server=socket.socket()
    server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    server.bind(('0.0.0.0',8746));server.listen(16)
    def pipe(conn):
        incoming=conn.makefile('rb')
        if incoming.read(2)!=b'LK':return
        while True:
            path,ans=q.get()
            conn.sendall(json.dumps(path).encode()+b'\n')
            code,mime,size=json.loads(incoming.readline())
            ans.put((code,mime,incoming.read(size)))
    while True:threading.Thread(target=pipe,args=(server.accept()[0],),daemon=True).start()
threading.Thread(target=package_tunnel,daemon=True).start()
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1',8123),Packages).serve_forever,daemon=True).start()
services={}
def shell(cmd,background=False,seconds=12):
    name='/tmp/run-%d.log'%len(services)
    with open(name,'wb') as out:
        p=sp.Popen(['/bin/bash','-lc',cmd],stdin=sp.DEVNULL,stdout=out,stderr=sp.STDOUT,start_new_session=True)
    services[name]=p
    try:p.wait(timeout=0.6 if background else min(seconds,65))
    except sp.TimeoutExpired:pass
    with open(name,'rb') as fd:
        fd.seek(max(0,os.stat(name).st_size-3400))
        raw=fd.read(3400)
    return dict(pid=p.pid,status='running' if p.poll() is None else p.returncode,log=name,output=raw.decode(errors='replace')[-2400:])
web=None
events=[]
def cdp(method,**params):
    global seq
    seq+=1
    web.send(json.dumps(dict(id=seq,method=method,params=params)))
    until=time.monotonic()+11
    while time.monotonic()<until:
        x=json.loads(web.recv())
        if x.get('id')==seq:
            if 'error' in x:raise ValueError(str(x['error'])[:180])
            return x['result']
        if x.get('method') in ('Runtime.exceptionThrown','Network.loadingFailed','Log.entryAdded'):
            events.append(str(x.get('params',''))[:260])
            del events[:-8]
    raise TimeoutError('browser')
def js(code):
    res=cdp('Runtime.evaluate',expression=code,returnByValue=True,awaitPromise=False)
    if 'exceptionDetails' in res:raise ValueError(str(res['exceptionDetails'])[:160])
    return res['result'].get('value')
def start():
    import websocket
    global web,seq
    seq=0
    p=shell('mkdir -p /tmp/profile && chown pilot /tmp/profile && exec runuser -u pilot -- chromium-headless-shell --user-data-dir=/tmp/profile --remote-debugging-port=9222 --disable-dev-shm-usage --disable-background-networking --disable-gpu --window-size=1366,820 about:blank',True)
    for _ in range(28):
        try:
            url=json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/list',timeout=1))[0]['webSocketDebuggerUrl']
            web=websocket.create_connection(url,suppress_origin=True,timeout=9,enable_multithread=False)
            break
        except Exception:time.sleep(.2)
    if not web:raise ValueError('Chromium '+Path(p['log']).read_text(errors='replace')[-380:])
    for domain in ['Runtime','Page','Network','Log']:cdp(domain+'.enable')
    cdp('Emulation.setDeviceMetricsOverride',width=1366,height=820,deviceScaleFactor=1,mobile=False)
observe="""(()=>{
const els=[...document.querySelectorAll('input,textarea,select,button,a[href],label,summary,canvas,[role=button],[role=link],[role=tab],[contenteditable=true],[tabindex="0"],[data-testid]')].filter(x=>x.getBoundingClientRect().width>1&&x.getBoundingClientRect().height>1)
window._lk=els
const list=els.slice(0,95).map((e,i)=>{let b=e.getBoundingClientRect();return [i,e.tagName.toLowerCase(),e.type,e.getAttribute('aria-label')||e.title||e.placeholder||e.innerText?.slice(0,44)||e.name||e.id,Math.round(b.x+b.width/2),Math.round(b.y+b.height/2)].filter(a=>a!=null).join(' ')})
return {url:location.href.slice(0,250),title:document.title,text:document.body.innerText.slice(0,1150),controls:list.join('\\n').slice(0,2500),inputs:els.filter(e=>e.value&&e.type!=='password'&&['INPUT','TEXTAREA'].includes(e.tagName)).slice(0,5).map(e=>e.value.slice(0,80))}
})()"""
def mouse(k,x,y,button='left',down=0):
    cdp('Input.dispatchMouseEvent',type=k,x=x,y=y,button=button,buttons=down,clickCount=1)
def action(a):
    op=a['op']
    if op=='wait':time.sleep(min(4,max(0,float(a.get('seconds',1)))));return
    if op=='reload':cdp('Page.reload',ignoreCache=True);return
    if op=='open':
        url=a['url'];u=urlsplit(url)
        if u.scheme not in ('http','https') or u.hostname not in ('localhost','127.0.0.1') or (u.port or 80) in (8123,8745,8746,9222):raise ValueError('only guest app URL')
        events.clear();cdp('Page.navigate',url=url);time.sleep(.85);return
    if op=='scroll':cdp('Input.dispatchMouseEvent',type='mouseWheel',x=630,y=400,deltaY=float(a.get('y',420)),deltaX=0);return
    if op=='key':
        key=str(a['text'])
        num={'Enter':13,'Tab':9,'ArrowDown':40,'ArrowUp':38,'Escape':27,'Backspace':8,'Delete':46,' ':32}.get(key,ord(key[:1].upper()))
        for typ in ['keyDown','keyUp']:
            cdp('Input.dispatchKeyEvent',type=typ,key=key,windowsVirtualKeyCode=num,modifiers=int(a.get('modifiers',0)),text='\r' if key=='Enter' and typ=='keyDown' else '')
        return
    if op=='type':cdp('Input.insertText',text=str(a['text'])[:500]);return
    if 'id' in a:
        xy=js('(()=>{const e=window._lk['+str(int(a['id']))+']; if(!e?.isConnected)return;e.scrollIntoView({block:"nearest",behavior:"instant"});let r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()')
        if not xy:raise ValueError('page changed, observe before interacting')
        x,y=xy
    else:x,y=float(a['x']),float(a['y'])
    mouse('mouseMoved',x,y,'none')
    if op=='hover':return
    mouse('mousePressed',x,y,down=1)
    if op=='drag':
        for i in range(1,18):
            mouse('mouseMoved',x+(a['x2']-x)*i/17,y+(a['y2']-y)*i/17,down=1);time.sleep(.016)
        x,y=a['x2'],a['y2']
    mouse('mouseReleased',x,y)
    if op=='fill':
        action(dict(op='key',text='a',modifiers=2))
        cdp('Input.insertText',text=str(a['text'])[:500])
def browser(steps):
    if not web:start()
    err=''
    for a in steps[:14]:
        try:action(a);time.sleep(.18)
        except Exception as ex:err=str(ex)[:180];break
    time.sleep(.48)
    out=js(observe)
    if not isinstance(out,dict):raise ValueError('blank page')
    out.update(error=err,diagnostics=events[-3:])
    out['frame']=cdp('Page.captureScreenshot',format='jpeg',quality=86)['data']
    return out
def push(dest,n):
    with open(dest,'wb') as dst:
        while n>0:
            data=f.read(min(n,262144))
            if not data:raise EOFError()
            dst.write(data)
            n-=len(data)
    return dict(ok=True)
def dispatch(x):
    if x['op']=='shell':return shell(x['command'],x.get('background'),x.get('seconds',12))
    if x['op']=='push':return push(x['dest'],x['size'])
    if x['op']=='browser':return browser(x['steps'])
    if x['op']=='status':return {'version':os.uname().release}
    raise ValueError('unknown operation')
while True:
    data=f.readline(1024*1024)
    if not data:break
    try:response=dispatch(json.loads(data))
    except Exception as e:response={'error':type(e).__name__+' '+str(e)[:410]}
    c.sendall(json.dumps(response,ensure_ascii=False).encode()+b'\n')
