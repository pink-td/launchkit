import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import URLError
from tools import run_public_repository as C


class RunnerTest(unittest.TestCase):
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
