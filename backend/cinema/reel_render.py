"""Proof-led 1080p edit. Camera moves over decoded application frames, never recreated UI.
The edit preserves its evidence ledger; no source clip or source job is modified."""
from __future__ import annotations
import bisect, functools, io, json, math, os, re, shutil, subprocess, sys, zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from backend.catalog import SCORES

W,H,FPS=1920,1080,30
clamp=lambda a,lo,hi:max(lo,min(hi,a))
def ease(v):
    v=clamp(v,0,1);return v*v*(3-2*v)
def mix(a,b,t):return a+(b-a)*t
def rgba(v):return tuple(int(v[i:i+2],16) for i in (0,2,4))
def color(a,b,t):return tuple(int(mix(x,y,t)) for x,y in zip(a,b))
def clean(s,cap=110):return ' '.join(str(s or '').split())[:cap]
@functools.lru_cache(maxsize=90)
def font(size,weight=False,latin=False):
    root=Path(os.environ.get('SystemRoot','C:/Windows'))/'Fonts'
    for n in (('segoeuib.ttf' if weight else 'segoeui.ttf') if latin else ('msyhbd.ttc' if weight else 'msyh.ttc'),'msyh.ttc','arial.ttf'):
        if (root/n).is_file():return ImageFont.truetype(str(root/n),size)
    raise ValueError('A font with Chinese text coverage is required')
def fit(draw,text,maxw,size,minsize=29,bold=False):
    for k in range(size,minsize-1,-2):
        f=font(k,bold)
        if draw.textlength(text,font=f)<=maxw:return f
    return font(minsize,bold)
def line(draw,xy,s,available,size,fill,bold=False):
    text=clean(s);f=fit(draw,text,available,size,24,bold)
    while len(text)>1 and draw.textlength(text,font=f)>available:text=text[:-2]+'…'
    draw.text(xy,text,font=f,fill=fill,anchor='lm')
def wrap(draw,s,wide,font_,maxlines=2):
    lines=[];cur=''
    for char in clean(s):
        if cur and draw.textlength(cur+char,font=font_)>wide:
            lines.append(cur);cur=''
        cur+=char
    if cur:lines.append(cur)
    if len(lines)>maxlines:
        lines=lines[:maxlines];lines[-1]=lines[-1][:-1]+'…'
    return lines

def palette(j):
    values=j.get('finalPlan',{}).get('studio',{}).get('palette') or []
    accents=[rgba(v.lstrip('#')) for v in values if isinstance(v,str) and re.fullmatch('#?[0-9a-fA-F]{6}',v)]
    return (accents+[(131,187,174),(225,165,112)])[-2:] if not accents else (accents[-1],accents[min(1,len(accents)-1)])

def background(a,b):
    yy,xx=np.mgrid[0:180,0:320]/np.array([180,320])[:,None,None]
    arc=np.exp(-(((xx-.83)/.46)**2+((yy-.18)/.56)**2)*1.3)
    edge=np.exp(-(((xx-.04)/.40)**2+((yy-.95)/.39)**2)*1.5)
    shape=np.stack([12+5*yy+arc*(q*.15)+edge*(t*.07) for q,t in zip(a,b)],axis=-1)
    im=Image.fromarray(np.uint8(shape)).resize((W,H),Image.Resampling.BICUBIC)
    return im

def camera_bounds(row,im,goal,stage,land=False,tight=1.):
    sw,sh=im.size
    point=row['point'];rect=row['effect'] if goal else row['control']
    cx,cy,bw,bh=rect
    if not goal:
        if row['op']=='fill':
            # Large editors span a page; the actual point reveals where writing started.
            cx=clamp(point[0]+min(.105,bw*.25),0,1);cy=clamp(min(cy,point[1]+.04),0,1)
            bw=clamp(bw,.31,.49);bh=min(bh,.17)
        elif row['op'] in ('drag','highlight','ink'):
            bw=clamp(bw,.32,.65);bh=clamp(bh,.2,.53)
        else:cx,cy=point;bw=clamp(bw,.30,.58);bh=clamp(bh,.12,.34)
    else:
        bw=clamp(bw,.34,.80);bh=clamp(bh,.13,.55)
    dw,dh=stage;ratio=dw/dh
    span=max(sw*(bw+.12),sh*(bh+.085)*ratio,sw*.47*tight)
    span=clamp(span,sw*.365,min(sw,sh*ratio))
    if land:span=min(min(sw,sh*ratio),span*1.10)
    h=span/ratio;cx=clamp(cx*sw,span/2,sw-span/2);cy=clamp(cy*sh,h/2,sh-h/2)
    return (cx-span/2,cy-h/2,cx+span/2,cy+h/2)

class Clip:
    def __init__(self,folder,row):
        self.row=row;self.z=zipfile.ZipFile(folder/row['file']);self.last=(-1,None)
    def close(self):self.z.close()
    def get(self,position):
        a,b=self.row.get('sourceRange',(0.,1.))
        position=a+(b-a)*clamp(position,0,1)
        idx=clamp(bisect.bisect_right(self.row['times'],position+1e-8)-1,0,len(self.row['times'])-1)
        if idx!=self.last[0]:
            with Image.open(io.BytesIO(self.z.read(str(idx)+'.jpg'))) as raw:
                if raw.width*raw.height>2700000 or min(raw.size)<100:raise ValueError('Unsupported frame dimensions')
                self.last=(idx,raw.convert('RGB'))
        return self.last[1],idx

def choose_caption(r,prefix,language):
    text=clean(r.get('purpose', ''))
    if not text:return clean(r.get('label') or r.get('op') or prefix)
    # A commissioning memo can be longer than a caption. Keep only the first
    # clause, never splice words to suggest an action not present in the footage.
    head=re.split('[，。；;：]',text)[0].strip()
    if 4<=len(head)<=30:return head
    return text


