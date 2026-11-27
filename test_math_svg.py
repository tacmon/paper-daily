import unittest,tempfile,json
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

import shutil
MATH_AVAILABLE = MEDIA_AVAILABLE and all(shutil.which(cmd) for cmd in ('latex', 'xelatex', 'dvisvgm'))
if MATH_AVAILABLE:
    from scripts import render_explained_animation as r
    from scripts import layout_lint as lint
    from scripts.math_svg import formula, math_fragment
@unittest.skipUnless(MATH_AVAILABLE, "Optional raster or TeX dependencies unavailable")
class MathTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.o=dict(kind='math',latex=r'\frac{\alpha}{2\beta}',w=220,h=160,font_size=28,color='#ff0000')
 def tearDown(self):self.tmp.cleanup()
 def test_cache(self):
  a=formula(self.o['latex'],self.root);p=self.root/(a[2]+'.svg');stamp=p.stat().st_mtime_ns
  self.assertEqual(a[2],formula(self.o['latex'],self.root)[2]);self.assertEqual(stamp,p.stat().st_mtime_ns)
  self.assertNotEqual(a[2],formula('x^2',self.root)[2])
 def test_color(self):
  im=r.raster(self.o,self.root);pixels=[p for p in im.getdata() if p[3]>200]
  self.assertTrue(pixels);self.assertTrue(all(p[0]>240 and p[1]<5 and p[2]<5 for p in pixels))
 def test_size_anchor(self):
  b=r.raster(self.o,self.root).getbbox();q=dict(self.o,math_scale=1.5);c=r.raster(q,self.root).getbbox()
  self.assertAlmostEqual((c[3]-c[1])/(b[3]-b[1]),1.5,delta=.12)
  d=r.raster(dict(self.o,anchor='right'),self.root).getbbox();self.assertGreater(d[0],b[0])
 def test_default_visual_compensation(self):
  obj=dict(self.o,latex='x',font_size=20)
  b=r.raster(obj,self.root,2).getbbox()
  old=r.raster(dict(obj,math_visual_scale=1),self.root,2).getbbox()
  self.assertGreaterEqual(b[3]-b[1],18)
  self.assertGreater(b[3]-b[1],old[3]-old[1])
 def test_display_fraction(self):
  big=r.raster(dict(self.o,latex=r'\dfrac{1}{n}'),self.root,2).getbbox()
  small=r.raster(dict(self.o,latex=r'\tfrac{1}{n}'),self.root,2).getbbox()
  self.assertGreater(big[3]-big[1],1.25*(small[3]-small[1]))
 def test_lint_ink(self):
  im,pad=lint.partition(self.o,self.root,2,'text');self.assertIsNotNone(lint.box(im))
  im,_=lint.partition(self.o,self.root,2,'graphics');self.assertIsNone(lint.box(im))
 def test_scan_overlap_bounds(self):
  from unittest.mock import patch
  (self.root/'subtitles.srt').write_text('')
  obj=dict(self.o,id='math-a',x=100,y=160,start=0,fade=0)
  scene=dict(start=0,duration=1,title='Test',chapter=0,source='Test',objects=[obj,dict(obj,id='math-b'),dict(obj,id='outside',x=-20)])
  p=self.root/'animation.json';p.write_text(json.dumps(dict(scenes=[scene],duration=1,cue_audit=[])))
  with patch.object(lint,'samples',return_value=[.5]):report=lint.scan(p,scale=1)
  types={x['type'] for x in report['issues']}
  self.assertIn('text_overlap',types);self.assertIn('text_bounds',types)
 def test_invalid(self):
  with self.assertRaises(ValueError):formula('中文',self.root)
  with self.assertRaises(ValueError):formula(r'\notacommand',self.root)
if __name__=='__main__':unittest.main()
