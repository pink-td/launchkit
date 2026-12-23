import base64
import gzip
import hashlib
import io
import json
import tarfile
import unittest

from tools import browser_vendor as V


def graph():
    pk="demo"
    files={
        "package.json":json.dumps({"name":pk,"version":"1.0.0",
            "exports":{".":"./esm/entry.mjs","./classic":"./esm/classic.js"},
            "browser":{"./esm/single.mjs":"./esm/browser.mjs"}}).encode(),
        "esm/entry.mjs":b"export const boot = 0;",
        "esm/single.mjs":b"export const value = 0;",
        "esm/browser.mjs":b"export const value = 1;",
        "esm/dir/index.mjs":b"export const value = 2;",
        "esm/pair/index.mjs":b"export const value = 3;",
        "esm/pair.mjs":b"x"*(V.MAX_SOURCE+1),
        "esm/classic.js":b"module.exports = 4;"
    }
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as tar:
        for n,data in files.items():
            info=tarfile.TarInfo("package/"+n);info.size=len(data)
            tar.addfile(info,io.BytesIO(data))
    raw=gzip.compress(out.getvalue(),mtime=0)
    pin={"version":"1.0.0","resolved":V._url(pk,"1.0.0"),
         "integrity":"sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode()}
    x=V.LockedBrowserPackages({"lockfileVersion":3,"packages":{
             "":{"dependencies":{pk:"1.0.0"}},"node_modules/"+pk:pin}},allow_cjs=True)
    x.prime(x.plan(pk),raw)
    return x


class RelativeEsmTests(unittest.TestCase):
    def test_unique_relative_only_maps_and_never_falls_to_cjs(self):
        x=graph(); importer=x.resolve("demo")
        self.assertEqual(x.relative(importer,"./single").path,"esm/browser.mjs")
        self.assertEqual(x.relative(importer,"./single.mjs").path,"esm/browser.mjs")
        self.assertEqual(x.relative(importer,"./dir").path,"esm/dir/index.mjs")
        with self.assertRaisesRegex(V.Unsupported,"extensionless_relative_npm_esm_source_missing"):
            x.relative(importer,"./missing")
        with self.assertRaisesRegex(V.Unsupported,"extensionless_relative_npm_esm_source_ambiguous"):
            x.relative(importer,"./pair")
        with self.assertRaisesRegex(V.Unsupported,"npm_package_subpath_not_public"):
            x.resolve("demo/single")
        self.assertEqual(x.resolve("demo/classic").basis,"npm_strict_browser_commonjs_pending_ast")
        with self.assertRaisesRegex(V.Unsupported,"extensionless_relative_npm_esm_not_qualified"):
            x.relative(importer,"./classic")
