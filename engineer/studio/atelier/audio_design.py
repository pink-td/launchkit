"""Independent original scores. No precomposed harmonic/rhythmic loops."""

from collective import *
from instruments import Mixer, BANK, FX, effect, voice, SR, np, wave
import imageio_ffmpeg, subprocess as sp, math

FF = imageio_ffmpeg.get_ffmpeg_exe()


def num(x, lo, hi):
    return min(hi, max(lo, float(x)))


async def compose(t, variant, brief):
    path = t.path / ("score" + variant + ".json")
    if path.exists():
        return load(path)
    p = (
        """根据团队提案，为这部产品短片写一首有品牌辨识度的全新原创配乐，完全自主写旋律节奏和和声，禁止引用已有乐曲。版本"""
        + variant
        + """。设计有记忆点的短动机、变化发展、底鼓和贝斯呼应、有层次的切分节奏和有意停顿，保留空间给音效，开头有钩子，中间乐队推进，结果有解决感。务必能听出和声逻辑与旋律走向。只返回JSON
{"name":"原创曲名","concept":"简述","bpm":数字,"swing":0到0.18,"bars":[[MIDI根音36到48,三度相对半音,五度相对半音,七度相对半音],...至少8小节],"parts":[{"instrument":"乐器","octave":八度位移整数,"gain":0.05到0.45,"pan":-0.6到0.6,"from":0到1全片起点比例,"to":结束比例,"pattern":[[小节内起拍0到3.99,相对根音半音数或和弦索引字符串如"c1",持续拍数,力度0到1],...],"variation":[同格式的应答乐句]}],"breaks":[[全片位置比例,停顿拍数]],"resolve":["乐器",...]}。每小节4拍，pattern和variation交替，鼓声忽略音高。旋律注意不同和弦下的变调。钢琴或合成器铺底可写同时多个音。每个乐器给足够丰富的音符。乐器仅限 """
        + " ".join(
            list(BANK)
            + [
                "air",
                "bass",
                "clav",
                "mute",
                "pluck",
                "square",
                "pop",
                "saw",
                "glass",
                "ep",
                "sine",
                "fm",
                "glitch",
            ]
            + FX
        )
        + ". "
        + brief
    )
    for i in range(3):
        try:
            a = parsed(await t.ask("music", p, "director", turns=1))
            assert (
                60 <= a["bpm"] <= 190 and len(a["parts"]) >= 4 and len(a["bars"]) >= 4
            )
            for q in a["parts"]:
                for row in q["pattern"]:
                    assert len(row) >= 4
            save(path, a)
            return a
        except (ValueError, KeyError, TypeError, AssertionError):
            p += "\n请严格按示例格式，不得省略字段。"
    raise ValueError("score")


async def proposals(t):
    a = await compose(t, "A", material(t)[:900] + notes(t))
    b = await compose(
        t,
        "B",
        material(t)[:900]
        + notes(t)
        + "另一首采用了以下手法，请彻底改变律动、音色、配器与调性。"
        + J(a)[:420],
    )
    for v, s in zip("AB", [a, b]):
        t.ledger.put("score" + v, s, ["pitch"])
    return [a, b]


def write(m, path):
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, SR, 0, "NONE", ""))
        f.writeframes((np.clip(m.buf, -1, 1) * 32760).astype("<i2").tobytes())


def normalize(f, src, dst):
    cmd = [FF, "-nostdin", "-hide_banner", "-y", "-i", str(f / src), "-af"]
    end = "loudnorm=I=-16:TP=-1.5:LRA=9:print_format=json"
    a = sp.run(
        cmd + [end, "-f", "null", "-"], capture_output=True, check=True
    ).stderr.decode(errors="ignore")
    met = json.loads(a[a.rfind("{") : a.rfind("}") + 1])
    p = ":".join(
        "measured_" + k + "=" + met["input_" + k.lower()]
        for k in ["I", "TP", "LRA", "thresh"]
    )
    b = sp.run(
        cmd
        + [
            end + ":" + p + ":offset=" + met["target_offset"] + ":linear=true",
            "-ar",
            "48000",
            str(f / dst),
        ],
        capture_output=True,
        check=True,
    ).stderr.decode(errors="ignore")
    save(f / (dst + ".meter.json"), json.loads(b[b.rfind("{") : b.rfind("}") + 1]))


