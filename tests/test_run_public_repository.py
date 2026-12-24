import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import URLError
from tools import run_public_repository as C


class RunnerTest(unittest.TestCase):
    @unittest.skipUnless(os.name=="nt","actual Windows process lock")
    def test_fresh_process_can_resume_after_abrupt_cli_exit_without_deleting_a_marker(self):
        from tools.process_temp import process_temp
        with tempfile.TemporaryDirectory(prefix="public-lease-fixture-",dir=process_temp()) as d:
            root=Path(d); ready=root/"ready"
            script=(
                "from pathlib import Path\nimport os, sys\n"
                "from tools import run_public_repository as C\n"
                "p=Path(sys.argv[1]);\n"
                "with C._lock(p):\n"
                " (p/'ready').write_text('locked',encoding='ascii')\n"
                " sys.stdin.buffer.read(1)\n"
                " os._exit(83)\n"
            )
            call=subprocess.Popen([sys.executable,"-B","-c",script,d],cwd=C.ROOT,
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                expires=time.monotonic()+10
                while not ready.is_file() and call.poll() is None and time.monotonic()<expires:
                    time.sleep(.05)
                self.assertTrue(ready.is_file(),call.poll())
                marker=root/".launchkit-run-public.lease"
                self.assertTrue(marker.is_file())
                with self.assertRaisesRegex(C.CLIError,"another_command_owns"):
                    with C._lock(root):self.fail("two commands acquired the lease")
                old_pid=call.pid
                call.stdin.write(b"x");call.stdin.flush()
                self.assertEqual(call.wait(timeout=8),83)
                initial=marker.stat().st_ino
                with C._lock(root):
                    self.assertEqual(marker.read_bytes() if marker.stat().st_size else b"",b"")
                self.assertEqual(marker.stat().st_ino,initial)
                legacy=root/".launchkit-run-public.lock"
                text=(str(old_pid)+" "+"a"*24).encode("ascii")
                legacy.write_bytes(text)
                with C._lock(root):pass
                self.assertEqual(legacy.read_bytes(),text)
                legacy.write_text(f"{os.getpid()} "+"b"*24,encoding="ascii")
                with self.assertRaisesRegex(C.CLIError,"older_local_diagnosis"):
                    with C._lock(root):self.fail("active legacy command was ignored")
            finally:
                if call.poll() is None:call.terminate()
                call.wait(timeout=8)
                for pipe in (call.stdin,call.stdout,call.stderr):
                    pipe.close()

    @unittest.skipUnless(os.name=="nt","actual Windows process lock")
    def test_an_unexpected_nonempty_lease_marker_is_not_overwritten(self):
        from tools.process_temp import process_temp
        with tempfile.TemporaryDirectory(prefix="public-invalid-lease-fixture-",dir=process_temp()) as d:
            root=Path(d); marker=root/".launchkit-run-public.lease"
            marker.write_bytes(b"fixture")
            with self.assertRaisesRegex(C.CLIError,"lease_identity"):
                with C._lock(root):self.fail("wrong lease marker was admitted")
            self.assertEqual(marker.read_bytes(),b"fixture")
    def test_busy_and_foreign_ports_are_never_ignored(self):
        values=[{"instance":"copy"},{"task":{"busy":True}},{"task":{"busy":False}}]
        with patch.object(C,"_get",side_effect=values):
            with self.assertRaisesRegex(C.CLIError,"busy"):C.assert_workbench_idle("copy")
        with patch.object(C,"_get",return_value={"instance":"elsewhere"}):
            with self.assertRaisesRegex(C.CLIError,"not_verified"):C.assert_workbench_idle("copy")
        with patch.object(C,"_get",side_effect=URLError(ConnectionRefusedError())):
            self.assertIsNone(C.assert_workbench_idle("copy"))

    def test_receipt_never_confuses_fallback_with_a_native_film(self):
        did="diag-"+"a"*18
        result=C.outcome({"id":did,"status":"failed","stage":"build","filmPass":False,
                          "automaticRecovery":{"editorial":{"status":"candidate","diagnosis":did}}})
        self.assertEqual(result["kind"],"documentary-candidate")
        self.assertFalse(result["commercialApproved"])
        self.assertEqual(result["status"],"failed")
        self.assertFalse(result["createdListeningService"])
        bad=C.outcome({"id":did,"status":"candidate","filmPass":True,"nativeCandidate":"../../elsewhere"})
        self.assertEqual(bad["kind"],"no-film")

    def test_cli_reports_only_the_same_task_licensed_still_without_video(self):
        did="diag-"+"b"*18
        base={"id":did,"status":"failed","stage":"build","filmPass":False}
        still={"status":"material","diagnosis":did,"posterSha256":"c"*64,
               "nativeResultVerified":False,"publicationReviewRequired":True}
        report=lambda p:C.outcome({**base,"automaticRecovery":{"editorial":p}})
        result=report(still)
        self.assertEqual(result["kind"],"licensed-documentation-still")
        self.assertEqual(result["still"],f"workbench/editorial-material/{did}/poster.jpg")
        self.assertNotIn("video",result)
        self.assertEqual(result["status"],"failed")
        for fields in ({"diagnosis":"diag-"+"0"*18},{"posterSha256":"../elsewhere"},{"nativeResultVerified":True}):
            self.assertEqual(report({**still,**fields})["kind"],"no-film")
