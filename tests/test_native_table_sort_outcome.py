import unittest

from backend.product_brief import relate
from tools.native_table_sort_proof import SCOPE,KIND,OP
from tools.single_outcome_story import qualify


def workflow():
    box=[.50,.50,.62,.56]
    before=[["Notebook","24"],["Pencil","16"],["Shelf","5"]]
    after=[before[2][:],before[1][:],before[0][:]]
    w=[dict(slot=0,sourceSlot=2,before="24",value="5",roi=[.61,.36,.018,.032],pixels=95),
       dict(slot=2,sourceSlot=0,before="5",value="24",roi=[.61,.68,.026,.032],pixels=108)]
    result=dict(kind=KIND,scope=SCOPE,key="id:tbl",buttonKey="id:sort",column=1,basis="unitless-ascii-decimal",
                probe="ascending",columnLabel="Quantity",beforeSig="1"*64,afterSig="2"*64,resultROI=box,
                beforeRows=before,afterRows=after,rowCount=3,changedRows=2,nativeSortWitnesses=w,
                nativeColumnTitleROI=[.61,.28,.10,.034],negativeFocusKeptOrder=True,independentTableSessions=2,
                sameOriginalRows=True,persistenceProved=False,literalText=False)
    ctl=[.61,.28,.12,.06]
    it=dict(id=0,linkage="pinned_verified_seed",beginSec=0.,actionSec=.30,firstResultSec=.77,resultSec=1.30,
            endSec=1.30,beginFrameIndex=0,resultFrameIndex=5,endFrameIndex=5,pixels=203,rawCDPFrames=4,
            control=ctl,resultROI=box,visibleResult="3 original rows sorted ascending by Quantity",
            resultIsLiteralText=False,resultKind=KIND,surface=result,
            actions=[dict(op=OP,label="Sort by Quantity",probe="ascending",atSec=.30,nativeControlROI=ctl,setupOnly=False)],
            proof=dict(independentReplays=2,negativeHoverFocusDidNotProduceResult=True,separateLiveReplayMatchedContinuousTake=True,
                       controlFrame=dict(file="control-step00.jpg",sha256="3"*64),replayFrame=dict(file="replay-step00.jpg",sha256="4"*64)))
    clip=dict(file="take00.clip",sha256="5"*64,seconds=[0.,.20,.39,.63,.86,1.30],
              frameSources=["screenshot","cdp","cdp","cdp","cdp","screenshot"],totalNativeIntermediateFrames=4)
    return it,clip


class NativeTableSortOutcome(unittest.TestCase):
    def test_true_sort_requires_title_and_two_original_values(self):
        it,clip=workflow()
        contract=qualify(it,clip)
        self.assertIsNotNone(contract)
        witnesses=contract["terminalWitnesses"]
        self.assertEqual(["table-sort-column","table-sort-value-1","table-sort-value-3"],[x["role"] for x in witnesses])
        self.assertEqual(["5","24"],[x["value"] for x in witnesses if x["literalText"]])
        proof=relate(dict(documentedPosition="Inventory table"),[it],complete_one=True,single_contract=contract)
        self.assertEqual(3,proof["verifiedWorkflow"][0]["observedTableSort"]["rowCount"])

    def test_cosmetic_or_membership_changes_do_not_qualify(self):
        for damage in (lambda x:x.update(negativeFocusKeptOrder=False),
                       lambda x:x["afterRows"][1].__setitem__(0,"Coffee"),
                       lambda x:x["afterRows"].reverse(),
                       lambda x:x["nativeSortWitnesses"][0].update(sourceSlot=1),
                       lambda x:x["nativeSortWitnesses"].pop(),
                       lambda x:x["nativeSortWitnesses"][0].update(roi=x["nativeColumnTitleROI"])):
            it,clip=workflow()
            damage(it["surface"])
            self.assertIsNone(qualify(it,clip))
