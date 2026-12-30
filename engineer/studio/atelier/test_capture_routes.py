import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from zipfile import ZipFile

import costs
from hub import Ledger
from writers import capture
from working_set import readable
from showcase import candidates


class Routes(IsolatedAsyncioTestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        src=root/"fixture.zip"
        with ZipFile(src,"w") as z:
            z.writestr("root/license.html","<p>Copyright 2020</p>")
            z.writestr("root/docs/intro.md","# Documentation")
            z.writestr("root/page.html","<main>Read only</main>")
        archive=ZipFile(src)
        self.addCleanup(archive.close)
        ledger=Ledger(root)
        self.addCleanup(ledger.db.close)
        costs.initialise(ledger.db)
        values=dict(story=dict(requests=["update"],brief="show result"),
                    design=dict(capture=[]),scout=dict(routes=[]),understanding={})
        self.t=SimpleNamespace(src=src,path=root,ledger=ledger,scene_db=ledger.db,
            capture_lock=asyncio.Lock(),snapshot=values.get,z=archive,files=readable(archive.infolist()),
            note=Mock(),decide=AsyncMock())

    async def test_timeout_stop_never_auto_switches(self):
        self.t.decide.side_effect=[dict(order=["D"],reason="app"),dict(next="stop",task="missing service")]
        with patch("writers.Expedition.run",new=AsyncMock(side_effect=TimeoutError("build timeout"))) as run:
            result=await capture(self.t,"")
        self.assertEqual(run.await_count,1)
        self.assertIn("build timeout",str(result["unavailable"]))
        self.assertEqual(result["unavailable"][0]["kind"],"timeout")
        self.assertIn("入口",result["alternatives"][0]["remedy"])
        self.assertEqual(result["alternatives"][0]["decision"]["task"],"missing service")
        self.assertEqual(self.t.decide.await_args.args[0],"director")

    def test_service_readiness_only_inside_guest(self):
        from showcase import await_sample
        guest=Mock()
        mount=dict(page="demo/test file.html")
        for status,error in ((3,TimeoutError),(2,RuntimeError)):
            guest.shell.return_value=dict(status=status)
            with self.assertRaises(error):
                await_sample(guest,mount)
        guest.shell.return_value=dict(status=0)
        await_sample(guest,mount)
        self.assertIn("127.0.0.1",guest.shell.call_args.args[0])
        self.assertIn("test%20file.html",guest.shell.call_args.args[0])

    async def test_below_fold_observation_is_bounded(self):
        from showcase import try_sample
        with ZipFile(self.t.src,"a") as z:
            z.writestr("root/interactive.html","<button>Go</button>")
        self.t.z=ZipFile(self.t.src)
        self.addCleanup(self.t.z.close)
        self.t.files=readable(self.t.z.infolist())
        self.t.decide.side_effect=[dict(page=0,bundle=-1,reason="entry"),
            dict(actions=[],note="no controls"),dict(actions=[],note="still no usable control")]
        cam=SimpleNamespace(t=self.t,steps=[],v=Mock(),last_state=dict(nextViewport=540),
                            execute=Mock(side_effect=[dict(status="running"),"page","moving","page"]))
        cam.v.shell.return_value=dict(status=0)
        self.assertEqual(await try_sample(cam,"one action"),"still no usable control")
        self.assertEqual(cam.execute.call_args_list[2].args[1]["steps"],[dict(op="scroll",y=540)])
        self.assertEqual(cam.execute.call_count,4)

    def test_source_review_preserves_counterevidence(self):
        from capture_scope import review_sources
        src=dict(repository="pinned",claims=[dict(status="contested",claim="result",pending="test",
                  evidence=[dict(kind="against",path="nested/lib.py",line=25)])])
        self.assertEqual(review_sources(src)["claims"][0]["sites"],[["against","nested/lib.py",25]])

    async def test_passive_decorations_and_disabled_fields(self):
        from showcase import Dependencies
        parser=Dependencies()
        parser.feed('<form><input type="hidden"><button disabled>Save</button></form>'
                    '<svg><path/></svg><article contenteditable="false">Docs</article>')
        self.assertEqual(parser.controls,0)
        parser.feed('<svg onclick="tap()"></svg><textarea></textarea>')
        self.assertEqual(parser.controls,2)

    async def test_no_visible_feedback_is_an_evidence_gap(self):
        self.t.decide.side_effect=[dict(order=["A"],reason="one field"),
                                   dict(next="stop",task="supply an interactive entry")]
        with patch("writers.Expedition.run",new=AsyncMock(return_value=dict(recorded=False,conclusion="static"))) as run:
            result=await capture(self.t,"")
        self.assertEqual(result["unavailable"][0]["kind"],"evidence")
        self.assertIn("一个动作足够",run.await_args.args[0])
        self.assertNotIn("多个有意义",run.await_args.args[0])

    async def test_static_files_never_become_product(self):
        self.assertEqual(candidates(self.t)[0],[])
        self.t.decide.side_effect=[dict(order=["A"],reason="example"),dict(next="stop",task="supply entry")]
        with patch("writers.Expedition.run",new=AsyncMock(return_value=dict(recorded=False,actions=0,conclusion="no interaction"))):
            result=await capture(self.t,"")
        self.assertNotIn("folder",result)
        self.assertTrue(result["unavailable"])
        options=result["alternatives"][0]["options"]
        self.assertTrue(all(x["cost"] and x["scope"] for x in options.values()))
        self.assertNotIn("A",options)

    async def test_stateful_failure_director_reassigns_once(self):
        self.t.decide.side_effect=[dict(order=["B"],reason="state"),
            dict(next="A",task="narrow to one input"),dict(next="stop",task="no usable module")]
        with patch("location_unit.stateful",new=AsyncMock(side_effect=ValueError("no API"))), patch(
                "writers.Expedition.run",new=AsyncMock(return_value=dict(recorded=False,actions=0,conclusion="no module"))) as run:
            result=await capture(self.t,"")
        self.assertIn("narrow to one input",run.await_args.args[0])
        self.assertEqual(len(result["alternatives"]),2)

    async def test_billing_halt_never_becomes_fallback(self):
        self.t.decide.return_value=dict(order=["A"],reason="example")
        with patch("writers.Expedition.run",new=AsyncMock(side_effect=costs.Halt("uncertain"))):
            with self.assertRaises(costs.Halt):
                await capture(self.t,"")
        self.assertEqual(self.t.decide.await_count,1)

    async def test_all_routes_fail_once_with_specific_gap(self):
        self.t.decide.side_effect=[dict(order=["A"],reason="sample"),
            dict(next="B",task="test with mock"),dict(next="D",task="run app")]
        with patch("writers.Expedition.run",new=AsyncMock(side_effect=ValueError("no entry"))) as run, patch(
                "location_unit.stateful",new=AsyncMock(side_effect=TimeoutError("build timed out"))) as service:
            result=await capture(self.t,"")
        self.assertEqual([r["route"] for r in result["unavailable"]],["A","B","D"])
        self.assertEqual(run.await_count,2)
        service.assert_awaited_once()
        self.assertTrue(result["limit"])
        self.assertEqual(self.t.note.call_args.args[0],"runtime")

    async def test_new_goal_stops_after_verified_capture(self):
        self.t.decide.side_effect=[dict(order=["D"],reason="run app"),dict(next="B",task="show edit")]
        take=dict(folder="raw-new",measure=dict(native_frames=45),route=dict(path="B",boundary="simulated"))
        with patch("writers.Expedition.run",new=AsyncMock(side_effect=ValueError("no server"))) as run, patch(
                "location_unit.stateful",new=AsyncMock(return_value=take)), patch(
                "writers.valid_take",return_value=True),patch(
                "sequence.geometry",return_value=dict(events=[dict(op="click",changed=[40,3,190,35])])):
            result=await capture(self.t,"")
        self.assertEqual(result["requestedRoute"],"D")
        self.assertEqual(result["route"]["boundary"],"simulated")
        self.assertEqual(result["alternatives"][0]["decision"]["task"],"show edit")
        run.assert_awaited_once()

    async def test_scope_selects_one_frontend(self):
        import json
        from writers import select_frontend, filming_spec
        from build import clients
        with ZipFile(self.t.src,"a") as z:
            for module in ("console","catalog","billing"):
                z.writestr("app/"+module+"/package.json",json.dumps(dict(scripts=dict(build="vite build"))))
        (self.t.path/"info.json").write_text('{"repo":"test/app"}')
        self.t.decide.return_value = dict(module="catalog",reason="one requested behavior")
        module = await select_frontend(self.t,filming_spec(self.t),{})
        self.assertEqual(module,"catalog")
        with patch("build.pinned",return_value=self.t.src):
            self.assertEqual(clients("test/app",module)[1],"catalog")
            with self.assertRaises(ValueError):
                clients("test/app","unknown")
        self.t.decide.return_value = dict(module="missing",reason="unknown")
        with self.assertRaises(ValueError):
            await select_frontend(self.t,filming_spec(self.t),{})

    async def test_no_requests_stops_before_exploration(self):
        self.t.snapshot("story")["requests"]=[]
        self.assertTrue((await capture(self.t,""))["unavailable"])
        self.t.decide.assert_not_called()

    async def test_scope_bound_to_actual_frontend_and_brief(self):
        from writers import matches_order, work_order, filming_spec, digest, save
        spec = filming_spec(self.t)
        folder = self.t.path/"raw-task"
        folder.mkdir()
        save(folder/"time.json",dict(events=[dict(input=dict(op="click",text="private"))]))
        save(folder/"recipe.json",dict(briefHash=digest([spec,""]),environment=dict(module="editor")))
        take = dict(folder=folder.name,raw="video",mode="stateful",module="editor",sourceHash="source")
        take["workOrder"] = work_order(self.t,spec,"source","D","B",take,"","run editor")
        self.assertEqual(take["workOrder"]["actions"],["click"])
        self.assertNotIn("private",str(take["workOrder"]))
        self.assertTrue(matches_order(self.t,take,spec,"source"))
        self.assertFalse(matches_order(self.t,dict(take,events="changed"),spec,"source"))
        self.assertFalse(matches_order(self.t,dict(take,mode="exploration"),spec,"source"))
        altered=dict(take["workOrder"],requests=[])
        self.assertFalse(matches_order(self.t,dict(take,workOrder=altered),spec,"source"))
        self.assertFalse(matches_order(self.t,take,dict(spec,layers=["other"]),"source"))
        self.assertFalse(matches_order(self.t,take,spec,"new"))
        self.assertFalse(matches_order(self.t,dict(take,module="other"),spec,"source"))
        self.t.brief = "new request"
        self.assertFalse(matches_order(self.t,take,spec,"source"))


    async def test_reassignment_does_not_inherit_an_unrelated_module(self):
        import json
        with ZipFile(self.t.src,"a") as z:
            for folder in ("first","second"):
                z.writestr("app/"+folder+"/package.json",json.dumps(dict(scripts=dict(build="compile"))))
        (self.t.path/"info.json").write_text('{"repo":"test/app"}')
        self.t.decide.side_effect=[
            dict(order=["D"],reason="run app",module="first"),
            dict(next="B",task="narrow to second workflow"),
            dict(module="second",reason="matches reassignment")]
        take=dict(folder="raw-new",module="second",measure=dict(native_frames=45),
                  route=dict(path="B",boundary="simulated"))
        with patch("writers.Expedition.run",new=AsyncMock(side_effect=ValueError("service unavailable"))), patch(
                "location_unit.stateful",new=AsyncMock(return_value=take)) as capture_b, patch(
                "writers.valid_take",return_value=True),patch(
                "sequence.geometry",return_value=dict(events=[dict(op="click",changed=[40,3,190,35])])):
            result=await capture(self.t,"")
        self.assertIn("narrow to second workflow",self.t.decide.await_args.args[1])
        self.assertEqual(capture_b.await_args.args[5],"second")
        self.assertEqual(result["workOrder"]["executed"],"B")
        self.assertEqual(result["workOrder"]["module"],"second")
        self.assertEqual(result["workOrder"]["runtime"],"frontend_with_simulated_api")


    async def test_required_targets_survive_reassignment_and_stop(self):
        import capture_scope
        self.t.snapshot("story").update(requests=[
            dict(priority="must",action="apply change",proof="saved state"),
            dict(priority="optional",action="zoom out"),
            dict(priority="must",action="read back",proof="new value")])
        self.t.decide.side_effect=[
            dict(order=["A"],reason="minimal"),dict(next="D",task="other example",outstanding=[0,2]),
            dict(next="stop",task="missing state",outstanding=[0,2])]
        with patch("writers.Expedition.run",new=AsyncMock(
                side_effect=capture_scope.MissingEvidence("no saved state"))) as run:
            result=await capture(self.t,"")
        self.assertEqual(run.await_count,2)
        called=run.await_args.args[0]
        self.assertIn("new value",called)
        self.assertNotIn("other example",called)
        first,last=result["alternatives"]
        self.assertIn("cost",first["options"]["D"])
        self.assertEqual(last["decision"]["outstanding"],[0,2])
        self.assertFalse(result.get("folder"))
        for refs in ([0],[1,2],[False,2],[]):
            with self.assertRaises(ValueError):
                capture_scope.redirect(first,dict(next="D",task="retry",outstanding=refs))
