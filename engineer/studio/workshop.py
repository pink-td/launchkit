"""Turn the shared decisions into a production. Preserve the live session through proofing."""
from production import *
from playback import complete
from arranger import arrange_cut

async def finish(t,b):
 f=t.path
 def materials():
    m=load(f/'materials.json')
    if m.get('route')=='C' and b.assets():m={}
    if not m and b.assets():
        ids=b.assets()[:8]
        m=dict(route='U',indices=ids,frames=[b.cap.job.data['frames'][i]['file'] for i in ids],evidence='环境已采集，运行方式未分类')
    m=m or dict(route='C',frames=[],evidence='无原始素材，仅可用有依据的示意')
    t.store('materials.json',J(m));return m
 async def artifact(name,who,goal,n=1):
    if (f/name).exists():return (f/name).read_text('utf8')
    raw=await t.ask(who,goal,'director',turns=n,code=name.endswith('.js'))
    if not raw.strip():raise ValueError('empty '+name)
    return t.artifact(name,raw)
 m=materials()
 if not (f/'timeline.json').exists():
    for role,task in [('marketing','给出可拍的用户痛点与收益'),('motion','结合实际可用帧自行规划视觉接力，需要补片直接委派'),('music','提议片中动作与音乐的呼吸节奏'),('review','审查证据和用途，发现误导直接委派修订')]:
        if not t.db.execute("select 1 from work where dst=? and status='done'",(role,)).fetchone():
            b.post('runtime',role,'request',task)
    await b.drain()
    m=materials()
    for round in range(3):
        request="""你是最终导演。团队记录中有申请和实测，严格区别。根据实际采集内容、观众和价值决定故事章节，画面从用户要完成的事展开，展示产品如何改变结果。有不同价值时充分展开，不要受固定镜头数和长度影响。用具有辨识度的产品对象持续变形衔接，禁用统一卡片和流水账。每个动作提供准确的主体、空间、色彩、前后状态、音效落点。只输出JSON：brand,audience,promise,art,shots，每项seconds为本镜秒数，action为字符串。时长合计15-120秒。若仍缺少必需证据，可额外返回retake字符串说明具体补拍需求。"""
        raw=await t.ask('director',request+b.notes()[-10500:]+J(m),'review',turns=2)
        try:
            x=parse(raw)
            if round==0 and x.get('retake'):
                if b.post('director','builder','revise',x['retake']):
                    await b.drain();m=materials();continue
            plan=await timing(t,raw);break
        except (KeyError,TypeError,ValueError,AttributeError):continue
    else:raise ValueError('invalid timeline')
    t.store('timeline.json',J(plan))
 plan=load(f/'timeline.json')
 if not (f/'interface.md').exists():
    b.post('director','motion','request','正式分镜已确定。评估跨镜衔接和真实素材是否足够，缺少状态请直接向builder发revise，需要调节音乐请发给music。'+J(plan)[:750])
    await b.drain()
    b.report();m=materials()
 evidence=J(plan)+J(m)+b.notes()[-4100:]
 pact=await artifact('interface.md','motion','根据工单和真实素材制定贯穿各段的对象运动轨迹、背景空间、转场、具体实拍索引及音效落点。必要时直接咨询其他成员。400字。'+evidence,3)
 evidence+=pact
 music,unit=await asyncio.gather(artifact('music.md','music','决定编曲节奏，仅返回JSON，bpm数字，root整数36至48，style为drive/pulse/chime/drift之一，hits与breaks是动作与停顿的秒数数组。'+evidence,2),artifact('layers.js','builder','交付可供动效师调用的真实产品素材绘制函数。只写原生JS函数，每个首参数ctx，注释明确尺寸及参数。不绘制全片，不定义shot。stills为按frames顺序的图片数组，从0开始，绝不能使用原始帧索引。提供局部细节、动作前后状态和独立产品对象，切忌再画窗口包裹原始素材。'+api+evidence))
 p=parse(music);p['directed']=True
 t.store('music.json',J(p))
 js=await artifact('animation.js','motion',"""策划连续产品广告，强开场，独特主视觉，使用大面积主体、全幅色彩变化和动态字体。禁止整片静态窗口、玻璃卡片、说明文字轮播。让产品主体本身成为画面，以有意义的实际动作贯穿拉近、追踪与转场。实拍可用则必须直接用ctx.drawImage(stills[0],0,0,1280,720)等方式展示多个真实状态、动作细节与结果。stills下标是frames数组位置，非采集序号。只输出完整 function shot(ctx,i,u,t,D)，i从0起，u为本镜进度[0,1)，t全片秒，D总秒。用全局时间连续控制跨镜主体及环境，逐帧可重入，无持久副作用。中文精短易读。"""+api+evidence+music+unit)
 t.store('files.json',J(sorted(t.seen|set(load(f/'files.json') or []))))
 await arrange_cut(t)
 b.phase='proof'
 await complete(t,plan,unit,js,m)
