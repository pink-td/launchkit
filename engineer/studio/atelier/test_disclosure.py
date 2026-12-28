import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from disclosure import disclose
from hub import save, sha


class Disclosure(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)/"raw"
        folder.mkdir()
        self.recipe = folder/"recipe.json"
        save(self.recipe, dict(commands=[dict(command="npm start")]))
        self.take = dict(folder="raw", mode="exploration", requestedRoute="D",
            route=dict(path="D"), sourceHash="rev", recipeHash=sha(self.recipe))
        self.check = dict(path="D", entry="src/index.js")
        data = dict(take=self.take, inspection=dict(usable=[1], routeCheck=self.check),
            repository=dict(hash="rev"), understanding=dict(sourceIndex=[dict(path="README.md")]),
            assets=dict(events=[dict(id=1, op="click", changed=[1,2,3,4])]))
        self.t = SimpleNamespace(path=folder.parent, snapshot=data.get,
            files={"src/index.js","examples/page.html","README.md"})

    def report(self, media=(0,1)):
        plan = dict(scenes=[dict(id=0,start=0,end=2,events=[dict(id=1,begin=0,stop=2)]),
                            dict(id=1,start=2,end=3,events=[])])
        logs = [dict(i=i,used=True,media=j) for i,j in enumerate(media)]
        shots = [dict(scene=i) for i in range(2)]
        route = disclose(self.t,plan,shots,logs)
        self.assertEqual(shots[1]["provenance"]["path"],"C")
        self.assertEqual(shots[1]["provenance"]["sources"],["README.md"])
        return route, shots[0]["provenance"]

    def test_example_and_still(self):
        self.assertEqual(self.report()[1]["path"],"D")
        self.check["entry"] = "examples/page.html"
        self.assertEqual(self.report()[1]["path"],"C")
        self.take["route"]["path"] = self.check["path"] = "A"
        route, shot = self.report((2,2))
        self.assertEqual(route["paths"],["A","C"])
        self.assertEqual((shot["media"], shot["verifiedActions"]),("still",[]))
        self.assertEqual(shot["requested"],"D")
        self.take["sourceHash"] = "other"
        with self.assertRaises(ValueError):
            self.report()

    def test_fallback_to_simulated_service(self):
        save(self.recipe,dict(environment=dict(source="rev",app="original",seed="local")))
        self.take.update(mode="stateful", route=dict(path="B",proof=dict(readWriteRead=True)),
                         recipeHash=sha(self.recipe))
        route, shot = self.report()
        self.assertEqual(route["paths"],["B","C"])
        self.assertEqual((shot["requested"],shot["path"]),("D","B"))
        self.assertEqual(shot["verifiedActions"],[dict(id=1,op="click")])
        self.assertIn("模拟",shot["boundary"])
        save(self.recipe,{})
        self.assertEqual(self.report()[1]["path"],"C")
