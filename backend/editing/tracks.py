"""Original instrumental arrangements. Time is in beats until final sample placement."""
import json,sys,wave
from pathlib import Path
import numpy as np
from scipy.signal import butter,sosfilt
from functools import lru_cache
folder=Path(sys.argv[1])
j=json.loads((folder/'job.json').read_text(encoding='utf-8-sig'))
p=j['plan'];name=p['soundtrack'];B=60/p['bpm'];D=j['request']['seconds'];sr=48000
rng=np.random.default_rng(391+sum(map(ord,name)));pi=np.pi
# bass roots, upper voicings by interval, kick positions, lead rhythm, sound, swing, snare
M=(0,4,7,11,14);m=(0,3,7,10,14);s=(0,5,7,10,14);a=(0,4,7,9,14)
parts={
'flare':([(38,m),(34,M),(41,a),(36,s)],[0,4,8,12,14],[0,3,6,7,10,12,15],[2,4,2,3,1,0,2],'poly',.035,[4,12]),
'drive':([(33,m),(29,M),(36,a),(31,s)],[0,3,6,8,11,14],[0,2,3,7,8,11,14],[2,4,3,2,1,2,0],'brass',0,[4,12]),
'velvet':([(29,M),(28,m),(33,m),(31,s)],[0,6,9,11],[0,3,6,9,14],[4,3,2,1,2],'bell',.16,[4,12]),
'pulse':([(30,M),(33,m),(38,m),(29,a)],[0,4,8,12],[2,5,6,10,14],[0,2,3,1,4],'pluck',0,[4,12]),
'orbit':([(28,m),(36,M),(31,M),(38,s)],[0,7,10],[0,3,6,8,11,14],[1,2,4,3,2,1],'air',.03,[8]),
'prism':([(37,m),(33,M),(30,m),(32,s)],[0,3,7,10,13],[0,1,4,7,8,10,14],[2,1,0,4,2,3,1],'glass',0,[4,12]),
'keys':([(32,M),(31,m),(36,m),(34,a)],[0,5,10],[0,6,8,13],[2,4,1,3],'felt',.2,[4,12])}
chords,kicks,seq,mel,lead,swing,snares=parts[name]
mix=np.zeros((sr*D,2),np.float32)
def put(t,y,g=1,pan=0):
 i=round(t*sr);l=max(0,-i);r=min(len(y),len(mix)-i)
 if r<=l:return
 mix[i+l:i+r,0]+=y[l:r]*g*np.sqrt(1-pan)
 mix[i+l:i+r,1]+=y[l:r]*g*np.sqrt(1+pan)
def clock(d):return np.arange(int(sr*d),dtype=float)/sr
def filt(x,hz,kind='lowpass'):return sosfilt(butter(2,hz,kind,fs=sr,output='sos'),x)
def noise(t,hz=6000):return filt(rng.normal(size=len(t)),hz,'highpass')
def glide(t,hz,top,dec):return 2*pi*(hz*t+top*dec*(1-np.exp(-t/dec)))
@lru_cache(512)
def synth(key,n,d):
 t=clock(d);f=440*2**((n-69)/12);x=2*pi*f*t
 A=.004;decay=3
 if key=='bass':
  y=np.tanh(1.3*np.sin(x+.29*np.sin(x)*np.exp(-12*t))+.25*np.sin(2*x)+.14*np.sin(3*x));decay=2.5
 elif key=='poly':
  y=0
  for rate in (.994,1,1.006):
   for h in range(1,9):
    y+=np.sin(h*x*rate+rate*1.3)*np.exp(-h*3.8*t)*.38/h**.82
  A=.009;decay=1.2
 elif key=='pad':
  y=.54*np.sin(x)+.28*np.sin(1.004*x)+.16*np.sin(2.002*x)+.12*np.cos(2.996*x);A=.12;decay=.72
 elif key=='brass':
  y=np.tanh(1.22*(np.sin(x)+.52*np.sin(x*2.003)+.39*np.sin(3*x)+.24*np.sin(4*x))*np.exp(-4*t));A=.013;decay=3
 elif key=='felt':
  y=(np.sin(x)+.44*np.sin(2.001*x)+.24*np.sin(3.007*x)*np.exp(-5*t)+.14*np.sin(x*.997))*.8;decay=2
 elif key in ('bell','glass'):
  y=np.sin(x+np.sin(x*(2 if key=='bell' else 3.51))*np.exp(-15*t)*1.14)+.15*np.sin(2.003*x)
  decay=4 if key=='bell' else 7
 elif key=='air':
  y=.6*np.sin(x+.43*np.sin(32*t))+.32*np.sin(2.006*x)+.19*np.sin(x*.995);A=.04;decay=2
 else:y=np.sin(x+1.36*np.sin(2*x)*np.exp(-11*t));decay=8
 return (y*np.minimum(1,t/A)*np.minimum(1,(d-t)/min(.09,d*.42))*np.exp(-decay*t)).astype('float32')
