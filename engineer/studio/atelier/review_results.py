"""Summarise anonymous review exports against the exact comparison copies."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
from source import sha

SCORES=("布局","文字","交互","连续性","节奏","适配度","观看舒适度")


def read_json(path):
    def unique(pairs):
        obj=dict(pairs)
        if len(obj)!=len(pairs):
            raise ValueError("duplicate field")
        return obj
    return json.loads(path.read_text("utf8"),object_pairs_hook=unique)


def summarize(folder,files):
    keys=read_json(folder.parent/(folder.name+"-key.json"))
    projects=defaultdict(set)
    for token,entry in keys.items():
        movie=folder/(token+".mp4")
        if (len(token)!=16 or any(c not in "0123456789abcdef" for c in token)
                or not movie.resolve().is_relative_to(folder.resolve()) or sha(movie)!=entry["sha"]):
            raise ValueError("review media changed")
        projects[entry["project"]].add(token)
    if not keys or any(len(group)!=2 for group in projects.values()):
        raise ValueError("expected exactly two prints per project")
    seen=set()
    ratings=defaultdict(list)
    results=[]
    for path in files:
        answers=read_json(path)
        fingerprint=json.dumps(answers,ensure_ascii=False,sort_keys=True)
        if fingerprint in seen:
            raise ValueError("duplicate response")
        seen.add(fingerprint)
        orders={}
        slots={}
        for name,row in answers.items():
            index,_,mode=name.partition("-")
            if not index.isdecimal() or mode not in ("sound","picture"):
                raise ValueError("unknown comparison round")
            pair=row["versions"]
            if not isinstance(pair,list) or len(pair)!=2 or not all(k in keys for k in pair):
                raise ValueError("unknown versions")
            project=keys[pair[0]]["project"]
            if (not 0<=int(index)<len(projects) or str(int(index))!=index
                    or slots.setdefault(index,project)!=project):
                raise ValueError("invalid project slot")
            if set(pair)!=projects[project] or orders.setdefault(project,(index,pair))!=(index,pair):
                raise ValueError("inconsistent pair")
            a,b=[keys[k]["revision"] for k in pair]
            choice=row["preference"]
            if choice not in ("A","B","无明显差异","均不合适","未评"):
                raise ValueError("unknown preference")
            notes=row["notes"]
            if not isinstance(notes,str):
                raise ValueError("invalid notes")
            scores=row.get("scores")
            if {a,b}=={"locked","advance"}:
                if mode!="picture" or not isinstance(scores,dict) or set(scores)!={"A","B"}:
                    raise ValueError("missing camera scores")
                for label,version in zip("AB",(a,b)):
                    if not isinstance(scores[label],dict) or set(scores[label])!=set(SCORES):
                        raise ValueError("missing dimension")
                    for metric,value in scores[label].items():
                        if value is None:
                            continue
                        if type(value)!=int or not 1<=value<=5:
                            raise ValueError("invalid score")
                        ratings[project,version,metric].append(value)
            elif scores is not None:
                raise ValueError("scores supplied for listening round")
            results.append(dict(response=len(seen),project=project,mode=mode,order=[a,b],
                                preference={"A":a,"B":b,"未评":None}.get(choice,choice),
                                notes=notes))
    return dict(approved=False,responses=len(seen),rounds=results,
                scores=[dict(project=p,version=v,metric=m,n=len(vals),median=median(vals))
                        for (p,v,m),vals in sorted(ratings.items())])


if __name__=="__main__":
    import sys
    print(json.dumps(summarize(Path(sys.argv[1]),map(Path,sys.argv[2:])),ensure_ascii=False,indent=2))
