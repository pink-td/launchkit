"""Directed edit decisions expressed against actual recorded events, not absolute pixels."""

from writers import *
from projector import Reader
from PIL import Image, ImageChops, ImageStat
from io import BytesIO
import math, bisect


def pointer_path(frames, gesture):
    """One cursor sample per displayed source frame, independent of editorial time."""
    moves=[p for p in gesture["points"] if p[0]=="move"]
    out=[]
    for i,(stamp,_) in enumerate(frames):
        if not moves or stamp>gesture["end"]+.05:
            break
        if stamp<moves[0][1]:
            continue
        # The compositor can coalesce several inputs. Prefer the sample nearest
        # one refresh before this frame, and never show a future position.
        while len(moves)>1 and moves[1][1]<=stamp-.012:
            moves.pop(0)
        if stamp-moves[0][1]<.004 and not out:
            continue
        _,at,x,y=moves.pop(0)
        out.append([i,x,y,round(stamp-at,6)])
    return out


def geometry(take):
    a = load(take / "time.json")
    duration = a["end"] - a["start"]
    events = []
    gestures=iter(a.get("gestures",[]))
    for row in a["events"]:
        if "input" in row:
            event=dict(row["input"],at=row["time"],id=len(events))
            if "observedUntil" in row:
                event["until"]=row["observedUntil"]
            if "settling" in row:
                event["settling"]=row["settling"]
            if event["op"]=="drag":
                gesture=next(gestures,None)
                if gesture:
                    event["pointerPath"]=pointer_path(a["frames"],gesture)
                    released=bisect.bisect_left([f[0] for f in a["frames"]],gesture["end"])
                    if released<len(a["frames"]):
                        event["releaseAt"]=a["frames"][released][0]
                    escape=next((p[1] for p in gesture["points"] if p[0]=="escape"),None)
                    if escape is not None:
                        event["cancelFrame"]=bisect.bisect_left([f[0] for f in a["frames"]],escape)
            events.append(event)
        elif events:
            events[-1].update(
                view=row.get("view", "")[:430],
                layers=row.get("layers", []),
                nodes=row.get("nodes", []),
                until=row["time"],
            )
    rd = Reader(take)
    try:

        def raster(t):
            return (
                Image.open(BytesIO(rd.data(rd.index(t))))
                .convert("RGB")
                .resize((128, 72))
            )

        import reorder
        views=load(take/"evidence.json") if any(e["op"]=="drag" for e in events) else None
        for e in events:
            e.setdefault("until", min(duration, e["at"] + 1.2))
            pre = raster(e["at"] - 0.04)
            post = raster(e["until"])
            # Same gesture and same pair of visual states, even under distinct event IDs.
            motion = [e.get(k) for k in ("op", "x", "y", "x2", "y2", "text")]
            e["transitionKey"] = digest(
                [
                    motion,
                    *(
                        bytes(
                            i // 12 for i in img.resize((32, 18)).convert("L").tobytes()
                        ).hex()
                        for img in (pre, post)
                    ),
                ]
            )
            delta = ImageChops.difference(pre, post).convert("L")
            bounds = delta.point(lambda x: 255 if x > 12 else 0).getbbox()
            e["changed"] = [int(a * 12) for a in bounds] if bounds else []
            e["motion"] = round(ImageStat.Stat(delta).mean[0], 2)
            if e["op"]=="drag" and isinstance(views,list) and len(views)==len(events)+1:
                i=e["id"]
                if not isinstance(views[i],dict) or not isinstance(views[i+1],dict):
                    continue
                match=reorder.identify(e,views[i],views[i+1])
                if match:
                    def native(stamp):
                        with Image.open(BytesIO(rd.data(rd.index(stamp)))) as im:
                            return im.convert("RGB")
                    proof=reorder.confirm(match,native(e["at"]-.04),native(e["until"]))
                    if proof:
                        e["permutation"]=proof
                        e["transitionKey"]=digest([e["transitionKey"],proof])
                        if not e["changed"]:
                            e["changed"]=proof["changed"]
    finally:
        rd.file.close()
    return dict(duration=duration, events=events)


