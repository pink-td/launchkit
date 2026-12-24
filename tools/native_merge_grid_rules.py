"""Pure single-turn checks for a native directional numeric merge grid."""
KEYS=('ArrowLeft','ArrowRight','ArrowUp','ArrowDown')
N=4
MAX_TILE=1<<28


def _grid(raw):
    if type(raw) not in (list,tuple) or len(raw)!=N:return None
    if any(type(row) not in (list,tuple) or len(row)!=N for row in raw):return None
    if any(type(v) is not int or v<0 or v>MAX_TILE or v==1 or v&(v-1) for row in raw for v in row):
        return None
    return tuple(map(tuple,raw))


def _lanes(key):
    rev=key in ('ArrowRight','ArrowDown')
    step=range(N-1,-1,-1) if rev else range(N)
    if key in ('ArrowLeft','ArrowRight'):
        return [tuple((lane,p) for p in step) for lane in range(N)]
    return [tuple((p,lane) for p in step) for lane in range(N)]


def _delta(a,b):
    return tuple(dict(row=r,col=c,before=a[r][c],after=b[r][c]) for r in range(N) for c in range(N)
                 if a[r][c]!=b[r][c])


def compress(before,key):
    """Deterministic move before spawn, or None for invalid or blocked inputs."""
    a=_grid(before)
    if a is None or key not in KEYS:return None
    out=[[0]*N for _ in range(N)]
    merges=[]
    for lane in _lanes(key):
        tiles=[(a[r][c],(r,c)) for r,c in lane if a[r][c]]
        i=j=0
        while i<len(tiles):
            value,origin=tiles[i]
            to=lane[j]
            if i+1<len(tiles) and tiles[i+1][0]==value:
                value*=2
                if value>MAX_TILE:return None
                merges.append(dict(sources=(origin,tiles[i+1][1]),target=to,value=value))
                i+=1
            out[to[0]][to[1]]=value
            i+=1
            j+=1
    b=tuple(map(tuple,out))
    changed=_delta(a,b)
    if not changed:return None
    return dict(grid=b,merges=tuple(merges),scoreDelta=sum(m['value'] for m in merges),changedCells=changed)


def verify(before,after,key,*,score_before=None,score_after=None,allow_no_spawn=False):
    """Check exact movement, spawn and optionally a separately observed score."""
    a,b=_grid(before),_grid(after)
    if a is None or b is None or a==b or type(allow_no_spawn) is not bool:return None
    move=compress(a,key)
    if move is None:return None
    base=move['grid']
    extras=_delta(base,b)
    spawn=None
    if len(extras)==1:
        e=extras[0]
        if e['before']!=0 or e['after'] not in (2,4):return None
        spawn=dict(row=e['row'],col=e['col'],value=e['after'])
    elif extras or not allow_no_spawn:
        return None
    witnessed=score_before is not None or score_after is not None
    if witnessed:
        if any(type(s) is not int or not 0<=s<=(1<<53)-1 for s in (score_before,score_after)):
            return None
        if score_after-score_before!=move['scoreDelta']:return None
    return dict(key=key,gridBeforeSpawn=base,spawn=spawn,merges=move['merges'],scoreDelta=move['scoreDelta'],
                scoreVerified=witnessed,moveChangedCells=move['changedCells'],changedCells=_delta(a,b))
