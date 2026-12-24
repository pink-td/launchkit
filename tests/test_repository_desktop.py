"""Desktop entry model: no repository execution, browser, or clipboard."""
from unittest import TestCase
from time import monotonic, sleep
import tkinter as tk

from tools.repository_desktop import RepositoryDesktop, fixed_source_summary


class DesktopReceipt(TestCase):
    def test_source_brief_stays_linked_to_the_real_failed_task(self):
        rev="a"*40
        archive="b"*64
        did="diag-"+"c"*18
        tree=f"https://github.com/sample/public-app/tree/{rev}"
        path=f"https://github.com/sample/public-app/blob/{rev}/README.md"
        summary={"schema":"studio/source-recovery-brief/v1","diagnosis":did,"repo":"sample/public-app",
                 "revision":rev,"stage":"result","reason":"no_repeatable_visible_business_result",
                 "sourceUrl":tree,"archiveCoverage":"verified-archive","archiveSha256":archive,
                 "nativeResultVerified":False,"releaseApproved":False,"filmPass":False,
                 "sources":[{"member":"README.md","url":path}]}
        d={"repo":"sample/public-app","id":did,"revision":rev,"archiveSha256":archive,
           "stage":summary["stage"],"reason":summary["reason"],
           "automaticRecovery":{"sourceBrief":summary}}
        self.assertIn(path,fixed_source_summary(d))
        self.assertEqual(fixed_source_summary(dict(d,archiveSha256="d"*64)),[])
        self.assertEqual(fixed_source_summary(dict(d,id="diag-"+"e"*18)),[])
        external=dict(summary,sources=[{"member":"README.md","url":"https://outside.invalid/script"}])
        self.assertNotIn("https://outside.invalid/script",
                         fixed_source_summary(dict(d,automaticRecovery={"sourceBrief":external})))

    def test_actual_button_keeps_stage_failures_distinct(self):
        try:w=tk.Tk()
        except tk.TclError:self.skipTest("No native Tk display")
        w.withdraw()
        try:
            calls=[]
            def simulate(url,branch,progress):
                calls.append((url,branch))
                progress({"stage":"pin","status":"working","id":"diag-"+"c"*18})
                return {"id":"diag-"+"c"*18,"stage":"action","status":"failed","kind":"no-film",
                    "repo":"sample/public-app","revision":"a"*40,"reason":"no_supported_safe_native_action"}
            ui=RepositoryDesktop(w,runner=simulate)
            ui.url.set("https://github.com/sample/public-app")
            ui.button.invoke()
            timeout=monotonic()+3
            while ui.final is None and ui.last_error is None and monotonic()<timeout:
                w.update()
                sleep(.025)
            self.assertEqual(len(calls),1)
            self.assertEqual(ui.final["kind"],"no-film")
            self.assertEqual(ui.final["stage"],"action")
            self.assertIn("\u672a\u751f\u6210\u5f71\u7247",ui.result.get("1.0","end"))
            self.assertEqual(set(ui.order),{"pin","action"})
            self.assertTrue(all(ui.ledger.item(key,"values")[1] not in ("正在处理","已登记") for key in ui.order.values()))
            self.assertEqual(str(ui.reveal["state"]),"disabled")
        finally:w.destroy()
