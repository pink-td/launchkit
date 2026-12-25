"""The new web acceptance window may run only from its own plain workspace."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

from backend import api
from backend.launch_profile import MARKER,SCHEMA,port_for,profile


class AcceptanceProfileTest(unittest.TestCase):
    def test_only_exact_nested_profile_can_claim_the_new_port(self):
        scratch_parent=Path(__file__).resolve().parents[1]/"workbench"/"tmp"
        scratch_parent.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=scratch_parent,prefix="qa-profile-") as scratch:
            owner=Path(scratch).resolve()
            (owner/".git").mkdir()
            commit="12ab"*10
            root=owner/"workbench"/"release-builds"/("accept-"+commit[:12]+"-deafbeef")
            root.mkdir(parents=True)
            self.assertEqual(port_for(owner),44328)
            self.assertEqual(port_for(root),44328)
            meta={"schema":SCHEMA,"commit":commit,"workspace":str(owner),"port":44329}
            marker=root/MARKER
            marker.write_text(json.dumps(meta),encoding="utf-8")
            self.assertEqual(port_for(root),44329)
            self.assertEqual(profile(root).commit,commit)
            # The ordinary protected workbench cannot be turned into the
            # acceptance instance merely by dropping the marker there.
            (owner/MARKER).write_text(json.dumps(meta),encoding="utf-8")
            with self.assertRaises(ValueError):port_for(owner)
            for change in ({"port":44328},{"port":4328},{"commit":"f"*40},{"workspace":str(root)},{"extra":True}):
                marker.write_text(json.dumps(meta|change),encoding="utf-8")
                with self.assertRaises(ValueError):profile(root)

    def test_status_is_attached_only_to_an_attested_loaded_instance(self):
        from fastapi.testclient import TestClient
        marker=dict(instance="f"*24,launchBuildId="a"*24,productFingerprint="e"*64)
        with TestClient(api.app,base_url="http://127.0.0.1:44328") as cli:
            self.assertEqual(cli.get("/api/launch/build").status_code,503)
            with patch.object(api,"_loaded_build",marker),patch.object(api,"diag_task",{"busy":True}):
                self.assertEqual(cli.get("/api/launch/build").json(),marker|{"busy":True})
            self.assertEqual(cli.get("/api/launch/build").status_code,503)
            self.assertEqual(cli.get("/api/launch/build",headers={"Host":"example.invalid"}).status_code,403)