def native_story_durations(rows,bpm,fps):
    """Frame budgets follow actual setup actions, outcome length and score beats."""
    import re
    if not 2<=len(rows)<=3:return None
    from backend.cinema.launch_cut import select as launch_cut
    if launch:=launch_cut(rows,fps):return launch
    if len(rows)==2 and all(r.get('resultKind')=='native-palette' for r in rows):
        before,after=(max(.6,min(3.5,float(r['sourceClock']['recordedSeconds']))) for r in rows)
        return 'native-chromatic-two-step',[round(t*fps) for t in (2.18,4.25+.25*before,5.05+.23*after,4.0)]
    beat=60.0/max(60.,min(170.,float(bpm or 108)))
    snap=lambda seconds,quantum=.5:round(seconds/(beat*quantum))*(beat*quantum)
    def observed_values(r):
        return [str(x.get('probe','')) for x in r.get('actions',[]) if x.get('op')=='fill']
    chromatic=all(any(re.fullmatch(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?',v) for v in observed_values(r)) for r in rows)
    numeric=all(any(re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?',v) for v in observed_values(r)) for r in rows)
    spoken_title = any(len(str(r.get('after','')))>26 for r in rows)
    from backend.cinema.launch_art import counter_journey
    counter=counter_journey(rows)
    timed=all(r.get('resultKind')=='native-timer' and r.get('op')=='timer_transport' for r in rows)
    if timed:
        spans=[float(r['sourceClock']['recordedSeconds']) for r in rows]
        secs=[1.80,*[max(4.75,sp+1.73) for sp in spans],3.65]
        if sum(secs)<15.45:secs[2]+=15.45-sum(secs)
        return 'observed-clock-transport',[round(x*fps) for x in secs]
    family='proven-item-count' if counter else 'chromatic-reveal' if chromatic else 'instrument-setting' if numeric else 'object-journey'
    seconds=[snap(1.55 if chromatic else 2.05 if numeric else 2.5 if counter else 2.25)]
    for i,r in enumerate(rows):
        chain=r.get('actions') or []; setups=min(3,sum(bool(a.get('setupOnly')) for a in chain));args=r.get('sourceClock') or {}
        observed=max(.25,min(3.7,float(args.get('recordedSeconds',1.))))
        words=min(1.3,len(str(r.get('after','')))/75.)
        base=3.75 if counter else 3.9 if chromatic else 4.25 if numeric else 4.45
        aim=base+.72*setups+.32*observed+.58*words+(0.66 if i==len(rows)-1 else 0.)
        seconds.append(snap(min(7.7,max(3.7,aim))))
    seconds.append(snap(3.20 if counter else 2.75 if chromatic else 3.65 if numeric else 3.15+.65*spoken_title))
    floor=15.45 if not spoken_title else 16.2
    if sum(seconds)<floor:seconds[-2]+=snap(floor-sum(seconds)+.12)
    frames=[max(1,round(t*fps)) for t in seconds]
    if sum(frames)<15*fps:frames[-1]+=15*fps-sum(frames)
    return family,frames


def edit(j,intent,rows,*,video_only=False):
    n=len(rows);first='setup';last='result'
    theme=j.get('finalPlan',{}).get('studio',{});sig=clean(j['request']['repo'].split('/')[-1],40)
    opener=clean(intent.get('opening') or j['finalPlan'].get('hook') or sig)
    ending=clean(intent.get('ending') or j['finalPlan'].get('closing') or rows[-1]['purpose'])
    from backend.cinema.native_lens import scene_type
    style=scene_type(rows[0])
    if style=='paper':at=(2.0,3.90,3.40,4.85,2.8)
    elif style=='shape':at=(1.30,4.20,3.12,4.70,2.56)
    else:at=(1.65,3.68,3.66,4.80,2.34)
    seg=[dict(role='hook',row=len(rows)-1,frames=round(at[0]*FPS),text=opener)]
    for i,row in enumerate(rows):
        secs=at[1] if i==0 else at[3] if i==n-1 else at[2]
        if n==2:secs+=1.55
        seg.append(dict(role=last if i==n-1 else first if not i else 'turn',row=i,frames=round(secs*FPS),text=choose_caption(row,'','')))
    seg.append(dict(role='end',row=n-1,frames=round(at[4]*FPS),text=ending))
    chosen_timing=native_story_durations(rows,j['finalPlan'].get('bpm',100),FPS) if j.get('nativeProduction') else None
    if n==1 and j.get('nativeProduction') and j.get('completeWorkflow'):
        raw=max(.75,min(12.,float(rows[0]['sourceClock']['recordedSeconds'])))
        settings=sum(q.get('setupOnly') is True for q in rows[0]['actions'])
        sequential=max(7.56,min(17.,raw*.85+3.+min(4,settings)*.6))
        from backend.cinema.complete_workflow_lens import full_state,record_input_binding
        record=record_input_binding(rows[0]) if video_only else None
        if video_only and rows[0].get("noteSidebarCamera") and not j.get("filmDirection"):
            chosen_timing=("native-note-sidebar-readback",[round(1.1*FPS),357,round(2.03*FPS)])
            seg[-1]["nativeHoldFrames"]=round(1.85*FPS)
        elif record:
            # Spend the removed opening/ending hold on the proved title and save.
            chosen_timing=('single-complete-native-workflow',[round(1.07*FPS),round(9.56*FPS),round(4.40*FPS)])
            seg[1]['originalRecordInput']=record
            seg[-1]['nativeHoldFrames']=round(3.63*FPS)
        elif not settings and rows[0].get('resultKind')=='native-typing-completion':
            # Establish the practice quickly, but show the actual clock and
            # keystrokes at their original speed rather than implying a score.
            typing_span=float(rows[0]['sourceClock']['recordedSeconds'])
            motion=typing_span+1.93
            close=max(3.62,15.13-1.23-motion)
            chosen_timing=('native-typing-real-time',[round(1.23*FPS),round(motion*FPS),round(close*FPS)])
            seg[-1]['nativeHoldFrames']=round((close-.66)*FPS)
        elif not settings and full_state(rows[0]):
            chosen_timing=('single-complete-native-workflow',[round(1.10*FPS),round(7.40*FPS),round(6.53*FPS)])
            seg[-1]['nativeHoldFrames']=round(5.44*FPS)
        else:
            chosen_timing=('single-complete-native-workflow',
                           [round(2.03*FPS),round(sequential*FPS),round(5.42*FPS)])
            seg[-1]['nativeHoldFrames']=round((5.42-.94)*FPS)
    if chosen_timing:
        rhythm,counts=chosen_timing
        for s,count in zip(seg,counts):s.update(frames=count,visibleStoryPacing=rhythm)
    from backend.cinema.linked_native_lens import select as linked_select,tighten as linked_tighten,verified_frame
    if video_only and j.get("nativeProduction") and (family:=linked_select(rows)):
        linked_tighten(seg,family,FPS)
    if video_only and j.get("nativeProduction") and j.get("filmDirection"):
        # An approved existing soundtrack has its own clock; do not re-time it here.
        from backend.film_direction import apply_timing
        apply_timing(seg,j["filmDirection"],FPS)
    pos=0
    for s in seg:
        s.update(start=pos/FPS,end=(pos+s['frames'])/FPS);pos+=s['frames']
        if j.get('nativeProduction') and s['role'] not in ('hook','end'):
            from backend.cinema.action_clock import markers
            s['actionClock']=markers(rows[s['row']],s,j['finalPlan'].get('bpm',100),FPS,video_only=video_only)
            if s.get("linkedNativeReveal"):
                first=verified_frame(rows[s["row"]],s)
                if first is None:raise ValueError("Linked original result has no readable first-frame and hold coverage")
                s["firstVerifiedEncodedFrame"]=first
    return seg, sig, opener, ending, theme

def _native_decode_windows(segment):
    """Ordinary result witnesses are mandatory even with exact sidebar anchors."""
    mark=segment.get("actionClock") or {}
    if mark.get("sidebarProofFrames"):
        reveal,locked=mark["revealFrame"],mark["lockedFrame"]
        first,second=reveal+3,locked
        if not 0<reveal<first<second<segment["frames"]:
            raise ValueError("Sidebar action has no two stable result decode windows")
        return first,second
    return round(segment["frames"]*.78),round(segment["frames"]*.94)


def _encoder_args(ffmpeg,work,duration,*,video_only):
    cmd=[ffmpeg,'-hide_banner','-loglevel','error','-nostdin','-y','-f','rawvideo','-pix_fmt','rgb24','-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0']
    if video_only:
        cmd+=['-map','0:v:0','-an']
    else:
        cmd+=['-i',str(work/'score.wav'),'-map','0:v:0','-map','1:a:0']
    cmd+=['-c:v','libx264','-threads','2','-preset','veryfast','-tune','zerolatency','-x264-params','rc-lookahead=0:sync-lookahead=0:bframes=0','-crf','18','-pix_fmt','yuv420p']
    if not video_only:cmd+=['-c:a','aac','-b:a','192k']
    return cmd+['-movflags','+faststart','-t',f'{duration:.8f}',str(work/'film.mp4')]


def render(work,folder,j,intent,rows,tool,min_free,*,recut_audio=None,video_only=False):
    if video_only and recut_audio is not None:raise ValueError('Video-only output cannot accept an audio source')
    segments,product,opener,ending,theme=edit(j,intent,rows,video_only=video_only)
    frames=sum(s['frames'] for s in segments);duration=frames/FPS
    primary,secondary=palette(j);ink=(239,240,234);muted=(168,176,177)
    soundtrack=j.get('finalPlan',{}).get('soundtrack')
    if not video_only and soundtrack not in SCORES:raise ValueError('Unknown project score')
    from backend.cinema.launch_cut import KINDS as LAUNCH_KINDS
    launch=segments[0].get('visibleStoryPacing') in LAUNCH_KINDS
    audio_edit=None
    if video_only:
        soundtrack=None
        score={'events':[]}
    elif recut_audio is not None:
        from backend.cinema.authorized_audio_retime import render_existing
        audio_edit=render_existing(tool('ffmpeg'),recut_audio,segments,work/'score.wav')
        soundtrack='approved-local-track-retimed'
        score={'events':audio_edit['cues']}
    else:
        score=dict(soundtrack=soundtrack,bpm=j['finalPlan'].get('bpm') or SCORES[soundtrack]['bpm'],studio={'arrangement':theme.get('arrangement','chamber')},
          shots=[dict(start=s['start'],end=s['end'],role='peak' if s['role']=='result' else s['role'],
                       energy=.7 if s['role']=='result' else .5,
                       device='screen') for s in segments],
          events=[dict(time=(s.get('actionClock') or {}).get('actionSec',s['start']+.23*(s['end']-s['start'])),action='key' if rows[s['row']]['op'] in ('fill','enter','fill_markup','fill_native_markup','shadow_step') else 'tap',gain=.30) for s in segments[1:-1] if rows[s['row']].get('mediaSource')!='operator_recording_matched_to_verified_step'])
        if j.get('nativeProduction'):
            from backend.cinema.action_clock import position
            from backend.cinema.brush_sound import cue as brush_cue
            evidence_cues={}
            for s in segments[1:-1]:
                r=rows[s['row']];mark=s.get('actionClock')
                if not mark or r.get('op') not in ('ink','drag') or r.get('mediaSource')=='operator_recording_matched_to_verified_step':continue
                look=Clip(folder,r)
                try:sc=brush_cue(look,r,s,position,FPS)
                finally:look.close()
                if sc.get('friction') and sc.get('harmony'):
                    evidence_cues[s['row']]=sc
                if r.get('op')=='ink' or s['row'] in evidence_cues:
                    # An audible mouse click is not a brush movement. This project
                    # did not provide original audio; add nothing if motion was unclear.
                    score['events']=[e for e in score['events'] if abs(e['time']-mark['actionSec'])>.001]
            if evidence_cues:
                score['studio']['arrangement']='tactile'
                score['sourceMotionPunctuated']=True
                for v in evidence_cues.values():score['events']+=list(v.values())
            reveals=[s for s in segments if s.get('actionClock') and rows[s['row']].get('mediaSource')!='operator_recording_matched_to_verified_step']
            if reveals:
                score["nativePeakSec"]=reveals[-1]["actionClock"]["resultSec"]
                for s in reveals:
                    for cue in s["actionClock"].get("nativeSetupCues",[]):
                        if cue["op"]!="fill":continue
                        score["events"].append(dict(time=cue["time"],action="key",gain=.13,
                                                 basis="editorial typing accent anchored to real recorded input frame"))
                for i,s in enumerate(reveals):
                    if s['row'] in evidence_cues or rows[s['row']].get('op')=='ink':continue
                    if rows[s['row']].get('resultKind')=='native-raster':
                        if i==len(reveals)-1:
                            score['events'].append(dict(time=s['actionClock']['resultSec'],action='ping',gain=.165,
                                                        basis='native image result after the recorded adjustment'))
                        continue
                    # A restrained editorial accent, not a success/win claim about the application.
                    score['events'].append(dict(time=s['actionClock']['resultSec'],action='drop' if i==len(reveals)-1 else 'ping',gain=.235 if i==len(reveals)-1 else .145,basis='first stable original result in encoded timeline'))
                score['events'].sort(key=lambda e:e['time'])
        # Run the score in its own process. The previous sampled-instrument cache
        # must be released before frames are decoded or the encoder is started.
        (work/'score-plan.json').write_text(json.dumps(dict(plan=score,duration=duration)),encoding='utf8')
        subprocess.run([sys.executable,'-B','-S','-m','backend.reel_audio',str(work)],check=True,timeout=70,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    ff=_encoder_args(tool('ffmpeg'),work,duration,video_only=video_only)
    from backend.cinema.native_lens import Director
    clips=[Clip(folder,r) for r in rows];contact=[];poster=None;frame_count=0
    director=Director(j,intent,clips,rows,primary,secondary,video_only=video_only)
    compact_hook=director.compact_opening_frames(segments[0])
    native_checks=[]
    segments[0]['text']=director.hook
    if director.readout_question:
        segments[0].update(row=0,text='Change one input. What happens to the result?')
    elif director.readout_design:
        segments[0].update(row=0,text='Original workspace before the first recorded example')
    elif director.palette_design:
        segments[0].update(row=0,text='Original palette workspace before generating colors')
    elif director.single_ending:
        opening_text=('Verified result preview, then original workspace before the recorded action'
                      if compact_hook else 'Original workspace before any recorded action')
        segments[0].update(row=0,text=opening_text)
    elif (director.compare or {}).get('kind')=='native-shadow-translation':
        segments[0].update(row=0,text='Original shadow workspace and native control')
        segments[-1].update(text='Two original shadow directions with both original CSS outputs')
    elif segments[0].get("linkedNativeReveal"):
        segments[0].update(row=0,text="Original workspace before the verified linked operations")
    elif director.default_hook:
        segments[0].update(row=0,text='Verified result preview, then original operation')
    elif director.native and not director.compare and not director.art.get('journey') and not director.art.get('ink'):
        segments[0].update(row=0,text='Original application before the recorded operation')
    def frame(s,k,num):
        nonlocal poster
        visual=director.frame(s,k)
        current=rows[s["row"]]
        if (director.map_overlay or {}).get("kind")=="record-original-input":
            clock=s["actionClock"]; detail=director.map_overlay
            phase=detail["phase"]
            when=clock["recordInputFirstFrame"]+round(.48*FPS) if phase=="input" else clock["recordCommitWitnessFrame"]
            if k==when:
                from backend.cinema.frame_check import capture_reference
                witness=dict(current,resultROI=detail["roi"],after="",resultKind="native-record-"+phase+"-control",resultIsLiteralText=False)
                q=capture_reference(work,clips[s["row"]],director.last_map,witness,frame_count,num,require_intact=True)
                if phase=="input" and q["sourceIndex"]!=clock["recordInputSourceIndex"]:
                    raise ValueError("The input witness did not decode from the held before-save original")
                q["verificationRole"]="record-original-input-before-save" if phase=="input" else "record-original-save-control-before-result"
                native_checks.append(q)
        if (director.map_overlay or {}).get("kind")=="record-first-result":
            clock=s["actionClock"]
            for name,key in (("first-original-result",clock["revealFrame"]),("original-result-held",clock["revealFrame"]+round(1.2*FPS))):
                if k==key:
                    from backend.cinema.frame_check import capture_reference
                    q=capture_reference(work,clips[s["row"]],director.last_map,current,frame_count,num,require_intact=True)
                    q["verificationRole"]="record-"+name
                    native_checks.append(q)
                    from backend.cinema.complete_workflow_lens import series_reveal_witnesses
                    for role,roi in series_reveal_witnesses(current).items():
                        slot="svg-reveal-name" if role=="svg-series-name" else "svg-reveal-trace"
                        witness=dict(current,resultROI=roi,after="",resultKind="native-"+role,resultIsLiteralText=False)
                        detail=capture_reference(work,clips[s["row"]],director.last_map,witness,frame_count,num,
                                                 referenceSlot=slot,require_intact=True)
                        detail["verificationRole"]=slot+"-"+name
                        native_checks.append(detail)
        if s["role"] not in ("hook","end") and current.get("resultKind")=="native-rich-heading-preview":
            from backend.cinema.complete_workflow_lens import rich_heading_bounds
            from backend.cinema.frame_check import capture_reference
            clock=s.get("actionClock") or {}
            writes=[q["frame"] for q in (clock.get("nativeSetupCues") or ()) if q.get("op")=="fill"]
            reveal=clock.get("revealFrame")
            if len(writes)!=1 or type(reveal) is not int or not 0<=writes[0]<reveal<s["frames"]-1:
                raise ValueError("Unverified native heading edit/preview timeline")
            for key,at in (("type",writes[0]+1),("preview",reveal+1)):
                if k==at:
                    actual=rich_heading_bounds(current)
                    if not actual:raise ValueError("Original heading scope missing at its action")
                    ref=dict(current,resultROI=actual[0],resultKind="native-rich-heading-preserved-action-view",
                             after="",resultIsLiteralText=False)
                    q=capture_reference(work,clips[s["row"]],director.last_map,ref,frame_count,num,require_intact=True)
                    q["verificationRole"]="rich-heading-complete-action-view-"+key
                    native_checks.append(q)
        if (s["role"]=="hook" and s.get("linkedNativeReveal")=="native-interval-chart" and k==round(s["frames"]*.67)):
            from backend.cinema.frame_check import capture_layer
            from types import SimpleNamespace
            m=director.map_overlay or {};layers=m.get("layers",[])
            if (m.get("kind")!="original-before-action-on-light-field" or len(layers)!=1 or
                layers[0].get("sourceFrame")!=rows[0]["sourceFrames"][0] or not layers[0].get("sourceControlROI")):
                raise ValueError("The linked opening must use the original starting workspace")
            row=dict(rows[0],resultROI=layers[0]["sourceControlROI"],after="",resultKind="native-opening-control",resultIsLiteralText=False)
            q=capture_layer(work,SimpleNamespace(get=lambda _:clips[0].get(0)),layers[0],row,frame_count,num,0)
            q["verificationRole"]="linked-opening-baseline"
            native_checks.append(q)
        if (first:=s.get("firstVerifiedEncodedFrame")) is not None:
            from backend.cinema.linked_native_lens import HOLD_FRAMES,details
            if k in (first,first+HOLD_FRAMES):
                from backend.cinema.frame_check import capture_reference
                role="reveal" if k==first else "held"
                witnesses={"linked-main":current["resultROI"],**details(current)}
                for slot,roi in witnesses.items():
                    row=current if slot=="linked-main" else dict(current,resultROI=roi,after="",resultKind=slot,resultIsLiteralText=False)
                    q=capture_reference(work,clips[s["row"]],director.last_map,row,frame_count,num,referenceSlot=slot,require_intact=True)
                    if q["sourceIndex"]<current["firstVerifiedSourceFrame"]:
                        raise ValueError("The edited reveal shows an earlier than verified original frame")
                    q["verificationRole"]=slot+"-"+role
                    native_checks.append(q)
        sb=(s.get("actionClock") or {}).get("sidebarProofFrames") or {}
        if sb and k in (sb["beforeSave"],sb["saved"],sb["reopened"],sb["result"]):
            from backend.cinema.frame_check import capture_reference
            q=current["noteSidebarCamera"]
            saved=next(w["roi"] for w in current["singleNativeWitnesses"] if w["role"]=="saved-sidebar-title")
            role,area=next((role,area) for role,area in zip(sb,(q["controls"][2],saved,saved,current["resultROI"]))
                           if k==sb[role])
            ref=current if role=="result" else dict(current,resultROI=area,after="",resultKind="native-sidebar-"+role,resultIsLiteralText=False)
            shot=capture_reference(work,clips[s["row"]],director.last_map,ref,frame_count,num,require_intact=True)
            if shot["sourceIndex"]!=q["indices"][list(sb).index(role)]:raise ValueError("Sidebar camera showed the wrong original frame")
            shot["verificationRole"]="note-sidebar-exact-"+role;native_checks.append(shot)
        if s['role'] not in ('hook','end') and rows[s['row']].get('resultROI') and k in _native_decode_windows(s):
            from backend.cinema.frame_check import capture_reference
            ordinary=capture_reference(work,clips[s["row"]],director.last_map,current,frame_count,num,require_intact=bool(sb))
            if sb and ordinary["sourceIndex"]<current["noteSidebarCamera"]["indices"][3]:
                raise ValueError("Sidebar ordinary result witness preceded the first verified original")
            native_checks.append(ordinary)
            if director.readout_design:
                i=s["row"]
                label=director.readout_design["labelROIs"][i]
                named=dict(rows[i],resultROI=label,after='',resultKind='native-readout-associated-label',resultIsLiteralText=False)
                q=capture_reference(work,clips[i],director.last_map,named,frame_count,num,identity=True)
                q["verificationRole"]=f'readout-original-action-label-{i+1}';native_checks.append(q)
                secondary=director.readout_design.get("secondary")
                if secondary and k==round(s['frames']*.94):
                    verb,metric,metric_label=secondary[i]
                    for kind,detail,value in (("value",metric,verb),("label",metric_label,"")):
                        row=dict(rows[i],resultROI=detail,after=value,resultKind="native-characters-"+kind,
                                 resultIsLiteralText=kind=="value")
                        q=capture_reference(work,clips[i],director.last_map,row,frame_count,num,
                                            referenceSlot="metric-characters-"+kind)
                        q["verificationRole"]=f"secondary-metric-action-{i+1}-{kind}";native_checks.append(q)
            identity=((director.art or {}).get("journey") or {}).get("identityROI")
            if identity and s["role"]=="result" and s["row"]==len(rows)-1 and k==round(s["frames"]*.94):
                full=dict(rows[-1],resultROI=identity,resultKind="same-named-object-row",resultIsLiteralText=False)
                q=capture_reference(work,clips[-1],director.last_map,full,frame_count,num,identity=True)
                q["verificationRole"]="same-named-object-at-result";native_checks.append(q)
        m=director.map_overlay or {}
        if director.readout_design and s['role'] in ('hook','end') and k in (round(s['frames']*.24),round(s['frames']*.84)):
            from backend.cinema.frame_check import capture_layer
            from types import SimpleNamespace
            layers=m.get('layers',[])
            side=s['role']=='hook';i=0 if side else 1
            target=rows[i]
            native_index=target['sourceFrames'][0 if side else 1]
            if (m.get('kind')!=('native-readout-original-opening' if side else 'native-readout-original-ending') or
                len(layers)!=1 or layers[0].get('sourceFrame')!=native_index or layers[0].get('row')!=i):
                raise ValueError('Numerical lens lost its original source boundary')
            source=(SimpleNamespace(get=lambda u:clips[0].get(0)) if side else clips[i])
            if side:
                roi=m.get('sourceNativeContextROI')
                if not roi:raise ValueError('Numerical opening lost original context')
                target=dict(target,resultROI=roi,after='',resultKind='native-readout-pre-action',resultIsLiteralText=False)
            q=capture_layer(work,source,layers[0],target,frame_count,num,0)
            q['verificationRole']='readout-original-before' if side else 'readout-original-result';native_checks.append(q)
            if side and director.readout_question:
                if m.get("mode")!=director.readout_question["mode"]:
                    raise ValueError("Native question lost its scoped original opening")
                for ordinal,key,region in ((1,"controlLayer","controlROI"),(2,"labelLayer","labelROI")):
                    layer=m.get(key)
                    if (not layer or layer.get("row")!=0 or layer.get("sourceFrame")!=native_index or
                            tuple(layer.get("targetRect",()))!=tuple(layers[0]["targetRect"])):
                        raise ValueError("Native question lost a grounded region mapping")
                    # The authored caption lives strictly outside the certified photograph.
                    cap=m.get("captionRect"); x,y,w,h=layer["targetRect"]
                    if not cap or cap[1]<y+h:raise ValueError("Editorial text intersected the native work area")
                    tile=dict(target,resultROI=director.readout_question[region],after='',
                              resultKind='native-before-'+region,resultIsLiteralText=False)
                    q=capture_layer(work,source,layer,tile,frame_count,num,ordinal)
                    q['verificationRole']='readout-question-original-'+key;native_checks.append(q)
            if not side:
                label=m.get('labelLayer') or m.get('identityLayer')
                label_roi=director.readout_design["labelROIs"][i]
                if not label or not label_roi or label.get('row')!=1:
                    raise ValueError('Numerical ending lost its associated native label')
                named=dict(target,resultROI=label_roi,after='',resultKind='native-readout-associated-label',resultIsLiteralText=False)
                q=capture_layer(work,source,label,named,frame_count,num,1)
                q['verificationRole']='readout-original-end-label';native_checks.append(q)
                secondary=director.readout_design.get("secondary")
                if secondary:
                    verb,metric,metric_label=secondary[1]
                    for ordinal,key,region,sample,kind in ((2,"secondaryValueLayer",metric,verb,"value"),
                                                               (3,"secondaryLabelLayer",metric_label,"","label")):
                        witness=m.get(key)
                        if not witness or witness.get("row")!=1:raise ValueError("Secondary original statistic left the ending")
                        row=dict(target,resultROI=region,after=sample,resultKind="native-characters-"+kind,
                                 resultIsLiteralText=kind=="value")
                        q=capture_layer(work,source,witness,row,frame_count,num,ordinal)
                        q["verificationRole"]="secondary-metric-ending-"+kind;native_checks.append(q)
        if director.palette_design and s['role'] in ('hook','end') and k in (round(s['frames']*.24),round(s['frames']*.84)):
            from backend.cinema.frame_check import capture_layer
            from types import SimpleNamespace
            layers=m.get('layers',[])
            side=s['role']=='hook';i=0 if side else 1
            target=rows[i]
            native_index=target['sourceFrames'][0 if side else 1]
            if (m.get('kind')!=('native-palette-original-opening' if side else 'native-palette-original-ending') or
                    len(layers)!=1 or layers[0].get('sourceFrame')!=native_index or layers[0].get('row')!=i):
                raise ValueError('Palette lens lost its original source boundary')
            source=(SimpleNamespace(get=lambda u:clips[0].get(0)) if side else clips[i])
            if side:
                roi=m.get('sourceNativeContextROI')
                if not roi:raise ValueError('Palette opening lost original context')
                target=dict(target,resultROI=roi,after='',resultKind='native-palette-pre-action',resultIsLiteralText=False)
            q=capture_layer(work,source,layers[0],target,frame_count,num,0)
            q['verificationRole']='palette-original-before' if side else 'palette-original-result'
            native_checks.append(q)
            if not side:
                label=m.get('identityLayer')
                original_ink=target.get('surface',{}).get('labelROI')
                if not label or not original_ink or label.get('row')!=1:
                    raise ValueError('Palette ending lost its original hex readout')
                ink=dict(target,resultROI=original_ink,after='',resultKind='native-palette-exact-hex-layout',resultIsLiteralText=False)
                q=capture_layer(work,source,label,ink,frame_count,num,1)
                q['verificationRole']='palette-original-visible-hex';native_checks.append(q)
        baseline_marks=(tuple(compact_hook+round((s['frames']-compact_hook-1)*x) for x in (.33,.78))
                        if compact_hook else (round(s['frames']*.22),round(s['frames']*.56)))
        if s['role']=='hook' and j.get('completeWorkflow') and k in baseline_marks:
            from backend.cinema.frame_check import capture_layer
            from types import SimpleNamespace
            layers=m.get('layers',[])
            roi=m.get('sourceNativeContextROI')
            if (m.get('kind')!='native-complete-workflow-opening' or m.get('sourceRole')!='original-pre-action' or
                    len(layers)!=1 or layers[0].get('row')!=0 or not roi or
                    m.get('sourceFrame')!=rows[0]['sourceFrames'][0] or layers[0].get('sourceFrame')!=rows[0]['sourceFrames'][0]):
                raise ValueError('The opening must establish the actual pre-action workspace')
            ref=dict(rows[0],resultROI=roi,resultKind='native-pre-action-context',after='',resultIsLiteralText=False)
            q=capture_layer(work,SimpleNamespace(get=lambda u:clips[0].get(0)),layers[0],ref,frame_count,num,0)
            q['verificationRole']='single-complete-workflow-original-baseline';native_checks.append(q)
        hold=s.get('nativeHoldFrames',s['frames'])
        if s['role']=='end' and j.get('completeWorkflow') and k in (round(hold*.13),s['frames']-1):
            from backend.cinema.frame_check import capture_layer
            layers=m.get('layers',[])
            if m.get('kind')!='native-complete-workflow-ending' or not m.get('qualifiedForDecode') or len(layers)!=1 or layers[0].get('row')!=0:
                raise ValueError('The ending must retain the authentic verified result')
            q=capture_layer(work,clips[0],layers[0],rows[0],frame_count,num,0)
            q['verificationRole']='single-complete-workflow-original-result';native_checks.append(q)
            for ordinal,w in enumerate(rows[0].get('singleNativeWitnesses',[]),1):
                role=w['role'];layer=(m.get('witnessLayers') or {}).get(role)
                if not layer or layer.get('literalText') is not w['literalText'] or layer.get('value')!=w['value']:
                    raise ValueError('The ending lost a required original outcome label or value')
                ref=dict(rows[0],resultROI=w['roi'],after=w['value'],resultKind='native-'+role,
                         resultIsLiteralText=w['literalText'])
                if role in ('palette-native-colors','palette-labels'):
                    is_color=role=='palette-native-colors'
                    ref['requiredNativeSubregions']=[dict(roi=a['colorROI' if is_color else 'labelROI'],
                                                          kind='color' if is_color else 'label',hex=a['hex'])
                                                     for a in rows[0]['surface']['swatchWitnesses']]
                check=capture_layer(work,clips[0],layer,ref,frame_count,num,ordinal)
                check['verificationRole']='single-native-'+role
                native_checks.append(check)
            baseline=m.get('originalContrastBefore')
            if baseline:
                from types import SimpleNamespace
                ref=dict(rows[0],resultIsLiteralText=False,after='',resultKind='native-comparison-original-before')
                qb=capture_layer(work,SimpleNamespace(get=lambda p:clips[0].get(0)),baseline,ref,frame_count,num,7)
                qb['verificationRole']='single-complete-original-comparison-before';native_checks.append(qb)
        preview_mark=(compact_hook//2 if compact_hook else min(round(s['frames']*.64),round(FPS*1.1)))
        if s['role']=='hook' and m.get('kind')=='native-default-result-preview' and k==preview_mark:
            from backend.cinema.frame_check import capture_layer
            layers=m.get('layers',[])
            if not m.get('qualifiedForDecode') or len(layers)!=1 or layers[0].get('row')!=0:
                raise ValueError('The teaser must retain the verified original result')
            q=capture_layer(work,clips[0],layers[0],rows[0],frame_count,num,0)
            q['verificationRole']='default-opening-original-result';native_checks.append(q)
        if s['role']=='hook' and m.get('kind')=='native-raster-color-opening' and k==round(s['frames']*.75):
            from backend.cinema.frame_check import capture_layer
            layers=m.get('layers',[])
            if not m.get('qualifiedForDecode') or len(layers)!=1 or layers[0].get('row')!=0:
                raise ValueError('Raster opening must keep its genuine imported color region')
            q=capture_layer(work,clips[0],layers[0],rows[0],frame_count,num,0)
            q['verificationRole']='raster-opening-original-color';native_checks.append(q)
        if s['role']=='hook' and m.get('kind')=='native-calendar-opening' and k==round(s['frames']*.75):
            from backend.cinema.frame_check import capture_layer
            from types import SimpleNamespace
            layers=m.get('layers',[])
            if not m.get('qualifiedForDecode') or len(layers)!=1:raise ValueError('Calendar opening must keep the authentic original day')
            layer=layers[0]
            if layer.get('row')!=0 or layer.get('sourceSample')!=0:raise ValueError('Calendar baseline must use the first recorded grid')
            reference=dict(rows[0],resultROI=layer['sourceControlROI'],after='',resultIsLiteralText=False)
            anchor=SimpleNamespace(get=lambda _position:clips[0].get(0))
            q=capture_layer(work,anchor,layer,reference,frame_count,num,0)
            q['verificationRole']='calendar-opening-original-day';native_checks.append(q)
        if s['role']=='hook' and m.get('kind')=='native-quiz-start' and k==round(s['frames']*.75):
            from backend.cinema.frame_check import capture_layer
            from types import SimpleNamespace
            layers=m.get('layers',[])
            if not m.get('qualifiedForDecode') or len(layers)!=1:raise ValueError('Quiz opening must keep its original Start control')
            layer=layers[0]
            if layer.get('row')!=0 or layer.get('sourceSample')!=0:raise ValueError('Quiz start must use the true original opening')
            reference=dict(rows[0],resultROI=layer['sourceControlROI'],after='',resultIsLiteralText=False)
            anchor=SimpleNamespace(get=lambda _position:clips[0].get(0))
            q=capture_layer(work,anchor,layer,reference,frame_count,num,0)
            q['verificationRole']='quiz-opening-original-start';native_checks.append(q)
        if s['role']=='hook' and m.get('kind')=='native-unstarted-timer' and k==round(s['frames']*.75):
            from backend.cinema.frame_check import capture_layer
            layers=m.get('layers',[])
            if not m.get('qualifiedForDecode') or len(layers)!=1:raise ValueError('Timer opening has no verifiable original clock')
            layer=layers[0]
            if layer.get('sourceSample')!=0 or layer.get('row')!=0:raise ValueError('Timer opening did not use the original baseline')
            reference=dict(rows[0],resultROI=layer['sourceResultROI'],after='',resultIsLiteralText=False)
            from types import SimpleNamespace
            anchor=SimpleNamespace(get=lambda _position:clips[0].get(0))
            q=capture_layer(work,anchor,layer,reference,frame_count,num,0)
            q['verificationRole']='timer-opening-native-baseline';native_checks.append(q)
        shadow=(director.compare or {}).get('kind')=='native-shadow-translation'
        if shadow and s['role']=='hook' and k==round(s['frames']*.75):
            from backend.cinema.frame_check import capture_layer
            from types import SimpleNamespace
            layers=m.get('layers',[])
            if not m.get('qualifiedForDecode') or m.get('kind')!='original-shadow-workspace' or len(layers)!=1:
                raise ValueError('Opening lost the native pre-adjustment shadow workspace')
            l=layers[0];r=rows[0]
            if l.get('row')!=0 or l.get('sourceFrame')!=r['sourceFrames'][0]:
                raise ValueError('Shadow opening did not use the original baseline')
            ref=dict(r,resultROI=l['sourceResultROI'],after='',resultIsLiteralText=False)
            q=capture_layer(work,SimpleNamespace(get=lambda p:clips[0].get(0)),l,ref,frame_count,num,0)
            q['verificationRole']='shadow-native-original-baseline';native_checks.append(q)
        if shadow and s['role']=='end' and k in (round(s['frames']*.80),round(s['frames']*.94)):
            from backend.cinema.frame_check import capture_layer
            layers=m.get('layers',[])
            if not m.get('qualifiedForDecode') or m.get('kind')!='original-shadow-results-pair' or len(layers)!=4:
                raise ValueError('Closing lost the two original shadows or their own CSS')
            for slot,l in enumerate(layers):
                side=slot//2;mode=('preview','css')[slot%2];row=rows[side]
                exact=director.compare['views'][side]
                roi=exact['nativePaint' if mode=='preview' else 'nativeCSS']
                value=exact['css'] if mode=='css' else ''
                if l.get('row')!=side or l.get('sourceFrame')!=row['sourceFrames'][1] or l.get('role')!='shadow-'+mode:
                    raise ValueError('Shadow CSS or picture was substituted or moved between states')
                ref=dict(row,resultROI=roi,after=value,resultIsLiteralText=mode=='css',resultKind='shadow-native-'+mode)
                q=capture_layer(work,clips[side],l,ref,frame_count,num,slot)
                q['verificationRole']=f'shadow-native-{mode}-{side+1}';native_checks.append(q)
        if s['role']=='end' and director.compare and not shadow and k in (round(s['frames']*.80),round(s['frames']*.94)):
            m=director.map_overlay or {}
            if not m.get('qualifiedForDecode') or len(m.get('layers',[]))!=2:raise ValueError('Comparison did not preserve both true outcomes')
            from backend.cinema.frame_check import capture_layer
            for side,layer in enumerate(m['layers']):
                ri=layer.get('row')
                if (director.compare or {}).get('kind')=='native-timer-transport':
                    from types import SimpleNamespace
                    if m.get('kind')!='native-timer-before-and-held' or ri not in (0,1) or layer.get('sourceSample')!=ri:
                        raise ValueError('Timer comparison failed to bind to the exact original clock frames')
                    reference=dict(rows[ri],resultROI=layer['sourceResultROI'])
                    if ri==0:reference.update(after='',resultIsLiteralText=False)
                    original=SimpleNamespace(get=lambda _position:clips[ri].get(ri))
                    q=capture_layer(work,original,layer,reference,frame_count,num,side)
                    q['verificationRole']=('timer-comparison-native-baseline','timer-comparison-native-hold')[ri]
                    native_checks.append(q)
                else:
                    if (director.compare or {}).get('kind')=='native-quiz-progression' and (
                            m.get('kind')!='native-quiz-question-comparison' or ri!=side):
                        raise ValueError('Quiz comparison must preserve both native question outcomes')
                    native_checks.append(capture_layer(work,clips[ri],layer,rows[ri],frame_count,num,side))
                    if (director.compare or {}).get('kind')=='native-filtered-collection':
                        if ri!=side:raise ValueError('Filtered result was substituted from another scene')
                        owner=rows[ri]
                        original_filter=dict(owner,resultROI=owner['control'],after='',resultKind='native-filter-control-and-selected-value',resultIsLiteralText=False)
                        q=capture_layer(work,clips[ri],layer,original_filter,frame_count,num,6+side)
                        q['verificationRole']=f'filter-end-side-{side+1}-condition';native_checks.append(q)
                        keep=owner['surface']['retainedRowROIs']
                        for witness,roi in enumerate(keep):
                            row=dict(rows[ri],resultROI=roi,after='',resultKind='native-filtered-original-row',resultIsLiteralText=False)
                            q=capture_layer(work,clips[ri],layer,row,frame_count,num,2+2*side+witness)
                            if q['screenROI'][3]<20:raise ValueError('Filtered native row is too small in the final image')
                            q['verificationRole']=f'filter-end-side-{side+1}-row-{witness+1}';native_checks.append(q)
            if (director.compare or {}).get('kind')=='native-calendar-day':
                head=m.get('headerLayer') or {}
                if m.get('kind')!='native-calendar-day-comparison' or head.get('row')!=1:
                    raise ValueError('Calendar comparison must keep the original date header beside the recorded title')
                header_ref=dict(rows[1],resultROI=head['sourceResultROI'],after='',resultIsLiteralText=False)
                header_check=capture_layer(work,clips[1],head,header_ref,frame_count,num,2)
                header_check['verificationRole']='calendar-result-original-date-header';native_checks.append(header_check)
        if s['role']=='end' and (director.map_overlay or {}).get('kind')=='same-canvas-final-both-marks' and k in (round(s['frames']*.80),round(s['frames']*.94)):
            from backend.cinema.frame_check import capture_layer
            drawmap=director.map_overlay
            if not drawmap.get('qualifiedForDecode') or len(drawmap.get('layers',[]))!=2:raise ValueError('The final canvas left out a verified mark')
            for side,l in enumerate(drawmap['layers']):
                verified=dict(rows[-1],resultROI=rows[side]['resultROI'],after=rows[side]['after'])
                q=capture_layer(work,clips[-1],l,verified,frame_count,num,side)
                q['verificationRole']='same-final-canvas-mark-'+str(side+1)
                native_checks.append(q)
        if s['role']=='end' and (director.map_overlay or {}).get('kind')=='named-object-native-ending' and k in (round(s['frames']*.80),round(s['frames']*.94)):
            from backend.cinema.frame_check import capture_layer
            mm=director.map_overlay;layer=mm['layers'][0];ri=layer['row']
            if not mm['qualifiedForDecode']:raise ValueError('Native closing outcome was cropped out')
            native_checks.append(capture_layer(work,clips[ri],layer,rows[ri],frame_count,num,0))
            identity=((director.art or {}).get("journey") or {}).get("identityROI")
            if identity and k==round(s["frames"]*.94):
                other=mm.get("identityLayer") or {}
                if not other.get("resultROI"):raise ValueError("The same named object was cropped from the closing frame")
                full=dict(rows[ri],resultROI=identity,resultKind="same-named-object-row",resultIsLiteralText=False)
                q=capture_layer(work,clips[ri],other,full,frame_count,num,1)
                q["verificationRole"]="same-named-object-at-close";native_checks.append(q)
        if s['role']=='result'  and .78<k/max(1,s['frames']-1)<.81 and poster is None:poster=visual.copy()
        return visual
    proc=None
    try:
        with (work/'encode.log').open('wb') as log:
            proc=subprocess.Popen(ff,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                for i,s in enumerate(segments):
                    for k in range(s['frames']):
                        if k%45==0:
                            free=shutil.disk_usage(work).free
                            if free<min_free:raise ValueError(f'Scratch reserve: {free//1048576} MiB free at frame {frame_count}/{frames}; 320 MiB required')
                            if (work/'film.mp4').exists() and (work/'film.mp4').stat().st_size>55*1024*1024:raise ValueError('Candidate exceeded the 55 MiB artifact budget')
                        im=frame(s,k,i)
                        if k in {s['frames']//4,int(.79*s['frames'])}:
                            thumb=im.resize((480,270),Image.Resampling.LANCZOS);contact.append(thumb)
                        proc.stdin.write(im.tobytes());frame_count+=1
                proc.stdin.close()
                if proc.wait(timeout=40):raise ValueError('Video encoding failed')
            finally:
                if proc.poll() is None:
                    proc.kill();proc.wait(timeout=8)
    finally:
        for c in clips:c.close()
    if poster is None or frame_count!=frames:raise ValueError('Incomplete edit')
    decoded=[]
    if native_checks:
        from backend.cinema.frame_check import verify_encoded
        decoded=verify_encoded(tool('ffmpeg'),work,native_checks)
    poster.save(work/'poster.jpg',quality=92)
    sheet=Image.new('RGB',(960,270*((len(contact)+1)//2)),(12,13,15))
    for i,f in enumerate(contact):sheet.paste(f,((i%2)*480,(i//2)*270))
    sheet.save(work/'contact.jpg',quality=88)
    linked=[dict(row=s["row"],firstFrame=round(s["start"]*FPS)+s["firstVerifiedEncodedFrame"])
            for s in segments if "firstVerifiedEncodedFrame" in s]
    return dict(duration=duration,fps=FPS,width=W,height=H,nativeDecodedChecks=decoded,linkedNativeEvidence=linked,director=director.evidence(),sourceKind='same-session recorded application' if j.get('nativeProduction') else 'previously screened raw browser frames',scoreCues=score['events'],editorialCues='punctuation rings at recorded points; no recreated UI',soundtrack=soundtrack,audio='none; video only' if video_only else audio_edit['strategy'] if audio_edit else 'locally synthesized score, no borrowed sample audio',audioMode='video-only' if video_only else 'approved-existing-audio' if audio_edit else 'legacy-score',audioEdit=audio_edit,segments=[dict(role=s['role'],start=s['start'],end=s['end'],take=rows[s['row']]['id'],clipSha256=rows[s['row']]['hash'],op=rows[s['row']]['op'],editorialIntent=s['text'],pacingBasis=s.get('visibleStoryPacing','archival fixed style'),actionClock=s.get('actionClock'),mediaSource=rows[s['row']].get('mediaSource','native_capture'),resultHold=round(s['nativeHoldFrames']/FPS,3) if s.get('nativeHoldFrames') else round(s['end']-s['actionClock']['resultSec'],3) if (s.get('actionClock') or {}).get('sidebarKnots') else round(s['end']-s['actionClock']['lockedSec'],3) if s.get('actionClock') and launch else round((s['end']-s['start'])*.36,3) if s['role']=='result' else 0,uniqueSourceFrames=len(set(rows[s['row']]['times']))) for s in segments])
