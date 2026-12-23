"""Deterministic compositor. Render only structured data from the local job file."""
from pathlib import Path
import sys,os,subprocess,json,re,shutil
folder=Path(sys.argv[1]).resolve()
job=json.loads((folder/'job.json').read_text('utf-8-sig'))
plan=job['plan'];q=job['request'];repo=job['repo'];shots=plan['shots']
D=q['seconds'];fps=q['fps']
proof='--proof' in sys.argv
if q['music'] and not proof:
 subprocess.run([sys.executable,str(Path(__file__).with_name('tracks.py' if plan['soundtrack'] in ('flare','drive','velvet','pulse','orbit','prism','keys') else 'score.py')),str(folder)],check=True)
from stage import *
import imageio_ffmpeg
Image.MAX_IMAGE_PIXELS=21000000
def clean(s):
 return re.sub(r'[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\u200b-\u200f]','',s).strip() or '·'
@functools.lru_cache(900)
def fit(s,n,w,f):
 tx,size=word(s,f,False)
 return min(n,w*size/tx.width)
def line(s,x,y,n,w,col=I,a=1,mode=1,f='',rot=0,tilt=0,pitch=0,phase=0):
 if a<.002:return
 s=clean(s)
 f=f or ('e' if s.isascii() else 'n')
 if not s.isascii() and f in ('b','e','l','m'):f='n'
 if len(s)>105:s=s[:104]+'…'
 if mode==3 and len(s)>19:mode=2
 n=fit(s,n,w,f)
 text(s,x,y,n,col,a,mode,rot,tilt,pitch,phase,f)
def chunks(s):
 if len(s)<43 and sum(1 if ord(k)<128 else 2 for k in s)<49:return [s]
 L=len(s)//2
 k=min((i+1 for i,ch in enumerate(s) if ch in ' ,，。·、' and abs(i-L)<L*.44),key=lambda j:abs(j-L),default=L)
 return [s[:k].strip(),s[k:].strip()]
def lines(s,y,n,w,col,a,x=960):
 if not s:return
 parts=chunks(s)
 for j,v in enumerate(parts):line(v,x,y+(j-(len(parts)-1)*.5)*n*1.24,n,w,col,a,f='r' if not v.isascii() else 'e')
def asset(file):
 if not re.fullmatch(r'asset(?:[0-9]|1[0-2])\.img',file):raise ValueError('Bad image name')
 im=Image.open(folder/file)
 if im.format not in ('PNG','JPEG','WEBP') or im.width*im.height>21000000:raise ValueError('Unsupported screenshot dimensions')
 im.thumbnail((2400,1650),Image.Resampling.LANCZOS)
 return make(im.convert('RGBA'))
assets={s['asset']:asset(s['asset']) for s in shots if s['visual']=='capture'}
from studio import Studio as Director
if 'studio' in plan:
 from projector import Projector as Director
 for row in plan['studio']['scenes']:
  ids=row['a'].split('|') if row['op'] in ('scan','gallery') else row.get('surfaces',[])
  for media in ids:
   name=media+'.img'
   if name not in assets:assets[name]=asset(name)
elif 'motion' in plan:
 from compositor import Compositor as Director
 for n in plan['motion']['nodes']:
  if n['kind'] in ('photo','focus','prism'):
   name=n['label'].split('@')[0]+'.img'
   if name not in assets:assets[name]=asset(name)
director=Director(job,assets,line,lines)
frame=director.frame
if proof and 'studio' in plan and 'pace' not in plan['studio']:
 from rehearse import rehearse
 report=rehearse(director,fb)
 (folder/'rehearsal.json').write_text(json.dumps(report,ensure_ascii=False),'utf8')
if proof:
 moments=[.83]+[s['start']+(s['end']-s['start'])*t for s in shots for t in (.28,.57,.81)]+[D-.90]
 if 'studio' in plan:moments=[s['start']+(s['end']-s['start'])*t for s in shots for t in (.13,.36,.6,.84)]
 elif 'motion' in plan:moments=[(i+.5)*D/20 for i in range(20)]
 projected=[]
 board=Image.new('RGB',(1152,181*((len(moments)+3)//4)),'#202329')
 for i,t in enumerate(moments):
  frame(t)
  img=Image.frombytes('RGB',(W,H),fb.read(components=3,alignment=1))
  if plan.get('edition')==9 and i%4 in (0,3):
   item=dict(director.film.sample,shot=i//4,phase=i%4,filename='sample-%03d.png'%i)
   projected.append(item)
  if plan.get('edition')==9 and i%4 in (0,3) or plan.get('edition')==8 and i%4 in (1,3):
   img.resize((1216,684),Image.Resampling.LANCZOS).save(folder/('sample-%03d.png'%i))
  board.paste(img.resize((288,162),Image.Resampling.LANCZOS),(i%4*288,i//4*181))
  ImageDraw.Draw(board).text((i%4*288+8,i//4*181+163),'%.2f'%t,font=font('m',13))
 if projected:(folder/'projections.json').write_text(json.dumps(projected),'utf8')
 board.save(folder/'proof.jpg',quality=93)
 sys.exit(0)
ff=os.getenv('FFMPEG') or imageio_ffmpeg.get_ffmpeg_exe()
args=[ff,'-v','error','-y','-f','rawvideo','-s','1920x1080','-pix_fmt','rgb24','-r',str(fps),'-i','pipe:0']
if q['music']:args+=['-i',str(folder/'score.wav'),'-c:a','aac','-b:a','256k']
args+=['-vf','scale=out_color_matrix=bt709,format=yuv420p','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:v','libx264','-threads','6','-preset','veryfast','-crf','15','-movflags','+faststart',str(folder/'part.mp4')]
p=subprocess.Popen(args,stdin=subprocess.PIPE)
try:
 for i in range(fps*D):
  frame(i/fps)
  raw=fb.read(components=3,alignment=1)
  if i==int(fps*1.12):
   Image.frombytes('RGB',(W,H),raw).resize((864,486),Image.Resampling.LANCZOS).save(folder/'poster.jpg',quality=92)
  p.stdin.write(raw)
  if i%(fps//2)==0:print('FRAME',round(i*100/(fps*D)),flush=True)
finally:
 p.stdin.close();rc=p.wait()
if rc:raise RuntimeError('FFmpeg failed '+str(rc))
(folder/'score.wav').unlink(missing_ok=True)
