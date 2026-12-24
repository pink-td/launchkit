import copy
import unittest
from unittest.mock import patch

from backend import capture_versions as V
from tools import preview_contract as P


def facts():
    g,n=V._RELEASED_V2_BEFORE_ENTRY_LINK
    ident=dict(repo="example-lab/synthetic-receipt",revision="a"*40,archiveSha256="b"*64)
    did="diag-"+18*"c"
    file_sha="d"*64
    seed_sha="e"*64
    entry="browser/index.html"

    def observed(nonce):
        url=P.ORIGIN+"/"+entry
        return P.health(entry,current_url=url,response_url=url,status=200,served=True,
                        viewport_ready=True,document_checked=True,document_stamp=nonce*24)
    cases=[dict(previewHealth=observed(nonce),previewSettled=observed(nonce)) for nonce in "123"]
    bound=P.bind_replays(entry,*cases)
    h=observed("4")
    trial=dict(schema="launchkit.offline_trial/v1",status="verified",offline=True,filmPass=False,
               runId=did,previewContract=P.CONTRACT,runnerSha256=g,
               browser=dict(sandboxRequested=True,offlineRouting=True),
               chosenEvidence=dict(entry=entry,takeIds=[0]),runs=[dict(
                   entry=entry,previewHealth=h,attempts=[dict(stage="verified",
                   reason="repeatable_visible_result",take=0)])],
               evidence=[dict(id=0,file="take00.clip",sha256=seed_sha,entry=entry,previewReplay=bound)],**ident)
    proof=dict(schema="launchkit.narrative_capture/v1",status="verified",sameSession=True,filmPass=False,
               id=did,previewContract=P.CONTRACT,trialRunnerSha256=g,narrativeRunnerSha256=n,trialSha256=file_sha,
               seedEntry=entry,seedTakeIndex=0,seedTakeSha256=seed_sha,**ident)
    parent=dict(schema="studio/public-github-diagnosis/v1",sourceClass="synthetic-local-fixture",id=did,
                filmPass=False,singleActionVerified=True,runnerSha256=g,receiptSha256=file_sha,
                previewHealth=h|{"archiveSha256":ident["archiveSha256"]},**ident)
    return g,n,dict(trial=trial,proof=proof,parent=parent,trial_sha=file_sha)


