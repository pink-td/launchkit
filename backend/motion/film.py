"""Commission -> evidenced story -> camera/sound -> blind screening -> bounded recut."""
import json,re,math
from backend.acquisition.examples import examples
from backend.core import save,load,digest
from backend.catalog import catalog,BPM,SCORES
from backend.acquisition.producer import vision
from backend.motion.production import palette,plain,number,pick,paths,TRANS,STYLES,CAMERAS,unsupported
from backend.understanding.repository import SECRET
DIRECT="""你负责真实产品短片。观众初次听说此产品。先用具体的麻烦或结果建立兴趣，前8秒就出现主角的用途。一个真实例子要讲完：触发→产品做了什么→看得见的结果→对使用者有什么好处。每一镜必须增加一条有用信息，不要抽象图标、空泛口号和教程式安装。片子无旁白。你写在why里的信息观众看不到。观众只看a,b和原图，保证能懂。给原图简短的解释性焦点文字只在必要时使用。严格使用给定语言，代码例外。
若有真实交互 session，在story中只描述实机发生的行为，只围绕这一次操作写具体开场和收益，不得增加不可见的步骤、效果或功能。hook 必须含一条简短 title，phase=problem，体现动机，不要提前说出数字答案，不能引入其他痛点。可以从结果闪现、痛点短句或直接操作开场，自选 opening 为 reveal、hook、live。不要写演示画面无法支持的承诺。输出JSON {"opening":"reveal/hook/live","story":"一句故事","ending":"明确的产品类别及用户收益，中文14字内","shots":[{"kind":"scene类型","proof":0,"phase":"problem/action/result/benefit","a":"实际输入或短句","b":"可见结果","asset":"asset0.img","targets":["r1"],"source":"E1","why":"动作以及对观众的新信息","seconds":3.4}]}。
允许自由排序。无图时用可验证示例演出效果，切勿臆造截图。每镜选一种：
screen 用已有截图焦点或动态素材，asset必须是给出的文件名，targets只选可见结果而非无关设置。a最多10字，b空。优先实机交互，动态素材不加文字。证据不同才重复同一张静态图。仓库动图和本机演示优先。
change 实例中值、错误或内容如何变化，a为简短原始值，b为实际结果。不要解释语。command 实际命令行或API到输出，a,b保留原文和必要换行。chat 对话示意，一问一答。edit 文件内容逐行改变。list 数据表的实际前后变化，每行一条用换行符。trace 表示任务经过具体的步骤，a用|分隔2到4个极短动宾词，b为收益短句。只在跨应用工作流中用一次。若提供 examples，优先选择最能讲清使用者痛点的例子，change 或 command 带 example 字段（如 X1），原文由系统植入，禁止改写。title 单个有信息量的短句，a最多12字，b空。不要连续title。严禁臆造统计、权限、安全结论。每个例子标注给出的source证据编号。不能从仓库验证的操作不做。避免重复句子、讲内部细节。没有界面时不能回避最关键的具体输入输出。proof是原营销拍摄清单中0起的编号。
按实际内容分配时长，留出约2秒品牌落版，由系统添加。优先真实画面。每镜以约2-6秒为宜。演示聊天和助手交互时优先选择chat的生动对话情境，给观众看一句短请求及有帮助的短回答。用角色对话模拟，不得编造实测，禁止展示内部函数、存储文件和实现名。chat 对话必须紧扣能力。若核心价值是帮助用户操作界面，给出具体目标，不要向普通观众讲实现代码和配置，短句点到为止。"""
MOVE="""你是动效摄影和音乐总监。根据具体对比与视觉素材自由制定节奏，声音给观众留出读懂结果的空间。尽可能保持主体连续，跳切有动机，不要固定序列。选择背景 surface 为 follow 根据实拍内容变化，silk 丝绸反光，ripple 同心波纹，blade 光栅，glass 磨砂散射，dots 点阵涟漪。只返回JSON {"surface":"follow","palette":["三种六位HEX主色","辅色","强调色"],"track":"从给定曲库挑选","arrangement":"chamber/pulse/ambient/breaks","climax":3,"direction":"视觉与声音构想","shots":[{"i":0,"style":"dark/light/color/aurora/milk","camera":"lock/pull/track/dive/arc","transition":"cut/slide/spin/wipe/through","event":0.45,"duration":3.5,"weight":0.8,"sound":"key/press/tick/ping/slide/drop/switch/none","path":[[0.25,0.5],[0.55,0.6]]}]}。i从0起，event为主要动作在镜头内的时间比例0.24-0.64，weight是0到1的音乐强度。path控制背景光与焦点。快慢根据实际情绪，不必每镜都用音效。主导声音取决于动作形态。文字输入、候选列表适合轻巧的 chamber 断奏，应答迅速的连续按键适合 breaks 切分节奏，缓慢揭示图形用 ambient 空间层次，有明显渐强的流程适合 pulse。根据此片实际节奏选乐器，给动作段足够展示时间。"""
KEYS=('screen','change','command','chat','edit','list','trace','title')
def clean(v,n):
    if not isinstance(v,str) or SECRET.search(v):return ''
    return '\n'.join(x.rstrip() for x in v.splitlines() if x.strip())[:n]
