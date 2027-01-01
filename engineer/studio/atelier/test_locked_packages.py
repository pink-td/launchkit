import base64
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import packages
from build import dependency_lock
from source import save,sha


class FrozenDependencies(TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,LK_LOCK_ROOT=str(self.root),LK_OFFLINE="0"))
        self.enterContext(patch.object(packages,"DATA",self.root))
        self.http=self.enterContext(patch.object(packages,"HTTP"))
        self.info=dict(repo="org/source",web="org/client",sub="src",source=dict(hash="s"),client=dict(hash="c"))
        self.folder=self.root/"org--source"
        self.path="/npm/@scope/item/-/item-1.0.0.tgz"
        self.url=packages.target(self.path)
        self.raw=b"dependency"
        self.entry=dict(resolved="http://127.0.0.1:8123"+self.path,
             integrity="sha512-"+base64.b64encode(hashlib.sha512(self.raw).digest()).decode())
        self.freeze(self.entry)

    def freeze(self,entry):
        save(self.folder/"lock.json",dict(packages={"node_modules/item":entry}))
        save(self.folder/"build.json",dict(self.info,lock=sha(self.folder/"lock.json")))

    def test_reject_wrong_snapshot(self):
        for field,value in (("web","org/another"),("client",dict(hash="x")),("sub","other")):
            with self.assertRaises(ValueError):
                dependency_lock(dict(self.info,**{field:value}))
        save(self.folder/"lock.json",{})
        with self.assertRaises(ValueError):
            dependency_lock(self.info)
        for entry in (dict(self.entry,integrity=""),dict(self.entry,resolved="https://example.invalid/a")):
            self.freeze(entry)
            with self.assertRaises(ValueError):
                dependency_lock(self.info)

    def test_old_bytes_only_with_content_evidence_and_never_fetch(self):
        broker=packages.Broker()
        _,broker.pins,_=dependency_lock(self.info)
        raw=broker.cache/hashlib.sha256(self.url.encode()).hexdigest()
        raw.write_bytes(self.raw)
        self.assertEqual(broker.answer(self.path)[2],self.raw)
        raw.write_bytes(b"damaged")
        self.assertEqual(broker.answer(self.path)[0],403)
        self.assertEqual(broker.answer("/npm/unlisted")[0],403)
        self.http.stream.assert_not_called()
