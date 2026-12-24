from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import desktop_repository_runner as m


URL="https://github.com/test-owner/board"
DID="diag-"+"2"*18
REV="3"*40
FILM="4"*16
ARCHIVE="5"*64


def row(base_kind, **changes):
    kind=base_kind
    out={"kind":kind,"id":DID,"repo":"test-owner/board","revision":REV,
         "sourceBranch":"review/test","status":"failed","stage":"result","reason":"native_result_missing",
         "receipt":f"workbench/diagnoses/{DID}.json","archiveSha256":ARCHIVE,
         "filmPass":kind=="native-candidate","createdListeningService":False,"commercialApproved":False}
    folder={"native-candidate":f"reels/{FILM}","author-artifact-candidate":f"reels/{FILM}",
            "partial-native-stills":f"partial-native-preview/{DID}","documentary-candidate":f"editorial-fallback/{DID}",
            "licensed-documentation-still":f"editorial-material/{DID}"}.get(kind)
    if kind=="licensed-documentation-still":
        out.update(still=f"workbench/{folder}/poster.jpg",materialReceipt=f"workbench/{folder}/review.json")
    elif folder:
        out.update(video=f"workbench/{folder}/film.mp4",movieReceipt=f"workbench/{folder}/review.json")
    if kind=="native-candidate":out.update(status="candidate",stage="delivery",reason="native_candidate_passed_technical_checks")
    return {**out,**changes}


def progress(**changes):
    return json.dumps({"id":DID,"stage":"result","status":"failed","reason":"native_result_missing",**changes}).encode()+b"\n"


class Child:
    def __init__(self, stdout, stderr, code):
        self.stdout=BytesIO(stdout)
        self.stderr=BytesIO(stderr)
        self.code=code

    def poll(self):
        return self.code


