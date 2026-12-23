"""Sampled and electronic instruments, arranged against the actual edit."""
from pathlib import Path
import sys,wave,json,functools,math
import numpy as np
from scipy.signal import butter,sosfilt
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend.catalog import SCORES
SR=48000
TAU=np.pi*2
def filt(x,h,kind='low'):
    return sosfilt(butter(2,h,kind,fs=SR,output='sos'),x)
def clock(d):return np.arange(round(d*SR))/SR
BANK=dict(piano=(0,60),keys=(1,48),pizz=(2,72),strings=(3,72),marimba=(4,72),harp=(5,48),bells=(6,84),bongo=(7,51),acoustic=(8,36),horn=(9,60),trumpet=(10,60),brass=(10,60),flute=(11,72),timp=(12,41),cello=(13,60),xylo=(14,72))
@functools.lru_cache(None)
def source(i):
    with wave.open(str(Path(__file__).with_name('samples')/(str(i)+'.wav'))) as f:
        x=np.frombuffer(f.readframes(f.getnframes()),'<i2').astype(float)
    x/=max(1,np.max(abs(x)))
    return x[max(0,np.argmax(abs(x)>.025)-64):]
@functools.lru_cache(400)
def voice(key,n,d):
    t=clock(d)
    if key in BANK:
        i,base=BANK[key];x=source(i)
        y=np.interp(t*32000*2**((n-base)/12),np.arange(len(x)),x,right=0)
        y*=np.minimum(1,(d-t)/min(d*.34,.18))
        return y*min(2.4,.22/(.025+np.mean(y*y)**.5))
    p=t*440*2**((n-69)/12)*TAU
    a=.004;dec=3
    if key=='air':
        y=sum(np.sin(p*(1+k*.003)+.25*np.sin(t*3+k)) for k in (-2,-1,0,1,2))*.23;a=.28;dec=.35
    elif key=='bass':
        y=np.tanh(1.6*np.sin(p)+.31*np.sin(p*2)+.19*np.sin(p*3));dec=1.65
    elif key in ('clav','mute','pluck','square','pop','saw'):
        partial={'clav':6,'mute':3,'pluck':9,'square':7,'pop':5,'saw':12}[key]
        y=sum(np.sin(p*k)*np.exp(-t*k*2)/k**.75 for k in range(1,partial+1,2 if key in ('square','mute') else 1))
        if key in ('pop','saw'):y+=.45*np.sin(p*1.009);dec=2
        else:dec=10 if key=='mute' else 6
    else:
        f,m,dec={'glass':(3.51,2,2),'ep':(2,1.35,3),'sine':(1,.2,.6),'fm':(5,3,6),'glitch':(7,5,12)}[key]
        y=np.sin(p+m*np.sin(f*p)*np.exp(-8*t))
    return .57*y*np.exp(-t*dec)*np.minimum(1,t/a)*np.minimum(1,(d-t)/min(.16,d*.25))

