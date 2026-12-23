import base64
import hashlib
import json
import unittest

from tools import yarn_lock_view as Y
from tools.browser_vendor import Unsupported

SRI='sha512-'+base64.b64encode(bytes(range(64))).decode()
ROOT={'dependencies':{'demo':'^1.0.0','@scope/c':'1.0.0'}}
LOCK=(f'# yarn lockfile v1\n\ndemo@^1.0.0:\n  version "1.0.1"\n'
      f'  resolved "https://registry.yarnpkg.com/demo/-/demo-1.0.1.tgz#{"a"*40}"\n'
      f'  integrity {SRI}\n  dependencies:\n    "@scope/c" "^1.0.0"\n\n'
      f'"@scope/c@1.0.0", "@scope/c@^1.0.0":\n  version "1.0.0"\n'
      f'  resolved "https://registry.npmjs.org/@scope/c/-/c-1.0.0.tgz"\n  integrity {SRI}\n')


class YarnLockTests(unittest.TestCase):
    def test_exact_flat_view_and_denials(self):
        view=Y.parse_yarn_classic(ROOT,LOCK.encode())
        self.assertEqual(view.original_sha256,hashlib.sha256(LOCK.encode()).hexdigest())
        self.assertEqual(view.derived_sha256,hashlib.sha256(view.npm_lock_bytes).hexdigest())
        self.assertEqual(view.package_dependencies['demo'],{'@scope/c':'^1.0.0'})
        self.assertEqual(json.loads(view.npm_lock_bytes)['packages']['node_modules/demo']['resolved'],
                         'https://registry.npmjs.org/demo/-/demo-1.0.1.tgz')
        self.assertEqual(Y.parse_yarn_classic(ROOT,(LOCK+'\n').encode()).derived_sha256,view.derived_sha256)
        for root,lock in (
            (dict(ROOT,workspaces=[]),LOCK),
            (ROOT,LOCK.replace('registry.yarnpkg.com','user@registry.yarnpkg.com')),
            (ROOT,LOCK.replace(SRI,'sha1-'+'a'*28)),
            (ROOT,LOCK.replace('  dependencies:','  optionalDependencies:')),
            (ROOT,LOCK.replace('    "@scope/c" "^1.0.0"','    "@scope/c" "~1.0.0"')),
            (ROOT,LOCK+LOCK[LOCK.index('\ndemo@'):]),
            (ROOT,LOCK.replace('version "1.0.1"','version "2.0.0"')),
            (ROOT,LOCK.replace('", "@scope/c@^1.0.0":','":')+
             f'\n"@scope/c@^1.0.0":\n  version "1.1.0"\n'
             f'  resolved "https://registry.npmjs.org/@scope/c/-/c-1.1.0.tgz"\n  integrity {SRI}\n'),
        ):
            with self.subTest(root=root,case=lock[:100]),self.assertRaises(Unsupported):
                Y.parse_yarn_classic(root,lock.encode())


class StockReact18YarnBuildTest(unittest.TestCase):
    def test_builds_with_exact_pins_and_refuses_wrong_integrity(self):
        from tools import offline_react as react
        profiles=react.runtime_profiles()
        versions,home,pins=next(x for x in profiles if x[1].name=="vendor_local_react18")
        raw=(home/"PROVENANCE.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),pins["PROVENANCE.json"])
        release={r["name"]:r for r in json.loads(raw)["dependencies"]}
        manifest={"dependencies":{"react":"^18.3.1","react-dom":"^18.3.1"}}
        records=[]
        for name,rng in (("react","^18.3.1"),("react-dom","^18.3.1"),("scheduler","^0.23.2")):
            pin=release[name]
            address=pin["tarball"].replace("https://registry.npmjs.org","https://registry.yarnpkg.com")
            record=f'{name}@{rng}:\n  version "{versions[name]}"\n  resolved "{address}"\n  integrity {pin["npmDistIntegrity"]}\n'
            if name=="react-dom":record+='  dependencies:\n    scheduler "^0.23.2"\n'
            records.append(record)
        lock=("# yarn lockfile v1\n\n"+"\n".join(records)).encode()
        files={"package.json":json.dumps(manifest).encode(),"yarn.lock":lock,
               "index.html":b'<html><head><title>Fixture</title></head><body><div id="root"></div><script type="module" src="./src/main.tsx"></script></body></html>',
               "src/main.tsx":b'import React from "react"; import {createRoot} from "react-dom/client"; const root=document.getElementById("root")!; createRoot(root).render(<button>Stock fixture</button>);'}
        _, generated, receipt=react.compile_react("index.html",files,registry_fetch=True)
        evidence=receipt["packageQualification"]
        self.assertEqual(evidence["resolved"],versions)
        self.assertEqual(evidence["originalLockSha256"],hashlib.sha256(lock).hexdigest())
        self.assertEqual(evidence["derivedLockSha256"],Y.parse_yarn_classic(manifest,lock).derived_sha256)
        self.assertFalse(receipt["trustedRegistryPreflight"])
        self.assertFalse(receipt["hostExecutedProjectCode"])
        runtime=generated["__studio_vendor__/react-runtime.mjs"]
        self.assertEqual(hashlib.sha256(runtime).hexdigest(),react.REACT18_DOM_EXTENSION["react-runtime-dom.mjs"])
        wrong=dict(files,**{"yarn.lock":lock.replace(release["react"]["npmDistIntegrity"].encode(),SRI.encode())})
        with self.assertRaisesRegex(ValueError,"yarn_classic_react18_official_runtime_pin_mismatch"):
            react.compile_react("index.html",wrong,registry_fetch=True)
        mixed=dict(files,**{"pnpm-lock.yaml":b"fixture"})
        with self.assertRaisesRegex(ValueError,"multiple_react_lock_formats"):
            react.compile_react("index.html",mixed,registry_fetch=True)