def material(run):
    root=run.path;j=run.j;pack=j['production']
    facts=load(root/'brief.json')['evidence']
    # Show examples and behaviour lines before ordinary headlines.
    texts=[(k,plain(v.get('text'),205)) for k,v in facts.items() if not SECRET.search(str(v.get('text','')))]
    texts.sort(key=lambda kv:(not bool(re.search(r'[()]|=>|[→]|example|usage|demo',kv[1],re.I)),facts[kv[0]]['kind']!='doc'))
    media={}
    for v in j['repo']['media']:
        if v['name'] not in pack['usable']:continue
        media[v['name']]=dict(kind=v.get('category'),path=v.get('path'),visible=v.get('visual') or v.get('shows'),proof=v.get('proof',[]),
            measurement=dict(changedRegion=v.get('actionBox'),resultRegion=v.get('resultBox')),anchors={s['label']:s['text'] for s in v['regions']},seconds=v.get('footage',{}).get('duration',0),
            operations=[{k:v for k,v in a.items() if k in ('name','op','value','state','visible')} for a in v.get('actions',[])])
    pairs=examples(facts,pack.get('terminal'))
    selected=dict(texts[:95])
    for entry in pairs.values():
        k=entry['source']
        selected[k]=facts[k]['text'][:205] if k in facts else entry['input']+' → '+entry['output']
    return dict(examples=pairs,brief=pack['brief'],commission=pack['request'],evidence=selected,media=media,language=run.q['language'],runtime=pack.get('terminal'),missing=pack['uncovered'])