class CaptureVersionTests(unittest.TestCase):
    def test_released_pair_requires_exact_complete_bound_v2_receipts(self):
        g,n,records=facts()
        with patch.object(V.E,"sha",return_value="a"*64):
            self.assertIsNone(V.recognized(g,n))
            self.assertIsNone(V.recognized(g,"3"*64,**records))
            self.assertEqual(V.recognized(g,n,**records),"released-v2-before-entry-link")

    def test_false_pairs_and_unbound_fields_are_never_promoted(self):
        def mutate(data,case):
            t,p,parent=(data[k] for k in ("trial","proof","parent"))
            if case=="v1":t["previewContract"]=P.LEGACY
            if case=="no contract":del t["previewContract"]
            if case=="no winner":del t["chosenEvidence"]
            if case=="wrong seed":p["seedTakeIndex"]=1
            if case=="bool seed":p["seedTakeIndex"]=True
            if case=="wrong entry":p["seedEntry"]="unrelated.html"
            if case=="wrong seed file":t["evidence"][0]["file"]="take01.clip"
            if case=="wrong seed hash":p["seedTakeSha256"]="9"*64
            if case=="proof v1":p["previewContract"]=P.LEGACY
            if case=="no negative replay":del t["evidence"][0]["previewReplay"]["documentStamps"]["negative"]
            if case=="replay duplicate":
                stamps=t["evidence"][0]["previewReplay"]["documentStamps"]
                stamps["replay"]=stamps["positive"]
            if case=="wrong proof digest":p["trialSha256"]="9"*64
            if case=="wrong actual trial":data["trial_sha"]="9"*64
            if case=="wrong parent digest":parent["receiptSha256"]="9"*64
            if case=="wrong worker":t["runnerSha256"]="9"*64
            if case=="wrong diagnosis parent":parent["id"]="diag-"+18*"d"
            if case=="wrong diagnosis proof":p["id"]="diag-"+18*"d"
            if case=="wrong repo":p["repo"]="example-lab/other"
            if case=="wrong revision":parent["revision"]="9"*40
            if case=="wrong archive":p["archiveSha256"]="9"*64
            if case=="unverified source":parent["singleActionVerified"]=False
            if case=="marked commercial":p["filmPass"]=True
            if case=="wrong parent preview":parent["previewHealth"]["entry"]="wrong.html"
        cases=("v1","no contract","no winner","wrong seed","bool seed","wrong entry",
               "wrong seed file","wrong seed hash","proof v1","no negative replay",
               "replay duplicate","wrong proof digest","wrong actual trial","wrong parent digest",
               "wrong worker","wrong diagnosis parent","wrong diagnosis proof","wrong repo",
               "wrong revision","wrong archive","unverified source","marked commercial","wrong parent preview")
        g,n,records=facts()
        with patch.object(V.E,"sha",return_value="0"*64):
            for case in cases:
                with self.subTest(case=case):
                    d=copy.deepcopy(records)
                    mutate(d,case)
                    self.assertIsNone(V.recognized(g,n,**d))

    def test_known_released_delivery_pair_is_limited_to_completed_native_public_proof(self):
        _,_,d=facts()
        g,n=V._RELEASED_V2_ENTRY_LOCKED_DELIVERY
        t,p,parent=(d[k] for k in ("trial","proof","parent"))
        t["runnerSha256"]=g
        p.update(trialRunnerSha256=g,narrativeRunnerSha256=n,clip={"sha256":"6"*64})
        parent.update(runnerSha256=g,sourceClass="public-github",filmPass=True,status="candidate",
                      stage="delivery",nativeCandidate="7"*16,archiveName=parent["archiveSha256"]+".zip",
                      officialSource=f"https://codeload.github.com/{t['repo']}/zip/{t['revision']}")
        with patch.object(V.E,"sha",return_value="0"*64):
            self.assertEqual(V.recognized(g,n,**d),V.DELIVERED_V2)
            for key,changes in (
                ("parent",{"sourceClass":"synthetic-local-fixture"}),
                ("parent",{"status":"staged","filmPass":False}),
                ("parent",{"archiveName":"a-different-source.zip"}),
                ("proof",{"clip":"false clip"}),
                ("proof",{"selectedEntry":"different-entry.html"}),
            ):
                changed=copy.deepcopy(d)
                changed[key].update(changes)
                self.assertIsNone(V.recognized(g,n,**changed))
            self.assertIsNone(V.recognized(g,"8"*64,**d))

    def test_recent_public_pair_cannot_promote_an_incomplete_or_moved_capture(self):
        _,_,d=facts()
        g,n=V._RELEASED_V2_VERIFIED_SEED_DELIVERY
        t,p,parent=(d[k] for k in ("trial","proof","parent"))
        t["runnerSha256"]=g
        p.update(trialRunnerSha256=g,narrativeRunnerSha256=n,clip={"sha256":"6"*64})
        parent.update(runnerSha256=g,sourceClass="public-github",filmPass=True,status="candidate",
                      stage="delivery",nativeCandidate="7"*16,archiveName=parent["archiveSha256"]+".zip",
                      officialSource=f"https://codeload.github.com/{t['repo']}/zip/{t['revision']}")
        with patch.object(V.E,"sha",return_value="0"*64):
            self.assertEqual(V.recognized(g,n,**d),V.DELIVERED_V2)
            self.assertIsNone(V.recognized(g,V._RELEASED_V2_ENTRY_LOCKED_DELIVERY[1],**d))
            for k,v in (("stage","capture"),("nativeCandidate",None),("officialSource","https://elsewhere.invalid")):
                forged=copy.deepcopy(d)
                forged["parent"][k]=v
                self.assertIsNone(V.recognized(g,n,**forged))

    def test_current_and_existing_frozen_compatibility_unchanged(self):
        g="8"*64;n="9"*64
        with patch.object(V.E,"sha",side_effect=[g,n]):
            self.assertEqual(V.recognized(g,n),"current")
        f,g,n,z=V.FROZEN["af1"]
        inventory={"sources":{"tools/offline_trial.py":g,"tools/narrative_capture.py":n}}
        with patch.object(V.E,"sha",side_effect=["0"*64,z]), \
             patch.object(V.E,"read",return_value=dict(fingerprint=f,inventory=inventory)):
            self.assertEqual(V.recognized(g,n),"af1")
