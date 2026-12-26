"""Pre-registered, resumable single-trial benchmark. Do not run concurrently on same data root."""
from trial import *
import subprocess as sp
def fingerprint():
    return {p.relative_to(BASE).as_posix():sha(p) for p in sorted([*BASE.glob('*.py'),*BASE.glob('vm/*')]) if p.is_file() and p.name not in ('live.py','report.py','studio.py')}
def main():
    settings()
    rows=listing('cohort')
    assert len(rows)==len({row[1].lower() for row in rows})==100
    root=DATA/'tests'/'validation'
    cfg=dict(names=[r[1] for r in rows],turns=16,seconds=185,source=fingerprint(),image=sp.check_output(['docker','image','inspect','--format','{{.Id}}','launchkit/worker:kvm1']).decode().strip())
    if (root/'protocol.json').exists():
        if load(root/'protocol.json')!=cfg:raise RuntimeError('Frozen release changed')
    else:
        save(root/'protocol.json',cfg);save(root/'set.json',rows)
    pending=[(i,row) for i,row in enumerate(rows,1) if not (root/f'{i:03}'/'result.json').exists()]
    def weight(p):
        i,(cat,r,ref)=p
        f=DATA/'sources'/r/ref/'source.zip'
        return f.stat().st_size if f.exists() else 10**10
    jobs=sorted(pending,key=weight)
    lock=threading.Lock()
    def worker():
        while True:
            with lock:
                if not jobs:return
                idx,row=jobs.pop(0)
            folder=DATA/'sources'/row[1]/row[2]
            j=Job(root,row,idx)
            j.run(cfg['turns'],cfg['seconds'])
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        tasks=[pool.submit(worker) for _ in range(4)]
        for t in tasks:t.result()
if __name__=='__main__':main()
