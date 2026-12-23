"""One continuous edit. The renderer never calls a model.
The motion score contains content, paths and cue times, never executable Python.
"""
import re, math, colorsys
from backend.core import save,digest
from backend.catalog import SCORES,BPM,catalog
from backend.acquisition.regions import inventory
DIRECTION="""你是软件品牌广告导演。目标是让人看到产品在具体情境里带来的改变。选择一个真实输入和可见结果串起故事，开场就是一个有冲突的动作或出乎意料的成果。以真实案例和物件的连续运动推进，不要罗列卖点。先想一条无声、无说明的电影，再决定哪一瞬间需要用字。让观众带着一个问题看到答案。真实界面素材只说明可见事实。没有UI时用有辨识度的动态插画演出来龙去脉，并留一处可验证的原文前后变化。不要虚构界面、案例或统计。区分视觉隐喻和产品证据。开场和中间最多合计两处短句，每句只表达一个想法，中文2-8字、英文最多四词，其余copy为空。拒绝广告腔、口号、空泛设问。落版补足产品是什么。
返回 JSON {"story":"谁如何通过产品得到什么","signature":"主角及视觉变化","soundtrack":"所选曲名","palette":["品牌主色HEX","对比色HEX","点睛色HEX"],"beats":[{"purpose":"观众在这里看明白什么","action":"可见的因果动作、主体尺度和镜头衔接，必要时给原文输入结果","copy":"短句或空串"}],"ending":"具体用途，中文最多10字或英语最多26字符"}。每个beat约2-5秒，文案用指定语言。"""
KINETIC="""你是动效设计师。做一条用画面推动的品牌广告，按需合并导演节拍。只返回 JSON {"shots":[{"op":"指令","a":"","b":"","object":"物件","duration":3,"style":"light","camera":"dive","transition":"through","event":0.41,"action":"主角做什么、什么改变以及为什么"}]}。
op可选：
canvas 自由插画动画，无字。action是直接给下一位美术师的指令，写清具体物件外观、连续运动、空间位置、因果、高潮和与上一镜动作匹配。可以表现实物、符号、数据流、交互隐喻，但不能伪造软件界面。a和b必须为空。
scan 真实截图，a为asset0等准确素材名不带后缀，b为1至3个需要依次推近的区域编号如r1,r3，无依据勿用；
gallery 多张真实截图滑动切换，a如asset0|asset1，b空。
rewrite 一个真实输入到输出的特写。a和b是简洁的原文、命令或数据，object=terminal适合命令。不能填解释性文案；
sculpt 实物主角大特写，a为空或真实键名，b可空或极短主张；
strike 实体键按下，a为键名，b可空或真实输出；
trace 画笔沿path画出图形，b为空；
kinetic 留白排字，在故事转折处全屏只呈现一句，a为短句，b为空；
seal 结尾，b填产品名，caption为一句具体用途。
关键约束：除seal之外不写caption，叙事在action中表达。全片除品牌仅一至两句短句，每句最多8汉字或22英文字符，拒绝多行、参数、虚词和文字替代动作。最多两镜数据文字特写，不得相邻。其余镜头不能写解说。至少一半镜头用scan或canvas或gallery。真实UI优先在画面中占主要时长，允许相邻scan在同张图连续运镜。无UI时要大胆设计3-6幕canvas讲故事，具体可画，各物件跨镜复用，不能只有图标飞过。避免频繁换色，创造连贯的品牌世界。真实例子不能省略，禁止把选项配置作为产品示例。不得虚构动作。最后一镜seal。
emblem是可选的原创剪纸浮雕主物（非官方logo），每层为[色号,x1,y1,x2,y2,...]，坐标0-100，色号0主色、1次色、2强调、3白、4黑，2-6层，可用不同轮廓叠出产品所需的独特形象，勿照抄示范。为这个主题设计有辨识度且能看懂的主物，能用已有实物则优先用实物。object仅emblem,keycap,folder,document,lens,chip,pencil,terminal,dial,toggle,cube,ticket,envelope中选择。可跨镜沿用主物。style可选light白棚、dark深色、color满版品牌色、milk温暖纸质、aurora流光。camera可选dive/arc/pull/lock/track。transition指定如何进入：through穿过上个主体，mask从上个结果字形进入，wipe斜切，spin旋转匹配，cut硬切，slide快速横移。duration权重秒，event是主要转变发生在段内0.25-0.65的哪个进度。path是主体路径的归一化控制点，0..1为画幅，2-12个点，trace为折线轨迹。片中至少设计一个独特的运动路径。刻意留出无字幕的镜头，禁止以大段文字压画面。信息密度与节奏要有强弱，挑一个值得关注的例子从头跟到尾，务必让第一次接触的人能明白这个工具究竟干什么。若有真实界面素材，以scan为核心，务必在中段用真实画面演示主线。liveSeconds>0是动态演示，保留完整画幅。不要对截图编造操作结果。只使用有证据的内容。每条片按时长灵活安排镜头，约每3秒一个。"""
OBJECTS="emblem keycap folder document lens chip pencil terminal dial toggle cube ticket envelope".split()
OPS="input canvas gallery sculpt rewrite cascade strike scan trace flow compare kinetic seal".split()
TRANS="through mask wipe spin cut slide".split()
STYLES="light dark color milk aurora".split()
CAMERAS="dive arc pull lock track".split()

