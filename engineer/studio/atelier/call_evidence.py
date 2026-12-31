"""Non-visual evidence from a fixed invocation in two fresh offline guests."""
import hashlib
import json
import re
import tempfile
from pathlib import Path

from build import HERE, pull, vm
from hub import digest, sha
from team import clean, J


PROMPT = (
    "没有可拍界面而目标是 CLI 或库时，可选 scale=invocation，order 仅 A。"
    "给 invocation 对象，entry 必须是仓库已有实现相对路径，runtime 选 python 或 node 脚本、module 表示 JS 导出函数。"
    '顶层 runtime 必须为 module_or_example。JS 导出函数的字段格式为 '
    '{"invocation":{"entry":"相对路径","runtime":"module","export":"函数名",'
    '"positive":{"args":[]},"negative":{"args":[]}}}。不要把函数名当作模块路径。'
    "positive 和 negative 各给 args 数组，脚本参数为字符串，可给 stdin 文本；"
    "函数参数是 JSON 值。给有效输入和预期被拒绝的不同输入，文件产物可给 output 相对路径。"
    "只在离线机执行原文件，不安装依赖，不给可执行代码，不模拟控制台。"
)


def relative(value):
    return (isinstance(value,str) and len(value)<=240 and
            all(re.fullmatch(r"[\w.-]+",p) and p not in (".","..") for p in value.split("/")))


def normalize(spec):
    """Support an explicit named Node export without inferring a function from a script."""
    if isinstance(spec,dict) and spec.get("runtime")=="node" and "module" in spec and "export" not in spec:
        spec=dict(spec)
        spec.update(runtime="module",export=spec.pop("module"))
    validate(spec)
    return spec


def validate(spec):
    if not isinstance(spec,dict) or set(spec)-{"entry","runtime","export","positive","negative","output"}:
        raise ValueError("invalid invocation")
    entry = spec.get("entry")
    runtime = spec.get("runtime")
    if not relative(entry) or runtime not in ("python","node","module"):
        raise ValueError("unknown entry or runtime")
    if not entry.endswith(".py" if runtime=="python" else (".js",".cjs",".mjs")):
        raise ValueError("entry runtime mismatch")
    if "output" in spec and (not relative(spec["output"]) or spec["output"]==entry):
        raise ValueError("invalid output")
    if runtime=="module" and (not isinstance(spec.get("export"),str) or not re.fullmatch(r"[A-Za-z_$][\w$]*",spec["export"])):
        raise ValueError("missing export")
    for key in ("positive","negative"):
        case=spec.get(key)
        if (not isinstance(case,dict) or set(case)-{"args","stdin"} or
                not isinstance(case.get("args"),list) or len(case["args"])>32 or
                not isinstance(case.get("stdin",""),str)):
            raise ValueError("invalid input")
        if runtime=="module":
            if "stdin" in case:
                raise ValueError("function inputs must use args")
        elif not all(isinstance(x,str) and "\0" not in x for x in case["args"]):
            raise ValueError("script arguments must be strings")
    if (spec["positive"]==spec["negative"] or len(J(spec))>4096 or clean(J(spec))!=J(spec)):
        raise ValueError("need distinct bounded non-secret inputs")


def run_case(src,spec,case):
    task={k:v for k,v in spec.items() if k not in ("positive","negative")}
    with tempfile.TemporaryDirectory() as tmp, vm(1100) as guest:
        root=Path(tmp)
        if guest.load(src)["status"]!=0:
            raise ValueError("source unpack failed")
        request=root/"case.json"
        request.write_text(J(dict(task,**case)),"utf8")
        guest.upload(request,"/tmp/case.json")
        guest.upload(HERE/"call_guest.py","/tmp/call_guest.py")
        # No broker, browser, host shell, package installation or generated implementation.
        result=guest.shell("cd /work && python3 -I /tmp/call_guest.py",12)
        if result["status"]!=0:
            raise ValueError("isolated invocation failed: "+clean(result["output"][-220:]))
        path=root/"observation.json"
        pull(guest,"observation.json",path,65536)
        row=json.loads(path.read_text("utf8"))
        for key in ("stdout","stderr"):
            row[key]=clean(row[key])
        return row


def check_pair(pair):
    good,bad=pair["positive"],pair["negative"]
    if good["version"]!=bad["version"] or good["entryHash"]!=bad["entryHash"]:
        raise ValueError("mismatched runtime or entry")
    if good["status"]!=0 or type(bad["status"]) is not int or bad["status"]<=0:
        raise ValueError("positive success and rejected input required")
    if not (bad["stderr"].strip() or bad["stdout"].strip()):
        raise ValueError("missing rejection evidence")
    if good["before"]!=bad["before"] or bad["after"]!=bad["before"]:
        raise ValueError("negative control changed output")
    if good["after"] is not None:
        if good["before"]==good["after"] or not good["after"]["exists"]:
            raise ValueError("no verified file change")
    elif not good["stdout"].strip():
        raise ValueError("no observed result")


def execute(t,spec,order):
    validate(spec)
    info=t.files.get(spec["entry"])
    if not info or info.file_size>2_000_000:
        raise ValueError("entry unavailable in current archive")
    expected=hashlib.sha256(t.z.read(info)).hexdigest()
    source=sha(t.src)
    pair={k:run_case(t.src,spec,spec[k]) for k in ("positive","negative")}
    check_pair(pair)
    if sha(t.src)!=source or pair["positive"]["entryHash"]!=expected:
        raise ValueError("entry changed")
    record=dict(source=source,order=digest(order),spec=spec,cases=pair,
                runner=sha(HERE/"call_guest.py"))
    return dict(record,ref=digest(record))


def verify(proof,source,order=None):
    record={k:v for k,v in proof.items() if k!="ref"}
    if (digest(record)!=proof["ref"] or proof["source"]!=source or
            proof["runner"]!=sha(HERE/"call_guest.py") or
            (order is not None and proof["order"]!=digest(order))):
        raise ValueError("stale invocation evidence")
    validate(proof["spec"])
    check_pair(proof["cases"])


def summary(proof):
    def short(row):
        return dict(status=row["status"],before=row["before"],after=row["after"],
                    stdout=row["stdout"][:480],stderr=row["stderr"][-260:])
    return dict(ref=proof["ref"],input=proof["spec"],version=proof["cases"]["positive"]["version"],
                observations={k:short(row) for k,row in proof["cases"].items()})


def binding(summary,side):
    if side not in ("positive","negative"):
        raise ValueError("unknown invocation observation")
    return dict(ref=summary["ref"],case=side,entry=summary["input"]["entry"],
                inputs=summary["input"][side],observation=summary["observations"][side])


def bind(plan,draft,summary):
    positive=False
    for scene,raw in zip(plan["scenes"],draft["scenes"],strict=True):
        if "observation" in raw:
            if scene["events"]:
                raise ValueError("invocation is not captured UI")
            scene["observedCall"]=binding(summary,raw["observation"])
            positive |= raw["observation"]=="positive"
    if not positive:
        raise ValueError("缺少引用正例的结果镜头")
