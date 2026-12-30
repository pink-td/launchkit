"""Capture boundaries and diagnostics shared across acquisition routes."""
import subprocess

from team import J, clean


def brief(spec):
    """Keep source locations beside the requested action, even in short example prompts."""
    source=spec.get("source") or {}
    claims=source.get("claims",[]) if isinstance(source,dict) else []
    refs=[]
    for claim in claims:
        for row in claim.get("evidence",[]):
            if row.get("kind") not in ("input","process","result","against"):
                continue
            key=[row["path"],row["line"]]
            if key not in refs:
                refs.append(key)
    return ("任务 "+J(spec["requests"])+" 取景 "+J(spec.get("layers",[]))
            +" 源码位置 "+J(refs[:6])
            +" 只为目标操作，出现可核对的结果即停止，不为凑镜头浏览其他模块。")


def assignment(text, limit):
    """A route may omit the source appendix, never the tail of a shooting order."""
    primary, marker, _ = text.partition("\n完整工单 ")
    if not marker:
        return text[:limit]
    if len(text) <= limit:
        return text
    return primary


def usage(db,task):
    calls,tokens,unknown=db.execute(
        "select count(*),coalesce(sum(total),0),count(*)-count(total) from requests where task=?",
        (task,)).fetchone()
    return dict(calls=calls,knownTokens=tokens,unknown=unknown)


def instructions(requests):
    return ("只执行工单需要的操作。一个动作足够就立即停止。" if len(requests)==1 else
            "只连续执行工单要求的动作，逐次核对反馈，满足目标即停止。")


class MissingEvidence(ValueError):
    pass


def failure(exc):
    if isinstance(exc,MissingEvidence):
        return "evidence"
    if isinstance(exc,(TimeoutError,subprocess.TimeoutExpired)):
        return "timeout"
    return "execution"


def issue(kind,reason):
    remedy={
        "timeout":"检查入口与依赖耗时，优先更小的可启动模块",
        "execution":"更换运行路线，列出缺失的启动条件",
        "evidence":"先核实原生动作、前后变化和脚本来源，不能用静态页面替代",
        "content":"先补充明确的动作和可见结果，再申请取材",
        "framing":"保留原素材，先试同框或调整取景，避免重复启动",
    }
    return dict(kind=kind,gap=clean(str(reason))[:400],remedy=remedy[kind])


def review_sources(index):
    if isinstance(index,list):
        return index[:8]
    if not isinstance(index,dict):
        return []
    rows=[]
    for claim in index.get("claims",[]):
        sites=[[row["kind"],row["path"],row["line"]] for row in claim["evidence"]]
        rows.append(dict(status=claim["status"],claim=str(claim["claim"])[:200],
                         pending=str(claim["pending"])[:160],sites=sites))
    return dict(repository=index.get("repository"),claims=rows)


def required_shots(spec):
    return [i for i,r in enumerate(spec["requests"])
            if isinstance(r,dict) and r.get("priority")=="must"]


def redirect(offer, decision):
    """A retry may narrow the route, never silently replace the required result."""
    if decision["next"] not in (*offer["options"], "stop") or not isinstance(
            decision["task"],str) or not decision["task"].strip():
        raise ValueError("必须选择未尝试的路线或 stop，并说明替代任务或缺口")
    required = offer.get("requiredShots",[])
    if required:
        refs = decision.get("outstanding")
        if refs != required or any(type(i) is not int for i in refs):
            raise ValueError("未获独立实拍证明，outstanding 必须完整保留必拍镜号")


async def reconsider(t, offer, goal):
    required = offer.get("requiredShots",[])
    if not offer["options"]:
        return dict(next="stop",task="全部路线已尝试，需补充可运行入口、依赖或有效交互材料",
                    outstanding=required)
    instruction = ("outstanding 原样列出尚未证明的 requiredShots。换路线仍须证明原操作和结果，"
                   "不允许用其他实例或无关录像替代。无法取得证据就 stop。" if required else "")
    decision = await t.decide(
        "director",
        "实拍尚未证明工单目标。依据剩余额度、依赖代价和可证明范围决定。"
        "next 只能选 options 的键或 stop，task 给出改拍理由和具体任务，停止时列材料缺口。"
        + instruction + J(offer) + goal,
        "next task outstanding" if required else "next task", src="builder",
        valid=lambda d:redirect(offer,d))
    redirect(offer,decision)
    return decision