def plain(x,limit=60):
    if x is None or isinstance(x,(dict,list)):return ''
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(x)).split())[:limit].strip()
def number(x,a,b,v):
    try:x=float(x)
    except (ValueError,TypeError,OverflowError):return v
    return min(b,max(a,x)) if math.isfinite(x) else v
def pick(v,choices,default):return v if v in choices else default
def palette(v,seed):
    if not isinstance(v,list):v=[]
    out=[]
    for i in range(3):
        c=str(v[i]).strip().lstrip('#') if i<len(v) else ''
        if not re.fullmatch('[0-9A-Fa-f]{6}',c):
            h=int(seed[:4],16)/65536
            c=''.join('%02x'%int(x*255) for x in colorsys.hsv_to_rgb((h+[0,.16,.53][i])%1,.72,.95))
        out.append(c.lower())
    return out

def paths(v):
    if not isinstance(v,list):return []
    pairs=[[number(x[0],-.18,1.18,.5),number(x[1],-.18,1.18,.5)] for x in v[:16] if isinstance(x,list) and len(x)==2]
    return pairs if len(pairs)>=2 else []

SETUP=re.compile(r'(?i)(?:^|\s)(?:(?:npm|pnpm|yarn|bun|cargo|composer|dotnet|go|pip3?|brew|apt|conda|poetry|uv)\s+(?:i|install|add|get|require|init)|git\s+clone|(?:from|import|require)\s*[\x27"(])(?:\s|$|[a-z])|^added \d+ packages?')

def unsupported(plan,evidence):
    source=' '.join(str(f.get('text') or f.get('excerpt') or '') for f in evidence.values())
    names=set(re.findall(r'[\w$]+',source))
    missing=[]
    for r in plan['studio']['scenes']:
        if r['op'] not in ('input','rewrite','kinetic','strike','sculpt'):continue
        for v in (r['a'],r['b']):
            for symbol in re.findall(r'(?<![\w$])([A-Za-z_$][\w$]*)\s*\(',v):
                if symbol not in names and symbol not in missing:missing.append(symbol)
    return missing

def choose_score(job,draft,proposals,evidence):
    valid=[];errors=[]
    for index,score in enumerate(proposals):
        try:
            plan=compile_edit(job,draft,score)
            missing=unsupported(plan,evidence)
            if missing:raise ValueError('没有以下调用的证据，改为只展示数据变化而不写函数名：'+','.join(missing))
            notes=critique(plan)
            penalty=len([s for s in notes.split('。') if s])
            rows=plan['studio']['scenes']
            copy=sum(len(s['a'])+len(s['b']) for s in rows if s['op'] in ('rewrite','kinetic'))
            valid.append(((penalty,copy,-index),index,plan,notes))
        except ValueError as exc:errors.append(str(exc))
    if not valid:raise ValueError(errors[-1] if errors else '没有分镜')
    _,index,plan,notes=min(valid)
    return index,plan,notes

