#!/usr/bin/env python3
"""Pixel-ink layout lint using Lesson's rasterizer, placement and text drawing.
Coordinates are output pixels; time is absolute, scene_time is relative.
Repeated samples of the same scene/type/object pair are grouped, retaining times.
"""
import argparse
import bisect
import copy
import io
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'.runtime'))
import numpy as np
from PIL import Image, ImageDraw
if __package__:
    from . import render_explained_animation as r
else:
    import render_explained_animation as r


def tag(e):return e.tag.split('}')[-1]


def partition(o, root, scale, mode):
    """Keep SVG hierarchy/transforms/styles; hide painted primitives only."""
    math_object=r.is_math(o)
    tree=ET.fromstring(r.svg(r.math_fragment(o,root) if math_object else o.get('svg',''),o['w'],o['h']))
    rects=[e for e in tree.iter() if tag(e)=='rect']
    selected=max(rects,key=lambda e:float(e.get('width',0))*float(e.get('height',0)),default=None)
    for e in tree.iter():
        t=tag(e)
        if math_object and mode!='text':
            e.set('opacity','0')
        if not math_object and mode=='text' and t in ('rect','circle','ellipse','line','polyline','polygon','path','image','use'):
            e.set('opacity','0')
        if mode=='graphics' and t=='text':e.set('opacity','0')
        if mode=='container':
            if t in ('rect','circle','ellipse','line','polyline','polygon','path','image','use','text'):
                if e is selected:e.set('fill','white');e.set('stroke','none');e.set('opacity','1');e.attrib.pop('style',None)
                else:e.set('opacity','0')
    if mode=='container' and selected is None:return None
    # Expanded viewport preserves ink clipped by the production object's viewport.
    pad=128 if mode=='text' else 0
    tree.set('width',str(o['w']+pad*2));tree.set('height',str(o['h']+pad*2))
    tree.set('viewBox',f'{-pad} {-pad} {o["w"]+pad*2} {o["h"]+pad*2}')
    im=Image.open(io.BytesIO(r.cairosvg.svg2png(bytestring=ET.tostring(tree),scale=scale))).convert('RGBA')
    return im,pad*scale


def box(im,xy=(0,0),threshold=8):
    b=im.getchannel('A').point(lambda a:255 if a>threshold else 0).getbbox()
    return None if b is None else [b[0]+xy[0],b[1]+xy[1],b[2]+xy[0],b[3]+xy[1]]


def intersection(a,b,tolerance=0):
    q=[max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])]
    return q if q[2]-q[0]>tolerance and q[3]-q[1]>tolerance else None


def samples(s,caps,cues=()):
    times={0,s['duration']-0.001}; times.update(n*.5 for n in range(math.ceil(s['duration']*2)))
    events=[]
    for o in s['objects']:
        st=o.get('start',0);events.extend([st,st+o.get('fade',.35),o.get('end',s['duration']),o.get('dim_at',0),st+o.get('reveal_duration',1.2)])
        if 'move' in o:events.extend([o['move']['start'],o['move']['start']+o['move']['duration']])
        for key in ('path','scale','opacity_keys'):
            if isinstance(o.get(key),list):events.extend(v[0] for v in o[key])
        for key in ('value_label','signed_bar'):
            events.extend(v[0] for v in o.get(key,{}).get('keys',[]))
    for cue in cues:
        events.extend(cue[k] for k in ('visual_time','speech_time') if k in cue)
    for a,b,_ in caps:events.extend([a-s['start'],b+.08-s['start']])
    for t in events:times.update([t-.001,t,t+.001])
    return sorted(round(t,6) for t in times if 0<=t<s['duration'])


