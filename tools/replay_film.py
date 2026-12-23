"""Rebuild a previously approved automatic trial on a new renderer, preserving the original."""
from film_trial import *
from backend.workflows import render
import shutil

def replay(identifier):
    if not re.fullmatch('[a-f0-9]{20}',identifier):raise ValueError('Invalid job')
    old=LIB/identifier
    j=load(old/'job.json')
    assert j['state']=='ready' and j['pipeline']==9 and not j['request']['focus']
    assert j['screening']['passed'] and j['builder']['verified']
    r=open_run(j)
    for role in ('PRODUCT','DIRECTOR','MARKETING','MOTION'):
        url,model,key=provider(r.config,role)
        assert url.startswith('https://api.deepseek.com/') and key and model.startswith('deepseek')
    authorize(r,j['finalPlan'])
    j.update(parent=identifier,id=secrets.token_hex(10),state='waiting',percent=41,created=utc(),error='',_initial=True)
    for k in ('finalPlan','poster','rendered','quality','screening'):j.pop(k,None)
    r=open_run(j)
    print('Replay',j['id'],identifier,flush=True)
    for f in old.iterdir():
        if not f.is_file() or f.suffix not in ('.clip','.img','.json','.jpg') or f.name.startswith(('screen-','cut-1','job.','controls-','rehearsal','quality','proof','poster','before-recut','run.','projections')):continue
        shutil.copy2(f,r.path/f.name)
    p=load(r.path/'cut-0.json')
    j.update(creative=p['intent'],plan=compile_edit(j,p,load(r.path/'rushes.json')))
    r.log('原始 DeepSeek 选镜 · 使用当前渲染器重新审片')
    try:render(r)
    except Exception as ex:
        j.update(error=str(ex)[:400],state='failed')
        raise
    finally:
        j.pop('_initial',None);r.store(j)
    if j['state']!='ready':return
    save(r.path/'run.json',dict(repo=r.q['repo'],created=j['created'],hash=hashlib.sha256((r.path/'film.mp4').read_bytes()).hexdigest(),approved=False,replayed=identifier))
    verify(j['id'])
if __name__=='__main__':
    for i in sys.argv[1:]:replay(i)
