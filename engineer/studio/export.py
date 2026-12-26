import shoot,asyncio,base64,io,json,tempfile,subprocess as sp,os,hashlib
from pathlib import Path
from PIL import Image,ImageStat,ImageChops,ImageFilter
from team import J,sha
import imageio_ffmpeg
shoot.EXT=shoot.EXT.split("    if x['op']=='film':")[0]+"""    if x['op']=='burst':
        results=[];uses=[];labels=[]
        for t in x['ts']:
            value=cdp('Runtime.evaluate',expression='snap('+str(float(t))+','+str(float(x['D']))+')',returnByValue=True)
            if 'exceptionDetails' in value:
                return dict(error=str(value['exceptionDetails'].get('exception',{}).get('description'))[:400],events=events)
            results.append(value['result']['value'])
            uses.append(js('window.assetUse||0'))
            if x.get('preview'):labels.append(js('JSON.stringify(window.labels||[])'))
        return dict(frames=results,uses=uses,labels=labels)
"""
sema=asyncio.Semaphore(2)
def render(f,D,unit,js,preview):
    import time
    for attempt in range(3):
        try:return single(f,D,unit,js,preview)
        except (ValueError,RuntimeError) as exc:
            if attempt==2 or not ('WebSocketTimeoutException' in str(exc) or str(exc).startswith(('KVM','guest connection lost'))):raise
            time.sleep(3*(attempt+1))
def single(f,D,unit,js,preview):
 import re
 from team import load
 stills=[]
 for name in load(f/'materials.json').get('frames',[]):
    if not re.fullmatch('frame-[0-9]+[.]jpg',name):raise ValueError('invalid asset path')
    stills.append(base64.b64encode((f/'capture'/'001'/name).read_bytes()).decode('ascii'))
 if stills:
    unit='const stills='+json.dumps(stills)+'.map(s=>{let a=new Image();a.src="data:image/jpeg;base64,"+s;return a});\n'+unit
 else:unit='const stills=[];\n'+unit
 html=f/'master.html'
 script=(Path(__file__).parent/'paint.js').read_text('utf8')
 import shutil
 if shutil.which('node'):
    for name,part in [('layers.js',unit.split('\n',1)[1]),('animation.js',js)]:
        check=sp.run(['node','--check','-'],input=part.encode(),capture_output=True,timeout=8)
        if check.returncode:raise ValueError(name+' '+check.stderr.decode(errors='replace')[:500])
 body=re.sub('</script',lambda m:'<\\/'+m[0][2:],script+'\n'+unit+'\n'+js,flags=re.I)
 body='window.traceLabels='+json.dumps(bool(preview))+';\n'+body
 html.write_text('<!doctype html><meta charset=utf-8><body><script>'+body+'\n</script></body>','utf8')
 with tempfile.TemporaryDirectory() as tmp,shoot.vm(tmp) as v:
    v.upload(html,'/tmp/shot.html');v.shell('chmod 644 /tmp/shot.html')
    v.rpc('mount')
    uses=[];labels=[]
    def frames(ts):
        for i in range(0,len(ts),4):
            r=v.rpc('burst',ts=ts[i:i+4],D=D,preview=preview)
            if 'frames' not in r:raise ValueError(str(r)[:720])
            labels.extend(json.loads(v) for v in r.get('labels',[]))
            uses.extend(r['uses'])
            for raw in r['frames']:yield base64.b64decode(raw)
    if preview:
        plan=load(f/'timeline.json')
        cuts=[s['from']/30 for s in plan.get('shots',[])]
        times=sorted(set([round(D*k/32,3) for k in range(32)]+[s[key]/30-offset for s in plan.get('shots',[]) for key,offset in [('from',0),('to',1/30)]]+[round(D-.05,3)]))
        im=Image.new('RGB',(960,135*((len(times)+3)//4)));stats=[];prev=None
        for i,raw in enumerate(frames(times)):
            a=Image.open(io.BytesIO(raw)).resize((240,135))
            im.paste(a,((i%4)*240,i//4*135))
            b=ImageChops.difference(a,a.filter(ImageFilter.GaussianBlur(2))).convert('L')
            stats.append([round(ImageStat.Stat(b).mean[0],2),round(ImageStat.Stat(ImageChops.difference(prev,a).convert('L')).mean[0],2) if prev else 0,times[i]])
            prev=a
        im.save(f/'master.jpg',quality=95)
        (f/'used.json').write_text(json.dumps(uses),'utf8')
        (f/'labels.json').write_text(J(labels),'utf8')
        return stats
    from score import audio
    plan=json.loads((f/'music.json').read_text('utf8'))
    audio(f,D,plan)
    fps=30
    p=sp.Popen([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-y','-f','image2pipe','-framerate',str(fps),'-vcodec','mjpeg','-i','-','-i',str(f/'master.wav'),'-c:v','libx264','-threads','3','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart','-shortest',str(f/'master.mp4')],stdin=sp.PIPE)
    try:
        for raw in frames([i/fps for i in range(round(D*fps))]):p.stdin.write(raw)
    finally:p.stdin.close();rc=p.wait()
    if rc:raise ValueError('encode failed')
    (f/'used.json').write_text(json.dumps(uses),'utf8')
async def produce(t,plan,D,unit,js):
 f=t.path
 t.store('music.json',J(plan))
 for i in range(3):
    try:
        async with sema:stats=await asyncio.to_thread(render,f,D,unit,js,True)
        if sum(s[0]<.22 for s in stats)>5 or sum(s[1]<.18 for s in stats)>10:raise ValueError('too many empty/static frames '+str(stats))
        t.store('probe.json',J(stats));break
    except ValueError as err:
        t.emit('renderer','motion','error',str(err))
        if i==2:raise
        name='product' if 'at product' in str(err) else 'draw'
        dest='product.js' if name=='product' else 'master.js'
        from campaign_film import api
        val=await t.ask('builder' if name=='product' else 'motion','修复运行错误，只返回完整函数 '+name+' 不要重复另一函数。'+api+str(err)+unit+js,'review',turns=1,code=True)
        fixed=t.artifact(dest,val)
        if name=='product':unit=fixed
        else:js=fixed
 print(f.name,'proof',flush=True)
 if os.getenv('PROOF'):return
 async with sema:await asyncio.to_thread(render,f,D,unit,js,False)
 t.store('master.json',J(dict(seconds=D,digest=sha(f/'master.mp4'))))
 print(f.name,'complete',flush=True)
