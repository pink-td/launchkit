"""Static linker rejection attribution does not alter admission or execute source."""
from types import SimpleNamespace
import unittest

from tools import browser_cjs
from tools import offline_react as R


class BrowserLinkRejectionTests(unittest.TestCase):
    def test_local_js_link_failure_names_the_fixed_file_without_showing_its_code(self):
        rejected=R.Unsupported("browser_module_static_link_analysis_rejected")
        returned=R._link_failure_at(rejected,"src/calculator.tsx","static browser module links")
        self.assertIs(returned,rejected)
        self.assertEqual(returned.reason,"browser_module_static_link_analysis_rejected")
        self.assertEqual(returned.blockAt,{"importer":"src/calculator.tsx","requested":"static browser module links"})

    def test_failed_nested_package_keeps_host_refusal_and_original_dependency_identity(self):
        pkg=SimpleNamespace(pin=SimpleNamespace(name="@fixture/example",version="1.2.3"),
                            path="dist/index.cjs")
        e=R._cjs_failure(browser_cjs.Refuse("cjs_strict_directive_required"),pkg)
        self.assertEqual(e.reason,"cjs_strict_directive_required")
        self.assertEqual(e.blockAt,{"importer":"@fixture/example@1.2.3","requested":"dist/index.cjs"})
        # Callers must not replace a precise child attribution with the entry path.
        self.assertIs(R._link_failure_at(e,"src/calculator.tsx","outer entry"),e)
        self.assertEqual(e.blockAt["importer"],"@fixture/example@1.2.3")


if __name__=="__main__":
    unittest.main()
