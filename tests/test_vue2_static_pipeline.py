"""Vue-specific routing and evidence handoff; no listener or real remote requests."""
from __future__ import annotations
from copy import deepcopy
from hashlib import sha256
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/".runtime")]
from backend.product_campaign import Blocked,check_vue_projection
from tools.offline_trial import Snapshot
from tools import vue2_static_precompile as V,vue2_static_cache

REV="1"*40
ENTRY="index.html"
RAW=(f'<!doctype html><html><head><script src="{V.DECLARED}"></script></head>'
     "<body><div id=app><h1>{{title}}</h1></div><script>new Vue({el:'#app',data:{title:'Project'}});</script></body></html>").encode()
HEAD=RAW.replace(V.DECLARED.encode(),("/"+V.RUNTIME_ROUTE).encode())
TEMPLATE='<div id=app><h1>{{title}}</h1></div>'


def proof(html=HEAD):
    return dict(schema=V.PROFILE,sourceSha256=sha256(RAW).hexdigest(),templateSha256=sha256(TEMPLATE.encode()).hexdigest(),
                generatedSha256="2"*64,reconstructedHtmlSha256=sha256(html).hexdigest(),version=V.VERSION,
                independentSyntaxParser=True,unmappedSourceBytesUnchanged=True,ranRepositoryCodeDuringCompile=False,
                compilerDiagnostics=0,lockedMembers={k:v[-1] for k,v in V.PACKAGES.items()})


def captured():
    return dict(mode="browser-static-with-official-vue2-precompile",
                hostExecutedProjectCode=False,runtimeNetworkAccessed=False,
                vue2StaticProjection=dict(proof(),entry=ENTRY))


class Pipeline(unittest.TestCase):
    def snap(self,collision=None):
        file=io.BytesIO()
        with zipfile.ZipFile(file,"w") as z:
            for e in ("index.html","other.html"):
                z.writestr("fixture-"+REV+"/"+e,RAW)
            if collision:z.writestr("fixture-"+REV+"/"+collision,b"not the generated asset")
        s=Snapshot(file,"owned/fixture",REV)
        self.addCleanup(s.z.close)
        return s

    def test_projection_is_deferred_and_exposed_only_to_matching_entry(self):
        built={name:("owned test "+name).encode() for name in V.PACKAGES}
        locks={n:tuple(row[:-1])+(sha256(built[n]).hexdigest(),) for n,row in V.PACKAGES.items()}
        with patch.dict(V.PACKAGES,locks,clear=True):
            p=V.Projection(HEAD,{"/"+V.RUNTIME_ROUTE:built["vue"]},proof())
            s=self.snap()
            b=object()
            plan=SimpleNamespace(source_sha256=sha256(RAW).hexdigest(),template=TEMPLATE)
            with patch.object(vue2_static_cache,"cached",return_value=built),patch.object(
                    V,"plan",return_value=plan),patch.object(V,"compile_original",return_value=p) as compile_once:
                self.assertEqual(s.references(ENTRY),V.PENDING)
                self.assertEqual(s.read(ENTRY,ENTRY),RAW)
                self.assertIsNone(s.route_asset(ENTRY,V.RUNTIME_ROUTE))
                compile_once.assert_not_called()
                self.assertIsNone(s.references(ENTRY,browser=b))
                compile_once.assert_called_once_with(b,plan,built)
                self.assertEqual(s.read(ENTRY,ENTRY),HEAD)
                self.assertEqual(s.route_asset(ENTRY,V.RUNTIME_ROUTE),V.RUNTIME_ROUTE)
                self.assertIsNone(s.route_asset("other.html",V.RUNTIME_ROUTE))
                self.assertIsNone(s.route_asset(ENTRY,"__launchkit_vue2_compile/compiler.js"))
                self.assertEqual(s.read(V.RUNTIME_ROUTE,ENTRY),built["vue"])
                s.generated[ENTRY][V.RUNTIME_ROUTE]=b"not the original pinned bytes"
                self.assertIsNone(s.route_asset(ENTRY,V.RUNTIME_ROUTE))

    def test_missing_cache_or_raw_reserved_names_refuse_without_compiling(self):
        with patch.object(vue2_static_cache,"cached",return_value=None),patch.object(V,"plan",
                return_value=SimpleNamespace(source_sha256=sha256(RAW).hexdigest())):
            self.assertEqual(self.snap().references(ENTRY),"vue_fixed_release_not_preflighted")
        for path in ("__LAUNCHKIT_VUE2/vue-2.6.14.min.js","nested/__launchkit_vue2_compile/evil.js"):
            with self.subTest(path=path),patch.object(V,"compile_original") as c:
                s=self.snap(collision=path)
                self.assertEqual(s.references(ENTRY,browser=object()),"vue_reserved_archive_asset_collision")
                self.assertIsNone(s.route_asset(ENTRY,path))
                c.assert_not_called()

    def test_real_source_and_generated_binding_cannot_substitute_other_entry(self):
        g={"runs":[{"entry":ENTRY,"staticBuild":captured()}]}
        n={"seedEntry":ENTRY,"staticBuild":captured()}
        check_vue_projection(g,n)
        check_vue_projection({"runs":[]},{"seedEntry":"plain.html"})
        for invalid in (
            lambda j:j.pop("staticBuild"),
            lambda j:j["staticBuild"]["vue2StaticProjection"].update(entry="other.html"),
            lambda j:j["staticBuild"]["vue2StaticProjection"].update(generatedSha256="f"*64),
            lambda j:j["staticBuild"]["vue2StaticProjection"].update(sourceSha256="f"*64),
            lambda j:j["staticBuild"]["vue2StaticProjection"].update(compilerDiagnostics=1),
            lambda j:j["staticBuild"].update(runtimeNetworkAccessed=True),
        ):
            nn=deepcopy(n);invalid(nn)
            with self.assertRaisesRegex(Blocked,"vue_static_projection_evidence_disagreed"):
                check_vue_projection(g,nn)
        with self.assertRaises(Blocked):
            check_vue_projection({"runs":[{"entry":ENTRY,"staticBuild":{"mode":captured()["mode"]}}]},
                                 {"seedEntry":ENTRY,"staticBuild":{"mode":captured()["mode"]}})


if __name__=="__main__":
    unittest.main()