def storyboard(run,agent):
    j=run.j;b=j['brief'];q=run.q
    facts=j['repo'].get('media',[])
    assets=inventory(facts)
    # Only documentation excerpts with literal examples. No keys or private files.
    from backend.core import load
    evidence=load(run.path/'brief.json')['evidence']
    excerpts=[]
    for f in evidence.values():
        if f.get('kind')!='doc':continue
        text=plain(f.get('text',f.get('excerpt','')),150)
        if not SETUP.search(text) and not re.search(r'https?://',text) and text not in excerpts:excerpts.append(text)
    data=dict(seconds=q['seconds'],language=q['language'],audience=b['audience'],intent=q['focus'],
              product=j['repo']['name'],identity=b['position'],before=b['problem'],promise=b['promise'],
              route=[r['step'] for r in b['route'][:7]],features=[[b['capabilities'][k]['title'],b['capabilities'][k]['value']] for k in b['hero']+b['support']],
              examples=excerpts[:42],effects=b.get('study',{}).get('relations',[])[:6],limits=b['limits'][:4],media=[a['path'] for a in assets],
              soundtrack=catalog()['scores'] if q['track']=='auto' else [q['track']])
    if q['track']=='auto':
        # Shortlist several contrasting instrumentations from the story, independent of prior jobs.
        sounds=data['soundtrack']
        ranked=sorted(sounds,key=lambda k:digest([b['promise'],b['position'],data['route'],k]))
        data['soundtrack']={k:sounds[k] for k in ranked[:10]}
    count=round(q['seconds']/3)
    brief=DIRECTION+f'\n为{q["seconds"]}秒设计{count}个动作节拍，每一拍只做一个动作。允许一件事用几拍分镜推进。用一处极短的汉字或外文主张建立语境。术语以文档为准。可视化数据原文请单列在example字段，示例不能冒充实测。'
    brief+='禁止演示安装、配置、导入模块、依赖环境。开场五秒内进入产品场景。找一个真实简明的业务输入和最终能让用户看懂的结果；写在example字段里。若无界面要靠明确的输入和输出表现产品做了什么。'
    draft=agent.ask('DIRECTOR',brief,data,'导演 · 选择示例与叙事转折',min(5000,1600+60*q['seconds']))
    j['creative']=draft
    save(run.path/'creative.json',draft)
    art=dict(product=data['product'],seconds=q['seconds'],language=q['language'],intent=q['focus'],identity=b['position'],
             route=data['route'],avoid=data['limits'],examples=data['examples'][:20],director=draft,media=assets)
    save(run.path/'motion-input.json',art)
    proposals=[]
    for i in range(3):
        instructions=KINETIC
        if not assets:
            instructions=re.sub('scan 真实截图.*?无依据勿用；','',KINETIC)
            instructions+='\n无截图，只允许以下 op，严禁虚构 UI 资源编号，canvas, rewrite, sculpt, strike, trace, kinetic, seal'
        instructions+=f'\n严格给出{count}镜左右，包含seal。每镜只做一件事，1.5-4秒。剪出远景、极微距、运动主观视角、正面特写的反差。至少一处留白排字建立叙事。不要连续绘制同一个场景。至少一次明显色调反差。canvas不能出现任何字符、按钮文字、代码或命令，请改用真实截图scan或rewrite。'
        if not assets:instructions+='至少安排一次rewrite，a和b都必须非空，展示一个真实的输入和结果，禁止将实现细节作为输出。无法表现为字串的产品请用明确的场景前后对照。'
        if assets:instructions+='若提供了产品画面，请从前两镜就使用并贯穿主线，超过四成时间让观众看真实产品，按动作拆分不同焦点。不得把无关图片当真实UI。'
        instructions+='忽略安装命令、导入、环境配置。禁止用安装成功代替真实成果。rewrite 用一个用户最关心的具体输入、处理后结果。指令参数用原文，不要填营销短语。叙事文案面向非技术观众。sculpt不能展示代码。镜头不要反复出现相同主物，canvas中最多两个前景元素，偏好沉浸式特写。'
        instructions+='拒绝空泛的指示语和技术口号。利益点用观众立即听懂的自然表达，短句有真实信息量。不要画不存在的按钮，strike 只能表现实际键盘按键。不要无缘无故出现铅笔、书写、数据曲线。'
        instructions+='函数名只能逐字选自提供的文档，不确定时只展示具体的数据值变化，不要自行给函数起名。示例的输出必须准确，无法确认时不要给值。'
        instructions+='只演示输入请用input，仅限后面有真实scan展示界面结果；a为简短命令或输入。rewrite只用于真实成对示例。不可用口头描述取代程序结果，避免长命令，代码只留关键内容。避免没有证据的绝对化承诺、权限、速度和安全结论。'
        result=agent.ask('MOTION',instructions,art,'动效设计 · 编排物件、字形与镜头' if not i else '动效设计 · 修正叙事遗漏',min(8500,2000+115*q['seconds']))
        save(run.path/f'score-{i}.json',result)
        proposals.append(result)
        try:
            chosen,plan,feedback=choose_score(j,draft,proposals,evidence)
        except ValueError as exc:
            if i==2:raise
            art['correction']=str(exc)
            continue
        if not feedback or i==2:break
        art['correction']='修改以下问题，保留实际示例，不要删去结果：'+feedback
    result=proposals[chosen]
    save(run.path/'selection.json',dict(index=chosen,proposals=len(proposals),notes=feedback))
    from backend.motion.conductor import review
    plan=review(run,agent,draft,result)
    from backend.motion.artwork import draw_score,attach
    attach(plan,draw_score(run,agent,plan))
    save(run.path/'motion.json',plan['studio'])
    save(run.path/'timeline.json',plan)
    j['plan']=plan
    run.log('剪辑 · 已对齐 '+str(len(plan['shots']))+' 个镜头和 '+str(len(plan['events']))+' 个声音事件')

