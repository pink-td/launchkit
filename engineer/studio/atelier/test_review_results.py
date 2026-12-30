from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from review_results import SCORES,summarize
from source import save,sha


class AnonymousReview(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.folder=self.base/"trial"
        self.folder.mkdir()
        self.key={}
        for i,tag in enumerate(("locked","advance")):
            token=str(i)*16
            movie=self.folder/(token+".mp4")
            movie.write_bytes(tag.encode())
            self.key[token]=dict(project="p",revision=tag,sha=sha(movie))
        save(self.base/"trial-key.json",self.key)
        self.row=dict(versions=list(reversed(self.key)),preference="A",notes="A 0.5s",
                      scores={x:dict.fromkeys(SCORES) for x in "AB"})
        self.file=self.base/"answer.json"

    def report(self):
        save(self.file,{"0-picture":self.row})
        return summarize(self.folder,[self.file])

    def test_random_order_missing_ratings_and_duplicate(self):
        self.row["scores"]["A"]["交互"]=4
        result=self.report()
        self.assertFalse(result["approved"])
        self.assertEqual(result["rounds"][0]["preference"],"advance")
        self.assertEqual(result["scores"],[dict(project="p",version="advance",metric="交互",n=1,median=4)])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            summarize(self.folder,[self.file,self.file])

    def test_wrong_revision_invalid_scores_and_changed_copy(self):
        for v in (0,6,True,3.2):
            self.row["scores"]["B"]["文字"]=v
            with self.assertRaisesRegex(ValueError,"invalid score"):
                self.report()
        self.row["scores"]["B"]["文字"]=None
        self.row["versions"][0]="unknown"
        with self.assertRaisesRegex(ValueError,"unknown versions"):
            self.report()
        next(self.folder.glob("*.mp4")).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"media changed"):
            self.report()
