"""Director decisions travel with the approved cut; suitability is advisory."""
SCOUT = (
    "增加 feasibility 对象，visible 写可实测的产品变化（可为非 UI 输入输出），"
    "limit 写限制与证据，alternative 写替代拍法，stop 写最小勘察停止条件。"
    "每项为简短文本。适配建议不能取消取材或虚构结果。"
)
PITCH = (
    "增加 intent 对象，audience 写受众，subject 写视觉主角和价值，arc 写情绪发展，"
    "image 写构图与文字原则，sound 写音乐与操作声主次，avoid 写不采用的表现手法和理由。"
    "各项为具体短句，依据产品事实和勘察选择，避免按技术栈指定风格。"
)
EDIT = (
    "按真实证据裁决原意图。补充 ruling 对象，decision 说明实际采用或更换的表达及理由，"
    "alternative 写受限时的替代，motion 和 sound 各写一条对同事建议的裁决，均为短句。"
    "每场增加 focus（视线主角与必见结果）、camera（稳定或运动的目的）、"
    "单独一次拖放如需同时看路径与落点，可选填 landingDetail 字符串解释落点新增的可见信息。"
    "只列一次事件，使用同一时刻的原片，不能把再次裁切当作第二次操作。无增量时省略。"
    "readFrames（读懂所需最少帧数，正整数，每秒30帧）。可让交互本身承担变化。"
)


def active(t):
    return getattr(t, "baseline", {}).get("direction") == "director"


def fields(obj, names):
    if not isinstance(obj, dict):
        raise ValueError("expected object: " + names)
    result = {}
    for k in names.split():
        text = obj.get(k)
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 240:
            raise ValueError(k + " 需提供 1–240 字的具体理由")
        result[k] = text.strip()
    return result


def scout(data):
    data["feasibility"] = fields(data.get("feasibility"), "visible limit alternative stop")


SOUND_PLAN = (
    "先确定声音在叙事中的作用，不预设鼓点或满铺。额外提交 soundPlan 对象，"
    "以下六项均为 1–240 字的短句。role 写声音与实拍主次，arc 写起伏，"
    "fixed 写必须对齐的动作与理由，无硬同步时解释原因。elastic 写可伸缩乐句，"
    "rest 写停顿和减少配声的条件，contrast 写两方案在节拍以外的差异。"
    "未拍摄前只谈动作意图，不能虚构事件编号或绝对时间。"
)


def sound_plan(data):
    options=data.get("options")
    if not isinstance(options,list) or len(options)!=2 or not all(options) or options[0]==options[1]:
        raise ValueError("需要两份不同的声音提案")
    data["soundPlan"]=fields(data.get("soundPlan"),"role arc fixed elastic rest contrast")


def pitch(data):
    data["intent"] = fields(data.get("intent"), "audience subject arc image sound avoid")


def decision(data, plan, story):
    ruling = fields(data.get("ruling"), "decision alternative motion sound")
    attention = []
    for shot, scene in zip(data["scenes"], plan["scenes"], strict=True):
        focus = fields(shot, "focus camera")
        minimum = shot.get("readFrames")
        if type(minimum) != int or not 1 <= minimum <= scene["end"] - scene["start"]:
            raise ValueError("readFrames 超出场景时长，重新取舍")
        attention.append(dict(focus, scene=scene["id"], readFrames=minimum,
                              events=[e["id"] for e in scene["events"]]))
        if "landingDetail" in shot:
            reason = fields(shot,"landingDetail")["landingDetail"]
            events = scene["events"]
            if len(events)!=1 or events[0]["op"]!="drag":
                raise ValueError("landingDetail requires exactly one drag")
            e = events[0]
            if (e.get("cancel") or "cancelFrame" in e or not e.get("pointerPath")
                    or not e.get("changed") or "releaseAt" not in e):
                raise ValueError("missing drag result or cancelled drag")
            for key,limit in (("x2",1536),("y2",864)):
                if type(e.get(key)) not in (int,float) or not 0 <= e[key] < limit:
                    raise ValueError("invalid landing point")
            attention[-1]["landingDetail"] = reason
    check_landings(plan,attention)
    return dict(version=1, intent=story["intent"], ruling=ruling, attention=attention)


def attach(plan, direction):
    plan["direction"] = direction
    for scene, row in zip(plan["scenes"], direction["attention"], strict=True):
        if (scene["id"] != row["scene"] or [e["id"] for e in scene["events"]] != row["events"]
                or scene["end"] - scene["start"] < row["readFrames"]):
            raise ValueError("direction references a different edit")
        scene["attention"] = row
    return plan


STEADY = (
    "可选 steady 数组，每项为[真实事件编号,建议固定镜头的理由]，例如保留读回或避免运镜遮挡。"
    "无需改变时为空。不得替代实拍或单凭风格停止取材。"
)


