"""Attribute an old final read by exact request replay, without modifying either journal."""
import asyncio
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from contextlib import closing

import costs
from premiere import final_frame_read
from source import load, sha


async def verify(folder, timeline):
    def connect(name):
        return closing(sqlite3.connect((folder / name).resolve().as_uri() + "?mode=ro", uri=True))

    media = folder / "spot.mp4"
    read = load(folder / "audit.json")["finalFrameRead"]
    if read["media"] != sha(media):
        raise ValueError("final media mismatch")
    with connect("ledger.db") as ledger, connect("events.db") as events:
        journal = costs.reconcile(ledger, events)
        receipts = ledger.execute("""select id,model,signature from requests
            where role='review' and task in ('unscoped','finalFrameRead') and status='received'""").fetchall()
    if len(receipts) != 1 or journal["unresolved"] or journal["unknown"]:
        raise ValueError("requires one settled final read with independent receipts")
    original, model, signature = receipts[0]
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as scratch:
        costs.initialise(scratch, dict(calls=1, tokens=0))

        class Replay:
            path = Path(tmp)

            async def llm(self, who, messages, cap):
                body = dict(model=model, thinking={"type": "disabled"}, messages=messages,
                            max_tokens=cap, temperature=0.36)
                rid = costs.reserve(scratch, who, model, body)
                row = scratch.execute("select signature,task from requests where id=?", (rid,)).fetchone()
                if row != (signature, "finalFrameRead"):
                    raise ValueError("final read request mismatch")
                return dict(content=json.dumps(read["report"]))

        plan = dict(scenes=[dict(id=p["scene"], start=p["start"], end=p["end"])
                            for p in timeline["parts"]])
        result = await final_frame_read(Replay(), media, plan, recovery=True)
        if result != read or scratch.execute("select phase,images from request_attempts").fetchone() != (
                "recovery", (len(plan["scenes"]) + 4) // 5):
            raise ValueError("replay mismatch")
        return dict(request=original, signature=signature, media=result["media"],
                    count=len(journal["requests"]), unassigned=journal["unassigned"])


if __name__ == "__main__":
    import sys
    folder = Path(sys.argv[1])
    with closing(sqlite3.connect((folder / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True)) as db:
        current = db.execute("""select content from versions v join heads h on h.hash=v.hash
            where h.scope='candidate' and h.state='current'""").fetchone()
        print(json.dumps(asyncio.run(verify(folder, json.loads(current[0])["timeline"]))))
