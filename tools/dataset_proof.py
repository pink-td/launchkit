"""Prove display/import of a finite built-in dataset, not a transformation or storage.
Requires real semantic rows, independent cold positive replays, matched no-file control,
and changed native pixels in the corresponding individual cells.
"""
from __future__ import annotations
import re
from tools import local_samples

def verify(negative,one,two,plan):
    from backend.cinema.surface_proof import state_at
    import offline_trial as gate
    samples=[s.get('value') for s in plan if s.get('op') in gate.SAMPLE_OPS]
    if len(samples)!=1 or samples[0] not in local_samples.KEYS:return None,0
    payload=local_samples.dataset(samples[0]);expected=payload["rows"][1:]
    maps=[[{s.get('id'):s for s in state if s.get('kind')=='list' and not s.get('truncated')} for state in run.get('surfaces',[])] for run in (negative,one,two)]
    if any(len(v)!=3 for v in maps):return None,0
    def rows(surf):
        found=[]
        for r in (surf or {}).get('rows',[])[:35]:
            t=str(r.get('text','')).casefold()
            if not t or gate.SECRET.search(t):continue
            row=next((i for i,vals in enumerate(expected) if all(re.search(r'(?<!\w)'+re.escape(v.lower())+r'(?!\w)',t) for v in vals)),None)
            if row is not None:found.append((row,r.get('box')))
        return found
    neg,a,b=maps
    candidates=set(a[-1])&set(b[-1])
    for ref in sorted(candidates):
        tag={'kind':'list','key':ref,'id':ref}
        positives=[rows(m.get(ref)) for m in (a[1],a[2],b[1],b[2])]
        ids=[[i for i,_ in q] for q in positives]
        if ids[0]!=list(range(len(expected))) or any(i!=ids[0] for i in ids[1:]):continue
        if any(rows(m.get(ref)) for m in (*neg,a[0],b[0])):continue
        sig=state_at(one['surfaces'][-1],tag)
        if not sig or any(state_at(run['surfaces'][i],tag)!=sig for run in (one,two) for i in (1,2)):continue
        mask=gate.stable_pixels(negative,one,two,[x['row']['box'] for x in plan])
        score=0;boxes=[]
        # Independently match the product's individual visible cell leaf texts.
        for word in (expected[0][0],expected[1][0]):
            hits=[box for text,box in one['visible'][-1] if str(text).strip()==word]
            if len(hits)!=1:break
            x,y,w,h=hits[0]; val=mask.crop((max(0,int(x/4)-2),max(0,int(y/4)-2),min(400,int((x+w)/4)+3),min(250,int((y+h)/4)+3))).histogram()[-1]
            if val<8:break
            score+=val;boxes.append((x,y,w,h))
        if len(boxes)!=2 or score<28:continue
        x=min(b[0] for b in boxes);y=min(b[1] for b in boxes);xx=max(b[0]+b[2] for b in boxes);yy=max(b[1]+b[3] for b in boxes)
        roi=[(x+xx)/3200,(y+yy)/2000,(xx-x)/1600,(yy-y)/1000]
        claim='本机示例文件的 %d 行数据已在原生列表中显示'%len(expected)
        surf={**tag,'beforeSig':state_at(one['surfaces'][0],tag),'afterSig':sig,'before':{'matchingRows':0},'after':{'matchingRows':len(expected)},'evidence':'known_synthetic_rows_with_native_cell_pixels','scope':'in_session'}
        return {'matched':[claim],'surface':surf,'kind':'list','targetROI':roi,'region':roi,'pixels':score,'syntheticInput':payload['identity']},score
    return None,0


# A separate causal gate for filtering an already visible built-in table.
# An imported data source is not enough: each existing row must be made of
# three independent visible cell text leaves inside the same native surface.
_FILTER_LABEL=re.compile(r"\b(?:search|filter)\b|搜索|搜尋|筛选|篩選|过滤|過濾",re.I)
_FILTER_BLOCK=re.compile(
    r"\b(?:web|internet|online|account|password|email|upload|export|delete|payment|remote|external)\b|"
    r"网站|互联网|网络|账号|密码|邮箱|上传|导出|删除|支付|远程",re.I
)


