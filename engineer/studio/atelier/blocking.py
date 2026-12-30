"""A motion designer submits camera paths against the approved edit, before orchestration."""
from studio_room import ask, J, sha, Path
from phrasing import performed
import math
import intent


def resolve(rows, plan, director=False):
    events={e["id"]:e for e in plan["events"]}
    if not isinstance(rows,list) or len(rows)!=len(events):
        raise ValueError("one numeric row per event")
    tracks={}
    for row in rows:
        fixed = director and isinstance(row, list) and len(row) == 2
        advance = director and isinstance(row,list) and len(row)==3
        if advance:
            gain = row[2]
            if type(gain) not in (int,float) or not 1.02<=gain<=1.20:
                raise ValueError("single push gain must be 1.02 to 1.20")
            row = row[:2]
        if fixed or advance:
            # Retain the real turn for sound and source joins, without imposing a camera move.
            row = [*row, *([.5, .5, 1.] * 3)]
        if not isinstance(row,list) or len(row)!=11:
            raise ValueError("expected flat 11-number row [id,phase,x0,y0,w0,x1,y1,w1,x2,y2,w2]")
        key,phase,*points=row
        if type(key)!=int or key not in events or str(key) in tracks:
            raise ValueError("unique event IDs needed")
        if any(type(a) not in (int,float) or not math.isfinite(a) or not 0<=a<=1 for a in row[1:]):
            raise ValueError("all normalized coordinates from 0 to 1")
        if not .1<=phase<=.95 or min(points[2::3])<.2:
            raise ValueError("phase .1.. .95 and widths .2..1")
        e=events[key]
        a,b=e["begin"],e["stop"]
        # The reveal cannot precede the real interaction. Always retain its source time.
        turn=min(b-2,max(round(a+phase*(b-a)),math.ceil(e["time"]*30)+2))
        tracks[str(key)]=dict(turn=turn,poses=[points[i:i+3] for i in (0,3,6)])
        if fixed:
            tracks[str(key)]["camera"] = "locked"
        if advance:
            scene = next((s for s in plan["scenes"] if any(x["id"]==key for x in s["events"])),{})
            read = scene.get("attention",{}).get("readFrames")
            if not read or e.get("op")=="drag" or len(scene["events"])!=1:
                raise ValueError("single push requires one non-drag event and reading time")
            begin = max(a,math.ceil(30*e["time"]))
            end = min(turn,b-read)
            if end-begin < 8:
                raise ValueError("insufficient time for push and result, use a fixed camera")
            tracks[str(key)].update(camera="advance",gain=gain,advance=[begin,end])
    return tracks


LEGACY = (
    '在导演已裁决的时间线上设计镜头并向音乐交付转折时刻。实际记录的每次动作都给出专属轨迹。'
    '按真实对象的因果关系设计构图，前后镜动势衔接，变化和停顿交替。避免固定并列、反复缩放、居中平铺。'
    '只给JSON {"idea":"简述","moves":[[事件编号,转折相位,x0,y0,w0,x1,y1,w1,x2,y2,w2]],"treatments":{}}。'
    '每个事件一行11个数字。转折相位0.1到0.95为动作区间中结果开始占主导的位置，点按后尽早切入。'
    '0为主体入画，1为交接后操作对象，2为交接后结果。三组均为归一化中心和占屏宽度0.2到1。'
    '双区域时1和2要错开，大幅强调结果时将1移向边缘。单区域时在同一片原画上连续运镜。'
)
DIRECTOR = (
    '根据导演意图、操作和反馈决定视线落点。相机可以保持稳定，让真实交互承担变化。需要转移注意时才移动，保留结果阅读时间。'
    '只给JSON {"idea":"说明各处取舍及证据","moves":[],"treatments":{}}。每个事件一行，固定构图填[事件编号,反馈相位]，'
    '单操作场景若只需一次推进再停留，填[编号,反馈相位,倍率1.02至1.20]。从操作起推进至少8帧，末尾留足阅读帧，不可用于拖放。'
    '需要运镜填[事件编号,反馈相位,x0,y0,w0,x1,y1,w1,x2,y2,w2]。相位0.1到0.95，供声画交接。'
    '三组位置为入画、操作、结果的归一化中心及宽度0.2到1。真实交互与相机互相独立，不按操作数量或产品类别选择。'
)


def register(t):
    director = getattr(t, "baseline", {}).get("direction") == "director"
    t.ledger.put("blockingPolicy",[director] + [sha(Path(__file__).with_name(name)) for name in ("blocking.py","framing.py","composition.py")])
    async def choreograph(goal):
        plan=performed(t)
        if not plan["events"]:
            return dict(tracks={},idea="no capture",treatments={})
        from framing import prepare_layers
        prepare_layers(t, plan)
        resolution=t.snapshot("concert")
        coverage={e["id"]:e for e in t.snapshot("coverageMap")["events"]}
        fields=[]
        for s in plan["scenes"]:
            for e in s["events"]:
                obs=coverage[e["id"]]
                fields.append([e["id"],s["id"],e["op"],obs["evidence"]["control"],
                               e["begin"],round(e["time"]*30),e["stop"],[box for box,_ in plan.get("details",{}).get(str(e["id"]),[])]])
        decisions = resolution["brief"].get("cameraDecisions", {}) if director else {}
        instruction = ("已采纳的稳镜必须按两项轨迹执行。裁决：" + J(decisions)) if decisions else ""
        def approved(rows):
            return intent.enforce_camera(resolve(rows,plan,director),decisions)
        def check(d):
            approved(d["moves"])
            if not isinstance(d["idea"],str) or not d["idea"].strip():
                raise ValueError("idea")
            if not isinstance(d.get("treatments",{}),dict):
                raise ValueError("treatments object")
            for k,v in d.get("treatments",{}).items():
                if k not in {str(s["id"]) for s in plan["scenes"]} or v not in ("native","ink","paper"):
                    raise ValueError("treatments必须用场号而非事件编号作键，值为字符串。无冲突请直接返回空对象{}")
        response=await ask(t,"motion",
            (DIRECTOR if director else LEGACY) + instruction +
            '若导演文字与提案色彩冲突，仅对需要调整的场号在treatments填入ink或native或paper。严禁用事件号作键，沿用导演色彩时直接返回空对象{}。'
            '动作数据为事件编号,场号,类型,控件,起帧,触发帧,结束帧,可拆分的真实区域[操作框,反馈框]或空数组。框为1536×864原片的左上xy宽高。宽条可交接后退出，避免连续上下排列。'+
            J(dict(events=fields,**({"direction":plan["direction"]} if "direction" in plan else {}),goals=[s["purpose"] for s in plan["scenes"]],decision=resolution["brief"]["decisions"],
                   treatments={str(s["id"]):shot["treatment"] for s,shot in zip(plan["scenes"],resolution["shots"])},sync=resolution["brief"]["hits"])),
            check,min(7000,1200+len(fields)*110))
        return dict(idea=response["idea"],tracks=approved(response["moves"]),
                    treatments=response.get("treatments",{}))

    t.register("blocking","motion",["concert","blockingPolicy"],choreograph)
