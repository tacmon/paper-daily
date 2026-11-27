#!/usr/bin/env python3
"""Render authored, word-timed SVG diagrams to a narrated video. No model calls.

The JSON contains editable vector layers and explicit reveal/move events.
Rasterization is a rendering step, not generative image creation. Source plots
are embedded with their axes and identified evidence boundaries.
"""
from __future__ import annotations
import argparse, bisect, hashlib, io, json, math, re, subprocess, sys, time
from pathlib import Path
from xml.sax.saxutils import escape
sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--runtime')+1]).resolve()) if '--runtime' in sys.argv else str(Path(__file__).resolve().parents[1]/'.runtime'))
import cairosvg
import cairocffi as cairo
from functools import lru_cache
_original_text_renderer = cairosvg.surface.TAGS["text"]
def _gray_text(surface,node,draw_as_text=False):
    options=surface.context.get_font_options();options.set_antialias(cairo.ANTIALIAS_GRAY);surface.context.set_font_options(options)
    return _original_text_renderer(surface,node,draw_as_text)
cairosvg.surface.TAGS["text"]=_gray_text
cairosvg.surface.TAGS["tspan"]=_gray_text
from PIL import Image, ImageDraw, ImageFont

if __package__:
    from .math_svg import is_math, math_fragment
else:
    from math_svg import is_math, math_fragment

W,H=1280,720
BG='#0c1726'; MUTED='#9fb2c9'; INK='#eef4fc'
FONT='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'

def save(p,d):
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');t.replace(p)

def svg(fragment,w,h):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{fragment}</svg>'

@lru_cache(maxsize=64)
def getfont(size):return ImageFont.truetype(FONT,size)

def wrap(text,width,size):
    font=getfont(size); lines=[];line=''
    for ch in text:
        if ch=='\n' or (line and font.getlength(line+ch)>width):
            lines.append(line);line=''
        if ch!='\n':line+=ch
    if line:lines.append(line)
    return lines

def text_svg(text,w,size=26,color=INK,weight=400):
    lines=wrap(text,w-6,size); lh=math.ceil(size*1.45)
    def spans(line):
        return ''.join('<tspan font-family="'+('Noto Sans CJK SC' if re.search(r'[\u3400-\u9fff，。；：！？、（）]',run) else 'DejaVu Sans')+'">'+escape(run)+'</tspan>' for run in re.findall(r'[\u3400-\u9fff，。；：！？、（）]+|[^\u3400-\u9fff，。；：！？、（）]+',line))
    return ''.join(f'<text x="2" y="{size+i*lh}" font-family="Noto Sans CJK SC" font-size="{size}" font-weight="{weight}" fill="{color}">{spans(line)}</text>' for i,line in enumerate(lines)),len(lines)*lh+8

def raster(o,root,output_scale=1):
    target=(round(o['w']*output_scale),round(o['h']*output_scale))
    if o['kind']=='image':
        im=Image.open((root/o['path']).resolve()).convert('RGBA')
        if o.get('crop'):im=im.crop(tuple(o['crop']))
        scale=min(target[0]/im.width,target[1]/im.height)
        im=im.resize((round(im.width*scale),round(im.height*scale)),Image.Resampling.LANCZOS)
        canvas=Image.new('RGBA',target);canvas.paste(im,(0,0));return canvas
    source=svg(math_fragment(o,root) if is_math(o) else o['svg'],o['w'],o['h'])
    return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=source.encode(),output_width=target[0],output_height=target[1]))).convert('RGBA')

def fraction(t,start,duration):
    x=max(0,min(1,(t-start)/max(duration,.001)));return x*x*(3-2*x)

def caption_rows(path):
    rows=[]
    for block in path.read_text().strip().split('\n\n'):
        lines=block.splitlines()
        if len(lines)<3:continue
        def sec(s):
            h,m,x=s.replace(',','.').split(':');return int(h)*3600+int(m)*60+float(x)
        a,b=lines[1].split(' --> ');rows.append((sec(a),sec(b),' '.join(lines[2:])))
    return rows

