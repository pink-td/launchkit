from unittest import TestCase

from tools.offline_trial import plans


def row(i, tag, kind, label, shell=""):
    return {"i":i,"id":"synthetic-"+str(i),"tag":tag,"type":kind,"label":label,
            "hint":"","form":False,"value":"","shellDisplay":shell,"opts":[]}


class ChromePlanning(TestCase):
    def test_explicit_shell_toggles_consume_neither_generic_probe_nor_combinations(self):
        for label in ("Toggle theme","Toggle dark mode","Switch theme"):
            theme=dict(row(0,"button","button",label,label),scopeKey="region:0")
            name=dict(row(1,"input","text","Sample name"),scopeKey="region:0")
            main=dict(row(2,"button","button","Calculate"),scopeKey="region:0")
            old=plans([dict(theme,shellDisplay=""),name,main])
            new=plans([theme,name,main])
            exercised=[s for p in old for s in p if s["row"]["i"]==0]
            if label.startswith("Toggle"):
                self.assertTrue(exercised)
                self.assertGreater(len(exercised),1)
            self.assertTrue(all(all(s["row"]["i"]!=0 for s in p) for p in new))
            self.assertTrue(any(p[-1]["row"]["i"]==2 for p in new))

    def test_compared_colors_and_app_local_controls_are_not_excluded(self):
        inside=row(0,"button","button","Toggle theme")
        product=row(1,"button","button","Calculate contrast", "Calculate contrast")
        generic=plans([inside,product])
        self.assertEqual({p[-1]["row"]["label"] for p in generic},{"Toggle theme","Calculate contrast"})
        visible=row(0,"button","button","Toggle theme settings","Toggle theme")
        self.assertTrue(plans([visible]))
