from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
import hashlib
import json
import os

import httpx
import machine
import packages


class ResourceLimits(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(packages,"DATA",self.root))
        self.enterContext(patch.dict(os.environ,LK_OFFLINE="0"))
        self.enterContext(patch.object(packages.shutil,"disk_usage",return_value=SimpleNamespace(free=10**10)))
        self.requests = []
        def reply(request):
            self.requests.append(str(request.url))
            return httpx.Response(200,content=b"abcd")
        client = self.enterContext(httpx.Client(transport=httpx.MockTransport(reply)))
        self.enterContext(patch.object(packages,"HTTP",client))
        self.gateway = packages.Broker()
        self.gateway.journal = self.root / "dependencies.jsonl"
        self.path = "/npm/sample"

    def records(self):
        return [json.loads(row) for row in self.gateway.journal.read_text().splitlines()]

    def test_cache_corruption_offline_then_recovery(self):
        self.assertEqual(self.gateway.answer(self.path)[2],b"abcd")
        self.assertEqual(self.gateway.answer(self.path)[2],b"abcd")
        file, = self.gateway.cache.glob("*.v2")
        file.write_bytes(file.read_bytes()[:-1]+b"X")
        with patch.dict(os.environ,LK_OFFLINE="1"):
            self.assertEqual(self.gateway.answer(self.path)[0],403)
            self.assertEqual(self.gateway.answer("/npm/other")[0],403)
        self.assertEqual(self.gateway.answer(self.path)[2],b"abcd")
        self.assertEqual(len(self.requests),2)
        self.assertEqual([r["reason"] for r in self.records()],
                         ["download","hit","cache corruption","offline miss","repaired"])
        self.assertEqual(self.records()[0]["sha256"],hashlib.sha256(b"abcd").hexdigest())

    def test_concurrent_budget(self):
        self.gateway.limit=7
        with ThreadPoolExecutor(5) as workers:
            results=list(workers.map(self.gateway.answer,[self.path]*5))
        self.assertEqual(sum(len(row[2]) for row in results),4)
        self.assertEqual(self.gateway.limit,3)
        self.assertEqual(len(self.records()),5)

    def test_block_before_transport_and_bound_response(self):
        for request in ["/private", "https://example.invalid", "/npm/unknown?query"]:
            self.assertEqual(self.gateway.answer(request)[0],403)
        self.assertFalse(self.requests)
        self.gateway.maximum=3
        self.assertEqual(self.gateway.answer(self.path)[0],403)
        self.assertFalse(list(self.gateway.cache.iterdir()))
        self.gateway.closed.set()
        self.assertEqual(self.gateway.answer(self.path)[0],403)
        self.assertEqual(len(self.requests),1)

    def test_rejected_bytes_exhaust_network_budget(self):
        self.gateway.maximum=2
        self.gateway.limit=4
        self.assertEqual(self.gateway.answer(self.path)[0],403)
        self.assertEqual(self.gateway.answer(self.path)[0],403)
        self.assertEqual(len(self.requests),1)
        self.assertEqual(self.records()[-1]["reason"],"network budget")

    def test_checkout_bound_before_guest_upload(self):
        guest=machine.VM()
        guest.broker=self.gateway
        archive=self.root/"input.zip"
        with ZipFile(archive,"w") as z:
            z.writestr("sample/file","abcd")
        with patch.object(guest,"upload") as upload, patch.object(guest,"shell"):
            with patch("zipfile.ZipFile.infolist",return_value=[SimpleNamespace(file_size=1201*1024**2)]):
                with self.assertRaisesRegex(ValueError,"expansion"):
                    guest.load(archive)
            upload.assert_not_called()
            guest.load(archive)
        self.assertEqual(json.loads((self.root/"checkout.json").read_text())["expanded"],4)
