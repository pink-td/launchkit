"""Arrange the commissioned score on its own pulse grid, with the written voicing and rests."""

from instruments import SR, TAU, np, clock, effect, filt
from functools import lru_cache
import math


@lru_cache(maxsize=128)
def air_chord(n, d, detune):
    t = clock(d)
    hz = 440 * 2 ** ((n - 69) / 12)
    p = TAU * t * hz * (1 + detune * 0.0034)
    a = np.minimum(1, t / 0.065) * np.minimum(1, (d - t) / min(0.23, d * 0.45))
    return (
        a
        * (
            0.55 * np.sin(p + 0.21 * np.sin(t * 11))
            + 0.25 * np.sin(2 * p)
            + 0.11 * np.sin(3 * p)
            + 0.07 * np.sin(4 * p)
        )
        * np.exp(-0.45 * t)
    )


@lru_cache(maxsize=8)
def attack(n):
    # Fast falling transient and a tail tuned near the current bass.
    t = clock(0.39)
    hz = 440 * 2 ** ((n - 69) / 12)
    while hz > 67:
        hz /= 2
    while hz < 40:
        hz *= 2
    p = TAU * (hz * t + 2.8 * (1 - np.exp(-t * 46)))
    y = np.tanh(1.6 * np.sin(p)) * np.exp(-12 * t)
    return (
        (y + 0.12 * np.sin(t * 9800) * np.exp(-180 * t))
        * np.minimum(1, t * 1800)
        * np.minimum(1, (0.39 - t) * 100)
    )


@lru_cache(maxsize=4)
def brush(i):
    t = clock(0.205)
    x = np.random.default_rng(251 + i).normal(0, 1, len(t))
    n = filt(filt(x, 900, "highpass"), 9400)
    body = np.sin(TAU * (172 + i * 7) * t) * np.exp(-t * 33)
    return (
        0.62
        * n
        * sum(np.exp(-np.maximum(0, t - q) * 63) * (t >= q) for q in [0, 0.009, 0.022])
        + 0.42 * body
    ) * np.minimum(1, t * 1400)


def build_ensemble(music, drums, plan, score, notes, beat):
    if score.get("licensed") or score.get("ensemble") is False:
        return [], []
    tones = {
        "felt",
        "prism",
        "ep",
        "marimba",
        "keys",
        "piano",
        "pluck",
        "clav",
        "harp",
        "mute",
        "reed",
    }
    bass = {"sub", "bass", "acoustic", "cello"}
    added = []
    kicks = []
    for s, part in zip(plan["scenes"], score["parts"]):
        if part.get("asWritten"):
            continue
        section = [r for r in notes if r[1] == s["id"]]
        roots = sorted(r for r in section if r[2] in bass)
        motif = sorted(r for r in section if r[2] in tones)
        if not roots or not motif:
            continue
        start = s["start"] / 30
        end = s["end"] / 30
        drumless = not any(k in part["tracks"] for k in ("kick", "snare", "timp"))

        def silent(t):
            a, b = part.get("break", (2, 2))
            return a <= (t - start) / (end - start) < b

        for j, r in enumerate(roots):
            t = r[0]
            n = r[3]
            stop = roots[j + 1][0] if j + 1 < len(roots) else end
            if t >= end or silent(t):
                continue
            duration = round(min(3.8, stop - t + 0.14), 3)
            local = [q for q in motif if t - 0.03 <= q[0] < stop]
            # Derive upper voices from this phrase, preserving major/minor ambiguity when the score leaves it open.
            pcs = list(
                dict.fromkeys(
                    q[3] % 12 for q in local if (q[3] - n) % 12 not in (1, 6, 11)
                )
            )
            pitches = [48 + n % 12] + [60 + x for x in pcs[:3] if x != n % 12]
            if duration > 0.18 and not any(
                k in part["tracks"] for k in ("strings", "bow")
            ):
                for ix, pitch in enumerate(pitches):
                    wet = (
                        0.074
                        * (0.65 + 0.45 * t / (plan["frames"] / 30))
                        / (1 + 0.14 * ix)
                    )
                    for side in (-1, 1):
                        music.put(
                            t + 0.014 * ix,
                            air_chord(pitch, duration, side),
                            wet,
                            side * 0.78,
                        )
                    added.append([t, "sustain", pitch, duration])
            if drumless and (s["events"] or len(motif) >= 4):
                drums.put(t, attack(n), 0.37)
                kicks.append(t)
                added.append([t, "attack", n])
        if drumless and s["events"] and len(motif) >= 3:
            for counter in range(math.ceil(start / beat), math.ceil(end / beat)):
                at = counter * beat
                if silent(at) or at > end - 0.2:
                    continue
                if counter % 2 and at < plan["frames"] / 30 - 0.62:
                    drums.put(
                        at + 0.009, brush(counter % 4), 0.073, math.sin(counter) * 0.15
                    )
                    added.append([at + 0.009, "brush"])
                elif (
                    counter % 2 == 0
                    and min(abs(at - q[0]) for q in roots) > 0.49 * beat
                ):
                    drums.put(at, attack(roots[0][3]), 0.20)
                    kicks.append(at)
                    added.append([at, "secondary"])
            for at, _, _, n, g in motif:
                if at + beat * 0.25 < end and not silent(at):
                    drums.put(
                        at,
                        effect("hat", n % 6),
                        min(0.047, g * 0.14),
                        0.35 * math.sin(at),
                    )
        for e in s["events"]:
            if e["id"] not in score.get("sync", []):
                continue
            when = e["time"]
            if silent(when):
                continue
            nearest = min(motif, key=lambda r: abs(r[0] - when))
            pitch = nearest[3]
            music.note(when, "prism", pitch, min(0.37, 0.5 * beat), 0.135, 0)
            added.append([when, "anchor", pitch, e["id"]])
    return added, kicks

