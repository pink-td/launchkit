import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import service
from review_audio import alternative, sha


class FeedbackTests(TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        registry=patch.object(service,"REG",self.root/"registry.db")
        registry.start()
        self.addCleanup(registry.stop)
        for tag in "AB":
            (self.root/("master"+tag+".wav")).write_bytes(tag.encode())
        self.audit=dict(sha="old",media=dict(master=sha(self.root/"masterA.wav")))
        with service.connect() as db:
            db.execute("insert into feedback values(1,'one',2.125,'v1','feedback',1,'open')")

    def test_distinct_master_and_project_scope(self):
        self.assertEqual(alternative(self.root,self.audit),"B")
        (self.root/"masterB.wav").write_bytes(b"A")
        self.assertIsNone(alternative(self.root,self.audit))
        with self.assertRaises(service.HTTPException) as err:
            service.feedback_item("other",1)
        self.assertEqual(err.exception.status_code,404)

    def test_stale_feedback_cannot_create_another_edit(self):
        with patch.object(service,"current_review",side_effect=service.HTTPException(409)), \
             patch("review_audio.compare") as compare:
            with self.assertRaises(service.HTTPException):
                service.compare_score("one",1)
            compare.assert_not_called()
        self.assertEqual(service.feedback_item("one",1)["status"],"open")

    def test_review_links_to_both_versions_once(self):
        def render(root,audit,tag,folder):
            folder.mkdir()
            target=folder/"comparison.mp4"
            target.write_bytes(b"new")
            return dict(source=audit["sha"],sha=sha(target),master=sha(root/"masterB.wav"))
        with patch.object(service,"current_review",return_value=(self.root,self.audit)), \
             patch("review_audio.compare",side_effect=render):
            report=service.compare_score("one",1)
            self.assertEqual(report["frame"],63)
            with self.assertRaises(service.HTTPException):
                service.compare_score("one",1)
            def review(version,revision):
                return service.review_comparison("one",1,version,revision,"rework")
            for v,r in [("old",report["sha"]),("v1","wrong")]:
                with self.assertRaises(service.HTTPException):
                    review(v,r)
            self.assertEqual(review("v1",report["sha"])["status"],"rework")
            with self.assertRaises(service.HTTPException):
                review("v1",report["sha"])
            path=service.comparison_file(self.root,1,report)
            path.write_bytes(b"replaced")
            with self.assertRaises(service.HTTPException):
                service.listen_comparison("one",1)
            self.assertEqual(json.loads(service.feedback_item("one",1)["payload"]),report)
