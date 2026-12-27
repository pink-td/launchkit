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
