"""Only pinned media is exportable. A technical candidate always needs an audience review."""

from choreography import *
from picture import Blank
from screening import watch, evidence_titles
from integrity import approved_media, archive_print
from repair_guard import attempt as attempt_repair
import shutil
import timeline_lock
import reading


def effective_story(t, p=None):
    if p is None:
        p = plan_for(t)
    return dict(
        brand=p["brand"],
        task=t.snapshot("sourceCopy"),
        **({"direction":p["direction"]} if "direction" in p else {}),
        scenes=[
            dict(id=s["id"], words=s["words"], actions=len(s["events"]))
            for s in p["scenes"]
        ],
    )


def text_summary(t):
    a = t.snapshot("assembly")
    return dict(
        measured=a["profile"],
        scenes=a["scenes"],
        claims=t.snapshot("inspection"),
        story=effective_story(t),
        sound=t.snapshot("soundLock"),
        observed=t.snapshot("visualRead"),
    )


def classify_repair(order, scene, material, capture):
    # Distinguish source failure from an editorial omission using the uncaptioned evidence.
    target = order["returnTo"]
    if target == "none":
        return order
    window = material.get("resultWindow")
    if (window and window["review"]=="short" and order.get("kind")=="story"
            and target in ("builder","motion","director")):
        task = (f"核对动作 {window['event']} 的真实结果，需连续阅读 {window['required']} 帧。"
                "先检查原片，再按实际结果重剪与调整乐句；缺失时补拍或撤掉主张。"
                "不得绘制或冻结产品状态代替实拍。")
        return dict(order,returnTo="director",task=task)
    if order.get("kind") == "audio":
        return dict(order, returnTo="music")
    if order.get("kind") in ("composition","camera"):
        return dict(order, returnTo="motion")
    if order.get("kind") == "copy":
        return dict(order, returnTo="marketing")
    if not scene["events"]:
        if (target=="builder" and order.get("kind")=="source" and material.get("used")==0
                and not material.get("missing") and not scene.get("words")):
            return dict(order, returnTo="none", reason="纯图形场无实拍任务，不因未使用素材发起补拍")
        return dict(order, returnTo="motion") if target == "builder" else order
    if order.get("kind")=="source" and target in ("builder","motion","director"):
        if capture is False:
            return dict(order, returnTo="builder")
        if capture is None:
            return dict(order, returnTo="director",
                        task="先核实原始证据或收窄未验证的主张。"+order["task"])
        target = "motion"
        order = dict(order,returnTo=target)
    if target not in ("builder", "motion", "director"):
        return order
    if (
        material["missing"]
        or material["offscreenPointer"]
        or order.get("kind") == "composition"
        or (target == "builder" and capture is True)
    ):
        return dict(
            order,
            returnTo="motion",
            task="保留录像，修正当前镜头取景、可读性或遮挡。" + order["task"],
        )
    if target == "builder" and capture is not False:
        return dict(
            order,
            returnTo="director",
            task="未确认原始证据不足。先撤回未验证的主张或改用已有动作。"
            + order["task"],
        )
    return order


