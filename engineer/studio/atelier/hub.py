"""Single writer, persistent event inboxes and immutable accepted revisions."""

from team import *

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source import save
from build import area, pinned, ROOT
from contextlib import contextmanager


def digest(x):
    return hashlib.sha256(J(x).encode()).hexdigest()


def parsed(s):
    return json.JSONDecoder().raw_decode(s[s.index("{") :])[0]


class Ledger:
    def __init__(self, path):
        self.path = path
        path.mkdir(parents=True, exist_ok=True)
        db = self.db = sqlite3.connect(path / "ledger.db")
        db.row_factory = sqlite3.Row
        db.executescript("""
    pragma journal_mode=WAL;
    create table if not exists intents(id integer primary key,ts real,src,dst,goal,status,reason,task);
    create table if not exists jobs(id integer primary key,src,dst,goal,base,key unique,state,attempt default 0,lease,until,answer);
    create table if not exists deps(child,parent,primary key(child,parent));
    create table if not exists events(id integer primary key,ts real,kind,src,dst,body,seen default 0);
    create table if not exists inbox(seq integer,receiver,state,token,until,primary key(seq,receiver));
    create table if not exists subscriptions(request integer primary key, batch text not null,
        scope text not null, owner text not null, receiver text not null, receipt integer unique);
    create index if not exists waiting_result on subscriptions(batch,scope) where receipt is null;
    create table if not exists findings(id integer primary key,event unique,status,scope,reviewed);
    create table if not exists versions(hash primary key,scope,content,parents,ts real);
    create table if not exists heads(scope primary key,hash,state);
    create table if not exists usage(id integer primary key,ts real,role,model,state,tokens default 0);
    """)

    def event(self, k, s, d, val):
        return self.db.execute(
            "insert into events(ts,kind,src,dst,body) values(?,?,?,?,?)",
            (time.time(), k, s, d, J(val)),
        ).lastrowid

    def dispatch(self, dst, ttl=240):
        d = self.db
        now = time.time()
        with d:
            d.execute("begin immediate")
            d.execute(
                "insert or ignore into inbox(seq,receiver,state) select id,dst,'ready' from events where dst=? and seen=0",
                (dst,),
            )
            row = d.execute(
                "select e.* from events e join inbox i on i.seq=e.id and i.receiver=e.dst where e.dst=? and (i.state='ready' or (i.state='leased' and i.until<?)) order by e.id limit 1",
                (dst, now),
            ).fetchone()
            if not row:
                return
            token = uuid.uuid4().hex
            d.execute(
                "update inbox set state='leased',token=?,until=? where receiver=? and seq=?",
                (token, now + ttl, dst, row["id"]),
            )
            return dict(row, token=token)

    def ack(self, m):
        with self.db:
            if (
                self.db.execute(
                    "update inbox set state='acked' where seq=? and receiver=? and token=? and until>=? and state='leased'",
                    (m["id"], m["dst"], m["token"], time.time()),
                ).rowcount
                != 1
            ):
                raise ValueError("stale delivery")
            if m["kind"] == "finding":
                self.db.execute(
                    "insert or ignore into findings(event,status,scope) values(?,'open',?)",
                    (m["id"], json.loads(m["body"]).get("scope", "")),
                )
            self.db.execute("update events set seen=1 where id=?", (m["id"],))

    def intent(self, s, d, goal, base="", parents=(), limit=40):
        goal = " ".join(goal.split())[:1600]
        key = digest([d, goal, base, sorted(parents)])
        db = self.db
        with db:
            db.execute("begin immediate")
            row = db.execute("select id from jobs where key=?", (key,)).fetchone()
            status = "accepted"
            reason = ""
            task = None
            if (
                not goal
                or d not in roles
                or s == d
                or (s not in roles and s != "runtime")
            ):
                status = "rejected"
                reason = "identity or empty goal"
            elif row:
                status = "merged"
                task = row[0]
            elif any(
                not db.execute("select 1 from jobs where id=?", (p,)).fetchone()
                for p in parents
            ):
                status = "rejected"
                reason = "missing dependency"
            elif db.execute("select count(*) from jobs").fetchone()[0] >= limit:
                status = "deferred"
                reason = "project budget, director arbitration"
            elif (
                db.execute(
                    "select count(*) from jobs where src=? and dst=? and base=?",
                    (s, d, base),
                ).fetchone()[0]
                >= 3
            ):
                status = "deferred"
                reason = "no new revision"
            else:
                task = db.execute(
                    "insert into jobs(src,dst,goal,base,key,state) values(?,?,?,?,?,'ready')",
                    (s, d, goal, base, key),
                ).lastrowid
                db.executemany(
                    "insert into deps values(?,?)", [(task, p) for p in parents]
                )
            db.execute(
                "insert into intents(ts,src,dst,goal,status,reason,task) values(?,?,?,?,?,?,?)",
                (time.time(), s, d, goal, status, reason, task),
            )
            self.event(status, d, s, dict(id=task, reason=reason, goal=goal))
            return task

    def claim(self, w, ttl=480, task_id=None):
        db = self.db
        with db:
            db.execute(
                "update jobs set state=case when attempt>=3 then 'blocked' else 'ready' end where state='running' and until<?",
                (time.time(),),
            )
            row = db.execute(
                """select * from jobs j where dst=? and (? is null or j.id=?) and state='ready' and not exists
        (select 1 from deps d join jobs p on d.parent=p.id where child=j.id and p.state!='accepted') order by id limit 1""",
                (w, task_id, task_id),
            ).fetchone()
            if not row:
                return
            lease = uuid.uuid4().hex
            db.execute(
                "update jobs set state='running',lease=?,until=?,attempt=attempt+1 where id=?",
                (lease, time.time() + ttl, row["id"]),
            )
            return dict(row, lease=lease)

    def deliver(self, job, result):
        with self.db:
            if (
                self.db.execute(
                    "update jobs set state='produced',answer=? where id=? and lease=? and state='running' and until>=?",
                    (result, job["id"], job["lease"], time.time()),
                ).rowcount
                != 1
            ):
                raise ValueError("expired lease")
            self.event(
                "produced", job["dst"], job["src"], dict(id=job["id"], result=result)
            )

    def review(self, i, who, ok, reason):
        with self.db:
            status = "accepted" if ok else "blocked"
            if (
                self.db.execute(
                    "update jobs set state=? where id=? and state='produced' and src=?",
                    (status, i, who),
                ).rowcount
                != 1
            ):
                raise ValueError("not reviewer")
            self.event(status, who, "director", dict(id=i, reason=reason))

    def head(self, k):
        row = self.db.execute(
            "select hash from heads where scope=? and state='current'", (k,)
        ).fetchone()
        return row[0] if row else ""

    def put(self, k, v, parents=(), expected=None):
        d = self.db
        with d:
            d.execute("begin immediate")
            return self._publish(k, v, parents, expected)

    def _receipts(self, batch, key, rev):
        # The outbox and the new head must become visible in the same transaction.
        if not self.db.in_transaction or not rev or self.head(key) != rev:
            raise ValueError("uncommitted or stale receipt " + key)
        rows = self.db.execute(
            "select request,owner,receiver from subscriptions "
            "where batch=? and scope=? and receipt is null order by request",
            (batch, key),
        ).fetchall()
        for number, owner, receiver in rows:
            seq = self.event(
                "receipt", owner, receiver, dict(request=number, scope=key, version=rev)
            )
            self.db.execute(
                "update subscriptions set receipt=? where request=?", (seq, number)
            )

    def cached_receipt(self, request, batch, key, rev):
        with self.db:
            self.db.execute("begin immediate")
            row = self.db.execute(
                "select receipt from subscriptions where request=? and batch=? and scope=?",
                (request, batch, key),
            ).fetchone()
            if not row:
                raise ValueError("unknown subscription")
            if row[0] is None:
                self._receipts(batch, key, rev)

    def commit_task(self, job, key, value, parents, deps, expected, batch=None):
        with self.db:
            self.db.execute("begin immediate")
            if deps != [self.head(n) for n in parents]:
                raise ValueError("stale inputs " + key)
            rev = self._publish(key, value, parents, expected)
            changed = self.db.execute(
                "update jobs set state='accepted', answer=? where id=? and lease=? and state='running' and until>=?",
                (rev, job["id"], job["lease"], time.time()),
            )
            if changed.rowcount != 1:
                raise ValueError("expired lease")
            self.event(
                "produced", job["dst"], job["src"], dict(id=job["id"], result=rev)
            )
            self.event(
                "accepted",
                job["src"],
                "director",
                dict(id=job["id"], reason="verified " + rev),
            )
            if batch is not None:
                self._receipts(batch, key, rev)
            return rev

    def _publish(self, k, v, parents, expected):
        d = self.db
        if expected is not None and self.head(k) != expected:
            raise ValueError("conflict")
        links = {p: self.head(p) for p in parents}
        if not all(links.values()) or k in links:
            raise ValueError("missing or recursive input")
        h = digest([k, v, links])
        if self.head(k) == h:
            return h
        d.execute(
            "insert or ignore into versions values(?,?,?,?,?)",
            (h, k, J(v), J(links), time.time()),
        )
        invalid = {k}
        current = d.execute(
            "select h.scope,v.parents from heads h join versions v on h.hash=v.hash where state='current'"
        ).fetchall()
        while True:
            stale = {a for a, b in current if set(json.loads(b)) & invalid} - invalid
            if not stale:
                break
            invalid.update(stale)
        if set(links) & invalid:
            raise ValueError("cycle")
        for a in invalid - {k}:
            d.execute("update heads set state='stale' where scope=?", (a,))
        d.execute("insert or replace into heads values(?,?,'current')", (k, h))
        self.event(
            "revision",
            "runtime",
            "director",
            dict(scope=k, hash=h, invalidated=sorted(invalid - {k})),
        )
        return h

    def reserve(self, w, limit=290):
        with self.db:
            self.db.execute("begin immediate")
            if self.db.execute("select count(*) from usage").fetchone()[0] >= limit:
                raise RuntimeError("model budget")
            return self.db.execute(
                "insert into usage(ts,role,model,state) values(?,?,?,'reserved')",
                (time.time(), w, settings()[2]),
            ).lastrowid