def summary_events(data):
    from studio_room import evidence
    out = []
    last = ""
    for e in data["events"]:
        view = e.get("view", "")
        out.append(
            {
                k: v
                for k, v in e.items()
                if k not in ["layers", "nodes", "view", "until", "at", "transitionKey"]
            }
            | {"view": view[:195] if last != view else "=",
               "control":evidence(e)["control"]}
        )
        last = view
    return out


def compile_cut(d, assets):
    scenes = []
    events = []
    clips = []
    used = set()
    now = 0
    if not isinstance(d["scenes"], list) or len(d["scenes"]) > 32:
        raise ValueError("scenes must be array up to 32 scenes")
    for i, raw in enumerate(d["scenes"]):
        frames = round(float(raw["seconds"]) * 30)
        if frames < 8 or frames > 3600:
            raise ValueError("scene seconds")
        s = dict(
            id=i,
            start=now,
            end=now + frames,
            seconds=frames / 30,
            visual=raw["visual"],
            purpose=raw["purpose"],
            words=raw.get("words", ""),
            sound=raw.get("sound", ""),
            transition=raw.get("transition", ""),
            events=[],
            layers=[],
        )
        ids = raw.get("use") or []
        if not isinstance(ids, list) or len(ids) > 30:
            raise ValueError("use must be list of exact event numbers")
        if ids != sorted(ids):
            raise ValueError("keep order of events inside one scene")
        first = len(clips)
        pieces = []
        for eid in ids:
            if type(eid) != int or not 0 <= eid < len(assets["events"]):
                raise ValueError("unknown event " + str(eid))
            if eid in used:
                raise ValueError("duplicate operation " + str(eid))
            used.add(eid)
            e = assets["events"][eid]
            if e["op"] in ("open", "wait", "reload"):
                raise ValueError("navigation/wait is not a product moment")
            lo = max(0, e["at"] - 0.23)
            hi = min(assets["duration"], e["until"] + 0.09)
            if "landingDetail" in raw or "readFrames" in raw:
                # Never let the next input intrude on the detail or its reading interval.
                hi = min(hi, e["until"])
            if hi <= lo:
                raise ValueError("invalid source range")
            pieces.append((lo, hi, e))
        if pieces:
            n = sum(hi - lo for lo, hi, _ in pieces)
            if frames < max(len(ids) * 8, n * 7):
                raise ValueError("unreadable time compression in scene " + str(i))
            if frames > n * 30 * 3.8 + 36:
                raise ValueError(
                    "too much time on operation in scene "
                    + str(i)
                    + "; trim or move graphics to separate scene"
                )
            offset = now
            for j, (lo, hi, e) in enumerate(pieces):
                stop = (
                    now + frames
                    if j + 1 == len(pieces)
                    else offset + round(frames * (hi - lo) / n)
                )
                if stop <= offset:
                    raise ValueError("empty clip")
                clips.append([offset, stop, lo, hi])
                evt = {
                    k: v
                    for k, v in e.items()
                    if k not in ("view", "nodes", "layers", "until", "at", "url")
                }
                evt.update(
                    time=round(
                        (offset + (e["at"] - lo) * (stop - offset) / (hi - lo)) / 30, 5
                    ),
                    begin=offset,
                    stop=stop,
                )
                settling = e.get("settling") or {}
                last = settling.get("lastMotion")
                if (settling.get("status")=="idle" and type(last) in (float,int)
                        and e["at"]<=last<hi):
                    evt["resultPhase"] = (last-lo)/(hi-lo)
                events.append(evt)
                s["events"].append(evt)
                boxes = [
                    r
                    for r in e.get("layers", [])
                    if len(r) == 7 and r[5] > 3 and r[6] > 3
                ]
                s["layers"].append(boxes)
                offset = stop
        if first == len(clips):
            t = clips[-1][-1] if clips else 0
            clips.append([now, now + frames, t, t])
        now += frames
        scenes.append(s)
    if not 450 <= now <= 3600:
        raise ValueError("duration outside 15–120 s: " + str(now / 30))
    if assets["events"] and not events:
        raise ValueError("include at least one meaningful recorded product action")
    return dict(
        scenes=scenes,
        clips=clips,
        events=events,
        frames=now,
        brand=str(d["brand"])[:100],
        idea=d["idea"],
        art=d["art"],
    )


