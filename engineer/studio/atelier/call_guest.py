"""Execute only inside the disposable, offline guest. The caller supplies data, never a harness."""
import hashlib
import json
from pathlib import Path
import os
import pwd
import resource
import subprocess
import tempfile


MODULE = """
import {pathToFileURL} from 'node:url';
import {readFileSync} from 'node:fs';
const mod=await import(pathToFileURL(process.argv[1]));
const key=process.argv[2];
const fn=Object.hasOwn(mod,key)?mod[key]:undefined;
if(typeof fn!=='function')throw Error('export unavailable');
const args=JSON.parse(readFileSync(0,'utf8'));
const out=await fn(...args);
process.stdout.write(JSON.stringify(out));
"""


def limit():
    resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    resource.setrlimit(resource.RLIMIT_CPU,(4,5))
    if os.getuid()==0:
        user=pwd.getpwnam("pilot")
        os.setgroups([])
        os.setgid(user.pw_gid)
        os.setuid(user.pw_uid)


def observe(path):
    if not path:
        return None
    f=Path(path)
    if f.is_symlink() or not f.resolve().is_relative_to(Path("/work")):
        raise ValueError("invalid output location")
    if not f.exists():
        return dict(exists=False)
    if not f.is_file() or f.stat().st_size>1048576:
        raise ValueError("invalid output file")
    data=f.read_bytes()
    return dict(exists=True,size=len(data),sha256=hashlib.sha256(data).hexdigest())


def run(spec):
    file=Path(spec["entry"]).resolve()
    if not file.is_relative_to(Path("/work")) or not file.is_file():
        raise ValueError("invalid input")
    runtime=spec["runtime"]
    exe="python3" if runtime=="python" else "node"
    version=subprocess.check_output([exe,"--version"],timeout=2).decode().strip()
    if runtime=="module":
        args=[exe,"--input-type=module","-e",MODULE,str(file),spec["export"]]
        data=json.dumps(spec["args"]).encode()
    else:
        args=[exe,str(file),*spec["args"]]
        data=spec.get("stdin","").encode()
    output=spec.get("output")
    evidence=dict(version=version,before=observe(output),
                  entryHash=hashlib.sha256(file.read_bytes()).hexdigest())
    with tempfile.TemporaryFile() as stdout,tempfile.TemporaryFile() as stderr:
        child=subprocess.run(args,input=data,stdout=stdout,stderr=stderr,
                             timeout=6,preexec_fn=limit)
        evidence["status"]=child.returncode
        for key,stream in (("stdout",stdout),("stderr",stderr)):
            stream.seek(0)
            text=stream.read(8193)
            if len(text)>8192:
                raise ValueError("output too long")
            evidence[key]=text.decode("utf8",errors="replace")
    return dict(evidence,after=observe(output))


if __name__=="__main__":
    result=run(json.loads(Path("/tmp/case.json").read_text()))
    Path("/tmp/observation.json").write_text(json.dumps(result,ensure_ascii=False))
