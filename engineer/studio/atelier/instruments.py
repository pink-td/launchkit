"""Sampled and electronic instruments, arranged against the actual edit."""

from pathlib import Path
import sys, wave, json, functools, math
import numpy as np
from scipy.signal import butter, sosfilt


SR = 48000
TAU = np.pi * 2


def filt(x, h, kind="low"):
    return sosfilt(butter(2, h, kind, fs=SR, output="sos"), x)


def clock(d):
    return np.arange(round(d * SR)) / SR


BANK = dict(
    piano=(0, 60),
    keys=(1, 48),
    pizz=(2, 72),
    strings=(3, 72),
    marimba=(4, 72),
    harp=(5, 48),
    bells=(6, 84),
    bongo=(7, 51),
    acoustic=(8, 36),
    horn=(9, 60),
    trumpet=(10, 60),
    brass=(10, 60),
    flute=(11, 72),
    timp=(12, 41),
    cello=(13, 60),
    xylo=(14, 72),
)


@functools.lru_cache(None)
def source(i):
    with wave.open(str(Path(__file__).with_name("samples") / (str(i) + ".wav"))) as f:
        x = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(float)
    x /= max(1, np.max(abs(x)))
    return x[max(0, np.argmax(abs(x) > 0.025) - 64) :]


# These hybrid patches use exactly one documented acoustic layer each.
LAYERS = {"felt":"piano", "bow":"strings"}


@functools.lru_cache(400)
def voice(key, n, d):
    t = clock(d)
    if key in ("felt", "reed", "sub", "bow", "prism", "brushed"):
        hz = 440 * 2 ** ((n - 69) / 12)
        p = TAU * hz * t
        release = np.clip((d - t) / min(0.115, d * 0.45), 0, 1) ** 1.35
        attack = np.clip(t / (0.068 if key == "bow" else 0.004), 0, 1)
        if key == "sub":
            ph = p + 0.32 * (1 - np.exp(-t * 80))
            y = np.tanh(
                1.18 * np.sin(ph) + 0.32 * np.sin(2 * ph) + 0.16 * np.sin(3 * ph)
            ) * np.exp(-2.4 * t)
        elif key == "felt":
            y = sum(
                w * np.sin(p * k * (1 + 0.00032 * k * k)) * np.exp(-t * (2.3 + k * 0.9))
                for k, w in enumerate([0, 1, 0.43, 0.25, 0.05, 0.04])
                if hz * k < 19000
            )
            # A soft hammer and two decoupled strings give repeated notes a pitched decay.
            hammer=filt(np.random.default_rng(71+n).normal(size=len(t)), min(6800,5*hz+700))
            y += .17*hammer*np.exp(-75*t)
            y += .23*np.sin(.997*p)*np.exp(-3*t) + .16*np.sin(2.004*p)*np.exp(-5*t)
        elif key == "prism":
            y = (
                0.78 * np.sin(p + np.sin(2 * p) * 0.6 * np.exp(-6 * t))
                + 0.24 * np.sin(1.008 * p)
                + 0.1 * np.sin(3 * p)
            ) * np.exp(-4 * t)
        elif key == "reed":
            ph = p + 0.14 * np.sin(TAU * 5 * t)
            y = (np.sin(ph) + 0.34 * np.sin(3 * ph) + 0.12 * np.sin(5 * ph)) * np.exp(
                -1.8 * t
            )
        elif key == "bow":
            y = (
                sum(
                    np.sin(k * (p + 0.12 * np.sin(TAU * 4.53 * t)) + t * q) / k
                    for q in (-3.2, 2.4)
                    for k in range(1, 8)
                    if hz * k < 18000
                )
                * 0.44
            )
        else:
            y = filt(filt(np.random.default_rng(n).normal(size=len(t)), 2100, "highpass"),
                     8600) * np.exp(-42*t)
        tone = .52*y*attack*release
        if key in LAYERS:
            body = voice(LAYERS[key], n, d)
            if key == "felt":
                # Preserve hammer articulation and leave the top octave to the lead.
                return .34*tone + .83*filt(body, min(9000, 2200+hz*3))
            return .22*tone + .76*body*attack
        return tone
    if key in BANK:
        i, base = BANK[key]
        x = source(i)
        y = np.interp(t * 32000 * 2 ** ((n - base) / 12), np.arange(len(x)), x, right=0)
        y *= np.minimum(1, (d - t) / min(d * 0.34, 0.18))
        return y * min(2.4, 0.22 / (0.025 + np.mean(y * y) ** 0.5))
    p = t * 440 * 2 ** ((n - 69) / 12) * TAU
    a = 0.004
    dec = 3
    if key == "air":
        y = (
            sum(
                np.sin(p * (1 + k * 0.003) + 0.25 * np.sin(t * 3 + k))
                for k in (-2, -1, 0, 1, 2)
            )
            * 0.23
        )
        a = 0.28
        dec = 0.35
    elif key == "bass":
        y = np.tanh(1.6 * np.sin(p) + 0.31 * np.sin(p * 2) + 0.19 * np.sin(p * 3))
        dec = 1.65
    elif key in ("clav", "mute", "pluck", "square", "pop", "saw"):
        partial = {"clav": 6, "mute": 3, "pluck": 9, "square": 7, "pop": 5, "saw": 12}[
            key
        ]
        y = sum(
            np.sin(p * k) * np.exp(-t * k * 2) / k**0.75
            for k in range(1, partial + 1, 2 if key in ("square", "mute") else 1)
        )
        if key in ("pop", "saw"):
            y += 0.45 * np.sin(p * 1.009)
            dec = 2
        else:
            dec = 10 if key == "mute" else 6
    else:
        f, m, dec = {
            "glass": (3.51, 2, 2),
            "ep": (2, 1.35, 3),
            "sine": (1, 0.2, 0.6),
            "fm": (5, 3, 6),
            "glitch": (7, 5, 12),
        }[key]
        y = np.sin(p + m * np.sin(f * p) * np.exp(-8 * t))
    return (
        0.57
        * y
        * np.exp(-t * dec)
        * np.minimum(1, t / a)
        * np.minimum(1, (d - t) / min(0.16, d * 0.25))
    )


