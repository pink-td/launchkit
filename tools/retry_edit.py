"""Retry only postproduction from a verified, failed library job. No bypass, no shot overrides."""
from film_trial import *
from backend.providers import Agents
from backend.cinema.direction import direct
from backend.workflows import render
def retry(identifier):
    if not re.fullmatch('[a-f0-9]{20}',identifier):raise ValueError('Invalid job')
    folder=LIB/identifier
    j=load(folder/'job.json')
    if j.get('pipeline')!=9 or j['state']!='failed' or (folder/'film.mp4').exists() or not j.get('builder',{}).get('verified'):
        raise ValueError('Only a failed, verified shoot without an existing export can be retried')
    r=open_run(j)
    for role in ('PRODUCT','DIRECTOR','MARKETING','MOTION'):
        url,model,key=provider(r.config,role)
        assert url.startswith('https://api.deepseek.com/') and key and model.startswith('deepseek')
    old_error=j.get('error')
    j.update(_initial=True,error='',state='directing')
    try:
        r.log('从实拍重新规划 · 不更改原始拍摄记录','directing',38)
        direct(r,Agents(r),load(r.path/'rushes.json'))
        render(r)
    except Exception as ex:
        j.update(error=str(ex)[:400],state='failed')
        raise
    finally:
        j.pop('_initial',None)
        r.store(j)
    if j['state']!='ready':return
    save(r.path/'run.json',dict(repo=r.q['repo'],created=j['created'],hash=hashlib.sha256((r.path/'film.mp4').read_bytes()).hexdigest(),approved=False,retried=True,priorFailure=old_error))
    verify(identifier)
if __name__=='__main__':
    for k in sys.argv[1:]:retry(k)
