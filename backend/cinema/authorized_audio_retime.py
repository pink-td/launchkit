"""Only reslice and time-align an explicitly approved, intact local cut's existing audio."""
from __future__ import annotations

import bisect
import math
import re
import subprocess

ID=re.compile(r'[0-9a-f]{16}\Z')
DIGEST=re.compile(r'[0-9a-f]{64}\Z')


def _n(v):
    return type(v) in (int,float) and math.isfinite(v)


def _clock(seg):
    return seg.get('actionClock') or {}


def anchor_pairs(old,new):
    """Return paired audio slices in original order, at true action and result clocks."""
    if not 3<=len(old)==len(new)<=5:raise ValueError('The existing soundtrack has different scene boundaries')
    pairs=[(0.,0.)]
    for a,b in zip(old,new):
        if not isinstance(a,dict) or not isinstance(b,dict) or a.get('role')!=b.get('role'):
            raise ValueError('The existing track is from a different edit sequence')
        olds=(a.get('start'),_clock(a).get('actionSec'),_clock(a).get('resultSec'),a.get('end'))
        news=(b.get('start'),_clock(b).get('actionSec'),_clock(b).get('resultSec'),b.get('end'))
        for i,(x,y) in enumerate(zip(olds,news)):
            if not _n(x) or not _n(y):
                if i in (1,2) and x is None and y is None:continue
                raise ValueError('Missing original or new beat boundary')
            x,y=float(x),float(y)
            u,v=pairs[-1]
            if i==0 and abs(x-u)<1e-5 and abs(y-v)<1e-5:continue
            if i==0 or not (.12<=x-u<=15 and .12<=y-v<=15 and .22<=(x-u)/(y-v)<=4):
                raise ValueError('The old and new footage do not admit reliable audio time alignment')
            pairs.append((x,y))
    if len(pairs)<6 or not all(15<=x<=30 for x in pairs[-1]):
        raise ValueError('The approved source audio and target duration must be intact')
    return pairs


def _scale(ratio):
    terms=[]
    while ratio>2:terms.append(2.);ratio/=2
    while ratio<.5:terms.append(.5);ratio*=2
    if abs(ratio-1)>.0000001:terms.append(ratio)
    return ''.join(f',atempo={x:.9f}' for x in terms)


def _remap(pairs,t):
    pos=max(0,min(len(pairs)-2,bisect.bisect_right([a for a,_ in pairs],t)-1))
    (x,y),(u,v)=pairs[pos:pos+2]
    return y+(v-y)*max(0,min(1,(t-x)/(u-x)))


def render_existing(ff,approved,segments,destination):
    """Return edit provenance and old cues projected to the new timeline; never synthesize audio."""
    pairs=anchor_pairs(approved['segments'],segments)
    filters=[]
    for i,((x,y),(u,v)) in enumerate(zip(pairs,pairs[1:])):
        span=v-y
        chain=(f'[0:a:0]atrim=start={x:.9f}:end={u:.9f},asetpts=PTS-STARTPTS'
               +_scale((u-x)/span)+f',apad=whole_dur={span:.9f},atrim=duration={span:.9f}')
        if i>0:chain+=',afade=t=in:st=0:d=0.012'
        if i<len(pairs)-2:chain+=f',afade=t=out:st={span-.015:.9f}:d=0.015'
        filters.append(chain+f'[a{i}]')
    total=len(filters)
    filters.append(''.join(f'[a{i}]' for i in range(total))+f'concat=n={total}:v=0:a=1[retimed]')
    subprocess.run([ff,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(approved['path']),
                    '-filter_complex',';'.join(filters),'-map','[retimed]','-c:a','pcm_s16le','-ar','48000',
                    '-t',f"{pairs[-1][1]:.9f}",str(destination)],check=True,timeout=45,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    cues=[]
    for e in approved['cues']:
        k,t=e.get('action'),e.get('time')
        if isinstance(k,str) and re.fullmatch('[a-z_-]{1,24}',k) and _n(t) and 0<=t<=pairs[-1][0]:
            cues.append(dict(action=k,time=round(_remap(pairs,float(t)),6),
                             previousTime=round(float(t),6),basis='existing approved soundtrack cue retimed with original action'))
    return dict(sourceID=approved['id'],sourceSHA256=approved['sha256'],
                strategy='trim and retime existing authorized audio in its original order',
                sourceAudioOnly=True,targetAnchorTypes=['scene boundaries','original action','first stable original result'],
                audioAnchors=[[round(x,6),round(y,6)] for x,y in pairs],cues=cues)
