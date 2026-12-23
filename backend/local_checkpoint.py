"""Read-only status of a public GitHub job after the Studio process is lost."""
from datetime import datetime, timezone

GRACE_SECONDS = 13 * 60
WAITING = 'awaiting_checkpoint'
INTERRUPTED = 'interrupted'


def _stamp(value):
    if not isinstance(value, str) or len(value) > 50:
        return None
    try:
        value = datetime.fromisoformat(value)
        return value if value.utcoffset() is not None else None
    except (ValueError, OverflowError):
        return None


def projected_status(row, task, now=None):
    status = row.get('status')
    # Pre-download GitHub receipts have no source class yet. Private fixtures
    # and all already-terminal/qualification outcomes are not reclassified.
    if status != 'working' or row.get('sourceClass') not in (None, 'public-github'):
        return status
    current = task.get('current')
    if task.get('busy') and isinstance(current, dict) and row.get('id') == current.get('id'):
        return status
    last = _stamp(row.get('updated'))
    if not row.get('updated'):
        last = _stamp(row.get('created'))
    now = now or datetime.now(timezone.utc)
    if last is None or (now - last).total_seconds() < GRACE_SECONDS:
        return WAITING
    return INTERRUPTED


def project(row, task, now=None):
    status = projected_status(row, task, now)
    if status == row.get('status'):
        return row
    # Expose this as a view only. Keep stage, evidence refs and raw status.
    return {**row, 'status': status, 'recordedStatus': row.get('status')}
