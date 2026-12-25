from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
import json
from tools import source_preview_dependencies as source


class SourcePreviewDependencies(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name).resolve()
        self.commit="9"*40
        self.root=self.home/"workbench"/"release-builds"/("source-"+self.commit[:12]+"-f1d9f841")
        self.root.mkdir(parents=True)
        for name in (".git",".runtime","node_modules"):
            (self.home/name).mkdir()
        for rel in ((".runtime","approved.py"),("node_modules","typescript","lib","pinned.js")):
            item=self.home.joinpath(*rel)
            item.parent.mkdir(parents=True,exist_ok=True)
            item.write_text("fixed existing dependency\n",encoding="utf8")
        self.marker=self.root/source.MARKER
        self.claims=dict(schema=source.SCHEMA,workspace=str(self.home),commit=self.commit,port=44330)
        self.write()
    def write(self,**changes):
        self.marker.write_text(json.dumps({**self.claims,**changes}),encoding="utf8")

    def test_only_existing_approved_runtime_is_shared(self):
        valid=source.profile(self.root)
        self.assertEqual((valid.workspace,valid.commit,valid.port),(self.home,self.commit,44330))
        self.assertEqual(source.runtime_path(self.root),self.home/".runtime")
        self.assertEqual(source.dependency_path(self.root,"node_modules","typescript","lib","pinned.js"),
                         self.home/"node_modules"/"typescript"/"lib"/"pinned.js")
        self.assertEqual(source.dependency_root(self.home),self.home)
        self.assertFalse((self.root/".runtime").exists())
        self.assertFalse((self.root/"node_modules").exists())
        self.assertNotEqual(self.root/"workbench",self.home/"workbench")

    def test_bad_port_or_stage_tree_does_not_fall_back(self):
        for invalid in (dict(port=44328),dict(port=44329),dict(workspace=str(self.root)),
                        dict(commit="8"*40),dict(key="extra"),dict(schema="other")):
            self.write(**invalid)
            with self.assertRaises(ValueError):source.profile(self.root)
        self.write()
        (self.root/".launchkit-acceptance.json").write_text("{}",encoding="utf8")
        with self.assertRaises(ValueError):source.profile(self.root)

    def test_private_paths_and_conflicting_dependency_copies_are_refused(self):
        for rel in ((".env",),("node_modules","..","x"),("tools","scripts","other.py"),("node_modules","C:archive"),(".runtime","nul.txt")):
            with self.assertRaises(ValueError):source.dependency_path(self.root,*rel,missing=True)
        (self.root/"node_modules").mkdir()
        with self.assertRaises(ValueError):source.runtime_path(self.root)

    def test_missing_marker_cannot_fall_back_in_source_preview_slot(self):
        self.marker.unlink()
        with self.assertRaises(ValueError):source.profile(self.root)
        self.assertIsNone(source.profile(self.home))

    def test_duplicate_json_marker_is_unsafe(self):
        self.marker.write_text(json.dumps(self.claims)[:-1]+',"port":44330}',encoding="utf8")
        with self.assertRaises(ValueError):source.profile(self.root)


if __name__=="__main__":main()