def arrange(f, score, plan, variant):
    D = plan["frames"] / 30
    music = Mixer(D)
    fx = Mixer(D)
    beat = 60 / score["bpm"]
    swing = num(score.get("swing", 0), 0, 0.22)
    bars = score["bars"]
    hits = []
    final = D - min(beat * 2.2, 1.3)

    def play(m, k, t, n, d, g, pan=0):
        if t >= D:
            return
        if k in FX:
            m.put(t, effect(k, int(5 + math.sin(15 * t) * 3)), g, pan)
        else:
            m.note(t, k, int(num(n, 24, 100)), num(d, 0.048, 4), g, pan)

    for i in range(math.ceil(final / (4 * beat))):
        bar = bars[i % len(bars)]
        root = int(bar[0])
        for part in score["parts"]:
            k = part["instrument"]
            pattern = (part.get("variation") if i % 2 else None) or part["pattern"]
            for row in pattern:
                b, n, d, g = row[:4]
                b = float(b)
                t = (i * 4 + b + (swing if abs(b % 1 - 0.5) < 0.02 else 0)) * beat
                if (
                    not num(part.get("from", 0), 0, 1)
                    <= t / D
                    < num(part.get("to", 1), 0, 1)
                    or t + 0.09 >= final
                ):
                    continue
                if any(
                    0 <= t - D * float(a) < float(c) * beat
                    for a, c in score.get("breaks", [])
                ):
                    continue
                if str(n).startswith("c"):
                    j = int(n[1:])
                    n = bar[j % len(bar)] if j % len(bar) else 0
                pitch = root + float(n) + int(part.get("octave", 0)) * 12
                play(
                    music,
                    k,
                    t,
                    pitch,
                    min(float(d) * beat, final - t),
                    num(g, 0, 1.2) * num(part.get("gain", 0.2), 0, 0.65),
                    num(part.get("pan", 0), -1, 1),
                )
                if k == "kick":
                    hits.append(t)
    for i, k in enumerate(score.get("resolve", [])):
        bar = bars[0]
        for j, n in enumerate([0, bar[1], bar[2]] if k not in FX + ["bass"] else [0]):
            play(
                music,
                k,
                final + 0.017 * j,
                bar[0] + n + (0 if k == "bass" else 12),
                D - final - 0.08,
                0.2,
            )
    for t in hits:
        a = music.buf[int(SR * (t + 0.025)) : int(SR * (t + 0.19))]
        a *= 1 - 0.18 * np.exp(-np.arange(len(a))[:, None] / 2200)
    for e in plan.get("cues", []):
        t, k, g = e[:3]
        if k in FX:
            play(
                fx,
                k,
                num(t, 0, D),
                50,
                0.1,
                num(g, 0.03, 0.85),
                float(e[3]) if len(e) > 3 else 0,
            )
    for event in plan["events"]:
        if event["op"] in ("click", "fill", "key"):
            play(
                fx,
                "tap" if event["op"] == "click" else "key",
                event["time"],
                50,
                0.1,
                0.28,
                event.get("x", 768) / 1536 - 0.5,
            )
            if event["op"] == "fill":
                for dt in [0.048, 0.113]:
                    play(fx, "key", event["time"] + dt, 50, 0.1, 0.16)
    for b in [music, fx]:
        b.buf[-int(0.34 * SR) :] *= np.linspace(1, 0, int(0.34 * SR))[:, None]
        b.buf[:300] *= np.linspace(0, 1, 300)[:, None]
    music.buf *= 0.135 / (np.sqrt(np.mean(music.buf**2)) + 0.0001)
    # short stereo reflections, leaving transients in the centre
    for channel, delay in enumerate([0.147, 0.221]):
        lag = round(SR * delay)
        music.buf[lag:, channel] += 0.096 * music.buf[:-lag, 1 - channel]
    write(music, f / ("music" + variant + ".wav"))
    write(fx, f / "foley.wav")
    music.buf[:] = np.tanh(music.buf + fx.buf * 0.88)
    write(music, f / ("mix" + variant + ".wav"))
    normalize(f, "mix" + variant + ".wav", "master" + variant + ".wav")


async def trial(r):
    t = Project(r)
    try:
        scores = await proposals(t)
        print(r, [(s["name"], s["bpm"]) for s in scores])
    finally:
        await t.closeall()


if __name__ == "__main__":

    async def main():
        await asyncio.gather(*(trial(r) for r in sys.argv[1:]))

    asyncio.run(main())
