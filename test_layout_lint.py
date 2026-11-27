import json,sys,tempfile,unittest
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
    from scripts.layout_lint import scan
@unittest.skipUnless(MEDIA_AVAILABLE, "Optional raster dependencies unavailable")
class LayoutTest(unittest.TestCase):
 def run_case(self,objects):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'subtitles.srt').write_text('');(p/'animation.json').write_text(json.dumps({'duration':1,'scenes':[{'start':0,'duration':1,'chapter':0,'title':'Test','source':'source','objects':objects}]}));return scan(p/'animation.json')['issues']
 def obj(self,id,svg,x=100):return {'id':id,'kind':'svg','x':x,'y':200,'w':160,'h':80,'svg':svg}
 def test_bounds(self):
  rows=self.run_case([self.obj('a','<rect width="160" height="80" fill="black"/><text x="0" y="10" font-size="40" fill="white">Text</text>')]);self.assertTrue(any(v['type']=='text_bounds' for v in rows))
 def test_overlap(self):
  rows=self.run_case([self.obj(k,'<text x="10" y="40" font-size="30" fill="white">Text</text>') for k in ['a','b']]);self.assertTrue(any(v['type']=='text_overlap' for v in rows))
 def test_graphic(self):
  objs=[self.obj('a','<text x="10" y="40" font-size="30" fill="white">Text</text>'),self.obj('b','<circle cx="30" cy="30" r="24" fill="red"/>')]
  self.assertTrue(any(v['type']=='graphic_over_text' for v in self.run_case(objs)))
  objs[1]['allow_overlap']=True;self.assertFalse(any(v['type']=='graphic_over_text' for v in self.run_case(objs)))
if __name__=='__main__':unittest.main()
