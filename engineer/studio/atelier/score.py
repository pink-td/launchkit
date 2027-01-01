"""Compose to the cut. Each scene has independent phrase, metre and automation."""

from sequence import *
from audio_design import normalize, write
from instruments import Mixer, BANK, LAYERS, FX, SR, np, effect
import subprocess as sp
from projector import FF
from phrasing import performed

voices = (
    list(BANK)
    + " felt reed sub bow prism brushed air bass clav mute pluck square pop saw glass ep sine fm glitch".split()
    + FX
)


SAMPLES = Path(__file__).with_name("samples")


def checked_bank(root=SAMPLES):
    doc = load(root / "sources.json")
    required = {str(i)+".wav" for i, _ in BANK.values()}
    files = doc.get("files", [])
    if (doc.get("license") != "CC0-1.0" or not doc.get("source")
            or len(files) != len(required) or {r["file"] for r in files} != required):
        raise ValueError("unverified sample catalogue")
    for row in files:
        path = root / row["file"]
        if (not row["url"].startswith("https://raw.githubusercontent.com/sgossner/VSCO-2-CE/")
                or path.is_symlink() or sha(path) != row["sha256"]):
            raise ValueError("sample evidence mismatch: " + path.name)
    return doc


def provenance(score, sources):
    selected = score.get("licensed")
    if selected:
        if selected not in sources:
            raise ValueError("licensed track is unavailable")
        return dict(kind="licensed", track=selected, grant=sources[selected][1])
    used = {BANK[LAYERS.get(key,key)][0] for part in score["parts"]
            for key, notes in part["tracks"].items() if notes and (key in BANK or key in LAYERS)}
    bank = checked_bank()
    return dict(kind="original", synthesis="local", score=digest(score),
                samples=[row for row in bank["files"] if int(Path(row["file"]).stem) in used],
                library=bank["source"], license=bank["license"], scope="commercial-video-sync")


def current_rights(rights):
    if not isinstance(rights, dict):
        return False
    if rights.get("kind") == "licensed":
        track = catalog().get(rights.get("track"))
        return bool(track and track[1] == rights.get("grant"))
    if rights.get("kind") != "original" or not rights.get("score"):
        return False
    bank = checked_bank()
    return (rights.get("license") == bank["license"] and rights.get("library") == bank["source"]
            and rights.get("scope") == "commercial-video-sync"
            and all(row in bank["files"] for row in rights["samples"]))


