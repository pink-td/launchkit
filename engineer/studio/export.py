import shoot,asyncio,base64,io,json,tempfile,subprocess as sp,os,hashlib
from pathlib import Path
from PIL import Image,ImageStat,ImageChops,ImageFilter
from team import J,sha
import imageio_ffmpeg
shoot.EXT=shoot.EXT.split("    if x['op']=='film':")[0]+"""    if x['op']=='burst':
        results=[]
        for t in x['ts']:
            value=cdp('Runtime.evaluate',expression='snap('+str(float(t))+','+str(float(x['D']))+')',returnByValue=True)
            if 'exceptionDetails' in value:
                return dict(error=str(value['exceptionDetails'].get('exception',{}).get('description'))[:400],events=events)
            results.append(value['result']['value'])
        return dict(frames=results)
"""
sema=asyncio.Semaphore(2)
def render(f,D,unit,js,preview):
    import time
    for attempt in range(3):
        try:return single(f,D,unit,js,preview)
        except RuntimeError as exc:
            if attempt==2 or not str(exc).startswith(('KVM','guest connection lost')):raise
            time.sleep(3*(attempt+1))
def single(f,D,unit,js,preview):
 html=f/'master.html'
 script=(Path(__file__).parent/'paint.js').read_text('utf8')
 html.write_text('<!doctype html><meta charset=utf-8><body><script>'+script+'\n'+unit+'\n'+js+'\n</script></body>','utf8')
 with tempfile.TemporaryDirectory() as tmp,shoot.vm(tmp) as v:
    v.upload(html,'/tmp/shot.html');v.shell('chmod 644 /tmp/shot.html')
    v.rpc('mount')
    def frames(ts):
        for i in range(0,len(ts),4):
            r=v.rpc('burst',ts=ts[i:i+4],D=D)
            if 'frames' not in r:raise ValueError(str(r)[:720])
            for raw in r['frames']:yield base64.b64decode(raw)
    if preview:
        im=Image.new('RGB',(960,405));stats=[];prev=None
        for i,raw in enumerate(frames([D*k/24 for k in range(24)])):
            a=Image.open(io.BytesIO(raw)).resize((240,135))
            if i%2:im.paste(a,((i//2%4)*240,i//8*135))
            b=ImageChops.difference(a,a.filter(ImageFilter.GaussianBlur(2))).convert('L')
            stats.append([round(ImageStat.Stat(b).mean[0],2),round(ImageStat.Stat(ImageChops.difference(prev,a).convert('L')).mean[0],2) if prev else 0])
            prev=a
        im.save(f/'master.jpg',quality=95)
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
