import unittest
from copy import deepcopy
import positioning


class Position(unittest.TestCase):
    def setUp(self):
        self.report = dict(sourceIndex=dict(repository="v1",claims=[
            dict(status="source_only",claim="offline edit",pending="observe"),
            dict(status="contested",claim="sync",pending="verify")]))
        self.option = dict(audience="authors",before="network loss",change="edit offline",
                           benefit="continue drafting",risk="local only",tradeoff="single result",sources=[0])
        self.data = dict(options=[self.option],recommendation=0,fit="auto",response="offline",rejected=[])

    def test_research_audience_is_advice_only_for_explicit_requests(self):
        report = dict(self.report, audience="RESEARCHER_ASSUMPTION")
        self.assertNotIn("RESEARCHER_ASSUMPTION", positioning.assignment(report, " "))
        self.assertIn("RESEARCHER_ASSUMPTION", positioning.assignment(report, "sync"))

    def test_basis_and_limits(self):
        positioning.validate(self.data,self.report,"")
        self.assertEqual(self.data["basis"]["claims"],["offline edit"])
        self.assertEqual(self.data["basis"]["verification"],"source_only")
        self.assertIn("sync",positioning.assignment(self.report,""))
        for refs in ([],[1],[False],[-1],[2]):
            with self.assertRaises(ValueError):
                self.option["sources"] = refs
                positioning.validate(self.data,self.report,"")

    def test_prompt_and_counterexamples(self):
        self.data.update(fit="unsupported")
        with self.assertRaises(ValueError):
            positioning.validate(self.data,self.report,"sync")
        self.data.update(rejected=["sync"])
        positioning.validate(self.data,self.report,"sync")
        with self.assertRaises(ValueError):
            positioning.validate(self.data,self.report,"")
        for change in (dict(benefit="节省 60%"),dict(risk=""),dict()):
            copy = deepcopy(self.data)
            copy["options"].append(dict(self.option,**change))
            with self.assertRaises(ValueError):
                positioning.validate(copy,self.report,"sync")
