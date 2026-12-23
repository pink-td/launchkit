import copy
import unittest

from tools.single_outcome_story import matches_contract, qualify


def example():
    result = [.70, .60, .12, .030]
    control = [.31, .55, .18, .035]
    step = dict(
        id=0, linkage="pinned_verified_seed", beginSec=0., actionSec=.9, firstResultSec=1.45,
        resultSec=2., endSec=2., beginFrameIndex=0, resultFrameIndex=5, endFrameIndex=5,
        pixels=43, rawCDPFrames=4, control=control, resultROI=result,
        visibleResult="57.4", resultIsLiteralText=True, resultKind="native-numeric-panel",
        surface=dict(kind="native-numeric-panel", key="id:result", beforeSig="1"*64, afterSig="2"*64,
                     scope="native-numeric-panel/v1", arithmeticCertified=False, syntheticInputs=True,
                     literalText=True, probe="numeric:a", calculatorKey="id:calc", textKey="id:total",
                     resultROI=result, value="57.4"),
        actions=[
            dict(op="fill", probe="41", atSec=.2, nativeControlROI=[.30,.38,.18,.035], setupOnly=True),
            dict(op="fill", probe="5.5", atSec=.55, nativeControlROI=[.30,.45,.18,.035], setupOnly=True),
            dict(op="numeric_panel", probe="numeric:a", atSec=.9, nativeControlROI=control, setupOnly=False),
        ],
        proof=dict(independentReplays=2, negativeHoverFocusDidNotProduceResult=True,
                   separateLiveReplayMatchedContinuousTake=True,
                   controlFrame=dict(file="control-step00.jpg", sha256="3"*64),
                   replayFrame=dict(file="replay-step00.jpg", sha256="4"*64)),
    )
    clip = dict(file="take00.clip", sha256="5"*64, seconds=[0.,.25,.7,1.15,1.61,2.],
                frameSources=["screenshot","cdp","cdp","cdp","cdp","screenshot"],
                totalNativeIntermediateFrames=4)
    return step, clip


class SingleOutcome(unittest.TestCase):
    def test_positive_and_bound_media(self):
        step, clip = example()
        contract = qualify(step, clip)
        self.assertIsNotNone(contract)
        self.assertEqual([2,3,4], contract["nativeFrameIndices"])
        self.assertEqual([0,1,2], contract["actionIndices"])
        self.assertTrue(matches_contract(step, clip, contract))
        clip["sha256"] = "7"*64
        self.assertFalse(matches_contract(step, clip, contract))
        clip["sha256"] = "5"*64
        contract["mainActionIndex"] = 2.0
        self.assertFalse(matches_contract(step, clip, contract))

    def test_reject_bad_sequence_or_controls(self):
        for change in (
            lambda s: s["actions"].pop(0),
            lambda s: s["actions"][1].update(atSec=0.1),
            lambda s: s["actions"][0].update(nativeControlROI=s["control"]),
            lambda s: s["actions"][0].update(op="click"),
            lambda s: s["actions"][0].update(probe="private submission"),
            lambda s: s["actions"][-1].update(probe="numeric:b"),
        ):
            s,c=example();change(s)
            self.assertIsNone(qualify(s,c))

    def test_result_identity_and_separate_witnesses(self):
        for change in (
            lambda s: s.update(resultROI=[.5,.5,.1,.1]),
            lambda s: s["surface"].update(afterSig=s["surface"]["beforeSig"]),
            lambda s: s["surface"].update(kind="list"),
            lambda s: s["proof"].update(independentReplays=True),
            lambda s: s["proof"]["replayFrame"].update(file="../foo.jpg"),
            lambda s: s["proof"]["replayFrame"].update(sha256=s["proof"]["controlFrame"]["sha256"]),
        ):
            s,c = example();change(s)
            self.assertIsNone(qualify(s,c))
        for changes in (
            dict(seconds=[0.,.25,.7,.8,.88,2.]),
            dict(frameSources=["screenshot"]*6),
            dict(totalNativeIntermediateFrames=3),
        ):
            s,c=example();c.update(changes)
            self.assertIsNone(qualify(s,c))

    def test_continuous_calculator_needs_bound_synthetic_values(self):
        s,c=example()
        s["actions"][-1].update(op="fill", probe="30")
        self.assertIsNone(qualify(s,c))
        s["surface"]["syntheticActionValues"] = ["41","5.5","30"]
        self.assertIsNotNone(qualify(s,c))
        s["actions"][-1]["probe"] = "31"
        self.assertIsNone(qualify(s,c))

    def test_typed_dated_and_interval_contracts(self):
        s,c=example()
        s.update(resultKind="native-dated-record", resultIsLiteralText=False, visibleResult="Dated reading")
        s["surface"].update(kind=s["resultKind"], scope="native-dated-record/v1", literalText=False,
                            associationOnly=True, date="2026-12-21", value="41", dateROI=[.67,.60,.038,.016],
                            valueROI=[.73,.60,.022,.016])
        s["actions"][0]["probe"] = "2026-12-21"
        s["actions"][1]["probe"] = "41"
        s["actions"][-1].update(op="dated_record",probe="dated:a")
        self.assertIsNotNone(qualify(s,c))
        s["actions"][0]["probe"] = "2026-12-20"
        self.assertIsNone(qualify(s,c))

        s,c=example()
        s.update(resultKind="native-interval-chart",resultIsLiteralText=False,visibleResult="Named task on timeline")
        s["surface"].update(kind=s["resultKind"], scope="native-interval-chart/v2", literalText=False,
                            name="Studio design review",startIndex=4,duration=9, persistenceProved=False,
                            barROI=[.67,.60,.038,.016], labelROI=[.73,.60,.032,.016], probe="interval:create")
        del s["actions"][1]
        s["actions"][0].update(op="click",probe="")
        s["actions"][-1].update(op="interval_task",probe="interval:create")
        self.assertIsNotNone(qualify(s,c))
        s["surface"]["labelROI"] = [.91,.60,.032,.016]
        self.assertIsNone(qualify(s,c))


if __name__ == "__main__":
    unittest.main()
