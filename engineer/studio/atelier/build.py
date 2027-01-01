"""Isolated web build. Discover same-owner companion frontends; freeze inputs."""

from source import *
import argparse, hashlib, base64, shlex, importlib.util, tempfile, contextlib
import machine, packages


class Gateway(packages.Broker):
    def __init__(self):
        super().__init__()
        self.limit = 1600 * 1024**2

    def answer(self, path):
        for n in range(3):
            status, mime, b = super().answer(path)
            if self.closed.is_set() or status not in (429, 500, 502, 503, 504) or n == 2:
                break
            if self.closed.wait(n + 1):
                break
        if status != 200:
            print("dependency", hashlib.sha256(str(path).encode()).hexdigest()[:16], status, self.count, self.limit, flush=True)
        return status, mime, b


packages.Broker = Gateway
ROOT = Path(os.environ.get("LK_FILMS", DATA / "atelier"))
HERE = Path(__file__).resolve().parent


def area(repo):
    return ROOT / safe(repo).replace("/", "--")


def pinned(repo):
    frozen = area(repo) / "baseline"
    if frozen.exists():
        from baseline import checked, revision
        return checked(frozen, repo, revision(repo))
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
    """Inspect manifests only. Do not rank by package, framework or folder name."""
    repo = load(z.parent/"info.json").get("repo")
    with zipfile.ZipFile(z) as archive:
        for entry in archive.infolist():
            path = entry.filename
            if (not path.endswith("/package.json") or entry.file_size>1000000
                    or not re.fullmatch(r"[\w@./ -]+",path)
                    or any(part in ("",".","..","node_modules") for part in path.split("/"))):
                continue
            try:
                package = json.loads(archive.read(entry))
            except (UnicodeError, ValueError, RecursionError):
                continue
            scripts = package.get("scripts") if isinstance(package,dict) else None
            if not isinstance(scripts,dict):
                continue
            task = next((k for k in ("build","build:prod")
                         if isinstance(scripts.get(k),str) and scripts[k].strip()),None)
            if task:
                sub = path.partition("/")[2].removesuffix("package.json").rstrip("/") or "."
                yield task,sub,repo,package


def companions(repo,z):
    owner = safe(repo).split("/")[0]
    links = set()
    with zipfile.ZipFile(z) as archive:
        for entry in archive.infolist():
            if (entry.file_size>2000000 or entry.filename.count("/")!=1 or
                    not re.fullmatch(r"readme(?:[._-][a-z0-9_-]+)?(?:[.](?:md|rst|txt))?",
                                     entry.filename.split("/")[1],re.I)):
                continue
            raw = archive.read(entry).decode("utf8","replace")
            for candidate in re.findall(r"https://(?:github|gitcode|gitee)\.com/("
                    + re.escape(owner) + r"/[\w.-]+)",raw):
                candidate = candidate.removesuffix(".git")
                if candidate==repo:
                    continue
                try:
                    links.add(safe(candidate))
                except ValueError:
                    continue
    return sorted(links)


def module_id(info):
    if info["repo"] == info["web"]:
        return info["sub"]
    return "@" + info["web"] + "::" + info["sub"]


def companion_hash(web):
    folder = DATA/"sources"/safe(web)/"HEAD"
    try:
        info = load(folder/"info.json")
        if info.get("repo")==web and info.get("hash")==sha(folder/"source.zip"):
            return info["hash"]
    except (OSError, ValueError, AttributeError):
        pass
    return None


def current_client(repo,src,module,expected):
    if not isinstance(module,str) or "::" not in module:
        return True
    web,_,sub = module.partition("::")
    return bool(expected and sub and web.startswith("@") and repo
                and web[1:] in companions(repo,src) and companion_hash(web[1:])==expected)


def frontend_options(repo,z):
    rows = []
    def append(module,package,**proof):
        counts = {k:len(package[k]) for k in ("dependencies","devDependencies")
                  if isinstance(package.get(k),dict)}
        rows.append(dict(module=module,declared=counts,**proof))
    for _,sub,_,package in web_modules(z):
        append(sub,package)
    local = bool(rows)
    if repo:
        for web in companions(repo,z):
            # Reconnaissance does not fetch other repositories. Only a selected route may build.
            folder = DATA/"sources"/web/"HEAD"
            path = folder/"source.zip"
            if not path.is_file():
                if not local:
                    rows.append(dict(module="@"+web+"::.",unverified=True))
                continue
            revision = companion_hash(web)
            if not revision:
                continue
            for _,sub,_,package in web_modules(path):
                append("@"+web+"::"+sub,package,client=revision)
    return sorted(rows,key=lambda row:row["module"])


