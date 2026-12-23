"""Score on the edit clock. Renders in memory, no codecs or network required."""
from functools import lru_cache
from math import ceil, sin as math_sine
import wave

import numpy as np

from backend.catalog import SCORES
from backend.editing.score import Mixer, SR, TAU, clock, effect, filt


@lru_cache(60)
def color_note(midi, timbre):
    """Soft felt attack over detuned harmonics, or a short rounded sub note."""
    low = timbre == 'sub'
    t = clock(.62 if low else 1.72)
    p = TAU * 440 * 2**((midi-69)/12) * t
    if low:
        p += .62 * (1-np.exp(-t*29))
        signal = np.tanh(1.35*np.sin(p) + .35*np.sin(2*p) + .17*np.sin(3*p))
        envelope = (1-np.exp(-t*240)) * np.exp(-t*5.35)
    else:
        mod = .61*np.sin(2.003*p) * np.exp(-t*10)
        signal = .49*np.sin(p+mod) + .42*np.sin(1.0015*p+mod)
        signal += .19*np.sin(3.008*p)*np.exp(-t*7)
        envelope = (1-np.exp(-t*315))*np.exp(-t*3)
    return (signal * envelope * np.minimum(1, (t[-1]-t)*9)).astype('f')


def duck(buffer, time, attack, tail, depth):
    """Local gain reduction, in seconds. Return exactly to unity at the edges."""
    mid = round(time*SR)
    start = max(0, mid-round(attack*SR))
    end = min(len(buffer), mid+round(tail*SR))
    if end <= start:
        return
    t = (np.arange(start,end)-mid)/SR
    u = np.where(t<0, t/attack, t/tail)
    buffer[start:end] *= (1-depth*(.5+.5*np.cos(np.pi*u)))[:,None]


def room(stereo, beat):
    # Early room reflections are separated from tempo-locked answering taps.
    for delay, amount in ((.029,.06),(.047,.043),(.071,.048),(.107,.035),
                          (beat*.5,.085),(beat*.75,.123)):
        n = round(delay*SR)
        if 0 < n < len(stereo):
            stereo[n:] += stereo[:-n,::-1]*amount


def master(audio, path):
    # High pass before loudness matching. Keep margin for AAC reconstruction.
    for channel in range(2):
        audio[:,channel] = filt(audio[:,channel], 31, 'high')
    audio[:960] *= np.linspace(0,1,960)[:,None]
    fade = min(len(audio), int(.42*SR))
    audio[-fade:] *= np.linspace(1,0,fade)[:,None]
    gain = min(6, .161/max(1e-6,np.sqrt(np.mean(audio**2))))
    audio *= gain/.78
    np.tanh(audio,out=audio)
    audio *= .78
    with wave.open(str(path),'wb') as out:
        out.setparams((2,2,SR,0,'NONE','NONE'))
        out.writeframes((audio*32767).astype('<i2').tobytes())