def note(t,key,n,d,g,pan=0,send=False):
 y=synth(key,n,round(d,4));put(t,y,g,pan)
 if send:
  for r in range(1,4):put(t+r*.75*B,y,g*.27**r,.64*(-1)**r)
def kick(t,g):
 z=clock(.51);put(t,np.sin(glide(z,47,160,.023))*np.exp(-10*z)+noise(z,2000)*.14*np.exp(-270*z),g)
def hat(t,g,long=False):
 z=clock(.33);put(t,noise(z,8250)*np.exp((-18 if long else -60)*z),g,rng.uniform(-.47,.47))
def clap(t,g):
 z=clock(.34);snap=noise(z,1350);env=sum((z>=d)*np.exp(-88*(z-d)) for d in [0,.009,.018])
 y=(.47*env+.57*np.exp(-19*z))*snap+.83*np.sin(glide(z,172,177,.013))*np.exp(-29*z)
 put(t,filt(y,10500),g);put(t+.021,y,g*.21,.8)
def whoosh(t,d,g):
 z=clock(d);y=filt(noise(z,610),2600)*np.exp(-((z/d-.76)*5)**2)
 put(t-.76*d,y,g,-.4);put(t-.76*d+.024,y,g*.74,.55)
def click(t,g=1):
 z=clock(.09)
 y=np.sin(glide(z,533,960,.006))*np.exp(-113*z)+noise(z,900)*np.exp(-183*z)*.62
 put(t,y,.28*g);put(t+.043,y,.12*g,.1)
end=p['shots'][-1]['end']
for bar in range(int(np.ceil(end/(4*B)))):
 root,vo=chords[(bar+(2 if bar>=8 else 0))%4];start=bar*4*B
 u=start/D;gain=.72 if bar==0 else .88 if u<.47 else 1
 stripped=any(s['visual'] in ['reply','result'] and s['start']-B*.5<start<s['start']+B*1.3 for s in p['shots'])
 if name=='flare':
  # Wide syncopated chords, detuned in stereo. The next scene determines the lift.
  for h in [0,3,6,10,13]:
   at=start+h*B*.25
   if at>=end-.35:break
   for k,n in enumerate(vo[:4]):
    note(at+.008*k,'poly',root+12+n,.89*B,.093*gain,(-1)**k*.62,True)
  if not stripped and u>.16:
   for h in [0,2,3,6,8,10,11,14]:
    at=start+h*B*.25
    if at<end-.35:note(at,'bass',root-12 if root>38 else root,.43*B,.28)
   for h in [2,6,10,14]:
    if start+h*B*.25<end-.35:hat(start+h*B*.25,.083,True)
 dense=u>.65
 for k,n in enumerate(vo):
  if k==0:continue
  note(start+.009*k,'pad',root+12+n,4.5*B,.096*gain,(-1)**k*.66)
  stabs=[0,6,11] if name in ['drive','prism'] else [0,10] if name!='keys' else [0,7,13]
  for q in stabs:
   t=start+q*.25*B
   if t<end:note(t+.007*k,'brass' if name=='drive' else 'felt',root+12+n,.53*B if name=='drive' else 1.3*B,.061*gain,(-1)**k*.44)
 for q in range(16):
  t=start+(q+(q%2)*swing)*B*.25
  if t>=end-.18:break
  if (bar%4==3 and q>13) or (stripped and q>8):continue
  if q in kicks and not stripped:
   kick(t,.68*gain)
   note(t,'bass',root+(12 if q==14 else 0),B*(.56 if name!='velvet' else .71),.38*gain)
  if q in snares and bar and not stripped:clap(t,.28*gain)
  if bar and not stripped and (q%2==0 or dense or (bar%2 and q>=13)):
   hat(t,.09*gain*(.46 if q%2 else 1),q%8==6)
  if q in seq and (bar%4!=2 or q<=8 or dense):
   k=seq.index(q);v=mel[(k+(2 if bar%4==3 else 0))%len(mel)]
   pitch=root+24+vo[v]+(12 if dense and k%3==0 else 0)
   note(t,lead,pitch,B*(1.7 if name in ['keys','velvet','orbit'] else .84),(.092 if name=='flare' else .142)*gain*(.65 if stripped else 1),.22*np.sin(k*4),True)
 if name=='flare' and u>.16 and not stripped:
  # Broad bright top line, opening only on the latter half of a phrase.
  if bar%2 or dense:
   for j,(offset,degree) in enumerate([(0.,4),(.75,3),(1.5,2),(2.75,1),(3.5,2)]):
    at=start+B*offset
    if at>=end-.25:break
    dur=B*(.84 if j!=2 else 1.29)
    for octv in (12,24):
     x=clock(dur);freq=440*2**((root+vo[degree]+octv-69)/12)
     env=np.minimum(1,x/.021)*np.exp(-2.1*x)*np.minimum(1,(dur-x)/.084)
     for delta in (-1,1):
      ph=2*pi*(freq*x*(1+delta*.004)+.013*np.sin(34*x))
      y=sum(np.sin(ph*m)/m**1.3 for m in range(1,8))
      put(at,env*y,.046 if octv==12 else .059,delta*.71)
 if name=='prism':
  for j in range(4):
   at=start+B*j
   if at>end-.5 or stripped:continue
   z=clock(.36)
   pitch=440*2**((root-69)/12)
   put(at,np.sin(glide(z,pitch,125,.021))*np.exp(-8*z)*.26)
   if j in (1,3) and bar%2:put(at+.021,filt(noise(z,860),3600)*np.exp(-24*z),.23)
 if bar%8==3:whoosh(start+4*B,1.31,.105)
