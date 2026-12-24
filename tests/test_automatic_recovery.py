"""No network or foreign execution. Tests preserve the original outcome."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from backend.automatic_recovery import run
from tools.preview_contract import health, selected

DID="diag-"+"7"*18
CHILD="diag-"+"6"*18
SHA="1"*64
REV="d"*40
SRC=dict(schema="studio/public-github-diagnosis/v1",sourceClass="public-github",id=DID,
         repo="example-lab/desk",revision=REV,archiveSha256=SHA,stage="build",status="failed",
         reason="unbuilt_or_missing_script",filmPass=False,
         officialSource="https://codeload.github.com/example-lab/desk/zip/"+REV)


class RecoveryTest(unittest.TestCase):
    def raw(self, doc=SRC, **overrides):
        defaults=dict(report=Mock(),author=Mock(return_value=None),
                      discover=Mock(return_value=SimpleNamespace(receipt={"reason":"licensed_images_found"},assets=(1,2))),
                      renderer=Mock(return_value={"schema":"launchkit.editorial-fallback.v1","status":"documentary_candidate",
                           "did":DID,"repo":SRC["repo"],"revision":REV,"archiveSha256":SHA,"filmSha256":"3"*64,
                           "duration":10.0,"filmPass":False,"releaseApproved":False}))
        settings={**defaults, **overrides}
        result=run(doc,Path("source.zip"),**settings)
        return result,settings

    def author(self, **custom):
        return {**dict(parent=DID,id=CHILD,sourceClass="public-github",recoveryMode="author-browser-release",
                       firstPass=False,filmPass=False,repo=SRC["repo"],revision=REV,
                       status="author_candidate",nativeCandidate="8"*16,filmSha256="4"*64),**custom}

    def test_blocked_author_falls_through_and_preserves_original(self):
        snapshot=dict(SRC)
        outcome,m=self.raw(snapshot)
        self.assertEqual(snapshot,SRC)
        self.assertEqual(outcome["primaryReason"],SRC["reason"])
        self.assertEqual(outcome["authorPreview"]["status"],"unavailable")
        self.assertEqual(outcome["editorial"]["status"],"candidate")
        self.assertFalse(outcome["editorial"]["nativeResultVerified"])
        m["renderer"].assert_called_once()
        self.assertEqual(m["report"].call_count,4)

    def test_exact_author_has_priority_no_duplicate_documentary(self):
        result,m=self.raw(author=Mock(return_value=self.author()))
        self.assertEqual(result["authorPreview"]["status"],"candidate")
        self.assertFalse(result["authorPreview"]["sourceBuildReproduced"])
        m["discover"].assert_not_called()

    def test_wrong_commit_or_self_cycle_not_counted(self):
        for mutation in ({"revision":"e"*40},{"id":DID},{"parent":CHILD},{"filmPass":True}):
            result,m=self.raw(author=Mock(return_value=self.author(**mutation)))
            self.assertEqual(result["authorPreview"]["status"],"unavailable")
            m["discover"].assert_called_once()

    def test_private_fixture_missing_zip_or_native_pass_not_revisited(self):
        for mutation in ({"sourceClass":"synthetic-local-fixture"},{"officialSource":"fixture://local"},
                        {"archiveSha256":None},{"stage":"input"},{"stage":"download"},
                        {"status":"candidate"},{"status":"staged"},{"recoveryMode":"author-browser-release"}):
            result,m=self.raw({**SRC,**mutation})
            self.assertIsNone(result)
            m["author"].assert_not_called()
            m["discover"].assert_not_called()

    def material(self, **updates):
        return {**dict(schema="launchkit.editorial-material/v1",status="licensed_still",did=DID,
                      repo=SRC["repo"],revision=REV,archiveSha256=SHA,posterSha256="a"*64,
                      filmPass=False,nativeProof=False,releaseApproved=False,commerciallyApproved=False,
                      publicationReviewRequired=True),**updates}

    def test_result_stage_preserves_one_licensed_still_without_invoking_encoder(self):
        doc={**SRC,"stage":"result"}
        found=SimpleNamespace(receipt={"reason":"licensed_images_found"}, assets=(1,))
        p=Mock(return_value=self.material())
        result,m=self.raw(doc,discover=Mock(return_value=found), material_publisher=p)
        self.assertEqual(result["editorial"]["status"],"material")
        self.assertEqual(result["editorial"]["acceptedCount"],1)
        self.assertEqual(result["editorial"]["format"],"licensed_documentation_still")
        self.assertFalse(result["editorial"]["nativeResultVerified"])
        m["discover"].assert_called_once_with(Path("source.zip"),repo=doc["repo"],revision=REV,archive_sha256=SHA)
        p.assert_called_once_with(found,did=DID)
        m["author"].assert_not_called()
        m["renderer"].assert_not_called()

    def test_no_explicit_rights_never_publishes_a_still(self):
        found=SimpleNamespace(receipt={"reason":"no_explicitly_licensed_documentary_image",
                                      "potentialRasterWithoutScopedDeclaration":2},assets=())
        p=Mock()
        outcome,m=self.raw(discover=Mock(return_value=found),material_publisher=p)
        self.assertEqual(outcome["editorial"]["status"],"no-material")
        self.assertEqual(outcome["editorial"]["withheldUnclearScope"],2)
        m["renderer"].assert_not_called()
        p.assert_not_called()

    def test_duplicate_views_preserves_only_the_licensed_still_and_other_failures_dont_fallback(self):
        from backend.editorial_render import EditorialBlocked
        for code,status in (("editorial_needs_two_distinct_licensed_views","material"),(
                              "editorial_original_raster_mismatch","unavailable")):
            with self.subTest(code=code):
                p=Mock(return_value=self.material())
                result,_=self.raw(renderer=Mock(side_effect=EditorialBlocked(code)),material_publisher=p)
                self.assertEqual(result["editorial"]["status"],status)
                self.assertEqual(p.call_count,int(status=="material"))

    def test_material_requires_same_task_sha_and_negative_claims(self):
        found=SimpleNamespace(receipt={"reason":"licensed_images_found"}, assets=(1,))
        for mutation in ({"revision":"e"*40},{"did":CHILD},{"nativeProof":True},{"publicationReviewRequired":False}):
            with self.subTest(mutation=mutation):
                outcome,_=self.raw(discover=Mock(return_value=found),material_publisher=Mock(return_value=self.material(**mutation)))
                self.assertEqual(outcome["editorial"]["status"],"unavailable")

    def test_partial_verified_action_has_precedence_and_does_not_mark_full_film(self):
        doc={**SRC,"stage":"capture","singleActionVerified":True,"receiptSha256":"5"*64}
        clip=dict(schema="launchkit.partial-native-preview.v1",status="partial_action_stills",did=DID,
                  repo=SRC["repo"],revision=REV,archiveSha256=SHA,receiptSha256="5"*64,filmSha256="6"*64,
                  duration=10.0,nativeActionExcerptVerified=True,motionVerified=False,fullWorkflowVerified=False,
                  filmPass=False,releaseApproved=False)
        p=Mock(return_value=clip)
        result,m=self.raw(doc,partial_renderer=p)
        self.assertEqual(result["partialAction"]["status"],"candidate")
        self.assertEqual(result["partialAction"]["format"],"before_after_stills")
        self.assertFalse(result["partialAction"]["fullWorkflowVerified"])
        m["author"].assert_not_called()
        m["discover"].assert_not_called()
        p.assert_called_once_with(DID)
        clip["motionVerified"]=True
        result,m=self.raw(doc,partial_renderer=p)
        self.assertEqual(result["partialAction"]["status"],"unavailable")
        m["discover"].assert_called_once()

    def test_forged_editorial_identity_cannot_gain_candidate(self):
        result,m=self.raw(renderer=Mock(return_value={"did":CHILD,"filmPass":True}))
        self.assertEqual(result["editorial"]["status"],"unavailable")
        self.assertFalse(m["report"].call_args.args[0]["releaseApproved"])


class PreviewContractTest(unittest.TestCase):
    def ready(self, **kw):
        return health("public/café.html", **{**dict(response_url="https://preview.invalid/public/caf%C3%A9.html",
                  current_url="https://preview.invalid/public/caf%C3%A9.html#/desk",status=200,served=True,
                  viewport_ready=True,document_checked=True),**kw})

    def test_native_http_receipt_requires_exact_path_and_visible_document(self):
        h=self.ready()
        self.assertTrue(h["visibleWorkspace"])
        self.assertFalse(h["backendVerified"])
        for d in ({"status":404},{"served":False},{"viewport_ready":False},{"document_checked":False},
                  {"current_url":"https://outside.invalid/"},{"response_url":"https://preview.invalid/index.html"}):
            with self.assertRaises(ValueError):self.ready(**d)

    def test_action_must_belong_to_same_healthy_entry(self):
        h=self.ready()
        visual={"entry":h["entry"],"previewHealth":h,"attempts":[]}
        action={"entry":"other.html","attempts":[{"stage":"verified","reason":"repeatable_visible_result","take":0}]}
        gate={"archiveSha256":SHA,"browser":{"offlineRouting":True,"sandboxRequested":True},
              "runs":[visual,action]}
        self.assertIsNone(selected(gate,SHA,need_action=True))
        self.assertIsNotNone(selected(gate,SHA))
        visual["attempts"]=action["attempts"]
        self.assertIsNone(selected(gate,SHA,need_action=True))
        action["attempts"]=[]
        self.assertEqual(selected(gate,SHA,need_action=True)["entry"],h["entry"])
        self.assertIsNone(selected(gate,"2"*64,need_action=True))
