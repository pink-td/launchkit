"""Review the actual IR against the director's statements. Never invent extra nodes or captures."""
from copy import deepcopy
from backend.motion.inspect import rehearsal
from backend.motion.compiler import string,color,require,SHAPES,num
from backend.motion.agent import check
from backend.core import save
import re
PROMPT="""按导演方案审核实际画面，校正事实和主物连续性。只返回JSON {"review":"简述","edits":[{"id":"原ID","kind":"种类","label":"内容","color":"六位HEX","first":"起始布局","last":"末布局"}],"warnings":["留给人的未解决问题"]}。仅给需要修改的字段，空数组表示无误。objects=[id,种类,内容,颜色,数量,起,止,x,y,宽,高,末或主要布局]。count 的 A:B 是数值真的从A变到B，方向必须正确，不要虚构状态。若应为固定值就改type。type文字要直接、短小、对比强。没有文字的物件用'-'。同一物品特写与群体如有同一张实体贴图可统一用prism及同一asset编号，切忌无关图形，保持清晰，不能改变产品截图含义。允许将相同物件设为相同种类，优先采用已定义对象。不可虚构效果。批量可指定首末布局，选 row、orbit、scatter、grid:列数、split:列数、tunnel、spiral，保持简报要求。不要写导演术语上屏，不改程序时间。"""
def revise(run,agent,creative,ir):
    refs=run.j['repo']['media']
    scene=rehearsal(ir,refs)
    if ir['duration']<10 and not any(n['kind']=='count' for n in ir['nodes']):return ir
    prompt={'direction':creative,'objects':scene['objects'],'assets':{a['name']:a.get('caption','') for a in refs}}
    response=agent.ask('MOTION',PROMPT,prompt,'动效 · 核对实际数值、文案与主物',840)
    save(run.path/'fidelity.json',response)
    if response.get('warnings') and any(n['kind']=='count' for n in ir['nodes']):
        counts=[[n['id'],n['label'],n['keys'][0][0],n['keys'][-1][0]] for n in ir['nodes'] if n['kind']=='count']
        numeric=agent.ask('MOTION','你是时间线核对员。tracks 每条依次为对象ID、待纠错数字、起始秒、结束秒。逐条核对这个时间窗内导演给出的已知数值。只给此单个时间窗对应的一个确定整数，不描述变化，不可写区间。忽略其他时间段，不确定的项省略。严格JSON键 values，值为对象ID到单个整数的映射。',dict(direction=creative,tracks=counts),'动效 · 数值专项复核',240)
        for key,_,s,e in counts:
            value=str(numeric.get('values',{}).get(key,''))
            if re.fullmatch(r'-?\d{1,6}(?::-?\d{1,6})?',value):
                response.setdefault('edits',[]).append(dict(id=key,label=value,kind='count' if ':' in value else 'type'))
        save(run.path/'numeric.json',numeric)
    out=deepcopy(ir)
    for e in response.get('edits',[])[:60]:
        try:
            n=next(n for n in out['nodes'] if n['id']==e['id'])
            kind=e.get('kind',n['kind']);label=string(str(e.get('label',n['label'])),84)
            if n['kind'] in ('photo','focus') or kind in ('photo','focus'):continue
            require(kind in SHAPES or kind=='ink','kind')
            if kind=='ink':require(label in out['ink'],'ink')
            if kind=='mark':continue
            if kind=='prism':require(any(a['name']==label+'.img' for a in refs),'ref')
            if kind=='count':require(re.fullmatch(r'-?\d{1,6}:-?\d{1,6}',label),'count')
            n.update(label=label,kind=kind,color=color(e.get('color',n['color'])))
            for idx,key in [(0,'first'),(-1,'last')]:
                if n['n']>1 and re.fullmatch(r'(grid|split):[1-9]\d?|orbit|scatter|tunnel|spiral|row',e.get(key,'')):n['keys'][idx][8]=e[key]
        except (ValueError,TypeError,StopIteration,KeyError):run.j['motionNotes'].append('有未采用的审片建议')
    run.j['motionNotes']+=[str(w)[:120] for w in response.get('warnings',[])[:4]]
    check(out);save(run.path/'motion.json',out)
    return out

