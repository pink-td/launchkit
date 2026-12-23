import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which("node")


def frame(obj):
    wire=json.dumps(obj).encode()
    return struct.pack(">I",len(wire))+wire


def responses(data):
    out=[]
    while data:
        size,=struct.unpack(">I",data[:4])
        out.append((data[4],data[5:4+size]))
        data=data[4+size:]
    return out


@unittest.skipUnless(NODE and (ROOT/"node_modules/typescript/lib/typescript.js").is_file(),"pinned parser unavailable")
class FramedWorkerTests(unittest.TestCase):
    def invoke(self,payload,arg="--framed-worker"):
        env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","SYSTEMDRIVE")}
        env.update({k:str(ROOT/"workbench/tmp") for k in ("TEMP","TMP","TMPDIR")})
        cmd=[NODE,str(ROOT/"tools/react_export_slice.cjs")]+([arg] if arg else [])
        return subprocess.run(cmd,input=payload,capture_output=True,cwd=ROOT,env=env,timeout=10)

    def test_modes_semantic_refusal_and_clean_eof(self):
        good={"mode":"links","source":"import './a.js'; export function ok(){}"}
        refused={"mode":"links","source":"fetch('/'); export function bad(){}"}
        star={"mode":"star-index","source":"export * from './b.mjs';"}
        result=self.invoke(frame(good)+frame(refused)+frame(star)+frame(good))
        self.assertEqual(result.returncode,0,result.stderr)
        got=responses(result.stdout)
        self.assertEqual([int(k) for k,_ in got],[0,1,0,0])
        self.assertEqual(json.loads(got[0][1]),json.loads(self.invoke(json.dumps(good).encode(),None).stdout))
        self.assertEqual(got[1][1],b"host_or_remote_runtime_dependency")
        self.assertEqual(json.loads(got[2][1]),["./b.mjs"])
        self.assertEqual(got[0],got[3])

    def test_protocol_failures_do_not_return_a_partial_response(self):
        for data in (b"\x00",struct.pack(">I",5)+b"{}",struct.pack(">I",0), frame({"mode":"bad","source":"export {};"})):
            with self.subTest(data=data):
                result=self.invoke(data)
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(result.stdout,b"")
