"""Pixel-level checks of timed visual behavior, independent of a paper's wording."""
import json
import tempfile
import unittest
from pathlib import Path
try:
    import numpy
    import cairosvg
    import cairocffi
    import cffi
    from PIL import Image, ImageChops
    MEDIA_AVAILABLE = Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc').is_file()
except (ImportError, OSError):
    MEDIA_AVAILABLE = False

if MEDIA_AVAILABLE:
    from scripts.render_explained_animation import Lesson, raster


@unittest.skipUnless(MEDIA_AVAILABLE, "Optional raster dependencies unavailable")
class AnimationBehavior(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'subtitles.srt').write_text('1\n00:00:00,000 --> 00:00:08,000\nCaption\n')

    def lesson(self, **events):
        obj = dict(id='point', kind='svg', x=100, y=200, w=80, h=50,
                   svg='<rect width="80" height="50" fill="#ff0000"/>',
                   start=1, end=7, fade=.1)
        obj.update(events)
        spec = dict(duration=8, cue_audit=[], scenes=[dict(
            start=0, duration=8, title='Test', chapter=0, source='Fixture', objects=[obj])])
        path = self.root / 'animation.json'
        path.write_text(json.dumps(spec))
        return Lesson(path)

    def test_object_is_hidden_until_cue_and_removed_at_end(self):
        lesson = self.lesson()
        self.assertNotEqual(lesson.frame(.5).getpixel((120,220)), (255,0,0))
        self.assertEqual(lesson.frame(2).getpixel((120,220)), (255,0,0))
        self.assertNotEqual(lesson.frame(7.5).getpixel((120,220)), (255,0,0))

    def test_directional_reveal_grows_actual_diagram(self):
        lesson = self.lesson(reveal='right', reveal_duration=2)
        middle = lesson.frame(2)
        self.assertEqual(middle.getpixel((110,220)), (255,0,0))
        self.assertNotEqual(middle.getpixel((170,220)), (255,0,0))
        self.assertEqual(lesson.frame(3.2).getpixel((170,220)), (255,0,0))

    def test_moving_sample_leaves_old_position(self):
        lesson = self.lesson(move=dict(start=2, duration=1, dx=200, dy=0))
        self.assertEqual(lesson.frame(1.5).getpixel((120,220)), (255,0,0))
        later = lesson.frame(3.5)
        self.assertNotEqual(later.getpixel((120,220)), (255,0,0))
        self.assertEqual(later.getpixel((320,220)), (255,0,0))

    def test_rejects_motion_into_subtitles_and_inverted_time(self):
        with self.assertRaises(ValueError):
            self.lesson(move=dict(start=2, duration=1, dx=0, dy=400)).verify()
        with self.assertRaises(ValueError):
            self.lesson(end=.5).verify()

    def test_hd_frame_scales_objects_and_movement_together(self):
        self.lesson(move=dict(start=2, duration=1, dx=200, dy=0))
        lesson = Lesson(self.root / 'animation.json', scale=2)
        frame = lesson.frame(3.5)
        self.assertEqual(frame.size, (2560,1440))
        self.assertEqual(frame.getpixel((640,440)), (255,0,0))
        self.assertNotEqual(frame.getpixel((240,440)), (255,0,0))

    def test_hd_uses_native_source_details_before_resizing(self):
        image = Image.new('RGB',(200,100),'white')
        for x in range(0,200,2):
            for y in range(100):image.putpixel((x,y),(0,0,0))
        image.save(self.root/'source.png')
        obj=dict(kind='image',path='source.png',w=100,h=50)
        native=raster(obj,self.root,2).convert('RGB')
        self.assertIsNone(ImageChops.difference(native,image).getbbox())
        enlarged=raster(obj,self.root,1).resize((200,100),Image.Resampling.LANCZOS).convert('RGB')
        self.assertIsNotNone(ImageChops.difference(native,enlarged).getbbox())


if __name__ == '__main__':
    unittest.main()
