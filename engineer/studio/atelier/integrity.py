"""Project-local delivery identity. Approval belongs to one edit and its source media."""
from pathlib import Path
from contextlib import closing
import sqlite3, json, shutil, tempfile
from source import sha
from hub import digest


def archive_print(root, movie, expected):
    """Preserve the exact review print before replacing the project playback copy."""
    if sha(movie) != expected:
        raise ValueError("review print changed")
    folder = root / "prints"
    folder.mkdir(exist_ok=True)
    target = folder / (expected + ".mp4")
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            tmp = Path(f.name)
        try:
            shutil.copyfile(movie, tmp)
            if sha(tmp) != expected:
                raise ValueError("review print changed during copy")
            try:
                target.hardlink_to(tmp)
            except FileExistsError:
                pass
        finally:
            tmp.unlink(missing_ok=True)
    if sha(target) != expected:
        raise ValueError("archived print mismatch")
    return target


def approved_media(folder, audit):
    # Legacy unversioned projects are clearly identified by their caller.
    root=Path(folder).resolve()
    ledger=root/"ledger.db"
    if audit.get("diagnostic") or not audit.get("verified") or not ledger.is_file():
        return False
    try:
        with closing(sqlite3.connect(ledger.as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("begin")
            current = dict(db.execute("select scope,hash from heads where state='current'"))
            rows={scope:(key,json.loads(content)) for scope,key,content in db.execute(
                "select h.scope,h.hash,v.content from heads h join versions v on v.hash=h.hash "
                "where h.state='current' and h.scope=v.scope and h.scope in "
                "('candidate','cut','assembly','soundLock','mixA','mixB','take','plates','reviewFile')")}
        if rows["candidate"][0]!=audit["version"] or rows["reviewFile"][1]!=audit:return False
        a=rows["candidate"][1]
        if audit["approval"]!=a:return False
        if "timeline" in a:
            clock = a["timeline"]
            # Revalidate the approved inputs even if a dependency edge was lost.
            if any(current.get(key,"") != version for key,version in clock.get("heads",{}).items()):
                return False
            verified = audit.get("verifiedClock", {})
            if (verified.get("version") != clock["version"]
                    or verified.get("frames") != clock["frames"]
                    or audit["media"]["frames"] != clock["frames"]):
                return False
        for ref,scope in (("score","soundLock"),("cut","cut"),("assembly","assembly")):
            if a[ref]!=rows[scope][0]:return False
        if rows["soundLock"][1]["choose"] not in ("A","B"):return False
        chosen = rows["mix"+rows["soundLock"][1]["choose"]][1]
        if "rights" in chosen or "audioRights" in audit:
            from score import verified_mix
            if (chosen.get("rights") != audit.get("audioRights")
                    or not all(verified_mix(root, k, rows["mix"+k][1]) for k in "AB")):
                return False
        expected={"spot.mp4":audit["sha"]}
        assembly=rows["assembly"][1]
        if "program" in assembly or "codeHash" in assembly:
            script=(root/assembly["program"]).resolve()
            if not script.is_relative_to(root) or digest(script.read_text("utf8"))!=assembly["codeHash"]:
                return False
        for k in "AB":
            expected["master"+k+".wav"]=rows["mix"+k][1]["hash"]
        if audit.get("recorded"):
            take=rows["take"][1]
            name=take["folder"]
            if Path(name).name!=name or name in (".",".."):return False
            if audit["mainCapture"]!=name+"/operation.mp4":return False
            expected.update({name+"/video.bin":take["raw"],name+"/time.json":take["events"],
                             name+"/operation.mp4":take["measure"]["digest"]})
            if take.get("mode")=="stateful":
                bundle=audit.get("evidenceBundle",{})
                if (bundle.get("media")!=audit["sha"] or bundle.get("raw")!=take["raw"]
                        or bundle.get("evidence")!=take["viewHash"]):
                    return False
                expected.update({name+"/evidence.json":take["viewHash"],
                                 name+"/recipe.json":take["recipeHash"]})
                if take.get("detail"):
                    expected[name+"/detail.png"]=take["detail"]["sha"]
            for layer in rows.get("plates",(None,{}))[1].get("objects",[]):
                if Path(layer["id"]).name!=layer["id"] or layer["id"] in ("",".."):
                    return False
                base=name+"/layers/"+layer["id"]+"/"
                for stem,key in (("object","subject"),("plate","plate"),("before","source")):
                    expected[base+stem+".png"]=layer[key]
                if "reconstruction" in layer:
                    for file in ("restored.png", "comparison.png", "difference.png",
                                 "errors.json", "subject.png"):
                        expected[base+file]=layer["reconstruction"][file]
                    for region in ("edge", "target", "background"):
                        expected[base+region+"-error.png"]=layer["regions"][region]["sha"]
        return all((root/n).resolve().is_relative_to(root) and (root/n).is_file()
                   and sha(root/n)==v for n,v in expected.items())
    except (sqlite3.Error,KeyError,TypeError,ValueError,OSError,AttributeError):
        return False


def prior_prints(folder):
    """Only previous verified files recorded in this project's ledger can be replayed."""
    root=Path(folder).resolve()
    dbfile=root/"ledger.db"
    if not dbfile.is_file() or not (root/"prints").is_dir():
        return []
    with closing(sqlite3.connect(dbfile.as_uri()+"?mode=ro",uri=True)) as db:
        rows=db.execute("select v.content,h.hash from versions v left join heads h "
                        "on h.scope=v.scope and h.hash=v.hash and h.state='current' "
                        "where v.scope='reviewFile' order by v.ts desc").fetchall()
    found={}
    for data,current in rows:
        record=json.loads(data)
        if current and approved_media(root,record):
            continue
        key=record.get("sha","")
        if key in found or len(key)!=64 or any(c not in "0123456789abcdef" for c in key):
            continue
        movie=root/"prints"/(key+".mp4")
        if record.get("verified") and not record.get("diagnostic") and movie.resolve().is_relative_to(root) and movie.is_file() and sha(movie)==key:
            found[key]=dict(version=record["version"],sha=key,disclosure="历史审片稿 · 已失效，不能用于发布")
    return list(found.values())