# Each cue has its own source, transient, resonator or envelope. Ten physical sizes per cue.
FX='key switch tap press ping win slide lift reverse drop kick snare hat tick sweep'.split()
@functools.lru_cache(160)
def effect(key,index):
    idx=FX.index(key);ratio=2**((index-5)/17)
    d=[.095,.13,.11,.16,.41,.7,.28,.75,.53,.82,.38,.23,.115,.065,.5][idx]/ratio
    t=clock(d);u=t/d;n=np.random.default_rng(480*idx+index).normal(0,1,len(t))
    def tone(h):return np.sin(TAU*h*t*ratio)
    def fall(h,start,rate):return np.sin(TAU*ratio*(h*t+start/rate*(1-np.exp(-t*rate))))
    if key in ('key','switch','tap','press'):
        h=[1730,960,520,185][idx];y=(tone(h)+.48*tone(h*1.64)+filt(n,h*2)*1.5)*np.exp(-u*20)
        if idx!=2:y+=np.roll(y,len(t)//(4 if idx==1 else 7))*.55
    elif key in ('ping','win'):
        y=(tone(990)+.32*tone(1980))*np.exp(-u*7)
        if idx==5:y+=np.roll(tone(1485)*np.exp(-u*6),len(t)//6)
    elif key in ('slide','lift','sweep','reverse'):
        env=[np.sin(np.pi*u)**3,u*u,u**3,1-u][{6:0,7:1,8:2,14:3}[idx]]
        y=filt(n,1350+index*140)*env+.04*fall(411,-310,3)*env
    elif key=='drop':y=fall(47,132,28)*np.exp(-u*5)+filt(n,880)*np.exp(-u*10)
    elif key=='kick':y=np.tanh(1.7*fall(49,139,51))*np.exp(-u*5.4)
    elif key=='snare':y=filt(n,3200,'high')*.38*np.exp(-u*6)+fall(172,87,88)*np.exp(-u*14)
    elif key=='hat':y=filt(n,7450,'high')*np.exp(-u*9)
    else:y=(tone(3900)+tone(2300))*np.exp(-u*11)
    return y*np.minimum(1,t*1400)*np.minimum(1,(d-t)*33)/max(.01,abs(y).max())
class Mixer:
    def __init__(self,D):
        self.buf=np.zeros((int(D*SR),2),np.float32)
    def put(self,t,x,g,pan=0):
        i=round(t*SR)
        if i<0:x=x[-i:];i=0
        if i>=len(self.buf):return
        b=self.buf[i:i+len(x)]
        b[:,0]+=x[:len(b)]*g*(1-pan)**.5;b[:,1]+=x[:len(b)]*g*(1+pan)**.5
    def note(self,t,k,n,d,g,p=0):
        self.put(t,voice(k,n,round(d,3)),g,p)
    def write(self,path):
        a=self.buf
        a[:960]*=np.linspace(0,1,960)[:,None]
        a[-11040:]*=np.linspace(1,0,11040)[:,None]
        a*=min(6,.163/(np.mean(a*a)**.5+.0005))
        a[:]=.88*np.tanh(a*1.18)
        with wave.open(str(path),'wb') as f:
            f.setparams((2,2,SR,0,'NONE',''))
            f.writeframes((a*32767).astype('<i2').tobytes())

def compose(plan,D,path):
    if isinstance(plan.get('studio'),dict):
        from backend.editing.studio_score import arrange
        return arrange(plan,D,path)
    tr=SCORES[plan['soundtrack']];f=tr['family'];q=15/tr['bpm']
    lead,comp=tr['lead'],tr['comp'];m=Mixer(D);notes=tr['notes'];bar=len(notes);root=tr['tonic']
    scale=(0,2,4,5,7,9,11)
    def key(i):return root+scale[i%7]+12*(i//7)
    scenes=plan.get('shots',[])
    peak=next((s['start'] for s in scenes if s.get('role')=='peak'),round(D*.68/(4*q))*4*q)
    end=D-min(1.7,7*q);swing=[0,.035,.22,0,.12,.025,0,0,.065][f]
    for b,start in enumerate(np.arange(0,end,bar*q)):
        harmony=int(tr['chords'][b%4])-1
        chord=[key(harmony+k) for k in (0,2,4,6)]
        bass=key(harmony)-12
        if bass>43:bass-=12
        scene=next((s for s in scenes if s['start']<=start<s['end']),{})
        amp=scene.get('energy',.45+.45*min(1,start/peak))
        gain=.46+.63*amp
        strong=start>=peak or amp>.8
        for k,ch in enumerate(notes):
            t=start+(k+(k%2)*swing)*q
            if t>=end:break
            if peak-3*q<t<peak-.02:continue
            # Two-bar answers, unison doubling at the reveal.
            if ch!='.' and not (b%4==3 and k>bar-5):
                n=key(int(ch)-1)+12
                if b%4==2 and k>6:n=chord[(k+b)%3]+12
                if lead in ('bongo','cello','horn','trumpet','piano','keys','harp'):n-=12
                length=next((h for h in range(1,9) if notes[(k+h)%bar]!='.'),8)*q
                m.note(t,lead,n,max(.21,length*1.4),.26*gain,-.12)
                if strong and k%2==0:m.note(t+.013,'bells' if f in (0,4,6,7) else 'pluck',n+12,.55,.083,.46)
            pattern=[(0,10),(0,6,11),(2,7,10,14),(0,),(0,5,10),(0,3,12),(0,),(0,),(3,6,12)][f]
            if k in pattern:
                for r,n in enumerate(chord[:4 if f in (0,2,7) else 3]):
                    span=bar if f in (3,6,7) else (2.15 if f in (2,5,8) else 5)
                    m.note(t+r*(q if f==6 else .012),comp,n+12*(comp in ('strings','flute','pizz')),q*span,.119*gain,(-1)**r*.57)
            if f in (3,6,7) and k==0:
                m.note(t,'sine',bass,q*bar,.18,0)
                if f==3:m.note(t,'timp',41,1.1,.4)
            if format(k,'x') in tr['kick'] and f not in (6,7):
                if f!=3 or strong:m.put(t,effect('kick',[4,6,3,2,7,4,3,5,6][f]),.48*gain)
                if f!=3:m.note(t,'acoustic' if f in (2,4,8) else 'bass',bass+(7 if k==14 else 0),q*(2.75 if f!=2 else 2),.29*gain)
            if f in (1,2,5,0) and k in ((8,) if f==5 else (4,12)) and b:m.put(t,effect('snare',f),.22*gain,.15)
            if f in (0,1,2,4,5,8) and b and (k%4==2 or strong and k%2==0):
                m.put(t,effect('hat' if f!=4 else 'tick',k%9),.091*gain,(-1)**(k//2)*.42)
            if f in (3,4,8) and k in (3,6,10,13) and b:
                m.note(t,'bongo' if f!=3 else 'cello',key(harmony)+5,.37,.142,.3)
    # A short scored stop before the central payoff, then a resolved cadence.
    def duck(at,span,gain):
        lo=max(0,int((at-span)*SR));hi=min(len(m.buf),int(at*SR))
        if hi>lo:m.buf[lo:hi]*=(1-gain*np.sin(np.linspace(0,np.pi,hi-lo))**2)[:,None]
    duck(peak,q*3.6,.94)
    duck(end,.46,.76)
    for i,n in enumerate((root-12,root+4,root+7,root+12)):
        m.note(end+.042*i,'piano' if f in (3,4,6,7) else 'ep',n,1.65,.221,.13*i)
    m.put(peak-.53,effect('reverse',5),.135);m.put(peak,effect('drop',4),.36)
    for delay,pan in ((.153,.8),(.234,-.74),(.319,.45)):
        z=int(delay*SR);m.buf[z:]+=m.buf[:-z,::-1]*np.array([.087*(1-pan),.087*(1+pan)])
    if 'motion' in plan:
        for i,e in enumerate(plan['events']):
            t=e['time'];kind=e['action']
            if kind=='stop':duck(t+.16,.63,.985);continue
            duck(t+.081,.14,.27)
            m.put(t,effect(kind,(i*3+f)%10),e.get('gain',.24),(i%3-1)*.18)
        scenes=[]
    for i,s in enumerate(scenes):
        a=s['start'];idx=(i*3+f)%10
        if s['transition']!='cut':m.put(s['end']-.205,effect('slide' if s['transition']=='match' else 'sweep',idx),.101)
        for z,event in enumerate(s['beats']):
            t=a+event*(s['end']-a)
            cue=s.get('cue','tap')
            fx={'tap':'tap','lift':'ping','hit':'press','drop':'drop'}[cue] if z==0 else 'key'
            if s['visual'] in ('code','terminal'):fx='key'
            if s['visual']=='result' and not z:fx='win'
            if s['visual']=='board':fx='switch'
            if s['visual']=='gesture':
                fx={'drag':'press','toggle':'switch','confirm':'win','select':'tick','keys':'key'}[s['gesture']] if z else 'tap'
                if z and s['gesture']=='drag':m.put(t-.31,effect('slide',idx),.14)
            duck(t+.085,.16,.24)
            m.put(t,effect(fx,(idx+z)%10),.19 if z==0 else .107,(z%3-1)*.21)
    m.write(path)
if __name__=='__main__':
    folder=Path(sys.argv[1]);j=json.loads((folder/'job.json').read_text('utf8'))
    compose(j['plan'],j['request']['seconds'],folder/'score.wav')

