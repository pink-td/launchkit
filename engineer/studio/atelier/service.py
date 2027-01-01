"""CLI and React share the same SQLite project registry and worker executable."""

import stat
import argparse, sqlite3, threading, time, subprocess, uuid, sys, os, hashlib, json, re
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from source import safe, load, save, DATA, sha

HERE = Path(__file__).resolve().parent
ROOT = Path(os.getenv("LK_TRIAL_ROOT") or os.environ.get("LK_FILMS", DATA / "atelier"))
if not ROOT.is_absolute():
    raise ValueError("project storage must be absolute")
ROOT.mkdir(parents=True, exist_ok=True)
REG = ROOT / "registry.db"
HOST = "127.0.0.1"
lock = threading.RLock()
pool = threading.Semaphore(1)
from contextlib import contextmanager, closing


@contextmanager
def connect():
    db = sqlite3.connect(REG, timeout=12)
    db.row_factory = sqlite3.Row
    db.executescript("""pragma journal_mode=WAL;
 create table if not exists projects(id primary key,repo,brief,nonce unique,state,path,ts,lease,pid);
 create table if not exists project_direction(project primary key, policy not null);
 create table if not exists comparisons(ticket integer primary key,payload text not null,created real,reviewed real);
 create table if not exists feedback(id integer primary key,project,at,version,reason,ts,status);
 """)
    try:
        with db:
            yield db
    finally:
        db.close()


def checked_folder(project):
    i=project["id"]
    folder=Path(project["path"])
    repo=safe(project["repo"])
    legacy=historical(folder)
    expected=(folder.parent if legacy else ROOT/"_jobs"/i)/repo.replace("/","--")
    if folder!=expected or folder.resolve()!=expected.absolute() or legacy!=(len(i)==18):
        raise ValueError("job directory does not match registry")
    if not re.fullmatch("[0-9a-f]{18}|[0-9a-f]{32}",i):
        raise ValueError("invalid registry id")
    for name in ("ledger.db","ledger.db-wal","ledger.db-shm","ledger.db-journal"):
        path=folder/name
        try:
            info=path.lstat()
        except FileNotFoundError:
            continue  # SQLite can remove a sidecar when the last connection closes.
        if path.resolve()!=path.absolute() or info.st_nlink!=1 or not stat.S_ISREG(info.st_mode):
            raise ValueError("ledger must be private to the job")
    return folder


def find(pid):
    with connect() as d:
        row = d.execute("select * from projects where id=?", (pid,)).fetchone()
    if not row:
        raise HTTPException(404)
    checked_folder(row)
    return dict(row)


def create(url, prompt="", nonce="", *, with_result=False):
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/?", url, re.ASCII):
        raise HTTPException(422, "请填写公开 GitHub 仓库地址")
    try:
        r = safe(url.split("github.com/")[1].rstrip("/").removesuffix(".git"))
    except ValueError:
        raise HTTPException(422, "仓库地址有误")
    i = uuid.uuid4().hex
    nonce = nonce or i
    with connect() as d:
        d.execute(
            "insert or ignore into projects values(?,?,?,?,?,?,?,?,?)",
            (
                i,
                r,
                prompt,
                nonce,
                "queued",
                str(ROOT / "_jobs" / i / r.replace("/", "--")),
                time.time(),
                "",
                0,
            ),
        )
        row = d.execute(
            "select id,repo,brief from projects where nonce=?", (nonce,)
        ).fetchone()
        if (row["repo"], row["brief"]) != (r, prompt):
            raise HTTPException(409, "重复的请求标识")
        if i == row["id"]:
            from baseline import policy
            d.execute("insert into project_direction values(?,?)", (i,policy()))
    return (row["id"],i==row["id"]) if with_result else row["id"]


