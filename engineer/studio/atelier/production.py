"""The web and CLI worker share the same event-driven production runtime."""

from premiere import worker
import asyncio, sys, os

if __name__ == "__main__":
    if "LK_JOB_LEASE" in os.environ:
        import service, premiere, build
        from source import save, sha
        from pathlib import Path
        service.REG=Path(os.environ["LK_JOB_REG"])
        job=os.environ["LK_JOB_ID"]
        root=service.REG.parent/"_jobs"/job
        repo=sys.argv[1]
        expected=root/service.safe(repo).replace("/","--")
        entry=Path(__file__).resolve()
        engine=Path(premiere.__file__).resolve()
        if (entry.parent!=service.HERE or engine!=entry.with_name("premiere.py")
                or build.area(repo).resolve()!=expected.absolute()
                or premiere.ROOT.resolve()!=root.absolute()):
            raise RuntimeError("execution directory or engine mismatch")
        if not service.claim_worker(job,os.environ["LK_JOB_LEASE"],os.getpid(),repo,expected):
            sys.exit(0)
        save(root/"worker-entry.json",dict(job=job,repo=repo,folder=str(expected),
             production=sha(entry),premiere=sha(engine),pid=os.getpid()))
    asyncio.run(worker(sys.argv[1]))
