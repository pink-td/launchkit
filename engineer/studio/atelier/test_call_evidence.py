from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from hub import sha,digest
from scope_plan import validate,ROUTES
from disclosure import disclose
import call_evidence as ce


class Invocation(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src=Path(tmp.name)/"source"
        self.src.write_bytes(b"input")
        self.spec=dict(entry="tools/sort.py",runtime="python",positive=dict(args=["2"]),
                       negative=dict(args=["bad"]))
        self.good=dict(version="v",entryHash="h",before=None,after=None,status=0,stdout="2",stderr="")
        self.pair=dict(positive=self.good,negative=dict(self.good,status=1,stderr="invalid",stdout=""))
        self.order=dict(requests=["sort"],layers=[],routes=[],source={})
        record=dict(source=sha(self.src),order=digest(self.order),spec=self.spec,cases=self.pair,
                    runner=sha(ce.HERE/"call_guest.py"))
        self.proof=dict(record,ref=digest(record))

    def test_scope_is_explicit_and_bounded(self):
        choice=dict(scale="invocation",order=["A"],runtime=ROUTES["A"],invocation=self.spec,
                    reason="isolated file",alternative="no UI")
        validate(choice,{})
        source=dict(self.spec,entry="src/transform.js",runtime="node",module="decode")
        canonical=ce.normalize(source)
        self.assertEqual(canonical["runtime"],"module")
        self.assertEqual(canonical["export"],"decode")
        self.assertNotIn("export",source)
        for name in ("a.js","../script","fn()","a b",False):
            with self.assertRaises(ValueError):
                ce.normalize(dict(source,module=name))
        for changes in (dict(order=["A","B"]),dict(invocation=None)):
            with self.assertRaises(ValueError):
                validate(dict(choice,**changes),{})
        for bad in (dict(entry="../unsafe.py"),dict(entry="/outside.py"),dict(entry="a;test.py"),
                    dict(output="data/../x"),dict(command="extra"),dict(runtime="shell"),
                    dict(positive=self.spec["negative"]),dict(negative=dict(args=[123]))):
            with self.assertRaises(ValueError):
                ce.validate(dict(self.spec,**bad))

    def test_failed_negative_and_stale_inputs(self):
        ce.verify(self.proof,sha(self.src),self.order)
        for change in (dict(status=0),dict(after=dict(exists=True)),dict(version="other"),
                       dict(entryHash="other"),dict(status=-9)):
            with self.assertRaises(ValueError):
                ce.check_pair(dict(self.pair,negative=dict(self.pair["negative"],**change)))
        with self.assertRaises(ValueError):
            ce.verify(self.proof,sha(self.src),dict(self.order,layers=["other"]))
        self.good["stdout"]="changed"
        with self.assertRaises(ValueError):
            ce.verify(self.proof,sha(self.src))

    def test_scene_and_export_cannot_claim_screen_recording(self):
        summary=ce.summary(self.proof)
        data=dict(take=dict(mode="invocation",sourceHash=sha(self.src),invocation=self.proof),
                  inspection=dict(usable=[],invocation=summary),assets=dict(events=[]),
                  story=dict(requests=["sort"]),design=dict(capture=[]),scout=dict(routes=[]),
                  repository=dict(hash=sha(self.src)),understanding={})
        t=SimpleNamespace(src=self.src,snapshot=data.get)
        plan=dict(scenes=[dict(id=0,events=[],start=0,end=60)])
        with self.assertRaises(ValueError):
            ce.bind(plan,dict(scenes=[dict(observation="negative")]),summary)
        ce.bind(plan,dict(scenes=[dict(observation="positive")]),summary)
        shots=[dict(scene=0)]
        report=disclose(t,plan,shots,[])
        self.assertEqual(report["evidenceKind"],"nonUI")
        self.assertEqual(report["path"],"C")
        self.assertEqual(shots[0]["provenance"]["nonUI"]["ref"],self.proof["ref"])
        with self.assertRaises(ValueError):
            disclose(t,plan,shots,[dict(i=0,used=True,media=0,marks=[])])
        plan["scenes"][0]["observedCall"]["entry"]="other.py"
        with self.assertRaises(ValueError):
            disclose(t,plan,shots,[])
