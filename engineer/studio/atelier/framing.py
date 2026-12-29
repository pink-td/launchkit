"""Find real active pixels at both ends of an exposure; never rebuild application UI."""
from io import BytesIO
from PIL import Image
import numpy as np
from projector import Reader, at


def bounds(before, after, rect):
    x,y,w,h=rect
    a,b=(v[y//2:(y+h)//2,x//2:(x+w)//2] for v in (before,after))
    if not a.size or a.shape!=b.shape:
        return rect,None
    ink=(np.minimum(a,b)<206)
    yy,xx=np.where(ink)
    if len(xx)<8:
        return rect,None
    def box(xs,ys,pad):
        l,r=max(x,int(xs.min())*2+x-pad),min(x+w,int(xs.max())*2+x+pad)
        top,bot=max(y,int(ys.min())*2+y-pad),min(y+h,int(ys.max())*2+y+pad)
        return [l,top,r-l,bot-top]
    occupied=box(xx,yy,18)
    delta=abs(a.astype('int16')-b)>32
    ys=np.where(delta.sum(1)>1)[0]
    if not len(ys):return occupied,None
    chunks=np.split(ys,np.flatnonzero(np.diff(ys)>5)+1)
    # Keep the full real line at the most recent change, not just a sliver of glyphs.
    group=chunks[-1]
    lo=max(0,int(group[0])-2)
    hi=min(len(a),int(group[-1])+3)
    yy,xx=np.where(ink[lo:hi])
    if len(xx)<10:return occupied,None
    return occupied,box(xx,yy+lo,12)


def separate_action(before, after, e):
    """Find a control row and a distinct response across real whitespace."""
    x,y=e.get("x"),e.get("y")
    change=e.get("changed")
    if x is None or y is None or not change or len(change)!=4:
        return None
    l,t,r,b=change
    if not (0 <= y < t and b<=864 and r-l>120 and b-t>=26):
        return None
    ink=np.minimum(before,after)<211
    # Reject a shared background, touching panels, and drags across the split.
    if e.get("op")=="drag" or ink.mean()>.28:
        return None
    active=ink.any(axis=1)
    rows=np.where(active)[0]
    groups=np.split(rows,np.flatnonzero(np.diff(rows)>2)+1)
    groups=[g for g in groups if len(g)>1]
    control=next((g for g in groups if g[0]-2<=y/2<=g[-1]+2),None)
    # A block-difference detector may include the pressed button in its topmost tile.
    affected=[g for g in groups if g[0]>y/2 and g[-1]>=t/2 and g[0]<b/2]
    if control is None or not affected or affected[0][0]-control[-1]<3:
        return None
    def span(i,j):
        left=max(0,i-1)
        return [0,int(left*2),1536,int((min(len(active),j+2)-left)*2)]
    a,_=bounds(before,after,span(control[0],control[-1]))
    result,_=bounds(before,after,span(affected[0][0],affected[-1][-1]))
    if not a[0]<=x<=a[0]+a[2] or a[2]<40 or result[2]<100:
        return None
    return [[a,None],[result,None]]


def study(folder, plan):
    reader=Reader(folder)
    try:
        def shot(t):
            im=Image.open(BytesIO(reader.data(reader.index(t))))
            return np.asarray(im.convert("L").resize((768,432)))
        lookup={clip[0]:clip for clip in plan["clips"]}
        seams={j["cut"] for j in plan.get("sourceJoins",())}
        output={}
        for scene in plan["scenes"]:
            for e in scene["events"]:
                bands=e.get("bands",[])
                if len(bands)!=2 and plan.get("coverage",{}).get(str(e["id"]),{}).get("paper",0)<.8:
                    continue
                _,_,a,b=lookup[e["begin"]][:4]
                if e["begin"] in seams:
                    a=at(plan,e["begin"])
                if e["stop"] in seams:
                    b=at(plan,e["stop"]-1)
                old,new=shot(a),shot(max(a,b-.09))
                if len(bands)!=2:
                    split=separate_action(old,new,e)
                    if split:
                        output[str(e["id"])]=split
                    continue
                boxes=[bounds(old,new,span) for span in bands]
                if all(rect[2]>10 and rect[3]>5 for rect,_ in boxes):
                    output[str(e["id"])]=boxes
        return output
    finally:
        reader.file.close()


def prepare_layers(t, p):
    take = t.snapshot("take")
    if take.get("folder"):
        from composition import change_bands

        if getattr(t, "_bands_for", None) != take["raw"]:
            t._bands = change_bands(
                t.path / take["folder"], t.snapshot("assets")["events"]
            )
            t._bands_for = take["raw"]
        for scene in p["scenes"]:
            for event in scene["events"]:
                event["bands"] = t._bands.get(event["id"], [])
        p["coverage"] = {str(x["id"]):x for x in (t.snapshot("coverageMap") or {}).get("events",[])}
        stamp=(take["raw"],p.get("sourceJoins"),t.ledger.head("cut"),t.ledger.head("concert"),t.ledger.head("coverageMap"))
        if getattr(t,"_detail_stamp",None)!=stamp:
            t._details=study(t.path / take["folder"],p)
            t._detail_stamp=stamp
        p["details"]=t._details
        bind_regions(p)


def bind_regions(p):
    for scene in p["scenes"]:
        for event in scene["events"]:
            detail=p["details"].get(str(event["id"]))
            if detail and not event.get("bands"):
                event["bands"]=[box for box,_ in detail]
                event["splitBySpace"]=True
