"""A short launch rhythm for attributable native two-result footage."""
from __future__ import annotations

import math

KINDS=('launch-count-actual-object','launch-native-palette','launch-native-metrics','launch-native-table-workflow')


def _present(v):
    return type(v) in (float,int) and math.isfinite(v)


def _source(rows):
    if not isinstance(rows,(tuple,list)) or len(rows)!=2:return False
    a,b=rows
    if not all(isinstance(r,dict) for r in rows):return False
    h=a.get('hash');file=a.get('file')
    if not isinstance(h,str) or len(h)!=64 or not isinstance(file,str) or not file.endswith('.clip'):
        return False
    for r in rows:
        c=r.get('sourceClock') or {}
        v=(c.get('act'),c.get('settle'),c.get('recordedSeconds'))
        if (r.get('proved') is not True or r.get('hash')!=h or r.get('file')!=file or
            r.get('mediaSource','') not in ('','native_capture','automatic_native_capture') or
            not all(map(_present,v)) or not 0<=v[0]<v[1]<=1 or not .55<=v[2]<=4.2):
            return False
    f,g=(r.get('sourceFrames') for r in rows)
    return (all(isinstance(x,(tuple,list)) and len(x)==2 and all(type(i) is int for i in x) for x in (f,g)) and
            0<=f[0]<f[1]<=g[0]<g[1])


def select(rows,fps):
    if fps!=30 or not _source(rows):return None
    a,b=rows
    va,vb=a.get('surface') or {},b.get('surface') or {}
    if any(not isinstance(s,dict) for s in (va,vb)):return None
    from backend.cinema.launch_art import counter_journey
    from backend.cinema.comparison_lens import select as comparison
    if (va.get('kind')=='native-table-import' and vb.get('kind')=='native-table-sort' and
        (comparison(rows) or {}).get('kind')=='native-imported-table-order'):
        rhythm='launch-native-table-workflow';times=(1.13,4.43,5.20,4.60)
    elif counter_journey(rows):
        rhythm=KINDS[0];times=(1.43,4.83,5.23,3.90)
    elif (va.get('kind')==vb.get('kind')=='native-palette' and va.get('key')==vb.get('key') and
          (va.get('probe'),vb.get('probe'))==('palette:generate','palette:resize') and
          va.get('afterSig')==vb.get('beforeSig') and va.get('count')!=vb.get('count')):
        rhythm=KINDS[1];times=(1.37,4.07,5.20,4.47)
    elif (va.get('kind')==vb.get('kind')=='native-text-metrics' and
          (va.get('probe'),vb.get('probe'))==('text-metrics:first','text-metrics:contrast') and
          all(va.get(k) and va[k]==vb.get(k) for k in ('key','inputKey','resultKey','labelKey')) and
          va.get('afterSig')==vb.get('beforeSig') and vb.get('afterSig')!=va.get('afterSig')):
        rhythm=KINDS[2];times=(1.50,4.00,5.20,4.43)
    else:return None
    return rhythm,[round(t*fps) for t in times]


def timings(ref,frames,fps,actions):
    """Time-compress the pre-action wait, then let the visible result breathe."""
    x,y,d=map(float,(ref['act'],ref['settle'],ref['recordedSeconds']))
    prefix=sum(a.get('setupOnly') is True for a in actions if isinstance(a,dict))
    early=max(.48,.32+.70*x*d,.50+.31*min(3,prefix))
    act=max(8,min(round(min(1.60,early)*fps),round(frames*.39)))
    lag=max(.52,min(1.33,(y-x)*d+.15))
    result=max(act+10,min(act+round(lag*fps),frames-round(1.60*fps)))
    lock=max(result+3,min(result+round(max(.23,min(.76,(1-y)*d))*fps),frames-round(1.30*fps)))
    if not 0<=act<result<lock<=frames-round(1.30*fps):
        raise ValueError('Launch segment must leave an original readable result hold')
    return act,result,lock
