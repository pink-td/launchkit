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
    def test_fixed_board_opening_uses_original_opener_not_modal_commit(self):
        from types import SimpleNamespace
        from backend.cinema.complete_workflow_lens import _control_roi
        from tools import native_fixed_lane_task as F
        roi=[.94,.034,.072,.034]
        commit=[.5,.54,.10,.03]
        a=[dict(op="click",nativeControlROI=roi,setupOnly=True,probe=""),
           dict(op="fill",setupOnly=True),dict(op="fill",setupOnly=True),
           dict(op=F.OP,nativeControlROI=commit,setupOnly=False)]
        row=dict(proved=True,resultKind=F.KIND,controlROI=commit,actions=a)
        self.assertEqual(_control_roi(row,SimpleNamespace(row=copy.deepcopy(row))),tuple(roi))
        altered=copy.deepcopy(row)
        altered["actions"][0]["nativeControlROI"]=commit
        self.assertIsNone(_control_roi(row,SimpleNamespace(row=altered)))

    def test_fixed_lane_requires_original_destination_and_separate_setups(self):
        from tools import native_fixed_lane_task as F
        s,c=example()
        s.update(resultKind=F.KIND,visibleResult=F.SAMPLE[0],rawCDPFrames=6,resultFrameIndex=7,endFrameIndex=7)
        s["proof"]["separateReopenWitnesses"]=2
        c.update(seconds=[0.,.27,.56,.8,1.11,1.34,1.61,2.],totalNativeIntermediateFrames=6,
                 frameSources=["screenshot"]+["cdp"]*6+["screenshot"])
        s["surface"]=dict(kind=F.KIND,scope=F.SCOPE,key="new:To Do:In Progress:Done",
            lane="To Do",laneROI=[.71,.43,.09,.034],value=F.SAMPLE[0],description=F.SAMPLE[1],
            probe=F.PROBE,beforeSig="1"*64,afterSig="2"*64,resultROI=s["resultROI"],literalText=True,
            destinationInferred=True,independentPositiveReplays=2,independentPositiveReloads=2)
        s["actions"]=[
            dict(op="click",probe="",atSec=.2,nativeControlROI=[.8,.12,.1,.04],setupOnly=True),
            dict(op="fill",probe=F.SAMPLE[0],atSec=.4,nativeControlROI=[.3,.33,.18,.04],setupOnly=True),
            dict(op="fill",probe=F.SAMPLE[1],atSec=.69,nativeControlROI=[.3,.44,.18,.04],setupOnly=True),
            dict(op=F.OP,probe=F.PROBE,atSec=.9,nativeControlROI=s["control"],setupOnly=False),
        ]
        out=qualify(s,c)
        self.assertEqual(out["viewKind"],"fixed-task-in-verified-original-column")
        self.assertEqual(out["terminalWitnesses"][0]["value"],"To Do")
        self.assertTrue(matches_contract(s,c,out))
        for key in ("missing_reopen","invented_destination","wrong_description","unfilmed_body","wrong_roi"):
            with self.subTest(key=key):
                t,d=copy.deepcopy(s),copy.deepcopy(c)
                if key=="missing_reopen":t["proof"]["separateReopenWitnesses"]=1
                if key=="invented_destination":t["surface"]["destinationInferred"]=False
                if key=="wrong_description":t["actions"][2]["probe"]="Different content"
                if key=="unfilmed_body":del t["actions"][2]
                if key=="wrong_roi":t["surface"]["laneROI"]=t["surface"]["resultROI"]
                self.assertIsNone(qualify(t,d))

    def test_native_category_requires_selected_value_and_reopened_record(self):
        from tools import native_categorized_note as N
        s,c=example()
        s.update(resultKind=N.KIND,visibleResult=N.SAMPLE)
        s["proof"]["separateReopenWitnesses"]=2
        s["surface"]=dict(kind=N.KIND,scope=N.SCOPE,key="form:input:category:list",
            value=N.SAMPLE,probe=N.PROBE,category="Work",categoryKey="work", categoryROI=[.69,.68,.07,.026],
            beforeSig="1"*64,afterSig="2"*64,resultROI=s["resultROI"],literalText=True,
            independentPositiveReplays=2,independentPositiveReloads=2)
        s["actions"]=[
            dict(op="fill",probe=N.SAMPLE,atSec=.2,nativeControlROI=[.30,.38,.18,.035],setupOnly=True),
            dict(op="select",probe="work",atSec=.55,nativeControlROI=[.30,.45,.18,.035],setupOnly=True),
            dict(op=N.OP,probe=N.PROBE,atSec=.9,nativeControlROI=s["control"],setupOnly=False),
        ]
        q=qualify(s,c)
        self.assertEqual(q["viewKind"],"local-note-with-native-category")
        self.assertEqual(q["terminalWitnesses"][0]["value"],"Work")
        self.assertTrue(matches_contract(s,c,q))
        for key in ("wrong_category","missing_reopen","overlapping_result","no_selection_frame"):
            with self.subTest(key=key):
                t,d=copy.deepcopy(s),copy.deepcopy(c)
                if key=="wrong_category":t["actions"][1]["probe"]="study"
                elif key=="missing_reopen":t["proof"]["separateReopenWitnesses"]=1
                elif key=="overlapping_result":t["surface"]["categoryROI"]=t["resultROI"]
                else:d["seconds"][2]=.53
                self.assertIsNone(qualify(t,d))

    def test_native_task_card_requires_target_lane_and_two_reopens(self):
        from tools import native_task_lanes as K
        s,c=example();s.update(resultKind=K.KIND,visibleResult=K.SAMPLE,rawCDPFrames=6,
                               resultFrameIndex=7,endFrameIndex=7)
        c.update(seconds=[0.,.27,.56,.8,1.11,1.34,1.61,2.],totalNativeIntermediateFrames=6,
                 frameSources=["screenshot"]+["cdp"]*6+["screenshot"])
        s['proof']['separateReopenWitnesses']=2
        s['surface']=dict(kind=K.KIND,scope=K.SCOPE,key='inprogress',laneKey='inprogress',lane='In Progress',laneROI=[.7,.44,.12,.03],
            value=K.SAMPLE,probe=K.PROBE,beforeSig='1'*64,afterSig='2'*64, resultROI=s['resultROI'],
            literalText=True,independentPositiveReplays=2,independentPositiveReloads=2)
        s['actions']=[
            dict(op='click',probe='',atSec=.2,nativeControlROI=[.8,.12,.1,.04],setupOnly=True),
            dict(op='fill',probe=K.SAMPLE,atSec=.4,nativeControlROI=[.3,.33,.18,.04],setupOnly=True),
            dict(op='select',probe='inprogress',atSec=.69,nativeControlROI=[.3,.44,.18,.04],setupOnly=True),
            dict(op=K.OP,probe=K.PROBE,atSec=.9,nativeControlROI=s['control'],setupOnly=False),
        ]
        self.assertEqual(qualify(s,c)['viewKind'],'local-task-in-original-column')
        for kind in ('wrong_col','no_reopen','missing_select','no_cdp'):
            with self.subTest(kind=kind):
                t,d=copy.deepcopy(s),copy.deepcopy(c)
                if kind=='wrong_col':t['actions'][2]['probe']='done'
                elif kind=='no_reopen':t['proof']['separateReopenWitnesses']=1
                elif kind=='missing_select':t['actions'].pop(2)
                else:d['seconds'][2]=.39
                self.assertIsNone(qualify(t,d))

    def test_markdown_only_allows_real_fill_preview_and_two_cdp_moments(self):
        from tools import native_empty_markdown as M
        s,c=example()
        s.update(resultKind=M.KIND,visibleResult=M.SAMPLE)
        s['proof']['negativePlainTextInSameViewDidNotProduceHeading']=True
        c['seconds']=[0.,.10,.66,1.15,1.61,2.]
        s['surface']=dict(kind=M.KIND,scope=M.SCOPE,key='editor',modeKey='mode',value=M.SAMPLE,
            probe=M.PROBE,beforeSig='1'*64,afterSig='2'*64,resultROI=s['resultROI'],literalText=True,
            readOnly=True,plainTextControlUnformatted=True,independentPositiveReplays=2,persistenceProved=False)
        s['actions']=[dict(op='fill',probe=M.SOURCE,atSec=.2,nativeControlROI=[.35,.42,.22,.03],setupOnly=True),
                      dict(op=M.OP,probe=M.PROBE,atSec=.9,nativeControlROI=s['control'],setupOnly=False)]
        q=qualify(s,c)
        self.assertEqual(q['viewKind'],'same-pane-markdown-heading')
        self.assertTrue(matches_contract(s,c,q))
        for target,values in (
            ('surface',{'readOnly':False}),('surface',{'persistenceProved':True}),
            ('surface',{'plainTextControlUnformatted':False}),
            ('action',{'probe':M.SAMPLE}),('action',{'op':'click'}),('step',{'visibleResult':'Automatically saved'}),
        ):
            t=copy.deepcopy(s)
            (t['actions'][0] if target=='action' else t['surface'] if target=='surface' else t).update(values)
            self.assertIsNone(qualify(t,c))
        t=copy.deepcopy(c);t['seconds']=[0.,.05,.1,1.15,1.61,2.]
        self.assertIsNone(qualify(s,t))
        t=copy.deepcopy(c);t['seconds']=[0.,.24,.7,1.15,1.61,2.]
        self.assertIsNone(qualify(s,t))
        t=copy.deepcopy(c);t['seconds']=[0.,.10,.70,1.55,1.61,2.]
        self.assertIsNone(qualify(s,t))

    def test_body_only_note_binds_pre_reload_screenshot_and_reopened_body(self):
        from tools import native_body_only_note as N
        s,c=example()
        c.update(seconds=[0.,.43,1.02,1.12,1.37,1.55,2.],
                 frameSources=["screenshot","cdp","cdp","screenshot","cdp","screenshot","screenshot"],
                 totalNativeIntermediateFrames=3)
        s.update(resultKind=N.KIND,visibleResult=N.TEXT,resultFrameIndex=6,endFrameIndex=6,
                 firstResultSec=1.55,rawCDPFrames=3)
        s["actions"]=[dict(op="fill",probe=N.TEXT,atSec=.2,nativeControlROI=[.30,.38,.18,.035],setupOnly=True),
                      dict(op=N.OP,probe=N.PROBE,atSec=.9,nativeControlROI=s["control"],setupOnly=False)]
        s["proof"]["separateReopenWitnesses"]=2
        s["nativeSaveReadback"]=dict(sameEntry=True,sameBrowserContext=True,reopenAtSec=1.22,
                                     savedFrame=dict(index=3,sec=1.12,sha256="a"*64))
        s["surface"]=dict(kind=N.KIND,scope="body-only-local-note-reopened",key="dom:0/0",
            beforeSig="1"*64,afterSig="2"*64,value=N.TEXT,resultROI=s["resultROI"],literalText=True,
            independentReplays=2,separateReopenWitnesses=2,negativeNoCommit=True,
            persistedAfterIndependentReopens=True,preservedOtherItems=True,
            witnesses=[dict(role=role,roi=s["resultROI"],pixels=83) for role in
                    ("saved-native-note-body","reopened-native-note-body")])
        q=qualify(s,c)
        self.assertEqual(q["terminalWitnesses"][0]["role"],"reopened-native-note-body")
        self.assertEqual(q["savedBeforeReopenFrame"]["index"],3)
        self.assertTrue(matches_contract(s,c,q))
        for bad in (
            lambda x:x["nativeSaveReadback"]["savedFrame"].update(index=5,sec=1.55),
            lambda x:x["nativeSaveReadback"]["savedFrame"].update(sha256="wrong"),
            lambda x:x["nativeSaveReadback"].update(reopenAtSec=.8),
            lambda x:x["surface"].update(preservedOtherItems=False),
            lambda x:x["surface"]["witnesses"][1].update(roi=s["control"]),
            lambda x:x["proof"].update(separateReopenWitnesses=1),
        ):
            t=copy.deepcopy(s);bad(t)
            self.assertIsNone(qualify(t,c))

    def test_completed_retained_record_has_two_independent_result_glyphs(self):
        from tools.inventory_native_proof import _id, _sig
        code,name="DEMO-042","Amber notebook"
        s,c=example()
        key=_id(code,name)
        s.update(resultKind="inventory",resultIsLiteralText=False,
                 visibleResult="Amber notebook (DEMO-042) retained after reopening")
        s["proof"]["separateReopenWitnesses"]=2
        s["surface"]=dict(kind="inventory",key=key,id=key,evidence="separate_native_item_code_and_name_with_matched_replays",
                          beforeSig=_sig(key,None,False),afterSig=_sig(key,0,True),scope="retained",
                          before={"present":False,"count":None},after={"present":True,"count":0},
                          literalText=False,resultROI=s["resultROI"],sampleCode=code,sampleName=name,
                          materializedRecord="retained-local-record/v1",nativeCodeROI=[.675,.6,.05,.022],
                          nativeNameROI=[.73,.6,.05,.022],nativeCodePixels=54,nativeNamePixels=88)
        s["actions"][0].update(probe=code)
        s["actions"][1].update(probe=name)
        s["actions"][2].update(op="click",probe="")
        v=qualify(s,c)
        self.assertIsNotNone(v)
        self.assertEqual(v["viewKind"],"retained-record-creation")
        self.assertEqual({"native-record-code":code,"native-record-name":name},
                         {w["role"]:w["value"] for w in v["terminalWitnesses"]})
        for mutate in (
            lambda q: q["proof"].update(separateReopenWitnesses=1),
            lambda q: q["proof"].update(negativeHoverFocusDidNotProduceResult=False),
            lambda q: q["surface"].update(scope="in_session"),
            lambda q: q["surface"].pop("nativeCodeROI"),
            lambda q: q["surface"].update(nativeCodeROI=q["surface"]["nativeNameROI"]),
            lambda q: q["surface"].update(nativeNamePixels=31),
            lambda q: q["surface"].update(afterSig=_sig(key,1,True)),
            lambda q: q["surface"]["before"].update(present=0),
            lambda q: q["actions"][0].update(probe="DEMO-087"),
            lambda q: q["actions"][0].update(nativeControlROI=[.675,.6,.05,.022]),
            lambda q: q.update(visibleResult="Sample permanently saved and shared"),
        ):
            bad=copy.deepcopy(s);mutate(bad)
            self.assertIsNone(qualify(bad,c))

    def test_native_svg_requires_both_original_painted_results(self):
        from tools.native_svg_series import OP,PROBE
        from tools.native_svg_series_proof import KIND,SCOPE
        s,c=example()
        label=[.25,.62,.08,.03];stroke=[.45,.62,.19,.026];roi=[.445,.62,.51,.05]
        s.update(resultKind=KIND,resultROI=roi,resultIsLiteralText=False,visibleResult="One named SVG series added")
        s["actions"]=[dict(op=OP,probe=PROBE,atSec=.9,nativeControlROI=s["control"],setupOnly=False)]
        s["surface"]=dict(kind=KIND,scope=SCOPE,beforeSig="1"*64,afterSig="2"*64,key="svg-series:abc",
            ownerKey="0",svgKey="0/2",buttonKey="0/1",labelHash="3"*64,probe=PROBE,captionLiteral=False,
            literalText=False,persistenceProved=False,value=s["visibleResult"],resultROI=roi,labelROI=label,strokeROI=stroke,
            strokeInkROI=[.45,.62,.19,.01],
            nativePaintedSeries=True,hoverUnchanged=True,beforeCount=4,afterCount=5,
            independentReplays=2,nativeLabelPixels=56,nativeStrokePixels=78)
        contract=qualify(s,c)
        self.assertIsNotNone(contract)
        self.assertEqual({x["role"] for x in contract["terminalWitnesses"]},{"svg-series-name","svg-series-painted-trace"})
        self.assertTrue(matches_contract(s,c,contract))
        from backend.product_brief import relate
        research=relate({"documentedPosition":""},[s],complete_one=True,single_contract=contract)
        self.assertEqual(5,research["verifiedWorkflow"][0]["observedSVGSeries"]["afterCount"])
        bad_contract=copy.deepcopy(contract);bad_contract["terminalWitnesses"].pop()
        with self.assertRaises(ValueError):
            relate({"documentedPosition":""},[s],complete_one=True,single_contract=bad_contract)
        for change in (
            lambda d:d["surface"].update(nativeStrokePixels=5),
            lambda d:d["surface"].update(nativeLabelPixels=0),
            lambda d:d["surface"].update(persistenceProved=True),
            lambda d:d["surface"].update(hoverUnchanged=False),
            lambda d:d["surface"].update(labelROI=stroke),
            lambda d:d["surface"].update(strokeInkROI=[.45,.44,.19,.01]),
        ):
            a=copy.deepcopy(s);change(a);self.assertIsNone(qualify(a,c))

    def test_named_container_allows_only_proved_overview_to_input_screen_reuse(self):
        from tools.nested_record_proof import SCOPE
        s,c=example()
        v="Measure the display shelf";owner="0/1/0";h="e"*64
        s.update(resultKind="native-persisted-record",visibleResult=v)
        s["surface"]=dict(kind=s["resultKind"],scope=SCOPE,ownerKey=owner,titleHash=h,
                          key="nested:"+owner+":"+h[:18],literalText=True,value=v,
                          beforeSig="1"*64,afterSig="2"*64,beforeCount=0,afterCount=1,
                          independentReplays=2,separateReopenWitnesses=2,nativeExactTitle=True,
                          persistedAfterIndependentReopens=True,negativeNoCommit=True,syntheticTitle=True,
                          nativeSingleListItem=True,resultROI=s["resultROI"])
        s["proof"]["separateReopenWitnesses"]=2
        shared=[.43,.34,.11,.04]
        s["actions"]=[
            dict(op="click",probe="",atSec=.18,nativeControlROI=shared,setupOnly=True,nativeViewPhase="original-collection-overview"),
            dict(op="click",probe="",atSec=.35,nativeControlROI=[.51,.81,.22,.07],setupOnly=True,nativeViewPhase="native-new-container-dialog"),
            dict(op="fill",probe=v,atSec=.59,nativeControlROI=shared,setupOnly=True,nativeViewPhase="verified-new-collection"),
            dict(op="click",probe="",atSec=.9,nativeControlROI=s["control"],setupOnly=False,nativeViewPhase="verified-new-collection"),
        ]
        contract=qualify(s,c)
        self.assertIsNotNone(contract)
        self.assertTrue(matches_contract(s,c,contract))
        for alter in (
            lambda r:r["actions"][2].update(nativeViewPhase="original-collection-overview"),
            lambda r:r["actions"][0].pop("nativeViewPhase"),
            lambda r:r["actions"][1].update(nativeControlROI=shared),
            lambda r:r["actions"][-1].update(nativeControlROI=shared),
            lambda r:r["proof"].update(separateReopenWitnesses=1),
            lambda r:r["surface"].update(scope="same-local-owner-record-reopened/v1"),
        ):
            q=copy.deepcopy(s);alter(q)
            self.assertIsNone(qualify(q,c))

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


    def test_same_mode_button_needs_three_native_phases_and_format_witness(self):
        from tools.native_rich_heading_proof import KIND,OP,PROBE,SCOPE,SAMPLE
        s,c=example()
        s.update(resultKind=KIND,visibleResult=SAMPLE)
        s["surface"]=dict(kind=KIND,scope=SCOPE,probe=PROBE,key="semantic:section-heading",
            toggleKey="id:editing-mode",beforeSig="1"*64,afterSig="2"*64,contextSha256="3"*64,
            structureSha256="4"*64,heading=SAMPLE,value=SAMPLE,originalHeading="Opening note",
            resultROI=s["resultROI"],contextROI=[.70,.69,.13,.024],literalText=True,
            editingActivationVerified=True,viewerModeConfirmed=True,modeOnlyControlKeptTitle=True,
            originalHeadingIdentityKept=True,originalStructureKept=True,savesClaimed=False,
            persistenceProved=False,independentPreviewSessions=2)
        s["actions"][0].update(op="click",probe="",nativeControlROI=s["control"])
        s["actions"][1]["probe"]=SAMPLE
        s["actions"][-1].update(op=OP,probe=PROBE)
        q=qualify(s,c)
        self.assertEqual([1,2,3],q["nativeFrameIndices"])
        self.assertEqual("native-preserved-heading-format",q["terminalWitnesses"][0]["role"])
        a,b=copy.deepcopy(s),copy.deepcopy(c)
        a["actions"][0]["nativeControlROI"]=[.96,.96,.044,.039]
        a["actions"][2]["nativeControlROI"]=a["control"]=[.953,.90,.058,.039]
        self.assertIsNotNone(qualify(a,b))
        a["actions"][2]["nativeControlROI"]=a["control"]=[.953,.79,.058,.039]
        self.assertIsNone(qualify(a,b))
        for modify in (
            lambda a,b:a["surface"].update(originalStructureKept=False),
            lambda a,b:a["surface"].update(contextROI=a["surface"]["resultROI"]),
            lambda a,b:a["surface"].pop("structureSha256"),
            lambda a,b:a["actions"][0].update(nativeControlROI=[.52,.19,.18,.035]),
            lambda a,b:b.update(seconds=[0.,.61,.72,1.15,1.61,2.]),
            lambda a,b:b.update(seconds=[0.,.35,.50,1.15,1.61,2.]),
        ):
            a,b=copy.deepcopy(s),copy.deepcopy(c);modify(a,b)
            self.assertIsNone(qualify(a,b))

    def test_readonly_preview_requires_edit_and_two_native_clocks(self):
        from tools.native_document_title_proof import KIND,OP,PROBE,SAMPLE,SCOPE
        s,c=example()
        s.update(resultKind=KIND,visibleResult=SAMPLE)
        s["surface"]=dict(kind=KIND,scope=SCOPE,probe=PROBE,key="semantic:main-h1",
            toggleKey="semantic:edit-preview-toggle", beforeSig="1"*64,afterSig="2"*64,
            contextSha256="3"*64,heading=SAMPLE,value=SAMPLE,originalHeading="Untitled document",
            resultROI=s["resultROI"],contextROI=[.70,.69,.13,.024],literalText=True,
            viewerModeConfirmed=True,modeOnlyControlKeptTitle=True,originalHeadingIdentityKept=True,
            savesClaimed=False,persistenceProved=False,independentPreviewSessions=2)
        del s["actions"][1]
        s["actions"][0]["probe"]=SAMPLE
        s["actions"][-1].update(op=OP,probe=PROBE)
        contract=qualify(s,c)
        self.assertEqual(contract["viewKind"],"edit-to-read-only-preview")
        self.assertEqual(contract["actionIndices"],[0,1])
        self.assertEqual(contract["terminalWitnesses"][0]["roi"],s["surface"]["contextROI"])
        for change in (
            lambda a,b: a["surface"].pop("contextROI"),
            lambda a,b: a["surface"].update(contextROI=a["surface"]["resultROI"]),
            lambda a,b: a["surface"].update(savesClaimed=True),
            lambda a,b: a["surface"].update(viewerModeConfirmed=False),
            lambda a,b: a["actions"][0].update(probe="not the bounded test content"),
            lambda a,b: b.update(seconds=[0.,.95,1.,1.15,1.61,2.]),
        ):
            a,b=copy.deepcopy(s),copy.deepcopy(c);change(a,b)
            self.assertIsNone(qualify(a,b))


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


    def test_typed_true_single_actions_no_invented_setup(self):
        s,c=example()
        c['seconds']=[0.,1.1,1.2,1.62,1.8,2.]  # No native setup before action.
        s['actions']=[dict(op='palette_step',probe='palette:generate',atSec=.9,nativeControlROI=s['control'],setupOnly=False)]
        box=[.72,.60,.42,.35]; label=[.72,.72,.34,.028]; colors=[.72,.53,.34,.075]
        s.update(resultKind='native-palette',resultIsLiteralText=False,visibleResult='New native colors generated',resultROI=box)
        s['surface']=dict(kind='native-palette',key='id:palette',scope='native-palette/v1',probe='palette:generate',
                          beforeSig='1'*64,afterSig='2'*64,claimSig='3'*64,beforeClaimSig='4'*64,claimStateSig='4'*64,
                          literalText=False,persistenceProved=False,beforeCount=3,count=3,resultROI=box,
                          colorROI=colors,labelROI=label,observedNativeColors=['#123456','#afd123','#12cdac'],
                          allNativeHexLabelsIndependentlyPainted=True)
        s['surface']['swatchWitnesses']=[dict(hex=h,colorROI=[x,.53,.08,.055],labelROI=[x,.72,.055,.021])
                                         for x,h in zip((.61,.72,.83),s['surface']['observedNativeColors'])]
        q=qualify(s,c)
        self.assertEqual(q['viewKind'],'single-native-action')
        self.assertEqual(q['actionIndices'],[0])
        self.assertEqual(len(q['nativeFrameIndices']),3)
        self.assertTrue(any(s['actionSec']<c['seconds'][k]<s['firstResultSec'] for k in q['nativeFrameIndices']))
        self.assertTrue(matches_contract(s,c,q))
        for mutate in (
            lambda x:x['surface'].pop('labelROI'),
            lambda x:x['surface'].update(colorROI=x['surface']['labelROI']),
            lambda x:x['surface'].update(observedNativeColors=['#123456']*3),
            lambda x:x['surface'].update(allNativeHexLabelsIndependentlyPainted=False),
            lambda x:x['surface']['swatchWitnesses'].pop(),
            lambda x:x['surface'].update(count=4),
            lambda x:x['actions'][0].update(probe='palette:resize'),
        ):
            m=copy.deepcopy(s);mutate(m)
            self.assertIsNone(qualify(m,c))
        later=dict(c,seconds=[0.,1.50,1.55,1.6,1.8,2.])
        self.assertIsNone(qualify(s,later))

        s.update(resultKind='native-text-metrics',resultIsLiteralText=True,visibleResult='4',resultROI=[.50,.50,.014,.03])
        s['actions'][0].update(op='text_metrics_step',probe='text-metrics:first')
        s['surface']=dict(kind='native-text-metrics',key='id:metrics',scope='native-text-metrics/v1',
                          probe='text-metrics:first',proofKind='native-word-and-character-glyphs',
                          beforeSig='1'*64,afterSig='2'*64,persistenceProved=False,literalText=True,
                          value='4',inputKey='id:input',resultKey='id:words',labelKey='id:words-label',resultLabel='Words',
                          metricValues={'words':'4','characters':'24'},metricLabels={'words':'Words','characters':'Characters'},
                          metricROIs={'words':s['resultROI'],'characters':[.70,.50,.021,.03]},
                          metricLabelROIs={'words':[.50,.455,.06,.025],'characters':[.70,.455,.09,.025]},
                          resultROI=s['resultROI'],labelROI=[.50,.455,.06,.025])
        q=qualify(s,c)
        self.assertEqual([(w['role'],w['value']) for w in q['terminalWitnesses']],
                         [('words-label',''),('characters-value','24'),('characters-label','')])
        for mutate in (
            lambda x:x['surface']['metricLabelROIs'].pop('characters'),
            lambda x:x['surface']['metricValues'].update(characters='23'),
            lambda x:x['surface']['metricROIs'].update(characters=x['resultROI']),
            lambda x:x['surface'].update(beforeSig=x['surface']['afterSig']),
            lambda x:x['actions'][0].update(probe='text-metrics:contrast'),
        ):
            m=copy.deepcopy(s);mutate(m)
            self.assertIsNone(qualify(m,c))


if __name__ == "__main__":
    unittest.main()
