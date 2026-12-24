import unittest

from backend.cinema.action_clock import markers,position
from backend.cinema.complete_workflow_lens import record_input_binding
from backend.cinema.reel_render import edit


def row():
    title="Harbor notes"
    field=[.51,.31,.22,.044];save=[.62,.64,.079,.06]
    return dict(proved=True,resultKind="native-workspace-article",after=title,purpose="Create a local note",op="nested_article",
      control=save,resultROI=[.27,.38,.13,.037],surface=dict(kind="native-workspace-article",
        scope="native-workspace-article/v1",persistedAfterIndependentReopens=True,nativeArticle=True,value=title),
      sourceRange=[0,1],sourceFrames=[0,9],times=[0,.09,.16,.31,.47,.53,.60,.73,.86,1],
      sourceClock=dict(recordedSeconds=2,act=.68,settle=.86),
      actions=[dict(op="fill",setupOnly=True,probe="Anonymous workspace",atSec=.15,nativeControlROI=[.15,.2,.1,.05]),
               dict(op="click",setupOnly=True,probe="",atSec=.35,nativeControlROI=[.21,.29,.1,.05]),
               dict(op="fill",setupOnly=True,probe=title,atSec=1.00,nativeControlROI=field),
               dict(op="nested_article",setupOnly=False,probe=title,atSec=1.36,nativeControlROI=save)])


class RecordInputEditorialTest(unittest.TestCase):
    def test_hold_is_exactly_one_before_save_original_source_in_order(self):
        r=row()
        binding=record_input_binding(r)
        self.assertIsNotNone(binding)
        self.assertEqual(binding["sourceIndex"],6)
        self.assertGreater(binding["sourcePosition"],binding["typedAt"])
        self.assertLess(binding["sourcePosition"],r["sourceClock"]["act"])
        seg={"frames":286,"start":1.1,"visibleStoryPacing":"single-complete-native-workflow","originalRecordInput":binding}
        mark=markers(r,seg,108)
        l,z=mark["recordInputFirstFrame"],mark["recordInputUntilFrame"]
        vals=[position(mark,i) for i in range(286)]
        self.assertEqual(vals, sorted(vals))
        self.assertGreaterEqual(z-l,18)
        self.assertEqual(set(vals[l:z+1]),{binding["sourcePosition"]})
        self.assertLess(vals[mark["recordCommitWitnessFrame"]],r["sourceClock"]["act"])
        self.assertEqual(vals[mark["revealFrame"]],r["sourceClock"]["settle"])

    def test_wrong_or_unrecorded_title_does_not_trigger_camera(self):
        for change in ("title_mismatch","no_frame","same_control","not_persisted"):
            with self.subTest(change=change):
                r=row()
                if change=="title_mismatch":r["actions"][-2]["probe"]="Another line"
                if change=="no_frame":r["times"][5:7]=[.679,.680]
                if change=="same_control":r["actions"][-2]["nativeControlROI"]=r["control"]
                if change=="not_persisted":r["surface"]["persistedAfterIndependentReopens"]=False
                self.assertIsNone(record_input_binding(r))

    def test_use_only_in_native_silent_complete_workflow(self):
        j=dict(request={"repo":"synthetic/notes"},finalPlan={"bpm":108},nativeProduction=True,completeWorkflow=True)
        v=edit(j,{},[row()],video_only=True)[0]
        self.assertIn("originalRecordInput",v[1])
        self.assertLess(v[0]["end"],1.18)
        self.assertEqual(sum(s["frames"] for s in v),451)
        legacy=edit(j,{},[row()],video_only=False)[0]
        self.assertNotIn("originalRecordInput",legacy[1])
