"""Extractive citations over immutable, scoped tool exchanges."""
import json
from team import clean, J


def initialise(ws):
    ws.db.execute("""create table if not exists context_notes(
        scope text, claim text, side text, ref text, quote text, position integer,
        primary key(scope,claim,side,ref,position,quote))""")


def version(ws, op, args):
    if op in ("read","read_lines") and isinstance(args.get("name"), str):
        return {"file":list(ws.revision(args["name"]))}
    if op == "browser" and getattr(ws.t,"ledger",None):
        return {"take":ws.t.ledger.head("take")}
    return {}


def exchange(ws, op, args, result, call_id=None):
    # Keep the request and response together even when retries or stopping rules fire.
    args = args if isinstance(args,dict) else {}
    header = dict(tool=op, request=args, version=version(ws,op,args), call=call_id)
    return ws.remember(op,clean(J(header))+"\n"+clean(result))


def split(body):
    header, _, result = body.partition("\n")
    try:
        h = json.loads(header)
        if isinstance(h,dict) and "tool" in h and "version" in h and "request" in h:
            return h,result
    except ValueError:
        pass
    return None,body


def current(ws, header):
    return not header or header["version"] == version(ws,header["tool"],header["request"])


def cite(ws, claim, ref, side, quote):
    if not ws.scope or side not in ("for","against"):
        raise ValueError("citation needs task scope and for/against")
    if not all(isinstance(v,str) and v.strip() and len(v)<=240 for v in (claim,quote,ref)):
        raise ValueError("引用和主张各 1–240 字")
    header,body = split(ws.fetch(ref))
    if not header or header["tool"] not in ("read","read_lines","browser"):
        raise ValueError("只可引用原始 read、read_lines 或 browser 结果")
    if not current(ws,header):
        raise ValueError("stale source; inspect the new version")
    if header["tool"] in ("read","read_lines"):
        file = json.loads(body)
        if file.get("path") != header["request"].get("name") or not file.get("text"):
            raise ValueError("missing original source")
        body = file["text"]
    quote, claim = clean(quote), clean(claim.strip())
    pos = body.find(quote)
    if pos < 0:
        raise ValueError("quote not present in original result")
    with ws.db:
        ws.db.execute("insert or ignore into context_notes values(?,?,?,?,?,?)",
                      (ws.scope,claim,side,ref,quote,pos))
    return J(dict(ref=ref, side=side, position=pos))


def decisions(ws):
    if not ws.scope:
        return {}
    claims, stale, fresh = {}, {}, set()
    for claim,side,ref,quote,pos in ws.db.execute(
            "select claim,side,ref,quote,position from context_notes where scope=? order by rowid",
            (ws.scope,)):
        header,_ = split(ws.fetch(ref))
        if not header:
            raise ValueError("citation source unavailable")
        data = claims.setdefault(claim,dict(evidence=[],outdated=[]))
        source = (claim, header["tool"], header["request"].get("name") if header["tool"] in ("read","read_lines") else None)
        if current(ws,header):
            fresh.add(source)
            data["evidence"].append(dict(ref=ref,side=side,quote=quote,position=pos,
                                         version=header["version"],
                                         units="position=原文片段内字符偏移(从0开始)，file=[路径,CRC32,字节数]，无行号"))
        else:
            stale[ref,claim] = source
    for (ref,claim), source in stale.items():
        if source not in fresh:
            claims[claim]["outdated"].append(ref)
    for data in claims.values():
        if any(row["side"]=="against" for row in data["evidence"]):
            data["status"]="contested"
        elif data["outdated"]:
            data["status"]="recheck"
        else:
            data["status"]="supported"
    return claims


def pointer(header):
    """Reference both sides of an exchange when the request alone would crowd out the reply."""
    return J(dict(tool=str(header["tool"])[:32], pair="expand(ref,0)"))
