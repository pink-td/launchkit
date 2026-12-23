"""One bounded workflow for UI and CLI, with atomic artifact replacement."""
import sys,os,threading,subprocess,tempfile,copy,time,shutil
from backend.core import *
from backend.providers import Agents,roles
from backend.understanding.repository import acquire
from backend.understanding.agents import investigate,plan_market,contract
from backend.understanding.verify import verify
from backend.acquisition.capture import capture
from backend.direction.plan import direct,compile_plan
from backend.direction.polish import finish
from backend.direction.conform import conform
from backend.evaluation.inspect import review
GPU=threading.Lock()
def research(run,index=None):
    j=run.j;q=run.q;agents=Agents(run)
    from backend.cinema.builder import begin
    begin(run)
    run.log('获取 GitHub 提交与只读索引','reading',4)
    idx=index or acquire(run)
    try:
        who=roles(run.config)
        j.update(roles=[x['name']+' · '+x['model'] for x in who],generation=4)
        run.log(idx.repo+' · '+idx.ref[:9]+' · '+str(len(idx.paths))+' 个索引文件','thinking',11)
        if not all(r['ready'] for r in who):raise ValueError('需要配置研究、营销、导演和动效角色后进行实拍')
        study=investigate(run,agents,idx)
        save(run.path/'research.json',study)
        run.log('营销策划 · 比较价值和受众','thinking',24)
        m=plan_market(run,agents,idx,study)
        contract(run,study,m,idx)
        from backend.cinema.builder import process
        takes=process(run,idx,agents)
        run.log('实际素材已就绪，设计视听方案','directing',38)
        from backend.cinema.direction import direct as direct_film
        direct_film(run,agents,takes)
        return True
    finally:idx.close()
def execute(run,tmp,proof):
    run.check()
    env={k:v for k,v in os.environ.items() if not any(w in k.upper() for w in ['API_KEY','TOKEN','SECRET','PASSWORD'])}
    env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    for k in ('FFMPEG','ZOD_FONTS'):
        if run.config.get(k):env[k]=run.config[k]
    cmd=[run.config.get('PYTHON') or sys.executable,'-u',str(ROOT/'backend/editing/movie.py'),str(tmp)]
    if proof:cmd.append('--proof')
    proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    tail=[]
    try:
        for msg in proc.stdout:
            run.check()
            if msg.startswith('FRAME '):
                run.j['percent']=48+int(msg.split()[1])*46//100
                run.store(run.j)
            else:tail=(tail+[msg.strip()])[-7:]
        if proc.wait()!=0:raise ValueError('本地渲染失败 '+' '.join(tail)[-340:])
    finally:
        if proc.poll() is None:proc.terminate();proc.wait()
