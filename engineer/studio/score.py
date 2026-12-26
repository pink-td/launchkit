"""Deterministic original synth and foley, in sync with the director's beats."""
import numpy as np, wave,hashlib
def arrange(D,p):
 # Align pulse to the motion director's events. Proportional tracks need seconds.
 hits=sorted(float(s) for s in p.get('hits',[]) if isinstance(s,(float,int)) and 0<s<D)
 if hits and max(hits)<=1:hits=[D*(.12+.72*s) for s in hits]
 if not hits:hits=[D*(.12+.72*k[0]) for k in p['keys'][1:-1:3]]
 pace=float(np.median(np.diff(hits))) if len(hits)>1 else 2
 target=np.clip(154-pace*17,84,142)
 def loss(bpm):
    beats=np.array(hits)*bpm/60
    return (float(np.mean(abs(beats-np.rint(beats)))) if hits else 0)+.002*abs(bpm-target)
 bpm=min(range(82,145),key=loss)
 tone=('chime' if bpm<100 else 'drift' if pace>=2.8 else 'pulse' if bpm<121 else 'drive')
 return dict(p,hits=hits,bpm=bpm,style=tone)
def audio(f,D,p):
 p=arrange(D,p)
 R=44100;N=round(R*D)
 seed=int(hashlib.sha256(str(p).encode()).hexdigest()[:8],16)
 rng=np.random.default_rng(seed)
 out=np.zeros((N,2));b=60/float(p['bpm'])
 style=p.get('style','pulse')
 root=40+seed%10
 chordsets=[[0,5,9,7],[0,9,2,5],[9,5,0,4],[2,7,0,5],[0,4,5,2]]
 prog=chordsets[(seed//8)%5]
 tau=2*np.pi
 def add(s,x,pan=0):
    i=int(R*s);n=min(N-i,len(x))
    if i<0 or n<1:return
    out[i:i+n]+=x[:n,None]*np.array([1-pan,1+pan])
 def time(d):return np.arange(int(d*R))/R
 def note(s,m,d,a,kind,pan=0):
    t=time(d);w=tau*440*2**((m-69)/12)*t
    v=np.sin(w)
    if kind==0:x=(v+.26*np.sin(2*w)+.12*np.sin(3*w))*np.exp(-2*t/d)
    elif kind==1:x=(v+.36*np.sin(2.001*w)+.15*np.sin(3*w))*np.exp(-5*t/d)
    else:x=(np.sin(w*.997)+np.sin(w*1.003)+v)*.45*np.sin(np.pi*t/d)**1.4
    x*=a*np.minimum(t/.012,1)*np.minimum((d-t)/.06,1)
    add(s,x,pan)
    if kind==1:
        for j in (1,2,3):add(s+b*.75*j,x*(.32**j),(-1)**j*.55)
 def noise(t,k):
    x=rng.normal(size=len(t));return np.convolve(x,np.ones(k)/k,'same')
 motif=rng.choice([0,1,2,3,4,5],size=16)
 swing=(seed%3)*.018
 for i in range(int(D/b)+1):
    s=i*b;bar=i//4;z=s/D;h=prog[bar%4];ch=[0,3 if h in [2,4,9] else 4,7,10 if h==7 else 14,16 if h in [0,5] else 15,19]
    if z>.928:break
    if style=='chime' and i%4==2:
        note(s,root+h+19,b*2,.115,1,-.32)
    if style=='drive' and z>.26:
        note(s+b*.75,root+h,.42*b,.14,0,.1)
    if style=='drift':
        note(s+b*.5,root+h+ch[(i//2)%4]+12,2*b,.083,2,.28)
    energy=.5+.5*z
    if i%4==0:
        for j,k in enumerate(ch[:4]):note(s,root+h+12+k,4.8*b,.061,2,(j-1.5)*.32)
    if (i%4==0 if style=="drift" else i%2==0) or (z>.5 and style!='drift') or style=='drive':
        note(s,root-12+h,.9*b,.25,0)
        t=time(.36);add(s,.52*np.sin(tau*(49*t+3.1*(1-np.exp(-37*t))))*np.exp(-13*t))
    if i%2 and z>.14 and style!='drift':
        t=time(.175);add(s,(noise(t,3)*.28+np.sin(1240*t)*.1)*np.exp(-22*t))
    for j in range(4):
        u=s+b*j*.25+(swing if j%2 else 0)
        if style!='drift' and (j==2 or (z>.58 and rng.random()<.47)) and z>.07:
            t=time(.09);add(u,np.diff(noise(t,1))*.052*np.exp(-50*t[:-1]),rng.uniform(-.45,.45))
        if (j==0 or j==2 and style!='drift' and z>.21 or j%2 and z>.57 and rng.random()<.28) and rng.random()>.22:
            k=motif[4*(i%4)+j];note(u,root+h+(24 if style=='chime' else 12)+ch[k],1.4*b,.122*energy,1,rng.uniform(-.38,.38))
 for s in p.get('hits',[]):
    if not isinstance(s,(int,float)) or not 0<=s<D:continue
    t=time(.32);add(s-.32,noise(t,9)*.22*np.sin(np.pi*t/.32)**2)
    t=time(.105);add(s,(np.sin(tau*(1560*t-3900*t*t))*.19+noise(t,2)*.15)*np.exp(-49*t))
 for j,k in enumerate([0,7,16,26]):note(D-1.5+j*.062,root+k,1.26,.16,1)
 out=np.tanh(out*1.36);out*=np.minimum(1,np.linspace(D,0,N)/.42)[:,None]
 with wave.open(str(f/'master.wav'),'wb') as w:
    w.setparams((2,2,R,0,'NONE',''));w.writeframes((out*30000).astype('<i2').tobytes())
