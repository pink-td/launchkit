"""Compose to the cut. Each scene has independent phrase, metre and automation."""

from sequence import *
from audio_design import normalize, write
from instruments import Mixer, BANK, FX, SR, np, effect
import subprocess as sp
from projector import FF

voices = (
    list(BANK)
    + " air bass clav mute pluck square pop saw glass ep sine fm glitch".split()
    + FX
)


def catalog():
    root = Path(os.environ.get("LK_MUSIC", str(DATA / "atelier" / "music")))
    out = {}
    for spec in root.glob("*.json"):
        try:
            a = load(spec)
            wav = spec.with_suffix(".wav")
            if (
                a["license"]
                and a["commercial"] is True
                and sha(wav) == a["sha256"]
                and not wav.is_symlink()
            ):
                out[spec.stem] = (wav, a)
        except (KeyError, OSError, ValueError, TypeError):
            continue
    return out


def describe(wav):
    """Read signal envelopes locally. Neither PCM nor licensing documents leave the host."""
    raw = sp.check_output(
        [
            FF,
            "-nostdin",
            "-loglevel",
            "error",
            "-i",
            str(wav),
            "-t",
            "360",
            "-ac",
            "1",
            "-ar",
            "12000",
            "-f",
            "f32le",
            "-",
        ]
    )
    signal = np.frombuffer(raw, "<f4")
    blocks = signal[: len(signal) // 240 * 240].reshape(-1, 240)
    if len(blocks) < 750:
        raise ValueError("short recording")
    level = 10 * np.log10((blocks**2).mean(axis=1) + 1e-10)
    rise = np.maximum(0, np.diff(level))
    corr = np.array([np.dot(rise[i:], rise[:-i]) for i in range(16, 51)])
    lag = int(corr.argmax()) + 16
    return dict(
        seconds=len(blocks) / 50,
        estimatedBpm=round(3000 / lag, 1),
        energyDb=[round(float(np.mean(g)), 2) for g in np.array_split(level, 12)],
        rhythmic=bool(np.std(rise) > 0.25),
    )


def check_score(data, n):
    families = set(k for part in data["parts"] for k in part["tracks"])
    if (
        not families.intersection({"kick", "bongo", "hat", "snare", "timp"})
        or len(families) < 5
    ):
        raise ValueError("需要节拍乐器，至少有5种音色和旋律发展")
    if len(data["parts"]) != n:
        raise ValueError("one part per scene")
    if not 52 <= float(data["bpm"]) <= 195:
        raise ValueError("tempo")
    for part in data["parts"]:
        if not part["tracks"]:
            raise ValueError("empty")
        for k, notes in part["tracks"].items():
            if k not in voices or not isinstance(notes, list):
                raise ValueError("unknown instrument " + k)
            for note in notes:
                b, m, d, g = map(float, note)
                if (
                    not 0 <= b < 64
                    or not 0 <= m <= 115
                    or not 0 < d <= 20
                    or not 0 <= g <= 1
                ):
                    raise ValueError("note " + str(note))
        if not 1 <= float(part["cycle"]) <= 32:
            raise ValueError("cycle")
        for fx in part.get("fx", []):
            at, key, g = fx
            if key not in FX or not 0 <= float(at) <= 1 or not 0 <= float(g) <= 1:
                raise ValueError(
                    "fx=[u,key,g] 的 u 必须是0~1归一进度，不能填秒或拍数。非法值 "
                    + str(fx)
                )


def measure(x):
    mono = x.mean(1)
    r = mono[: len(mono) // 1200 * 1200].reshape(-1, 1200)
    p = 10 * np.log10((r * r).mean(1) + 1e-9)
    flux = np.maximum(0, np.diff(p))
    return dict(
        curve=[round(float(i.mean()), 1) for i in np.array_split(p, 8)],
        accents=[round((i + 1) / 40, 3) for i in np.where(flux > 6)[0][:70]],
        peak=round(float(abs(mono).max()), 3),
    )


def session(folder, plan, score, tag):
    D = plan["frames"] / 30
    beat = 60 / float(score["bpm"])
    music = Mixer(D)
    foley = Mixer(D)
    sources = catalog()
    cue = []
    for s, part in zip(plan["scenes"], score["parts"]):
        start = s["start"] / 30
        end = s["end"] / 30
        length = end - start
        period = float(part["cycle"]) * beat
        for i, (k, notes) in enumerate(part["tracks"].items()):
            for rep in range(math.ceil(length / period)):
                for b, n, d, g in notes:
                    t = start + rep * period + float(b) * beat
                    if t >= end - 0.015:
                        continue
                    g = float(g) * 0.48
                    pan = (
                        0
                        if k in ("kick", "bass", "snare")
                        else 0.34 * math.sin(1.5 * i + rep * 0.65)
                    )
                    if k in FX:
                        music.put(t, effect(k, rep % 6), g, pan)
                    else:
                        music.note(
                            t,
                            k,
                            max(22, min(99, int(n))),
                            max(0.05, min(5, float(d) * beat, end + 0.16 - t)),
                            g,
                            pan,
                        )
        for u, k, g in part.get("fx", []):
            t = start + float(u) * length
            foley.put(t, effect(k, 2), float(g) * 0.46)
            cue.append([t, k])
        for e in s["events"]:
            t = e["time"]
            key = {
                "click": "press",
                "type": "key",
                "button": "tap",
                "drag": "slide",
                "fill": "key",
                "key": "key",
            }.get(e["op"])
            if not key:
                continue
            foley.put(
                t,
                effect(key, e["id"] % 6),
                0.09,
                (float(e.get("x", 768)) / 1536 - 0.5) * 0.66,
            )
            cue.append([t, key, e["id"]])
            a = music.buf[round(t * SR) : round((t + 0.21) * SR)]
            a *= 1 - 0.26 * np.exp(-np.arange(len(a))[:, None] / 4100)
        if part.get("break"):
            a, b = part["break"]
            if 0 <= a < b <= 1:
                win = music.buf[
                    round((start + a * length) * SR) : round((start + b * length) * SR)
                ]
                x = np.arange(len(win))
                win *= (
                    1 - 0.94 * np.minimum(1, np.minimum(x, len(win) - x) / 500)[:, None]
                )
    selected = score.get("licensed")
    if selected and selected not in sources:
        raise ValueError("licensed track is unavailable")
    if selected:
        wav, license = sources[selected]
        analysis = describe(wav)
        begin = max(0, float(score.get("offset", 0)))
        data = sp.check_output(
            [
                FF,
                "-nostdin",
                "-loglevel",
                "error",
                "-ss",
                str(begin),
                "-i",
                str(wav),
                "-t",
                str(D),
                "-ar",
                str(SR),
                "-ac",
                "2",
                "-f",
                "f32le",
                "-",
            ]
        )
        wavdata = np.frombuffer(data, "<f4").reshape(-1, 2)
        if len(wavdata) < len(music.buf):
            raise ValueError("music selection too short")
        music.buf[:] = wavdata[: len(music.buf)]
    else:
        selected = None
    for bus in (music, foley):
        if not np.isfinite(bus.buf).all():
            raise ValueError("invalid audio")
        bus.buf *= min(8, 0.12 / (float(np.mean(bus.buf**2)) ** 0.5 + 0.0005))
        bus.buf[:400] *= np.linspace(0, 1, 400)[:, None]
        bus.buf[-16000:] *= np.linspace(1, 0, 16000)[:, None]
    if not music.buf.any():
        raise ValueError("silent music")
    music.buf[:] = np.tanh(music.buf)
    write(music, folder / ("music" + tag + ".wav"))
    write(foley, folder / ("effects" + tag + ".wav"))
    if not selected:
        from mastering import space

        music.buf[:] = space(music.buf, float(score["bpm"]))
    music.buf[:] = np.tanh(music.buf + 0.12 * foley.buf)
    write(music, folder / ("mix" + tag + ".wav"))
    normalize(folder, "mix" + tag + ".wav", "master" + tag + ".wav")
    master = folder / ("master" + tag + ".wav")
    audio_hash = sha(master)
    archive = folder / "tracks" / (audio_hash + ".wav")
    if not archive.exists():
        import shutil

        archive.parent.mkdir(exist_ok=True)
        shutil.copyfile(master, archive)
    return dict(
        id=tag,
        source=sources[selected][1]
        if selected
        else "DeepSeek original / local synthesis + samples",
        hash=audio_hash,
        cue=cue,
        analysis=measure(music.buf),
        bpm=license.get("bpm", analysis["estimatedBpm"]) if selected else score["bpm"],
        idea=score["idea"],
    )


def register_audio(t):
    sources = catalog()
    t.ledger.put(
        "scorePolicy",
        dict(
            version=3,
            mode="original-music",
            catalog={k: a["sha256"] for k, (_, a) in sources.items()}
            if sources
            else [],
        ),
    )

    async def compose(tag, goal):
        plan = t.snapshot("cut")
        points = [
            (s["id"], s["seconds"], s["sound"], s["purpose"]) for s in plan["scenes"]
        ]
        options = t.snapshot("soundBrief")["options"]
        style = (
            options[(tag == "B") % len(options)]
            if isinstance(options, list) and options
            else options
        )
        tracks = J({k: describe(wav) for k, (wav, _) in sources.items()})
        prompt = (
            """直接作曲。品牌核心要求：有商业吸引力的快节奏原创广告音乐，鼓律动、低音切分、和声与鲜明主旋律交织，有一瞬抽离然后强劲返回。两版都要令人想跟随节奏，一开始就抓耳，不要纯氛围/长音/提示音堆积。参考短片典型每秒3–4个声音瞬态。前案的无鼓、无脉冲、无旋律等与传播目标冲突的想法一律推翻。旋律有辨识度并随情绪展开。乐句跨场景有呼应，动机变化、错拍、反拍、律动、低频、空间、停顿与高潮。勿使用已有作品。不引用受保护旋律。给各场景分别写谱。返回 {"idea":"听感与动机发展","bpm":数字,"parts":[{"cycle":循环周期拍数,"tracks":{"乐器名":[[起始拍,绝对MIDI音高,持续拍数,力度0到1]]},"fx":[[场景内相对时刻0到1,"音效名",力度0到1]],"break":[0.72,0.84]}]}。break 可省。每个场景重置第0拍，周期内谱会自动重复。轨道中鼓音高写60。每段按秒长编写，尽量简洁，每段不超过32个音符。可用乐器及鼓："""
            + J(voices)
            + "。fx仅限"
            + J(FX)
            + "。场景序号,秒,节奏目的 "
            + J(points)
            + " 方向 "
            + J(style)[:1300]
            + " 用户授权曲库(可选填licensed为可覆盖全片的文件id，offset起始秒，替换合成主轨) "
            + tracks
            + goal
        )
        prompt += (
            "\n配乐人负责节奏时尚感，不要8bit游戏音乐。"
            + (
                "A版：设计有真实乐器层次、弹跳爵士律动、明快灵巧的现代原创乐段，丰富和声与漂亮的切分。"
                if tag == "A"
                else "B版：设计硬朗动感的低频、鼓组与合成器/弦乐反差，旋律逐渐升高强化吸引力。"
            )
            + "不要堆叠音效。"
        )
        fail = ""
        for _ in range(4):
            m = await t.llm(
                "music",
                [
                    dict(
                        role="system",
                        content="原创音乐制作人。返回严格JSON，不带说明。不引用现有音乐。",
                    ),
                    dict(role="user", content=prompt + fail),
                ],
                cap=9000,
            )
            try:
                score = parsed(m["content"])
                check_score(score, len(points))
                break
            except (KeyError, TypeError, ValueError, AttributeError) as ex:
                fail = "修复" + str(ex)[:200]
        else:
            raise ValueError(fail)
        save(t.path / ("composition" + tag + ".json"), score)
        return await asyncio.to_thread(session, t.path, plan, score, tag)

    for tag in "AB":
        t.register(
            "mix" + tag,
            "music",
            ["cut", "soundBrief", "scorePolicy"],
            lambda g, x=tag: compose(x, g),
            lambda d, x=tag: (
                (t.path / ("master" + x + ".wav")).exists()
                and sha(t.path / ("master" + x + ".wav")) == d["hash"]
            ),
        )

    async def select(goal):
        evidence = [t.snapshot(k) for k in ["mixA", "mixB"]]

        def check(d):
            if d["choose"] not in ["A", "B"]:
                raise ValueError("choose A or B")

        return await t.decide(
            "director",
            "品牌要求有明显旋律和节奏推动，拒绝纯氛围和无鼓持续音。根据分段能量、实际音头、剧情节奏、动机比较两个试听候选。只看到信号分析，不能声称听过。选择 choose A或B 并写 reason。"
            + J(evidence)
            + J(briefplan(t.snapshot("cut")))
            + goal,
            "choose reason",
            valid=check,
        )

    t.register("soundLock", "director", ["mixA", "mixB"], select)


async def test(repo):
    t = Crew(repo)
    try:
        attach(t)
        register_audio(t)
        await t.complete(["soundLock"])
    finally:
        await t.close()


if __name__ == "__main__":
    asyncio.run(test(sys.argv[1]))