def relief(data):
    v=[]
    if not isinstance(data,list):return v
    for p in data[:7]:
        if not isinstance(p,list) or len(p)<7:continue
        pts=[[number(x,0,100,50),number(y,0,100,50)] for x,y in zip(p[1:65:2],p[2:65:2])]
        if abs(sum(x*Y-y*X for (x,y),(X,Y) in zip(pts,pts[1:]+pts[:1])))>48:
            v.append([int(number(p[0],0,4,0)),pts])
    return v

def critique(plan):
    cuts=plan['studio']['scenes'][:-1]
    titles=[r for r in cuts if r['op'] in ('kinetic','compare','flow','cascade') or r['op'] in ('sculpt','strike','trace') and r['b']]
    problems=[]
    D=plan['shots'][-1]['end']
    if len(cuts)<int(D/3.75) or max(s['end']-s['start'] for s in plan['shots'])>5.6:
        problems.append('时长分配失衡，拆分动作并补足约'+str(round(D/3))+'镜，每镜2-4秒')
    if not any(r['op'] in ('rewrite','scan','gallery','compare') for r in cuts):
        problems.append('看不到真实产品示例。使用scan或rewrite展示，rewrite必须同时提供原文a及结果b')
    if any(len(r['a'])+len(r['b'])>66 for r in cuts if r['op'] in ('input','rewrite')):problems.append('命令或结果太长，请换成一个短例子')
    if len(cuts)>=6 and len({s['style'] for s in cuts})<2:problems.append('所有场景色调相同，请设计明确的场景转折')
    if not titles and D>=27:
        problems.append('用一处极简文案建立观看语境')
    n_photo=sum(r['op'] in ('scan','gallery') for r in cuts)
    if n_photo and n_photo*3<len(cuts):problems.append('既有适用的画面，就用实景作为主角，至少三分之一镜头用于不同细节，少画抽象图标')
    if sum(r['op'] in ('scan','gallery','canvas') for r in cuts)*2<len(cuts):
        problems.append('画面不足，至少一半镜头为无字插画canvas、scan或gallery')
    if len(titles)>2 or any(sum(1 if ch.isascii() else 2.65 for ch in r['a']+r['b'])>23 for r in titles):
        problems.append('文案过密。保留最多两处短句，每句仅8汉字或22英文字符')
    if any(r['op']==p['op']=='rewrite' for r,p in zip(cuts,cuts[1:])):problems.append('数据镜头相邻，分开显示或合并为一个例子')
    if sum(r['op'] in ('rewrite','input') for r in cuts)>2:problems.append('演示仅保留一两个关键实例')
    if any(r['op']=='canvas' and len(r['action'])<9 for r in cuts):problems.append('给美术师写清每场画面动作')
    return '。'.join(problems)

