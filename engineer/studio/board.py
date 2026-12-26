"""Durable actor inboxes. Only trusted role names can receive work."""
from team import *
from build_scene import Capture,TOOLS
class Board:
 def __init__(self,t,cap):
    self.t=t;self.cap=cap;d=self.d=t.db
    d.execute("""create table if not exists work(id integer primary key,parent int,src text,dst text,kind text,goal text,depth int,status text,answer text,unique(src,dst,kind,goal))""")
    d.execute("update work set status='open' where status='running'");d.commit()
    self.phase='explore'
    self.active=False
    self.t.board=self
 def post(self,src,dst,kind,goal,parent=0,depth=0):
    if not isinstance(dst,str) or dst not in roles or kind not in ('request','revise','reply','proposal') or not isinstance(goal,str) or not goal.strip():return False
    if src==dst and kind!='reply':return False
    goal=' '.join(goal.split())[:950]
    limit={'explore':16,'design':24,'proof':30}[self.phase]
    if kind!='reply' and (depth>4 or self.d.execute("select count(*) from work where kind!='reply'").fetchone()[0]>=limit):
        self.t.emit(src,dst,'limit',goal);return False
    if src!='runtime' and kind!='reply' and (depth>0 or self.phase=='explore') and self.d.execute("select count(*) from work where src=? and dst=? and kind=?",(src,dst,kind)).fetchone()[0]>=2:return False
    with self.d:
        return bool(self.d.execute("insert or ignore into work(parent,src,dst,kind,goal,depth,status) values(?,?,?,?,?,?,'open')",(parent,src,dst,kind,goal,depth)).rowcount)
 def notes(self):
    return '\n'.join(f'{i} {w}: {s[:720]}' for i,w,s in self.d.execute("select id,dst,answer from work where status='done' order by id"))
 def assets(self):
    frames=self.cap.job.data['frames'];seen=set();chosen=[]
    for k,x in enumerate(frames):
        if not x['visible'] or x['hash'] in seen:continue
        seen.add(x['hash']);chosen.append(k)
    return chosen
 async def handle(self,row):
    i,src,w,kind,goal,depth=row;t=self.t
    seen=self.assets()
    prompt=f"""你负责此项目中自己的专业决策，可自行规划、提出异议、向其他人委派可交付任务或要求局部重做。当前工单{i}由{src}发起，类型{kind}。目标：{goal}
成员：{','.join(roles)}。共享记录：{self.notes()[-6800:]}。实测不同画面索引{seen}，无记录不得假称拍到。以陌生观众能立即理解的真实用途为核心。勿重复已有请求，非必要不发单。请求会异步执行，request和revise交付后会唤醒你；reply时评估结果并更新自己的决策。最后仅返回JSON：result为实际产出和下一步决策，限320字，orders为数组，每项含to(英文角色名),kind(request或revise或proposal),goal(具体目标)。"""
    n=3
    if w=='builder' and kind!='reply':
        n=16 if not self.cap.job.data['tools'] else 8
        prompt+=' 使用shell与browser在断网VM /work中实际运行原始组件A、原前端加模拟接口B或完整应用D。优先找到已有浏览器入口，尽快启动本地http服务并实际执行browser，使用有意义的数据，执行交互前后分别拍摄。不要只读代码。不得伪造界面、访问外网和账号。已有环境保留，追加拍摄不要重复安装。无法执行选C注明失败。JSON另含route和精选原始截图索引frames数组。'
    if w=='research':n=5
    if kind=='reply':n=1
    raw=await t.ask(w,prompt,src,turns=n)
    try:
        x=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
        if not isinstance(x,dict):raise ValueError()
    except ValueError:x={'result':raw}
    result=str(x.get('result',raw))[:1600]
    if w=='builder' and kind!='reply':
        actual=self.assets()
        route=x.get('route','C')
        if actual and route in ('A','B','D') and self.phase!='proof' and isinstance(x.get('frames',[]),list):
            keys=[k for k in x.get('frames',[]) or [] if type(k)==int and k in actual]
            keys=list(dict.fromkeys(keys+actual))[:8]
            t.store('materials.json',J(dict(route=route,frames=[self.cap.job.data['frames'][k]['file'] for k in keys],evidence=result,indices=keys)))
        result+=' 核实可用帧索引'+J(actual)
    with self.d:
        self.d.execute("update work set status='done',answer=? where id=?",(result,i))
        orders=x.get('orders')
        for order in orders[:2] if isinstance(orders,list) and (kind!='reply' or depth<4) else []:
            if isinstance(order,dict) and order.get('kind') in ('request','proposal','revise'):
                self.post(w,order.get('to'),order['kind'],order.get('goal'),i,depth+1)
        if kind in ('request','revise') and src in roles:self.post(w,src,'reply',f'工单{i}交付，检查是否达标：'+result,i,depth+1)
 async def drain(self):
    if self.active:raise RuntimeError('recursive worker')
    self.active=True
    active={}
    try:
        while True:
            for row in self.d.execute("select id,src,dst,kind,goal,depth from work where status='open' order by id").fetchall():
                if row[2] in active:continue
                self.d.execute("update work set status='running' where id=?",(row[0],));self.d.commit()
                active[row[2]]=asyncio.create_task(self.handle(row))
            if not active:break
            done,_=await asyncio.wait(active.values(),return_when=asyncio.FIRST_COMPLETED)
            for w in list(active):
                if active[w] in done:active.pop(w).result()
    finally:
        self.active=False
        for task in active.values():task.cancel()
        await asyncio.gather(*active.values(),return_exceptions=True)
 def report(self):
    self.t.store('work.json',J([dict(zip(['id','parent','src','dst','kind','goal','depth','status','answer'],row)) for row in self.d.execute('select * from work')]))