def _filter_query(plan,expected):
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):
        return None
    action=plan[0]
    row=action.get("row")
    if action.get("op")!="fill" or not isinstance(row,dict) or row.get("tag")!="input" or row.get("type") not in ("text","search"):
        return None
    if row.get("form") and not row.get("localForm") or row.get("hidden") or row.get("visible") is False:
        return None
    b=_rect(row.get("box"))
    title=row.get("label")
    hint=row.get("hint","")
    value=action.get("value")
    if (not b or not isinstance(title,str) or not _FILTER_LABEL.search(title) or
            _FILTER_BLOCK.search(title+" "+str(hint)) or not isinstance(value,str) or value!=value.strip()):
        return None
    q=value.casefold()
    fixed={v.casefold() for vals in expected for v in vals}
    selected=tuple(i for i,r in enumerate(expected) if any(q in v.casefold() for v in r))
    if q not in fixed or not 0<len(selected)<len(expected):
        return None
    return q,selected,b


def _rect(v):
    import math
    if (not isinstance(v,(list,tuple)) or len(v)!=4 or
            not all(type(x) in (int,float) and math.isfinite(x) for x in v)):
        return None
    x,y,w,h=v
    return tuple(v) if 0<=x<1600 and 0<=y<1000 and w>=3 and h>=5 and x+w<=1600.2 and y+h<=1000.2 else None


def _contains_box(box,v,p=2):
    x,y,w,h=box
    u,z,a,b=v
    return x-p<=u and y-p<=z and u+a<=x+w+p and z+b<=y+h+p


def _plain_text(s):
    return " ".join(s.split()).casefold() if isinstance(s,str) else ""


def _filter_surfaces(run):
    marks=run.get("surfaces")
    visible=run.get("visible")
    if not isinstance(marks,list) or len(marks)!=3 or not isinstance(visible,list) or len(visible)!=3:
        return None
    out=[]
    for structures,words in zip(marks,visible):
        if not isinstance(structures,list) or not isinstance(words,list):
            return None
        mapping={}
        duplicate=set()
        for s in structures[:25]:
            if not isinstance(s,dict) or s.get("kind")!="list" or s.get("truncated"):
                continue
            key=s.get("id")
            if not isinstance(key,str) or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,80}",key) or not _rect(s.get("box")):
                continue
            if key in mapping:
                duplicate.add(key)
            mapping[key]=s
        out.append(({k:s for k,s in mapping.items() if k not in duplicate},words[:350]))
    return out


def _table_cells(snapshot,key,headers,data):
    mapping,words=snapshot
    surface=mapping.get(key)
    if surface is None:
        return None
    box=_rect(surface["box"])
    rows=surface.get("rows")
    if not isinstance(rows,list) or not 1<=len(rows)<=5:
        return None
    leaves=[]
    for entry in words:
        if isinstance(entry,(tuple,list)) and len(entry)==2 and (b:=_rect(entry[1])):
            leaves.append((_plain_text(entry[0]),b))
    expected={tuple(_plain_text(x) for x in r):i for i,r in enumerate(data)}
    header=tuple(_plain_text(v) for v in headers)
    found={}
    previous_bottom=0.
    for pos,row in enumerate(rows):
        if not isinstance(row,dict):
            return None
        row_box=_rect(row.get("box"))
        if (not row_box or not _contains_box(box,row_box) or
                row_box[1]<previous_bottom-2):
            return None
        previous_bottom=row_box[1]+row_box[3]
        own=[(s,b) for s,b in leaves if s and _contains_box(row_box,b,1.5)]
        text=_plain_text(row.get("text"))
        components=next((vals for vals in expected if text==" ".join(vals)),None)
        if components is None:
            if not (pos==0 and text==" ".join(header)):
                return None
            components=header
        # Only each exact cell leaf can be a value; a single "Amber 12 North"
        # line, a pasted textbox, or an unrelated subtitle does not qualify.
        exact=[]
        for word in components:
            hits=[b for s,b in own if s==word]
            if len(hits)!=1:
                return None
            exact.append(hits[0])
        if len(own)!=3 or any(b[0]+b[2]>c[0]-1 for b,c in zip(exact,exact[1:])):
            return None
        height_centres=[b[1]+b[3]/2 for b in exact]
        if max(height_centres)-min(height_centres)>max(5,row_box[3]*.25):
            return None
        if components!=header:
            i=expected[components]
            if i in found:
                return None
            found[i]=exact
    if not found:
        return None
    corners=list(found.values())
    if any(max(v[col][0] for v in corners)-min(v[col][0] for v in corners)>32 for col in (1,2)):
        return None
    return found


