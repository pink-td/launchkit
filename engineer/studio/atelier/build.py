"""Isolated web build. Discover same-owner companion frontends; freeze inputs."""

from source import *
import argparse, base64, shlex, importlib.util, tempfile, contextlib
import machine, packages


class Gateway(packages.Broker):
    def __init__(self):
        super().__init__()
        self.limit = 1600 * 1024**2

    def answer(self, path):
        for n in range(3):
            status, mime, b = super().answer(path)
            if status not in (403, 429, 500, 502, 503, 504):
                break
            time.sleep(n + 1)
        if status != 200:
            print("dependency", path[:105], status, self.count, self.limit, flush=True)
        return status, mime, b


packages.Broker = Gateway
ROOT = Path(os.environ.get("LK_FILMS", DATA / "atelier"))
HERE = Path(__file__).resolve().parent


def area(repo):
    return ROOT / safe(repo).replace("/", "--")


def pinned(repo):
    p = get(
        (
            "web",
            safe(repo),
            os.getenv("LK_REV", "HEAD")
            if os.getenv("LK_REPOSITORY") == repo
            else "HEAD",
        )
    )
    if not (p / "source.zip").exists():
        raise RuntimeError(load(p / "info.json")["errors"])
    return p / "source.zip"


def web_modules(z):
    with zipfile.ZipFile(z) as a:
        for k in a.namelist():
            if (
                not k.endswith("/package.json")
                or k.count("/") > 4
                or not re.fullmatch(r"[\w@./-]+", k)
                or ".." in k
            ):
                continue
            try:
                p = json.loads(a.read(k))
            except Exception:
                continue
            if (not isinstance(p,dict) or not isinstance(p.get("scripts"),dict)
                    or not any(k in p["scripts"] for k in ("build", "build:prod"))):
                continue
            sub = (
                k.partition("/")[2].removesuffix("package.json").rstrip("/") or "."
            )
            deps = {key for name in ("devDependencies","dependencies")
                    if isinstance(p.get(name),dict) for key in p[name]}
            score = (
                int(sub == ".")
                + int("vue" in deps or "react" in deps)
            )
            yield score, sub, load(z.parent / "info.json")["repo"], p


def clients(repo, module=None):
    z = pinned(repo)
    owner = repo.split("/")[0]

    choices = list(web_modules(z))
    if not choices:
        with zipfile.ZipFile(z) as a:
            raw = next(
                (
                    a.read(x).decode("utf8", "replace")
                    for x in a.namelist()
                    if x.count("/") == 1 and x.lower().endswith("/readme.md")
                ),
                "",
            )
        for candidate in dict.fromkeys(
            re.findall(
                r"https://(?:github|gitcode|gitee)\.com/("
                + re.escape(owner)
                + r"/[\w.-]+)",
                raw,
            )
        ):
            if candidate == repo or not re.search(
                "web|frontend|vue|admin|react|client", candidate, re.I
            ):
                continue
            try:
                choices = list(web_modules(pinned(candidate)))
            except Exception:
                continue
            if choices:
                break
    if not choices:
        raise ValueError("No web package found")
    if module is not None:
        choices = [item for item in choices if item[1] == module]
        if len(choices)!=1:
            raise ValueError("requested frontend is missing or ambiguous")
    return max(choices, key=lambda x: x[0])


@contextlib.contextmanager
def worker_slot():
    """Bound the combined memory footprint of independent CLI and web workers."""
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "atelier-vm.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            if not lock.tell():
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            while True:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (11, 13, 36):
                        raise
                    if (ROOT / "cancel").exists():
                        raise RuntimeError("cancelled")
                    time.sleep(0.45)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


@contextlib.contextmanager
def vm(memory=1800):
    with worker_slot(), contextlib.ExitStack() as stack:
        for attempt in range(2):
            try:
                guest = stack.enter_context(boot_worker(memory))
                break
            except (RuntimeError, BrokenPipeError) as exc:
                if attempt or not any(
                    k in str(exc) for k in ("KVM", "kernel", "guest connection", "pipe")
                ):
                    raise
                time.sleep(2)
        yield guest


@contextlib.contextmanager
def boot_worker(memory):
    with tempfile.TemporaryDirectory() as tmp:
        spec = importlib.util.spec_from_file_location(
            "atelier_machine", machine.__file__
        )
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.BASE = Path(tmp)
        p = m.BASE / "vm/guest.py"
        p.parent.mkdir()
        extra = (
            (HERE / "plates_guest.py").read_text("utf8")
            + "\n"
            + (HERE / "reel.py").read_text("utf8")
            + "\n"
            + (HERE / "guest_ext.py").read_text("utf8")
        )
        p.write_text(
            (machine.BASE / "vm/guest.py")
            .read_text("utf8")
            .replace(
                "        if x.get('id')==seq:",
                """        if x.get('method')=='Page.javascriptDialogOpening':
            if globals().get('rec'):
                rec.setdefault('dialogs',[]).append(dict(time=instant()-rec['start'],kind=x.get('params',{}).get('type')))
            events.append('dismissed native dialog: '+str(x.get('params',{}).get('type')))
            web.send(json.dumps(dict(id=1000000+seq,method='Page.handleJavaScriptDialog',params=dict(accept=False))))
        if x.get('id')==seq:""",
            )
            .replace("def dispatch(x):", extra + "\n    "),
            encoding="utf8",
            newline="\n",
        )
        with m.VM(memory) as v:
            yield v