def shape_phrases(music, plan, score, notes, alignment, beat):
    """Carve space for contact, answer on the filmed result, preserve intentional rests."""
    from groove import anchors
    answers = []
    if score.get("licensed"):
        return answers
    for scene, part in zip(plan["scenes"], score["parts"]):
        start, end = scene["start"]/30, scene["end"]/30
        local = [n for n in notes if n[1] == scene["id"] and n[4]>0
                 and n[2] in ("felt","prism","ep","marimba","keys","piano","pluck","harp","reed","bow")]
        for at, eid, kind in anchors(scene, score, part):
            if part.get("asWritten") or kind != "answer" or not local or end-at < .09:
                continue
            if any(row[:2] == [eid,"answer"] for row in alignment):
                continue
            # Rearticulate the nearest written pitch, without shifting the whole phrase.
            note = min(local, key=lambda n: abs(n[0]-at))
            duration = min(.7*beat, end-at)
            music.note(at,note[2],note[3],duration,min(.24,note[4]*.72),-.08)
            answers.append([at,"answer",note[3],eid])
        section = music.buf[round(start*SR):round(end*SR)]
        if not len(section):
            continue
        for event in scene["events"]:
            if event["id"] not in score.get("sync", []):
                continue
            press = event["time"]
            turn = score.get("turns",{}).get(str(event["id"]),-30)/30
            if not start<=press<turn<end:
                continue
            # Confine automation to the phrase; neighbours share unity at both edges.
            a,b=max(start,press-beat*.37),min(end,turn+beat*.8)
            win=music.buf[round(a*SR):round(b*SR)]
            if len(win)>1:
                u=np.linspace(a,b,len(win))
                rise=.13 if len(scene["events"])==1 else .24
                gain=np.interp(u,[a,press,turn,b],[1,.66,1+rise,1])
                gain[0]=gain[-1]=1
                win*=gain[:,None]
        if part.get("break"):
            a,b=part["break"]
            rest=section[round(a*len(section)):round(b*len(section))]
            x=np.arange(len(rest))
            rest*=np.maximum(0,1-np.minimum(x,len(rest)-1-x)/540)[:,None]
    return answers


def phrase_dynamics(plan,score,beat,swing):
    """Reduce recurring melodic figures in layered passages, without changing the score."""
    from bisect import bisect_left
    from collections import defaultdict, Counter
    from groove import anchors
    if score.get("licensed") or score.get("preserveDynamics"):
        return {}
    voices=defaultdict(list)
    gains={}
    melodic={"felt","piano","prism","ep","keys","pizz","marimba","harp","pluck","bells","reed","flute"}
    for scene,part in zip(plan["scenes"],score["parts"]):
        start,end=scene["start"]/30,scene["end"]/30
        first=start if part.get("reset") else math.ceil((start-.00001)/beat)*beat
        period=float(part["cycle"])*beat
        targets=[t for t,_,_ in anchors(scene,score,part)]
        layers=[k for k,notes in part["tracks"].items()
                if k in melodic and any(float(n[3])>0 for n in notes)]
        if len(layers)<2 or part.get("preserveDynamics"):
            continue
        for k in layers:
            for rep in range(math.ceil((end-start)/period)):
                for b,n,_,g in part["tracks"][k]:
                    b=float(b)
                    time=first+rep*period+(b+(swing if abs(b%1-.5)<.02 else 0))*beat
                    if b>=float(part["cycle"]) or time>=end-.015 or float(g)<=0:
                        continue
                    rest=part.get("break")
                    if rest and rest[0]<=(time-start)/(end-start)<=rest[1]:
                        continue
                    protected=any(abs(t-time)<.17 for t in targets)
                    voices[k].append((round(time,5),int(n),scene["id"],protected))
    available=defaultdict(list)
    for k,rows in voices.items():
        for t,_,scene,_ in rows:
            available[scene,k].append(t)
    for times in available.values():
        times.sort()

    # Keep one supporting line at its written level, even for simultaneous repeats.
    def supported(scene,k,t):
        for other in voices:
            if other==k:
                continue
            times=available.get((scene,other),())
            pos=bisect_left(times,t)
            for at in times[max(0,pos-1):pos+1]:
                if abs(at-t)<beat*.6 and (scene,other,at) not in gains:
                    return True
        return False

    for k in sorted(voices):
        rows=sorted(voices[k])
        counts=Counter(row[0] for row in rows)
        seen={}
        for i in range(2,len(rows)):
            a,b,c=rows[i-2:i+1]
            if a[2]!=c[2] or any(counts[r[0]]>1 for r in (a,b,c)):
                continue
            gaps=[round((y[0]-x[0])/beat*4) for x,y in ((a,b),(b,c))]
            if min(gaps)<1 or max(gaps)>8:
                continue
            signature=(b[1]-a[1],c[1]-b[1],*gaps)
            if signature not in seen:
                seen[signature]=c[0]
                continue
            if a[0]<=seen[signature]:
                continue
            for t,n,scene,protected in (a,b,c):
                if protected or n<60 or t==rows[-1][0]:
                    continue
                if not supported(scene,k,t):
                    continue
                gains[scene,k,t]=.42 if n>=72 else .64
    return gains