def compile_edit(j,draft,result):
    q=j['request'];D=q['seconds']
    name=j['repo']['name']
    seed=digest([name,draft])
    track=q.get('track','auto')
    if track=='auto':track=pick(draft.get('soundtrack'),list(SCORES),list(SCORES)[int(seed[:6],16)%len(SCORES)])
    shape=relief(result.get("emblem"))
    pal=palette(draft.get('palette'),seed)
    assets={a['name'].split('.')[0]:a for a in j['repo']['media']}
    raw=result.get('shots')
    if not isinstance(raw,list):raise ValueError('必须输出shots数组')
    rows=[];issues=[];subject=None
    for i,r in enumerate(raw[:min(26,int(D/1.35))]):
        if not isinstance(r,dict):continue
        op=plain(r.get('op'),18).lower()
        if op not in OPS:raise ValueError('未知动效 '+op+'，只用已列出的指令')
        a=plain(r.get('a'),86);b=plain(r.get('b'),64);cap=plain(r.get('caption'),52)
        if op=='seal':break
        if op in ('input','rewrite','kinetic','sculpt') and not SETUP.search(q.get('focus','') or '') and (SETUP.search(a) or SETUP.search(b)):
            raise ValueError('不要展示安装或导入。给出用户真实使用的例子和可见结果。')
        if op=='canvas':a=b=cap=''
        if op=='rewrite' and a and a==b:raise ValueError('前后相同，换成有可见变化的输入及输出')
        if not (a or b or cap) and op not in ('canvas','sculpt','trace'):continue
        if op=='gallery':
            chosen=list(dict.fromkeys(s for s in re.findall(r'asset\d+',a) if s in assets))
            if not chosen:
                issues.append('未取得对应截图，已舍弃无法核实的镜头。')
                continue
            if len(chosen)==1:op='scan'
            a='|'.join(chosen[:5]);b=''
        if op=='scan':
            a=a.split('.')[0].partition('@')[0]
            if a not in assets:
                issues.append('未取得对应截图，已舍弃无法核实的镜头。')
                continue
            regions=[r['label'] for r in assets[a].get('regions',[])]
            b=','.join(x for x in re.findall(r'r\d+',b) if x in regions)
            if assets[a].get('footage'):b=''
        if op=='rewrite' and a and not b and assets:op='input'
        if op=='input':
            b=cap=''
            if not a or not assets:raise ValueError('输入需要实景演示接续，或使用有结果的rewrite')
        if op=='rewrite' and not (a and b):raise ValueError('rewrite 必须同时有输入a和结果b，不能包含空值')
        if op in ('compare','flow','kinetic') and not (a and b):
            op='kinetic';a,b=a or b,cap;cap=''
        if op=='cascade' and not b:b=cap or a;cap=''
        if op=='cascade' and (len(b)>14 or sum(1 if c.isascii() else 2 for c in b)>16):
            op='kinetic';a,b=b,cap;cap=''
        if op=='sculpt' and a==b:a=''
        if cap in (a,b):cap=''
        obj=pick(r.get('object'),OBJECTS,subject or 'cube')
        if op=='sculpt' or not subject:subject=obj
        if op=='strike':
            obj='keycap'
            if a.casefold()==b.casefold():b=''
        if op=='trace':obj='pencil'
        if op=='kinetic' and a==b:b=''
        if op=='trace' and not paths(r.get('path')):op='canvas';a=b=cap=''
        if op=='kinetic' and a:b=''
        rows.append(dict(op=op,a=a,b=b,caption='',object=obj,path=paths(r.get('path')),
                         event=number(r.get('event'),.25,.65,.45),duration=number(r.get('duration'),1.25,6.5,3.2),
                         style=pick(r.get('style'),STYLES,('light','dark','color')[i%3]),
                         transition=pick(r.get('transition'),TRANS,'through'),camera=pick(r.get('camera'),CAMERAS,'arc'),
                         action=plain(r.get('action'),330) or cap or b or a))
    for k,r in enumerate(rows):
        if r['op']=='input' and not any(s['op'] in ('scan','gallery') for s in rows[k+1:k+3]):
            raise ValueError('命令缺少紧随的真实画面，请删除该命令镜头或提供准确结果')
    if not rows and issues:raise ValueError('scan缺少素材')
    if len(rows)<max(2,D//6-1) or len(set(r['op'] for r in rows))<2:raise ValueError('缺少动作层次，按每约三秒一镜重新分配，使用多种动效。')
    if not any(r['op'] in ('canvas','scan','gallery','compare','rewrite','flow','strike','trace') for r in rows):raise ValueError('需要至少一个完整可见的操作或前后变化')
    last=next((r for r in reversed(raw) if isinstance(r,dict) and r.get('op')=='seal'),{})
    rows.append(dict(op='seal',a='',b=plain(name,48),object=pick(last.get('object'),OBJECTS,subject or 'cube'),
                caption=plain(last.get('caption') or draft.get('ending'),52),style=pick(last.get('style'),STYLES,'light'),
                event=.34,duration=number(last.get('duration'),2,4,2.7),path=[],camera='pull',
                transition=pick(last.get('transition'),TRANS,'mask'),action='品牌落版' if q['language']=='中文' else 'Brand reveal'))
    if assets and not any(r['op'] in ('scan','gallery') for r in rows) and any(a.get('footage') or len(a.get('regions',[]))>3 for a in assets.values()):
        issues.append('可用的界面素材未入镜，请确认是否与当前主题有关。')
    if issues and not assets and not any(r['op']=='scan' for r in rows) and sum(r['op'] not in ('kinetic','seal') for r in rows)<3:
        raise ValueError('缺少截图，剩余演示不足，改用文字实物演示。')
    playheads={}
    counts={}
    signature='emblem' if shape and not any(s.get('object') for s in raw if isinstance(s,dict)) else subject
    for i,r in enumerate(rows):
        if signature and r['object']=='cube' and signature=='emblem':r['object']=signature
        op=r['op']
        if assets and op in ('sculpt','flow','compare','kinetic','seal'):
            # Bind actual project textures to the nearest beat. Source pixels
            # travel between shots but never substitute a fabricated UI.
            nearby=sorted((abs(i-k),scene['a'].split('|')[0]) for k,scene in enumerate(rows) if scene['op'] in ('scan','gallery'))
            r['surfaces']=list(dict.fromkeys([asset for distance,asset in nearby]+list(assets)))[:6]
        n=counts.get(op,0);counts[op]=n+1
        if op=='scan' and assets[r['a']].get('footage'):
            r['offset']=playheads.get(r['a'],0)
            playheads[r['a']]=(r['offset']+r['duration'])%assets[r['a']]['footage']['duration']
        if op=='rewrite':
            # Choose the physical treatment for a state change; never derive
            # scenes from the project name or a previous project's decisions.
            r['motion']='terminal' if r['object']=='terminal' else 'dial' if r['object']=='dial' else 'edit'
        if op=='compare':
            def parts(s):
                return [k.strip() for k in re.split(r'\s+/\s+|[|、；]',s) if k.strip()]
            left,right=parts(r['a']),parts(r['b'])
            if len(left)==len(right) and 2<=len(left)<=6:r['pairs']=[list(pair) for pair in zip(left,right)]
        if op=='kinetic' and not r['b']:r['a']=r['a'].rstrip('。！!')
        if i and rows[i-1]['b']==r['a'] and r['a'] and op=='rewrite':r['transition']='mask'
        if r['object']=='emblem' and not shape:r['object']='cube'
    # Long pieces can browse several real frames without asking the planner
    # for an extra page of narration. Do not create missing footage.
    if len(assets)>1 and any(r['op']=='scan' for r in rows) and not any(r['op']=='gallery' for r in rows):
        show=list(dict.fromkeys(r['a'] for r in rows if r['op']=='scan'))
        if len(show)>=2 and D/len(rows)>2.98:
            rows.insert(len(rows)-1,dict(op='gallery',a='|'.join(show[:5]),b='',caption='',object='lens',
                event=.44,duration=2.83,path=[],style='dark',camera='arc',transition='slide',
                action='实景回看' if q['language']=='中文' else 'Product overview'))
    # Preserve the beat, quantise cuts to half-beats, then round to the actual frame clock.
    beat=60/BPM[track];weights=sum(r['duration'] for r in rows)
    # Allocate more bars to the actual demonstration than to text or the end slate.
    units=[r['duration']*dict(kinetic=.64,input=.68,canvas=1.15,compare=.82,scan=1.31,cascade=1.22,rewrite=1.05,gallery=1.1).get(r['op'],1) for r in rows[:-1]]
    seal=min(2.86,max(1.71,D*rows[-1]['duration']/weights))
    # Redistribute excess time, keeping room for the actual interaction.
    ceiling=max(4.45,(D-seal)/len(units)+.09)
    durations=[(D-seal)*v/sum(units) for v in units]
    for _ in units:
        excess=sum(max(0,v-ceiling) for v in durations)
        room=sum(max(0,ceiling-v) for v in durations)
        if excess<.001 or room<=0:break
        durations=[min(v,ceiling)+excess*max(0,ceiling-v)/room for v in durations]
    durations.append(seal)
    cursor=0;frame=q['fps'];start=0;shots=[];events=[]
    peak=max(range(len(rows)-1),key=lambda k:({'cascade':4,'canvas':3,'scan':4,'rewrite':2,'flow':2}.get(rows[k]['op'],1),k))
    for i,r in enumerate(rows):
        cursor+=durations[i]
        end=D if i==len(rows)-1 else min(D-(len(rows)-i-1)*1.16,max(start+1.16,round(2*cursor/beat)*beat*.5))
        end=round(end*frame)/frame;d=end-start
        if d<=.8:raise ValueError('镜头过多，请减少段落')
        op=r['op']
        if i and rows[i-1]['op'] in ('scan','gallery','canvas') and r['transition']=='mask':r['transition']='through'
        if i and rows[i-1]['op']==op=='scan' and rows[i-1]['a']==r['a']:r['transition']='cut'
        if not i:r['transition']='cut'
        if i and r['transition']=='mask' and not rows[i-1]['b']:r['transition']='through'
        if i and r['transition']==rows[i-1]['transition']=='through':r['transition']='slide'
        r['event']=min(.65,max(.25,(round((start+d*r['event'])*2/beat)*beat/2-start)/d))
        role='end' if op=='seal' else 'peak' if i==peak else 'hook' if not i else 'build'
        energy=1 if role=='peak' else .42 if op=='seal' else .52+.41*i/len(rows)
        switch={'input':'key','canvas':'drop','gallery':'slide','strike':'press','rewrite':'key','cascade':'drop','seal':'win','trace':'slide','compare':'switch','scan':'tap','flow':'drop','sculpt':'ping','kinetic':'tick'}[op]
        h=r['event']
        hits=[(h,switch,.49)]
        if op=='canvas':
            hits.extend([(max(.04,h-.19),'sweep',.22),(min(.88,h+.16),'ping',.28)])
        if op in ('flow','cascade','rewrite','trace'):
            n=4 if op!='flow' else min(6,len(r['a'].split('|')))
            for k in range(n):hits.append((max(.055,h-.235)+.205*k/max(1,n-1),'key' if op=='rewrite' else 'tick',.21+.026*k))
            hits.append((min(.86,h+.21),'ping',.37))
        if any(r.get('surfaces',[])) and op=='sculpt':
            hits.extend([(h*.52,'slide',.25),(.79,'ping',.2)])
        if r.get('motion') in ('dial','reel'):
            hits.extend((h-.19+k*.038,'tick',.12+k*.02) for k in range(6))
        if op=='gallery':
            total=r['a'].count('|')+1
            hits.extend(((j+.54)/total,'slide',.31) for j in range(total-1))
        if op=='scan':hits.append((.75,'ping',.36))
        if i:
            if r['transition']!='cut':events.append(dict(time=round(start-.106,4),action='sweep' if r['transition'] in ('spin','slide','through') else 'reverse',gain=.34))
            hits.append((0,'drop' if i==peak else 'tap',.25))
        for u,act,g in hits:events.append(dict(time=round((start+d*u)*frame)/frame,action=act,gain=g))
        shots.append(dict(start=start,end=end,headline=r['caption'] or (r['action'] if op in ('scan','gallery','canvas') else r['b'] or r['a']),action=r['action'],device=op,role=role,
                          transition=r['transition'],visual='motion',energy=energy,beats=sorted(set(v[0] for v in hits)),items=[],features=[]))
        start=end
    for i,r in enumerate(rows):
        if r['op']=='scan' and assets[r['a']].get('footage'):
            r['offset']=sum(shots[k]['end']-shots[k]['start'] for k in range(i) if rows[k]['op']=='scan' and rows[k]['a']==r['a'])
    return dict(v=7,edition=7,studio=dict(version=2,emblem=shape,seed=seed,palette=pal,scenes=rows,story=plain(draft.get('story'),250)),
                motion=dict(nodes=[]),shots=shots,events=sorted(events,key=lambda e:e['time']),soundtrack=track,bpm=BPM[track],
                promise=j['brief']['promise'],hook=shots[0]['headline'],closing=shots[-1]['headline'],notes=[],omitted=[],issues=issues+j['brief'].get('checks',[]))
