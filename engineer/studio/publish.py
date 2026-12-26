"""Validate, extract filmstrips and package automatically, without editing individual films."""
from team import *
import subprocess as sp,html,shutil,wave,sys
import imageio_ffmpeg,numpy as np
ff=imageio_ffmpeg.get_ffmpeg_exe()
def ffmpeg(*args):
 return sp.run([ff,'-v','error','-xerror','-y',*map(str,args)],check=True,stdout=sp.PIPE).stdout
def tighten(diff,shots,frames):
 cuts=[]
 budget=frames-450
 for shot in shots:
    start,end=shot['from'],shot['to']
    quiet=''.join('1' if d<.16 else '0' for d in diff[start:end-1])
    for m in re.finditer('1{36,}',quiet):
        n=min(budget,m.end()-m.start()-28)
        if n<=0:continue
        a=start+m.start()+14
        cuts.append((a,a+n))
        budget-=n
 return cuts
def retime(sec,cuts):
 frame=float(sec)*30
 return (frame-sum(max(0,min(frame,b)-a) for a,b in cuts))/30
def publish(run='finalcut',alternate=None):
 if not re.fullmatch(r'[a-zA-Z0-9_-]+',run):raise ValueError('invalid batch')
 root=DATA/'films'/run
 out=root/'screening';out.mkdir(exist_ok=True)
 rows=[]
 order=(Path(__file__).parent/'batch.txt').read_text().split()
 repos={safe(load(d/'source.json')['url'].removeprefix('https://github.com/')) for d in root.iterdir() if (d/'source.json').exists()}
 for i,repo in enumerate([r for r in order if r in repos]+sorted(repos-set(order)),1):
    d=root/repo.replace('/','--')
    if alternate:
        if not re.fullmatch(r'[a-zA-Z0-9_-]+',alternate):raise ValueError('invalid alternate')
        other=root.parent/alternate/d.name
        if (other/'master.json').exists() and load(other/'source.json')==load(d/'source.json'):
            def rank(folder):
                report=load(folder/'master.json')
                return (bool(report),not report.get('alerts'),bool(report.get('assetFrames')))
            if rank(other)>=rank(d):d=other
    src=d/'master.mp4'
    if not (d/'master.json').exists():continue
    with sqlite3.connect('file:'+ (d/'events.db').as_posix()+'?mode=ro',uri=True) as db:
        paths=set(load(d/'files.json') or [])|{json.loads(x[0])['name'] for x in db.execute("select body from events where kind='read'")}
        (d/'files.json').write_text(J(sorted(paths)),'utf8')
    report=load(d/'master.json')
    if sha(src)!=report['digest']:raise ValueError('digest '+repo)
    dest=out/(str(i).zfill(2)+'-'+repo.split('/')[-1]+'.mp4')
    from score import audio,arrange,orchestrate
    plan=load(d/'music.json')
    cue=load(d/'cue.json')
    raw=ffmpeg('-i',src,'-an','-vf','scale=96:54','-pix_fmt','gray','-f','rawvideo','-')
    grid=np.frombuffer(raw,np.uint8).reshape(-1,54,96)
    changes=np.mean(abs(np.diff(grid.astype(np.int16),axis=0)),axis=(1,2))
    cuts=tighten(changes,load(d/'timeline.json').get('shots',[]),len(grid))
    opts=['-c:v','copy']
    if cuts:
        report['seconds']=retime(report['seconds'],cuts)
        for key in ['hits','breaks']:
            plan[key]=[retime(s,cuts) for s in plan.get(key,[])]
        if cue:
            cue['starts']=[retime(s,cuts) for s in cue['starts']]
            cue['fx']=[[retime(s,cuts),kind] for s,kind in cue['fx']]
        mask='+'.join(f'between(n,{a},{b-1})' for a,b in cuts)
        opts=['-vf',f"select='not({mask})',setpts=N/(30*TB)",'-c:v','libx264','-preset','veryfast','-crf','16','-threads','4']
        usage=load(d/'used.json')
        report['assetFrames']=sum(bool(v) for j,v in enumerate(usage) if not any(a<=j<b for a,b in cuts))
    report['removedRanges']=cuts
    music=arrange(report['seconds'],plan)
    version=J(cuts)+sha(Path(__file__).with_name('score.py'))+sha(d/'music.json')+(sha(d/'cue.json') if (d/'cue.json').exists() else '')
    receipt=dest.with_suffix('.mix.json')
    old=load(receipt)
    if not dest.exists() or old.get('source')!=report['digest'] or old.get('version')!=version or old.get('digest')!=sha(dest):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            audio(Path(temp),report['seconds'],plan,cue)
            ffmpeg('-i',src,'-i',Path(temp)/'master.wav','-map','0:v:0','-map','1:a:0',*opts,'-c:a','aac','-b:a','192k','-movflags','+faststart','-shortest',dest)
        receipt.write_text(J(dict(source=report['digest'],version=version,digest=sha(dest),bpm=music['bpm'],style=music['style'],hits=music['hits'])),'utf8')
    report['digest']=sha(dest)
    report.update(parts=orchestrate(cue,report['seconds']).get('parts'),batch=d.parent.name,shots=len(load(d/'timeline.json').get('shots',[])),style=music['style'],bpm=music['bpm'])
    src=dest
    name=dest.name;D=report['seconds']
    poster=dest.with_suffix('.jpg')
    if not poster.exists() or poster.stat().st_mtime<src.stat().st_mtime:ffmpeg('-ss',D*.46,'-i',src,'-frames:v',1,'-vf','scale=768:-2','-q:v','3',poster)
    test=dest.with_suffix('.json')
    if not test.exists() or load(test).get('digest')!=report['digest'] or load(test).get('parts')!=report.get('parts'):
        vid=ffmpeg('-i',src,'-map','0:v','-vf','scale=96:54','-pix_fmt','gray','-f','rawvideo','-')
        a=np.frombuffer(vid,np.uint8).reshape(-1,54,96)
        pcm=ffmpeg('-i',src,'-map','0:a','-ac','1','-ar','16000','-f','f32le','-')
        x=np.frombuffer(pcm,np.float32)
        if abs(len(a)-D*30)>2 or abs(len(x)/16000-D)>.1 or np.std(x)<.005:raise ValueError(repo)
        diff=np.mean(abs(np.diff(a.astype(float),axis=0)),axis=(1,2))
        flat=max((len(s) for s in ''.join('0' if x<.16 else '1' for x in diff).split('1')),default=0)
        ffmpeg('-i',src,'-vf',f'fps={12/D},scale=320:180,tile=3x4','-frames:v',1,'-q:v','2',dest.with_suffix('.proof.jpg'))
        test.write_text(J(dict(**report,frames=len(a),audio_seconds=len(x)/16000,rms=float(np.std(x)),longest_low_motion=round(flat/30,2),nearly_blank=int((a.std(axis=(1,2))<3).sum()))),'utf8')
    work=load(d/'work.json') or []
    shots=load(d/'timeline.json').get('shots',[])
    records=load(d/'retakes.json')
    changed=records.get('applied',[])
    details=dict(delegations=sum(w['src']!='runtime' and w['src']!=w['dst'] and w['kind'] in ('request','revise') for w in work),
       replies=sum(w['kind']=='reply' and w['src']!=w['dst'] for w in work),applied=[k+1 for k in changed],
       captureCount=len(load(d/'materials.json').get('frames',[])))
    rows.append(dict(repo=repo,name=name,poster=poster.name,duration=round(D,1),**details,**load(test)))
    print(repo,round(D,1),rows[-1]['longest_low_motion'],rows[-1]['nearly_blank'],flush=True)
 template=Path(__file__).with_name('screen.html').read_text('utf8')
 (out/'index.html').write_text(template.replace('/*FILMS*/[]',J(rows).replace('<',r'\u003c')),'utf8')
 (out/'audit.json').write_text(J(rows),'utf8')
 if len(rows)==len(repos) and rows:
    (out/'playlist.txt').write_text('\n'.join("file '"+x['name']+"'" for x in rows),'utf8')
    ffmpeg('-f','concat','-safe','0','-i',out/'playlist.txt','-c:v','copy','-c:a','aac','-b:a','192k','-af','aresample=async=1:first_pts=0','-movflags','+faststart',out/'LaunchKit.mp4')
    ffmpeg('-i',out/'LaunchKit.mp4','-f','null','-')
if __name__=='__main__':publish(*sys.argv[1:])
