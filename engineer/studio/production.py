from campaign_film import source,api,BASE
from team import *
from build_scene import Capture
import argparse
def parse(raw):
 return json.loads(raw[raw.index('{'):raw.rindex('}')+1])
def schedule(x):
    frames=0
    for s in x['shots']:
        if not isinstance(s.get('action'),str) or not s['action'].strip():raise ValueError('missing action')
        length=round(float(s['seconds'])*30)
        if length<6:raise ValueError('short')
        s['from']=frames;frames+=length;s['to']=frames
    if not 450<=frames<=3600:raise ValueError('sum '+str(frames/30))
    x['seconds']=frames/30
    return x
async def timing(t,raw):
    x=parse(raw)
    try:return schedule(x)
    except ValueError as e:
        if not str(e).startswith('sum '):raise
    shots=x['shots']
    total=shots[-1]['to']
    if total<300 or total>4200:raise ValueError('redesign duration')
    delta=max(450,min(3600,total))-total
    answer=await t.ask('director',f'你实际排了{total}帧。请在保持信息不重复的前提下分配{delta}帧时差，正数补充有用的反馈，负数压缩过长的动作。只返回JSON，weights是每镜的非负相对调整权重数组，零表示不动，action是优化后的每镜动作字符串数组，数量不变。'+J(shots),'motion',turns=1)
    changes=parse(answer)
    w=changes['weights']
    actions=changes['action']
    if not isinstance(actions,list) or not isinstance(w,list):raise ValueError('weights')
    if len(w)!=len(shots) or len(actions)!=len(w) or min(w)<0 or sum(w)<=0:raise ValueError('allocation')
    for i,s in enumerate(shots):
        part=round(delta*sum(w[:i+1])/sum(w))-round(delta*sum(w[:i])/sum(w))
        s.update(seconds=(s['to']-s['from']+part)/30,action=actions[i])
    return schedule(x)