def clients(repo, module=None):
    z = pinned(repo)
    choices = list(web_modules(z))
    if not choices or (module and module.startswith("@") and "::" in module):
        available = companions(repo,z)
        web,separator,sub = (module or "").partition("::")
        if not separator or not web.startswith("@") or web[1:] not in available:
            raise ValueError("select one same-owner frontend referenced by the repository")
        archive = pinned(web[1:])
        if not companion_hash(web[1:]):
            raise ValueError("frontend archive does not match source record")
        choices = [row for row in web_modules(archive) if row[2]==web[1:]]
        module = sub
    if module is not None:
        choices = [item for item in choices if item[1] == module]
    if len(choices)!=1:
        raise ValueError("requested frontend is missing or ambiguous")
    return choices[0]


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
        cancel = ROOT / "cancel"
        for attempt in range(2):
            if cancel.exists():
                raise RuntimeError("cancelled")
            try:
                guest = stack.enter_context(boot_worker(memory))
                break
            except (RuntimeError, BrokenPipeError) as exc:
                if attempt or not any(
                    k in str(exc) for k in ("KVM", "kernel", "guest connection", "pipe")
                ):
                    raise
                time.sleep(2)
        if not os.environ.get("LK_JOB_LEASE"):
            yield guest
            return
        import threading
        done = threading.Event()
        def watch_cancel():
            while not done.wait(.25):
                if cancel.exists():
                    guest.close()
                    return
        watcher = threading.Thread(target=watch_cancel, daemon=True)
        watcher.start()
        try:
            yield guest
        finally:
            done.set()
            watcher.join()


@contextlib.contextmanager
def boot_worker(memory):
    with tempfile.TemporaryDirectory() as tmp:
        spec = importlib.util.spec_from_file_location(
            "atelier_machine", machine.__file__
        )
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        # The isolated module otherwise picks up its mutable default tag again.
        m.IMAGE = machine.IMAGE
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
            # Fail unavailable remote asset lookups immediately inside the isolated
            # browser. Preserve loopback for the original app and local API mock.
            .replace("--disable-background-networking",
                     "--disable-background-networking --host-resolver-rules=\"MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1\"")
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
    if result["status"] == "running":
        raise TimeoutError(log.name + " exceeded " + str(seconds) + "s")
    if result["status"] != 0:
        raise RuntimeError(log.name + " " + result["output"][-500:])


def prepare(repo, module=None):
    f = area(repo)
    f.mkdir(parents=True, exist_ok=True)
    task, sub, web, p = clients(repo, module)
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


def dependency_lock(info):
    """An opt-in public dependency snapshot, never an old frontend or worker state."""
    reference=os.getenv("LK_LOCK_ROOT")
    if not reference:
        return None
    folder=Path(reference)/safe(info["repo"]).replace("/","--")
    old=load(folder/"build.json")
    lock=folder/"lock.json"
    if (any(old.get(k)!=info[k] for k in ("repo","web","sub"))
            or any(old.get(k,{}).get("hash")!=info[k]["hash"] for k in ("source","client"))
            or not lock.is_file() or sha(lock)!=old.get("lock")):
        raise ValueError("dependency snapshot does not match source and module")
    pins={}
    for item in load(lock)["packages"].values():
        if not item.get("resolved") or item.get("link"):
            continue
        base="http://127.0.0.1:8123/npm/"
        path=item["resolved"]
        if not path.startswith(base):
            raise ValueError("lock requires an unsupported origin")
        url=packages.target("/npm/"+path[len(base):])
        digest=item.get("integrity","")
        if not re.fullmatch(r"sha512-[a-zA-Z0-9+/]{86}==",digest) or pins.setdefault(url,digest)!=digest:
            raise ValueError("missing or conflicting SHA-512")
    if not pins:
        raise ValueError("empty dependency snapshot")
    return lock,pins,old["lock"]


def build(repo, module=None):
    f = area(repo)
    f.mkdir(parents=True, exist_ok=True)
    task, sub, web, p = clients(repo, module)
    z = pinned(web)
    info = dict(
        repo=repo,
        web=web,
        sub=sub,
        source=load(pinned(repo).parent / "info.json"),
        client=load(z.parent / "info.json"),
        prompt=os.environ.get("LK_BRIEF", ""),
    )
    locked=dependency_lock(info)
    if locked:
        info["dependencySnapshot"]=locked[2]
    print(repo, web, sub, flush=True)
    if (
        all(load(f / "build.json").get(k) == info[k]
            for k in ("repo", "source", "client", "web", "sub"))
        and load(f/"build.json").get("dependencySnapshot")==info.get("dependencySnapshot")
        and (f / "lock.json").is_file()
        and sha(f / "lock.json") == load(f / "build.json").get("lock")
        and (f / "app.tgz").exists()
        and sha(f / "app.tgz") == load(f / "build.json").get("digest")
    ):
        return
    save(f / "source.json", info)
    with vm() as v:
        v.serve(f/"dependencies.jsonl")
        if locked:
            v.broker.pins=locked[1]
        r = v.load(z)
        if r["status"] != 0:
            raise ValueError(r)
        cd = "cd /work/" + shlex.quote(sub) + " && "
        install="npm install"
        if locked:
            if sha(locked[0])!=locked[2]:
                raise ValueError("dependency snapshot changed")
            v.upload(locked[0],"/tmp/dependencies.json")
            install="cp /tmp/dependencies.json package-lock.json && npm ci"
        command(
            v,
            cd + install
            + " --ignore-scripts --no-audit --legacy-peer-deps --no-fund --fetch-retries=2 --maxsockets=8 --loglevel=http",
            2000,
            f / "install.log",
        )
        print(repo, "installed", flush=True)
        env = 'export NODE_OPTIONS="--openssl-legacy-provider --max-old-space-size=1152" VUE_APP_BASE_API=/api VITE_APP_BASE_API=/api BROWSERSLIST_IGNORE_OLD_DATA=1; '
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