async def critique(t, goal):
    ctx = text_summary(t)
    autonomous = "direction" in ctx["story"]
    flagged = reading.questions(ctx["scenes"]) if autonomous else {}
    review = ""
    if flagged:
        review = ("对以下场次提供 readingReview 对象，键为场号字符串，每项 decision=keep/revise/unresolved，"
                  "reason 结合可见结果、阅读和乐句证据解释。区分有效停留、重复冻帧、延迟出现与裁切。原生状态未稳定应交导演核对或重剪，禁止动效代画结果。"
                  "资料不足用 unresolved，不能单凭抽样数值否定静止镜头。"+J(flagged))

    def valid(d):
        reading.verify_response(d,flagged)
        if d["returnTo"] not in (
            "director",
            "motion",
            "music",
            "builder",
            "none",
            "research",
            "marketing",
        ):
            raise ValueError("returnTo")
        if d["kind"] == "camera" and autonomous:
            from camera_repair import evidence
            if type(d["scene"]) != int or not 0 <= d["scene"] < len(ctx["scenes"]):
                raise ValueError("scene number")
            evidence(d,plan_for(t)["scenes"][d["scene"]],ctx["scenes"][d["scene"]])
        elif d["kind"] not in ("composition", "copy", "source", "story", "audio", "none"):
            raise ValueError("invalid finding kind")
        if type(d["scene"]) != int or not 0 <= d["scene"] < len(ctx["scenes"]):
            raise ValueError("scene number")

    result = await t.decide(
        "review",
        "你审的是成片日志、信号统计和叙事，不得假称看过画面、听过音频。纯图形、动态文字、品牌场景本就不应使用实拍，used=0 在无实际事件的场景合法。missing 数组才标识有实拍计划却没有出现的动作。指出最严重的一项可执行缺陷，只有能证实且能通过实际重新制作改善才退回。静止占比quietFrames，视觉变化motion，音头accentRate只作参考。镜头漏用、焦点错失、声画错位、重复、文案跨越证据都需要核查。另给 kind 取 composition(遮挡裁切)、copy(文案)、source(原片缺结果)、story、audio 或 none。返回 verdict 结论，scene 场景号从0起，returnTo 写 motion(换该场动画)、music(重写音乐)、director(重剪)、builder(重拍)、research、marketing 或 none，task 具体修改要求和验收依据。仅推测或主观不确定留待用户审片。"
        + ("resultWindow 是末动作变化点在渲染帧中可辨的抽样跨度，short 核对延迟、遮挡或切走，unmeasured 需另看画面，不能据数值自动通过或否定。相机轨迹中 stableTail 为末尾构图稳定帧数，不等于结果真实可见。zoomReversals 与 actorOverlap 列缩放反转和对象同动的待核帧。若移动确实遮挡操作或结果，可用 kind=camera 加 event 真实编号，指出冲突时刻和稳镜复验条件。"
           "运动量不是审美评分，不得因静止或有变化单独退回。声音疲劳和主观适配未试听保留未评。" if autonomous else "")
        + review + J(ctx)[:14000]
        + goal,
        "verdict scene returnTo task kind" + (" readingReview" if flagged else ""),
        valid=valid,
    )
    if not flagged:
        result.pop("readingReview",None)
    return result


async def revise(t, order, author="review"):
    target = order["returnTo"]
    if target == "none":
        return False
    if target == "motion" and order.get("kind") == "camera":
        from camera_repair import repair
        return repair(t, order, plan_for(t))
    if target == "marketing" and order.get("kind") == "copy":
        # Remove an unsubstantiated line without invalidating footage, music, or the campaign brief.
        i = str(order["scene"])
        graphic = not t.snapshot("cut")["scenes"][int(i)]["events"]
        old = t.snapshot("typeMap")
        copy = dict(old.get("copy", {}))
        withdrawn = set(old.get("withdrawn", []))
        if i in withdrawn or (not graphic and copy.get(i) == ""):
            return False
        copy[i] = ""
        if graphic:
            withdrawn.add(i)
        previous = t.ledger.head("typeMap")
        updated = t.ledger.put(
            "typeMap", dict(old, copy=copy, withdrawn=sorted(withdrawn)), ["artDirection"], expected=previous
        )
        t.ledger.put(
            "repair." + digest([previous, i]),
            dict(old=previous, new=updated, reason=order["task"]),
        )
        t.note("marketing", "review", "withdrawn", dict(scene=i, version=updated))
        return True
    label = {
        "director": "cut",
        "music": "mix" + t.snapshot("soundLock")["choose"],
        "motion": "scene." + str(order["scene"]),
        "builder": "take",
        "research": "understanding",
        "marketing": "position",
    }[target]
    job = str(order["task"])[:1000]
    token = digest([label, job, t.ledger.head(label)])
    if t.ledger.head("repair." + token):
        return False
    t.note(author, target, "finding", dict(task=job, scope=label))
    previous = t.ledger.head(label)
    try:
        await t.execute(label, author, job, fresh=True)
        if not t.ledger.head(label):
            return False
        t.ledger.put(
            "repair." + token, dict(old=previous, new=t.ledger.head(label), reason=job)
        )
        return t.ledger.head(label) != previous
    except (RuntimeError, ValueError) as ex:
        if isinstance(ex, costs.Halt) or str(ex) == "DeepSeek HTTP 402":
            raise
        t.note(target, author, "blocked", dict(error=str(ex)[:400]))
        if not t.ledger.head(label):
            raise
        return False