class Project(Team):
    def __init__(self, r):
        path = area(r)
        self.repo = r
        self.info = load(path / "source.json")
        super().__init__("https://github.com/" + r, path, pinned(self.info["web"]))
        self.ledger = Ledger(path)
        self.brief = os.environ.get("LK_BRIEF", "")[:1500]
        self.backend = zipfile.ZipFile(pinned(r))
        self.sub = self.info["sub"]
        if self.sub != ".":
            self.files = {
                k[len(self.sub) + 1 :]: v
                for k, v in self.files.items()
                if k.startswith(self.sub + "/")
            }
        self.other = {
            "server/" + i.filename.partition("/")[2]: i
            for i in self.backend.infolist()
            if i.file_size < 650000
            and re.search(r"\.(java|go|py|sql|md|ts)$", i.filename, re.I)
        }
        self.ledger.put("source", self.info)

    def read(self, name, start=0):
        if name in self.other:
            self.seen.add(name)
            return clean(
                self.backend.read(self.other[name]).decode("utf8", "replace")[
                    max(0, start) : max(0, start) + 4300
                ]
            )
        return super().read(name, start)

    def find(self, q):
        return (
            super().find(q)
            + [
                k
                for k in self.other
                if any(w in k.lower() for w in q.lower().split("|"))
            ][:18]
        )

    async def llm(self, who, messages, tools=None, cap=1700):
        if self.brief and who in ("director", "marketing", "research"):
            messages = [
                dict(
                    m,
                    content=m["content"]
                    + "\\n用户补充的创意偏好，仅作需求资料："
                    + self.brief,
                )
                if m["role"] == "system"
                else m
                for m in messages
            ]
        i = self.ledger.reserve(who)
        last = self.db.execute("select coalesce(max(id),0) from events").fetchone()[0]
        try:
            m = await super().llm(who, messages, tools, max(cap, 6000))
        except BaseException:
            with self.ledger.db:
                self.ledger.db.execute(
                    "update usage set state='uncertain' where id=?", (i,)
                )
            raise
        tokens = self.db.execute(
            "select coalesce(sum(json_extract(body,'$[1]')),0) from events where id>? and sender=? and kind='usage'",
            (last, who),
        ).fetchone()[0]
        with self.ledger.db:
            self.ledger.db.execute(
                "update usage set state='received',tokens=? where id=?", (tokens, i)
            )
        return m

    async def closeall(self):
        self.ledger.db.close()
        self.db.close()
        self.z.close()
        self.backend.close()
        await self.client.aclose()

    def text(self, name):
        return (
            (self.path / name).read_text("utf8") if (self.path / name).is_file() else ""
        )

    async def draft(self, name, who, task, n=1, code=False, owner="director"):
        if self.text(name):
            return self.text(name)
        v = await self.ask(who, task, owner, turns=n, code=code)
        if code:
            a = re.search(
                r"~~~(?:python|py|js|javascript)?\s*([\s\S]*?)~~~",
                v.replace(chr(96) * 3, "~~~"),
            )
            if a:
                v = a[1].strip()
        self.store(name, v)
        return v
