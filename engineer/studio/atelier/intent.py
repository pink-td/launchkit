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
    return dict(version=1, intent=story["intent"], ruling=ruling, attention=attention)


def attach(plan, direction):
    plan["direction"] = direction
    for scene, row in zip(plan["scenes"], direction["attention"], strict=True):
        if (scene["id"] != row["scene"] or [e["id"] for e in scene["events"]] != row["events"]
                or scene["end"] - scene["start"] < row["readFrames"]):
            raise ValueError("direction references a different edit")
        scene["attention"] = row
    return plan
