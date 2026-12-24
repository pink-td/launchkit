"""Offline acquisition contract with virtual time and byte-level file checks."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from backend.github_snapshot_transfer import acquire

REV = 'db' * 20
URL = f'https://codeload.github.com/Example/Repo/zip/{REV}'


def archive(root):
    stream = io.BytesIO()
    with ZipFile(stream, 'w') as z:
        z.writestr(root + '/index.html', b'<main>snapshot test only</main>')
    return stream.getvalue()


class Response:
    def __init__(self, data, announced, url=URL):
        self.body = io.BytesIO(data)
        self.url = url
        self.status = 200
        self.headers = {'Content-Length': str(announced), 'Content-Type': 'application/zip'}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.body.close()

    def geturl(self):
        return self.url

    def getcode(self):
        return self.status

    def read1(self, count):
        return self.body.read(count)

    def close(self):
        self.body.close()


class Transfer(unittest.TestCase):
    def setUp(self):
        checkout = Path(__file__).resolve().parents[1]
        tmp = checkout / 'workbench' / 'tmp'
        if tmp.resolve() != tmp or tmp.parent.resolve() != tmp.parent:
            raise RuntimeError('snapshot fixture scratch must be inside the checkout')
        tmp.mkdir(parents=True,exist_ok=True)
        if tmp.resolve(strict=True)!=tmp or not tmp.is_dir():
            raise RuntimeError('snapshot fixture scratch is not a plain directory')
        storage = tempfile.TemporaryDirectory(prefix='transfer-unit-', dir=tmp)
        self.addCleanup(storage.cleanup)
        self.part = Path(storage.name) / 'snapshot.part'

    def invoke(self, *responses, total_seconds=42):
        waits=[]; calls=[]; moment=[0.]
        queue=iter(responses)
        def fake_open(url, timeout):
            calls.append((url, timeout))
            return next(queue)
        def pause(seconds):
            waits.append(seconds)
            moment[0]+=seconds
        r=acquire(URL, self.part, open_response=fake_open,
                  reserve=lambda *args, **kwargs: True, clock=lambda:moment[0],
                  sleep=pause, total_seconds=total_seconds)
        return r,calls,waits

    def test_short_announced_body_restarts_from_zero_and_verifies_pin(self):
        good=archive(f'Repo-{REV}')
        result,calls,waits=self.invoke(Response(good[:len(good)//2],len(good)),
                                      Response(good,len(good)))
        self.assertTrue(result['ok'],result)
        self.assertEqual([url for url,_ in calls],[URL,URL])
        self.assertEqual(len(waits),1)
        self.assertAlmostEqual(waits[0],.65)
        self.assertEqual(result['digest'],hashlib.sha256(good).hexdigest())
        self.assertEqual(result['byteCount'],len(good))
        self.assertEqual(result['attemptCount'],2)
        self.assertEqual(result['outcomes'],['snapshot_body_truncated','verified_complete_snapshot'])
        self.assertEqual(self.part.read_bytes(),good)

    def test_wrong_pin_or_effective_url_never_retries_or_leaves_partial(self):
        good=archive(f'Repo-{REV}')
        wrong=archive(f'Repo-{"cf"*20}')
        for label, response in (
                ('root',Response(wrong,len(wrong))),
                ('origin',Response(good,len(good),'https://example.invalid/wrong.zip'))):
            with self.subTest(label=label):
                result,calls,waits=self.invoke(response)
                self.assertFalse(result['ok'],result)
                self.assertEqual([url for url,_ in calls],[URL])
                self.assertEqual(waits,[])
                self.assertEqual(result['attemptCount'],1)
                self.assertTrue(result['outcomes'])
                self.assertFalse(self.part.exists())
        with self.subTest(label='no-time-for-backoff'):
            result,calls,waits=self.invoke(Response(good[:len(good)//2],len(good)),total_seconds=.5)
            self.assertEqual((result['ok'],result['reason'],result['attemptCount']),
                             (False,'snapshot_download_timed_out',1))
            self.assertEqual(([u for u,_ in calls],waits),([URL],[]))
            self.assertFalse(self.part.exists())
