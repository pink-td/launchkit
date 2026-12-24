"""Installation recovery: a fixed profile is rebuilt, never fetched implicitly."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from tools import offline_react as R
from tools import restore_local_browser_runtime as B


class RestoreLocalBrowserRuntime(unittest.TestCase):
    def in_copy(self):
        return tempfile.TemporaryDirectory(dir=B.ROOT/"workbench",prefix="restore-browser-test-")

    def test_rebuild_refuses_bad_hash_before_touching_destination(self):
        with self.in_copy() as d:
            out=Path(d)/"outputs"
            with self.assertRaisesRegex(B.RestoreBlocked,"runtime_restore_rebuild_hash_mismatch"):
                B.provision(out,{"module.mjs":b"x"},{"module.mjs":"0"*64},apply=True)
            self.assertFalse(out.exists())

    def test_atomic_missing_only_output_and_existing_drift(self):
        files={"one.mjs":b"first","two.mjs":b"second"}
        locks={n:B._hash(b) for n,b in files.items()}
        with self.in_copy() as d:
            out=Path(d)/"outputs"
            missing,written=B.provision(out,files,locks)
            self.assertEqual((missing,written),(["one.mjs","two.mjs"],[]))
            self.assertFalse(out.exists())
            out.mkdir()
            (out/"one.mjs").write_bytes(files["one.mjs"])
            original=(out/"one.mjs").stat()
            self.assertEqual(B.provision(out,files,locks,apply=True),([],["two.mjs"]))
            self.assertEqual((out/"one.mjs").stat().st_mtime_ns,original.st_mtime_ns)
            self.assertEqual(B.provision(out,files,locks,apply=True),([],[]))
            (out/"one.mjs").write_bytes(b"unexpected")
            with self.assertRaisesRegex(B.RestoreBlocked,"runtime_restore_existing_asset_mismatch"):
                B.provision(out,files,locks,apply=True)
            self.assertEqual((out/"one.mjs").read_bytes(),b"unexpected")
            self.assertEqual(set(p.name for p in out.iterdir()),set(files))

    def test_react18_network_requires_explicit_npm_toggle(self):
        with patch.object(B,"react18") as network, patch.object(B,"installed_status",return_value=["PROVENANCE.json"]), \
             contextlib.redirect_stdout(io.StringIO()) as got:
            status=B.main(["--profile","react18","--apply"])
        self.assertEqual(status,2)
        self.assertIn("runtime_restore_react18_needs_explicit_official_npm",got.getvalue())
        network.assert_not_called()

    def test_fixed_release_retry_allows_temporary_errors_only(self):
        temporary=HTTPError("https://registry.npmjs.org/react/18.3.1",503,"busy",None,None)
        fetch=Mock(side_effect=[temporary,"fixed"])
        with patch.object(B.time,"sleep") as pause:
            self.assertEqual(B._get_release("react",fetch),"fixed")
            self.assertEqual(fetch.call_count,2)
            pause.assert_called_once()
        for err in (HTTPError("https://registry.npmjs.org/react/18.3.1",404,"missing",None,None),
                    URLError(OSError("certificate unavailable"))):
            fetch=Mock(side_effect=err)
            with patch.object(B.time,"sleep") as pause, self.assertRaises(B.RestoreBlocked):
                B._get_release("react",fetch)
            pause.assert_not_called()
            fetch.assert_called_once()

    def test_known_react18_dom_extension_rebuild(self):
        path=R.VENDOR_HOME.with_name("vendor_local_react18")/"react-runtime.mjs"
        if not path.is_file():
            self.skipTest("installed base profile not provisioned in this checkout")
        base=path.read_bytes()
        B.validate(B.extended_dom({"react-runtime.mjs":base}),R.REACT18_DOM_EXTENSION)
        with self.assertRaisesRegex(B.RestoreBlocked,"runtime_restore_react18_base_mismatch"):
            B.extended_dom({"react-runtime.mjs":base+b" "})


if __name__=="__main__":
    unittest.main()
