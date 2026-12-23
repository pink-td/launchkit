"""Run the same public repository pipeline as the desktop app, with auditable inputs."""
import sys,hashlib,secrets,threading,argparse,traceback
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.core import ROOT,LIB,Run,Request,load,save,digest,utc
from backend.providers import provider
from backend.workflows import workflow,render
from backend.motion.production import compile_edit

def engine():
    return digest({path.relative_to(ROOT).as_posix():hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in sorted((ROOT/'backend').rglob('*')) if path.suffix in ('.py','.frag','.glsl','.json','.ps1')})

def verify(jobid):
    if not jobid.isalnum():raise ValueError('invalid id')
    folder=LIB/jobid
    j=load(folder/'job.json')
    meta=load(folder/'run.json')
    answers=[load(f) for f in sorted(folder.glob('answer-*.json'))]
    director=next(a['answer'] for a in answers if a['role']=='DIRECTOR')
    from backend.motion.production import choose_score
    candidates=[a['answer'] for a in answers if a['role']=='MOTION' and 'shots' in a['answer']]
    which,_,_=choose_score(j,director,candidates,load(folder/'brief.json')['evidence'])
    motion=candidates[which]
    if (folder/'editorial-state.json').exists() and load(folder/'editorial-state.json')['accepted']:
        from backend.motion.conductor import apply_edits
        review=next(a['answer'] for a in reversed(answers) if a['role']=='DIRECTOR')
        motion=apply_edits(motion,review)
    p=compile_edit(j,director,motion)
    from backend.motion.artwork import attach,collect
    attach(p,collect(a['answer'] for a in answers if a['role']=='ART'))
    report=load(folder/'rehearsal.json')
    p['studio'].update({k:report[k] for k in ('pace','exposure')})
    checks=dict(engine=engine()==meta['engine'],rawModels=bool(answers) and all(a['model'].startswith('deepseek') for a in answers),
                noFocus=not j['request']['focus'],request=j['request']==meta['request'],timeline=p==j['finalPlan']==load(folder/'timeline.json'),
                video=hashlib.sha256((folder/'film.mp4').read_bytes()).hexdigest()==meta['filmHash'])
    if not meta.get('parent'):
        checks.update(fresh=bool(j['calls']) and all(c.get('cached') is False for c in j['calls']) and
            all(any(c['role']==role for c in j['calls']) for role in ('PRODUCT','MARKETING','DIRECTOR','MOTION')),
            noOverrides=not j.get('originCalls') and not meta.get('offline') and not j.get('parent'))
    print(jobid,checks,flush=True)
    if not all(checks.values()):raise RuntimeError('Replay audit failed')

def trial(repo,seconds,snapshot=False):
    q=Request(repo=repo,seconds=seconds,fps=60,refresh=True).model_dump()
    j=dict(id=secrets.token_hex(10),request=q,state='reading',created=utc(),generation=4)
    folder=LIB/j['id']
    def store(job):save(folder/'job.json',job)
    r=Run(j,store,threading.Event())
    for role in ('PRODUCT','MARKETING','DIRECTOR','MOTION'):
        base,model,key=provider(r.config,role)
        if urlsplit(base).hostname!='api.deepseek.com' or not base.startswith('https://') or not model.startswith('deepseek') or not key:
            raise ValueError('Expected configured DeepSeek provider for '+role)
    meta=dict(request=q,engine=engine(),start=utc())
    save(folder/'run.json',meta);print(repo,j['id'],meta['engine'][:12],flush=True)
    if snapshot:
        from backend.understanding.repository import Index
        from backend.core import cached,CACHE
        from backend.workflows import research
        ref=cached('latest:'+repo)
        idx=Index(repo,ref,CACHE/repo/ref/'repo.zip')
        if research(r,idx):
            j['_initial']=True
            render(r)
        store(j)
    else:workflow(r)
    print(j['state'],sum(c['tokens'] for c in j.get('calls',[])),j.get('error',''),flush=True)
    if j['state']=='ready':
        meta.update(filmHash=hashlib.sha256((folder/'film.mp4').read_bytes()).hexdigest(),end=utc())
        save(folder/'run.json',meta)
        verify(j['id'])
def replay(original,finish=False):
    """Replay in a new job. Only --finish explicitly enables a paid editorial pass."""
    import shutil
    if not original.isalnum():raise ValueError('invalid job ID')
    src=LIB/original
    j=load(src/'job.json')
    j.update(id=secrets.token_hex(10),parent=original,state='review',created=utc(),percent=0,log=[],error='')
    dst=LIB/j['id']
    for field in ('quality','plan','finalPlan','rendered','poster'):j.pop(field,None)
    def store(job):save(dst/'job.json',job)
    run=Run(j,store,threading.Event())
    for file in src.iterdir():
        if file.suffix in ('.json','.img','.clip') and file.name not in ('job.json','run.json','motion.json','quality.json','timeline.json','rehearsal.json'):
            shutil.copyfile(file,dst/file.name)
    ans=[load(p) for p in sorted(dst.glob('answer-*.json'))]
    from backend.motion.production import choose_score
    candidates=[a['answer'] for a in ans if a['role']=='MOTION' and 'shots' in a['answer']]
    which,_,_=choose_score(j,j['creative'],candidates,load(dst/'brief.json')['evidence'])
    score=candidates[which]
    j['originCalls']=j.get('calls',[]);j['calls']=[]
    if finish:
        from backend.motion.conductor import review
        from backend.providers import Agents
        base,model,key=provider(run.config,'DIRECTOR')
        if urlsplit(base).hostname!='api.deepseek.com' or not base.startswith('https://') or not model.startswith('deepseek') or not key:
            raise ValueError('Expected configured DeepSeek provider')
        j['calls']=j['originCalls'][:]
        j['plan']=review(run,Agents(run),j['creative'],score)
        print('editorial',j['calls'][-1]['tokens'],flush=True)
    elif (dst/'editorial.json').exists():
        from backend.motion.conductor import apply_edits
        edited=apply_edits(score,load(dst/'editorial.json'))
        try:new=compile_edit(j,j['creative'],edited);ok=True
        except (ValueError,KeyError,TypeError):new=compile_edit(j,j['creative'],score);ok=False
        save(dst/'editorial-state.json',dict(accepted=ok))
        j['plan']=new
    else:j['plan']=compile_edit(j,j['creative'],score)
    from backend.motion.artwork import attach,collect
    attach(j['plan'],collect(a['answer'] for a in ans if a['role']=='ART'))
    store(j)
    meta=dict(request=j['request'],engine=engine(),start=utc(),offline=not finish,parent=original)
    save(dst/'run.json',meta)
    print(original,j['id'],meta['engine'][:12],flush=True)
    render(run)
    meta.update(filmHash=hashlib.sha256((dst/'film.mp4').read_bytes()).hexdigest(),end=utc())
    save(dst/'run.json',meta)
    verify(j['id'])

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('items',nargs='+')
    a.add_argument('--seconds',default=30,type=int)
    a.add_argument('--finish',action='store_true')
    a.add_argument('--snapshot',action='store_true')
    a.add_argument('--replay',action='store_true')
    a.add_argument('--verify',action='store_true')
    args=a.parse_args()
    for item in args.items:
        if args.verify:verify(item)
        elif args.replay or args.finish:replay(item,args.finish)
        else:trial(item,args.seconds,args.snapshot)
