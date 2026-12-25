from dataclasses import dataclass

# The browser adapter must read only visible native records. Preserve duplicates and order.
Item = tuple[str, ...]
Groups = tuple[tuple[str, tuple[Item, ...]], ...]


@dataclass(frozen=True)
class State:
    url: str
    document: float
    groups: Groups


@dataclass(frozen=True)
class Replay:
    before: State
    after: State
    reopened: State


def _groups(state):
    if not isinstance(state.groups, tuple) or not 1 <= len(state.groups) <= 12:
        return None
    result = {}
    for key, entries in state.groups:
        if not isinstance(key, str) or not key.strip() or key in result:
            return None
        if not isinstance(entries, tuple) or len(entries) > 200:
            return None
        if any(not isinstance(item, tuple) or not 1 <= len(item) <= 6 or
               any(not isinstance(part, str) or len(part) > 1000 for part in item) for item in entries):
            return None
        result[key] = entries
    return result


def prove(negative, positives, *, zone, item):
    """Two distinct real-add sessions and one no-commit session, each reopened."""
    from math import isfinite
    from urllib.parse import urlsplit

    if len(positives) != 2 or not item or not isinstance(item, tuple) or any(not isinstance(part, str) for part in item) or not item[0].strip():
        return False
    records = (negative, *positives)
    if any(not isinstance(r, Replay) or any(not isinstance(s, State) or not isinstance(s.document, (float, int)) or not isfinite(s.document) or not isinstance(s.url, str) for s in (r.before, r.after, r.reopened)) for r in records):
        return False
    if len({r.before.document for r in records} | {r.reopened.document for r in records}) != 6:
        return False
    for i, r in enumerate(records):
        states = (r.before, r.after, r.reopened)
        if any(not isinstance(s.document, (float, int)) or not isfinite(s.document) or s.document <= 0
               for s in states):
            return False
        if r.before.document != r.after.document or r.reopened.document <= r.after.document:
            return False
        if any(s.url != negative.before.url for s in states):
            return False
        if r.before.groups != negative.before.groups:
            return False
        try:
            uri = urlsplit(r.before.url)
        except ValueError:
            return False
        if (uri.scheme, uri.netloc) != ('https', 'preview.invalid'):
            return False
        base, after, reopened = map(_groups, states)
        if any(x is None for x in (base, after, reopened)):
            return False
        if tuple(base) != tuple(after) or zone not in base or r.reopened.groups != r.after.groups:
            return False
        if any(any(row[0] == item[0] for row in rows if row) for rows in base.values()):
            return False
        if i == 0:
            if r.before.groups != r.after.groups:
                return False
            continue
        if any(after[k] != base[k] for k in base if k != zone):
            return False
        left, right = base[zone], after[zone]
        if len(right) != len(left) + 1 or right.count(item) != 1:
            return False
        at = right.index(item)
        if right[:at] + right[at + 1:] != left:
            return False
    return True
