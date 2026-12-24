"""Check a stable directional sort against the untouched native row collection."""
from decimal import Decimal
import re

BASIS='unitless-ascii-decimal'
DIRECTIONS=('ascending','descending')
_NUMBER=re.compile(r'[+-]?(?:0|[1-9][0-9]{0,23})(?:\.[0-9]{1,16})?\Z')


def _rows(raw):
    if type(raw) not in (list,tuple) or not 3<=len(raw)<=18:return None
    if any(type(row) not in (list,tuple) for row in raw):return None
    width=len(raw[0])
    if not 2<=width<=6 or any(len(row)!=width for row in raw):return None
    if any(type(cell) is not str or not 0<len(cell)<=240 or cell!=cell.strip()
           or any(ord(c)<32 or ord(c)==127 for c in cell) for row in raw for cell in row):
        return None
    rows=tuple(map(tuple,raw))
    return rows if len(set(rows))==len(rows) else None


def _order(rows,col,direction):
    if type(col) is not int or not 0<=col<len(rows[0]) or type(direction) is not str or direction not in DIRECTIONS:
        return None
    cells=[row[col] for row in rows]
    if not all(_NUMBER.fullmatch(v) for v in cells):return None
    keys=list(map(Decimal,cells))
    idx=sorted(range(len(rows)),key=keys.__getitem__,reverse=direction=='descending')
    return tuple(rows[i] for i in idx)


def order(rows,*,col,direction):
    """Return exact expected native row order, including a possible no-op."""
    rows=_rows(rows)
    return None if rows is None else _order(rows,col,direction)


def verify(before,after,*,col,direction):
    """Accept only observable exact stable sorting, never a membership change."""
    a,b=_rows(before),_rows(after)
    if a is None or b is None or len(a)!=len(b) or a==b or set(a)!=set(b):return None
    sorted_a=_order(a,col,direction)
    if sorted_a is None or sorted_a!=b:return None
    positions={row:i for i,row in enumerate(a)}
    moved=tuple(i for i,row in enumerate(b) if positions[row]!=i)
    if len(moved)<2:return None
    return dict(direction=direction,basis=BASIS,col=col,movedSlots=moved,
                moves=tuple(dict(before=positions[b[i]],after=i) for i in moved))
