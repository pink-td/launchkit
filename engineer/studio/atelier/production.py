"""The web and CLI worker share the same event-driven production runtime."""

from premiere import worker
import asyncio, sys, os

if __name__ == "__main__":
    if "LK_JOB_LEASE" in os.environ:
        import service
        from pathlib import Path
        service.REG=Path(os.environ["LK_JOB_REG"])
        if not service.claim_worker(os.environ["LK_JOB_ID"],os.environ["LK_JOB_LEASE"],os.getpid()):
            sys.exit(0)
    asyncio.run(worker(sys.argv[1]))