class DesktopRepositoryRunnerTests(unittest.TestCase):
    def invoke(self, *, outcome=None, stdout=None, stderr=None, code=2, source_env=None):
        body=json.dumps(outcome).encode() if stdout is None else stdout
        events=[]
        child=Child(body,stderr if stderr is not None else progress(),code)
        with patch.object(m,"_plain_local",return_value=True), \
             patch.object(m,"process_temp",return_value=m.ROOT/"workbench"/"tmp"), \
             patch.object(m.subprocess,"Popen",return_value=child) as start, \
             patch.dict(m.os.environ, source_env or {}, clear=bool(source_env)):
            result=m.run(URL,"review/test",events.append)
        return result,events,start.call_args

    def test_canonical_input_reuses_branch_and_revision_grammar(self):
        self.assertEqual(m.validated_inputs(" "+URL+" "," review/test "),(URL,"review/test"))
        self.assertEqual(m.validated_inputs(f"{URL}/commit/{REV}",""),(f"{URL}/commit/{REV}",None))
        self.assertEqual(m.validated_inputs(URL+"/tree/review/test",None),(URL+"/tree/review/test",None))
        for url,b in (("test-owner/board",None),(URL+"?token=hidden",None),(URL+"#q",None),(URL+"\n",None),
                      ("https://x@github.com/test-owner/board",None),("https://github.com.evil/test-owner/board",None),
                      (URL+"/pull/2",None),(URL+"/commit/deadbeef",None),(URL+"/commit/"+REV,"review/test"),
                      (URL,"--token"),(URL,"review/test\n")):
            with self.subTest(url=url,b=b), self.assertRaises(m.RunnerRejected):
                m.validated_inputs(url,b)

    def test_non_native_exits_preserve_actual_distinct_kinds(self):
        for kind in ("documentary-candidate","partial-native-stills","licensed-documentation-still","author-artifact-candidate","no-film"):
            with self.subTest(kind=kind):
                result,events,_= self.invoke(outcome=row(kind))
                self.assertEqual(result["kind"],kind)
                self.assertFalse(result["filmPass"])
                self.assertIs(result["createdListeningService"],False)
                self.assertEqual(events[-1],{"stage":"result","reason":"native_result_missing","status":"failed","diagnosis":DID})
        result,_,_=self.invoke(outcome=row("native-candidate",singleActionVerified=True,capturedSteps=2),code=0)
        self.assertTrue(result["filmPass"])
        self.assertIs(result["singleActionVerified"],True)
        self.assertEqual(result["capturedSteps"],2)

    def test_safe_command_and_only_necessary_process_env(self):
        result,events,call = self.invoke(outcome=row("no-film"),source_env={"SystemRoot":r"C:\Windows",
            "WINDIR":r"C:\Windows","SYSTEMDRIVE":"C:","PATH":r"C:\private","GH_TOKEN":"ignoreme",
            "USERPROFILE":r"C:\ExampleProfile\fixture","APPDATA":r"C:\private","HTTP_PROXY":"ignoreme","FFMPEG":"ignoreme"})
        cmd=call.args[0]
        self.assertEqual(cmd,[m.sys.executable,"-ISB",str(m.ROOT/"tools"/"run_public_repository.py"),URL,"--branch","review/test"])
        self.assertIs(call.kwargs["shell"],False)
        self.assertEqual(call.kwargs["cwd"],m.ROOT)
        env=call.kwargs["env"]
        self.assertEqual(env["SYSTEMROOT"],r"C:\Windows")
        self.assertEqual(env["TEMP"],str(m.ROOT/"workbench"/"tmp"))
        self.assertTrue({"PATH","APPDATA","USERPROFILE","GH_TOKEN","HTTP_PROXY","FFMPEG"}.isdisjoint(env))

    def test_bad_output_command_exception_and_interruption(self):
        mutations=(
            {"video":"workbench/editorial-fallback/diag-"+"9"*18+"/film.mp4"},
            {"createdListeningService":True},{"status":"working"},
            {"repo":"else/other"},{"kind":"made-up-success"},
        )
        for data in mutations:
            with self.subTest(data=data),self.assertRaisesRegex(m.RunnerRejected,"local_repository_result_unverified"):
                self.invoke(outcome=row("documentary-candidate",**data))
        with self.assertRaisesRegex(m.RunnerRejected,"local_repository_result_unverified"):
            self.invoke(outcome=row("no-film"),code=0)
        with self.assertRaisesRegex(m.RunnerRejected,"local_diagnosis_interrupted"):
            self.invoke(stdout=b"",stderr=b'{"status":"interrupted"}\n',code=130)
        with self.assertRaisesRegex(m.RunnerRejected,"local_workbench_is_busy"):
            self.invoke(stdout=b"",stderr=b'{"status":"not-started","reason":"local_workbench_is_busy"}\n')
        with patch.object(m,"_plain_local",return_value=True), \
             patch.object(m,"process_temp",return_value=m.ROOT/"workbench"/"tmp"), \
             patch.object(m.subprocess,"Popen",side_effect=OSError(r"unsafe sensitive C:\ExampleProfile\fixture")):
            with self.assertRaisesRegex(m.RunnerRejected,"local_repository_process_not_started"):
                m.run(URL,"",lambda _:None)

    def test_stderr_malformed_oversize_and_alternate_identity_are_not_exposed(self):
        err=(b'x'*6000+b'\n{"status":"untrusted","id":"sensitive","stage":"<html>"}\n'+
             progress(reason="ghp_1234567890")+progress(stage="action"))
        result, events,_ = self.invoke(outcome=row("no-film"),stderr=err)
        self.assertEqual(len(events),2)
        self.assertIsNone(events[0]["reason"])
        with self.assertRaisesRegex(m.RunnerRejected,"local_repository_progress_identity_mismatch"):
            self.invoke(outcome=row("no-film"),stderr=progress()+progress(id="diag-"+"9"*18))
        with self.assertRaisesRegex(m.RunnerRejected,"local_repository_result_unverified"):
            self.invoke(stdout=b"x"*(m._MAX_STDOUT+10))

    def test_source_only_remains_distinct_and_no_sensitive_extras(self):
        d=row("no-film",stage="download",reason="archive_exceeds_12_mib_budget",archiveSha256=None)
        brief={"schema":"studio/source-recovery-brief/v1","diagnosis":DID,"repo":d["repo"],"revision":REV,
               "sourceUrl":URL+"/tree/"+REV,"sourceBranch":"review/test","archiveCoverage":"pinned-source-only",
               "archiveSha256":None,"stage":d["stage"],"reason":d["reason"],"sources":[],"previewOpened":False,
               "nativeResultVerified":False,"filmPass":False,"releaseApproved":False,"unsafe":"do not include"}
        d["automaticRecovery"]={"schema":"studio/automatic-recovery/v1","sourceBrief":brief,
                                "editorial":{"status":"no-material","reason":"no_licensed_project_images","unsafe":"private"}}
        result,_,_=self.invoke(outcome=d)
        self.assertEqual(result["kind"],"no-film")
        self.assertEqual(result["automaticRecovery"]["sourceBrief"]["archiveCoverage"],"pinned-source-only")
        self.assertNotIn("unsafe",json.dumps(result))
        brief["sourceUrl"]="https://bad.example/"
        result,_,_=self.invoke(outcome=d)
        self.assertNotIn("sourceBrief",result["automaticRecovery"])

    def test_output_path_only_known_relative_existing_files_and_no_hardlink(self):
        with TemporaryDirectory(dir=Path(__file__).parent, prefix=".desktop-bridge-test-") as td:
            root=Path(td)
            with patch.object(m,"ROOT",root):
                filename=f"workbench/reels/{FILM}/film.mp4"
                dst=root.joinpath(*filename.split("/"))
                dst.parent.mkdir(parents=True)
                dst.write_bytes(b"synthetic marker, not a video")
                self.assertEqual(m.output_path(filename,"video"),dst)
                self.assertIsNone(m.output_path(filename,"native-candidate"))
                self.assertIsNone(m.output_path(str(dst),"video"))
                self.assertIsNone(m.output_path(filename.replace("reels","reels/../reels"),"video"))
                self.assertIsNone(m.output_path(filename+"?x","video"))
                self.assertIsNone(m.output_path(filename,"receipt"))
                self.assertIsNone(m.output_path(f"workbench/diagnoses/{DID}.json","receipt"))
                os.link(dst,dst.with_name("copy.mp4"))
                self.assertIsNone(m.output_path(filename,"video"))


if __name__=="__main__":
    unittest.main()