def check_story(script,data):
    rows=[];seen=set();flags=[];media=data['media'];evidence=data['evidence'];D=data['brief']['length']
    for item in (script.get('shots') or [])[:24]:
        if not isinstance(item,dict):continue
        op=item.get('kind')
        if op not in KEYS:continue
        a=clean(item.get('a'),115);b=clean(item.get('b'),162)
        ref=str(item.get('source',''));idx=item.get('proof')
        precise=data.get('examples',{})
        pair=precise.get(str(item.get('example','')))
        if pair and op in ('command','change','edit','list'):
            a,b,ref=pair['input'],pair['output'],pair['source']
            op='command' if pair['origin']=='runtime' else 'change'
        if not media and precise and op in ('command','change','edit','list'):
            if not any(v['input']==a and v['output']==b for v in precise.values()):flags.append('必须使用给出的 example 编号，禁止拆分或编造输入输出')
            if D<=15 and any(s['kind'] in ('command','change','edit','list') for s in rows):continue
        if not isinstance(idx,int) or not 0<=idx<len(data['brief']['proof']):idx=None
        r=dict(kind=op,source=ref if ref in evidence else '',why=plain(item.get('why'),185),proof=idx,
            phase=pick(item.get('phase'),('problem','action','result','benefit'),'action'),seconds=number(item.get('seconds'),1.2,8,3.4))
        if op in ('command','change','edit','list') and any(v['input']==a and v['output']==b for v in precise.values()):r['phase']='result'
        if op=='screen':
            key=str(item.get('asset','')).split('.')[0]+'.img'
            if key not in media:continue
            m=media[key]
            tags=[x for x in re.findall(r'r\d+',str(item.get('targets',[]))) if x in m['anchors']][:2]
            if m['seconds']:tags=[];a=''
            if len(a)>24 or '\n' in a:a=''
            r.update(asset=key,targets=tags)
            signature=(key,*tags)
            if any(v.get('asset')==key for v in rows) and not tags:continue
        else:
            signature=(a.strip('?!。？！').lower(),b)
            if not a or (op!='title' and (not b or a==b)):continue
            if op=='title':
                if rows and rows[-1]['kind']=='title':continue
                if len(a)>38:continue
                b=''
            if op in ('change','edit','command','list') and not r['source']:flags.append('数据示例需要有效source编号')
            if op not in ('title','trace') and (max(map(len,(a+'\n'+b).splitlines()))>62 or len((a+'\n'+b).splitlines())>9):
                flags.append('长命令或结果无法读完，请提取有意义的部分')
        if signature in seen:continue
        seen.add(signature)
        rows.append(dict(r,a=a,b=b))
    # Runtime recordings carry their own timeline. Replace prose imitations with the observed actions.
    demo=next((k for k,v in media.items() if v.get('kind')=='session'),None)
    if demo and media[demo].get('operations'):
        m=media[demo]
        live=next((s for s in rows if s.get('asset')==demo),None)
        if live is None:
            live=dict(kind='screen',source='',why=m['visible'] or '实机操作',proof=next(iter(m.get('proof',[])),None),phase='result',seconds=m['seconds'],asset=demo,targets=[],a='',b='')
        titles=[s for s in rows if s['kind']=='title']
        opening=pick(script.get('opening'),('reveal','hook','live'),'hook' if titles else 'live')
        others=[s for s in rows if s.get('asset') and s['asset']!=demo and s['proof']!=live['proof']]
        def clip(seg):
            return dict(live,segment=seg,proof=next(iter(m.get('proof',[])),None),phase='action' if seg in ('action','establish') else 'result',
                why={'reveal':'先看实际完成效果','action':'在运行页面操作','establish':'定位操作位置','result':'观察操作后的实际变化'}[seg])
        prefix=[clip('reveal')] if opening=='reveal' else [t for t in titles if t['phase']=='problem'][:1] if opening=='hook' else []
        if opening=='hook' and not prefix:flags.append('缺少有意义的开场')
        if opening!='reveal' and (opening=='hook' or len(m['operations'])>3):prefix.append(clip('establish'))
        benefit=next((s for s in titles if s['phase']=='benefit' and s not in prefix),None)
        rows=prefix+[clip('action'),clip('result')]+others[:max(0,min(3,D//10-1))]+([benefit] if benefit and D>=25 else [])
    evidence_count=sum(r['kind'] in ('screen','change','command','edit','list') for r in rows)
    frames=[r for r in rows if r['kind']=='screen']
    if sum(r['kind'] in ('command','edit','change','list') for r in rows)>max(2,D//14):flags.append('数据特写过多，不要轮播参数；用同一用户任务的痛点与收益衔接')
    if not evidence_count and not any(r['kind']=='chat' and r['source'] for r in rows):flags.append('缺少可核查的操作画面或真实输入输出')
    if not demo and len(rows)<max(2,int(D/7)):flags.append('信息不足；增加推进主线的动作和影响，禁止填充镜头')
    if not demo and not any(r['phase']=='problem' for r in rows) and not (rows and rows[0]['kind']=='title'):flags.append('让观众知道为什么需要它')
    if not any(r['phase'] in ('result','benefit') for r in rows):flags.append('缺少可见成果')
    if len([r for r in rows if r['kind']=='title'])>max(2,D//13):flags.append('文字镜头过多')
    if any(m['kind']=='session' for m in media.values()) and not any(media[r['asset']]['kind']=='session' for r in frames):flags.append('必须呈现本机交互结果')
    if media and not frames:flags.append('适用的产品原图未入镜')
    if sum(1 for r in rows if r['kind']=='trace')>1:flags.append('避免流程文字轮播')
    fn=unsupported({'studio':{'scenes':[dict(op='rewrite',a=r['a'],b=r['b']) for r in rows if r['kind'] in ('command','edit','change')]}},{k:{'text':v} for k,v in evidence.items()})
    if fn:flags.append('没有函数依据 '+','.join(fn[:4]))
    if not clean(script.get('ending'),56):flags.append('缺少明确的用途落版')
    return rows,list(dict.fromkeys(flags))
def plan(run,agent,feedback=None):
    j=run.j;data=material(run);roundno=int(bool(feedback))
    if feedback:data['audienceReview']=feedback
    if data['examples'] and not data['media']:
        data['exactPolicy']='已提取原文或实测数据 examples。若与产品相关，用最能表现用途的一组。15秒片只演一个场景，用一条 problem 型 title 加一条 change，example 指向正确的 X 编号，再用简短收益落版。不要显示配置，禁止增加其他参数。长片如要再举例，仍须用 example 编号，每个结果用原文。'
    data['editorialRules']='控制阅读负担。全片只保留一个可验证的例子，禁止连续讲参数。简短主张只承担痛点或者收益。不要放安装、示例配置、内部术语。严禁把解释性句子放入输入输出镜头。每个屏幕必须可复述。' 
    data['examplesPolicy']='数据特写至多'+str(max(2,run.q['seconds']//14))+'次。只写具体输入和具体结果，验证时以原始素材为准。若实机素材是session，使用原始动作，把screen连续演示作为全片主线，不额外用文字描述同一动作。'
    best=None
    for turn in range(2):
        result=agent.ask('DIRECTOR',DIRECT,data,'视觉导演 · 根据实拍和功能证据编排' if not feedback else '重剪 · 根据实际审片纠正表达',5600)
        rows,flags=check_story(result,data)
        rank=(len(flags),-len({r['proof'] for r in rows if r['proof']!=None}),-len(rows))
        if rows and (best is None or rank<best[0]):best=rank,result,rows,flags
        if not flags:break
        data.update(previous=result,fix=flags)
    if not best:raise ValueError('没有可用的分镜。请在素材区补充操作画面。')
    _,result,rows,flags=best
    if not any(r['kind'] in ('screen','change','command','edit','list','chat') for r in rows):
        raise ValueError('缺少能讲清产品的示例，请补充演示或启用沙箱。')
    intent=dict(opening=result.get('opening',''),story=plain(result.get('story'),260),ending=clean(result.get('ending'),52) or plain(j['brief']['position'],40),scenes=rows)
    evidence_review=agent.ask('MARKETING','这是宣传片，审查观众看得到的内容。session 是实机拍摄，reveal/establish/action/result 是同一次操作的不同切段，proof 只是素材的原检索线索而非片中台词，允许同一编号，不能因未逐一展示营销清单或技术细节而扣分。只考虑画面可见的行为、标题和落版。实机核对以 operations 为准。逐一复核真实动作。核对可见输入、输出是否得到文档支持、画面是否与用途匹配、是否有误导、产品定位是否正确。没有视觉模型时，OCR无法看出图形，不能断言图形不存在。变化区域为真实帧差。请把演示对话、示例和实测区分开，chat 是标注示意的交互场景，不要求逐字出现在证据里。只把证据反驳的严重事实错误列入 problems，禁止输出审美建议，轻微问题保留在notes。可给出有证据的修正。仅返回JSON {"problems":["需要人工核对的实质问题"],"fixes":[{"i":0,"source":"证据编号","a":"替换输入","b":"替换输出"}]}。不要新造API。',dict(plan=intent,media=data['media'],evidence=data['evidence'],runtime=data['runtime'],examples=data['examples']),'策划 · 核对画面与功能事实',1700)
    for fix in (evidence_review.get('fixes') or []):
        if not isinstance(fix,dict) or not isinstance(fix.get('i'),int) or not 0<=fix['i']<len(rows):continue
        r=rows[fix['i']]
        if r['kind'] not in ('command','edit','list','change') or str(fix.get('source')) not in data['evidence']:continue
        if any(v['input']==r['a'] and v['output']==r['b'] for v in data.get('examples',{}).values()):continue
        alt=dict(r,**{k:fix[k] for k in ['a','b','source'] if fix.get(k)})
        test,issues=check_story(dict(shots=[alt],ending=intent['ending']),dict(data,media={}))
        if test and not any('函数依据' in x or '长命令' in x for x in issues):r.update(test[0])
    _,flags=check_story(dict(shots=rows,ending=intent['ending'],opening=intent['opening']),data)
    if any(s.get('segment') for s in rows):
        if run.q['seconds']>20 and len(rows)<6 and sum(r['kind']=='screen' and r.get('segment')=='action' for r in rows)==1:
            flags.append('单次操作不足以支撑所选片长，建议补拍或选择 15 秒')
        flags=[x for x in flags if '开场' not in x or not any(r['kind']=='title' for r in rows)]
    flags.extend(plain(s,120) for s in (evidence_review.get('problems') or [])[:4] if isinstance(s,str))
    tracks=catalog()['scores']
    options=sorted(tracks,key=lambda x:digest([x,intent['story']]))[:12]
    art=agent.ask('MOTION',MOVE,dict(plan=intent,seconds=run.q['seconds'],assets=data['media'],scores={k:tracks[k] for k in options},feedback=feedback),'视听设计 · 镜头、接点和编曲',4100)
    proposal=dict(intent=intent,art=art,flags=flags)
    save(run.path/f'cut-{roundno}.json',proposal)
    timeline=compile_film(j,proposal)
    j.update(creative=intent,plan=timeline)
    save(run.path/'timeline.json',timeline);save(run.path/'motion.json',timeline['studio'])
    return timeline
def compile_film(j,proposal):
    intent,art=proposal['intent'],proposal['art']
    q=j['request'];D=q['seconds'];fps=q['fps']
    seed=digest(intent)
    colors=palette(art.get('palette'),seed)
    song=pick(q.get('track'),SCORES,None) if isinstance(q.get('track'),str) else None
    if not song:song=pick(str(art.get('track')),SCORES,list(SCORES)[int(seed[:5],16)%len(SCORES)])
    beat=60/BPM[song]
    form=pick(art.get('arrangement'),['pulse','chamber','breaks','ambient'],'chamber')
    shots=[];rows=[];events=[];durations=[]
    material={x['name']:x for x in j['repo']['media']}
    views={v['i']:v for v in art.get('shots',[]) if isinstance(v,dict) and isinstance(v.get('i'),int)}
    for i,s in enumerate(intent['scenes']):
        v=views.get(i,{})
        kind=s['kind'];op='scan' if kind=='screen' else 'kinetic' if kind=='title' else 'performance'
        h=number(v.get('event'),.24,.64,.42)
        r=dict(op=op,mode=kind,segment=s.get('segment'),a=s['a'],b=s['b'],action=s['why'],object='lens',caption='',event=h,
               path=paths(v.get('path')),style=pick(v.get('style'),STYLES,'dark'),camera=pick(v.get('camera'),CAMERAS,'lock'),
               transition=pick(v.get('transition'),['cut','slide','spin','wipe','through'],'cut') if i else 'cut',
               phase=s['phase'],proof=s['proof'],source=s['source'],energy=number(v.get('weight'),.08,1,.66),
               cue=pick(v.get('sound'),['key','press','tick','ping','slide','drop','switch','none'],'none'))
        duration=number(v.get('duration'),1.3,7,s['seconds'])
        if op=='scan':
            m=material[s['asset']]
            if m['name'] not in j['production']['usable']:raise ValueError('分镜引用未获确认的素材')
            r.update(a=s['asset'].split('.')[0],b=','.join(s['targets']),callout=s['a'],source=m['kind'])
            if m.get('footage'):duration=min(12,max(3.4,m['footage']['duration']))
            if s.get('segment'):
                take=s['segment']
                natural={'establish':1.35,'action':min(13,max(m['footage']['duration']*1.65,4.8)),'result':2.45,'reveal':1.55}[take]
                duration=natural*number(v.get('duration',natural)/natural if isinstance(v.get('duration'),(int,float)) else 1,.83,1.22,1)
                r['callout']=''
            if rows and rows[-1]['op']=='scan' and rows[-1]['a']==r['a'] and rows[-1].get('segment')!='reveal':r['transition']='cut'
        elif op=='kinetic':duration=min(duration,2.35)
        else:duration=max(duration,2.9)
        rows.append(r);durations.append(duration)
    close=min(3.2,max(2.18,len(intent['ending'])*.167))
    rows.append(dict(op='seal',a='',b=j['repo']['name'],caption=intent['ending'],object='lens',camera='lock',event=.39,path=[],style=rows[-1]['style'],transition='cut',action=intent['ending'],phase='brand',energy=.29,cue='win'))
    # Give the payoff a downbeat. Keep timing proportional, with no imposed shot order.
    peak=int(number(art.get('climax'),0,len(rows)-2,next((i for i,r in enumerate(rows) if r['phase']=='result'),max(0,len(rows)-2))))
    cursor=0;start=0
    for i,r in enumerate(rows):
        last=i==len(rows)-1
        if not last:cursor+=(D-close)*durations[i]/sum(durations)
        end=D if last else round(round(cursor*2/beat)*beat*.5*fps)/fps
        if end-start<.48:raise ValueError('镜头密度过高')
        hit=start+(end-start)*r['event']
        ticks=[r['event']]
        def cue(t,key,g):
            if key!='none' and 0<=t<D:events.append(dict(time=round(t*fps)/fps,action=key,gain=g))
        cue(hit,r['cue'],.37)
        if r['transition']!='cut':cue(start-.12,'slide' if r['transition']=='slide' else 'sweep',.23)
        if i==peak:cue(hit-.21,'stop',.68)
        if r['op']=='scan':
            m=material[r['a']+'.img']
            if m.get('actions') and r.get('segment')=='action':
                for act,t in zip(m['actions'],m['footage']['times'][1::2]):
                    moment=start+(t-.5)*(end-start)/(m['footage']['duration']-1.515)
                    cue(moment,{'enter':'ping','down':'tick','fill':'key'}.get(act['op'],'tap'),.33)
                    if act['op']=='fill':
                        for z in range(1,min(6,len(act.get('value','')))):cue(moment-z*.052,'key',.145)
        if r.get('mode') in ('command','chat','edit'):
            for x in (.09,.143,.182):cue(start+x*(end-start),'key',.13)
        shots.append(dict(start=start,end=end,headline=r.get('callout') or r['action'] or r['b'] or r['a'],action=r['action'],device=r.get('mode',r['op']),role='end' if last else 'peak' if i==peak else 'build',transition=r['transition'],visual='motion',energy=r['energy'],beats=ticks,items=[],features=[]))
        start=end
    return dict(v=8,edition=8,studio=dict(version=3,surface=pick(art.get('surface'),['silk','ripple','glass','blade','dots'],'follow'),scenes=rows,seed=seed,palette=colors,story=intent['story'],arrangement=form,direction=plain(art.get('direction'),250)),
                motion=dict(nodes=[]),shots=shots,events=sorted(events,key=lambda e:e['time']),soundtrack=song,bpm=BPM[song],
                promise=j['brief']['promise'],hook=shots[0]['headline'],closing=intent['ending'],notes=[],omitted=[],issues=proposal['flags'])
