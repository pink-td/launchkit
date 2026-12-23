"""Unprompted full pipeline test. Replay checks exported hashes. There is no approve/override path."""
import sys,re,secrets,threading,hashlib,argparse,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.core import Run,Request,utc,LIB,save,load
from backend.workflows import workflow
from backend.providers import provider
from backend.cinema.direction import authorize,compile_edit
def open_run(j):
    def store(o):
        o['updated']=utc()
        save(LIB/o['id']/'job.json',o)
    return Run(j,store,threading.Event())
def verify(id):
    assert re.fullmatch('[a-f0-9]{20}',id)
    root=LIB/id
    job=load(root/'job.json')
    run=open_run(job)
    assert job['state']=='ready' and job['pipeline']==9 and not job['request']['focus']
    assert job['builder']['required'] and job['builder']['verified'] and job['screening']['passed']
    assert job['request']['builder'] and job['calls'] and not any(c['cached'] or not c['model'].startswith('deepseek') for c in job['calls'])
    assert all(any(c['role']==r for c in job['calls']) for r in ('PRODUCT','MARKETING','DIRECTOR','MOTION'))
    cut=load(root/('cut-%d.json'%job['screening']['cut']))
    built=compile_edit(job,cut,load(root/'rushes.json'))
    report=load(root/'rehearsal.json')
    built['studio'].update({k:report[k] for k in ('pace','exposure')})
    assert built==job['finalPlan']==load(root/'timeline.json')
    authorize(run,built)
    assert hashlib.sha256((root/'film.mp4').read_bytes()).hexdigest()==load(root/'run.json')['hash']
    from backend.cinema.screen import encoded_proof
    import imageio_ffmpeg
    samples=encoded_proof(root,root/'film.mp4',built,job['request']['fps'],run.config.get('FFMPEG') or imageio_ffmpeg.get_ffmpeg_exe())
    assert len(samples)==2*(len(built['shots'])-1)
    print(len(samples),'decoded frames',id,job['request']['repo'],job['builder']['count'],'takes',job['quality']['frames'],'frames',job['quality']['concerns'],built['soundtrack'],sum(s['tokens'] for s in job['calls']),'tokens',flush=True)
def trial(repo,duration,fps):
    q=Request(repo=repo,seconds=duration,refresh=True,fps=fps).model_dump()
    j=dict(id=secrets.token_hex(10),request=q,state='reading',created=utc())
    r=open_run(j)
    for role in ('PRODUCT','DIRECTOR','MARKETING','MOTION'):
        url,model,key=provider(r.config,role)
        assert url.startswith('https://api.deepseek.com/') and key and model.startswith('deepseek')
    print(j['id'],repo,flush=True)
    workflow(r)
    if j['state']!='ready':raise RuntimeError(j.get('error') or j['state'])
    save(r.path/'run.json',dict(repo=repo,created=j['created'],hash=hashlib.sha256((r.path/'film.mp4').read_bytes()).hexdigest(),approved=False))
    verify(j['id'])
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('repos',nargs='+')
    parser.add_argument('--seconds',type=int,default=30)
    parser.add_argument('--fps',type=int,default=60)
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    for r in args.repos:
        if args.verify:verify(r)
        else:trial(r,args.seconds,args.fps)