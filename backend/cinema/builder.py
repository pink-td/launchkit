"""Mandatory producer. Do not hand off an empty stage, even on manual export."""
import io,re,zipfile,time,json,math
from pathlib import Path
from PIL import Image
from backend.core import save,load,Cancelled
from backend.understanding.agents import run_tools
from backend.understanding.verify import verify
from backend.acquisition.sources import extras
from backend.acquisition.capture import picture
from backend.acquisition.examples import examples
from .environment import update,discover,Site
from .isolation import documented,Container
from .camera import record,safe,thumb,delta
REQUEST="""你是创意导演。针对第一次听说这个产品的人，先提两种不同的叙事构想，再选一个最能拍到的真实故事。写给摄影师的是能在一个空白隔离实例上完成的具体生活或工作情境、演示数据、操作和肉眼可见的转折，不做安装、权限、设置、登录教学。看重连续动作及结果。15秒一件事；30秒通过同一对象推进几个环节；更长时再考虑第二个相关价值。不要分步骤陈列功能。只返回 JSON {"concepts":["两个不同构想"],"choice":"动机","family":"web / desktop / cli / library / service","entry":"候选网页路径","hook":"具体动机","change":"用户变化","example":"示例内容与情景","needs":[{"shot":"如何拍","result":"结果"}],"actions":[{"tool":"docs","query":"补查词"}]}。"""
def minimum(seconds):
    return {15:2,30:4,45:7,60:10}[seconds]
def eligible(r):
    return r['pixels']>=19 and r['op'] not in ('hover',) and not re.search('设置密码|登录|安装|创建账号|注销',r['purpose'])
def begin(run):
    run.q.update(builder=True,local=False,container=True)
    run.j.update(generation=4,pipeline=9)
    update(run,'init','已启动 · 准备分析运行入口',count=0,frames=0,required=True)
def process(run,idx,agent):
    q,j=run.q,run.j
    env=discover(idx);images=documented(idx,env)
    update(run,'inspect','发现 '+str(len(env['pages']))+' 个网页入口、'+str(len(images))+' 个发行镜像',discovery=env)
    b=j['brief']
    brief=dict(product=b['position'],audience=b['audience'],pain=b['problem'],value=b['promise'],hero=[b['capabilities'][k]['title'] for k in b['hero']],
        extra=[b['capabilities'][k]['title'] for k in b['support']],proof=b['proof'],input=q['focus'],length=q['seconds'],route=[r['step'] for r in b['route']])
    wish=agent.ask('DIRECTOR',REQUEST,dict(brief=brief,env=env,language=q['language']),'叙事导演 · 比较创意并委托实拍',2300)
    if isinstance(wish.get('actions'),list):
        run_tools(idx,[x for x in wish['actions'] if isinstance(x,dict) and x.get('tool') in ('search','docs') and isinstance(x.get('query'),str)][:3],run,set())
    verify(run,idx)
    errors=[];assets=[];takes=[]
    pack=dict(brief=brief,request=wish,pages=[],errors=errors,usable=[],entries=env['pages'],terminal=None,uncovered=[])
    j['production']=pack;j['repo']['media']=assets
    save(run.path/'commission.json',wish)
    family=wish.get('family','web')
    visual=family not in ('cli','library','service') or bool(images and env['pages'])
    pages=sorted(env['pages'],key=lambda p:(p!=wish.get('entry'),not any(x in p for x in ('dist/','build/')),len(p)))
    paths=re.findall(r'(?:-v\s+[^\s:]+:|--mount[^\n]*target=)(/[\w/-]+)', '\n'.join(idx.lines(idx.readme)[:500]))
    j['deploymentPaths']=list(dict.fromkeys(paths))[:3]
    def failure(what,e):
        run.check()
        msg=what+' · '+(safe(str(e),116) if isinstance(e,ValueError) else type(e).__name__)
        errors.append(msg);update(run,'recover',msg)
    def persist():
        save(run.path/'assets.json',assets);save(run.path/'production.json',pack)
    def reject(msg):
        persist();update(run,'blocked',msg,verified=False)
        raise ValueError(msg+'。'+('；'.join(errors[-3:]) if errors else '可补充真实录屏后再试'))
    routes=[('static',p) for p in pages[:3]]
    if images:
        routes=[('container',k) for k in images[:2]]+routes
    if not visual and not images:routes.sort(key=lambda r:not re.search('example|playground|demo',r[1],re.I))
    if q.get('uploads'):
        try:extras(run,idx,assets)
        except Exception as e:failure('上传素材',e)
    for kind,path in routes:
        run.check();site=None
        if len(takes)>=minimum(q['seconds']):break
        try:
            update(run,'build','验证 '+path)
            if kind=='static':
                site=Site(idx,path);site.build(run)
            else:
                site=Container(run,path,env['ports']);site.start()
            update(run,'observe','打开临时运行页，等待界面完成加载',environment=site.meta)
            current=record(run,site,agent,wish)
            takes=[t for t in current if eligible(t)]
            if takes:
                pack['environment']=site.meta
                # Keep the corresponding source. Never mix footage from unrelated attempts.
                break
            raise ValueError('尚未录到有效操作')
        except Cancelled:raise
        except Exception as e:failure(path,e)
        finally:
            if site:site.close()
    if takes:
        with zipfile.ZipFile(run.path/takes[-1]['file']) as z:
            data=z.read(str(len(takes[-1]['times'])-1)+'.jpg')
            picture(run.path,Image.open(io.BytesIO(data)),assets,'runtime','','操作结果')
            if assets and assets[-1].get('kind')=='runtime':
                assets[-1].update(category='session',shows=takes[-1]['purpose'])
                pack['usable'].append(assets[-1]['name'])
    if len(takes)<minimum(q['seconds']):
        if not any(a.get('footage') for a in assets) and not q.get('uploads'):
            try:extras(run,idx,assets)
            except Exception as e:failure('视频搜集',e)
        from .stock import from_recording
        for asset in assets:
            if not asset.get('footage'):continue
            try:source=from_recording(run,asset,len(load(run.path/'takes.json')) if (run.path/'takes.json').exists() else 0,agent,wish)
            except Exception as e:failure('候补实拍',e);continue
            if len(source)>len(takes):
                takes=source;asset['category']='clip';pack['usable']=[asset['name']]
                pack['environment']=dict(kind='clip',entry=asset['path']);save(run.path/'takes.json',takes)
    pack['family']=family
    if not takes and not visual:
        from .specimen import demonstrate
        try:takes=demonstrate(run,idx,agent,wish)
        except Cancelled:raise
        except Exception as e:failure('运行示例',e)
        if takes:pack['environment']=dict(kind='specimen',entry='隔离执行')
    seen=set();unique=[]
    for r in takes:
        k=(r['label'],r['op'],r['value'],tuple(round(i,1) for i in r['effect']),r['after'][:180])
        if k not in seen or r['op']=='drag':unique.append(r)
        seen.add(k)
    if len(unique)<minimum(q['seconds']):reject(f'只有 {len(unique)} 段不同的有效实拍，不足以制作 {q["seconds"]} 秒短片')
    if not any(t['op'] not in ('fill','hover') or t.get('proved') for t in unique):reject('只录到输入，没有拍到产品响应')
    save(run.path/'rushes.json',unique)
    pack['takes']=len(unique);persist()
    update(run,'verified',f'已核验 {len(unique)} 段实拍 · 交给导演选镜',count=len(unique),frames=sum(len(t['times']) for t in unique),verified=True)
    return unique
