import copy
import unittest

from tools import preview_contract as P


ENTRY="app/index.html"
HASH="c"*64


def ready(entry=ENTRY, current=None, nonce=None, **override):
    url=P.ORIGIN+"/"+entry
    return P.health(entry,**{
        "response_url":url,"status":200,"current_url":current if current is not None else url,
        "served":True,"viewport_ready":True,"document_checked":True,"document_stamp":nonce,
        **override,
    })


def run(slot, *, entry=ENTRY):
    h=ready(entry,nonce=str(slot)*24)
    return {"previewHealth":h,"previewSettled":dict(h)}


def binding(entry=ENTRY):
    return P.bind_replays(entry,*[run(i,entry=entry) for i in (1,2,3)])


def trial(*, legacy=False):
    status=dict(stage="verified",reason="repeatable_visible_result",take=0)
    group={"entry":ENTRY,"previewHealth":ready(nonce=None if legacy else "f"*24),"attempts":[status]}
    report=dict(status="verified",archiveSha256=HASH,
                browser={"sandboxRequested":True,"offlineRouting":True},
                runs=[group],evidence=[{"id":0,"entry":ENTRY,"previewReplay":binding()}])
    if not legacy:
        report.update(previewContract=P.CONTRACT,chosenEvidence={"entry":ENTRY,"takeIds":[0]})
    return report


class ReadyPreviewTests(unittest.TestCase):
    def test_200_same_exact_doc_or_same_document_hash(self):
        url=P.ORIGIN+"/"+ENTRY
        self.assertTrue(P.same_document(ENTRY,url))
        self.assertEqual(ready(current=url+"#workspace",nonce="a"*24)["schema"],P.CONTRACT)
        for altered in (P.ORIGIN+"/banner.html",url+"?loading",url+"?",
                        "https://spoof@preview.invalid/"+ENTRY,
                        "https://preview.invalid:443/"+ENTRY, url+"\t",url+"#bad\n"):
            with self.subTest(altered=altered),self.assertRaisesRegex(ValueError,"current_document"):
                ready(current=altered,nonce="b"*24)
        with self.assertRaisesRegex(ValueError,"identity_mismatch"):
            ready(status=302)
        with self.assertRaisesRegex(ValueError,"workspace"):
            ready(viewport_ready=False)
        with self.assertRaisesRegex(ValueError,"invalid_document_stamp"):
            ready(nonce=123)

    def test_real_replay_contract_requires_all_final_same_doc_and_separate_identities(self):
        self.assertTrue(binding())
        n,a,b=run(1),run(2),run(3)
        a["previewSettled"]=ready(nonce="e"*24)
        self.assertIsNone(P.bind_replays(ENTRY,n,a,b))
        a=run(2)
        a["previewSettled"]=ready("banner.html",nonce="2"*24)
        self.assertIsNone(P.bind_replays(ENTRY,n,a,b))
        self.assertIsNone(P.bind_replays(ENTRY,n,run(1),b))
        del b["previewSettled"]
        self.assertIsNone(P.bind_replays(ENTRY,n,run(2),b))

    def test_winning_entry_and_evidence_match_despite_earlier_ready_scout(self):
        t=trial()
        t["runs"].insert(0,{"entry":"landing.html","previewHealth":ready("landing.html",nonce="a"*24)})
        self.assertEqual(P.selected(t,HASH,need_action=True),
                         {**t["runs"][1]["previewHealth"],"archiveSha256":HASH})

    def test_new_contract_fails_closed_on_mismatched_claims(self):
        for variant in ("missing","missing-marker","duplicate-group","wrong-winner","wrong-take",
                        "unknown-take","wrong-manual-entry","wrong-id","wrong-archive",
                        "duplicate-stamp","unstable-stage","bad-evidence-entry","verified-alternate"):
            with self.subTest(variant=variant):
                t=trial()
                if variant=="missing":del t["chosenEvidence"]
                if variant=="missing-marker":del t["previewContract"]
                if variant=="duplicate-group":t["runs"].append(copy.deepcopy(t["runs"][0]))
                if variant=="wrong-winner":t["chosenEvidence"]["entry"]="banner.html"
                if variant=="wrong-take":t["chosenEvidence"]["takeIds"]=[1]
                if variant=="unknown-take":t["chosenEvidence"]["takeIds"]=[0,1,2]
                if variant=="wrong-manual-entry":t["selectedEntry"]="banner.html"
                if variant=="wrong-id":t["evidence"][0]["id"]=1
                if variant=="wrong-archive":t["archiveSha256"]="d"*64
                if variant=="duplicate-stamp":t["evidence"][0]["previewReplay"]["documentStamps"]["replay"]="2"*24
                if variant=="unstable-stage":t["status"]="partial"
                if variant=="bad-evidence-entry":t["evidence"][0]["entry"]="banner.html"
                if variant=="verified-alternate":t["runs"].append(
                    {"entry":"banner.html","previewHealth":ready("banner.html",nonce="a"*24),
                     "attempts":[{"stage":"verified","reason":"repeatable_visible_result","take":1}]})
                self.assertIsNone(P.selected(t,HASH,need_action=True))

    def test_opened_document_is_not_action_verification(self):
        t=trial()
        t.update(status="failed",evidence=[])
        del t["chosenEvidence"]
        observe=t["runs"][0]
        observe.update(attempts=[],visibleNodes=24,eligiblePlans=0)
        self.assertIsNone(P.selected(t,HASH,need_action=True))
        self.assertEqual(P.observed_previews(t,HASH),dict(schema="studio/observed-preview/v1",
            archiveSha256=HASH,backendVerified=False,entries=[dict(entry=ENTRY,visibleNodes=24,eligiblePlans=0)]))
        self.assertIsNone(P.observed_previews(t,"a"*64))
        t["runs"].append(copy.deepcopy(observe))
        self.assertIsNone(P.observed_previews(t,HASH))

    def test_legacy_scout_does_not_become_an_exact_observation(self):
        t=trial(legacy=True)
        self.assertIsNone(P.observed_previews(t,HASH))
        t=trial()
        t["runs"][0]["previewHealth"]["backendVerified"]=True
        self.assertIsNone(P.observed_previews(t,HASH))

    def test_legacy_reads_only_unambiguous_existing_evidence(self):
        t=trial(legacy=True)
        self.assertEqual(P.selected(t,HASH,need_action=True)["schema"],P.LEGACY)
        alt={"entry":"banner.html","previewHealth":ready("banner.html"),
             "attempts":[{"stage":"verified","reason":"repeatable_visible_result","take":1}]}
        t["runs"].insert(0,alt)
        self.assertIsNone(P.selected(t,HASH,need_action=True))
        self.assertIsNone(P.selected(t,HASH))