# Each cue has its own source, transient, resonator or envelope. Ten physical sizes per cue.
FX = "key switch tap press ping win slide lift reverse drop kick snare hat tick sweep".split()


@functools.lru_cache(160)
def effect(key, index):
    idx = FX.index(key)
    ratio = 2 ** ((index - 5) / 17)
    d = [
        0.095,
        0.13,
        0.11,
        0.16,
        0.41,
        0.7,
        0.28,
        0.75,
        0.53,
        0.82,
        0.38,
        0.23,
        0.115,
        0.065,
        0.5,
    ][idx] / ratio
    t = clock(d)
    u = t / d
    n = np.random.default_rng(480 * idx + index).normal(0, 1, len(t))

    def tone(h):
        return np.sin(TAU * h * t * ratio)

    def fall(h, start, rate):
        return np.sin(TAU * ratio * (h * t + start / rate * (1 - np.exp(-t * rate))))

    if key in ("key", "switch", "tap", "press"):
        h = [1730, 960, 520, 185][idx]
        y = (tone(h) + 0.48 * tone(h * 1.64) + filt(n, h * 2) * 1.5) * np.exp(-u * 20)
        if idx != 2:
            y += np.roll(y, len(t) // (4 if idx == 1 else 7)) * 0.55
    elif key in ("ping", "win"):
        y = (tone(990) + 0.32 * tone(1980)) * np.exp(-u * 7)
        if idx == 5:
            y += np.roll(tone(1485) * np.exp(-u * 6), len(t) // 6)
    elif key in ("slide", "lift", "sweep", "reverse"):
        env = [np.sin(np.pi * u) ** 3, u * u, u**3, 1 - u][
            {6: 0, 7: 1, 8: 2, 14: 3}[idx]
        ]
        y = filt(n, 1350 + index * 140) * env + 0.04 * fall(411, -310, 3) * env
    elif key == "drop":
        y = fall(47, 132, 28) * np.exp(-u * 5) + filt(n, 880) * np.exp(-u * 10)
    elif key == "kick":
        y = np.tanh(1.7 * fall(49, 139, 51)) * np.exp(-u * 5.4)
    elif key == "snare":
        y = filt(n, 3200, "high") * 0.38 * np.exp(-u * 6) + fall(172, 87, 88) * np.exp(
            -u * 14
        )
    elif key == "hat":
        y = filt(n, 7450, "high") * np.exp(-u * 9)
    else:
        y = (tone(3900) + tone(2300)) * np.exp(-u * 11)
    return (
        y
        * np.minimum(1, t * 1400)
        * np.minimum(1, (d - t) * 33)
        / max(0.01, abs(y).max())
    )


class Mixer:
    def __init__(self, D):
        self.buf = np.zeros((int(D * SR), 2), np.float32)

    def put(self, t, x, g, pan=0):
        i = round(t * SR)
        if i < 0:
            x = x[-i:]
            i = 0
        if i >= len(self.buf):
            return
        b = self.buf[i : i + len(x)]
        b[:, 0] += x[: len(b)] * g * (1 - pan) ** 0.5
        b[:, 1] += x[: len(b)] * g * (1 + pan) ** 0.5

    def note(self, t, k, n, d, g, p=0):
        self.put(t, voice(k, n, round(d, 3)), g, p)

    def write(self, path):
        a = self.buf
        a[:960] *= np.linspace(0, 1, 960)[:, None]
        a[-11040:] *= np.linspace(1, 0, 11040)[:, None]
        a *= min(6, 0.163 / (np.mean(a * a) ** 0.5 + 0.0005))
        a[:] = 0.88 * np.tanh(a * 1.18)
        with wave.open(str(path), "wb") as f:
            f.setparams((2, 2, SR, 0, "NONE", ""))
            f.writeframes((a * 32767).astype("<i2").tobytes())