def catalog():
    root = Path(os.environ.get("LK_MUSIC", str(DATA / "atelier" / "music")))
    out = {}
    for spec in root.glob("*.json"):
        try:
            a = load(spec)
            wav = spec.with_suffix(".wav")
            proof = root / a["evidence"]
            if (
                isinstance(a["license"], str) and a["license"].strip()
                and isinstance(a["source"], str) and a["source"].strip()
                and a["confirmed"] is True and a["scope"] == "commercial-video-sync"
                and not spec.is_symlink() and proof.name == a["evidence"]
                and proof.is_file() and not proof.is_symlink() and proof.stat().st_size > 0
                and proof.suffix.lower() in (".pdf", ".txt", ".md")
                and sha(proof) == a["evidenceHash"]
                and a["commercial"] is True
                and sha(wav) == a["sha256"]
                and not wav.is_symlink()
            ):
                out[spec.stem] = (wav, {k:a[k] for k in (
                    "source","license","commercial","scope","confirmed","evidence",
                    "evidenceHash","sha256","bpm") if k in a})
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
    if not families or not any(
        notes for part in data["parts"] for notes in part["tracks"].values()
    ):
        raise ValueError("empty score")
    if len(data["parts"]) != n:
        raise ValueError("one part per scene")
    if not 52 <= float(data["bpm"]) <= 195:
        raise ValueError("tempo")
    for part in data["parts"]:
        for option in ("asWritten", "essentialOnly"):
            if option in part and type(part[option]) is not bool:
                raise ValueError("expected boolean " + option)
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
        if "break" in part:
            a, b = part["break"]
            if (
                type(a) not in (float, int)
                or type(b) not in (float, int)
                or not 0 <= a < b <= 1
            ):
                raise ValueError("break bounds")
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
    from groove import pulse_map
    alignment=[]
    omitted=[]
    D = plan["frames"] / 30
    beat = 60 / float(score["bpm"])
    music = Mixer(D)
    foley = Mixer(D)
    sources = catalog()
    rights = provenance(score, sources)
    cue = []
    strong = set(score.get("sync", []))
    timing = []
    pulse = Mixer(D)
    downbeats = []
    swing = max(0, min(0.20, float(score.get("swing", 0))))
    from arrangement import phrase_dynamics
    dynamics=phrase_dynamics(plan,score,beat,swing)
    adjusted=[]
    for s, part in zip(plan["scenes"], score["parts"]):
        start = s["start"] / 30
        end = s["end"] / 30
        length = end - start
        period = float(part["cycle"]) * beat
        # A cut can happen between beats. Keep rhythmic phase across cuts unless the composer requests a reset.
        first = (
            start if part.get("reset") else math.ceil((start - 0.00001) / beat) * beat
        )
        for i, (k, notes) in enumerate(part["tracks"].items()):
            if i == 0:
                warp, cues = pulse_map(s,part,score,first,beat,swing)
                alignment.extend(cues)
            for rep in range(math.ceil(length / period)):
                for b, n, d, g in notes:
                    nbeat = float(b)
                    if nbeat >= float(part["cycle"]):
                        continue
                    t = (
                        first
                        + rep * period
                        + (nbeat + (swing if abs(nbeat % 1 - 0.5) < 0.02 else 0)) * beat
                    )
                    if t >= end - 0.015:
                        continue
                    gain=dynamics.get((s["id"],k,round(t,5)),1.)
                    t = warp(t)
                    if gain!=1.:
                        adjusted.append([s["id"],k,round(t,5),gain])
                    g = float(g) * 0.48 * gain
                    if k in ("hat", "brushed", "tick"):
                        g *= 0.25
                    if k == "kick":
                        downbeats.append(t)
                    if k in (
                        "kick",
                        "snare",
                        "hat",
                        "brushed",
                        "tick",
                        "bongo",
                        "timp",
                    ):
                        bus = pulse
                    else:
                        bus = music
                    timing.append([round(t, 5), s["id"], k, int(n), round(g, 4)])
                    pan = (
                        0
                        if k in ("kick", "bass", "snare")
                        else 0.34 * math.sin(1.5 * i + rep * 0.65)
                    )
                    if k in FX:
                        bus.put(t, effect(k, rep % 6), g, pan)
                    else:
                        bus.note(
                            t,
                            k,
                            max(22, min(99, int(n))),
                            max(0.05, min(5, float(d) * beat + (.12 if k=="felt" else 0), end + .16 - t)),
                            g,
                            pan,
                        )
        for u, k, g in part.get("fx", []):
            t = start + float(u) * length
            foley.put(t, effect(k, 2), float(g) * (0.17 if k in ("sweep","lift","reverse","slide") else 0.39))
            cue.append([t, k])
        for e in s["events"]:
            if part.get("essentialOnly") and e["id"] not in strong:
                omitted.append(e["id"])
                continue
            t = e["time"]
            key = {
                "click": "press",
                "type": "key",
                "button": "tap",
                "drag": "slide",
                "scroll": "slide",
                "fill": "key",
                "key": "key",
            }.get(e["op"])
            if not key:
                continue
            foley.put(
                t,
                effect(key, e["id"] % 6),
                0.21 if e["id"] in strong else 0.075,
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
    from arrangement import build_ensemble, shape_phrases

    added, strokes = build_ensemble(music, pulse, plan, score, timing, beat)
    downbeats.extend(strokes)
    for at in downbeats:
        a = music.buf[round(at * SR) : round((at + min(0.36, 0.68 * beat)) * SR)]
        a *= 1 - 0.31 * np.exp(-np.arange(len(a))[:, None] / (SR * 0.084))
    for s, part in zip(plan["scenes"], score["parts"]):
        if not part.get("break"):
            continue
        a, b = part["break"]
        if 0 <= a < b <= 1:
            start = s["start"] / 30
            length = (s["end"] - s["start"]) / 30
            data = pulse.buf[
                round((start + a * length) * SR) : round((start + b * length) * SR)
            ]
            x = np.arange(len(data))
            data *= 1 - np.minimum(1, np.minimum(x, len(data) - x) / 530)[:, None]
    music.buf += pulse.buf
    answers = shape_phrases(music, plan, score, timing, alignment, beat)
    added.extend(answers)
    alignment.extend([eid, "answer", at, at] for at, _, _, eid in answers)
    save(
        folder / ("timing" + tag + ".json"),
        dict(notes=timing, dynamics=adjusted, actions=cue, hardSync=sorted(strong),
             ensemble=added, alignment=alignment, omittedActions=omitted,
             asWritten=[s["id"] for s,part in zip(plan["scenes"],score["parts"]) if part.get("asWritten")]),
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
        bus.buf *= min(8, .92/max(.001,float(np.abs(bus.buf).max())), 0.12 / (float(np.mean(bus.buf**2)) ** 0.5 + 0.0005))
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
    from mastering import focus_mix
    music.buf[:] = focus_mix(music.buf, foley.buf, cue, alignment, strong)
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
        timingHash=sha(folder / ("timing" + tag + ".json")),
        clock=audio_clock(plan),
        frames=plan["frames"],
        stems={stem:sha(folder / (stem+tag+".wav")) for stem in ("music","effects","mix")},
        rights=rights,
        source=sources[selected][1]
        if selected
        else "DeepSeek original / local synthesis + samples",
        hash=audio_hash,
        cue=cue,
        analysis=measure(music.buf),
        alignment=alignment,
        bpm=license.get("bpm", analysis["estimatedBpm"]) if selected else score["bpm"],
        idea=score["idea"],
    )


def audio_clock(plan):
    return digest([[s["id"],s["start"],s["end"],
                    [[e["id"],e["op"],e["time"]] for e in s["events"]]]
                   for s in plan["scenes"]])


def verified_mix(folder, tag, rec, plan=None):
    import wave
    try:
        if plan is not None and (rec.get("clock") != audio_clock(plan)
                                 or rec["frames"] != plan["frames"]):
            return False
        timing_file = folder / ("timing" + tag + ".json")
        if timing_file.is_symlink() or sha(timing_file) != rec.get("timingHash"):
            return False
        timing = load(timing_file)
        if timing["actions"] != rec["cue"] or timing["alignment"] != rec["alignment"]:
            return False
        moments = {eid: t for t, _, eid in (c for c in rec["cue"] if len(c)==3)}
        if not set(timing["hardSync"]).issubset(moments):
            return False
        if plan is not None:
            times = {e["id"]:e["time"] for s in plan["scenes"] for e in s["events"]}
            if any(times.get(k) != v for k,v in moments.items()):
                return False
        if not current_rights(rec["rights"]):
            return False
        for stem in ("music", "effects", "mix", "master"):
            file = folder / (stem+tag+".wav")
            expected = rec["hash"] if stem=="master" else rec["stems"][stem]
            if not file.is_file() or file.is_symlink() or sha(file)!=expected:
                return False
            with wave.open(str(file)) as src:
                if (src.getsampwidth()!=2 or src.getframerate()!=SR or src.getnchannels()!=2 or
                        abs(src.getnframes()-rec["frames"]*SR/30)>1):
                    return False
                if stem=="master":
                    samples = np.frombuffer(src.readframes(src.getnframes()), "<i2")
                    if (samples.size!=2*src.getnframes() or not samples.any()
                            or samples.max()>=32767 or samples.min()<=-32768
                            or np.max(np.abs(samples[-2:]))>256):
                        return False
        return True
    except (KeyError, ValueError, TypeError, OSError, EOFError, wave.Error):
        return False


def register_audio(t):
    from studio_room import register as room

    room(t)
    import blocking
    blocking.register(t)
    sources = catalog()
    t.ledger.put(
        "scorePolicy",
        dict(
            version=5,
            engine=[
                sha(Path(__file__).with_name(file))
                for file in (
                    "score.py",
                    "score_pair.py",
                    "instruments.py",
                    "mastering.py",
                    "arrangement.py",
                    "groove.py",
                )
            ],
            mode="original-music",
            samples=digest(checked_bank()),
            catalog={k: digest(a) for k, (_, a) in sources.items()}
            if sources
            else [],
        ),
    )

    from score_pair import Drafts
    drafts = Drafts()

    async def compose(tag, goal):
        plan = performed(t)
        # A missing stem does not justify paying for a new commission. Only restore
        # the exact written score while its dependencies are still current.
        previous = t.snapshot("mix"+tag)
        if not goal and previous and previous.get("frames")==plan["frames"]:
            score_file = t.path / ("composition"+tag+".json")
            saved = load(score_file)
            if (saved and previous.get("rights",{}).get("score")==digest(saved)
                    and all(t.ledger.head(k) == h for k,h in previous.get("inputs",{}).items())
                    and previous.get("inputs")):
                check_score(saved, len(plan["scenes"]))
                restored = await asyncio.to_thread(session, t.path, plan, saved, tag)
                return dict(restored, inputs=previous["inputs"])
        points = [
            (s["id"], s["seconds"], s["sound"], s["purpose"]) for s in plan["scenes"]
        ]
        meeting = t.snapshot("concert")
        blocks = t.snapshot("blocking")["tracks"]
        from studio_room import requires_rewrite
        if requires_rewrite(meeting["brief"]) and "musicChoice" not in meeting["brief"]:
            raise ValueError("导演已拒绝原配乐，需重新裁决后才能作曲")
        style = meeting["music"][tag]
        tracks = J({k: describe(wav) for k, (wav, _) in sources.items()})
        prompt = (
            """为发布片创作可独立欣赏的完整原创音乐。遵守已协商的方向与节奏留白。设计能记住的原创动机，按场替换和声、配器、节奏重音，注意低频空间、推进与结束式。不能引用现有作品。精确看每场可用拍数。返回 {"idea":"听感与动机发展","bpm":数字,"parts":[{"cycle":循环周期拍数,"tracks":{"乐器名":[[起始拍,绝对MIDI音高,持续拍数,力度0到1]]},"fx":[[场景内相对时刻0到1,"音效名",力度0到1]],"break":[0.72,0.84]}]}。break 可省。默认在全局下一拍进场，可用每场reset:true重置拍点，顶层swing取0至0.16。每场只写长度小于cycle的拍位，整周期自动循环。felt为毡音键盘，sub低音，bow弓弦，prism泛音拨弦，brushed为沙锤。节奏和弦乐均允许留白。轨道中鼓音高写60。如有意只留稀疏独奏请在顶层提供ensemble:false，否则有低音和旋律时会按动机加和声与鼓组。每段按秒长编写，尽量简洁，每段不超过32个音符。可用乐器及鼓："""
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
        if "direction" in plan:
            direction = plan["direction"]
            prompt = prompt.replace("按场替换和声、配器、节奏重音", "依据情绪发展安排乐句，允许跨场延续、无鼓段或留白")
            prompt += J([direction["intent"]["sound"], direction["ruling"]["sound"]])
            if "soundPlan" in direction:
                prompt += "前期意图，冲突时以本轮裁决和实拍锚点为准 "+J(direction["soundPlan"])
        prompt += (
            "\n配乐人负责节奏时尚感，不要8bit游戏音乐。"
            + (
                "A 依据本片第一种声音构想作曲，节奏与主要对象的动作呼应。"
                if tag == "A"
                else "B 依据本片另一种声音构想，重新安排主音色、节奏密度和留白，不能只变速。"
            )
            + "不要堆叠音效。"
        )
        prompt += J(
            dict(
                anchors=meeting["brief"]["hits"],
                events=[[e["id"], e["time"], round(blocks[str(e["id"])]["turn"]/30,3)] for e in plan["events"]],
                decision=meeting["brief"]["decisions"]["music"],
            )
        )
        prompt += " events每行是事件号、动作秒、动效师提交的结果转折秒。用旋律回应结果，保留弱起与呼吸。开头要有明确辨识度的动机。请为各段写出不同的句尾和力度。必须严格使用已定bpm。曲谱中全部key只能来自给定清单，不得嵌套额外层级。"
        sound_decisions=meeting["brief"].get("soundDecisions",{}) if "direction" in plan else {}
        if sound_decisions:
            prompt += "已采纳的声音约束将用于两版配乐，按裁决创作，勿以手写音效填回刻意留白。" + J(sound_decisions)
        if "direction" in plan:
            prompt += ("每个 part 可独立设置布尔 asWritten=true 只演奏原谱，不自动添加打击、铺底及旋律回应。"
                       "如需无鼓段还须省去谱内鼓轨。essentialOnly=true 只给硬同步事件自动配拟音。"
                       "手写 fx 保留。按视听主次选择，不要求每个动作都踩点。")
        inputs = {k:t.ledger.head(k) for k in dependencies}
        peer = "B" if tag == "A" else "A"
        other = t.snapshot("mix"+peer) or {}
        saved_peer = None
        if "direction" in plan and other.get("inputs")==inputs:
            candidate = load(t.path / ("composition"+peer+".json"))
            if candidate and provenance(candidate,sources)==other["rights"]:
                saved_peer = candidate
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
                if "direction" in plan:
                    drafts.offer(tag,digest(inputs),score,saved_peer)
                break
            except (KeyError, TypeError, ValueError, AttributeError) as ex:
                fail = "修复" + str(ex)[:200]
        else:
            raise ValueError(fail)
        if sound_decisions:
            from intent import apply_sound
            apply_sound(score,sound_decisions)
        score["sync"] = meeting["brief"]["hits"]
        score["turns"] = {k:v["turn"] for k,v in blocks.items()}
        save(t.path / ("composition" + tag + ".json"), score)
        rendered = await asyncio.to_thread(session, t.path, plan, score, tag)
        return dict(rendered, inputs=inputs)

    dependencies = ["cut", "soundBrief", "scorePolicy", "concert", "blocking"]
    for tag in "AB":
        t.register(
            "mix" + tag,
            "music",
            dependencies,
            lambda g, x=tag: compose(x, g),
            lambda d, x=tag: verified_mix(t.path, x, d, performed(t)),
        )

    async def select(goal):
        evidence = [t.snapshot(k) for k in ["mixA", "mixB"]]

        from score_pair import check_ruling, validate_pair
        plan = performed(t)
        comparison = ""
        required = "choose reason"
        if "direction" in plan:
            scores = [load(t.path / ("composition"+tag+".json")) for tag in "AB"]
            for tag,score,record in zip("AB",scores,evidence):
                if not verified_mix(t.path,tag,record,plan):
                    raise ValueError("invalid music stems or timing: "+tag)
                if provenance(score,sources) != record["rights"] or record["clock"] != audio_clock(plan):
                    raise ValueError("stale music evidence")
            summary = validate_pair(scores,evidence)
            required += " Aopening Aturn Aending Alimit Bopening Bturn Bending Blimit"
            comparison = ("逐版针对本片写开场、转折、收束如何支持画面及局限，各字段为一句话。"
                          "谱面差异只供排除重复，不能证明听感。"+J(summary))

        def check(d):
            if comparison:
                check_ruling(d)
            if d["choose"] not in ["A", "B"]:
                raise ValueError("choose A or B")

        return await t.decide(
            "director",
            "请根据创意方向判断。根据分段能量、实际音头、剧情节奏、动机比较两个试听候选。只看到信号分析，不能声称听过。选择 choose A或B 并写 reason。"
            + J(evidence)
            + J(briefplan(plan))
            + comparison + goal,
            required,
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
