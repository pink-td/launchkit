"""Read-only verification. Exits non-zero on partial cohorts or altered inputs."""
import sys
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from campaign import fingerprint
from report import allrecords,summary
from source import DATA,load,listing,sha
from trial import difference

def check(condition,message):
    if not condition:
        raise ValueError(message)

def verify():
    root=DATA/'tests/validation'
    protocol=load(root/'protocol.json')
    rows=listing('cohort')
    check(rows==load(root/'set.json') and len(rows)==100,'unexpected cohort')
    check(protocol['names']==[r[1] for r in rows],'changed names or ordering')
    check(len(set(protocol['names']))==100,'duplicate project')
    check(protocol['source']==fingerprint(),'campaign code differs from recorded protocol')
    check((protocol['seconds'],protocol['turns'])==(185,16),'budget mismatch')
    bygroup=defaultdict(Counter)
    stages=Counter()
    seen=set()
    models=Counter()
    frame_count=0
    for key,label,p,x in allrecords():
        if key=='local':continue
        check(x.get('end') and not x.get('prompt'),f'incomplete or prompted job {p}')
        if key=='validation':
            idx=x['index']
            check(1<=idx<=100 and idx not in seen and p.name==f'{idx:03d}',p)
            seen.add(idx)
            check(rows[idx-1]==[x['category'],x['repo'],x['requestedRef']],p)
            stages[x['level']]+=1
        for c in x['calls']:
            check(c['model'].startswith('deepseek-') and c['role'] in ('engineer','review'),p)
            models[c['model']]+=1
        v=summary(key,label,p,x)
        frame_count+=len(x['frames'])
        for a,b in zip(x['frames'],x['frames'][1:]):
            check(difference(p/a['file'],p/b['file'])==b['delta'],p)
        if x['source'].get('hash'):
            src=DATA/'sources'/x['repo']/x['requestedRef']/'source.zip'
            check(src.is_file() and sha(src)==x['source']['hash'],f'archive mismatch {p}')
        if v['verified']:
            check(any(t['tool']=='browser' for t in x['tools']),p)
        bygroup[label][v['status']]+=1
    check(len(seen)==100,f'only {len(seen)} completed jobs')
    for name,counts in bygroup.items():print(name,dict(counts))
    print('固定百仓阶段',dict(stages))
    print('模型调用',dict(models),'已校验画面',frame_count)
    print('指标只反映已记录的证据，不能替代对业务结果的人工核对。')

if __name__=='__main__':verify()