def briefplan(plan):
    return {k: v for k, v in plan.items() if k not in ("clips", "events", "scenes")} | {
        "scenes": [
            {k: v for k, v in s.items() if k != "layers"} for s in plan["scenes"]
        ]
    }


def attach(t):
    import intent
    autonomous = intent.active(t)
    register_capture(t)

    async def media(goal):
        a = t.snapshot("take")
        if a.get("unavailable") or a.get("mode")=="invocation":
            return dict(duration=0, events=[])
        return await asyncio.to_thread(geometry, t.path / a["folder"])

    async def verify(goal):
        proof = t.snapshot("take")
        if proof.get("mode")=="invocation":
            import call_evidence
            item=proof["invocation"]
            call_evidence.verify(item,sha(t.src),filming_spec(t))
            return dict(usable=[],reject=[],pickup="",invocation=call_evidence.summary(item),
                        limits="只解释所列样本输入与返回值，不展示伪终端、虚构图形界面或推断其他能力。")
        if not proof.get("folder"):
            return dict(
                usable=[],
                reject=[],
                limits="仅可依据原始仓库事实制作概念示意，不得模拟或声称真实操作。" + str(proof.get("limit",""))[:480],
                pickup="",
            )
        if proof.get("folder"):
            a = load(t.path / proof["folder"] / "recipe.json")
            proof = dict(
                location=a["actions"][0] if a["actions"] else None,
                media=proof["measure"],
                resultDetail=proof.get("detail"),
                stateEvidence=proof.get("stateEvidence"),
                observed="以下为成功重演的新录像实际记录，前期侦察失败不适用于重演",
                mode=proof["mode"],
                workOrder=proof.get("workOrder"),
                route=proof.get("route"),
                inputs=verified_mount(t,proof,a),
                actionSources=proof.get("actionSources",[])[:6],
                caution="仅证实操作期间发生同仓脚本调用。核对实际业务逻辑和可见结果，排除无关脚本与仿制页面。",
                launch=[x.get("command","")[:500] for x in a.get("commands",[])[:5]],
                sources=capture_scope.review_sources((t.snapshot("understanding") or {}).get("sourceIndex")),
                acquisitionGaps=[dict(kind=r.get("kind"),remedy=r.get("remedy")) for r in proof.get("alternatives",[])],
                revisions=[r["decision"] for r in proof.get("alternatives",[])],
            )
        return await t.decide(
            "review",
            "独立核对拍摄记录。列出 usable 确实展示有效结果的事件数字ID数组，reject 无效或试错事件，limits 禁止宣传的内容，pickup 仅需原流程的结果行特写时填“追加结果特写”，缺少关键实拍则给出可行补拍工单，否则空字符串。不要根据鼠标按下推断成功，比较前后状态和变化区域 changed。"
            + " control 是按记录坐标和当帧控件边界核对的目标。inputs 存在时仅替换示例的依赖引用。"
              "相同操作若没有新效果必须拒绝。可见变化需要与控件语义相符。"
            + " routeCheck 返回 {path,entry}，entry 为经核实的仓库入口文件路径。根据真实启动命令与页面判断，原组件或官方示例 A，模拟后端 B，包装示意或不明 C，仅完整原应用且无替换可填 D。"
            + J([proof, summary_events(t.snapshot("assets"))])[:19000],
            "usable reject limits pickup routeCheck",
        )

    async def layer_request(goal):
        ids = editorial_ids(t.snapshot("assets"), t.snapshot("inspection")["usable"])
        if not ids:
            return dict(targets=[])
        return await t.decide(
            "motion",
            '给摄影发独立图层工单，选取真正有传播价值、要跨镜表现的对象，最多3项。每项必须绑定一个已操作的事件 id。target 为点击或输入对象，group 为包含它的容器，result 为页面的真实输出区。只按需提取。返回 {"targets":[{"event":整数,"kind":"target或group或result","purpose":"如何衔接镜头"}]}。'
            + J(
                [
                    t.snapshot("design")["capture"],
                    [e for e in summary_events(t.snapshot("assets")) if e["id"] in ids],
                ]
            ),
            "targets",
            src="builder",
        )

    async def layers(goal):
        from plates import recover_layers, layer_options

        req = t.snapshot("layerRequest")["targets"]
        if not req or not t.snapshot("take").get("folder"):
            return {"objects": []}
        try:
            result = await asyncio.to_thread(
                recover_layers, t, t.snapshot("take"), t.snapshot("assets"), req[:3]
            )
        except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
            result = dict(objects=[], issues=[str(exc)[:230]])
        assets = t.snapshot("assets")
        result["options"] = layer_options(req, result, t.snapshot("take"), assets["events"],
                                          editorial_ids(assets,t.snapshot("inspection")["usable"]))
        for option in result["options"]:
            if option["level"]!="independent":
                kind="framing" if option["level"]=="recorded" else "evidence"
                option["fallback"]=capture_scope.issue(kind,option.get("reason") or option["limit"])
        allowed = {r["object"] for r in result["options"] if r["level"]=="independent"}
        result["objects"] = [obj for obj in result["objects"] if obj["id"] in allowed]
        t.note(
            "builder",
            "motion",
            "plates",
            dict(
                request=req,
                obtained=[x["id"] for x in result["objects"]],
                options=result["options"],
                issues=result.get("issues", []),
            ),
        )
        return result

    async def edit(goal):
        a = t.snapshot("assets")
        evidence = t.snapshot("inspection")
        evidence["layerOptions"] = t.snapshot("plates").get("options",[])
        selection = selection_record(a, evidence["usable"])
        evidence["usable"] = selection["kept"]
        seen = [e for e in summary_events(a) if e["id"] in evidence["usable"]]
        context = [
            t.snapshot("understanding"),
            intent.shooting_brief(t.snapshot("story")),
            evidence,
            seen,
        ]
        if not evidence["usable"]:
            a = dict(duration=0, events=[])
            seen = []
            context[-1] = []
        prompt = """你决定最终发布短片。只根据可核实的产品和实拍效果。上次粗剪中存在无效特写、提案中的虚构效果和重复动作。严格按本次实际操作选取内容，不要为无法演示的功能填时间，反复点同一个区域或无实质状态变化的请跳过。每场只说一件事，动态图形和真实局部穿插，片头就交代产品功能，并设计产品名的收束。不要把未验证动作写进文案。单句文案用通顺中文；禁止煽情空话。宁可拆分动作让节奏轻快，每一段的创意须有新的信息或视觉变化。对陌生用户明确产品用途、迫切动机、带来的改变。多场景建立递进关系，全片统一的创意主角；预留让人读懂的短瞬间，避免夸大和教程。时长根据可以讲清的独特内容自行确定，15–120秒。结构不预设，勿为了时长重复，开头立刻吸引。参考高端软件发布广告：把观众问题本身做成视觉演示，让动作触发下一种形态、布局或材质，动词直接变为对象，产品结果带来情绪高潮。短中文词嵌入视觉运动，读完能复述一句话，禁止标题卡、段落说明、无关装饰。
返回 {"brand":"准确品牌","idea":"核心一句话","art":"定制的视觉母题，色板，跨场景构图和字体","scenes":[{"seconds":秒数,"purpose":"场景信息","visual":"具体发生的对象变化、构图和视觉设计","use":[真实事件整数id],"words":"必要的中文文案，允许空","transition":"跨镜头连续变化","sound":"声音意图"}]}。use 数组严格按数字从小到大列入所选每个动作的id，全片不可重复，不是区间！只用有效实际动作，避开等待、刷新、导航、失败尝试。每个操作源约1.2秒。use 为空则自由图形创作，不能出现伪造软件界面。无有效操作则明确概念示意边界。\n"""

        def check(d):
            selected = [i for scene in d["scenes"] for i in scene.get("use", [])]
            total = sum(round(float(s["seconds"])*30) for s in d["scenes"])
            errors=[]
            if not 450<=total<=3600:
                errors.append(f"总帧数{total}不在450到3600，重新编排事件与乐句")
            if not all(type(i) == int and i in evidence["usable"] for i in selected):
                raise ValueError("包含不可用动作，请重新分配镜头，不允许静默删减")
            if len(set(selected)) != len(selected):
                duplicates=[i for i in set(selected) if selected.count(i)>1]
                errors.append("重复使用事件"+J(duplicates)+"。各事件只能用一次，结尾不得重放旧动作。剩余未选事件"+J([i for i in evidence["usable"] if i not in selected]))
            if errors:
                raise ValueError(" / ".join(errors))
            if a["events"] and not selected:
                raise ValueError("已有可用实拍却没有采用；说明缺口或选择有效事件")
            d["scenes"] = unique_actions(d["scenes"], evidence["usable"])
            compiled = compile_cut(d, a)
            if evidence.get("invocation"):
                import call_evidence
                call_evidence.bind(compiled,d,evidence["invocation"])
            if autonomous:
                from phrasing import check_story_time
                check_story_time(d)
                direction = intent.decision(d, compiled, t.snapshot("story"))
                from phrasing import constraints
                constraints(intent.attach(compiled,direction))
            if a["events"]:
                lead = next(i for i, r in enumerate(d["scenes"]) if r["use"])
                if (
                    lead > 1
                    and sum(float(r["seconds"]) for r in d["scenes"][:lead])
                    > sum(float(r["seconds"]) for r in d["scenes"]) * 0.25
                ):
                    raise ValueError(
                        "连续图形说明过长，请从实际效果切入；无法拍摄的卖点不要强行演出"
                    )
            if not a["events"] and any(s.get("use") for s in d["scenes"]):
                raise ValueError("C 概念示意所有use必须为空")
            if evidence["usable"]:
                for s in d["scenes"]:
                    if any(i not in evidence["usable"] for i in s["use"]):
                        raise ValueError("only use ids " + J(evidence["usable"]))

        prompt += "根据故事信息、动作和乐句决定每一段实际秒数，交付时用 durationReason 说明为何观众需要这段时长。settling.status=limit 代表观察超时而非完成；lastMotion 是原片最近运动时刻，不证明结果。说明结果观察、情绪停顿和乐句边界。图形场注明新增信息，禁止靠复制画面凑够最低片长。若证据少，主动要求补拍或缩小承诺。"
        context.append(t.snapshot("soundBrief"))
        context.append(t.snapshot("plates"))
        context.append(dict(verifiedMount=verified_mount(t,t.snapshot("take"),load(t.path/t.snapshot("take")["folder"]/"recipe.json")) if t.snapshot("take").get("folder") else None))
        prompt += " 目标是直接让人看到产品的价值。真实素材足够时，开场尽快给出核心改变，不能先放多段无实拍的介绍。纯图形段不要描述没有画面证据的工具操作。能用独立图层时尽量以它作为节点衔接场景，明确其所在实拍事件在场内的节奏。无事件素材无法证实功能。"

        if autonomous:
            context.append(dict(intent=t.snapshot("story")["intent"],
                                feasibility=t.snapshot("scout")["feasibility"],
                                design=t.snapshot("design")))
            prompt = prompt.replace("动态图形和真实局部穿插，", "").replace(
                "宁可拆分动作让节奏轻快，", "").replace("能用独立图层时尽量以它作为节点衔接场景", "按表达目的选用真实图层")
            prompt = prompt.replace("跨镜头连续变化", "交接目的与手法，可保持固定构图")
            prompt = prompt.replace("让动作触发下一种形态、布局或材质，动词直接变为对象，产品结果带来情绪高潮。短中文词嵌入视觉运动", "依据可见结果组织情绪和视线。文字服务主焦点")
            prompt += intent.EDIT
        if evidence.get("invocation"):
            prompt += ("非 UI 产品，只有真实调用证据。严禁模拟终端或界面。至少一场解释正例结果，"
                       "对应场景用 observation 写 positive 或 negative，use 一律为空。未引用的场景省略 observation。")
        data = await t.decide(
            "director",
            prompt
            + J(context)
            + "\n严格保留原始离散编号，use 只可选 "
            + J(evidence["usable"])
            + "。先心算全片时长，至少450帧，最多3600帧。按可见内容分配，不重复用已出现的任何动作。"
            "开场和结尾不可复用同一事件号。若要图形收束，用空use，不得模拟界面。真实操作按时间顺序。"
            "拍摄后按此列表的控件名与结果判断，图层的event字段只作来源记录，不代表应额外使用。"
            +J([[e['id'],e['op'],e['control'],e.get('motion')] for e in seen])
            + goal
            + t.brief,
            "brand idea art scenes durationReason",
            src="review",
            valid=check,
        )
        plan = compile_cut(data, a) | {"durationReason": data.get("durationReason", "")}
        if evidence.get("invocation"):
            import call_evidence
            call_evidence.bind(plan,data,evidence["invocation"])
        if autonomous:
            direction = intent.decision(data, plan, t.snapshot("story"))
            early=t.snapshot("soundBrief").get("soundPlan")
            if early:
                direction["soundPlan"]=early
            direction["selection"] = dict(selection, selected=[e["id"] for e in plan["events"]])
            direction["inputs"] = {k: t.ledger.head(k) for k in
                                   ("story","scout","design","inspection","soundBrief","plates")}
            intent.attach(plan, direction)
        return plan

    t.register("assets", "builder", ["take"], media)
    t.ledger.put("evidencePolicy", dict(version=4))
    t.register("inspection", "review", ["assets", "take", "evidencePolicy"], verify)
    t.register(
        "layerRequest", "motion", ["inspection", "design", "assets"], layer_request
    )
    t.ledger.put("platePolicy", dict(version=6))
    t.register(
        "plates", "builder", ["layerRequest", "take", "assets", "platePolicy"], layers
    )
    t.ledger.put("storyPolicy", dict(version=4 if autonomous else 3))
    t.register(
        "cut",
        "director",
        [
            "inspection",
            "design",
            "position",
            "assets",
            "soundBrief",
            "plates",
            "storyPolicy",
        ],
        edit,
    )


