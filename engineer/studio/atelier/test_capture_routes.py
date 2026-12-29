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
        self.assertEqual(result["alternatives"][0]["decision"]["task"],"missing service")
        self.assertEqual(self.t.decide.await_args.args[0],"director")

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
