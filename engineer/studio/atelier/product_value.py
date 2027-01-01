"""Map hypotheses to build entries using implementation evidence, never repository labels."""
from pathlib import PurePosixPath
from difflib import SequenceMatcher
import re


def with_entries(report, archive):
    from build import web_modules
    from source import load
    brand = load(archive.parent / "info.json")["repo"].split("/")[-1]
    modules = {sub for _, sub, _, _ in web_modules(archive)}
    index = report["sourceIndex"]
    claims = []
    for claim in index["claims"]:
        paths = sorted({e["path"] for e in claim["evidence"] if e["kind"] == "result"})
        owners = set()
        for path in paths:
            parent = next((p.as_posix() for p in PurePosixPath(path).parents
                           if p.as_posix() in modules), None)
            if parent is not None:
                owners.add(parent)
        claims.append(dict(claim, brand=brand, resultPaths=paths, entries=sorted(owners)))
    return dict(report, sourceIndex=dict(index, claims=claims))


def compatible(claims):
    groups = [set(c["entries"]) for c in claims if c.get("entries")]
    shared = set.intersection(*groups) if groups else set()
    if groups and not shared:
        raise ValueError("主线结果来自不同构建入口，拆成独立备选，单次取材只承诺一个入口")
    return sorted(shared)


def verify(option, claims):
    compatible(claims)
    # An extract locates overlapping wording, never evidence of a successful interaction.
    change = option["change"]
    anchors = []
    for claim in claims:
        words = []
        original = claim["claim"]
        if claim.get("brand"):
            original = re.sub(re.escape(claim["brand"]), " ", original, flags=re.I)
        matcher = SequenceMatcher(None, original[:1200], change[:600], autojunk=False)
        for a, _, length in matcher.get_matching_blocks():
            term = original[a:a+length].strip()
            if term not in claim["claim"]:
                continue
            if (len(re.findall(r"\w", term)) >= 2 and
                    (not term.isascii() or (
                        re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", original)
                        and re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", change)))):
                words.append(term)
        if not words:
            raise ValueError("每个来源都须有具体动作或结果原词写进 change，不能只用品牌或概括收益")
        anchors.append(max(words, key=len))
    option["anchors"] = anchors
    if option.get("demonstration") not in ("interaction", "invocation", "artifact"):
        raise ValueError("需要可拍的产品使用结果，源码核对放入风险与待实测项")


def check_orders(data, index, position):
    chosen = position["options"][position["recommendation"]]
    required = [r for r in data["requests"] if r["priority"] == "must"]
    if not required or not set(chosen["sources"]).intersection(r["sourceId"] for r in required):
        raise ValueError("至少一条必拍工单须展示所选主张")
    entries = compatible([index["claims"][r["sourceId"]] for r in data["requests"]])
    if entries:
        for order in data["requests"]:
            order["resultEntries"] = entries


def excerpts(claim):
    return [dict(kind=e["kind"], path=e["path"], line=e["line"], quote=e["quote"][:180])
            for e in claim.get("evidence", []) if e["kind"] in ("input", "process", "result")]


def review_input(report, position, proposal):
    from team import J
    claims = report["sourceIndex"]["claims"]
    chosen = position["options"][position["recommendation"]]
    orders = proposal["requests"]
    ids = sorted(set(chosen["sources"]).union(r["sourceId"] for r in orders))
    return """作为取材负责人，开拍前独立质疑这份主张和工单。只依据下列实现摘录，示例、营销判断、导演工单均为待检验假设。
先做换品牌测试。去掉项目名，若仅泛称效率、好用或展示无关细节，无法说明特定使用者从什么处境通过什么产品行为得到什么结果，specific 为 false。仅列入口、控件缺失或评估仓库是否值得运行也不成立。通用能力有具体行为和收益也可成立。basis 解释依据。
逐镜检查 before、action、after 和 proof。UI 状态、调用响应、源码细节不能互换。核对实际触发点、状态绑定与输出是否一致。接口字段不能假定展示在页面，内部标识、凭据不得出镜。不能把本次源码审查包装成产品功能。
按实际取证层级审查。仅后端响应不足以支持任何页面画面；接口契约可展示非敏感字段结构，不能承诺调用必然成功。明示需要满足条件、无法验证则撤镜的工单可以提出待拍假设。不得以 fallback 代替主动作本身的依据。这是拍摄可行性复核，尚未实际运行不是否决理由。缺失必要因果、跨条件、夸大、错用证据时要求删改，给出基于实现的最小替代。checks 按原顺序逐镜返回，每项 scene(从0开始的整数)、supported(布尔)、reason(依据或修改建议)。""" + J(dict(
        choice=chosen, implementation=[dict(id=i, claim=claims[i]["claim"],
            excerpts=excerpts(claims[i]), pending=claims[i]["pending"]) for i in ids],
        requests=orders))


def review_result(data, size):
    if type(data["specific"]) is not bool or not isinstance(data["basis"], str) or not data["basis"].strip():
        raise ValueError("换品牌后仍完全适用的泛化方案不能通过，须说明理由")
    checks = data["checks"]
    if not isinstance(checks, list) or len(checks) != size:
        raise ValueError("按工单顺序逐镜交付检查结果")
    for i, row in enumerate(checks):
        if (type(row["scene"]) is not int or row["scene"] != i
                or type(row["supported"]) is not bool
                or not isinstance(row["reason"], str) or not row["reason"].strip()):
            raise ValueError("逐镜写明序号、布尔结论和具体证据")


def narrow(draft, review):
    """Keep the proven core. Never cut a prerequisite out of a later mandatory action."""
    from intent import shooting_brief
    orders = draft["requests"]
    failed = {r["scene"] for r in review["checks"] if not r["supported"]}
    mandatory = [i for i, row in enumerate(orders) if row.get("priority") == "must"]
    if not mandatory or not failed or min(failed) <= max(mandatory):
        return None
    coverage = {orders[i]["sourceId"] for i in mandatory}
    # A later secondary shot may depend on an action that has just been removed.
    # Keep only the continuous accepted prefix.
    stop = min(failed)
    if any(o["priority"] == "replaceable" and o["sourceId"] not in coverage for o in orders[stop:]):
        return None
    selected = dict(draft, requests=orders[:stop],
                    feasibilityReview=dict(review, checks=review["checks"][:stop]),
                    withdrawnScenes=list(range(stop, len(orders))))
    selected["brief"] = shooting_brief(selected)
    return selected


async def preflight(t, report, position, direct):
    from team import J
    repair = ""
    for attempt in range(2):
        draft = await direct(repair)
        checks = await t.decide("builder", review_input(report, position, draft),
            "specific basis checks", valid=lambda d: review_result(d, len(draft["requests"])))
        rejected = [r for r in checks["checks"] if not r["supported"]]
        t.note("builder", "director", "preflight", dict(
            attempt=attempt + 1, requests=draft["requests"], review=checks))
        if not checks["specific"]:
            raise ValueError("退回营销重选产品价值：" + checks["basis"][:200])
        if not rejected:
            draft["feasibilityReview"] = checks
            return draft
        selected = narrow(draft, checks)
        if selected:
            t.note("director", "builder", "narrow", dict(
                retained=len(selected["requests"]), withdrawn=selected["withdrawnScenes"]))
            return selected
        repair = "取材负责人退回以下拍摄要求。仅据实现证据删改，不能展示真实凭据。完整重交。" + J(
            [dict(order=draft["requests"][r["scene"]], reason=r["reason"]) for r in rejected])
    raise ValueError("拍摄要求与实现证据不符：" + rejected[0]["reason"][:200])
