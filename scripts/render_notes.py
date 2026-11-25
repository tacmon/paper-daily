#!/usr/bin/env python3
"""Render Markdown notes with offline native MathML (requires Pandoc).

This checks conversion, not mathematical correctness or visual readability.
The Markdown and HTML must share a directory so relative links stay valid.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


TEMPLATE = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="Paper Daily / Pandoc / native MathML">
<title>$pagetitle$</title>
<style>
:root{color-scheme:light;--ink:#203244;--muted:#617485;--accent:#126c73;--line:#dbe4e8}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:24px}
body{margin:0;background:#f5f7f8;color:var(--ink);font:17px/1.9 system-ui,-apple-system,"Noto Sans CJK SC",sans-serif}
.layout{max-width:1260px;margin:0 auto;display:grid;grid-template-columns:240px minmax(0,1fr);gap:42px;padding:38px 28px 80px}
aside{align-self:start;position:sticky;top:30px;max-height:calc(100vh - 60px);overflow:auto;font-size:13px;line-height:1.65}
.brand{font-size:11px;letter-spacing:.17em;font-weight:750;color:var(--accent);margin:0 0 24px}
.nav-title{font-weight:700;margin-bottom:12px}nav ul{list-style:none;padding-left:0;margin:0}nav>ul>li>a{display:none}nav li ul{padding:0}nav a{display:block;padding:7px 8px;border-left:2px solid var(--line);text-decoration:none;color:var(--muted)}nav a:hover{border-color:var(--accent);background:#eaf2f3}
main{min-width:0;background:#fff;border:1px solid var(--line);border-radius:14px;padding:40px 46px 54px;box-shadow:0 8px 40px #153c4d06}
h1{font-size:32px;line-height:1.4;letter-spacing:-.025em;margin:0 0 20px;color:#163b50}h2{font-size:24px;line-height:1.5;margin:54px 0 20px;padding-top:20px;border-top:1px solid var(--line)}h3{font-size:19px;line-height:1.55;margin:30px 0 12px;color:var(--accent)}p{margin:14px 0}strong{font-weight:700}a{color:#146c8d;text-underline-offset:3px;overflow-wrap:anywhere}
blockquote{margin:24px 0;padding:10px 20px;background:#eff6f6;border-left:4px solid #37939a;border-radius:0 8px 8px 0}blockquote p{margin:6px 0}li{margin:8px 0}ol,ul{padding-left:1.55em}
table{display:block;overflow-x:auto;border-collapse:collapse;max-width:100%;margin:24px 0;font-size:15px;line-height:1.75;font-variant-numeric:tabular-nums}th{background:#eef4f6;font-weight:650}td,th{padding:12px 14px;text-align:left;border:1px solid var(--line);min-width:95px}tbody tr:nth-child(even){background:#fafcfc}
code{font: .87em/1.65 ui-monospace,"DejaVu Sans Mono",monospace;background:#edf2f5;padding:2px 5px;border-radius:4px;overflow-wrap:anywhere}pre{overflow:auto;background:#edf2f5;padding:16px;border-radius:8px}pre code{padding:0}img{max-width:100%;height:auto}
math{font-family:"STIX Two Math","Cambria Math","Latin Modern Math",math;font-size:1.08em}.equation{display:block;overflow-x:auto;max-width:100%;padding:18px 8px;margin:24px 0;background:#f8fafb;border:1px solid #e4ebef;border-radius:8px}math[display="block"]{margin:0}math[display="inline"]{white-space:nowrap}
.foot{margin-top:50px;padding-top:18px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}section{scroll-margin-top:24px}
@media(max-width:1000px){.layout{grid-template-columns:190px minmax(0,1fr);gap:20px;padding:24px 18px}main{padding:30px 28px}}
@media(max-width:760px){body{font-size:16px}.layout{display:block;padding:18px 12px 40px}aside{position:static;max-height:none;margin:0 8px 24px}aside .brand{margin-bottom:12px}nav ul{columns:2;column-gap:14px}nav li ul{columns:1}nav>ul{columns:1}nav li{break-inside:avoid;margin:0}nav a{padding:5px 8px;font-size:12px}main{padding:26px 20px}h1{font-size:27px}h2{font-size:22px;margin-top:40px}math[display="block"]{font-size:1em}.equation{padding:16px 6px}td,th{padding:10px}}
@media print{body{background:#fff;font-size:11pt}.layout{display:block;padding:0}aside{display:none}main{border:0;box-shadow:none;padding:0}h2,h3{break-after:avoid}blockquote,math[display="block"]{break-inside:avoid}a{color:inherit}table{font-size:10pt}section{break-inside:auto}}
</style>
</head>
<body><div class="layout"><aside aria-label="笔记目录"><p class="brand">PAPER DAILY · 精读笔记</p><div class="nav-title">阅读路线</div><nav>$toc$</nav></aside><main>
$body$
<footer class="foot">由同目录 Markdown 生成 · 公式采用浏览器原生 MathML · 无需联网加载公式脚本<br>数学推导、实验证据和研究假设请结合原文定位阅读。</footer>
</main></div></body></html>
'''


def render(source, output, title=None):
    source, output = Path(source).resolve(), Path(output).resolve()
    if source.suffix != '.md' or output.suffix != '.html':
        raise ValueError('input must be .md and output must be .html')
    if source.parent != output.parent:
        raise ValueError('keep Markdown and HTML in the same directory for relative links')
    if not shutil.which('pandoc'):
        raise RuntimeError('Pandoc is required; no unrendered formula fallback is published')
    content = source.read_text(encoding='utf-8')
    heading = re.search(r'^#\s+(.+)$', content, re.M)
    title = title or (heading.group(1) if heading else source.stem)
    with tempfile.TemporaryDirectory(prefix='paper-notes-') as temporary:
        template = Path(temporary) / 'template.html'
        template.write_text(TEMPLATE, encoding='utf-8')
        result = subprocess.run([
            'pandoc', str(source), '--from=markdown+tex_math_dollars', '--to=html5',
            '--standalone', '--mathml', '--section-divs', '--toc', '--toc-depth=2',
            '--fail-if-warnings', '--template', str(template),
            '--metadata', 'pagetitle=' + title,
        ], capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Pandoc conversion failed')
    # A failed formula conversion must not replace an existing good snapshot.
    page = result.stdout
    if 'class="math' in page and '<math' not in page:
        raise RuntimeError('formula spans present without MathML')
    page = re.sub(r'(<math display="block".*?</math>)',
                  r'<span class="equation">\1</span>', page, flags=re.S)
    temporary_output = output.with_suffix('.html.tmp')
    temporary_output.write_text(page, encoding='utf-8')
    temporary_output.replace(output)
    return {'output': str(output), 'mathml_total': page.count('<math '),
            'display_math': len(re.findall(r'<math\s+display="block"', page)),
            'renderer': 'pandoc-native-mathml', 'visual_review_required': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--title')
    args = parser.parse_args()
    print(json.dumps(render(args.source, args.output or args.source.with_suffix('.html'), args.title), ensure_ascii=False))


if __name__ == '__main__':
    main()
