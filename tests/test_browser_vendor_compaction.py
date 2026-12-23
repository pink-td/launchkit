import base64
import gzip
import hashlib
import io
import json
import tarfile
import unittest
from unittest.mock import patch

from tools import browser_vendor as V


def archive(name, *, link=False):
    module = (b"// repeatable compact source\n" * 900) + b"export const answer = 42;\n"
    raw_manifest = json.dumps({"name":name,"version":"1.0.0","type":"module",
                               "exports":"./index.js"}).encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for k,data in {"package.json":raw_manifest, "index.js":module,
                       "note.txt":b"not a retained source"*5000}.items():
            info=tarfile.TarInfo("package/"+k);info.size=len(data)
            tar.addfile(info,io.BytesIO(data))
        if link:
            info=tarfile.TarInfo("package/link.js")
            info.type=tarfile.SYMTYPE;info.linkname="index.js";tar.addfile(info)
    raw=buf.getvalue()
    return gzip.compress(raw,mtime=0), module, raw_manifest, len(raw)


def lock(archives):
    packages={"":{"dependencies":{name:"1.0.0" for name in archives}}}
    for name,(blob,*_) in archives.items():
        packages["node_modules/"+name]={"version":"1.0.0","resolved":V._url(name,"1.0.0"),
           "integrity":"sha512-"+base64.b64encode(hashlib.sha512(blob).digest()).decode()}
    return {"lockfileVersion":3,"packages":packages}


class CandidateCompactionTests(unittest.TestCase):
    def test_compacted_source_identity_and_separate_bounded_work(self):
        archives={n:archive(n) for n in ("alpha","beta","gamma")}
        expanded=sum(archives[n][3] for n in ("alpha","beta"))
        with patch.object(V,"MAX_TOTAL",20_000),patch.object(V,"MAX_VALIDATION_EXPANDED",expanded+4096):
            graph=V.LockedBrowserPackages(lock(archives))
            for n in ("alpha","beta"):
                blob,source,manifest,_=archives[n]
                graph.prime(graph.plan(n),blob)
                self.assertEqual(graph.resolve(n).data,source)
                saved=graph._packages["node_modules/"+n]
                self.assertIsNone(saved.files.get("note.txt"))
                self.assertFalse(hasattr(saved.files,"expanded"))
                self.assertEqual(saved.archive_sha,hashlib.sha256(blob).hexdigest())
                self.assertEqual(saved.manifest_sha,hashlib.sha256(manifest).hexdigest())
            acc=graph.receipt()["archiveAccounting"]
            self.assertEqual(acc["validationExpandedBytesCharged"],expanded)
            self.assertLess(acc["compactedRetainedBytes"],20_000)
            with self.assertRaisesRegex(V.Unsupported,"npm_graph_expanded_budget"):
                graph.prime(graph.plan("gamma"),archives["gamma"][0])

    def test_links_integrity_and_retained_limits_remain_fail_closed(self):
        archives={"alpha":archive("alpha"),"linked":archive("linked",link=True)}
        graph=V.LockedBrowserPackages(lock(archives))
        with self.assertRaisesRegex(V.Unsupported,"npm_tarball_integrity_mismatch"):
            graph.prime(graph.plan("alpha"),archives["alpha"][0]+b"x")
        self.assertEqual(graph.receipt()["archiveAccounting"]["validationExpandedBytesCharged"],0)
        with patch.object(V,"MAX_TOTAL",3000):
            with self.assertRaisesRegex(V.Unsupported,"npm_graph_retained_budget"):
                graph.prime(graph.plan("alpha"),archives["alpha"][0])
        with self.assertRaisesRegex(V.Unsupported,"npm_archive_unsupported_member"):
            graph.prime(graph.plan("linked"),archives["linked"][0])
