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
