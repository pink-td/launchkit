"""Opt-in real Edge check: a same-archive app link gets one independent launch."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import unittest
from zipfile import ZipFile

from backend import evidence_reel as E
from tools import offline_trial as Gate
from tools.job_storage import archive_dir, job_dir
from tools.preview_contract import selected
from tests.test_author_release_e2e import HTML, JS

DOC=(
    '<!doctype html><html lang=en><title>Grid suite</title><meta charset=utf-8>'
    '<style>body{font:22px Segoe UI;margin:90px}a{display:inline-block;padding:12px;color:#153b61;margin-right:18px}</style>'
    '<main><h1>Grid Suite</h1><p>The workspace below processes a table entirely on the device.</p>'
)
TARGET="workspace/editor.html"
ALLOW='<a href="workspace/editor.html">Launch the editor</a>'
DECOY=('<!doctype html><title>Welcome to Grid Suite</title>'
       '<main><h1>About the project</h1><p>Release information appears here.</p></main>')

@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_ENTRY_HANDOFF_E2E")=="1",
                     "opt in on Windows with the copy-local isolated Edge runner")
class EntryHandoffE2E(unittest.TestCase):
    def _run(self,mode):
        root=Path.cwd().resolve()
        token=secrets.token_hex(5)
        repo="example-lab/entry-handoff-"+token
        rev=token*4
        did="diag-"+secrets.token_hex(9)
        prefix=repo.split("/")[1]+"-"+rev+"/"
        path=archive_dir(new=True)/("entry-handoff-fixture-"+token+".zip")
        links=ALLOW+'<a href="workspace/paint.html">Try the app</a>' if mode=="ambiguous" else ALLOW
        doc=DOC.replace('<title>','<base href="https://outside.invalid/"><title>',1) if mode=="base" else DOC
        with path.open("xb") as file, ZipFile(file,"w") as z:
            entries={"index.html":doc+links+"</main>","a.html":DECOY,"b.html":DECOY,
                     TARGET:HTML,"workspace/app.js":JS,
                     "README.md":"# Grid Suite\nOpen, inspect and sort local parseable tables offline.\n"}
            if mode!="positive":
                entries["workspace/paint.html"]=DECOY
            for name,content in entries.items():
                z.writestr(prefix+name,content.encode("utf8"))
        hash_=E.sha(path)
        with path.open("rb") as file:
            snapshot=Gate.Snapshot(file,repo,rev)
            try:
                self.assertEqual(snapshot.entries(),["index.html","a.html","b.html"])
                self.assertEqual(snapshot.entry_record(TARGET)["allow"],"automatic")
            finally:
                snapshot.z.close()
        r=subprocess.run([sys.executable,"-ISB",str(root/"tools"/"offline_trial.py"),
                  "--archive",str(path),"--repo",repo,"--revision",rev,"--archive-sha256",hash_,"--run-id",did],
                  cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                  timeout=125,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        row=json.loads((job_dir(did)/"trial.json").read_bytes())
        self.assertEqual((row["archiveSha256"],row["revision"],row["runId"]),(hash_,rev,did))
        self.assertFalse(row["filmPass"])
        self.assertDoesNotContainAccess(row)
        return r.returncode,row

    def assertDoesNotContainAccess(self,row):
        browser=row.get("browser",{})
        self.assertTrue(browser.get("offlineRouting"))
        self.assertTrue(browser.get("sandboxRequested"))
        self.assertNotIn("externalUrl",row)

    def test_passive_same_archive_link_unlocks_independently_verified_workspace(self):
        code,proof=self._run("positive")
        self.assertEqual(code,0,proof["reason"])
        self.assertEqual(proof["chosenEvidence"]["entry"],TARGET)
        self.assertEqual(proof["entryHandoff"],{"from":"index.html","to":TARGET,"intent":"launch-product",
                           "status":"opened_verified_document"})
        self.assertEqual(proof["runs"][1]["entryHandoffFrom"],"index.html")
        self.assertTrue(selected(proof,proof["archiveSha256"],need_action=True))
        e=proof["evidence"][0]
        self.assertEqual(e["surface"]["kind"],"list")
        self.assertEqual(e["demoInputs"][0]["filename"],"studio-example.csv")
        self.assertEqual(e["demoInputs"][0]["source"],"studio-generated-synthetic-input")
        self.assertEqual(e["previewReplay"]["entry"],TARGET)
        self.assertTrue(e["previewReplay"]["allFinalDocumentsChecked"])
        self.assertEqual(proof["runs"][0]["eligiblePlans"],0)

    def test_two_real_links_are_ambiguous_and_no_archive_target_is_executed(self):
        code,proof=self._run("ambiguous")
        self.assertNotEqual(code,0)
        self.assertNotIn("entryHandoff",proof)
        self.assertNotIn("chosenEvidence",proof)
        self.assertEqual([r["entry"] for r in proof["runs"]],["index.html","a.html","b.html"])

    def test_base_override_does_not_pass_as_a_same_archive_href(self):
        code,proof=self._run("base")
        self.assertNotEqual(code,0)
        self.assertNotIn("entryHandoff",proof)
        self.assertNotIn("chosenEvidence",proof)
        self.assertNotIn(TARGET,[r["entry"] for r in proof["runs"]])

if __name__=="__main__":
    unittest.main()
