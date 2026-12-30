"""Conservative evidence for small, single-item list permutations in recorded views."""
from PIL import ImageChops


def group(rows):
    if not isinstance(rows,list) or not 2<=len(rows)<=12:
        return None
    labels=[]
    centres=[]
    for item in rows:
        if not isinstance(item,list) or len(item)!=3:
            return None
        label,x,y=item
        if (not isinstance(label,str) or not label.strip() or label in labels
                or type(x)!=int or type(y)!=int or not 0<=x<1536 or not 0<=y<864):
            return None
        labels.append(label)
        centres.append((x,y))
    if len(set(centres))!=len(centres):
        return None
    return labels,centres


def identify(event,before,after):
    if (event.get("op")!="drag" or event.get("cancel") or "cancelFrame" in event
            or "releaseAt" not in event or not before.get("url") or before["url"]!=after.get("url")
            or before.get("scrollY")!=after.get("scrollY")):
        return
    if not all(type(event.get(k)) in (int,float) for k in ("x","y","x2","y2")):
        return
    if not all(isinstance(view.get("groups"),list) for view in (before,after)):
        return
    start=(event["x"],event["y"])
    end=(event["x2"],event["y2"])
    matches=[]
    for rows in before.get("groups",[]):
        parsed=group(rows)
        if not parsed:
            continue
        labels,centres=parsed
        if start not in centres or end not in centres or start==end:
            continue
        a,b=centres.index(start),centres.index(end)
        expected=labels.copy()
        expected.insert(b,expected.pop(a))
        for other in after.get("groups",[]):
            if group(other)==(expected,centres):
                matches.append((labels,expected,centres,a,b))
    if len(matches)==1:
        return matches[0]


def confirm(match,first,last):
    if not match or first.size!=(1536,864) or last.size!=first.size:
        return
    labels,expected,centres,a,b=match
    # Require separate ink changes at both ends of the move. Unrelated changes
    # elsewhere, a hover, or matching DOM text with identical images cannot pass.
    x,y=centres[a]
    tx,ty=centres[b]
    if x!=tx and y!=ty:
        return
    vertical=x==tx
    axis=1 if vertical else 0
    pos=[p[axis] for p in centres]
    if len(set(pos))!=len(pos) or pos!=sorted(pos):
        return
    half=min(48,min(v-u for u,v in zip(pos,pos[1:]))//2)
    if half<3:
        return
    delta=ImageChops.difference(first,last).convert("L").point(lambda v:255 if v>35 else 0)
    boxes=[]
    for i in (a,b):
        p=pos[i]
        if p-half<0 or p+half>(864 if vertical else 1536):
            return
        box=(0,p-half,1536,p+half) if vertical else (p-half,0,p+half,864)
        band=delta.crop(box)
        bounds=band.getbbox()
        if not bounds or band.histogram()[255]<12:
            return
        boxes.append([v+box[j%2] for j,v in enumerate(bounds)])
    left,top=min(r[0] for r in boxes),min(r[1] for r in boxes)
    right,bottom=max(r[2] for r in boxes),max(r[3] for r in boxes)
    if right-left>768 or bottom-top>432:
        return
    return dict(before=labels,after=expected,moved=labels[a],origin=a,destination=b,
                regions=boxes,changed=[left,top,right,bottom])