# Sidechain breathing and a measured break before the reveal.
for at in np.arange(0,end,B):
 n0=int(sr*at);length=int(sr*.16)
 mix[n0:n0+length]*=np.linspace(.78,1,length)[:,None]
cut=next((s['start'] for s in p['shots'] if s['visual']=='reply'),end*.6)
n0=int(sr*(cut-.29));n1=int(sr*(cut+.33))
mix[n0:n1]*=np.interp(np.arange(n1-n0),[0,.16*sr,.30*sr,.62*sr],[1,.14,.18,1])[:,None]
whoosh(cut,.64,.13)
# Duck transients before each cut. Give UI events their own audible signatures.
for shot in p['shots']:
 t=shot['start'];d=shot['end']-t
 a0=max(0,round((t-.19)*sr));b0=round((t+.11)*sr)
 mix[a0:b0]*=(1-.49*np.exp(-((np.arange(a0,b0)/sr-t+.04)*14)**2))[:,None]
 if shot['transition']=='flare':whoosh(t,.81,.09)
 v=shot['visual']
 if shot['cue']=='hit':kick(t,.48)
 if shot['cue']=='drop':
  z=clock(.46);put(t,np.sin(glide(z,49,299,.057))*np.exp(-8*z),.32)
 if shot['cue']=='lift':
  for k,n in enumerate([7,12,19]):note(t-.136+k*.068,'glass',chords[0][0]+12+n,.39,.09,.25*k)
 for k,f in enumerate(shot['beats']):
  at=t+d*f
  if v in ['channels','reply','result','sequence']:
   root,vo=chords[int(at/(4*B))%4]
   note(at,'bell',root+24+vo[(k+1)%5],.59,.19,.17*(-1)**k,True)
   note(at+.066,'glass',root+36+vo[(k+1)%5],.34,.076,-.2)
  elif v=='capture':
   click(at,1.43);whoosh(at-.14,.36,.14);kick(at,.33)
  else:click(at,.6)
 if v=='code':
  rows=shot['items']
  for line,row in enumerate(rows):
   for l in range(0,len(row),3):click(t+d*(.065+.26*line/len(rows)+.21*(l+1)/len(row)),.18+rng.uniform(0,.14))
 if shot['transition']=='whip':whoosh(t+d,.46,.118)
mix[int((end-.57)*sr):int(end*sr)]*=np.linspace(1,.054,int(end*sr)-int((end-.57)*sr))[:,None]
whoosh(end,.93,.17);kick(end,.6)
root,vo=chords[0]
for k,n in enumerate([0,12,19,24+vo[1],31,36]):note(end+.039*k,'felt',root+n,D-end,.22-.013*k,(-1)**k*.37,True)
mix=filt(mix.T,29,'highpass').T
mix*=.19/max(.02,np.mean(mix**2)**.5)
mix=.79*np.tanh(mix*1.17)
fade=int(.36*sr);mix[-fade:]*=np.linspace(1,0,fade)[:,None]
with wave.open(str(folder/'score.wav'),'wb') as w:
 w.setparams((2,2,sr,0,'NONE','NONE'));w.writeframes((mix*32767).astype('<i2').tobytes())
