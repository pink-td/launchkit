"""Ground the draft in the available surfaces and carry objects across cuts."""
import re
from copy import deepcopy
from backend.direction.plan import compile_plan
from backend.core import save
def conform(run):
    j=run.j;original=j['plan'];q=j['request'];assets=j['repo']['media']
    b=j['brief'];cn=q['language']=='中文'
    origin=deepcopy(original);work=origin['shots'];notes=[]
    docs=re.sub(r'\W','',(' '.join(f['text'] for f in j['repo']['facts'] if f['kind']=='doc')+' '+str(b['features'])).lower())
    def can_drop(s):
        remaining=[t for t in work if t is not s]
        return len(remaining)>={15:3,30:5,45:7,60:9}[q['seconds']] and set(b['hero'])<=set(k for t in remaining for k in t['features'])
    for i,s in enumerate(list(work)):
        if s['visual']=='channels':
            proven=[x for x in s['items'] if re.sub(r'\W','',x.lower()) in docs]
            if len(proven)<len(s['items']):
                if len(proven)>=2:s['items']=proven;notes.append("移除无依据的渠道名")
                elif can_drop(s):notes.append("删除无投递证据的消息镜头");work.remove(s)
                else:
                    s['visual']='result';s['items']=[b['capabilities'][s['features'][0]]['title']]
                    s['headline']=s['items'][0];b['checks'].append("缺少消息证据，需人工确认替换画面")
    plan=compile_plan(origin,j,False)
    plan['issues']+= [e for e in original.get('issues',[]) if '连续镜头' in e]
    if any(s['visual']=='channels' and any(re.sub(r'\W','',x.lower()) not in docs for x in s['items']) for s in work):plan['issues'].append('消息渠道需要复核')
    for i,s in enumerate(plan['shots']):
        s['carry']=plan['shots'][i-1]['items'][-1] if i else ''
    plan['notes']=original.get('notes',[])+notes
    j['plan']=plan
    save(run.path/'timeline.json',plan)
    run.log('镜头校正 · '+('，'.join(notes) if notes else '素材及落点已检查'))
    return plan
