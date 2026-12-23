"""Use real supplied recordings when an isolated application cannot be brought up."""
from pathlib import Path
import zipfile,hashlib,io
from PIL import Image
from backend.acquisition.producer import vision
from backend.motion.screening import visible_text
from .camera import thumb,delta
from .environment import update

def from_recording(run,a,offset,agent,wish):
    f=run.path/(Path(a['name']).stem+'.clip')
    result=[]
    with zipfile.ZipFile(f) as z:
        n=len(z.namelist());step=max(3,n//min(18,max(4,run.q['seconds']//2)))
        marks=list(range(0,n-step,step))+[n-1]
        if n<7:return []
        files=[]
        for i in marks:
            p=run.path/('contact-%03d.png'%i)
            with Image.open(io.BytesIO(z.read(str(i)+'.jpg'))) as img:
                img.thumbnail((1040,650));img.save(p)
            files.append(p)
        readings=visible_text(files)
        seen=vision(run,files,'按顺序描述每个画面里实际可见的操作，不要猜测。只返回 {"frames":["可见现象"]}')
        if not seen and not any(readings):return []
        ans=agent.ask('MARKETING','识别实录中有证据的产品操作。按前后画面判断。给出代表操作完成的帧号，从1开始。只有画面中的说明文字或安装不算演示，未看到不猜。只返回 JSON {"results":[{"end":1,"action":"可见操作"}]}',dict(request=wish,frames=readings,vision=seen),'制片 · 核验候补录屏实际操作',1250)
        chosen={str(r['end']):str(r.get('action',''))[:70] for r in ans.get('results',[]) if isinstance(r,dict) and r.get('end')}
        for i,(s,e) in enumerate(zip(marks,marks[1:]),1):
            if str(i) not in chosen:continue
            buf=[z.read(str(n)+'.jpg') for n in range(s,e+1)]
            changed,roi=delta(thumb(buf[0]),thumb(buf[-1]))
            if changed<120:continue
            j=offset+len(result)
            dest=run.path/('take%02d.clip'%j)
            with zipfile.ZipFile(dest,'w') as out:
                for k,t in enumerate(buf):out.writestr(str(k)+'.jpg',t)
            result.append(dict(id=j,op='footage',kind='video',purpose=chosen[str(i)],file=dest.name,control=roi,point=roi[:2],effect=roi,
                  after=readings[i] if len(readings)>i else '',before=readings[i-1] if len(readings)>=i else '',label='',value='',pixels=changed,
                  times=[k/(len(buf)-1) for k in range(len(buf))],hash=hashlib.sha256(dest.read_bytes()).hexdigest()))
        return result