class Lesson:
    def __init__(self,path,scale=None):
        self.root=path.parent;self.spec=json.loads(path.read_text());self.scenes=self.spec['scenes']
        self.scale=self.spec.get('output_scale',1) if scale is None else scale
        if self.scale not in (1,1.5,2,3):raise ValueError('Output scale must be 1, 1.5, 2 or 3')
        self.width,self.height=round(W*self.scale),round(H*self.scale)
        self.starts=[s['start'] for s in self.scenes];self.cache={};self.frames={};self.backgrounds={};self.caption_cache={}
        self.caps=caption_rows(self.root/'subtitles.srt');self.capstarts=[c[0] for c in self.caps]
    def preload(self,i):
        if i in self.cache:return
        s=self.scenes[i]; self.cache={i:[raster(o,self.root,self.scale) for o in s['objects']]}
    def object_layer(self,o,layer,t,s):
        st=o.get('start',0);end=o.get('end',s['duration']);fade=o.get('fade',.35)
        if t<st or t>=end:return None
        opacity=o.get('opacity',1)*fraction(t,st,fade)
        if 'dim_at' in o and t>=o['dim_at']:opacity*=o.get('dim_to',.3)
        if end<s['duration']:opacity*=fraction(end-t,0,min(fade,end-st))
        if 'opacity_keys' in o:
            keys=o['opacity_keys'];q=max(0,bisect.bisect_right([v[0] for v in keys],t)-1);aa=keys[q];bb=keys[min(q+1,len(keys)-1)];opacity*=aa[1]+(bb[1]-aa[1])*fraction(t,aa[0],bb[0]-aa[0])
        x,y=o['x'],o['y']
        if 'move' in o:
            m=o['move'];f=fraction(t,m['start'],m['duration']);x+=m['dx']*f;y+=m['dy']*f
        if isinstance(o.get('path'),list):
            frames=o['path']; q=max(0,bisect.bisect_right([v[0] for v in frames],t)-1); a=frames[q]; b=frames[min(q+1,len(frames)-1)]; f=fraction(t,a[0],b[0]-a[0]); x=a[1]+(b[1]-a[1])*f; y=a[2]+(b[2]-a[2])*f
        work=layer
        if 'signed_bar' in o:
            z=o['signed_bar'];ks=z['keys'];q=max(0,bisect.bisect_right([v[0] for v in ks],t)-1);aa=ks[q];bb=ks[min(q+1,len(ks)-1)];v=aa[1]+(bb[1]-aa[1])*fraction(t,aa[0],bb[0]-aa[0]);hh=max(1,round(abs(v)*z['factor']*self.scale));work=layer.resize((layer.width,hh));y=z['baseline']-max(v,0)*z['factor']
        if 'scale' in o:
            frames=o['scale']; q=max(0,bisect.bisect_right([v[0] for v in frames],t)-1); a=frames[q]; b=frames[min(q+1,len(frames)-1)]; f=fraction(t,a[0],b[0]-a[0]); sx=a[1]+(b[1]-a[1])*f; sy=a[2]+(b[2]-a[2])*f
            work=layer.resize((max(1,round(layer.width*sx)),max(1,round(layer.height*sy))),Image.Resampling.LANCZOS)
        if o.get('reveal'):
            f=fraction(t,st,o.get('reveal_duration',1.2));work=layer.copy()
            mask=Image.new('L',layer.size,0);md=ImageDraw.Draw(mask)
            if o['reveal']=='up':md.rectangle((0,round(layer.height*(1-f)),layer.width,layer.height),fill=255)
            elif o['reveal']=='down':md.rectangle((0,0,layer.width,round(layer.height*f)),fill=255)
            elif o['reveal']=='left':md.rectangle((round(layer.width*(1-f)),0,layer.width,layer.height),fill=255)
            else:md.rectangle((0,0,round(layer.width*f),layer.height),fill=255)
            from PIL import ImageChops
            work.putalpha(ImageChops.multiply(work.getchannel('A'),mask))
        if o.get('reveal') and 'scale' in o:
            work=work.resize((max(1,round(layer.width*sx)),max(1,round(layer.height*sy))),Image.Resampling.LANCZOS)
        if opacity<.999:
            if work is layer:work=layer.copy()
            work.putalpha(work.getchannel('A').point(lambda a:int(a*opacity)))
        return work,round(x*self.scale),round(y*self.scale)

    def value_label(self,o,t,x,y):
        if 'value_label' not in o:return None
        z=o['value_label'];keys=z['keys'];q=max(0,bisect.bisect_right([v[0] for v in keys],t)-1);aa=keys[q];bb=keys[min(q+1,len(keys)-1)]
        v=aa[1]+(bb[1]-aa[1])*fraction(t,aa[0],bb[0]-aa[0])
        return (round(x+z['dx']*self.scale),round(y+z['dy']*self.scale)),f'{v:.2f}'

    def frame(self,absolute, text_sink=None):
        i=max(0,bisect.bisect_right(self.starts,absolute)-1);s=self.scenes[i];t=absolute-s['start'];self.preload(i)
        def draw_text(draw,xy,txt,**kwargs):
            draw.text(xy,txt,**kwargs)
            if text_sink is not None:
                mask=Image.new('RGBA',(self.width,self.height));ImageDraw.Draw(mask).text(xy,txt,**kwargs)
                text_sink.append(mask)
        font=lambda size:getfont(round(size*self.scale))
        pos=lambda values:tuple(round(v*self.scale) for v in values)
        if i not in self.backgrounds or text_sink is not None:
            im=Image.new('RGB',(self.width,self.height),BG);d=ImageDraw.Draw(im)
            phases=self.spec.get('chapters',['问题与建模','信号与算法','实验与边界','研究连接','回顾'])
            x=42
            for k,p in enumerate(phases):
                color='#5bd4d4' if k==s['chapter'] else '#657d99'
                draw_text(d,pos((x,22)),p,font=font(16),fill=color);x+=155
            draw_text(d,pos((42,58)),s['title'],font=font(32),fill=INK)
            draw_text(d,pos((1168,27)),f'{i+1:02}/{len(self.scenes):02}',font=font(18),fill=MUTED)
            self.backgrounds={i:im}
        im=self.backgrounds[i].copy()
        for o,layer in zip(s['objects'],self.cache[i]):
            placed=self.object_layer(o,layer,t,s)
            if placed is None:continue
            work,x,y=placed
            im.paste(work,(x,y),work)
            label=self.value_label(o,t,x,y)
            if label:
                xy,txt=label;ImageDraw.Draw(im).text(xy,txt,font=font(22),fill=INK)
        d=ImageDraw.Draw(im)
        d.line(pos((42,602,1238,602)),fill='#2b3c51',width=max(1,round(self.scale)))
        source=s['source']
        if len(source)>87:source=source[:84]+'…'
        draw_text(d,pos((42,608)),source,font=font(14),fill=MUTED)
        d.rectangle(pos((0,639,W,H)),fill='#06101e')
        j=bisect.bisect_right(self.capstarts,absolute)-1
        if j>=0 and self.caps[j][0]<=absolute<=self.caps[j][1]+.08:
            lines=wrap(self.caps[j][2],1190,27)
            for n,line in enumerate(lines[:2]):
                tw=d.textlength(line,font=font(27));draw_text(d,((self.width-tw)/2,round((650+n*34)*self.scale)),line,font=font(27),fill='#f5f7ff')
        return im
    def verify(self):
        errors=[]
        if not self.scenes:raise ValueError('No scenes')
        cursor=0
        for i,s in enumerate(self.scenes):
            if s['duration']<=0 or abs(s['start']-cursor)>.001:errors.append([i+1,'scene','timeline'])
            cursor=s['start']+s['duration']
            for o in s['objects']:
                if min(o['x'],o['y'])<0 or o['x']+o['w']>W or o['y']+o['h']>602:errors.append([i+1,o['id'],'bounds'])
                start=o.get('start',0);end=o.get('end',s['duration'])
                if not 0<=start<end<=s['duration']+.001:errors.append([i+1,o['id'],'timing'])
                if 'move' in o:
                    m=o['move'];x=o['x']+m['dx'];y=o['y']+m['dy']
                    if min(x,y)<0 or x+o['w']>W or y+o['h']>602:errors.append([i+1,o['id'],'move bounds'])
        if abs(cursor-self.spec['duration'])>.001:errors.append(['duration','timeline mismatch'])
        if errors:raise ValueError(errors)
        return {'scenes':len(self.scenes),'objects':sum(len(s['objects']) for s in self.scenes),'word_timing_cues':len(self.spec['cue_audit']),'bounds_passed':True,'output_width':self.width,'output_height':self.height,'native_render_scale':self.scale}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('spec',type=Path);ap.add_argument('--runtime',type=Path,required=True);ap.add_argument('--skip-layout-lint',action='store_true');ap.add_argument('--preview',action='store_true');ap.add_argument('--scene',type=int);ap.add_argument('--fps',type=int,default=24);ap.add_argument('--scale',type=float,choices=[1,1.5,2,3]);ap.add_argument('--crf',type=int,default=16);a=ap.parse_args()
    if not 0<=a.crf<=51:ap.error('CRF must be between 0 and 51')
    render_scale=a.scale if a.scale is not None else json.loads(a.spec.read_text()).get('output_scale',2)
    lesson=Lesson(a.spec.resolve(),render_scale);root=lesson.root;qa=root/'animation-qa';qa.mkdir(exist_ok=True)
    if not a.skip_layout_lint:
        from layout_lint import scan
        report=scan(a.spec.resolve(), scale=render_scale)
        if report['errors']:
            print('Layout errors: '+str(root/'layout-lint/report.json'),file=sys.stderr);raise SystemExit(1)
    save(qa/'structure.json',lesson.verify())
    if a.preview:
        selected=[a.scene-1] if a.scene else range(len(lesson.scenes))
        for i in selected:
            s=lesson.scenes[i]
            for tag,rel in [('early',s['duration']*.25),('late',s['duration']*.82)]:lesson.frame(s['start']+rel).save(qa/f'scene-{i+1:02}-{tag}.png')
        print('Preview frames saved',flush=True);return
    sys.path.insert(0,str(a.runtime.resolve()));import imageio_ffmpeg
    exe=imageio_ffmpeg.get_ffmpeg_exe();total=lesson.spec['duration'];first=0
    if a.scene:
        row=lesson.scenes[a.scene-1];first=row['start'];total=row['duration']
    output=root/('video.mp4' if not a.scene else f'preview-scene-{a.scene:02}.mp4')
    tmp=output.with_suffix('.partial.mp4');log=root/'animation-encode.log';status=root/'animation-status.json';started=time.monotonic()
    with log.open('w') as err:
        proc=subprocess.Popen([exe,'-hide_banner','-loglevel','warning','-nostdin','-y','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{lesson.width}x{lesson.height}','-framerate',str(a.fps),'-i','pipe:0','-ss',str(first),'-i',str(root/'narration.wav'),'-t',str(total),'-c:v','libx264','-threads','4','-preset','fast','-crf',str(a.crf),'-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(tmp)],stdin=subprocess.PIPE,stderr=err)
        try:
            count=math.ceil(total*a.fps)
            for frame in range(count):
                proc.stdin.write(lesson.frame(first+frame/a.fps).tobytes())
                if frame%(a.fps*10)==0:
                    elapsed=time.monotonic()-started;remaining=(count-frame)*elapsed/max(frame,1)
                    save(status,{'phase':'rendering','pid':__import__('os').getpid(),'encoder_pid':proc.pid,'frames':frame,'total_frames':count,'elapsed_seconds':round(elapsed,2),'eta_seconds':round(remaining,1) if frame else None})
            proc.stdin.close();code=proc.wait()
            if code:raise RuntimeError(f'Encoder exited {code}: {log.read_text()[-1000:]}')
            save(status,{'phase':'audio_mastering','frames':count,'total_frames':count})
            from normalize_video_audio import finish_render
            finish_render(exe,tmp,output,target_i=-14,target_tp=-1.5,target_lra=7)
            tmp.unlink()
            save(status,{'phase':'complete','exit_code':code,'duration_seconds':total,'frames':count,'elapsed_seconds':round(time.monotonic()-started,2),'video':str(output),'width':lesson.width,'height':lesson.height,'crf':a.crf,'native_render_scale':lesson.scale,'audio_loudness_report':str(output.with_suffix('.audio.json'))})
        except BaseException as exc:
            if proc.poll() is None:proc.terminate();proc.wait()
            save(status,{'phase':'failed','error':str(exc)});raise
    print(output,flush=True)

if __name__=='__main__':main()
