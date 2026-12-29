"""Compare overlay text and clean playback at the same decoded source frames."""
from collections import defaultdict


def review(written, clean, width):
    if not written or len(written)!=len(clean):
        raise ValueError("incomplete title review")
    height=width*9/16
    outside=[]
    runs=[]
    visible=defaultdict(list)
    for index,(a,b) in enumerate(zip(written,clean)):
        if (a["i"]!=written[0]["i"]+index or
                any(a[k]!=b[k] for k in ("i","time","media","used","objects"))):
            raise ValueError("title review changed camera or source clock")
        if [m for m in a["marks"] if not isinstance(m,dict) or "title" not in m]!=b["marks"]:
            raise ValueError("clean pass changed image projection or retained text")
        phrase=[]
        for mark in a["marks"]:
            if not isinstance(mark,dict) or "title" not in mark:
                continue
            x,y,r,d=mark["bounds"]
            if x<0 or y<0 or r>width or d>height:
                outside.append([a["i"],mark["title"]])
            if mark.get("paint")=="strokeText":
                continue
            if mark["alpha"]>=.8 and r>x and d>y:
                visible[mark["title"]].append(a["i"])
                if 0<=x<r<=width and 0<=y<d<=height:
                    phrase.append(mark["title"])
        if phrase:
            if runs and runs[-1]["tokens"]==phrase and runs[-1]["end"]==a["i"]:
                runs[-1]["end"]+=1
            else:
                runs.append(dict(tokens=phrase,start=a["i"],end=a["i"]+1))
    return dict(frames=len(written),outside=outside,runs=runs,
                visibleFrames={k:len(set(v)) for k,v in visible.items()})


if __name__=="__main__":
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("written",type=Path)
    parser.add_argument("clean",type=Path)
    parser.add_argument("--width",type=int,required=True)
    args=parser.parse_args()
    frames=[json.loads(path.read_text("utf8"))["frames"] for path in (args.written,args.clean)]
    report=review(*frames,args.width)
    print(json.dumps(report,ensure_ascii=False))
    if report["outside"]:
        raise SystemExit(1)
