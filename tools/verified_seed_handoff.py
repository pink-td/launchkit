"""Pass a verified business seed to continuous capture, not to delivery.

A positive seed alone does not justify discarding a competing workflow. This
shortcut is scheduling only: all later capture, replay, and film checks are
unchanged. Never derive a candidate from repository identifiers or raw text.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Chain:
    op: str
    first: str
    follow: str
    owner: str
    subject: str
    candidate: str


@dataclass(frozen=True)
class Route:
    op: str
    first: str
    next: str
    phase: str
    owner: str
    proof_kind: str
    proof_phase: str
    subject: str | None = None


ROUTES=(
    Route("interval_task","interval:create","interval:extend","intervalPhase","intervalChartKey",
          "native-interval-chart","probe","intervalRowKey"),
    Route("timer_transport","timer:start","timer:pause","timerPhase","timerKey","native-timer","phase"),
)


def _nonempty(value):
    return isinstance(value,str) and 0<len(value)<=180


def _single(plan):
    if len(plan)!=1:return None
    step=plan[0]
    return next((r for r in ROUTES if (step.get("op"),step.get("value"))==(r.op,r.first)),None)


def scout(page,plan):
    """Read exactly one existing follow-up adapter after a settled action."""
    route=_single(plan)
    if not route:return None
    if route.op=="interval_task":
        from tools.native_interval_action import candidate_rows
    elif route.op=="timer_transport":
        from tools.native_timer_proof import candidate_rows
    else:return None
    return from_rows(route, plan[0]["row"], candidate_rows(page))


def from_rows(route, seed, rows):
    owner=seed.get(route.owner)
    if not _nonempty(owner):return None
    choices=[q for q in rows if q.get(route.phase)==route.next and q.get(route.owner)==owner]
    if len(choices)!=1:return None
    choice=choices[0]
    target=choice.get("id")
    subject=choice.get(route.subject) if route.subject else owner
    if not _nonempty(subject) or not _nonempty(target) or target==seed.get("id"):return None
    return Chain(route.op,route.first,route.next,owner,subject,target)


def _clean(runs):
    return len(runs)==3 and all(isinstance(q.get("intercepted"),dict) and
        isinstance(q.get("errors"),dict) and bool(q["intercepted"].get("served")) and
        not any(n for k,n in q["intercepted"].items() if k!="served") and
        not any(q["errors"].values()) for q in runs)


def _native_identity(surface):
    before,after=surface.get("beforeSig"),surface.get("afterSig")
    return before!=after and all(isinstance(s,str) and re.fullmatch(r"[a-f0-9]{64}",s) for s in (before,after))


def _retained(surface,runs,kind):
    if kind=="native-persisted-record":
        return (surface.get("negativeNoCommit") is True and surface.get("persistedAfterIndependentReopens") is True and
                surface.get("independentReplays")==2 and bool(surface.get("nativeExactTitle")) and
                not runs[0].get("recordRetained") and all(q.get("recordRetained") for q in runs[1:]))
    if kind=="inventory":
        from tools.single_outcome_story import retained_record_anchors
        return (bool(retained_record_anchors(surface)) and not runs[0].get("inventoryRetained") and
                all(q.get("inventoryRetained") for q in runs[1:]))
    return False


def handoff(plan, proof, runs, competitors):
    """Plan the stage transition only after actual verification and saved frames.

    competing native candidates still deserve a seed attempt. A generic candidate
    is not a substitute for a real linked task, nor is an unresolved next step.
    """
    if competitors or proof.get("capture")!="screencast_and_samples" or not _clean(runs):return None
    surface=proof.get("surface")
    if not isinstance(surface,dict) or not _native_identity(surface) or not _nonempty(surface.get("key")):return None
    kind=surface.get("kind")
    if _retained(surface,runs,kind):
        return {"strategy":"retained-native-terminal","proofKind":kind,"filmVerified":False}
    route=_single(plan)
    if not route or kind!=route.proof_kind or surface.get(route.proof_phase)!=route.first:return None
    primary,replay=(q.get("nativeFollowupHint") for q in runs[1:])
    if (not isinstance(primary,Chain) or replay!=primary or (primary.op,primary.first,primary.follow,primary.owner)!=
          (route.op,route.first,route.next,surface["key"])):return None
    if route.subject:
        if runs[0].get("nativeFollowupHint")==primary:return None
        if not all(isinstance(q.get("intervalReceipt"),dict) and
            q["intervalReceipt"].get("sameDocument") is True and q["intervalReceipt"].get("rowKey")==primary.subject
            for q in runs[1:]):return None
    return {"strategy":"same-native-control-chain","proofKind":kind,"nextProbe":route.next,"filmVerified":False}
