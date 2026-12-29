"""Deterministic local bus processing. No note generation or external media."""

from pathlib import Path
import json, os, subprocess
import numpy as np
from scipy.signal import butter, sosfilt, oaconvolve
from instruments import SR, Mixer
from audio_design import write, normalize
from projector import FF
from source import sha, save, load


def space(audio, bpm):
    # Diffuse, decorrelated early reflections. Their decay follows the source tempo.
    x = audio.copy()

    def filt(x, h, kind):
        return sosfilt(butter(2, h, fs=SR, btype=kind, output="sos"), x, axis=0).astype(
            np.float32
        )

    duration = min(0.88, 72 / max(55, bpm))
    dry = filt(x, 28, "highpass")
    low = filt(dry, 165, "lowpass")
    high = dry - low
    wet = np.zeros_like(dry)
    send = filt(filt(high, 320, "highpass"), 5900, "lowpass")
    for channel in [0, 1]:
        t = np.arange(int(SR * duration)) / SR
        ir = np.random.default_rng(947 + channel).normal(size=len(t)) * np.exp(
            -6.4 * t / duration
        )
        ir *= np.minimum(1, np.maximum(0, (t - 0.018) * 80))
        ir /= max(1, np.linalg.norm(ir))
        wet[:, channel] = oaconvolve(send[:, channel], ir)[: len(x)]
    # Stereo delay cross-feed and transient-dependent space. Keep bass in the centre.
    delay = round(SR * 60 / bpm * 0.75)
    if delay < len(x):
        wet[delay:] += send[:-delay, ::-1] * 0.52
    bass = low.mean(axis=1)
    bass = np.tanh(1.45 * bass) * 0.88
    mixed = 0.84 * high + bass[:, None] + 0.32 * wet
    mixed = filt(mixed, 14700, "lowpass")
    mixed[-min(len(x), 6000) :] *= np.linspace(1, 0, min(len(x), 6000))[:, None]
    return np.tanh(mixed * 1.3)


PRESENCE = butter(2,[1000,5800],fs=SR,btype="bandpass",output="sos")


def cue_balance(music,effects,t,strong):
    """Bounded adjustments for the attack only. Ignore isolated DC and silence."""
    begin = max(0,round(t*SR))
    end = min(len(music),round((t+.055)*SR))
    if end<=begin:
        return 0.,0.
    start = max(0,begin-round(.025*SR))
    def level(bus):
        band = sosfilt(PRESENCE,bus[start:end],axis=0)[begin-start:]
        return float(np.sqrt(np.mean(band**2)))
    fx = level(effects)
    if fx < 1e-6:
        return 0.,0.
    bed = level(music)
    # When the effect already dominates, retain the unattenuated accompaniment.
    target = .45 if strong else .22
    desired = target*bed/fx
    floor = .23 if strong else .18
    depth = min(.67 if strong else .34, 1-np.sqrt(floor/max(floor,desired)))
    boost = float(np.clip(desired*(1-depth),floor,.84 if strong else .42))-.18
    return depth,boost


def focus_mix(music, effects, cue, alignment, hard):
    """Make room in the presence band before an action and release on its reply."""
    if music.shape != effects.shape or music.ndim != 2 or music.shape[1] != 2:
        raise ValueError("stereo buses must match")
    if not np.isfinite(music).all() or not np.isfinite(effects).all():
        raise ValueError("invalid audio")
    hard = set(hard)
    duck = np.zeros(len(music), dtype="float32")
    lift = np.zeros_like(duck)
    replies = {eid: target for eid,kind,_,target in alignment if kind=="answer"}

    def envelope(bus, a, b, c, d, depth):
        start, stop = max(0,round(a*SR)), min(len(bus),round(d*SR))
        if start >= stop:
            return
        points = np.arange(start,stop)/SR
        ramp = np.interp(points, [a,b,c,d], [0,1,1,0])
        section = bus[start:stop]
        np.maximum(section, depth*ramp*ramp*(3-2*ramp), out=section)

    for entry in cue:
        if len(entry)!=3:
            continue
        t, _, eid = entry
        strong = eid in hard
        answer = replies.get(eid, t+.24)
        hold = max(.035,min(.26, answer-t-.105))
        depth,boost = cue_balance(music,effects,t,strong)
        envelope(duck,t-.135,t-.012,t+hold,t+hold+.16,depth)
        envelope(lift,t-.022,t-.003,t+.066,t+.18,boost)
    # Leave bass and rhythmic pulse audible through the pause.
    low = sosfilt(butter(2,220,fs=SR,btype="lowpass",output="sos"), music,axis=0)
    bed = music - (music - low*.78)*duck[:,None]
    result = np.tanh(bed + effects*(.18+lift[:,None]))
    n = min(len(result), round(.032*SR))
    if n:
        result[-n:] *= np.linspace(1,0,n)[:,None]
    return result.astype("float32")


def remaster(directory):
    """Apply to an existing review print, retaining the pre-master for listening comparisons."""
    target = directory / "review-print"
    report = load(target / "review.json")
    current = target / "review.mp4"
    if report.get("mastering") or report["audio"] != "original":
        return
    if report["movie"] != sha(current):
        raise ValueError("changed review")
    m = load(directory / "manifest.json")
    if report["assembly"] != m["technical"]["approval"]["assembly"]:
        raise ValueError("unmatched assembly")
    plan = m["plan"]
    tag = plan["score"]

    def read(name):
        data = subprocess.check_output(
            [
                FF,
                "-nostdin",
                "-loglevel",
                "error",
                "-i",
                str(directory / (name + tag + ".wav")),
                "-f",
                "f32le",
                "-ac",
                "2",
                "-ar",
                str(SR),
                "-",
            ]
        )
        return np.frombuffer(data, "<f4").reshape(-1, 2)

    music = read("music")
    fx = read("effects")
    n = plan["frames"] * (SR // 30)
    if len(fx) != n or len(music) != n:
        raise ValueError("unexpected duration")
    result = Mixer(n / SR)
    result.buf[:] = np.tanh(space(music, plan["bpm"]) + fx * 0.12)
    write(result, target / "bus.wav")
    normalize(target, "bus.wav", "studio.wav")
    final = target / "new.mp4"
    subprocess.run(
        [
            FF,
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(current),
            "-i",
            str(target / "studio.wav"),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movflags",
            "+faststart",
            str(final),
        ],
        check=True,
    )
    from audit import read_metrics
    from rhythm import profile

    stats = read_metrics(final)
    if (
        stats["frames"] != plan["frames"]
        or not -18 < float(stats["lufs"]) < -14
        or not float(stats["truePeak"]) < 0
    ):
        raise ValueError(stats)
    report.update(
        mastering=dict(dry=report["movie"], source=tag, bpm=plan["bpm"]),
        stats=stats,
        profile=profile(final),
        movie=sha(final),
    )
    current.replace(target / "dry.mp4")
    final.replace(current)
    save(target / "review.json", report)
    print(directory.name, tag, stats["lufs"], stats["truePeak"])


if __name__ == "__main__":
    import sys

    for d in sys.argv[1:]:
        remaster(Path(d))
