"""A short-lived audio stage, restricted to this branch's transient directories."""
import json,re,sys
from pathlib import Path
from backend.evidence_reel import scratch_root
if __name__=='__main__':
    work=Path(sys.argv[1])
    if work.resolve()!=work or work.parent!=scratch_root() or not re.fullmatch(r'reel-[a-z0-9_]+',work.name):raise ValueError('Bad scratch location')
    from backend.editing.studio_score import arrange
    p=json.loads((work/'score-plan.json').read_text(encoding='utf8'))
    if not 15<=float(p['duration'])<=30:raise ValueError('Bad duration')
    arrange(p['plan'],p['duration'],work/'score.wav')
