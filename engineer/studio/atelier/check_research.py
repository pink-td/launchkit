"""Read-only handoff audit. Pass a production job folder and a pinned public source folder."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from baseline import checked
from hub import digest
from source import load
from working_set import readable


def verify(index, meta, archive):
    if index.get("repository")!=digest(["repository",meta,{}]) or not index.get("claims"):
        raise ValueError("wrong repository revision or empty index")
    files=readable(archive.infolist())
    results=[]
    for item in index["claims"]:
        if item.get("status") not in ("source_only","contested") or not item.get("pending"):
            raise ValueError("invalid verification status")
        steps=set()
        for row in item["evidence"]:
            name=row["path"]
            entry=files[name]
            if entry.file_size>12_000_000 or row["version"]!=[entry.CRC,entry.file_size]:
                raise ValueError("source changed "+name)
            text=archive.read(entry).decode("utf8","replace")
            pos=row["offset"]
            if (type(pos) is not int or pos<0 or not row["quote"].strip()
                    or not text.startswith(row["quote"],pos)
                    or 1+sum(1 for _ in re.finditer(r"\r\n?|\n",text[:pos]))!=row["line"]):
                raise ValueError("invalid citation "+name)
            steps.add(row["kind"])
            results.append([item["status"],row["kind"],name,row["line"]])
        if not {"input","process","result"}<=steps or ("against" in steps)!=(item["status"]=="contested"):
            raise ValueError("incomplete evidence chain")
    return results


def audit(job, source):
    with closing(sqlite3.connect((job/"ledger.db").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        row=db.execute("""select content from heads join versions using(hash)
            where heads.scope='understanding' and heads.state='current'""").fetchone()
        if not row:
            raise ValueError("no current research report")
        index=json.loads(row[0])["sourceIndex"]
    meta=load(source/"info.json")
    meta={k:meta[k] for k in ("repo","ref","hash","bytes")}
    with ZipFile(checked(source,meta["repo"],meta["ref"])) as archive:
        return verify(index,meta,archive)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job",type=Path)
    parser.add_argument("source",type=Path)
    args=parser.parse_args()
    print(json.dumps(audit(args.job,args.source),ensure_ascii=False))
