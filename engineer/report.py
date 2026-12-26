"""Produce a portable, offline evidence book. No model or network calls."""
from source import *
import csv,datetime,collections,html,base64
from PIL import Image
from pathlib import Path
def allrecords():
    for key,label in [('first','首轮'),('first-cold','首轮'),('faults-2','故障'),('validation','原名单'),('local','我的测试')]:
        for p in sorted((DATA/'tests'/key).glob('*/result.json')):
            x=load(p)
            if key=='first' and x['index']<=3 and (DATA/'tests'/'first-cold'/p.parent.name/'result.json').exists():continue
            yield key,label,p.parent,x
LABELS=['未取得可运行源码','环境未就绪','已打开页面','识别工作界面','结果未确认','实操通过']
def summary(key,label,p,x):
    live=x.get('stage')=='complete' and bool(x.get('end'))
    review=x.get('review',{})
    kind=x.get('fault',{}).get('type','')
    grade=x['level']
    verified=live and grade==5 and review.get('passed') is True and review.get('app') is True and len(x['frames'])>=2 and len(x['calls'])>1 and x.get('prompt')=='' and all(c['model'].startswith('deepseek-') for c in x['calls'])
    verified=bool(verified and x['calls'][-1]['role']=='review' and x.get('finish',{}).get('blocked') is False
                  and any(f['visible'] and f['act'] and f['delta']>.015 for f in x['frames'][1:]))
    for f in x['frames']:
        if not re.fullmatch(r'frame-[0-9]{2,4}\.jpg',f['file']) or sha(p/f['file'])!=f['hash']:
            raise ValueError(f'截图校验失败 {p}')
    src=x.get('source',{})
    note=review.get('evidence') or x.get('error') or x.get('finish',{}).get('claim') or x['stage']
    status=LABELS[min(4,grade)] if not verified else '示例通过' if review.get('sample') else '实操通过'
    if not x.get('end'):status='进行中'
    if x.get('error'):status='执行异常'
    billing='402 Payment Required' in x.get('error','')
    if billing:status='额度中断'
    if key=='validation' and not x.get('end'):
        status='待续跑'
        note='本次记录没有结束标记，暂不计入已结束任务。'
    if x.get('finish',{}).get('blocked') and review.get('passed'):note='缺少成功结束信号，未计通过。'+note
    events=[]
    for t in x['tools']:
        if t['tool']=='browser' and '"frameIndex"' in t['result']:
            events.append(' · '.join(str(s['op']) for s in t['args'].get('steps',[]) if isinstance(s,dict) and 'op' in s))
    trace=[{'tool':t['tool'],'time':t['at'][11:19],'action':str(t['args'].get('command') or t['args'].get('reference') or t['args'].get('name') or t['args'].get('fact') or '')[:320]} for t in x['tools']]
    for t,step in zip(x['tools'],trace):
        if t['tool']=='browser':
            step['action']=' → '.join(str(op.get('op','')) for op in t['args'].get('steps',[]) if isinstance(op,dict))
        try:
            reply=json.loads(t['result'])
            text=reply.get('error') or reply.get('output') or reply.get('text') or ''
            step['out']=str(reply.get('status',''))+' '+str(text).strip()[-380:]
        except (TypeError,ValueError,AttributeError):
            step['out']=t['result'][-220:]
    if note=='本次探索达到预算':
        note+='。记录到 '+str(len(trace))+' 次工具调用、'+str(x.get('packages',0))+' 次依赖请求。'
        if trace:note+='最后一次工具返回（不一定是根因） '+trace[-1]['out'][-200:]
    return dict(key=key+'-'+p.name,group=label,index=x['index'],repo=x['repo'],kind=kind or x['category'],status=status,
                submitted=x.get('end') is not None and not billing,verified=verified,sample=bool(review.get('sample')),level=grade,note=note,
                claim=x.get('finish',{}).get('claim',''),ref=src.get('ref',''),source='按大小筛选' if src.get('filtered') else ('完整归档' if src.get('hash') else '未取得归档'),
                assets=[o.get('url',o.get('image','')) for o in x.get('assets',[])],calls=len(x['calls']),tokens=sum(c['tokens'] for c in x['calls']),
                steps=trace,events=events,images=[(p/f['file']).relative_to(DATA).as_posix() for f in x['frames']])
def records():
    rows=[summary(*r) for r in allrecords()]
    group='原名单'
    known={x['index']:x for x in rows if x['group']==group}
    if not (DATA/'tests/validation/protocol.json').exists():return rows
    entries=[]
    for idx,(cat,repo,ref) in enumerate(listing('cohort'),1):
        src=load(DATA/'sources'/repo/ref/'info.json')
        entries.append(known.get(idx,dict(key=f'validation-{idx:03d}',group=group,index=idx,kind=cat,repo=repo,
            status='未启动',submitted=False,verified=False,sample=False,level=0,note='尚未运行部署工程师，未计入已结束任务。',
            claim='',ref=ref,source='按大小筛选' if src.get('filtered') else ('完整归档' if src.get('hash') else '未取得归档'),
            assets=[],calls=0,tokens=0,steps=[],events=[],images=[])))
    return [x for x in rows if x['group']!=group]+entries
def publish():
    DATA.mkdir(exist_ok=True,parents=True)
    r=records()
    with (DATA/'audit.csv.pending').open('w',encoding='utf-8-sig',newline='') as f:
        cols=['group','index','repo','kind','source','ref','status','submitted','calls','tokens','note','key']
        w=csv.writer(f);w.writerow(cols)
        for v in r:
            w.writerow([("'"+str(v[k]) if str(v[k]).startswith(('=','+','-','@')) else v[k]) for k in cols])
    (DATA/'audit.csv.pending').replace(DATA/'audit.csv')
    data=json.dumps(r,ensure_ascii=False).replace('<',r'\u003c')
    (DATA/'index.html.pending').write_text((BASE/'dashboard.html').read_text('utf8').replace('/*DATA*/[]',data),'utf8')
    (DATA/'index.html.pending').replace(DATA/'index.html')
    print('report',DATA,'records',len(r),'calls',sum(x['calls'] for x in r),'tokens',sum(x['tokens'] for x in r))
    for group in ['首轮','故障','原名单','我的测试']:
        print(group,collections.Counter(x['status'] for x in r if x['group']==group))
if __name__=='__main__':publish()