def steady_rows(data, ctx):
    rows = data.get("steady", [])
    if not isinstance(rows, list):
        raise ValueError("steady must be a list")
    allowed = {e["id"] for e in ctx["events"]}
    result = {}
    for item in rows:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError("steady needs event and reason")
        event, reason = item
        if type(event) != int or event not in allowed or event in result:
            raise ValueError(f"unknown or repeated steady event {event!r}, choose once from {sorted(allowed)}")
        result[event] = fields({"why":reason}, "why")["why"]
    return result


def camera_offers(ctx, offers, replies):
    choices = {}
    def collect(author, data, key):
        for event, reason in steady_rows(data,ctx).items():
            choices[f"{key}.{event}"] = dict(event=event, author=author, reason=reason)
    for role, offer in offers.items():
        collect(role, offer, role)
    for reply in replies:
        if reply["response"]["decision"] != "reject":
            collect(reply["receiver"], reply["response"], "reply-" + reply["sender"])
    return choices


def camera_vote(data, choices):
    votes = data.get("cameraVotes", {})
    if not isinstance(votes, dict) or votes.keys() != choices.keys():
        raise ValueError("cameraVotes needs every proposed key and no others")
    result = {}
    for key, candidate in choices.items():
        row = votes[key]
        if not isinstance(row, list) or len(row) != 2 or type(row[0]) != bool:
            raise ValueError("cameraVotes requires [boolean, reason]")
        why = fields(dict(why=row[1]),"why")["why"]
        result[key] = dict(candidate, accepted=row[0], decision=why)
    return result


def enforce_camera(tracks, decisions):
    # Reject conflicting output inside the existing bounded retry loop.
    for proposal in decisions.values():
        if proposal["accepted"]:
            key = str(proposal["event"])
            if tracks.get(key, {}).get("camera") != "locked":
                raise ValueError("导演已采纳稳镜，事件 " + key + " 须用两项轨迹")
    return tracks


def check_landings(plan,attention=None):
    from projector import at
    for i,scene in enumerate(plan["scenes"]):
        row = attention[i] if attention is not None else scene.get("attention",{})
        if not row.get("landingDetail"):
            continue
        e, = scene["events"]
        last = scene["end"] - row["readFrames"]
        if last < scene["start"] or at(plan,last) < e["releaseAt"]:
            raise ValueError("drag result reading interval truncated")
        if any(tr["start"] < scene["end"] and tr["end"] >= scene["start"]
               for tr in plan.get("actorTracks",[])):
            raise ValueError("remove independent overlay from drag detail")


SOUND_SPACE = (
    "音画争抢时可提出 soundSpace 数组，每项为[场号,选项,依据]。选项 essentialOnly 仅自动配硬同步拟音，"
    "asWritten 取消本场自动加奏，保留原谱、手写音效。无需要时省略。"
)


def space_rows(data,ctx):
    proposals = data.get("soundSpace",[])
    if not isinstance(proposals,list):
        raise ValueError("soundSpace must be an array")
    rows = {}
    for item in proposals:
        if not isinstance(item,list) or len(item)!=3:
            raise ValueError("soundSpace needs scene, option and rationale")
        scene,option,reason = item
        if (type(scene)!=int or not 0<=scene<len(ctx["scenes"])
                or option not in ("asWritten","essentialOnly") or (scene,option) in rows):
            raise ValueError("unknown or repeated soundSpace choice")
        rows[scene,option] = fields(dict(reason=reason),"reason")["reason"]
    return rows


def sound_offers(ctx,offers,replies):
    choices = {}
    def collect(author,data,key):
        for (scene,option),reason in space_rows(data,ctx).items():
            choices[f"{key}.{scene}.{option}"] = dict(scene=scene,option=option,author=author,reason=reason)
    for role,offer in offers.items():
        collect(role,offer,role)
    for reply in replies:
        if reply["response"]["decision"]!="reject":
            collect(reply["receiver"],reply["response"],"reply-"+reply["sender"])
    return choices


def sound_vote(data,choices):
    votes = data.get("soundVotes",{})
    if not isinstance(votes,dict) or votes.keys()!=choices.keys():
        raise ValueError("soundVotes must cover every proposal exactly once")
    result = {}
    for key,candidate in choices.items():
        row=votes[key]
        if not isinstance(row,list) or len(row)!=2 or type(row[0])!=bool:
            raise ValueError("soundVotes requires [boolean, reason]")
        why=fields(dict(reason=row[1]),"reason")["reason"]
        result[key]=dict(candidate,accepted=row[0],decision=why)
    return result


def apply_sound(score,decisions):
    """Apply the director's accepted constraints without rewriting a single note."""
    for row in decisions.values():
        if not row["accepted"]:
            continue
        i,option = row["scene"],row["option"]
        if type(i)!=int or not 0<=i<len(score["parts"]) or option not in ("asWritten","essentialOnly"):
            raise ValueError("stale sound decision")
        score["parts"][i][option]=True
