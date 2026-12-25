"""Fresh native candidates must never encode, synthesize, or attach audio."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from backend import product_campaign as campaign
from backend import evidence_reel as media
from backend.cinema import reel_render


def description(*extras):
    return {'format': {'duration': '16.005'}, 'streams': [
        {'codec_type': 'video', 'codec_name': 'h264', 'width': 1920, 'height': 1080},
        *extras,
    ]}


class SilentNativeCampaignTest(unittest.TestCase):
    def test_fresh_receipt_rejects_extra_or_unexpected_tracks(self):
        base = description()
        self.assertEqual(campaign._final_tracks(base, 16, video_only=True), 16.005)
        for extra in ({'codec_type': 'audio', 'codec_name': 'aac'},
                      {'codec_type': 'subtitle'}, {'codec_type': 'video'}):
            with self.subTest(extra=extra), self.assertRaisesRegex(campaign.Blocked, 'unexpected_final_tracks'):
                campaign._final_tracks(description(extra), 16, video_only=True)

    def test_authorized_recut_track_shape_does_not_change(self):
        base = description({'codec_type': 'audio', 'codec_name': 'aac'})
        self.assertEqual(campaign._final_tracks(base, 16, video_only=False), 16.005)
        with self.assertRaises(campaign.Blocked):
            campaign._final_tracks(description(), 16, video_only=False)

    def test_actual_renderer_video_only_encodes_without_score_calls_or_files(self):
        try:
            for binary in ('ffmpeg', 'ffprobe'):
                if not Path(media.tool(binary)).is_file():
                    self.skipTest('Local fixed encoder/probe unavailable')
        except (OSError, ValueError):
            self.skipTest('Local fixed encoder/probe unavailable')
        size = (64, 48)
        class TinyDirector:
            hook = 'fixture'
            readout_question = readout_design = palette_design = single_ending = None
            compare = default_hook = map_overlay = None
            native = False
            def __init__(self, *_, video_only):
                if video_only is not True:raise AssertionError("silent renderer did not use its video-only director")
            def frame(self, segment, index):
                return Image.new('RGB', size, (30 + index, 62, 90))
            def compact_opening_frames(self, segment):
                return None
            def evidence(self):
                return {}
        def tiny_edit(*_, video_only):
            self.assertIs(video_only, True)
            parts = [dict(role=name, row=0, frames=count, start=start / 30, end=(start + count) / 30, text='fixture') for name, count, start in (('hook', 1, 0), ('result', 30, 1), ('end', 1, 31))]
            return parts, 'product', 'hook', 'ending', {}
        with tempfile.TemporaryDirectory(prefix='video-only-test-', dir=media.scratch_root()) as raw:
            work = Path(raw)
            with (
                patch.object(reel_render, 'W', size[0]),
                patch.object(reel_render, 'H', size[1]),
                patch.object(reel_render, 'edit', side_effect=tiny_edit),
                patch.object(reel_render, 'palette', return_value=('#111111', '#222222')),
                patch.object(reel_render, 'Clip'),
                patch('backend.cinema.native_lens.Director', TinyDirector),
                patch.object(reel_render.subprocess, 'run', side_effect=AssertionError('unexpected score subprocess')),
            ):
                cut = reel_render.render(work, work, {'nativeProduction': True, 'finalPlan': {}}, {},
                    [dict(id='fixture', hash='fixture', op='merge_grid_step', times=[0, 1])],
                    media.tool, 0, video_only=True)
            self.assertEqual(cut['audioMode'], 'video-only')
            self.assertIsNone(cut['soundtrack'])
            self.assertEqual(cut['scoreCues'], [])
            self.assertFalse((work / 'score.wav').exists())
            self.assertFalse((work / 'score-plan.json').exists())
            actual = json.loads(subprocess.check_output([
                media.tool('ffprobe'), '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,width,height',
                '-of', 'json', str(work / 'film.mp4')], timeout=10))
            self.assertEqual(actual['streams'], [{
                'codec_name': 'h264', 'codec_type': 'video', 'width': size[0], 'height': size[1],
            }])
