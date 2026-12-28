"""Offline export of an existing edit. This command cannot approve or publish."""

from premiere import Crew, shots, output
import asyncio, sys, os, json


async def export(repo):
    os.environ["LK_OFFLINE"] = "1"
    team = Crew(repo)
    try:
        for key in ("cut", "soundLock", "typeMap", "take"):
            if not team.ledger.head(key):
                raise ValueError("no approved input: " + key)
        # Use immutable art and code versions, without reopening creative assignments.
        keys = shots(team)
        if not all(team.ledger.head(k) for k in keys):
            raise ValueError("incomplete scene programs")
        await team.execute("assembly", "review")
        report = output(team, diagnostic=True)
        print(
            json.dumps(
                {k: report[k] for k in ("full", "sha", "media")}, ensure_ascii=False
            )
        )
    finally:
        await team.close()


if __name__ == "__main__":
    asyncio.run(export(sys.argv[1]))