def approval_clock(t, plan):
    take = t.snapshot("take")
    reader = Reader(t.path / take["folder"]) if take.get("folder") and plan["events"] else Blank()
    try:
        keys = ("cut", "assembly", "soundLock", "take", "plates", "typeMap",
                "blocking", "concert", "mix" + plan["score"])
        keys += ("story","artDirection","cameraRepair")
        heads = {key:t.ledger.head(key) for key in keys}
        clock = timeline_lock.seal(plan, heads, reader.index)
        clock["heads"] = heads
        return clock
    finally:
        reader.file.close()


async def approve(t, goal):
    plan = plan_for(t)
    clock = approval_clock(t, plan)
    story = effective_story(t, plan)
    story["timeline"] = dict(version=clock["version"], frames=clock["frames"],
                             intervals=[[r["start"],r["end"]] for r in clock["parts"]],
                             holds=clock["holds"])
    selection = story.get("direction", {}).get("selection", {})
    review_edit = selection and (selection["removed"] or any(
        row.get("landingDetail") for row in story["direction"]["attention"]))
    if review_edit:
        selected = selection["selected"]
        story["editReview"] = dict(
            proposedCount=len(selection["proposed"]), selectedCount=len(selected),
            omitted=[i for i in selection["kept"] if i not in selected],
            continuousViews=[dict(event=row["events"], detail=row["landingDetail"])
                             for row in story["direction"]["attention"] if row.get("landingDetail")])
        goal += "另给 editVerdict 对象，仅判本版剪辑逻辑，含 approved 布尔值和 reason 说明删减前后信息差异及连续视角是否重复操作。独立判断整片发布阻断，剪辑决定不能解除其他阻断。"
    s = t.snapshot("critique")
    data = await t.decide(
        "director",
        "请逐条核对实拍、文案、音画信号和审片决定。不得声称自己看过音视频。没有事件的场景允许纯图形和动态字，missing数组为空则没有漏用已选事件。记录summary及releaseBlockers数组。候选仅供人工诊断，存在阻断项不能标成可发布。"
        + J([s, story, t.snapshot("assembly")["profile"]])
        + goal,
        "summary releaseBlockers" + (" editVerdict" if review_edit else ""),
        src="review",
    )
    if not isinstance(data.get("releaseBlockers"), list):
        raise ValueError("invalid release blockers")
    data["releaseBlockers"].extend(reading.unresolved(s))
    if review_edit:
        verdict = data["editVerdict"]
        if (not isinstance(verdict, dict) or type(verdict.get("approved")) is not bool
                or not isinstance(verdict.get("reason"), str) or not verdict["reason"].strip()):
            raise ValueError("missing editorial decision")
        if not verdict["approved"]:
            data["releaseBlockers"].append(dict(kind="edit", unresolved=verdict["reason"]))
    if s["returnTo"] != "none":
        data["releaseBlockers"].append(dict(scene=s["scene"], unresolved=s["task"]))
    # An empty director verdict cannot dismiss an outstanding capture request.
    pickup = (t.snapshot("inspection") or {}).get("pickup")
    if pickup:
        data["releaseBlockers"].append(dict(
            kind="source", unresolved=pickup, inspection=t.ledger.head("inspection"),
            nextStep="补拍并复核，或由导演收缩主张后重新核验素材"))
    timeline_lock.match(clock, approval_clock(t, plan_for(t)))
    return dict(
        timeline=clock,
        decision=data,
        assembly=t.ledger.head("assembly"),
        score=t.ledger.head("soundLock"),
        cut=t.ledger.head("cut"),
        humanApproved=False,
    )


