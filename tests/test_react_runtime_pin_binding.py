from copy import deepcopy
import json
from unittest import TestCase

from tools import offline_react as R


def locked(name="vendor_local_react18"):
    profile=next(p for p in R.runtime_profiles() if p[1].name==name)
    versions=profile[0]
    deps={q:versions[q] for q in ('react','react-dom')}
    root={"dependencies":deps}
    provenance=R._pinned_runtime_provenance(profile)
    known={q['name']:q for q in provenance.get('dependencies',[])}
    packages={"":root}
    for q,v in versions.items():
        package=known.get(q)
        path=f"https://registry.npmjs.org/{q}/-/{q}-{v}.tgz"
        packages['node_modules/'+q]={
            "version":v,"resolved":path,
            "integrity":package['npmDistIntegrity'] if package else 'sha512-'+'A'*86+'=='}
    packages["node_modules/react-dom"]["dependencies"]={"scheduler":"^"+versions["scheduler"]}
    return root,dict(lockfileVersion=3,packages=packages)


def check(manifest,lock):
    trees={"package.json":json.dumps(manifest).encode(),"package-lock.json":json.dumps(lock).encode()}
    return R._package("",trees,trees.__contains__)[0]


class ExactRuntimePins(TestCase):
    def test_existing_audited_react_18_accepts_exact_official_rows(self):
        p,q=locked()
        self.assertEqual(check(p,q)["runtimePackageBinding"],"exact-official-npm-runtime")
        self.assertEqual(check(p,q)["resolved"]["react"],"18.3.1")

    def test_same_version_foreign_source_or_changed_digest_does_not_resolve(self):
        model,lock=locked()
        cases=[
            ("react","resolved","https://different.invalid/react-18.3.1.tgz"),
            ("react","integrity","sha512-"+"A"*86+"=="),
            ("react-dom","integrity",None),
            ("scheduler","resolved",None),
            ("scheduler","name","not-scheduler"),
            ("react","link",True),
        ]
        for name,field,value in cases:
            bad=deepcopy(lock)
            entry=bad["packages"]["node_modules/"+name]
            if value is None: del entry[field]
            else: entry[field]=value
            with self.subTest(name=name,field=field),self.assertRaisesRegex(ValueError,"react_.*runtime"):
                check(model,bad)

    def test_scheduler_edge_must_agree_with_the_locked_browser_runtime(self):
        model,lock=locked()
        lock['packages']['node_modules/react-dom']['dependencies']['scheduler']="^0.19.0"
        with self.assertRaisesRegex(ValueError,"react_npm_scheduler_edge_required"):
            check(model,lock)

    def test_react_19_does_not_gain_an_unverified_pin_claim(self):
        model,lock=locked("vendor_local_react")
        args=check(model,lock)
        self.assertEqual(args["resolved"]["react"],"19.2.4")
        self.assertEqual(args["runtimePackageBinding"],"npm-version-only")
