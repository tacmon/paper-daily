import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.normalize_video_audio import executable, finish_render, normalize_video, run, stats_from_log


try:
    TEST_FFMPEG = os.environ.get('PAPER_DAILY_TEST_FFMPEG') or executable(Path(__file__).parent / '.runtime')
except RuntimeError:
    TEST_FFMPEG = None


class AudioSafetyTests(unittest.TestCase):
    def test_silence_cannot_pass_as_a_measured_voice_track(self):
        data = dict(input_i='-inf', input_tp='-inf', input_lra='0', input_thresh='-70', target_offset='inf')
        with self.assertRaises(ValueError):
            stats_from_log(json.dumps(data))

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            source, output = Path(d)/'original.mp4', Path(d)/'revision.mp4'
            source.write_bytes(b'original'); output.write_bytes(b'old revision')
            with self.assertRaises(FileExistsError):
                normalize_video('not-run', source, output)
            self.assertEqual(output.read_bytes(), b'old revision')

    def test_failed_mastering_keeps_previous_delivery(self):
        with tempfile.TemporaryDirectory() as d:
            source, output = Path(d)/'raw.mp4', Path(d)/'video.mp4'
            output.write_bytes(b'previous delivery')
            with patch('scripts.normalize_video_audio.normalize_video', side_effect=ValueError('too loud')):
                with self.assertRaises(ValueError):
                    finish_render('not-run', source, output)
            self.assertEqual(output.read_bytes(), b'previous delivery')

    @unittest.skipUnless(TEST_FFMPEG, "FFmpeg unavailable")
    def test_real_encoded_output_meets_target_and_preserves_picture(self):
        ffmpeg = TEST_FFMPEG
        with tempfile.TemporaryDirectory() as d:
            source, output = Path(d)/'raw.mp4', Path(d)/'video.mp4'
            run(ffmpeg, ['-f', 'lavfi', '-i', 'color=size=64x64:rate=5:duration=6',
                '-f', 'lavfi', '-i', 'sine=frequency=440:duration=6', '-af', 'volume=0.2',
                '-c:v', 'libx264', '-c:a', 'aac', '-shortest', str(source)])
            result = finish_render(ffmpeg, source, output)
            self.assertTrue(result['loudness_passed'])
            self.assertTrue(result['video_payload_unchanged'])
            self.assertEqual(result['target_i_lufs'], -14)
            self.assertEqual(result['target_true_peak_dbtp'], -1.5)
            self.assertEqual(result['encoded_peak_ceiling_dbtp'], -1.0)
            self.assertLessEqual(float(result['after']['input_tp']), -1.0)
            self.assertTrue(output.with_suffix('.audio.json').is_file())


if __name__ == '__main__':
    unittest.main()
