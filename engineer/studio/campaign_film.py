from team import *

def source(repo):
    row=next((r for r in listing('cohort') if r[1]==repo),('custom',repo,'HEAD'))
    f=get(row)
    z=f/'source.zip'
    if sha(z)!=load(f/'info.json')['hash']:raise ValueError('archive')
    return z

import argparse
BASE=Path(__file__).parent
api="""统一1280x720逻辑坐标，自动超采样，ctx是 CanvasRenderingContext2D。已有全局函数，不要重定义：
box(x,y,w,h,r,fill,stroke,lineWidth=1) 圆角矩形，fill=null只描边；
txt(text,x,y,size,color,weight=600,align='left',maxWidth=1200) 文字的y为垂直中心。用中文短句；
line(x,y,x2,y2,color,width=2), dot(x,y,r,color), pointer(x,y,press=0) 立体鼠标指针press为0-1；
mix(a,b,p)线性插值，ease(start,end,t)平滑step，out(start,end,t)快速缓停step，两个step均钳制0-1；
使用原生路径构图，不默认添加高光底板或外窗；
light(x,y,r,color)径向光晕；bg(t,color1,color2,color3)动态有机光场；颜色用#rrggbb。
其他一切自己用原生ctx绘制，禁用外部依赖、网络、DOM、随机、时钟、emoji、用文字代替图标、加载外部图片。允许且要求使用提供的stills实拍素材。几何图形用路径与渐变精绘；不要语法解释、Markdown或任何示例调用。"""
async def film(repo,run):
 url='https://github.com/'+safe(repo)
 z=await asyncio.to_thread(source,repo)
 f=DATA/'films'/run/repo.replace('/','--')
 t=Team(url,f,z)
 async def obtain(file,role,task,n=1,owner='runtime'):
    p=f/file
    if p.exists():return p.read_text('utf8')
    r=await t.ask(role,task,owner,turns=n,code=file.endswith('.js'))
    if not r.strip():raise ValueError('empty '+file)
    return t.artifact(file,r)
 try:
    if (f/'master.json').exists() and (f/'master.mp4').exists() and load(f/'master.json')['digest']==sha(f/'master.mp4'):return
    docs=t.find('readme.md')
    readme=t.read(docs[0]) if docs else ''
    t.store('source.json',J(dict(url=url,archive=sha(z),prompt='')))
    fact=await obtain('facts.md','research','找出初次用户最值得看的核心用途、典型困难、具体前后变化。检索读取实际源码，引用能证明交互和结果的文件。排除设置等辅助功能。500字内。'+readme+J(t.find('src/|app/'))[:850],4)
    value,feasible=await asyncio.gather(obtain('benefit.md','marketing','给陌生观众一句能记住的核心价值，和一个能贯穿全片的具体示范对象。少于120字。'+readme[:900]+fact),obtain('constraints.md','builder','检索项目，找出可复现的核心操作与真实视觉线索、约束、标志形态。限400字。'+fact,3))
    brief=await obtain('plan.json','director',"""制作完整的开源产品发布广告。时长由你决定，15至120秒，建议短促。第一秒要有醒目精致的产品对象和冲突，贯穿一个具体示例，展示操作前痛点、拿产品实际怎么做、看得懂的结果、用户获益和品牌收尾。不要功能罗列和解说PPT。用三到五个相互衔接、构图和尺度各异的镜头，以共享物体跨镜头连续变化。美术、背景、镜头、动作节奏必须从产品特性生长出来。产品名用正式拼写。仅返回JSON {"brand":"产品名","bpm":110,"bars":10,"colors":["#rrggbb","#rrggbb","#rrggbb"],"hits":[2.4,4,7],"mood":"配器风格","shots":"按秒中文分镜和视觉设计，限600字"}，每小节4拍，时长=bars*240/bpm，hits是关键音效秒数。"""+fact+value+feasible,2)
    plan=json.loads(brief[brief.index('{'):brief.rindex('}')+1])
    duration=max(15,min(120,float(plan['bars'])*240/float(plan['bpm'])))
    note=await obtain('talk.md','motion','与builder商量如何将分镜做成连续动画，给他明确的对象状态控制要求。200字以内。'+brief+feasible,2,'builder')
    unit=await obtain('product.js','builder',"""实现基于源码的局部交互演示模型。只写一个函数 function product(ctx,p) ，p从0到1连续驱动所有产品实际变换、鼠标、反馈、业务结果。保存并恢复ctx。绘制区域严格限制在x=90到1190,y=60到660；外部透明，不绘制全屏背景或宣传字。0就有完整漂亮的产品处于问题状态，1为完成的成果。不能只切换页面，用插值逐元素连续反馈。尽可能复现产品真实样式、操作，用示例数据。精心绘制大尺寸有设计感的实物，像顶级软件发布会精美特写。绝不堆积面板、密集文字，界面文字至少23px，精致配色，留白有序，确保不重叠。注释p各区间。约3500 tokens。"""+api+fact+feasible+brief+note,1,'motion')
    if t.seen and not (f/'files.json').exists():t.store('files.json',J(sorted(t.seen)))
    print(repo,'ready',duration,flush=True)
    from cut import cut
    await cut(t,plan,duration,unit)
 finally:
    t.db.close();t.z.close();await t.client.aclose()
async def main():
 p=argparse.ArgumentParser();p.add_argument('urls',nargs='*');p.add_argument('--run',default='release1');p.add_argument('--jobs',type=int,default=3)
 a=p.parse_args();assert re.fullmatch(r'[\w-]+',a.run)
 q=asyncio.Semaphore(a.jobs)
 async def run(url):
    async with q:
        try:await film(url.removeprefix('https://github.com/'),a.run)
        except Exception as e:print(url,repr(e)[:300],flush=True);return True
 if any(await asyncio.gather(*(run(r) for r in a.urls or (BASE/'batch.txt').read_text().split()))):raise SystemExit(1)
if __name__=='__main__':asyncio.run(main())