def alive(pid):
    if not pid:
        return False
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.OpenProcess.restype=wintypes.HANDLE
        h=kernel.OpenProcess(0x1000,False,pid)
        if not h:
            return ctypes.get_last_error()!=87  # access denied is not proof of exit
        try:
            code=wintypes.DWORD()
            return (not kernel.GetExitCodeProcess(wintypes.HANDLE(h),ctypes.byref(code))
                    or code.value==259)
        finally:
            kernel.CloseHandle(wintypes.HANDLE(h))
    try:
        os.kill(pid,0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def finish(i,lease,folder,expected_pid=None):
    # A crashed or superseded child must not publish into a newer attempt.
    receipt=folder/("state-"+lease+".json")
    outcome={}
    if lease and re.fullmatch("[0-9a-f]{32}",lease):
        try:
            outcome=load(receipt)
        except (OSError,ValueError):
            pass
    state=outcome.get("state") if isinstance(outcome,dict) else None
    if state not in ("cancelled","review","incomplete"):
        state="incomplete"
    with connect() as db:
        db.execute("begin immediate")
        current=db.execute("select state,pid from projects where id=? and lease=? "
                           "and state in ('running','stopping')",(i,lease)).fetchone()
        if not current or (expected_pid is not None and current[1]!=expected_pid):
            return False
        if current[0]=="stopping":
            state="cancelled"
        save(folder/"state.json",dict(state=state,failure=outcome.get("failure") if isinstance(outcome,dict) else None))
        db.execute("update projects set state=?,pid=0,lease='' where id=? and lease=?",(state,i,lease))
    return True


def recover(p):
    if p["state"] not in ("running","stopping") or alive(p["pid"]):
        return
    # Check the pid again under the writer lock, since the child takes over from its launcher.
    finish(p["id"],p["lease"],Path(p["path"]).parent,expected_pid=p["pid"])


def claim_worker(i,lease,pid,repo,folder):
    with connect() as db:
        return bool(db.execute("update projects set pid=? where id=? and lease=? and state='running' and repo=? and path=?",
                               (pid,i,lease,repo,str(folder))).rowcount)


def execute(i):
    with pool:
        p = find(i)
        folder = Path(p["path"]).parent
        folder.mkdir(parents=True, exist_ok=True)
        lease = uuid.uuid4().hex
        with connect() as db:
            if not db.execute(
                "update projects set state='running',lease=?,ts=?,pid=? where id=? and state='queued'",
                (lease, time.time(), os.getpid(), i),
            ).rowcount:
                return
        child = None
        try:
            with connect() as db:
                row = db.execute("select policy from project_direction where project=?", (i,)).fetchone()
            # Pre-migration tasks keep their recorded policy. Never infer it from a later launch.
            policy = row[0] if row else load(Path(p["path"]) / "baseline" / "manifest.json").get("direction","legacy")
            (folder / "state.json").unlink(missing_ok=True)
            with (folder / "worker.log").open("ab") as log:
                child = subprocess.Popen(
                    [sys.executable, "-S", str(HERE / "production.py"), p["repo"]],
                    env=dict(
                        os.environ,
                        LK_FILMS=str(folder),
                        LK_BRIEF=p["brief"],
                        LK_DIRECTION=policy,
                        LK_JOB_LEASE=lease, LK_JOB_ID=i, LK_JOB_REG=str(REG.resolve()),
                        PYTHONUNBUFFERED="1",
                    ),
                    stdout=log,
                    stderr=log,
                )
                child.wait()
                child = None
        finally:
            if child is None or child.poll() is not None:
                finish(i,lease,folder)


def start(i):
    threading.Thread(target=execute, args=(i,), daemon=False).start()


def action(i, cmd):
    with lock, connect() as d:
        d.execute("begin immediate")
        a=d.execute("select * from projects where id=?",(i,)).fetchone()
        if not a:
            raise HTTPException(404)
        folder = checked_folder(a).parent
        folder.mkdir(parents=True, exist_ok=True)
        if cmd=="cancel" and a["state"] in ("stopping","cancelled"):
            pass
        elif cmd == "cancel" and a["state"] in ("queued", "running"):
            (folder / "cancel").touch()
            d.execute(
                "update projects set state=case when state='running' then 'stopping' else 'cancelled' end where id=?",
                (i,),
            )
        elif cmd == "resume" and a["state"] in ("cancelled", "incomplete"):
            (folder / "cancel").unlink(missing_ok=True)
            ledger = Path(a["path"]) / "ledger.db"
            if ledger.exists():
                with closing(sqlite3.connect(ledger)) as journal, journal:
                    if journal.execute(
                        "select 1 from sqlite_master where name='spending_pause'"
                    ).fetchone():
                        journal.execute(
                            "delete from spending_pause where reason='billing'"
                        )
            d.execute("update projects set state='queued' where id=?", (i,))
            d.commit()
            start(i)
        else:
            raise HTTPException(409, "当前状态不支持该操作")
    return status(i)


def historical(f):
    # The demo index imports old, offline projects only from these two locations.
    return f.parent in (ROOT, ROOT / "cinema")


def local_asset(folder,key):
    if not isinstance(key,str) or not re.fullmatch(r"[a-zA-Z0-9._-]+(?:/[a-zA-Z0-9._-]+)?",key):
        return None
    if any(part in (".","..") for part in key.split("/")):
        return None
    path=folder/key
    if path.resolve()!=folder.resolve()/key or not path.is_file() or path.stat().st_nlink!=1:
        return None
    return path


def catalog(i):
    p=find(i)
    f=Path(p["path"])
    current=not historical(f)
    if f.resolve()!=f.absolute() or not local_asset(f,"audit.json"):
        return []
    q=load(f/"audit.json")
    from integrity import approved_media
    if q.get("diagnostic") or (current and not approved_media(f,q)):
        return []
    pointer=local_asset(f,"review-pointer.json")
    if pointer and not current:
        winner=load(pointer)
        code=winner.get("code","")
        if not isinstance(code,str) or not re.fullmatch("[A-Za-z0-9_-]+",code):
            return []
        f=f.parent/"review"/f.name/code
        if f.resolve()!=f.absolute() or not local_asset(f,"report.json"):
            return []
        q=load(f/"report.json")
    movie=local_asset(f,"spot.mp4")
    if not q.get("verified") or not movie or (not current and sha(movie)!=q.get("sha")):
        return []
    selected="spot.mp4"
    if not current and local_asset(f,"review-print/review.json"):
        review=load(f/"review-print/review.json")
        alternate=local_asset(f,"review-print/review.mp4")
        if (review and alternate and review.get("assembly")==q.get("approval",{}).get("assembly")
                and sha(alternate)==review.get("movie")):
            selected="review-print/review.mp4"
            q["version"]=review["movie"]
    route=q.get("route") or {}
    paths=route.get("paths") or [route.get("path")]
    labels={"A":"模块或示例","B":"模拟服务与数据","C":"概念示意","D":"隔离实拍"}
    kinds="、".join(labels[k] for k in labels if k in paths) or "来源待核对"
    released=(current and q.get("humanReview")=="approved" and
              q.get("approval",{}).get("humanApproved") is True and
              not q["approval"].get("decision",{}).get("releaseBlockers") and
              not q.get("evidenceBundle",{}).get("returnTo"))
    stage="历史审片稿" if not current else "可交付" if released else "待审片"
    version=q["version"]
    boundary=q.get("disclosure") or route.get("boundary") or "仅供本机核对"
    result=[]
    capture=q.get("mainCapture","master/operation.mp4")
    files=[selected,"masterA.wav","masterB.wav"]
    if isinstance(capture,str) and re.fullmatch(r"(master|raw-[\w-]+)/operation\.mp4",capture):
        files.insert(1,capture)
    for key in files:
        path=local_asset(f,key)
        if not path:
            continue
        result.append((path,dict(file=key,src=f"/projects/{i}/media/{key}",version=version,
                                stage=stage,kinds=kinds,disclosure=f"{stage} · {kinds} · {boundary}")))
    return result


def inventory(i):
    """Local CLI only. Never put filesystem paths or configuration in the web response."""
    if not isinstance(i,str) or not re.fullmatch(r"[a-f0-9]{18}|[a-f0-9]{32}",i):
        raise ValueError("invalid project id")
    project=find(i)
    folder=checked_folder(project)
    repo=safe(project["repo"])
    legacy=historical(folder)
    audit=local_asset(folder,"audit.json")
    audit_hash=sha(audit) if audit else None
    if audit and load(audit).get("repo")!=repo:
        raise ValueError("audit belongs to another repository")
    files=catalog(i)
    version=files[0][1]["version"] if files else None
    def fingerprint(path):
        return dict(path=str(path),bytes=path.stat().st_size,sha256=sha(path))
    media=[dict(entry,**fingerprint(path)) for path,entry in files]
    evidence=[]
    if files:
        base=files[0][0].parent
        if files[0][1]["file"].startswith("review-print/"):
            evidence.append(local_asset(base,"review.json"))
            base=base.parent
        evidence.append(local_asset(base,"report.json" if base!=folder else "audit.json"))
        for path,entry in files:
            if entry["file"].endswith("/operation.mp4"):
                evidence.append(local_asset(path.parent,"evidence.json"))
    receipt=None if legacy else local_asset(folder.parent,"worker-entry.json")
    if receipt:
        stamp=load(receipt)
        if (stamp.get("job")!=i or stamp.get("repo")!=repo or stamp.get("folder")!=str(folder)):
            raise ValueError("worker entry belongs to another job")
    snapshot=[fingerprint(path) for path in evidence if path]
    latest=find(i)
    if (latest["path"]!=project["path"] or latest["state"]!=project["state"]
            or latest["lease"]!=project["lease"] or (audit and sha(audit)!=audit_hash)
            or (files and catalog(i)!=files)):
        raise ValueError("delivery changed during inspection")
    missing=[]
    if not files:
        missing.append("无通过版本核对的影片")
    if not any(m["file"].endswith("/operation.mp4") for m in media):
        missing.append("无可核对的原始录屏")
    if not evidence or not all(evidence):
        missing.append("证据不完整")
    return dict(id=i,repo=repo,state=project["state"],legacy=legacy,version=version,
                folder=str(folder),registry=str(REG),media=media,missing=missing,
                evidence=snapshot,workerReceipt=fingerprint(receipt) if receipt else None,
                entry=[str(HERE/name) for name in ("Trial.cmd","service.py","production.py","premiere.py")],
                guide=str(HERE/"PRODUCTION.md"))


def cuts(i:str):
    return [entry for _,entry in catalog(i)]


def events(i, after=0):
    f = Path(find(i)["path"]) / "ledger.db"
    if not f.exists():
        return []
    with closing(sqlite3.connect(f.as_uri() + "?mode=ro", uri=True)) as d:
        return [
            dict(id=j, message=progress_text(json.loads(a).get("message","")))
            for j, a in d.execute(
                "select id,body from events where dst='client' and kind!='end' and id>? order by id",
                (after,),
            )
        ]


def latest_message(folder):
    file = Path(folder) / "ledger.db"
    if not file.is_file():
        return ""
    with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("select 1 from sqlite_master where name='events'").fetchone():
            return ""
        row = db.execute(
            "select body from events where dst='client' and kind!='end' order by id desc limit 1"
        ).fetchone()
    return json.loads(row[0]).get("message", "") if row else ""


def progress_text(message):
    # Only translate known work identifiers. Never expose tool output or exception text.
    actor,_,task=str(message).partition(" · ")
    stage = {
        "take":"正在录制产品操作和结果",
        "inspection":"正在核对录制结果与产品证据",
        "plates":"正在检查哪些界面对象可以独立编辑",
        "concert":"导演正在协调画面和音乐的节奏",
        "blocking":"正在安排镜头和结果停留时间",
        "assembly":"正在合成画面",
        "candidate":"正在复核画面与声音版本",
        "soundLock":"正在比较两版配乐",
    }.get(task)
    return stage or {
        "research":"正在核对源码和功能入口",
        "marketing":"正在整理产品价值与受众",
        "director":"正在安排故事和镜头",
        "builder":"正在准备产品演示",
        "motion":"正在制作画面与动效",
        "music":"正在制作配乐和操作声",
        "review":"正在检查成片与素材",
    }.get(actor,"正在制作，进度会自动保存")


def project_message(p,billing):
    state=p["state"]
    if billing:
        return "DeepSeek 余额不足，进度已保存。补充余额后可手动继续。"
    if state=="running":
        return progress_text(latest_message(p["path"]))
    return {
        "queued":"已加入制作队列，等待工作机空闲",
        "stopping":"正在停止任务并保存已完成的工作",
        "cancelled":"已暂停。继续时会复用已完成的工作，未完成的步骤可能重试并计费。",
        "incomplete":"制作未完成。已保存进度，继续时可能重试未完成的步骤并计费。",
        "review":"已完成制作，正在核对审片版本",
    }.get(state,"正在读取项目状态")


def review_gap(p):
    if p["state"] not in ("incomplete","review"):
        return ""
    root=Path(p["path"])
    ledger=local_asset(root,"ledger.db")
    if not ledger:
        return ""
    with closing(sqlite3.connect(ledger.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if not db.execute("select 1 from sqlite_master where name='heads'").fetchone():
            return ""
        facts={k:json.loads(v) for k,v in db.execute(
            "select h.scope,v.content from heads h join versions v on h.hash=v.hash "
            "where h.state='current' and h.scope in ('inspection','take','reviewFile')")}
    inspection=facts.get("inspection",{})
    route=facts.get("reviewFile",{}).get("evidenceBundle",{}).get("returnTo")
    if inspection.get("pickup") or route=="builder":
        return "需补拍结果。请核对演示环境和操作条件，再复核实拍结果。"
    if facts.get("take",{}).get("unavailable"):
        return "当前拍法不可行。请核对运行条件或改用可核实的概念示意。"
    if route=="motion":
        return "结果在当前构图中不够清晰，请调整取景并重新审片。"
    if route=="director" or ("usable" in inspection and not inspection["usable"]):
        return "证据不足。请缩小宣传主张或补充能展示变化的操作。"
    return ""


def status(i):
    p = find(i)
    if p["state"] in ("running","stopping"):
        recover(p)
        p=find(i)
    folder = Path(p["path"]).parent
    billing = False
    if p["state"] == "incomplete":
        billing = load(folder / "state.json").get("failure") == "billing"
        if not (folder / "state.json").exists() and (folder / "worker.log").is_file():
            with (folder / "worker.log").open("rb") as stream:
                stream.seek(max(0, stream.seek(0, 2) - 256))
                billing = stream.read().strip().endswith(b"DeepSeek HTTP 402")
    available=cuts(i) if p["state"]=="review" else []
    gap=review_gap(p)
    if p["state"]=="review" and not available:
        gap="当前审片版本已失效或文件不完整，请重新核对素材和批准版本。"
    return dict(
        id=i,
        repo=p["repo"],
        state=p["state"],
        billing=billing,
        message=project_message(p,billing),
        cuts=available, gap=gap,
    )


def current_review(i, version):
    from integrity import approved_media
    p = find(i)
    root = Path(p["path"])
    audit = load(root/"audit.json")
    if (p["state"]!="review" or historical(root) or version!=audit.get("version")
            or not approved_media(root,audit)):
        raise HTTPException(409,"审片版本已变更，请重新核对")
    return root,audit


def feedback_item(i,n):
    with connect() as d:
        row=d.execute("select f.*,r.payload from feedback f left join comparisons r on r.ticket=f.id "
                      "where f.id=? and f.project=?",(n,i)).fetchone()
    if not row:
        raise HTTPException(404,"找不到反馈")
    return dict(row)


def comparison_file(root,n,record):
    path=root/"feedback"/str(n)/record["sha"]/"comparison.mp4"
    if (not path.resolve().is_relative_to(root.resolve()) or not path.is_file()
            or sha(path)!=record["sha"]):
        raise HTTPException(409,"对照稿缺失或已改变")
    return path


def compare_score(i,n):
    from review_audio import compare,alternative
    import tempfile
    row=feedback_item(i,n)
    root,audit=current_review(i,row["version"])
    tag=alternative(root,audit)
    if row["status"]!="open" or not tag:
        raise HTTPException(409,"反馈已处理或没有可用的另一版配乐")
    base=root/"feedback"/str(n)
    if not base.resolve().is_relative_to(root.resolve()):
        raise HTTPException(409,"无效的对照目录")
    base.mkdir(parents=True,exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            folder=Path(tmp)/"render"
            report=compare(root,audit,tag,folder)
            report.update(ticket=n,version=row["version"],frame=int(row["at"]*30),
                          decision="保留画面，改用配乐 "+tag+" 进行对照")
            _,now=current_review(i,row["version"])
            if now["sha"]!=report["source"] or sha(root/("master"+tag+".wav"))!=report["master"]:
                raise HTTPException(409,"素材版本已改变")
            with connect() as d:
                changed=d.execute("update feedback set status='compare' where id=? and status='open'",(n,))
                if changed.rowcount!=1:
                    raise HTTPException(409,"反馈已处理")
                target=base/report["sha"]
                if not target.exists():
                    folder.rename(target)
                comparison_file(root,n,report)
                d.execute("insert into comparisons values(?,?,?,null)",(n,json.dumps(report),time.time()))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        raise HTTPException(422,"配乐或画面未通过复核，原稿保持不变") from exc
    return report


def review_comparison(i,n,version,revision,choice):
    row=feedback_item(i,n)
    if row["version"]!=version or not row["payload"] or choice not in ("prefer-original","prefer-alternate","rework"):
        raise HTTPException(409,"请核对反馈和对照稿")
    root,audit=current_review(i,version)
    report=json.loads(row["payload"])
    if report["sha"]!=revision or audit["sha"]!=report["source"]:
        raise HTTPException(409,"对照版本已变更")
    comparison_file(root,n,report)
    with connect() as d:
        changed=d.execute("update feedback set status=? where id=? and status='compare'",(choice,n))
        if changed.rowcount!=1:
            raise HTTPException(409,"反馈已处理")
        d.execute("update comparisons set reviewed=? where ticket=?",(time.time(),n))
    return dict(id=n,status=choice)


def feedback(i, at, version, reason):
    if not reason.strip():
        raise HTTPException(422,"请填写具体意见")
    a = cuts(i)
    if not a or version != a[0]["version"]:
        raise HTTPException(409, "成片版本已变更")
    p = find(i)
    f = Path(p["path"])
    if not 0 <= at < load(f / "audit.json")["media"]["frames"] / 30:
        raise HTTPException(422, "时间点不在片内")
    with connect() as d:
        n = d.execute(
            "insert into feedback(project,at,version,reason,ts,status) values(?,?,?,?,?,'open')",
            (i, at, version, reason, time.time()),
        ).lastrowid
    from hub import Ledger

    l = Ledger(f)
    with l.db:
        l.event(
            "finding",
            "client",
            "director",
            dict(id=n, scope=version, frame=int(at * 30), reason=reason),
        )
    l.db.close()
    return dict(id=n)


app = FastAPI(docs_url=None, redoc_url=None)


@app.middleware("http")
async def origin(req, call):
    host = req.headers.get("host", "").split(":")[0]
    if host not in ("127.0.0.1", "localhost", "testserver") or req.headers.get(
        "origin", ""
    ) not in ("", "http://" + req.headers["host"]):
        return JSONResponse({}, status_code=403)
    return await call(req)


class Input(BaseModel):
    url: str
    prompt: str = Field("", max_length=1500)
    nonce: str = Field("", max_length=80)


class Feedback(BaseModel):
    at: float
    version: str
    reason: str = Field(min_length=1, max_length=1200)


@app.get("/")
def home():
    return FileResponse(HERE / "index.html")


@app.get("/studio.js")
def script():
    return FileResponse(HERE / "dist/studio.js")


@app.get("/projects")
def listing():
    with connect() as d:
        rows = list(
            d.execute("select id,repo,state from projects order by ts desc limit 35")
        )
    return [dict(r) for r in rows]


@app.post("/projects")
def submit(b: Input):
    i,created = create(b.url.strip(), b.prompt, b.nonce, with_result=True)
    if created:
        start(i)
    return status(i)


app.get("/projects/{i}")(status)
app.get("/projects/{i}/events")(events)
app.get("/projects/{i}/cuts")(cuts)


@app.get("/projects/{i}/feedback")
def feedback_list(i: str):
    from review_audio import alternative
    root=Path(find(i)["path"])
    audit=load(root/"audit.json")
    with connect() as d:
        rows=d.execute("select f.id,at,version,reason,status,payload from feedback f "
                       "left join comparisons r on f.id=r.ticket where project=? order by f.id desc",(i,))
        return dict(alternate=None if historical(root) else alternative(root,audit),
                    items=[dict(dict(row),payload=json.loads(row["payload"]) if row["payload"] else None)
                           for row in rows])


@app.post("/projects/{i}/feedback/{n}/compare")
def make_comparison(i:str,n:int):
    return compare_score(i,n)


@app.get("/projects/{i}/feedback/{n}/comparison")
def listen_comparison(i:str,n:int):
    ticket=feedback_item(i,n)
    if not ticket["payload"]:
        raise HTTPException(404)
    root,audit=current_review(i,ticket["version"])
    report=json.loads(ticket["payload"])
    if audit["sha"]!=report["source"]:
        raise HTTPException(409,"对照稿已过期")
    return FileResponse(comparison_file(root,n,report),headers={"Cache-Control":"no-store"})


class ReviewChoice(BaseModel):
    version:str
    revision:str
    choice:str


@app.post("/projects/{i}/feedback/{n}/review")
def review_choice(i:str,n:int,b:ReviewChoice):
    return review_comparison(i,n,b.version,b.revision,b.choice)


@app.post("/projects/{i}/feedback")
def note(i: str, b: Feedback):
    return feedback(i, b.at, b.version, b.reason)


@app.post("/projects/{i}/{cmd}")
def control(i: str, cmd: str):
    return action(i, cmd)


@app.get("/projects/{i}/history")
def history(i: str):
    from integrity import prior_prints
    return [dict(row,src=f"/projects/{i}/history/{row['sha']}") for row in prior_prints(find(i)["path"])]


@app.get("/projects/{i}/history/{key}")
def prior_movie(i: str, key: str):
    if not any(row["sha"] == key for row in history(i)):
        raise HTTPException(404)
    movie=local_asset(Path(find(i)["path"]),f"prints/{key}.mp4")
    if not movie:
        raise HTTPException(404)
    return FileResponse(movie,filename="expired-review-"+key[:12]+".mp4")


@app.get("/projects/{i}/media/{key:path}")
def media(i: str, key: str, v: str = "", download: bool = False):
    for path,entry in catalog(i):
        if key!=entry["file"]:
            continue
        if v and v!=entry["version"]:
            raise HTTPException(409,"审片版本已变更，请刷新")
        filename=None
        if download:
            tag=re.sub(r"[^a-zA-Z0-9_-]","",entry["version"])[:12]
            filename=f'LaunchKit-{entry["stage"]}-{entry["kinds"]}-{tag}-{path.name}'
        return FileResponse(path,filename=filename,headers={"Cache-Control":"no-store"})
    raise HTTPException(404)


def demo_index():
    for path in [*ROOT.glob("*--*/audit.json"), *ROOT.glob("cinema/*--*/audit.json")]:
        a = load(path)
        if not a.get("verified"):
            continue
        k = a["sha"][:18]
        with connect() as d:
            d.execute(
                "insert or ignore into projects values(?,?,?,?,?,?,?,?,?)",
                (
                    k,
                    a["repo"],
                    "",
                    k,
                    "review",
                    str(path.parent),
                    path.stat().st_mtime,
                    "",
                    0,
                ),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "cmd", choices=["run", "serve", "status", "cancel", "resume", "list", "inspect"]
    )
    p.add_argument("value", nargs="?")
    p.add_argument("--prompt", default="")
    args = p.parse_args()
    if args.cmd=="inspect":
        try:
            print(json.dumps(inventory(args.value),ensure_ascii=False,indent=2))
        except (HTTPException,ValueError,OSError) as exc:
            p.error(str(exc))
        sys.exit(0)
    demo_index()
    if args.cmd == "serve":
        import uvicorn

        with connect() as d:
            active=[dict(row) for row in d.execute("select * from projects where state in ('running','stopping')")]
        for project in active:
            checked_folder(project)
            recover(project)
        with connect() as d:
            ready = [
                r[0] for r in d.execute("select id from projects where state='queued'")
            ]
        for i in ready:
            start(i)
        uvicorn.run(app, host=HOST, port=8791)
    elif args.cmd == "run":
        i = create(args.value, args.prompt)
        print(i, flush=True)
        execute(i)
        print(status(i))
    elif args.cmd == "list":
        print(listing())
    elif args.cmd == "status":
        print(status(args.value))
    else:
        print(action(args.value, args.cmd))