async def studio(repo,batch):
 from campaign_film import source
 repo=safe(repo.removeprefix('https://github.com/'))
 f=DATA/'films'/batch/repo.replace('/','--')
 z=await asyncio.to_thread(source,repo)
 t=Team('https://github.com/'+repo,f,z)
 cap=Capture(t,z,repo);b=Board(t,cap)
 try:
    if (f/'source.json').exists() and load(f/'source.json')['archive']!=sha(z):raise ValueError('source changed')
    t.store('source.json',J(dict(url=t.url,prompt='',archive=sha(z))))
    if (f/'master.json').exists() and (f/'master.mp4').exists() and sha(f/'master.mp4')==load(f/'master.json')['digest']:return
    previous=load(cap.job.folder/'result.json')
    if previous:cap.job.data=previous
    for desc in TOOLS:
        op=desc['function']['name']
        if op in ('shell','browser','release','retrieve','image'):t.extra[op]=(desc,lambda a,op=op:cap.call(op,a))
    docs=t.find('readme.md');context=t.read(docs[0])[:2100] if docs else ''
    b.post('runtime','research','request','查证核心行为、使用者、演示入口，主动告诉相关成员重要发现。'+context)
    b.post('runtime','director','request','自主规划本片。向团队委派所需工作，尤其和builder协商真实操作和动效可能。'+context)
    b.post('runtime','builder','request','探索并拍摄最有传播价值的真实交互，主动向导演和动效提出可行创意。'+context)
    for i,src,dst,depth,result in t.db.execute("select id,src,dst,depth,answer from work where status='done' and src!='runtime' and kind in ('request','revise') and not exists(select 1 from work r where r.parent=work.id and r.kind='reply')").fetchall():
        b.post(dst,src,'reply',f'工单{i}交付，检查是否达标：'+result,i,depth+1)
    await asyncio.wait_for(b.drain(),1200)
    b.report()
    print(repo,'board',len(b.assets()),flush=True)
    from workshop import finish
    b.phase='design'
    await finish(t,b)
 finally:
    b.report()
    if cap.vm:await asyncio.to_thread(cap.vm.close)
    t.db.close();t.z.close();await t.client.aclose()
async def main():
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--draft',action='store_true');p.add_argument('urls',nargs='*');p.add_argument('--run',default='studio');p.add_argument('--jobs',type=int,default=2)
 a=p.parse_args()
 if not re.fullmatch(r'[\w-]+',a.run) or a.jobs<1:raise ValueError()
 pool=asyncio.Semaphore(a.jobs)
 async def one(repo):
    async with pool:
        try:await asyncio.wait_for(studio(repo,a.run),3600)
        except Exception as e:
            import traceback
            traceback.print_exc(limit=4);print(repo,repr(e)[:180]);return True
 repos=dict.fromkeys(safe(x.removeprefix('https://github.com/')) for x in a.urls or Path(__file__).with_name('batch.txt').read_text().split())
 failed=any(await asyncio.gather(*(one(x) for x in repos)))
 if not a.draft:
    import pickup,publish
    dst=a.run+'_retakes'
    async def recut(repo):
        async with pool:
            try:await asyncio.wait_for(pickup.one(repo,a.run,dst),1800)
            except Exception as e:print(repo,'retake failed',repr(e)[:240]);return True
    problems=await asyncio.gather(*(recut(x) for x in repos))
    if (DATA/'films'/a.run).exists():publish.publish(a.run,dst)
    failed=failed or any(problems)
 if failed:raise SystemExit(1)
if __name__=='__main__':asyncio.run(main())