def verified_mount(team,proof,recipe):
    from showcase import launch
    import hashlib
    mount=proof.get("mount")
    if not mount or mount!=recipe.get("mount"):return None
    page,bundle=mount.get("page"),mount.get("bundle")
    if page not in team.files or (bundle and bundle not in team.files):return None
    command,url=launch(page,bundle)
    if len(recipe.get("commands",()))!=1 or recipe["commands"][0].get("command")!=command:
        return None
    actions=recipe.get("actions",[])
    if (not actions or actions[0].get("op")!="open" or actions[0].get("url")!=url
            or any(a.get("op") in ("open","goto") for a in actions[1:])):
        return None
    return dict(page=page,bundle=bundle,
                boundary="仓库示例及同仓浏览器包，保留 DOM 和内联逻辑，非完整部署" if bundle else "仓库原页面",
                sources={p:hashlib.sha256(team.z.read(team.files[p])).hexdigest() for p in (page,bundle) if p})


def selection_record(data, proposed):
    """Keep one verified transition and explain each removal before the director edits."""
    seen, kept, removed = {}, [], []
    for event in data["events"]:
        eid = event["id"]
        if eid not in proposed:
            continue
        key = event.get("transitionKey",eid)
        if event["op"] in ("wait","open","reload"):
            removed.append(dict(event=eid,reason="navigation-or-wait"))
        elif "changed" in event and not event["changed"] and not event.get("motion"):
            removed.append(dict(event=eid,reason="no-visible-change"))
        elif key in seen:
            removed.append(dict(event=eid,reason="same-input-and-states",retained=seen[key]))
        else:
            seen[key] = eid
            kept.append(eid)
    return dict(proposed=list(proposed),kept=kept,removed=removed)


def editorial_ids(data, proposed):
    return selection_record(data,proposed)["kept"]


def unique_actions(scenes, allowed):
    """An action split across several proposed shots can be consumed only once."""
    result, used = [], set()
    for s in scenes:
        wanted = s.get("use") or []
        if not isinstance(wanted, list):
            raise ValueError("use must be an array")
        chosen = []
        for x in wanted:
            if type(x) is int and x in allowed and x not in used:
                chosen.append(x)
                used.add(x)
        if wanted and not chosen:
            continue
        clip = dict(s, use=chosen)
        result.append(clip)
    if sum(float(s["seconds"]) for s in result) < 15:
        raise ValueError(
            "有效内容不足发布规格，重新评估可验证的价值和关键变化，不能重复填充。"
        )
    return result


async def work(repo):
    t = Crew(repo)
    try:
        attach(t)
        await t.complete(["cut", "soundBrief"])
        print(briefplan(t.snapshot("cut"))["frames"])
    finally:
        await t.close()


if __name__ == "__main__":
    asyncio.run(work(sys.argv[1]))