def arrange(plan,duration,path):
    song = SCORES[plan['soundtrack']]
    bpm = float(plan.get('bpm') or song['bpm'])
    beat = 60/bpm
    step = beat*.25
    motif, family = song['notes'], song['family']
    bar = len(motif)*step
    lead, support = song['lead'], song['comp']
    shots = sorted(plan['shots'],key=lambda s:s['start'])
    events = sorted(plan.get('events',[]),key=lambda e:e['time'])
    starts = [s['start'] for s in shots]
    first_climax = next((s['start'] for s in shots if s.get('role')=='peak'), None)
    if first_climax is None:
        first_climax = next((e['time'] for e in events if e['action']=='drop' and e['time']>.42*duration),None)
    native_peak=plan.get('nativePeakSec')
    if type(native_peak) in (float,int) and .28*duration<native_peak<duration-.8:
        first_climax=native_peak
    peak = first_climax or min(starts or [duration*.67],key=lambda t:abs(t-duration*.67))
    close = starts[-1] if starts and duration-3.2<=starts[-1]<duration-.8 else duration-min(1.62,beat*3.5)
    if not .25*duration < peak < close-.5:
        peak = min(close-.6,round(.68*duration/beat)*beat)
    root = song['tonic']
    major = (0,2,4,5,7,9,11)
    def key(k):
        return root + 12*(k//7) + major[k%7]
    def harmony(t):
        if t>=close:
            return 0
        return int(song['chords'][int(max(0,t)/bar)%4])-1
    def low_note(degree):
        n = key(degree)-12
        return n if n<=43 else n-12

    # Separate room send, rhythm and interaction tracks. The visual event times
    # stay exact even if their attack falls between musical subdivisions.
    music, rhythm, action = (Mixer(duration) for _ in range(3))
    shape=plan.get('studio',{}).get('arrangement')
    tactile=shape=='tactile' and any(e['action']=='soft_friction' for e in events)
    if tactile:lead,support='harp','air'
    if shape=='ambient':lead,support='glass','strings'
    if shape=='chamber':lead,support='harp','pizz'
    if shape=='breaks':lead,support='mute','bongo'
    if shape=='pulse':lead,support='keys','air'
    gentle = shape in ('ambient','chamber','tactile') if shape else family in (3,6,7)
    syncopated = shape=='breaks' if shape else family in (2,4,8)
    swing = (.015,.025,.19,.0,.11,.03,.0,.0,.08)[family]
    kicks = []
    for i in range(ceil(close/step)):
        b,k = divmod(i,len(motif))
        t = (i+swing*(k%2))*step
        if t>=close-.24*beat or peak-.72*beat<t<peak-.01:
            continue
        scene = next((s for s in shots if s['start']<=t<s['end']),{})
        force = min(1,max(.0,float(scene.get('energy',.55))))
        rise = min(1,t/max(.1,peak))
        power = .38+.28*force+.39*rise
        degree = harmony(t)
        chord = [key(degree+d) for d in (0,2,4,8)]
        bass = low_note(degree)
        # Hold back the band at first. Motif gets an answer in bar three, and
        # an octave companion at the climax. Space is left at phrase endings.
        if k==0:
            for r,n in enumerate(chord):
                pan = (-.45,.53,-.23,.28)[r]
                music.note(t+r*.018, 'air', n, bar*1.07, .069*power, pan)
                if not syncopated or b%2==0:
                    music.put(t+r*.026,color_note(n,'felt'),.077*power,pan)
            if gentle and (family!=7 or rise>.32):
                music.note(t,'strings',chord[2]+12,bar,.14*power,.37)
        if tactile and k not in (0,7,12):continue
        if shape=='ambient' and k not in (0,7,12):continue
        if shape=='chamber' and not b%2 and k%2:continue
        if shape=='pulse' and k%4==0:
            rhythm.put(t,effect('kick',1),.22*force)
        if shape=='breaks' and k in (3,7,11,14):
            rhythm.note(t,'bongo',chord[k%3],.17,.23*power,.34)
        if motif[k]!='.' and not (b%4==3 and k>=len(motif)-4):
            n = key(int(motif[k])-1)+12
            if b%4==2 and k>=7:
                n = chord[(k+b)%3]+12
            if lead in ('bongo','horn','cello','trumpet','piano','keys','harp'):
                n -= 12
            gap = next((x for x in range(1,9) if motif[(k+x)%len(motif)]!='.'),8)
            music.note(t,lead,n,max(.27,1.35*gap*step),.24*power,-.17)
            if t>=peak or (b%4==1 and k>=8):
                music.put(t+.015,color_note(min(83,n+12),'felt'),.073*power,.51)
        if k in ((0,3,7,10,14) if syncopated else (0,6,10)) and (rise>.2 or k==0):
            for r,n in enumerate(chord[:3]):
                shift = 12 if support in ('strings','flute','pizz') else 0
                music.note(t+.014*r,support,n+shift,step*(5.4 if gentle else 2.6),.092*power,(-1)**r*.45)
        if rise>.56 and b%2 and k%4==2:
            n = chord[(k//4+1)%4]+12
            music.note(t,'mute' if family==5 else 'harp',n,.39,.091*power,.49)
        # The bass answers the pulse on the offbeat to leave the attack clean.
        if not tactile and format(k,'x') in song['kick'] and (rise>.2 or k==0):
            rhythm.put(t+.026,color_note(bass,'sub'),(.141 if gentle else .187)*power)
            if not gentle or rise>.45 or family==3:
                kicks.append(t)
                rhythm.put(t,effect('kick',(family+3)%8),(.29 if gentle else .39)*power)
        if rise>.3 and not gentle and k in ((8,) if family==5 else (4,12)):
            rhythm.put(t+.008,effect('snare',family),.187*power,.14)
            rhythm.put(t+.017,effect('key',3),.059*power,-.33)
        if rise>.26 and k%4==2 or rise>.72 and not gentle and k%2==0:
            rhythm.put(t,effect('hat',k%8),(.03 if gentle else .064)*power,(-1)**(k//2)*.53)
        if (syncopated or family==3) and b and k in (3,6,10,13):
            rhythm.note(t,'bongo' if family!=3 else 'cello',chord[1],.27,.14*power,.26)

    # Duck the melodic stem on kick transients. Spread only the pitched material.
    room(music.buf,beat)
    for t in kicks:
        duck(music.buf,t,.018,.46*beat,.31)
    music.buf += rhythm.buf*{'ambient':.09,'chamber':.31,'breaks':1.25}.get(shape,1)
    if shape:
        for s in shots:
            if s['device'] in ('screen','chat','command','edit','list'):
                duck(music.buf,s['start']+.16,.16,min(1.7,(s['end']-s['start'])*.55),.23)
    for at in ([close] if tactile else [peak,close]):
        duck(music.buf,at-.17*beat,beat*.87,.45*beat,.92)
        action.put(at-.53,effect('reverse',5),.128)
    if not tactile and not any(abs(e['time']-peak)<.19 and e['action']=='drop' for e in events):
        action.put(peak,effect('drop',4),.35)
    chords={'chamber':('harp',.068,(0,7,12,16)),'ambient':('glass',.136,(19,14,7,0)),
            'breaks':('mute',.023,(-12,0,7,12)),'pulse':('keys',.042,(-12,4,7,12,14))}
    timbre,delay,notes=chords.get(shape,('piano',.042,(-12,4,7,12,14)))
    for i,offset in enumerate(notes):
        n=root+offset
        action.put(close+delay*i,color_note(n,'felt'),.154,.14*(i-2))
        action.note(close+delay*i,timbre,n,1.47,.145,(-1)**i*.43)
    # Score each edit as a landing, with an air movement up to the cut.
    for i,s in enumerate(shots):
        t = s['start']
        if not t or min(abs(t-peak),abs(t-close))<.35:
            continue
        duck(music.buf,t-.047,.172,.087,.47)
        if shape in ('ambient','chamber','tactile'):continue
        if not any(abs(e['time']-t)<.18 and e['action'] in ('sweep','reverse','slide') for e in events):
            action.put(t-.16,effect('slide',i%7),.086,(-1)**i*.37)
        action.put(t,color_note(key(harmony(t))+12,'felt'),.094,(-1)**i*.22)
    # Runs of clicks climb the current chord. A release note confirms the result.
    previous = -5
    run = 0
    for i,event in enumerate(events):
        t = float(event['time'])
        kind = event['action']
        gain = min(1,max(0,float(event.get('gain',.25))))
        if kind=='soft_friction' and tactile:
            from backend.cinema.brush_sound import texture
            touch=texture(event,SR)
            where=max(0,round(t*SR));limit=min(len(touch),len(action.buf)-where)
            if limit>0:
                action.buf[where:where+limit]+=touch[:limit]
                duck(music.buf,t+.06,.06,min(.44,len(touch)/SR),.27)
            continue
        if kind=='native_color' and tactile:
            v=event.get('voicing')
            timbre,offsets={'warm':('harp',(0,4,7,14)), 'cool':('glass',(0,2,7,12)), 'open':('keys',(0,7,12))}.get(v,('keys',(0,7,12)))
            for j,interval in enumerate(offsets):
                note=root+interval
                action.put(t+.053*j,color_note(note,'felt'),.095,(-1)**j*.17)
                action.note(t+.053*j,timbre,note,.82,.108,(-1)**j*.30)
            continue
        if kind=='stop':
            duck(music.buf,t,.10,.41,.99)
            continue
        if not gain:
            continue
        pan = ((i%5)-2)*.13
        if plan.get('edition')==9:
            idx=next((j for j,s in enumerate(shots) if s['start']<=t<s['end']),len(shots)-1)
            row=plan['studio']['scenes'][idx]
            if row['op']=='take':
                pos=row['point'][0]
                if row.get('gesture'):
                    x0,x1=[q[0] for q in row['gesture']]
                    pos=x0 if kind=='slide' else x1
                    if kind=='slide':
                        tail=shots[idx]['end']-shots[idx]['start']
                        span=min(.39,.78-row['event'])*tail
                        for offset in (.28,.56,.84):
                            glide=(x0+(x1-x0)*offset-.5)*1.14
                            action.put(t+span*offset,effect('hat',int(7*offset)),.026*offset,glide)
                pan=(pos-.5)*.92
                if row['operation']=='fill' and kind=='key':
                    gain*=.72+.24*math_sine(i*2.37)
            else:pan=0
        duck(music.buf,t+.026,.06,.127,.29)
        if kind in ('slide','sweep','reverse'):
            clip = effect(kind,(i*3+family)%9)
            onset = t-len(clip)/SR*{'reverse':.95,'slide':.45,'sweep':.06}[kind]
            action.put(onset,clip,.74*gain,pan)
        elif kind in ('win','ping'):
            for j,interval in enumerate((0,2,4,7) if kind=='win' else (4,)):
                note = key(harmony(t)+interval)+12
                action.put(t+.046*j,color_note(note,'felt'),.49*gain,pan)
                action.note(t+.046*j,'glass',note,.55,.25*gain,-pan)
        else:
            action.put(t,effect(kind,(i*3+family)%9),gain,pan)
            if kind in ('tap','key','tick','press','switch'):
                run = run+1 if t-previous<.57 else 0
                previous = t
                n = key(harmony(t)+(0,2,4,7,8,7,4,2)[run%8])+12
                action.put(t,color_note(n,'felt'),gain*(.22 if kind=='tick' else .34),-pan)
    master(music.buf+action.buf,path)