def revision_stop(db, target):
    # Only automatic review counts against these limits. Restarts must not reset them.
    scopes = {
        "director": "cut",
        "research": "understanding",
        "marketing": "position",
        "builder": "take",
    }
    label = scopes.get(target)
    if (
        label
        and db.execute(
            "select 1 from jobs where src='review' and goal like ?", (label + " %",)
        ).fetchone()
    ):
        return "已有同类大范围返工，需确认新增证据后再开工"
    done = db.execute(
        "select count(*) from heads where scope like 'repair.%' and state='current'"
    ).fetchone()[0]
    if done >= 3:
        return "本项目自动返工已达三次"
    return ""


async def review_cut(t):
    await animatic(t)

    async def frame_read(goal):
        return await watch(t, t.path / t.snapshot("assembly")["file"], plan_for(t))

    t.register("visualRead", "review", ["assembly"], frame_read)

    async def verify_copy(goal):
        return await evidence_titles(t, plan_for(t))

    t.ledger.put("copyPolicy", digest([sha(HERE / "screening.py"), t.ledger.head("concert"), t.ledger.head("understanding")]))
    t.register("sourceCopy", "marketing", ["take", "cut", "copyPolicy"], verify_copy)
    t.register(
        "critique",
        "review",
        ["assembly", "inspection", "visualRead"],
        lambda goal: critique(t, goal),
    )
    t.ledger.put("approvalPolicy", digest(["creative-heads-v2-edit-verdict", sha(HERE / "timeline_lock.py")]))
    t.register(
        "candidate",
        "director",
        ["assembly", "critique", "soundLock", "cut", "inspection", "approvalPolicy"],
        lambda goal: approve(t, goal),
    )
    for attempt in range(4):
        await t.execute("visualRead", "director")
        correction = await t.execute("sourceCopy", "review")
        if (
            t.snapshot("typeMap").get("screened") != t.ledger.head("sourceCopy")
            and (correction["copy"] or correction.get("withdrawn"))
        ):
            old = t.snapshot("typeMap")
            t.ledger.put(
                "typeMap",
                dict(
                    old, screened=t.ledger.head("sourceCopy"), copy=correction["copy"],
                    copyAt=correction.get("copyAt",{}),
                    withdrawn=sorted(set(old.get("withdrawn",[])) | set(correction.get("withdrawn",[])))
                ),
                ["artDirection"],
            )
            await animatic(t)
            await t.execute("visualRead", "director")
        order = await t.execute("critique", "director")
        i = order["scene"]
        scene = plan_for(t)["scenes"][i]
        proof = correction.get("evidence")
        lines = proof.get("lines", []) if isinstance(proof, dict) else []
        proved = next(
            (row.get("proved") for row in lines if str(row.get("id")) == str(i)
             and type(row.get("proved")) is bool), None
        )
        revised = classify_repair(
            order, scene, t.snapshot("assembly")["scenes"][i], proved
        )
        if order["returnTo"] != "none":
            revised = dict(revised, evidence=dict(
                assembly=t.ledger.head("assembly"), take=t.ledger.head("take"),
                sourceCopy=t.ledger.head("sourceCopy"), visualRead=t.ledger.head("visualRead"),
                frames=[scene["start"], scene["end"]], rawProved=proved,
                events=[event["id"] for event in scene["events"]]),
                expected=revised["task"])
            t.note(
                "review",
                "director" if revised["returnTo"]=="none" else revised["returnTo"],
                "diagnosis",
                dict(
                    assembly=t.ledger.head("assembly"),
                    frames=[scene["start"], scene["end"]],
                    before=order,
                    decision=revised,
                    rawEvidence=proved,
                ),
            )
        order = revised
        stop = revision_stop(t.scene_db, order["returnTo"])
        if (order["returnTo"] == "builder" and t.snapshot("take").get("folder")
                and proved is not False and not t.snapshot("inspection").get("pickup")):
            stop = "现有源片未证明需要补拍，保留异议"
        if attempt >= 3:
            stop = stop or "已达到本轮返工上限"
        if not await attempt_repair(t, order, scene, revise, stop):
            break
        await animatic(t)
    await t.execute("candidate", "review")


