"""Isolated capture tools. No repository command is run on the host."""
from team import *
from machine import VM
from trial import Job
from artifacts import Assets
from brain import TOOLS
slot=asyncio.Semaphore(1)
class Capture:
 def __init__(self,t,z,repo):
    self.t=t;self.z=z;self.repo=repo
    self.vm=None
    self.job=Job(t.path/'capture',('production',repo,z.parent.name),1)
    self.job.data['source']=load(z.parent/'info.json')
 def execute(self,op,a):
    if self.vm is None:
        self.vm=VM();self.vm.boot();self.vm.serve()
        if self.vm.load(self.z).get('status')!=0:raise RuntimeError('checkout failed')
        self.job.vm=self.vm
        self.job.assets=Assets(self.repo,self.z,self.vm,self.job.data)
    if op=='shell':a['seconds']=min(22,int(a.get('seconds',12)))
    return self.job.execute(op,a)
 async def call(self,op,a):
    try:result=await asyncio.to_thread(self.execute,op,a)
    except Exception as e:result={'error':clean(str(e))[:300]}
    text=clean(J(result))[:3000]
    self.job.log(op,a,text)
    return text
 async def run(self,task):
    async with slot:
        for desc in TOOLS:
            op=desc['function']['name']
            if op in ('shell','browser','release','retrieve','image'):
                self.t.extra[op]=(desc,lambda a,op=op:self.call(op,a))
        try:
            reply=await self.t.ask('builder',"""执行已选的真实采集方案。在无外网隔离 VM /work 内，使用shell运行原项目或提取原组件做最小实例。预装node、npm、python、php、浏览器，npm/pip有限代理。不要重新绘制组件或伪造执行结果。禁止真实账号、外部系统操作。可写演示数据和本地测试入口；必须实际使用仓库模块。优先已有构建产物、可独立用的原始脚本。静态资源可python -m http.server，后台用background。执行browser open localhost拿到画面，再交互并观察，核对控件及文字。最多9轮，尽量合并。完成后输出JSON，含 route (A/B/D或失败C), evidence (所用源码和实际结果), frames (有用的成功画面frameIndex整数数组，最多4个，失败留空)。"""+task,'director',turns=9)
        finally:
            self.t.extra.clear()
            if self.vm:await asyncio.to_thread(self.vm.close)
        self.t.store('capture.md',reply)
        try:
            a=json.loads(reply[reply.index('{'):reply.rindex('}')+1])
            frames=self.job.data['frames']
            chosen=[i for i in a['frames'] if type(i)==int and 0<=i<len(frames) and frames[i]['visible']]
            if chosen and a['route'] in ('A','B','D'):
                return dict(route=a['route'],evidence=a['evidence'],frames=[frames[i]['file'] for i in chosen[:4]])
        except (ValueError,TypeError,KeyError):pass
        return dict(route='C',frames=[],evidence='未取得有效实拍，使用明确标注的源码示意。')
