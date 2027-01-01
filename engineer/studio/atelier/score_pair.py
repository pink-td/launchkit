"""Exclude superficial re-skins before presenting music candidates for review."""
from collections import Counter


def phrase(part):
    # Compare relative pitch and beat position, ignoring instrumentation, key,
    # loudness, track order, absolute tempo and repeated copies of a cycle.
    cycle = float(part["cycle"])
    notes = [(float(b),float(m),float(d)) for track in part["tracks"].values()
             for b,m,d,g in track if float(g)>0 and 0<=float(b)<cycle]
    if not notes:
        return set()
    low = min(m for _,m,_ in notes)
    return {(round((b+repeat*cycle)*24),round(m-low),round(d*24))
            for b,m,d in notes for repeat in range(32) if b+repeat*cycle<32}


def contrast(a,b):
    if a.get("licensed") or b.get("licensed"):
        if a.get("licensed")==b.get("licensed"):
            raise ValueError("same licensed recording")
        return dict(source="different recordings",requiresListening=True)
    rows = []
    for left,right in zip(a["parts"],b["parts"],strict=True):
        x,y = phrase(left),phrase(right)
        def rhythm(items):
            return Counter(beat for beat,_,_ in items)
        u,v = rhythm(x),rhythm(y)
        rows.append(dict(patternChange=round(len(x^y)/max(1,len(x|y)),3),
                         rhythmChange=round(1-sum((u&v).values())/max(1,sum((u|v).values())),3)
                         if u or v else 0))
    if not rows or sum(row["patternChange"] for row in rows)/len(rows)<0.15:
        raise ValueError("near-identical musical phrases; rewrite the second idea")
    return dict(source="written phrases",scenes=rows,requiresListening=True)


def validate_pair(scores, evidence):
    left,right = evidence
    if left["clock"] != right["clock"] or left["frames"] != right["frames"]:
        raise ValueError("different cuts")
    if left["stems"]["music"] == right["stems"]["music"] or left["hash"]==right["hash"]:
        raise ValueError("duplicate music or master")
    return contrast(*scores)


def check_ruling(data):
    for section in ("opening","turn","ending","limit"):
        pair = [data.get(tag+section) for tag in "AB"]
        if any(not isinstance(s,str) or not s.strip() for s in pair):
            raise ValueError("missing music comparison: "+section)
        if pair[0].strip() == pair[1].strip():
            raise ValueError("explain each direction separately: "+section)


class Drafts:
    """One project, one pair per dependency revision. Either role job may finish first."""
    def __init__(self):
        self.current = {}

    def offer(self, tag, revision, score, saved_peer=None):
        peer = "B" if tag == "A" else "A"
        key, draft = self.current.get(peer, (None,None))
        other = draft if key == revision else saved_peer
        if other is not None:
            contrast(other,score)
        self.current[tag] = (revision,score)
