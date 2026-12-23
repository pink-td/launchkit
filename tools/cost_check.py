import sys,time,json,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.acquisition.demo import capture
from backend.core import Run,Request
from backend.understanding.repository import Index
from backend.providers import Agents
for source in sys.argv[1:]:
    idx=Index("public/"+source,"local",Path("checks")/(source+'.zip'))
    j=dict(id='cost'+source,request=Request(repo=idx.repo,refresh=True).model_dump())
    r=Run(j,lambda j:None,threading.Event())
    agent=Agents(r)
    def choose(rows):
        d=agent.ask('MOTION','在离线网页使用普通示例完成一次完整功能演示。仅操作现有编号，禁止网络、隐私数据。JSON {"steps":[{"i":1,"op":"click 或 fill 或 enter","value":"仅fill的值"}]}最多6步。',rows,'实测操作',450)
        return d['steps']
    t=time.monotonic()
    frames,info=capture(idx,'index.html',choose)
    dt=time.monotonic()-t
    print(source,info['startup'],info['capture'],len(frames),'with model',round(dt,2),j['calls'][-1]['tokens'],flush=True)
    (Path('checks')/(source+'-actual.jpg')).write_bytes(frames[0])
    (Path('checks')/(source+'-result.jpg')).write_bytes(frames[-1])
    text={k:idx.get(k).decode('utf8','ignore')[:4800] for k in idx.files if k in ('index.html','style.css','styles.css','script.js')}
    t=time.monotonic()
    art=agent.ask('ART','只依据源码重建初始界面，1440x900，返回JSON {"background":"六位HEX","elements":[[左,上,宽,高,"填充六位HEX","文字","字色六位HEX",字号]]}，每个控件一项，尽可能准确还原原型布局和文字。',text,'复绘成本测试',4200)
    from PIL import Image,ImageFont,ImageDraw,ImageColor
    import numpy as np
    def c(v):return ImageColor.getrgb('#'+str(v).strip('#')[:6])
    im=Image.new('RGB',(1440,900),c(art['background']));d=ImageDraw.Draw(im)
    for x,y,w,h,bg,txt,ink,sz in art['elements']:
        try:
            d.rectangle((x,y,x+w,y+h),fill=c(bg));d.text((x+w/2,y+h/2),str(txt),fill=c(ink),anchor='mm',font=ImageFont.truetype('arial.ttf',max(8,min(94,int(sz)))))
        except Exception:continue
    im.save('checks/'+source+'-idea.jpg')
    print('redraw',round(time.monotonic()-t,2),j['calls'][-1]['tokens'],'rgb error',round(float(np.abs(np.asarray(im,dtype=float)-np.asarray(Image.open('checks/'+source+'-actual.jpg'))).mean()),2),flush=True)
    idx.close()