import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import owned_source_zip as owned


@unittest.skipUnless(os.name == 'nt', 'Windows handle deletion contract')
class OwnedSourceZipTests(unittest.TestCase):
    DATA = b'PK\x03\x04 pretend previously verified snapshot'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        patcher = patch.multiple(owned, archive_dir=lambda **kw: self.root,
                                 archive_path=lambda name, **kw: self.root / name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.digest = hashlib.sha256(self.DATA).hexdigest()

    def publish(self, ch):
        incoming = self.root / ('incoming-' + ch*24 + '.part')
        incoming.write_bytes(self.DATA)
        job = owned.OwnedSourceZip('diag-' + ch*18)
        path = job.publish(incoming, self.digest, len(self.DATA))
        incoming.unlink()
        return job, path

    def retire(self, job, path, *, archived=True, digest=None):
        return job.cleanup(archived=archived, digest=digest or self.digest, archive_name=path.name)

    def test_two_parallel_jobs_do_not_unlink_same_digest_or_shared_cache(self):
        old = self.root / (self.digest + '.zip')
        old.write_bytes(self.DATA)
        with ThreadPoolExecutor(max_workers=2) as pool:
            (a, one), (b, two) = pool.map(self.publish, 'ab')
        self.assertNotEqual(one, two)
        self.assertFalse(self.retire(a, two))
        self.assertFalse(self.retire(a, one, archived=False))
        self.assertFalse(self.retire(a, one, digest='f'*64))
        self.assertTrue(self.retire(a, one))
        self.assertFalse(one.exists())
        self.assertEqual(two.read_bytes(), self.DATA)
        self.assertEqual(old.read_bytes(), self.DATA)
        self.assertTrue(self.retire(b, two))
        self.assertFalse(two.exists())
        self.assertEqual(old.read_bytes(), self.DATA)

    def test_replacement_with_identical_bytes_is_not_owned(self):
        job, path = self.publish('c')
        moved = path.with_suffix('.old')
        path.rename(moved)
        path.write_bytes(self.DATA)
        self.assertFalse(self.retire(job, path))
        self.assertEqual(path.read_bytes(), self.DATA)
        self.assertEqual(moved.read_bytes(), self.DATA)

    def test_collision_never_adopts_existing_file_and_hardlink_blocks_cleaning(self):
        job, path = self.publish('d')
        alias = path.with_suffix('.other')
        os.link(path, alias)
        self.assertFalse(self.retire(job, path))
        self.assertTrue(path.exists())
        alias.unlink()
        self.assertTrue(self.retire(job, path))
        collision = self.root / ('owned-diag-' + 'e'*18 + '-' + '7'*24 + '.zip')
        collision.write_bytes(b'existing')
        with patch.object(owned.secrets, 'token_hex', return_value='7'*24):
            with self.assertRaises(FileExistsError):
                self.publish('e')
        self.assertEqual(collision.read_bytes(), b'existing')

    def test_checksum_and_existing_file_bytes_are_reverified(self):
        job, path = self.publish('f')
        path.write_bytes(b'x' * len(self.DATA))
        self.assertFalse(self.retire(job, path))
        self.assertEqual(path.read_bytes(), b'x' * len(self.DATA))


if __name__ == '__main__':
    unittest.main()