async def run(repo,batch):
    repo=safe(repo.removeprefix('https://github.com/'))
    f=DATA/'films'/batch/repo.replace('/','--')
    z=await asyncio.to_thread(source,repo)
    t=Team('https://github.com/'+repo,f,z)
    if (f/'source.json').exists() and load(f/'source.json')['archive']!=sha(z):raise ValueError('source changed')
    t.store('source.json',J(dict(url=t.url,prompt='',archive=sha(z))))
    async def ask(name,who,task,src='director',n=1):
        p=f/name
        if p.is_file():return p.read_text('utf8')
        val=await t.ask(who,task,src,turns=n,code=name.endswith('.js'))
        if not val.strip():raise ValueError('empty')
        return t.artifact(name,val)
    try:
        if (f/'master.json').exists() and sha(f/'master.mp4')==load(f/'master.json')['digest']:return
        docs=t.find('readme.md')
        first=t.read(docs[0]) if docs else ''
        context=first+J(t.find('src/|app/|examples/|demo/'))[:1300]
        fact=await ask('report.md','research','先确认真正使用者与付费决策者。检索并阅读实际实现。区分产品用途、技术细节、用户收益与不能声称的功能。找关键对象、真实交互、可运行文件和可展示的结果，引用路径。600字内。'+context,n=5)
        benefit,route=await asyncio.gather(ask('brief.md','marketing','为目标使用者提炼最强因果故事，说明为什么值得使用。库面向开发者，需展示接入前后的差异和多个实际效果；应用讲用户成果。200字内。'+first+fact),ask('choice.md','builder','主动查demo和组件，选择最省成本能证明价值的素材路线。A原始组件独立运行 B原前端加模拟接口 C有源码依据的局部交互示意 D真实运行应用。优先可执行路线；若必须复杂编译、原生环境或无界面可用C。只输出JSON，route为单个字母，reason为理由、入口和素材建议。'+fact+context,n=4))
        path=f/'materials.json'
        if path.exists():material=load(path)
        else:
            choice=parse(route)
            directive=await ask('request.md','director','基于受众和真实技术边界，向场景工程师订购最重要的视觉证据。不要泛泛的界面，要求可见的改变，100字。'+fact+benefit+route,'marketing',2)
            if choice['route'] in ('A','B','C','D'):
                material=await Capture(t,z,repo).run(directive+route+' 即便初步建议为C，也先用工具检查可执行入口与构建产物，尝试原组件，再判断能否实拍。')

            else:raise ValueError('invalid route')
            t.store(path.name,J(material))
        print(repo,material['route'],flush=True)
        evidence=fact+benefit+J(material)+('必须指定真实素材stills[0]出现在哪个动作中。' if material['frames'] else '')
        if not (f/'treatment.md').exists() and not (f/'timeline.json').exists():
            pitch=await ask('treatment.md','director','比较两个完全不同的视觉叙事方案。特别检查技术样例是否对观众有意义，简单控件和默认值不能成为故事。挑选真实生活或工作中的具体输入，呈现操作前后的真实用途。决定哪些对象值得大特写，如何由同一对象揭示多个价值。不强求展示全部功能。向动效设计或Builder提出可行性问题，最后只交选中的创意与关键构图。300字以内。'+evidence,'marketing',3)
            critique=await ask('challenge.md','review','站在陌生用户角度挑最影响理解的漏洞。指出无意义停留、矛盾和误导。能否说出这是谁用来做什么的？限120字。'+evidence+pitch,'director',2)
            evidence+=pitch+critique
        elif (f/'treatment.md').exists():
            evidence+=(f/'treatment.md').read_text('utf8')
            if (f/'challenge.md').exists():evidence+=(f/'challenge.md').read_text('utf8')
        if (f/'previous-review.md').exists():
            evidence+=' 上一版的验收意见，仅供规避相似问题，不要沿用原方案：'+(f/'previous-review.md').read_text('utf8')[:640]
        if not (f/'timeline.json').exists():
            prompt="""你是剪辑决策人。按创意决定浅色、高亮暖色、浓烈大色面与留白，不要一律深蓝黑。主体占画面2/3，用饱和色反差把结果放大。首秒禁止等待、空屏和细小节点，第一帧就是强视觉构图。重要操作必须分出特写，禁止所有镜头同一机位。单个控件不要超过两秒，库必须以开发者需求开场、在不同实际场景兑现价值，严禁围着同一个按钮连续展示、堆叠技术名词或调试日志。严禁始终远景展示整套工作区。把关键区域放大至画面2/3，重点内容绝对禁止细小，标题不能盖住操作。第一眼解释清用途。每一镜必须说清作用、用全新构图呈现信息推进，故事比接口覆盖重要。为这个特定产品写完整广告，先想看完能否一句话说清价值。按产品特性自创视觉语法，绝不套用开场标题+浮窗+片尾模板。前1秒要出现正在改变的核心对象，动作→反馈→用户获益。以同一对象接力；快切和长镜结合，有信息增量才设镜头。禁止拍按钮停留、堆术语、拿失败报错当卖点或虚构数字。面向开发者要看到真实接入方式与效果。最后要能记住产品名。只交JSON：brand为正式名字，audience为受众，promise为一句话，art为原创美术与运动设计，shots为镜头数组，每项含seconds(本镜秒数)、action(可执行的构图/视觉变化/运镜/音效落点/文案)。按事件独立分秒、总和15至120秒；简单功能贴下限，复杂链路可延长。不要给配乐小节数。文字精少，使用中文和必要原名。"""
            for i in range(3):
                raw=await t.ask('director',prompt+evidence,'marketing',turns=2 if i==0 else 1)
                try:plan=await timing(t,raw);break
                except (KeyError,ValueError,TypeError,OverflowError,AttributeError) as ex:
                    prompt='保留故事，只修复格式和时间。上次问题 '+str(ex)+'。必须输出纯JSON含brand,audience,promise,art,shots数组，秒数seconds为每一镜独立数字，action为字符串。重新逐项加和，确保总和15至120秒。'+raw[:5400]
            else:raise ValueError('invalid schedule')
            t.store('timeline.json',J(plan))
        plan=load(f/'timeline.json')
        pact=await ask('interface.md','motion','与builder协商多个能独立摆放变形的产品对象，保留跨镜头视觉连续性。告诉音乐师关键动作节拍，200字。'+J(plan)+J(material),'builder',3)
        music,unit=await asyncio.gather(ask('music.md','music','与动效师对齐实际动作，写原创音轨设计。仅JSON：bpm为根据镜头长度计算的实际速度，style为chime或drive或pulse或drift，hits为与点击/变形/冲击真实对齐的秒数数组，breaks为短暂停顿秒数数组，root为低音MIDI音高36至48。'+J(plan)+pact,'motion',2),ask('layers.js','builder',"""仅输出原生JS函数集合，供动效师任意调度，按分镜制作独立的可绘制图层，至少三个可分别调用的有意义函数。每个函数首参数ctx，其余用位置和连续变化进度，写注释说明。明确固定逻辑坐标范围。仅绘业务对象，不画背景或全片，不套固定卡片，不生成时间线。用细致的路径、渐变、色彩与排版，绘制有实际内容、足够大的产品细节。每个函数save restore配平。若存在实拍frames，必须用 ctx.drawImage(stills[序号从0起],x,y,w,h)裁切真实界面（1366x820），不要将实拍当背景贴图。C为示意。限3600 tokens。"""+api+evidence+J(plan)+pact,'motion'))
        soundtrack=parse(music)
        soundtrack['hits']=[float(s) for s in soundtrack['hits'] if 0<=float(s)<plan['seconds']]
        soundtrack['directed']=True
        t.store('music.json',J(soundtrack))
        js=await ask('animation.js','motion',"""你拥有全部画面。实拍若可用，直接在shot中以ctx.drawImage(stills[0],0,0,1280,720)配合语义动作至少1秒。演示数据要有真实使用意义，避免占位符、单个数字、超小文字。只返回一个函数 function shot(ctx,i,u,t,D)，i为从0开始的镜头序号，u为该镜进度，含0不含1，t全片秒数，D全片总秒数。运行时严格按分镜调用，每镜自己绘制完整1280x720画面，先画背景。按i分支，逐镜实现导演每项action，导演指令首帧必须落实，主视觉物件要大且有设计细节，文字至少30px。关键动作分配加速和干净的快速形变，品牌与用途要能看清。禁止全片深色底微小物件。不能一直显示全屏完整窗口。以遮罩、局部放大、主体飞出衔接多个使用场景，切换大范围构图。不要用持续缩放代替交互。严格使用已给的具体产品图层函数，无需重复定义它们。若有stills必须实际展示。画面每0.5秒要有有意义的变化，真正视觉接力、特写与爽快动势。前景大主体+环境层次，色彩变化，不做文字PPT、统一窗框或无意义摇晃。字少且大，中英文宽度注意留边。结尾明确品牌及用途。每镜画完即可return，不要在函数外执行。约5000 tokens。"""+api+J(plan)+pact+music+unit)
        t.store('files.json',J(sorted(set(load(f/'files.json') or [])|t.seen|{json.loads(r[0])['name'] for r in t.db.execute("select body from events where kind='read'")})))
        print(repo,plan['seconds'],'ready',flush=True)
        from playback import complete
        from arranger import arrange_cut
        await arrange_cut(t)
        await complete(t,plan,unit,js,material)
    finally:
        t.db.close();t.z.close();await t.client.aclose()
async def main():
 a=argparse.ArgumentParser()
 a.add_argument('urls',nargs='*');a.add_argument('--run',default='ensemble');a.add_argument('--jobs',type=int,default=3)
 opt=a.parse_args()
 if not re.fullmatch('[a-zA-Z0-9_-]+',opt.run):raise ValueError()
 if opt.jobs<1:a.error('jobs must be positive')
 limit=asyncio.Semaphore(opt.jobs)
 async def one(repo):
    async with limit:
        try:await run(repo,opt.run)
        except Exception as e:print(repo,repr(e)[:340],flush=True);return True
 if any(await asyncio.gather(*(one(x) for x in opt.urls or (BASE/'batch.txt').read_text().split()))):raise SystemExit(1)
if __name__=='__main__':asyncio.run(main())
