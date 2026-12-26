"""Resume only billing interruptions or incomplete jobs. Keep every original attempt."""
import sys,datetime,threading,concurrent.futures,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from campaign import fingerprint
from source import DATA,load,listing
from trial import Job
from brain import HTTP,settings
from machine import IMAGE
from report import publish

def interrupted(record):
    return not record.get('end') or '402 Payment Required' in record.get('error','')

class BillingPause(RuntimeError):pass
class StopGate:
    def __init__(self):
        self.stop=threading.Event()
    def check(self,request):
        if self.stop.is_set():raise BillingPause('402 Payment Required · batch paused')
    def observe(self,response):
        if response.status_code==402:
            self.stop.set()
            raise BillingPause('402 Payment Required · billing interrupted')

def resume():
    settings()
    root=DATA/'tests'/'validation'
    cfg=load(root/'protocol.json')
    rows=listing('cohort')
    if not cfg or len(rows)!=100 or rows!=load(root/'set.json') or cfg['names']!=[r[1] for r in rows]:
        raise ValueError('未找到匹配的百仓实验名单')
    if cfg['source']!=fingerprint() or (cfg['turns'],cfg['seconds'])!=(16,185):
        raise ValueError('实验代码或预算与原记录不匹配')
    if cfg['image']!=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',IMAGE]).decode().strip():
        raise ValueError('镜像版本与原记录不匹配')
    pending=[]
    for n,row in enumerate(rows,1):
        d=root/f'{n:03d}'
        x=load(d/'result.json')
        if x and not interrupted(x):continue
        if x and (x['index']!=n or x['repo']!=row[1]):raise ValueError('记录编号不匹配')
        src=DATA/'sources'/row[1]/row[2]/'source.zip'
        pending.append((src.stat().st_size if src.exists() else 10**10,n,row))
    pending.sort()
    print('待执行',len(pending),'保持原始结论',100-len(pending),flush=True)
    if not pending:return 0
    # Request/response hooks stop billing errors before the normal network retry path.
    gate=StopGate()
    HTTP.event_hooks['request'].append(gate.check)
    HTTP.event_hooks['response'].append(gate.observe)
    backup=DATA/'tests'/'interrupted'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    def one(item):
        if gate.stop.is_set():return
        _,n,row=item
        folder=root/f'{n:03d}'
        if folder.exists():
            if not interrupted(load(folder/'result.json')):raise ValueError('已完成的记录不能覆盖')
            backup.mkdir(parents=True,exist_ok=True)
            folder.rename(backup/folder.name)
        Job(root,row,n).run(cfg['turns'],cfg['seconds'])
    try:
        # Start one genuine pending task first, so depleted accounts do not start four VMs.
        one(pending[0])
        if not gate.stop.is_set():
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                list(pool.map(one,pending[1:]))
    finally:
        HTTP.event_hooks['request'].remove(gate.check)
        HTTP.event_hooks['response'].remove(gate.observe)
        publish()
    if gate.stop.is_set():
        print('DeepSeek 返回 HTTP 402。已暂停，处理账户额度后可再次续跑。')
        return 3
    return 0

if __name__=='__main__':sys.exit(resume())
