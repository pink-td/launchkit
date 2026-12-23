"""Local OCR. Only sanitized compact headings leave the machine with the director prompt."""
import sys,re,subprocess,json,os,tempfile
from pathlib import Path
from PIL import Image
from backend.understanding.repository import SECRET
def areas(rows,w,h):
    found=[];unique=set()
    for row in rows:
        t=re.sub(r'(?<=[一-鿿])\s+(?=[一-鿿])','',row['s']).strip()
        if not 2<=len(t)<=23 or re.search(r'\d{4}|@|https?://|[\\<>]',t) or SECRET.search(t):continue
        if len(re.findall('[一-鿿a-zA-Z]',t))<2:continue
        l,r,y,dh=row['x']/w,row['r']/w,row['y']/h,row['h']/h
        if not (0<=l<r<=1 and 0<=y<=1-dh and dh>0) or r-l>.4 or t in unique:continue
        unique.add(t)
        found.append((dh-0.1*(r<.17)+.002*(y<.5),dict(text=t,x=round((l+r)/2,4),y=round(y+dh/2,4),w=round(r-l,4),h=round(dh,4))))
    return [dict(label='r'+str(i),**reg) for i,(_,reg) in enumerate(sorted(found,key=lambda z:-z[0])[:10])]
def detail(im):
    # Locate dense detail without guessing a control or action.
    import numpy as np
    a=np.asarray(im.convert('L').resize((256,144)),dtype='f')
    y,x=np.gradient(a)
    mass=np.maximum(0,np.minimum(64,np.hypot(x,y))-7)
    if mass.sum()<50:return [.5,.5,.72]
    def bounds(profile):
        p=profile.cumsum()/profile.sum()
        return [float(np.searchsorted(p,q))/len(profile) for q in (.085,.915)]
    l,r=bounds(mass.sum(axis=0));top,bot=bounds(mass.sum(axis=1))
    return [round((l+r)/2,4),round((top+bot)/2,4),round(max(.26,min(.8,max(r-l,bot-top)*1.19)),4)]

def locate(root,assets,run):
    if sys.platform!='win32' or not assets:return
    try:
        with tempfile.TemporaryDirectory(dir=root) as work:
            paths=[];names={}
            for a in assets:
                path=Path(work)/(a['name']+'.png')
                with Image.open(root/a['name']) as im:
                    a['detail']=detail(im)
                    f=min(2,2550/max(im.size))
                    sz=tuple(round(d*f) for d in im.size)
                    im.resize(sz,Image.Resampling.BICUBIC).save(path,compress_level=1)
                paths.append(str(path.resolve()))
                names[path.name]=(a,sz)
            host=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
            result=subprocess.run([str(host),'-NoProfile','-NonInteractive','-File',str(Path(__file__).with_suffix('.ps1')),*paths],
                capture_output=True,timeout=70,creationflags=subprocess.CREATE_NO_WINDOW)
            for line in result.stdout.decode('utf-8-sig').splitlines():
                row=json.loads(line);a,sz=names[row['file']]
                a['regions']=areas(row['rows'],*sz)
            count=sum(len(a['regions']) for a in assets)
            run.log(f'本地 OCR · {count} 处可选焦点' if count else '系统 OCR 不可用，仅展示整张素材')
    except (OSError,ValueError,KeyError,subprocess.TimeoutExpired):
        run.log('本地 OCR 读取失败，仅展示整张素材')
def inventory(media):
    return [dict(name=a['name'],kind=a['kind'],caption=a.get('caption',''),path=a.get('path','')[-80:],
        liveSeconds=a.get('footage',{}).get('duration',0),heightOverWidth=round(a.get('height',1)/max(1,a.get('width',1)),2),targets={r['label']:r.get('text',r['label']) for r in a['regions']}) for a in media]