def output(t, diagnostic=False):
    p = plan_for(t)
    f = t.path
    if diagnostic:
        active = dict(
            assembly=t.ledger.head("assembly"),
            score=t.ledger.head("soundLock"),
            cut=t.ledger.head("cut"),
            humanApproved=False,
            decision=dict(releaseBlockers=["技术审片，未通过创意审核"]),
        )
    else:
        active = t.snapshot("candidate")
    a = t.snapshot("assembly")
    take = t.snapshot("take")
    if (
        active["assembly"] != t.ledger.head("assembly")
        or active["score"] != t.ledger.head("soundLock")
        or active["cut"] != t.ledger.head("cut")
    ):
        raise ValueError("stale candidate")
    clock = approval_clock(t, p)
    if not diagnostic:
        timeline_lock.match(active.get("timeline"), clock)
    script = (f / a["program"]).read_text("utf8")
    wav = f / ("master" + p["score"] + ".wav")
    if (
        digest(script) != a["codeHash"]
        or sha(wav) != t.snapshot("mix" + p["score"])["hash"]
    ):
        raise ValueError("stale source")
    from score import verified_mix
    mix = t.snapshot("mix" + p["score"])
    rights = mix.get("rights")
    if not diagnostic and (mix.get("frames") != p["frames"] or not verified_mix(f, p["score"], mix, p)):
        raise ValueError("unverified soundtrack, stems or duration")
    recorded = bool(take.get("folder") and p["events"])
    if recorded and not valid_take(t, take):
        raise ValueError("raw source was replaced")
    rd = Reader(f / take["folder"]) if recorded else Blank()
    files = []
    parts = []
    evidence = []
    try:
        with vm(1390) as v:
            setup(v, f, p, script)
            for s in p["scenes"]:
                if (ROOT / "cancel").exists():
                    raise asyncio.CancelledError
                scope = "scene." + str(s["id"])
                from projector import scene_key
                key = scene_key(p,s,t.ledger.head(scope),take.get("raw"))
                t.notify("合成镜头 " + str(s["id"] + 1) + " / " + str(len(p["scenes"])))
                path = encode_range(v, rd, f, p, s["start"], s["end"], key)
                files.append(path)
                parts.append(
                    dict(
                        file=path.name,
                        fromFrame=s["start"],
                        end=s["end"],
                        sha=sha(path),
                    )
                )
                evidence.extend(load(path.with_suffix(".json"))["frames"])
    finally:
        rd.file.close()
    verified_clock = timeline_lock.verify(clock, evidence)
    timeline_lock.match(clock, approval_clock(t, plan_for(t)))
    record = check_frames(p, evidence)
    if any(s["missing"] for s in record):
        missing = next(s for s in record if s["missing"])
        raise ValueError(f"SCENE={missing['scene']} missing capture in final {missing['missing']}")
    version = active["assembly"] if diagnostic else t.ledger.head("candidate")
    name = ("diagnostic-" if diagnostic else "cut-") + version[:16] + ".mp4"
    from disclosure import disclose
    route = disclose(t, p, record, evidence)
    notice = ("内部诊断" if diagnostic else "待审片") + " · " + route["boundary"]
    mux(f, files, wav, f / name, p["frames"] / 30, disclosure=notice)
    from audit import check_delivery
    metrics = check_delivery(f / name, wav, p["frames"])
    if not (
        metrics["fullHD"]
        and metrics["fps30"]
        and metrics["frames"] == p["frames"]
        and -22 < float(metrics["lufs"]) < -10
        and float(metrics["truePeak"]) < 0
    ):
        raise ValueError("technical export failed " + J(metrics)[:380])
    if len(metrics["flat"]) > max(8, 0.03 * p["frames"]):
        raise ValueError("excess blank frames")
    from evidence_bundle import bundle
    verified = bundle(f, take, p, evidence, record, f/name)
    last_review = t.snapshot("critique")
    if diagnostic and not last_review:
        row = t.scene_db.execute(
            "select content from versions where scope='critique' order by ts desc limit 1"
        ).fetchone()
        if row:
            last_review = dict(previousVersion=True, **json.loads(row[0]))
    result = dict(
        repo=t.repo,
        verified=True,
        version=version,
        diagnostic=diagnostic,
        sha=sha(f / name),
        media=metrics,
        route=route,
        mainCapture=take["folder"] + "/operation.mp4" if recorded else "none",
        disclosure=route["boundary"] + " · 待审片",
        full=name,
        profile=profile(f / name),
        shots=record,
        evidenceBundle=verified,
        critique=last_review,
        visualRead=t.snapshot("visualRead"),
        audioRights=rights,
        layerOptions=(t.snapshot("plates") or {}).get("options",[]),
        approval=active,
        verifiedClock=verified_clock,
        parts=parts,
        humanReview="pending",
        creativeRating=None,
        recorded=recorded,
    )
    if verified["returnTo"]:
        if not diagnostic:
            t.note("review",verified["returnTo"],"finding",dict(
                media=verified["media"], gaps=verified["sourceGaps"],
                omitted=verified["omitted"], hidden=[s["scene"] for s in verified["scenes"]
                    if any(not row["verified"] for row in s["mutations"])],
                task="业务证据不完整，修复后重新审片，或撤下相关主张"))
        result["disclosure"] = "业务结果证据不足 · " + result["disclosure"]
    if active["decision"].get("releaseBlockers"):
        result["disclosure"] = "存在审片异议 · " + result["disclosure"]
    save(
        f / ("diagnostic.json" if diagnostic else "manifest.json"),
        dict(
            plan=p,
            technical=result,
            script=a["program"],
            wav=wav.name,
            source=take,
            sourceCode=t.snapshot("repository"),
        ),
    )
    if diagnostic:
        return result
    previous = load(f / "audit.json")
    if previous.get("sha") and (f / "spot.mp4").is_file() and sha(f / "spot.mp4") == previous["sha"]:
        archive_print(f, f / "spot.mp4", previous["sha"])
    archive_print(f, f / name, result["sha"])
    shutil.copyfile(f / name, f / "spot.pending")
    (f / "spot.pending").replace(f / "spot.mp4")
    save(f / "audit.json", result)
    return result


