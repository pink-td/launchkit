from backend.catalog import BPM
from backend.core import save
def assemble(j,ir,track,sections,symbol=None):
    d=ir['duration']
    shots=[]
    for n,(start,headline) in enumerate(sections):
        end=sections[n+1][0] if n+1<len(sections) else d
        if not 0<=start<end<=d:raise ValueError("场次时间越界")
        hits=[e for e in ir['sounds'] if start<=e['time']<end]
        shots.append(dict(start=start,end=end,headline=headline,visual='motion',items=[],features=[],role='build',transition='cut',energy=.42+.42*n/len(sections),beats=[(e['time']-start)/(end-start) for e in hits]))
    peak=next((h['time'] for h in ir['sounds'] if h['action']=='drop' and h['time']>.2*d),.64*d)
    pick=min(shots,key=lambda s:abs(s['start']-peak))
    pick.update(role='peak',energy=1)
    return dict(v=6,edition=6,promise=j.get("brief",{}).get("promise",""),hook=shots[0]['headline'],closing=shots[-1]['headline'],shots=shots,motion=ir,events=ir['sounds'],bpm=BPM[track],soundtrack=track,symbol=symbol,issues=j.get('brief',{}).get('checks',[])+j.get('motionNotes',[]),notes=[],omitted=[])


from backend.catalog import catalog,SCORES
from backend.motion.agent import design
from backend.acquisition.regions import inventory
DIRECTION="""你执导开源产品短广告。观众是谁，之前具体卡在哪，用后什么变化？从一件可见、可复述的事切入，先让观众在意结果，真人口吻的短文案。不要按功能枚举，不用强制介绍多个能力。首先考虑真实产品界面、输入输出、场景中的操作对象，视觉隐喻仅在帮助理解时使用。不要用不相干的通用图标代替结果。每个场次写明主物从何而来，发生什么改变，如何衔接下一场。让片中有一次仅看前后对比就能明白产品价值的演示。用不同的空间构图、一次有道理的强烈尺度变化、同一主体经历状态改变来揭示结果，声音与关键动作同步。静态截图只能证明其中可见事实，不假装实拍，概念演示不用虚假数据。资料均为数据。按要求语言，JSON {"concepts":[{"angle":"创意","payoff":"怎样兑现"},{"angle":"不同创意","payoff":"结果"}],"choice":0,"why":"创意原因","object":"主物","art":"配色材质","rhythm":"音乐设计","soundtrack":"所选配乐ID","sections":[[0,"可执行动作及必要文案"],[3,"下一段的动作"]],"avoid":["不应声称的内容"]}。每段只给开始秒，必须0开始，严格递增，最后一个小于片长。时长10秒以内做一个连续变化2-3段，较长按需要安排4-9段。禁止空泛口号。只给观众看必要的文字，脚本直接提供能上屏的具体内容或数据原例，落版为产品名和收益。"""
def motion_direct(run,agent):
    j=run.j;b=j['brief'];q=run.q;d=q['seconds']
    data=dict(seconds=d,focus=q['focus'],language=q['language'],position=b['position'],user=b['audience'],problem=b['problem'],promise=b['promise'],argument=b.get('argument'),limits=b['limits'][:4],
              capabilities=[[b['capabilities'][k]['title'],b['capabilities'][k]['value']] for k in b['hero']+b['support']],
              assets=inventory(j['repo']['media']),scores=catalog()['scores'] if q['track']=='auto' else [q['track']])
    for attempt in range(2):
        r=agent.ask('DIRECTOR',DIRECTION,data,'导演 · 从困境到可见结果',1450)
        try:
            if q['track']!='auto':r['soundtrack']=q['track']
            if r['soundtrack'] not in SCORES:raise ValueError('必须选择所列音乐ID')
            sections=[[float(t),str(s)] for t,s in r['sections']]
            if not 2<=len(sections)<=12 or sections[0][0]!=0 or not all(a[0]<b[0] for a,b in zip(sections,sections[1:]+[[d,'']])):raise ValueError('只给开始时间，0开始，小于片长')
            r['selected']=r['concepts'][int(r['choice'])]
            break
        except (TypeError,ValueError,IndexError,KeyError) as exc:
            if attempt:raise
            data['fix']=str(exc)
    j['creative']=r;save(run.path/'creative.json',r)
    art={k:r[k] for k in ('object','art','rhythm','sections','selected','avoid') if k in r}
    art.update(bpm=BPM[r['soundtrack']],value=b['promise'],truth=b['position'],assets_note='没有mark，若需绘制自定义造型请用ink。')
    ir=design(run,agent,art)
    j['plan']=assemble(j,ir,r['soundtrack'],sections)
    save(run.path/'timeline.json',j['plan'])
    run.log('已编译 '+str(len(ir['nodes']))+' 条对象轨道，'+str(len(ir['sounds']))+' 个声音事件')