def pull(v, name, out, limit=140 * 1024 * 1024):
    tmp = out.with_suffix(".part")
    with tmp.open("wb") as f:
        while True:
            r = v.rpc("chunk", file=name, offset=f.tell())
            data = base64.b64decode(r["chunk"])
            if not data:
                break
            if len(data) + f.tell() > limit:
                raise ValueError("output size")
            f.write(data)
    if not tmp.stat().st_size:
        raise ValueError("empty output")
    tmp.replace(out)


def command(v, cmd, seconds, log):
    result = v.shell(cmd, 2, True)
    end = time.monotonic() + seconds
    while result["status"] == "running" and time.monotonic() < end:
        time.sleep(4)
        result = v.rpc("check", log=result["log"])
        log.write_text(result["output"], "utf8")
    log.write_text(result["output"], "utf8")
    if result["status"] != 0:
        raise RuntimeError(log.name + " " + result["output"][-500:])


def prepare(repo, module=None):
    f = area(repo)
    f.mkdir(parents=True, exist_ok=True)
    _, sub, web, p = clients(repo, module)
    info = dict(
        repo=repo,
        web=web,
        sub=sub,
        source=load(pinned(repo).parent / "info.json"),
        client=load(pinned(web).parent / "info.json"),
        prompt=os.environ.get("LK_BRIEF", ""),
    )
    save(f / "source.json", info)
    return info


def build(repo, module=None):
    f = area(repo)
    f.mkdir(parents=True, exist_ok=True)
    _, sub, web, p = clients(repo, module)
    z = pinned(web)
    info = dict(
        repo=repo,
        web=web,
        sub=sub,
        source=load(pinned(repo).parent / "info.json"),
        client=load(z.parent / "info.json"),
        prompt=os.environ.get("LK_BRIEF", ""),
    )
    print(repo, web, sub, flush=True)
    if (
        all(load(f / "build.json").get(k) == info[k]
            for k in ("repo", "source", "client", "web", "sub"))
        and (f / "lock.json").is_file()
        and sha(f / "lock.json") == load(f / "build.json").get("lock")
        and (f / "app.tgz").exists()
        and sha(f / "app.tgz") == load(f / "build.json").get("digest")
    ):
        return
    save(f / "source.json", info)
    with vm() as v:
        v.serve()
        r = v.load(z)
        if r["status"] != 0:
            raise ValueError(r)
        cd = "cd /work/" + shlex.quote(sub) + " && "
        command(
            v,
            cd
            + "npm install --ignore-scripts --no-audit --legacy-peer-deps --no-fund --fetch-retries=2 --maxsockets=8 --loglevel=http",
            2000,
            f / "install.log",
        )
        print(repo, "installed", flush=True)
        env = 'export NODE_OPTIONS="--openssl-legacy-provider --max-old-space-size=1152" VUE_APP_BASE_API=/api VITE_APP_BASE_API=/api BROWSERSLIST_IGNORE_OLD_DATA=1; '
        task = "build" if "build" in p["scripts"] else "build:prod"
        cmd = "npm run " + task
        if "vue-cli-service" in p["scripts"][task]:
            cmd = (
                """printf '%s' "const os=require('os');const c=os.cpus();os.cpus=()=>c.slice(0,2);os.availableParallelism=()=>2" > /tmp/cores.cjs && export NODE_OPTIONS="$NODE_OPTIONS --require=/tmp/cores.cjs" && npm run """
                + task
            )
        command(v, env + cd + cmd, 720, f / "compile.log")
        command(
            v,
            cd
            + "test -f dist/index.html && tar -czf /tmp/app.tgz -C dist . && cp package-lock.json /tmp/lock.json",
            90,
            f / "archive.log",
        )
        pull(v, "app.tgz", f / "app.tgz")
        pull(v, "lock.json", f / "lock.json")
        save(
            f / "build.json",
            dict(
                info,
                digest=sha(f / "app.tgz"),
                lock=sha(f / "lock.json"),
                path="original frontend",
                env=env,
                cmd=cmd,
            ),
        )
        print(repo, "built", flush=True)


if __name__ == "__main__":
    import sys

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(build, r) for r in sys.argv[1:]]
        for j in concurrent.futures.as_completed(jobs):
            if j.exception():
                print(repr(j.exception())[:650])
        if any(j.exception() for j in jobs):
            raise SystemExit(1)
