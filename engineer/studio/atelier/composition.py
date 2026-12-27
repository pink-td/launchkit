"""Measure occupied bands and repeated background in the original footage, in CSS units."""

from projector import Reader
import numpy as np, io
from PIL import Image


def change_bands(source, events):
    """Detect disconnected input/result regions separated by empty space."""
    out = {}
    rd = Reader(source)
    try:
        for e in events:
            if e.get("op") not in ("type", "key", "fill") or not e.get("changed"):
                continue

            def pixel(stamp):
                frame = Image.open(io.BytesIO(rd.data(rd.index(stamp)))).convert("L")
                return np.asarray(frame.resize((768, 432)), dtype=float)

            before = pixel(e["at"] - 0.04)
            after = pixel(e["until"])
            mask = abs(before - after) > 15
            rows = np.flatnonzero(mask.sum(1) > 1)
            if len(rows) < 4 or np.max(np.diff(rows)) < 95:
                continue
            cut = int(np.argmax(np.diff(rows))) + 1
            upper, lower = rows[:cut], rows[cut:]
            active = np.flatnonzero((mask.sum(0) > 0))
            x0 = max(0, active.min() * 2 - 48)
            x1 = min(1536, max(active.max() * 2 + 60, x0 + 590))
            if x1 - x0 > 990:
                continue

            def band(lines):
                start = max(0, 2 * lines.min() - 88)
                end = min(864, 2 * lines.max() + 58)
                return [int(x0), int(start), int(x1 - x0), int(end - start)]

            out[e["id"]] = [band(upper), band(lower)]
    finally:
        rd.file.close()
    return out


def regions(t):
    if not t.snapshot("take").get("folder"):
        return []
    rd = Reader(t.path / t.snapshot("take")["folder"])
    try:
        info = []
        for clip in t.snapshot("cut")["clips"][:18]:
            img = (
                Image.open(io.BytesIO(rd.data(rd.index(clip[3]))))
                .convert("RGB")
                .resize((768, 432))
            )
            z = np.asarray(img, dtype=float)
            bg = np.median(np.concatenate([z[:4], z[-4:]], axis=0), axis=(0, 1))
            mask = np.max(abs(z - bg), axis=2) > 32
            y = np.where(mask.sum(axis=1) > 2)[0]
            occ = []
            for band in np.split(y, np.where(np.diff(y) > 11)[0] + 1):
                if not len(band):
                    continue
                xx = np.where(mask[band].sum(axis=0) > 0)[0]
                if len(xx):
                    occ.append(
                        [
                            int(v) * 2
                            for v in [
                                xx[0],
                                band[0],
                                xx[-1] - xx[0] + 1,
                                band[-1] - band[0] + 1,
                            ]
                        ]
                    )
            if occ not in info:
                info.append(occ)
        return info
    finally:
        rd.file.close()
