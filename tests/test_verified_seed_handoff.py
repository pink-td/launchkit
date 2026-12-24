import unittest
from copy import deepcopy
from tools.verified_seed_handoff import ROUTES, from_rows, handoff


def family(route):
    before={"id":"before",route.owner:"id:workspace"}
    plan=[{"op":route.op,"value":route.first,"row":before}]
    choice={"id":"after",route.owner:"id:workspace",route.phase:route.next}
    if route.subject:choice[route.subject]="stable:row"
    hint=from_rows(route,before,[choice])
    proof={"capture":"screencast_and_samples","surface":{"kind":route.proof_kind,
             route.proof_phase:route.first,"key":"id:workspace","beforeSig":"a"*64,"afterSig":"b"*64}}
    runs=[{"intercepted":{"served":1},"errors":{}} for _ in range(3)]
    for run in runs[1:]:
        run["nativeFollowupHint"]=hint
        run["intervalReceipt"]={"sameDocument":True,"rowKey":"stable:row"}
    return plan,proof,runs,choice


class HandoffTests(unittest.TestCase):
    def test_routes_only_move_capture_forward(self):
        for route in ROUTES:
            p,s,r,_=family(route)
            decision=handoff(p,s,r,False)
            self.assertEqual(decision["nextProbe"],route.next)
            self.assertIs(decision["filmVerified"],False)
            self.assertIsNone(handoff(p,s,r,True))

    def test_drop_unstable_discovery_no_motion_and_security_attempt(self):
        route=ROUTES[0]
        for case in ("wrong_subject","split_target","inactive_positive","same_as_control","no_stream",
                     "blocked_websocket","optional_asset_block","page_error","unchanged","wrong_phase","wrong_component"):
            p,s,r,c=family(route)
            if case=="wrong_subject":r[1]["intervalReceipt"]["rowKey"]="another:task"
            if case=="split_target":
                c["id"]="other-target"
                r[1]["nativeFollowupHint"]=from_rows(route,p[0]["row"],[c])
            if case=="inactive_positive":r[2].pop("nativeFollowupHint")
            if case=="same_as_control":r[0]["nativeFollowupHint"]=r[1]["nativeFollowupHint"]
            if case=="no_stream":s["capture"]="sampled_result"
            if case=="blocked_websocket":r[2]["intercepted"]["blocked_websocket"]=1
            if case=="optional_asset_block":r[0]["intercepted"]["blocked_image"]=1
            if case=="page_error":r[0]["errors"]["page_error"]=1
            if case=="unchanged":s["surface"]["afterSig"]=s["surface"]["beforeSig"]
            if case=="wrong_phase":s["surface"][route.proof_phase]=route.next
            if case=="wrong_component":s["surface"]["key"]="id:other"
            with self.subTest(case=case):
                self.assertIsNone(handoff(p,s,r,False))

    def test_no_ambiguous_unbound_or_reused_control(self):
        for route in ROUTES:
            p,_,_,candidate=family(route)
            before=p[0]["row"]
            self.assertIsNone(from_rows(route,before,[candidate,deepcopy(candidate)]))
            self.assertIsNone(from_rows(route,before,[dict(candidate,id=before["id"])]))
            self.assertIsNone(from_rows(route,before,[dict(candidate,**{route.owner:"id:adjacent"})]))

    def test_retained_title_needs_real_reopens_and_negative(self):
        _,s,r,_=family(ROUTES[0])
        p=[{"op":"record_create","value":"","row":{}}]
        s["surface"].update(kind="native-persisted-record",negativeNoCommit=True,
             persistedAfterIndependentReopens=True,independentReplays=2,nativeExactTitle=True)
        for case in (None,0,1,2):
            runs=deepcopy(r)
            for i in (1,2):runs[i]["recordRetained"]={"sameRecord":True}
            if case==0:runs[0]["recordRetained"]={"sameRecord":True}
            if case in (1,2):runs[case]["recordRetained"]=None
            decision=handoff(p,s,runs,False)
            if case is None:
                self.assertEqual(decision["strategy"],"retained-native-terminal")
                self.assertIs(decision["filmVerified"],False)
            else:self.assertIsNone(decision)


if __name__=="__main__":
    unittest.main()
