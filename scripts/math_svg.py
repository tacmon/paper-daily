"""Offline Computer Modern math paths, content-addressed and atomically cached."""
import hashlib,json,re,subprocess,tempfile,os
from pathlib import Path
import xml.etree.ElementTree as ET

DEFAULT_VISUAL_SCALE = 1.2

def is_math(o):
    return 'latex' in o or o.get('kind',o.get('type'))=='math'

def formula(latex,cache):
    if re.search(r'[\u3400-\u9fff]',latex):raise ValueError('Keep Chinese explanation in ordinary text objects')
    key=hashlib.sha256(('cm-ams-display-v1\0'+latex).encode()).hexdigest()
    cache=Path(cache);cache.mkdir(parents=True,exist_ok=True);dest=cache/(key+'.svg')
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            d=Path(tmp)
            (d/'math.tex').write_text(r'\documentclass{article}\usepackage{amsmath,amssymb}\pagestyle{empty}\begin{document}\noindent $\displaystyle '+latex+r'$\end{document}')
            for cmd in (['latex','-no-shell-escape','-interaction=nonstopmode','-halt-on-error','math.tex'],['dvisvgm','--no-fonts','--exact','--bbox=min','-o','math.svg','math.dvi']):
                r=subprocess.run(cmd,cwd=d,capture_output=True,text=True,timeout=30)
                if r.returncode:raise ValueError('Math compilation failed: '+latex+'\n'+r.stdout[-2000:]+r.stderr[-1000:])
            os.replace(d/'math.svg',dest)
    tree=ET.fromstring(dest.read_text());vb=list(map(float,tree.attrib['viewBox'].split()))
    return tree,vb,key

def math_fragment(o,root):
    tree,(x,y,w,h),key=formula(o['latex'],Path(root)/'.math-cache')
    size=float(o.get('font_size',o.get('size',28)))*float(o.get('math_scale',1))*float(o.get('math_visual_scale',DEFAULT_VISUAL_SCALE))
    # TeX's default 10 pt is 9.96264 SVG units. Scale the em, never fit/shrink silently.
    scale=size/9.96264
    width,height=w*scale,h*scale
    anchor=o.get('anchor','left');vertical=o.get('valign','center')
    if anchor not in ('left','center','right') or vertical not in ('top','center','bottom'):raise ValueError('Invalid math alignment')
    dx={'left':2,'center':(o['w']-width)/2,'right':o['w']-width-2}[anchor]
    dy={'top':2,'center':(o['h']-height)/2,'bottom':o['h']-height-2}[vertical]
    # Prefix all glyph IDs: multiple formulas may share the same SVG document.
    for e in tree.iter():
        if 'id' in e.attrib:e.set('id',key+'-'+e.get('id'))
        for k,v in list(e.attrib.items()):
            if v.startswith('#') and (k.endswith('href')):e.set(k,'#'+key+'-'+v[1:])
    body=''.join(ET.tostring(e,encoding='unicode') for e in tree)
    from xml.sax.saxutils import quoteattr
    return f'<g fill={quoteattr(o.get("color","#eef4fc"))} transform="translate({dx} {dy}) scale({scale}) translate({-x} {-y})">{body}</g>'