def render(run,preview=None):
    j=run.j;plan=preview or j['plan'];q=j['request']
    if not preview:run.log('等待 GPU','waiting',43)
    with GPU,tempfile.TemporaryDirectory(dir=run.path,prefix='.render-') as fold:
        tmp=Path(fold)
        run.check()
        if plan.get('edition')==9:
            from backend.cinema.direction import authorize
            authorize(run,plan)
            for name in set(s['file'] for s in plan['studio']['scenes'] if s.get('file')):
                try:os.link(run.path/name,tmp/name)
                except OSError:shutil.copyfile(run.path/name,tmp/name)
        for a in j['repo']['media']:
            if not re.fullmatch(r'asset(?:[0-9]|1[0-2])\.img',a['name']):raise ValueError('素材编号错误')
            shutil.copyfile(run.path/a['name'],tmp/a['name'])
            if a.get('footage'):
                clip=Path(a['name']).stem+'.clip'
                shutil.copyfile(run.path/clip,tmp/clip)
        save(tmp/'job.json',dict(request=q,repo=j['repo'],plan=plan,brief={'promise':j.get('brief',{}).get('promise','')}))
        execute(run,tmp,True)
        if preview:return (tmp/'proof.jpg').read_bytes()
        if (tmp/'rehearsal.json').exists():
            report=load(tmp/'rehearsal.json')
            plan['studio'].update({k:report[k] for k in ('pace','exposure')})
            save(tmp/'job.json',dict(request=q,repo=j['repo'],plan=plan,brief={'promise':j.get('brief',{}).get('promise','')}))
            save(run.path/'timeline.json',plan)
            save(run.path/'motion.json',plan['studio'])
            save(run.path/'rehearsal.json',report)
            run.log('已抽检 '+str(len(report['metrics'])*6)+' 帧，按画面变化与对比度调整 '+str(sum(bool(m['changes']) for m in report['metrics']))+' 镜')
        if plan.get('edition')==9:
            from backend.cinema.screen import screen
            plan=screen(run,tmp,execute)
        if j.get('_initial') and plan.get('edition')==8:
            from backend.motion.screening import inspect_cut
            critique=inspect_cut(run,tmp,0)
            if critique['recut'] or plan.get('issues'):
                from backend.motion.film import plan as redo
                prior=copy.deepcopy(plan)
                old_intent=j['creative']
                shutil.copyfile(tmp/'proof.jpg',run.path/'before-recut.jpg')
                try:
                    revised=redo(run,Agents(run),dict(observation=critique['notes'],problems=plan['issues']))
                    save(tmp/'job.json',dict(request=q,repo=j['repo'],plan=revised,brief={'promise':j['brief']['promise']}))
                    for sample in tmp.glob("sample-*.png"):sample.unlink()
                    execute(run,tmp,True)
                    report2=load(tmp/'rehearsal.json')
                    revised['studio'].update({k:report2[k] for k in ('pace','exposure')})
                    again=inspect_cut(run,tmp,1)
                    if (len(revised['issues']),again['recut'],-again['score'])>(len(prior['issues']),critique['recut'],-critique['score']):
                        raise ValueError('第二次审片未改善')
                    plan=revised;critique=again
                    save(run.path/'rehearsal.json',report2)
                except Cancelled:raise
                except Exception as e:
                    run.log('保留初剪 · '+str(e)[:135])
                    plan=prior;j.update(plan=plan,creative=old_intent)
                    shutil.copyfile(run.path/'before-recut.jpg',tmp/'proof.jpg')
            j['screening']=critique
            save(tmp/'job.json',dict(request=q,repo=j['repo'],plan=plan,brief={'promise':j['brief']['promise']}))
            save(run.path/'timeline.json',plan)
            save(run.path/'motion.json',plan['studio'])
        (tmp/'proof.jpg').replace(run.path/'proof.jpg')
        pending=j.get('brief',{}).get('checks') if plan.get('motion') else plan.get('issues')
        if plan.get('edition')==8:
            pending=pending or plan['issues'] or j.get('screening',{}).get('recut')
        if plan.get('edition')==9:pending=False
        if (q['review'] or pending) and j.pop('_initial',False):
            run.log('关键帧可预览，等待确认。','review',45);return
        j.pop('_initial',None)
        run.log('GPU 合成及声画同步','rendering',48)
        execute(run,tmp,False)
        run.log('解码复查画面与声音','rendering',96)
        qa=review(tmp/'part.mp4',q,plan,run.config)
        run.check()
        if plan.get('edition')==9:
            from backend.cinema.screen import encoded_proof
            import imageio_ffmpeg
            qa['sourceFrames']=encoded_proof(run.path,tmp/'part.mp4',plan,q['fps'],run.config.get('FFMPEG') or imageio_ffmpeg.get_ffmpeg_exe())
            if qa['concerns']:raise ValueError('导出检查未通过。'+'；'.join(qa['concerns']))
            run.check()
        (tmp/'part.mp4').replace(run.path/'film.mp4')
        (tmp/'poster.jpg').replace(run.path/'poster.jpg')
        j.update(quality=qa,percent=100,error='',finalPlan=copy.deepcopy(plan),rendered=utc(),poster=True)
        save(run.path/'quality.json',qa)
        run.log('已导出。'+('请查看审片提示。' if qa['concerns'] else '已检查编码、空帧和声音。'),'ready',100)
def workflow(run,only=False):
    j=run.j
    try:
        if not only:
            if not research(run):return
            j['_initial']=True
        render(run)
    except Cancelled:
        j.update(state='cancelled',percent=0,error='任务已取消。')
    except Exception as e:
        j.update(state='failed' if j.get('pipeline')==9 else ('review' if j.get('plan') else 'failed'),error=str(e)[:520],percent=0)
    finally:
        j.pop('_initial',None)
        run.store(j)
