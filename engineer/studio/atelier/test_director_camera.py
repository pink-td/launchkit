"""Check the same path contract in the meeting, cache and compositor."""
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import blocking
import choreography


class DirectorCamera(unittest.IsolatedAsyncioTestCase):
    plan = dict(events=[dict(id=7, time=.4, begin=0, stop=60)], scenes=[])

    def test_single_push_stops_before_reading_and_does_not_override_lock(self):
        import intent
        event=dict(id=0,op="click",time=.25,begin=0,stop=60)
        scene=dict(events=[event],attention=dict(readFrames=24))
        plan=dict(scenes=[scene],events=[event])
        tracks=blocking.resolve([[0,.8,1.12]],plan,True)
        self.assertEqual(tracks["0"]["advance"],[8,36])
        self.assertEqual(tracks["0"]["turn"],48)
        with self.assertRaises(ValueError):
            intent.enforce_camera(tracks,{"offer":dict(accepted=True,event=0)})
        for row in [[0,.8,1.21],[0,.1,1.1],[0,.5,True],[0,.5,1]]:
            with self.assertRaises(ValueError):
                blocking.resolve([row],plan,True)
        event["op"]="drag"
        with self.assertRaises(ValueError):
            blocking.resolve([[0,.8,1.12]],plan,True)

    def test_projection_diagnostics_distinguish_native_changes(self):
        from camera_repair import movement
        rows=[dict(i=i,media=i,marks=[dict(projection=0,matrix=[z,0,0,z,0,0])],
                   objects={"item":[min(i,2)]}) for i,z in enumerate([1,1.2,1.1,1.2,1.2,1.2])]
        result=movement(dict(id=0),rows)
        self.assertEqual(result["zoomReversals"],[2,3])
        self.assertEqual(result["actorOverlap"],[1,2])
        self.assertEqual(result["stableTail"],3)
        self.assertEqual(result["sourceFrames"],6)

    def test_lock_keeps_turn_but_is_not_a_legacy_move(self):
        fixed = blocking.resolve([[7,.6]], self.plan, True)["7"]
        moving = [[7,.6,.3,.4,.5,.4,.5,.6,.7,.6,.8]]
        self.assertEqual(fixed["turn"], blocking.resolve(moving,self.plan)["7"]["turn"])
        self.assertEqual(fixed["camera"], "locked")
        self.assertEqual(blocking.resolve(moving,self.plan,True), blocking.resolve(moving,self.plan))
        with self.assertRaises(ValueError):
            blocking.resolve([[7,.6]], self.plan)
        for row in [[7,False],[8,.4],[7,1],[7,float("nan")],[7]]:
            with self.assertRaises(ValueError):
                blocking.resolve([row], self.plan, True)

    async def test_real_registration_and_policy(self):
        snapshots = dict(concert=dict(brief=dict(decisions=[],hits=[]),shots=[]),
                         coverageMap=dict(events=[]))
        for mode in ("legacy","director"):
            t = SimpleNamespace(baseline=dict(direction=mode), register=Mock(),
                                ledger=Mock(),snapshot=snapshots.get)
            blocking.register(t)
            decision = t.register.call_args.args[-1]
            director, guide = choreography.motion_brief(t)
            self.assertIn("禁用DOM",guide)
            self.assertEqual("大幅度推进" in guide, not director)
            result = dict(idea="read",moves=[[7,.6]] if director else [[7,.6]+[.5]*9])
            with patch.object(blocking,"performed",return_value=self.plan), \
                 patch("framing.prepare_layers"), \
                 patch.object(blocking,"ask",AsyncMock(return_value=result)) as ask:
                path = (await decision(""))["tracks"]["7"]
                self.assertEqual("连续运镜" in ask.call_args.args[2], not director)
                self.assertEqual("camera" in path,director)

    def test_projection_across_actions_and_seek(self):
        source = Path(__file__).with_name("typeset.js").read_text("utf8")
        code = source[source.index("function lockedView"):source.index("function lockedRun")]
        subprocess.run(["node","-"],input=code+"""
const assert=require("node:assert/strict");
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const paths={1:{camera:"locked"},2:{camera:"locked"},3:{}};
const s={events:[{id:1,bands:[[40,80,90,90]],pointerPath:[[3,19,4]]},
  {id:2,bands:[[600,250,50,20]],changed:[501,0,802,550]},
  {id:3,bands:[[1400,725,50,45]]}]};
const b=lockedView(s,1,paths);
assert.deepEqual(b,lockedView(s,0,paths));
assert.ok(b[0]<=19 && b[1]===0 && b[0]+b[2]>=802 && b[1]+b[3]>=550);
assert.ok(b[0]+b[2]<1400);
paths[2]={};
assert.notDeepEqual(b,lockedView(s,0,paths));
""",check=True,text=True)

    def test_drift_and_frozen_source_are_distinct_failures(self):
        from copy import deepcopy
        from camera_review import compare
        rows = [dict(i=i, time=i/30, media=i, used=True,
                     marks=[dict(projection=7,frame=i,matrix=[1],crop=[2])])
                for i in range(3)]
        self.assertEqual(compare(rows,rows)["sourceFrames"],3)
        bad = deepcopy(rows)
        bad[1]["marks"][0]["matrix"] = [2]
        with self.assertRaisesRegex(ValueError,"drift"):
            compare(rows,bad)
        bad[1]["media"] = 0
        with self.assertRaisesRegex(ValueError,"clock"):
            compare(rows,bad)
        for row in rows:
            row["media"] = row["marks"][0]["frame"] = 0
        with self.assertRaisesRegex(ValueError,"no source"):
            compare(rows,rows)