def _filter_frames(run):
    import math
    arr=run.get("surfaceFrames")
    if arr is None:
        arr=run.get("frames")
        if not isinstance(arr,(tuple,list)) or len(arr)<3:
            return None
        arr=(arr[0],arr[-2],arr[-1])
    if not isinstance(arr,(tuple,list)) or len(arr)!=3 or not all(isinstance(v,(tuple,list)) and len(v)==2 for v in arr):
        return None
    ts=[v[0] for v in arr]
    if (not all(type(t) in (int,float) and math.isfinite(t) for t in ts) or
            not (ts[0]+.12<ts[1] and ts[1]+.16<ts[2])):
        return None
    if any(not isinstance(v[1],bytes) or not 30<=len(v[1])<=5_000_000 for v in arr):
        return None
    return [v[1] for v in arr]


def _mask_count(mask,box):
    import math
    x,y,w,h=box
    crop=mask.crop((max(0,math.floor(x/4)-1),max(0,math.floor(y/4)-1),
                    min(400,math.ceil((x+w)/4)+1),min(250,math.ceil((y+h)/4)+1)))
    return crop.histogram()[-1]


def _visible_cell(raw,box):
    """High contrast real glyphs; colored rectangles and uniform fills fail."""
    import io
    from PIL import Image,ImageFilter,ImageOps,ImageDraw
    x,y,w,h=box
    if min(w,h)<7:
        return None
    with Image.open(io.BytesIO(raw)) as source:
        if source.size!=(1600,1000) or source.format not in ("JPEG","PNG"):
            return None
        source=source.convert("L")
        region=source.crop((round(x),round(y),round(x+w),round(y+h)))
    values=region.histogram()
    n=region.width*region.height
    def quantile(p):
        running=0
        for i,c in enumerate(values):
            running+=c
            if running>=n*p:return i
        return 255
    if quantile(.96)-quantile(.04)<42:
        return None
    # Relative dark/light normalization is for confirming visible glyphs,
    # never for inferring the user-facing text.
    raster=ImageOps.autocontrast(region,cutoff=3).resize((96,38),Image.Resampling.BICUBIC)
    corners=[raster.getpixel((x,y)) for x,y in ((1,1),(94,1),(1,36),(94,36),(48,1),(48,36))]
    dark=sorted(corners)[len(corners)//2]<125
    ink=raster.point(lambda c:255 if (c>145 if dark else c<110) else 0)
    edges=raster.filter(ImageFilter.FIND_EDGES).point(lambda c:255 if c>65 else 0)
    for v in (ink,edges):
        ImageDraw.Draw(v).rectangle((0,0,95,37),outline=0,width=2)
    e=edges.histogram()[-1]
    support=ink.histogram()[-1]
    rect=edges.getbbox()
    if not (e>=40 and rect and 65<=support<=2600 and
            rect[2]-rect[0]>=25 and rect[3]-rect[1]>=11):
        return None
    return raster,e


def verify_filter(negative,one,two,plan):
    """Finite dataset filter proof; not generic inferred sorting/persistence."""
    from backend.cinema.surface_proof import state_at
    from PIL import ImageChops
    import offline_trial as gate
    try:
        payload=local_samples.dataset("sample:csv")
        header=payload["rows"][0]
        data=payload["rows"][1:]
        decision=_filter_query(plan,data)
        if not decision:
            return None,0
        q,expected,control=decision
        runs=(negative,one,two)
        surfaces=[_filter_surfaces(r) for r in runs]
        frames=[_filter_frames(r) for r in runs]
        if not all(surfaces) or not all(frames):
            return None,0
        neg,a,b=surfaces
        nframes,aframes,bframes=frames
        before=tuple(range(len(data)))
        baseline=(*neg,a[0],b[0])
        final=(a[1],a[2],b[1],b[2])
        options=set.intersection(*(set(s[0]) for s in (*baseline,*final)))
        exact=[]
        for key in sorted(options):
            skull=[_table_cells(s,key,header,data) for s in baseline]
            after=[_table_cells(s,key,header,data) for s in final]
            if (all(s is not None and tuple(s)==before for s in skull) and
                    all(s is not None and tuple(s)==expected for s in after)):
                exact.append((key,skull,after))
        # One matching scope, not an inferred choice between duplicated tables.
        if len(exact)!=1:
            return None,0
        key,skull,after=exact[0]
        tag={"kind":"list","key":key,"id":key}
        bs=state_at(one["surfaces"][0],tag)
        fs=state_at(one["surfaces"][2],tag)
        if (not bs or not fs or bs==fs or
                any(state_at(r["surfaces"][i],tag)!=bs for r in runs for i in ((0,1,2) if r is negative else (0,))) or
                any(state_at(r["surfaces"][i],tag)!=fs for r in (one,two) for i in (1,2))):
            return None,0

        # Require geometric pixel change on early/settled frames in BOTH
        # positive replays, excluding both the input field and negative changes.
        masks=[gate.measure(fr[0],fr[i],[control]) for fr in (aframes,bframes) for i in (1,2)]
        stable=masks[0]
        for m in masks[1:]:
            stable=ImageChops.darker(stable,m)
        negative_changes=ImageChops.lighter(gate.measure(nframes[0],nframes[1],[]),
                                             gate.measure(nframes[0],nframes[2],[]))
        stable=ImageChops.subtract(stable,negative_changes)
        baseline_a=skull[-2]
        removed=tuple(i for i in before if i not in expected)
        pixels=0
        for i in removed:
            count=[_mask_count(stable,c) for c in baseline_a[i]]
            if sum(v>=7 for v in count)<2:
                return None,pixels
            pixels+=sum(count)
        if pixels<max(30,22*len(removed)):
            return None,pixels

        # Prefer a retained cell now occupying a different position. A static
        # retained cell is acceptable only if all removed rows above passed and
        # the final result cell is itself real, contrasted original glyphs.
        choices=[]
        for i in expected:
            for col in (0,2,1):
                actual=after[1][i][col]
                origin=baseline_a[i][col]
                if _contains_box(control,actual) or _contains_box(actual,control):
                    continue
                moved=abs(actual[0]-origin[0])+abs(actual[1]-origin[1])>=6
                score=_mask_count(stable,actual)
                if moved and score<7:
                    continue
                proof=[_visible_cell(img,s[i][col]) for img,s in zip(
                    (aframes[1],aframes[2],bframes[1],bframes[2]),after)]
                if any(v is None for v in proof):
                    continue
                ref,edges=proof[1]
                errors=[]
                for raster,_ in proof:
                    diff=ImageChops.difference(ref,raster).histogram()
                    errors.append(sum(j*n for j,n in enumerate(diff))/(96*38))
                if max(errors)>18:
                    continue
                choices.append((moved,edges,-col,actual,i,col))
        if not choices:
            return None,pixels
        moved,edges,_,actual,ordinal,col=max(choices,key=lambda v:v[:3])
        x,y,w,h=actual
        roi=[(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]
        claim=f"4 rows \u2192 {len(expected)} matching rows"
        surface={**tag,"beforeSig":bs,"afterSig":fs,"scope":"in_session","literalText":False,
                 "evidence":"known_four_native_rows_filtered_to_exact_ordered_subset",
                 "before":{"matchingRows":len(before)},"after":{"matchingRows":len(expected)},
                 "query":q,"matchedRowCount":len(expected),"retainedCellMoved":moved,
                 "resultCell":data[ordinal][col],"resultColumn":col,"resultCellGlyphEdges":edges}
        return {"ok":True,"kind":"list","matched":[claim],"claim":claim,"surface":surface,
                "region":roi,"targetROI":roi,"resultROI":roi,"effect":roi,"pixels":pixels,
                "independentReplays":2,"negativeExcluded":True,"resultIsLiteralText":False},pixels
    except (AttributeError,TypeError,ValueError,IndexError,KeyError,OSError,OverflowError):
        return None,0