async def final_frame_read(t, path, plan, *, recovery):
    """The final media check runs outside the creative task scheduler."""
    import costs
    task = costs.task_scope.set("finalFrameRead")
    job = costs.job_scope.set((None, None, "recovery" if recovery else "initial"))
    try:
        return await watch(t, path, plan)
    finally:
        costs.job_scope.reset(job)
        costs.task_scope.reset(task)


async def produce(repo):
    import machine
    t = Crew(repo)
    # production.py runs one job per child process, including VM launches on worker threads.
    previous_image = machine.IMAGE
    try:
        if t.baseline["imageId"]:
            machine.IMAGE = t.baseline["imageId"]
        register(t)
        restore_master(t)
        await review_cut(t)
        prior = load(t.path / "audit.json")
        if (
            prior.get("version") == t.ledger.head("candidate")
            and approved_media(t.path, prior)
        ):
            if prior.get("finalFrameRead", {}).get("media") == prior["sha"]:
                return prior
            result = prior
        else:
            result = output(t)
        result["finalFrameRead"] = await final_frame_read(
            t, t.path / "spot.mp4", plan_for(t), recovery=result is prior)
        save(t.path / "audit.json", result)
        t.ledger.put("reviewFile", result, ["candidate"])
        t.notify("已生成待审片版本 · " + str(result["media"]["frames"] / 30) + " 秒")
        return result
    finally:
        machine.IMAGE = previous_image
        await t.close()


async def worker(repo):
    state = "incomplete"
    failure = None
    try:
        await produce(repo)
        state = "review"
    except asyncio.CancelledError:
        state = "cancelled"
    except Exception as exc:
        if str(exc) == "DeepSeek HTTP 402":
            failure = "billing"
        elif isinstance(exc, costs.Halt):
            failure = str(exc)
        traceback.print_exc()
    finally:
        import os
        lease=os.environ.get("LK_JOB_LEASE")
        name="state-"+lease+".json" if lease and len(lease)==32 and lease.isalnum() else "state.json"
        save(ROOT / name, dict(state=state, failure=failure))
    return state


if __name__ == "__main__":
    asyncio.run(produce(sys.argv[1]))
