import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tools import media_workspace as m


class CaptureBudgetTests(unittest.TestCase):
    def test_direct_scratch_reduces_only_working_reservation(self):
        base=Path('D:/StudioDot-Render-20261223-PM')
        with patch.object(m,'render_scratch',return_value=base),patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=513*m.MIB)):
            self.assertEqual(m.media_headroom(),12*m.MIB)
        self.assertEqual(m.C_RESERVE,320*m.MIB)

    def test_no_granted_scratch_keeps_original_budget(self):
        with patch.object(m,'render_scratch',return_value=None):
            self.assertEqual(m.media_headroom(),95*m.MIB)

    def test_extra_actual_file_is_refused_not_overwritten(self):
        actual=5*m.MIB
        with patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=m.META_HEADROOM+m.C_RESERVE+actual-1)):
            with self.assertRaisesRegex(ValueError,'reserved'):m.enough_for(m.ROOT,actual)
        with patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=m.META_HEADROOM+m.C_RESERVE+actual)):
            m.enough_for(m.ROOT,actual)

    def test_external_archives_are_never_capture_destinations(self):
        with self.assertRaises(ValueError):m.plain_path(m.ROOT.parent,m.ROOT)
        with self.assertRaises(ValueError):m.workspace(m.ROOT.parent)

    def test_unauthorised_marker_does_not_enable_separate_scratch(self):
        with patch.object(m,'render_scratch',side_effect=ValueError('ownership mismatch')):
            with self.assertRaisesRegex(ValueError,'ownership mismatch'):m.media_headroom()
