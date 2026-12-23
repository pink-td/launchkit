from pathlib import Path
import stat
from types import SimpleNamespace
from unittest import TestCase, mock

from tools import pinned_node_runtime as node


class Select(TestCase):
    def test_portable_precedes_approved_legacy_but_invalid_never_falls_back(self):
        root=Path.cwd()
        local=root.joinpath(*node.LOCAL_RELATIVE)
        legacy=Path(node.LEGACY_POSIX)
        with mock.patch.object(node,'_anchor',return_value=root), \
             mock.patch.object(node,'_verified',return_value=local) as check:
            self.assertEqual(node.select(root,legacy=legacy),local)
            check.assert_called_once_with(local)
        with mock.patch.object(node,'_anchor',return_value=root), \
             mock.patch.object(node,'_verified',side_effect=FileNotFoundError) as check:
            self.assertEqual(node.describe_local(root),'missing')
            check.assert_called_once_with(local)
        with mock.patch.object(node,'_anchor',return_value=root), \
             mock.patch.object(node,'_verified',side_effect=[FileNotFoundError,legacy]) as check:
            self.assertEqual(node.select(root,legacy=legacy),legacy)
            self.assertEqual(check.call_args_list,[mock.call(local),mock.call(legacy)])
        with mock.patch.object(node,'_anchor',return_value=root), \
             mock.patch.object(node,'_verified',side_effect=node.PinnedNodeError('pinned_node_sha256_mismatch')) as check:
            with self.assertRaisesRegex(node.PinnedNodeError,'sha256_mismatch'):
                node.select(root,legacy=legacy)
            check.assert_called_once_with(local)
            self.assertEqual(node.describe_local(root),'invalid')
        with mock.patch.object(node,'_anchor',return_value=root), \
             mock.patch.object(node,'_verified') as check:
            with self.assertRaisesRegex(node.PinnedNodeError,'legacy_not_approved'):
                node.select(root,legacy=Path('D:/unapproved/node.exe'))
            check.assert_not_called()

    def test_exact_digest_size_and_reparse_policy(self):
        sample=Path('x')
        expected=SimpleNamespace(st_mode=stat.S_IFREG,st_size=2048,st_dev=1,st_ino=1,st_mtime_ns=3,st_ctime_ns=4)
        with mock.patch.object(node,'_ancestors',return_value=expected),\
             mock.patch.object(node,'_read_digest',return_value=node.NODE_SHA256):
            self.assertEqual(node._verified(sample),sample)
        with mock.patch.object(node,'_ancestors',return_value=expected),\
             mock.patch.object(node,'_read_digest',return_value='0'*64):
            with self.assertRaisesRegex(node.PinnedNodeError,'sha256_mismatch'):node._verified(sample)
        with mock.patch.object(node,'_ancestors',return_value=SimpleNamespace(
             st_mode=stat.S_IFREG,st_size=node.MAX_BYTES+1)),mock.patch.object(node,'_read_digest') as f:
            with self.assertRaisesRegex(node.PinnedNodeError,'outside_budget'):node._verified(sample)
            f.assert_not_called()
        with mock.patch('pathlib.Path.lstat',return_value=SimpleNamespace(st_mode=stat.S_IFDIR,
                          st_file_attributes=node._REPARSE)):
            with self.assertRaisesRegex(node.PinnedNodeError,'reparse'):node._plain(sample)
