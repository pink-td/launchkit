import base64
import gzip
import hashlib
import io
import json
import tarfile
import unittest

from tools import browser_vendor as V


def graph(manifest=None):
    pk="demo"
    files={
        "package.json":json.dumps(manifest if manifest is not None else {"name":pk,"version":"1.0.0",
            "exports":{".":"./esm/entry.mjs","./classic":"./esm/classic.js"},
            "browser":{"./esm/single.mjs":"./esm/browser.mjs"}}).encode(),
        "esm/entry.mjs":b"export const boot = 0;",
        "esm/single.mjs":b"export const value = 0;",
        "esm/browser.mjs":b"export const value = 1;",
        "esm/dir/index.mjs":b"export const value = 2;",
        "esm/pair/index.mjs":b"export const value = 3;",
        "esm/pair.mjs":b"x"*(V.MAX_SOURCE+1),
        "esm/declared.js":b"export const result = 42;",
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
    def test_legacy_module_root_only(self):
        base={"name":"demo","version":"1.0.0","main":"esm/classic.js",
              "browser":{"./esm/single.mjs":"./esm/browser.mjs"}}
        self.assertEqual(graph(dict(base,module="./esm/single")).resolve("demo").path,
                         "esm/browser.mjs")
        for target,reason in (("esm/pair","source_ambiguous"),("esm/missing","source_missing"),
                              ("esm/classic","commonjs_npm_output_not_supported")):
            with self.subTest(target=target),self.assertRaisesRegex(V.Unsupported,reason):
                graph(dict(base,module=target)).resolve("demo")
        with self.assertRaisesRegex(V.Unsupported,"npm_module_missing_or_oversized"):
            graph(dict(base,module="esm/single",exports="./esm/single")).resolve("demo")

    def test_exact_same_module_entry_and_import_condition_are_required(self):
        project={"name":"demo","version":"1.0.0","main":"esm/classic.js",
                 "module":"./esm/declared.js",
                 "exports":{".":{"import":{"types":"./esm/types.d.ts","default":"./esm/declared.js"},
                                 "require":{"default":"./esm/classic.js"}}}}
        selected=graph(project).resolve("demo")
        self.assertEqual(selected.path,"esm/declared.js")
        self.assertEqual(selected.basis,"npm_module_field_matches_import_export")
        for changed in (dict(project,module="./esm/other.js"),
                        dict(project,exports={".":{"default":"./esm/declared.js"}}),
                        dict(project,browser={"./esm/declared.js":"./esm/single.mjs"})):
            with self.subTest(changed=changed):
                if "browser" in changed:
                    self.assertEqual(graph(changed).resolve("demo").basis,"published_mjs")
                else:
                    with self.assertRaisesRegex(V.Unsupported,"ambiguous_or_commonjs_npm_output"):
                        graph(changed).resolve("demo")
        cjs=dict(project,module="./esm/classic.js",exports={".":{"import":"./esm/classic.js"}})
        with self.assertRaisesRegex(V.Unsupported,"commonjs_npm_output_not_supported"):
            graph(cjs).resolve("demo")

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