def scan(path,output=None,scale=None):
    path=Path(path).resolve();output=Path(output) if output else path.parent/'layout-lint';output.mkdir(parents=True,exist_ok=True)
    lesson=r.Lesson(path,scale);sc=lesson.scale;issues={};sample_count=0;unsupported=[]
    def issue(i,t,kind,ids,boxes,severity='error'):
        key=(i,kind,tuple(ids));absolute=round(lesson.scenes[i]['start']+t,6)
        if key in issues:issues[key]['times'].append(absolute);return
        valid=[b for b in boxes if b];union=[min(b[0] for b in valid),min(b[1] for b in valid),max(b[2] for b in valid),max(b[3] for b in valid)]
        crop=[max(0,math.floor(union[0]-20)),max(0,math.floor(union[1]-20)),min(lesson.width,math.ceil(union[2]+20)),min(lesson.height,math.ceil(union[3]+20))]
        filename=f'issue-{len(issues)+1:04}.png';lesson.frame(absolute).crop(crop).save(output/filename)
        issues[key]={'scene':i+1,'time':absolute,'scene_time':t,'object_ids':ids,'type':kind,'severity':severity,'pixel_boxes':boxes,'times':[absolute],'crop':filename,'crop_box':crop}
    for i,s in enumerate(lesson.scenes):
        assets=[];overlay_cache={}
        for o in s['objects']:
            if o['kind']=='image':
                unsupported.append({'scene':i+1,'object_id':o['id'],'reason':'Raster image text is not OCR-classified'});assets.append(None);continue
            asset={k:partition(o,lesson.root,sc,k) for k in ('text','graphics','container')}
            raw,pad=asset['text'];asset['text_box']=box(raw);asset['scaled_boxes']={};asset['base_text']=raw.crop((round(pad),round(pad),round(pad+o['w']*sc),round(pad+o['h']*sc)));assets.append(asset)
        for t in samples(s,lesson.caps,[c for c in lesson.spec.get('cue_audit',[]) if c.get('scene')==i+1]):
            sample_count+=1;texts=[];graphics=[]
            for o,asset in zip(s['objects'],assets):
                if asset is None:continue
                # Exact renderer visibility, motion, scaling, signed bars, reveal and opacity.
                raw=asset['graphics'][0];placed=lesson.object_layer(o,raw,t,s)
                if placed is None:continue
                work,x,y=placed
                gb=box(work,(x,y),204)
                if gb:graphics.append((o,work,x,y,gb))
                rawtext,pad=asset['text'];base=asset['base_text']
                tx=lesson.object_layer(o,base,t,s)
                tb=box(tx[0],(x,y))
                # Also test unclipped text at the same transformed scale for bounds.
                if asset['text_box'] and (box(work) is not None or tb):
                    sx=tx[0].width/base.width;sy=tx[0].height/base.height
                    dims=(max(1,round(rawtext.width*sx)),max(1,round(rawtext.height*sy)))
                    if dims not in asset['scaled_boxes']:
                        asset['scaled_boxes'][dims]=box(rawtext.resize(dims,Image.Resampling.LANCZOS))
                    rb=asset['scaled_boxes'][dims];ox=x-round(pad*sx);oy=y-round(pad*sy)
                    fb=None if rb is None else [rb[0]+ox,rb[1]+oy,rb[2]+ox,rb[3]+oy]
                    if fb:
                        container=asset['container'];cb=None
                        if container:
                            cp=lesson.object_layer(o,container[0],t,s);cb=box(cp[0],(x,y),0)
                        bounds=cb or [0,0,lesson.width,lesson.height];margin=4
                        if r.is_math(o):
                            viewport=[x,y,x+tx[0].width,y+tx[0].height]
                            if fb[0]<viewport[0]-1 or fb[1]<viewport[1]-1 or fb[2]>viewport[2]+1 or fb[3]>viewport[3]+1:
                                issue(i,t,'math_clipping',[o['id']],[fb,viewport])
                        if fb[0]<bounds[0]+margin or fb[1]<bounds[1]+margin or fb[2]>bounds[2]-margin or fb[3]>bounds[3]-margin:
                            issue(i,t,'text_bounds',[o['id']],[fb,bounds])
                if tb:texts.append((o['id'],tb))
                label=lesson.value_label(o,t,x,y)
                if label:
                    im=Image.new('RGBA',(lesson.width,lesson.height));r.ImageDraw.Draw(im).text(label[0],label[1],font=r.getfont(round(22*sc)),fill=r.INK)
                    lb=box(im)
                    if lb:texts.append((o['id'],lb))
            # Use renderer's exact title, chapter, source and subtitle draw calls.
            absolute=s['start']+t;j=bisect.bisect_right(lesson.capstarts,absolute)-1
            cap=j if j>=0 and absolute<=lesson.caps[j][1]+.08 else -1
            if cap not in overlay_cache:
                sink=[];lesson.frame(absolute,text_sink=sink);overlay_cache[cap]=[(f'@overlay-{n}',b) for n,im in enumerate(sink) if (b:=box(im))]
            texts.extend(overlay_cache[cap])
            for n,(oid,b) in enumerate(texts):
                for pid,c in texts[n+1:]:
                    if oid!=pid and intersection(b,c,2):issue(i,t,'text_overlap',[oid,pid],[b,c])
                for o,im,x,y,g in graphics:
                    if o['id']==oid or o.get('allow_overlap') is True:continue
                    overlap=intersection(b,g)
                    if not overlap:continue
                    q=[round(overlap[0]-x),round(overlap[1]-y),round(overlap[2]-x),round(overlap[3]-y)]
                    pixels=int(np.count_nonzero(np.asarray(im.getchannel('A').crop(q))>204))
                    if pixels>=max(8*sc*sc,.02*(b[2]-b[0])*(b[3]-b[1])):
                        issue(i,t,'graphic_over_text',[o['id'],oid],[g,b],'warning')
        print(f'layout scene {i+1}/{len(lesson.scenes)}: {len(issues)} grouped issues',flush=True)
    rows=list(issues.values());contacts=[]
    for offset in range(0,len(rows),12):
        group=rows[offset:offset+12];thumbs=[]
        for rw in group:
            with Image.open(output/rw['crop']) as src:im=src.convert('RGB')
            im.thumbnail((640,10000));thumbs.append(im)
        height=sum(max(im.height for im in thumbs[j:j+3])+40 for j in range(0,len(thumbs),3))
        sheet=Image.new('RGB',(1980,height),'#162030');d=ImageDraw.Draw(sheet);y=0
        for j in range(0,len(group),3):
            height=0
            for k,rw in enumerate(group[j:j+3]):
                im=thumbs[j+k];sheet.paste(im,(k*660,y+30));d.text((k*660,y+4),f"{rw['crop']} S{rw['scene']} {rw['time']:.3f}s",fill='white');height=max(height,im.height)
            y+=height+40
        name=f'contact-{offset//12+1:03}.png';sheet.save(output/name);contacts.append(name)
    report={'spec':str(path),'scale':sc,'sample_count':sample_count,'errors':sum(v['severity']=='error' for v in rows),'warnings':sum(v['severity']=='warning' for v in rows),'grouping':'scene/type/ordered object IDs; times retains every hit','limitations':unsupported,'issues':rows,'contacts':contacts}
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (output/'report.md').write_text(f"# Layout lint\n\n{report['errors']} errors / {report['warnings']} warnings; {sample_count} samples. Coordinates: output pixels; crops: 1:1.\n\n"+'\n'.join(f"- S{v['scene']} {v['time']:.3f}s {v['type']} {', '.join(v['object_ids'])}: [{v['crop']}]({v['crop']})" for v in rows)+'\n\nContacts: '+', '.join(contacts)+'\n\nRaster image text is not OCR-classified. Issues are grouped; report.json retains all sample times.\n')
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('spec',type=Path);ap.add_argument('--output',type=Path);ap.add_argument('--scale',type=float);a=ap.parse_args();report=scan(a.spec,a.output,a.scale);print(json.dumps({k:report[k] for k in ('errors','warnings','sample_count')}));return int(report['errors']>0)
if __name__=='__main__':raise SystemExit(main())
