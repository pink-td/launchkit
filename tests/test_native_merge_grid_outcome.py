import copy
import unittest

from backend.product_brief import creative_premise, relate
from tools.native_merge_grid_proof import OP, SCOPE
from tools.single_outcome_story import matches_contract, qualify


def workflow():
    region = [.53,.53,.46,.42]
    marks = [
        dict(row=0,col=0,before=0,after=2,roi=[.40,.39,.04,.06],changedPixels=900),
        dict(row=0,col=1,before=2,after=0,roi=[.49,.39,.10,.10],changedPixels=1400),
        dict(row=1,col=0,before=0,after=4,roi=[.40,.49,.04,.06],changedPixels=830),
        dict(row=1,col=2,before=4,after=0,roi=[.59,.49,.10,.10],changedPixels=1300),
    ]
    step=dict(id=0, linkage="pinned_verified_seed", beginSec=0., actionSec=.38,
              firstResultSec=.92, resultSec=1.31, endSec=1.31, beginFrameIndex=0,
              resultFrameIndex=5, endFrameIndex=5, pixels=4430, rawCDPFrames=4,
              control=region, resultROI=region, visibleResult="Tiles moved on the board (left)",
              resultIsLiteralText=False, resultKind="native-merge-grid",
              actions=[dict(op=OP,label="Move the real tiles",probe="ArrowLeft",atSec=.38,
                            nativeControlROI=region,setupOnly=False)],
              proof=dict(independentReplays=2,negativeHoverFocusDidNotProduceResult=True,
                         separateLiveReplayMatchedContinuousTake=True,
                         controlFrame=dict(file="control-step00.jpg",sha256="3"*64),
                         replayFrame=dict(file="replay-step00.jpg",sha256="4"*64)),
              surface=dict(kind="native-merge-grid",scope=SCOPE,key="dom:0/2",
                           probe="ArrowLeft",resultROI=region,literalText=False,
                           beforeSig="1"*64,afterSig="2"*64,claimSig="6"*64,
                           beforeGrid=[0,2,0,0, 0,0,4,0]+[0]*8,
                           afterGrid=[2,0,0,0, 4,0,0,0, 0,0,0,0, 0,2,0,0],
                           newTile=dict(row=3,col=1,value=2),mergeCount=0,
                           nativePaintedCells=marks,validDirectionAndExactlyOneSpawn=True,
                           independentBoardSessions=2,focusOnlyBoardKept=True,persistenceProved=False))
    clip=dict(file="take00.clip",sha256="5"*64,seconds=[0.,.29,.47,.58,.84,1.31],
              frameSources=["screenshot","cdp","cdp","cdp","cdp","screenshot"],
              totalNativeIntermediateFrames=4)
    return step,clip


class GridOutcomeTests(unittest.TestCase):
    def test_native_success_contract_maps_into_research(self):
        step, clip = workflow()
        result=qualify(step,clip)
        self.assertTrue(matches_contract(step,clip,result))
        self.assertEqual({"native-tile-r1c1","native-tile-r2c1"},
                         {w["role"] for w in result["terminalWitnesses"]})
        research=relate(dict(documentedPosition="A directional tile game"),[step],
                        complete_one=True,single_contract=result)
        self.assertEqual(step["surface"]["afterGrid"],
                         research["verifiedWorkflow"][0]["observedBoard"]["afterGrid"])
        row=dict(id=0,proved=True,actions=step["actions"],surface=step["surface"],
                 resultROI=step["resultROI"],singleNativeWitnesses=result["terminalWitnesses"],
                 after=step["visibleResult"])
        self.assertEqual("move-native-grid",creative_premise(research,[row])["motif"])

    def test_focus_fabricated_spawn_and_decoration_do_not_qualify(self):
        for tamper in (lambda s:s.update(focusOnlyBoardKept=False),
                       lambda s:s.update(independentBoardSessions=1),
                       lambda s:s["afterGrid"].__setitem__(15,4),
                       lambda s:s["nativePaintedCells"].pop(0) and s["nativePaintedCells"].pop(1),
                       lambda s:s["nativePaintedCells"][0].update(roi=[.1,.1,.03,.03])):
            step,clip=workflow()
            tamper(step["surface"])
            self.assertIsNone(qualify(step,clip))
        step,clip=workflow()
        known=qualify(step,clip)
        fake=copy.deepcopy(known)
        fake["terminalWitnesses"][0]["role"]="native-tile-r4c4"
        self.assertFalse(matches_contract(step,clip,fake))
        with self.assertRaises(ValueError):
            relate(dict(documentedPosition="Tile game"),[step],complete_one=True,single_contract=fake)
