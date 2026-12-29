import unittest
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from scope_plan import ROUTES, validate
from writers import Crew


class Scope(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.inventory = dict(frontends=[dict(module="console")])
        self.choice = dict(scale="flow", order=["B"],runtime=ROUTES["B"],module="console",
                           reason="requires reload",alternative="a widget cannot demonstrate a reload")

    def test_no_scope_or_runtime_inflation(self):
        validate(self.choice,self.inventory)
        with self.assertRaises(ValueError):
            validate(self.choice,dict(frontends=[]))
        for bad in (dict(order=["A"]),dict(runtime=ROUTES["A"]),dict(module="other"),
                    dict(order=["B","C"]),dict(alternative=""),dict(scale="application")):
            with self.assertRaises(ValueError):
                validate(dict(self.choice,**bad),self.inventory)
        validate(dict(self.choice,order=["D"],scale="application",runtime=ROUTES["D"]),
                 self.inventory)

    async def test_author_cannot_approve_own_scope(self):
        mixed = dict(self.choice,askRole="builder",question="Accept simulation?")
        t=SimpleNamespace(llm=AsyncMock(side_effect=[dict(content=json.dumps(mixed)),
                    dict(content=json.dumps(self.choice))]),emit=Mock(),
                    consult=AsyncMock(return_value="Only for the frontend"))
        answer = await Crew.decide(t,"builder","verify","reason scale",
                                   valid=lambda v:validate(v,self.inventory))
        self.assertEqual(answer,self.choice)
        self.assertEqual(t.consult.await_args.args[:2],("builder","director"))
        self.assertEqual(t.llm.await_count,2)


class ModuleDiscovery(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name)
        root=patch("build.DATA",self.data)
        root.start()
        self.addCleanup(root.stop)
        resolve=patch("build.pinned",side_effect=self.archive)
        self.resolve=resolve.start()
        self.addCleanup(resolve.stop)

    def archive(self,repo):
        return self.data/"sources"/repo/"HEAD"/"source.zip"

    def fixture(self,repo,entries):
        from zipfile import ZipFile
        from build import sha
        path=self.archive(repo)
        path.parent.mkdir(parents=True,exist_ok=True)
        with ZipFile(path,"w") as z:
            for name,content in entries:
                z.writestr("snapshot/"+name,content)
        (path.parent/"info.json").write_text(json.dumps(dict(repo=repo,hash=sha(path))))
        return path

    def test_rename_and_reorder_do_not_select_a_module(self):
        from build import clients, frontend_options
        for case,(repo,folder) in enumerate((("a/orchid","admin"),
                ("team/plain","apps/area/a/b/c/deep folder"),("a/z","包/应用"))):
            manifest = json.dumps(dict(scripts={"build:prod":"compile"}))
            entries=[(folder+"/package.json",manifest),("aux/package.json",manifest),
                     ("node_modules/unused/package.json",manifest),("bad/package.json","[]")]
            z=self.fixture(repo,entries[::-1] if case%2 else entries)
            self.assertEqual({r["module"] for r in frontend_options(repo,z)}, {folder,"aux"})
            self.assertEqual(clients(repo,folder)[:3],("build:prod",folder,repo))
            with self.assertRaises(ValueError):
                clients(repo)

    def test_same_owner_companions_require_an_exact_choice(self):
        from build import clients, frontend_options, module_id
        repo="studio/library"
        doc=" ".join("https://github.com/"+name for name in
                     ("studio/one","someone/admin","studio/two.git","studio/../bad"))
        archive=self.fixture(repo,[("README.en.md",doc)])
        for name in ("studio/one","studio/two"):
            self.fixture(name,[("package.json",'{"scripts":{"build":"bundle"}}')])
        rows=frontend_options(repo,archive)
        self.resolve.assert_not_called()
        self.assertEqual([r["module"] for r in rows],["@studio/one::.","@studio/two::."])
        for row in rows:
            _,sub,web,_ = clients(repo,row["module"])
            self.assertEqual(module_id(dict(repo=repo,web=web,sub=sub)),row["module"])
        for invalid in (None,"@someone/admin::.","@studio/unlinked::.","@studio/two::other"):
            with self.assertRaises(ValueError):
                clients(repo,invalid)

    def test_non_executable_packages_ignored(self):
        from build import frontend_options
        repo="lab/catalog"
        entries = [("lib/package.json",'{"scripts":{"build":true}}'),
                   ("cli/package.json",'{"scripts":{"build":"   "}}'),
                   ("bad/package.json",'{"scripts":[]}')]
        self.assertEqual(frontend_options(repo,self.fixture(repo,entries)),[])

    def test_companion_revision_invalidates_recording_and_inventory(self):
        from build import clients, frontend_options, save
        from writers import matches_order, digest
        repo,web="group/backend","group/reader"
        src=self.fixture(repo,[("README.md","https://github.com/"+web)])
        self.resolve.assert_not_called()
        with self.assertRaises(ValueError):
            clients(repo)
        self.resolve.assert_called_once_with(repo)
        js='{"scripts":{"build":"compile"}}'
        archive=self.fixture(web,[("package.json",js)])
        row,=frontend_options(repo,src)
        t=SimpleNamespace(path=self.data,repo=repo,src=src)
        spec=dict(requests=["open"])
        brief=digest([spec,""])
        order=dict(spec=brief,module=row["module"],source="v1",executed="B",raw="film")
        take=dict(workOrder=order,mode="stateful",folder="raw-test",sourceHash="v1",
                  raw="film",module=row["module"])
        save(self.data/"raw-test"/"recipe.json",dict(briefHash=brief,environment=row))
        self.assertTrue(matches_order(t,take,spec,"v1"))
        with archive.open("ab") as stream:
            stream.write(b"changed")
        self.assertFalse(matches_order(t,take,spec,"v1"))
        self.assertFalse(frontend_options(repo,src))
        with self.assertRaises(ValueError):
            clients(repo,row["module"])
        self.fixture(web,[("package.json",js),("entry.js","other version")])
        self.assertFalse(matches_order(t,take,spec,"v1"))
        updated,=frontend_options(repo,src)
        self.assertNotEqual(updated["client"],row["client"])
        save(self.data/"raw-test"/"recipe.json",dict(briefHash=brief,environment=updated))
        self.assertTrue(matches_order(t,take,spec,"v1"))


class RuntimeEvidence(unittest.TestCase):
    def test_original_script_must_run_outside_idle_and_match_current_video(self):
        from showcase import action_sources
        from hashlib import sha256
        from zipfile import ZipFile
        from io import BytesIO
        source=b"function render(){return 1}"
        hit=dict(path="app/main.js",sha=sha256(source).hexdigest(),calls=4,functions=2)
        with ZipFile(BytesIO(),"w") as z:
            z.writestr("snapshot/app/main.js",source)
            team=SimpleNamespace(z=z,files={"app/main.js":z.infolist()[0]})
            trace=dict(video="clip",active=dict(scripts=[hit]),idle=dict(scripts=[]))
            recipe=dict(mount=dict(bundle="app/main.js"),activity=trace)
            self.assertEqual(action_sources(team,recipe,"clip"),[hit])
            self.assertFalse(action_sources(team,recipe,"other"))
            self.assertFalse(action_sources(team,dict(recipe,mount=dict(bundle="other.js")),"clip"))
            for change in (dict(sha="rewritten"),dict(path="invented.js"),dict(calls=0),
                           dict(functions=False)):
                trace["active"]=dict(scripts=[dict(hit,**change)])
                self.assertFalse(action_sources(team,recipe,"clip"))
            trace["active"]=trace["idle"]=dict(scripts=[hit])
            self.assertFalse(action_sources(team,recipe,"clip"))
            del trace["idle"]
            self.assertFalse(action_sources(team,recipe,"clip"))

    def test_fake_page_and_extra_navigation_cannot_borrow_a_real_script(self):
        from showcase import original_sample,launch
        from hashlib import sha256
        from zipfile import ZipFile
        from io import BytesIO
        from working_set import readable
        source=b"function draw(){return 1}"
        hit=dict(path="ui.js",sha=sha256(source).hexdigest(),calls=2,functions=1)
        with ZipFile(BytesIO(),"w") as z:
            z.writestr("root/ui.js",source)
            z.writestr("root/demo.html",'<script src="ui.js"></script>')
            team=SimpleNamespace(z=z,files=readable(z.infolist()))
            command,url=launch("demo.html")
            recipe=dict(commands=[dict(command=command)],
                        actions=[dict(op="open",url=url),dict(op="click",x=10,y=40)],
                        activity=dict(video="clip",idle=dict(scripts=[]),active=dict(scripts=[hit])))
            self.assertEqual(original_sample(team,recipe,"clip"),[hit])
            for other in (dict(commands=[dict(command="write-fake-page && "+command)]),
                          dict(actions=recipe["actions"]+[dict(op="open",url=url+"/other")]),
                          dict(actions=[dict(op="open",url=url+"-copy.html")])):
                self.assertFalse(original_sample(team,dict(recipe,**other),"clip"))
