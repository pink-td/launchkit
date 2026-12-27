"""Local-only reference diagnostics. Never save reference audio or images."""

import subprocess as sp, sys, json, hashlib
from pathlib import Path
import numpy as np, imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def decode(p, *args):
    return sp.check_output(
        [FF, "-nostdin", "-loglevel", "error", "-i", str(p), "-t", "180", *args, "-"]
    )


def profile(p):
    x = (
        np.frombuffer(
            decode(
                p,
                "-an",
                "-vf",
                "fps=8,scale=80:45",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
            ),
            np.uint8,
        )
        .reshape(-1, 45, 80, 3)
        .astype(np.float32)
    )
    y = np.frombuffer(
        decode(p, "-vn", "-ar", "16000", "-ac", "1", "-f", "f32le"), np.float32
    )
    m = np.abs(np.diff(x, axis=0)).mean((1, 2, 3))
    a = y[: len(y) // 400 * 400].reshape(-1, 400)
    power = 10 * np.log10((a * a).mean(1) + 1e-8)
    spec = np.abs(np.fft.rfft(a * np.hanning(400)))
    flux = np.maximum(0, np.diff(spec, axis=0)).sum(1)
    onsets = (
        np.flatnonzero(
            (flux > np.percentile(flux, 87))
            & (flux > np.roll(flux, 1))
            & (flux > np.roll(flux, -1))
        )
        / 40
    )
    changes = np.flatnonzero((m > 12) & (m > np.roll(m, 1)) & (m > np.roll(m, -1))) / 8

    def arc(v):
        return [round(float(np.mean(g)), 2) for g in np.array_split(v, 8)]

    return dict(
        file=p.name,
        seconds=len(x) / 8,
        **{
            "motion": arc(m),
            "energyDB": arc(power),
            "accentRate": round(len(onsets) * 8 / len(x), 2),
            "visualPeaks": len(changes),
            "quietFrames": round(float((m < 1).mean()), 3),
            "movingEdges": round(
                float((np.abs(np.diff(x[:, :, ::4], axis=0)) > 25).mean()), 3
            ),
            "sync120ms": round(
                sum(bool(np.any(abs(onsets - t) < 0.12)) for t in changes)
                / max(1, len(changes)),
                3,
            ),
        },
    )


if __name__ == "__main__":
    rows = []
    for f in sorted(Path(sys.argv[1]).glob("*.mp4")):
        try:
            rows.append(
                dict(
                    profile(f),
                    sha=hashlib.file_digest(f.open("rb"), "sha256").hexdigest(),
                )
            )
        except Exception as e:
            rows.append(dict(file=f.name, error=str(e)))
    Path(sys.argv[2]).write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf8")
    print(len(rows), sum("error" in a for a in rows))
