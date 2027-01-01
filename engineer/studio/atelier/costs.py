"""Project-wide request journal. No raw prompts, secrets, or request bodies."""

import asyncio, contextvars, hashlib, json, os, time, uuid
import httpx

job_scope = contextvars.ContextVar("production_job", default=(None,None,None))
task_scope = contextvars.ContextVar("production_task", default="unscoped")


class Halt(RuntimeError):
    """Never turn billing/transport failure into an editorial rejection."""


def initialise(db, baseline=None):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS requests(
      id TEXT PRIMARY KEY, task TEXT, role TEXT, model TEXT, ts REAL, signature TEXT,
      status TEXT, estimate INTEGER, response TEXT UNIQUE, prompt INTEGER, completion INTEGER,
      cached INTEGER, total INTEGER, finish TEXT, elapsed REAL);
    CREATE TABLE IF NOT EXISTS request_attempts(
      request_id TEXT PRIMARY KEY, invocation TEXT, attempt INTEGER, retry_reason TEXT,
      job INTEGER, job_attempt INTEGER, phase TEXT, images INTEGER, duplicate_of TEXT);
    CREATE TABLE IF NOT EXISTS request_windows(
      request_id TEXT PRIMARY KEY, system_chars INTEGER, user_chars INTEGER,
      recent INTEGER, previous INTEGER, claims INTEGER, contested INTEGER, stale INTEGER);
    CREATE TABLE IF NOT EXISTS spending_pause(reason TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS cost_policy(id INTEGER PRIMARY KEY, max_calls INTEGER, max_tokens INTEGER);
    """)
    with db:
        db.execute(
            "insert or ignore into cost_policy values(1,?,?)",
            (
                baseline["calls"] if baseline else int(os.getenv("LK_CALL_LIMIT", "160")),
                baseline["tokens"] if baseline else int(os.getenv("LK_TOKEN_LIMIT", "0")),
            ),
        )


def window_counts(payload):
    """Measure the serialized request without persisting prompts or repository text."""
    sizes = {"system":0,"user":0}
    counts = (None,)*5
    for message in payload.get("messages",[]):
        role, text = message.get("role"), message.get("content")
        if role not in sizes or not isinstance(text,str):
            continue
        sizes[role] += len(text)
        if role != "user":
            continue
        _, marker, material = text.partition("\n工具资料，按需 expand(ref,start) 恢复原文\n")
        if marker:
            try:
                data = json.loads(material.rsplit("\n",1)[-1])
                claims = data.get("claims",{})
                counts = (len(data["recent"]),len(data["previous_attempt_refs"]),len(claims),
                          sum(c.get("status")=="contested" for c in claims.values()),
                          sum(c.get("status")=="recheck" for c in claims.values()))
            except (ValueError,TypeError,KeyError,AttributeError):
                pass
    return (sizes["system"],sizes["user"],*counts)


def reserve(db, role, model, payload, *, invocation=None, attempt=0, retry_reason=None):
    if type(payload.get("max_tokens")) is not int or payload["max_tokens"] <= 0:
        raise Halt("无效的请求上限")
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
    key = hashlib.sha256(raw).hexdigest()
    # Upper allowance for plain text. Encoded images cost extra capacity until reconciled.
    estimate = len(raw) + payload["max_tokens"] + 128
    images = 0
    for m in payload.get("messages", []):
        if isinstance(m.get("content"), list):
            for part in m["content"]:
                url = part.get("image_url", {}).get("url", "")
                if url:
                    images += 1
                if url.startswith("data:image/"):
                    # Contact sheets are not tokenized as literal base64 by the vision endpoint.
                    estimate += 8192 - len(url.encode())
    rid = uuid.uuid4().hex
    with db:
        db.execute("begin immediate")
        if db.execute("select 1 from spending_pause").fetchone():
            raise Halt("DeepSeek HTTP 402")
        calls, limit = db.execute(
            "select max_calls,max_tokens from cost_policy where id=1"
        ).fetchone()
        count, spent = db.execute(
            "select count(*),coalesce(sum(coalesce(total,estimate)),0) from requests"
        ).fetchone()
        if count >= calls or (limit and spent + estimate > limit):
            raise Halt("项目模型预算不足，已保存进度")
        if db.execute(
            "select 1 from requests where signature=? and status in ('pending','uncertain')",
            (key,),
        ).fetchone():
            raise Halt("相同请求已经在途或计费未知，请先核对账单")
        db.execute(
            "insert into requests(id,task,role,model,ts,signature,status,estimate) values(?,?,?,?,?,?,'pending',?)",
            (rid, task_scope.get(), role, model, time.time(), key, estimate),
        )
        db.execute("insert into request_windows values(?,?,?,?,?,?,?,?)",(rid,*window_counts(payload)))
        job, job_attempt, phase = job_scope.get()
        db.execute("insert into request_attempts values(?,?,?,?,?,?,?,?,null)",
                   (rid,invocation or rid,attempt+1,retry_reason,job,job_attempt,phase,images))
    return rid


def settle(db, rid, status, data=None):
    data = data or {}
    usage = data.get("usage") or {}
    if not isinstance(usage,dict):
        usage = {}
    finish = (data.get("choices") or [{}])[0].get("finish_reason")
    response = data.get("id")
    with db:
        db.execute("begin immediate")
        if not db.execute("select 1 from requests where id=? and status='pending'",(rid,)).fetchone():
            return False
        if status == "billing":
            db.execute("insert or ignore into spending_pause values('billing')")
        prior = response and db.execute(
            "select id from requests where response=?", (response,)).fetchone()
        if prior:
            db.execute("update request_attempts set duplicate_of=? where request_id=?",(prior[0],rid))
            status,response,usage = "duplicate",None,{}
        def tokens(name):
            n = usage.get(name)
            return n if type(n) is int and n>=0 else None
        total = (0 if status in ("duplicate","billing","rate_limit","rejected")
                 else tokens("total_tokens"))
        if total is not None and status=="received" and total < sum(
                tokens(k) or 0 for k in ("prompt_tokens","completion_tokens")):
            total = None
        count = db.execute(
            """update requests set status=?,response=?,prompt=?,completion=?,cached=?,total=?,
         finish=?,elapsed=?-ts where id=? and status='pending'""",
            (
                status,
                response,
                tokens("prompt_tokens"),
                tokens("completion_tokens"),
                tokens("prompt_cache_hit_tokens"),
                total,
                finish,
                time.time(),
                rid,
            ),
        ).rowcount
    return bool(count) and status == "received"


def report(db):
    return [
        dict(r)
        for r in db.execute("""select role,task,status,count(*) calls,sum(case when status!='duplicate' then prompt end) input_tokens,
        sum(case when status!='duplicate' then completion end) output_tokens,
        sum(case when status!='duplicate' then cached end) cache_hits,sum(total) tokens,sum(total is null) unknown,
        round(sum(elapsed),2) seconds from requests group by role,task,status order by role,task,status""")
    ]


def reconcile(db, events=None):
    """Compare an individual project's ledger with its separate usage events."""
    metadata = db.execute("select 1 from sqlite_master where name='request_attempts'").fetchone()
    detail = {}
    if metadata:
        cur = db.execute("select * from request_attempts")
        detail = {r[0]:dict(zip([d[0] for d in cur.description],r)) for r in cur}
    usage = {}
    if events is not None:
        for role,body in events.execute("select sender,body from events where kind='usage' and target='meter'"):
            record = json.loads(body)
            if isinstance(record,list) and len(record)==4 and isinstance(record[2],str):
                usage.setdefault(record[2],[]).append((role,record[1],record[3]))
    entries = []
    cur = db.execute("select id,role,task,status,response,total,finish,estimate from requests order by ts,id")
    for rid,role,task,status,response,total,finish,estimate in cur:
        meta = detail.get(rid,{})
        check = None
        if status=="received" and events is not None:
            found=usage.pop(response,[])
            check = ("matched" if found==[(role,total,finish)] else
                     "missing" if not found else "mismatch")
        entries.append(dict(id=rid,task=task,role=role,status=status,response=response,
                            event=check,tokens=total,reserved=estimate if total is None else None,
                            **{key:meta.get(key) for key in ("invocation","attempt","retry_reason",
                                                            "job","job_attempt","phase","images","duplicate_of")}))
    return dict(requests=entries,
                unassigned=[x["id"] for x in entries if not x["task"] or x["task"] == "unscoped"],
                unlinkedEvents=sorted(usage) if events is not None else None,
                unknown=sum(x["tokens"] is None for x in entries),
                unresolved=sum(x["event"] in ("missing","mismatch") for x in entries)+len(usage))


async def invoke(team, who, messages, tools, cap, config):
    endpoint, key, model = config
    if os.getenv("LK_OFFLINE") == "1":
        raise Halt("离线模式，未发送模型请求")
    db = team.ledger.db
    invocation, retry_reason = uuid.uuid4().hex, None
    for attempt in range(3):
        if team.billing_blocked:
            raise Halt("DeepSeek HTTP 402")
        if (team.path.parent / "cancel").exists():
            raise asyncio.CancelledError()
        body = dict(
            model=model,
            thinking={"type": "disabled"},
            messages=messages,
            max_tokens=cap,
            temperature=0.36,
            **({"tools": tools} if tools else {}),
        )
        rid = reserve(db, who, model, body, invocation=invocation, attempt=attempt, retry_reason=retry_reason)
        try:
            r = await team.client.post(
                endpoint, headers={"Authorization": "Bearer " + key}, json=body
            )
            if r.status_code == 402:
                team.billing_blocked = True
                settle(db, rid, "billing")
                team.notify("DeepSeek 返回 HTTP 402，已暂停。")
                raise Halt("DeepSeek HTTP 402")
            if r.status_code == 429:
                settle(db, rid, "rate_limit")
                if attempt == 2:
                    raise Halt("DeepSeek HTTP 429")
                retry_reason = "rate_limit"
                await asyncio.sleep(2**attempt)
                continue
            if r.status_code >= 400:
                settle(
                    db,
                    rid,
                    "rejected"
                    if 400 <= r.status_code < 500 and r.status_code != 408
                    else "uncertain",
                )
                raise Halt("模型服务 HTTP " + str(r.status_code))
            data = r.json()
            choice = data["choices"][0]
            if not data.get("id"):
                raise ValueError("missing response id")
            if settle(db, rid, "received", data):
                team.emit(
                    who,
                    "meter",
                    "usage",
                    [
                        data.get("model", model),
                        (data.get("usage") or {}).get("total_tokens"),
                        data["id"],
                        choice.get("finish_reason"),
                    ],
                )
            if choice.get("finish_reason") == "length":
                if attempt:
                    raise Halt("模型答复再次截断 " + who)
                retry_reason = "length"
                messages = [
                    dict(
                        messages[0],
                        content=messages[0]["content"]
                        + " 请精简回复，只交付必要结果。",
                    ),
                    *messages[1:],
                ]
                continue
            return {
                k: v
                for k, v in choice["message"].items()
                if k in ("content", "role", "tool_calls")
            }
        except Halt:
            raise
        except asyncio.CancelledError:
            settle(db, rid, "uncertain")
            raise
        except (
            httpx.TransportError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
        ) as exc:
            settle(db, rid, "uncertain")
            raise Halt("模型请求结果待对账 " + rid + " " + type(exc).__name__) from exc
