"""Pure scheduling for two seeds already bound by the narrative worker."""
from dataclasses import dataclass, field
import re
from time import monotonic


@dataclass(frozen=True)
class BoundSeed:
    take_id: int
    entry: str
    clip_sha256: str
    trial_sha256: str
    archive_sha256: str
    payload: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class Probe:
    seed: BoundSeed
    state: str  # linked, partial, blocked
    proof: object = field(default=None, repr=False)
    failures: tuple = ()
    routing_clean: bool = False
    finished: bool = False


@dataclass(frozen=True)
class Choice:
    selected: Probe | None
    attempts: tuple
    reason: str


def _valid(seed):
    return (
        isinstance(seed, BoundSeed)
        and type(seed.take_id) is int and seed.take_id in (0, 1)
        and isinstance(seed.entry, str) and bool(seed.entry)
        and all(isinstance(s, str) and re.fullmatch(r"[a-f0-9]{64}", s)
                for s in (seed.clip_sha256, seed.trial_sha256, seed.archive_sha256))
    )


def _same_source(first, second):
    return (
        _valid(second)
        and first.take_id != second.take_id and first.clip_sha256 != second.clip_sha256
        and (first.entry, first.trial_sha256, first.archive_sha256)
        == (second.entry, second.trial_sha256, second.archive_sha256)
    )


def _ordinary_failure(failure):
    if not isinstance(failure, tuple) or len(failure) != 2:
        return False
    stage, reason = failure
    return (
        stage == "result" and isinstance(reason, str)
        and (reason == "new_state_not_linked_to_previous_visible_outcome"
             or re.fullmatch(r"step_has_no_repeatable_non_echo_result_[0-9]{1,9}", reason) is not None)
    )


def _usable(result, seed, *, allow_result_only_miss=False):
    return (
        isinstance(result, Probe) and result.seed is seed
        and result.state in ("linked", "partial")
        and result.finished is True and result.routing_clean is True
        and isinstance(result.failures, tuple)
        and all(_ordinary_failure(f) for f in result.failures)
        and (bool(result.proof) or (allow_result_only_miss and result.state == "partial"
                                   and result.proof is None and bool(result.failures)))
    )


def choose(first, second, probe, *, deadline, final_reserve, min_probe_budget, clock=monotonic):
    """Probe fresh seeds within one deadline. Return no selection on unsafe/unknown outcomes.

    A callback can report partial only after replaying the initial proof. Its
    finished field means no candidate or the permitted linked actions exhausted,
    not that time ran out. Its routing_clean field requires a complete route observation.
    A callback must obey exploration_deadline; we still reject late returns.
    """
    if not _valid(first):
        return Choice(None, (), "invalid_first_seed")
    if not 0 < final_reserve or not 0 < min_probe_budget:
        raise ValueError("positive timing budgets required")
    explore_until = deadline - final_reserve
    if not clock() < explore_until:
        return Choice(None, (), "exploration_budget_exhausted")
    a = probe(first, exploration_deadline=explore_until, followup_limit=None)
    if not _usable(a, first):
        return Choice(None, (a,), "first_probe_blocked_or_unverified")
    if not clock() < explore_until:
        return Choice(None, (a,), "exploration_budget_exhausted")
    if a.state == "linked":
        return Choice(a, (a,), "first_seed_linked")
    if not _same_source(first, second):
        return Choice(a, (a,), "no_second_bound_seed")
    if not explore_until - clock() >= min_probe_budget:
        return Choice(a, (a,), "second_probe_budget_unavailable")
    b = probe(second, exploration_deadline=explore_until, followup_limit=1)
    if not _usable(b, second, allow_result_only_miss=True):
        return Choice(None, (a, b), "second_probe_blocked_or_unverified")
    if not clock() < explore_until:
        return Choice(None, (a, b), "exploration_budget_exhausted")
    if b.state == "linked":
        return Choice(b, (a, b), "second_seed_linked")
    return Choice(a, (a, b), "retain_first_partial")
