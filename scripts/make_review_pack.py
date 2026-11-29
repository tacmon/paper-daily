#!/usr/bin/env python3
"""Build the stage-C review pack without any model call.

    python3 scripts/make_review_pack.py <run-dir>

Reads <run-dir>/review_times.json written by stage A:
    {"paper_dir": "papers/<id>",
     "key_times": [{"t": 171.2, "label": "s05 0.59 appears"}, ...],   # up to 8
     "dense_times": [{"t": 300.0, "label": "s09 densest"}, ...]}      # up to 6
and writes <run-dir>/review-pack/: per-scene contact sheets (3 frames per scene,
<= 2000 px wide), key-time before/after pairs, 1:1 crops of dense frames, PPT
page thumbnails, plus README.md with lint, loudness and duration facts.
Missing inputs are reported in README instead of failing the run.
"""
import json, os, subprocess, sys, glob, shutil, tempfile
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), '..'))
FONT = next((f for f in glob.glob('/usr/share/fonts/**/NotoSansCJK-Regular.ttc', recursive=True)), None)


def ffmpeg():
    sys.path.insert(0, os.path.join(ROOT, '.runtime'))
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def frame(ff, video, t, width=None):
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
        path = tmp.name
    vf = ['-vf', f'scale={width}:-1'] if width else []
    subprocess.run([ff, '-loglevel', 'error', '-y', '-ss', f'{max(t, 0):.3f}', '-i', video,
                    '-frames:v', '1', *vf, path], check=True)
    im = Image.open(path).convert('RGB'); os.unlink(path)
    return im


def label(im, text):
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(FONT, 22) if FONT else ImageFont.load_default()
    d.rectangle([0, 0, im.width, 34], fill=(0, 0, 0))
    d.text((8, 4), text, fill=(255, 220, 90), font=font)
    return im


def grid(images, cols, out):
    w, h = images[0].size
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new('RGB', (w * cols, h * rows), (30, 30, 30))
    for i, im in enumerate(images):
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    if sheet.width > 2000:
        sheet = sheet.resize((2000, sheet.height * 2000 // sheet.width))
    sheet.save(out, quality=88)


def main():
    run_dir = os.path.realpath(sys.argv[1])
    spec = json.load(open(os.path.join(run_dir, 'review_times.json')))
    paper = os.path.join(ROOT, spec['paper_dir'])
    mp = os.path.join(paper, 'metadata.json')
    meta = json.load(open(mp)) if os.path.exists(mp) else {}  # a revisions/ work dir has no metadata
    art = meta.get('artifacts', {})
    video = os.path.join(paper, art.get('video', 'video.mp4'))
    out = os.path.join(run_dir, 'review-pack'); os.makedirs(out, exist_ok=True)
    notes, made = [], []
    if not os.path.exists(video):
        notes.append(f'**视频不存在**：{os.path.relpath(video, ROOT)}。媒体任务失败或未完成，C 段应先处理媒体。')
    else:
        ff = ffmpeg()
        tl = json.load(open(os.path.join(paper, art.get('timeline', 'timeline.json'))))
        scenes = tl.get('slides', [])
        thumbs = []
        for s in scenes:
            for frac in (0.15, 0.5, 0.9):
                t = s['start'] + frac * s['duration']
                thumbs.append(label(frame(ff, video, t, 640), f"{s['id']} {t:.1f}s"))
        for k in range(0, len(thumbs), 18):
            p = os.path.join(out, f'contact-{k // 18 + 1:02d}.jpg'); grid(thumbs[k:k + 18], 3, p); made.append(p)
        for i, kt in enumerate(spec.get('key_times', [])[:8], 1):
            pair = [label(frame(ff, video, kt['t'] - 0.6, 960), f"before {kt['t'] - 0.6:.1f}s"),
                    label(frame(ff, video, kt['t'] + 0.6, 960), f"after {kt['t'] + 0.6:.1f}s  {kt.get('label', '')}")]
            p = os.path.join(out, f'key-{i:02d}.jpg'); grid(pair, 2, p); made.append(p)
        for i, dt in enumerate(spec.get('dense_times', [])[:6], 1):
            im = frame(ff, video, dt['t'])
            w, h = im.size
            crop = im.crop((0, 0, min(w, 1600), min(h, 900)))
            p = os.path.join(out, f'dense-{i:02d}.png'); label(crop, f"1:1 {dt['t']:.1f}s {dt.get('label', '')}").save(p); made.append(p)
    pages = sorted(glob.glob(os.path.join(paper, 'slides-qa', 'page-*.png')))
    if pages:
        ims = [label(Image.open(p).convert('RGB').resize((640, 360)), os.path.basename(p)) for p in pages]
        p = os.path.join(out, 'slides.jpg'); grid(ims, 3, p); made.append(p)
    else:
        notes.append('没有 `slides-qa/page-*.png`：PPT 未逐页渲染或任务失败。')
    lint = os.path.join(paper, 'layout-lint', 'report.json')
    lint_line = '无 layout_lint 报告'
    if os.path.exists(lint):
        r = json.load(open(lint)); lint_line = f"layout_lint：错误 {r.get('errors')}，警告 {r.get('warnings')}，采样 {r.get('sample_count')}"
    audio = os.path.join(paper, art.get('audio_loudness_report', 'video.audio.json'))
    audio_line = '无响度报告'
    if os.path.exists(audio):
        a = json.load(open(audio)); m = a.get('after') or a.get('output') or a
        audio_line = f"响度报告：{json.dumps({k: m[k] for k in m if k in ('integrated_lufs', 'input_i', 'true_peak_dbtp', 'input_tp', 'lra', 'input_lra')}, ensure_ascii=False) or '见 ' + os.path.relpath(audio, ROOT)}"
    with open(os.path.join(out, 'README.md'), 'w') as f:
        f.write(f"# 审阅包（脚本生成，未经模型）\n\n论文：{spec['paper_dir']}\n\n")
        for n in notes:
            f.write(f'- {n}\n')
        f.write(f'- {lint_line}\n- {audio_line}\n')
        if os.path.exists(video):
            f.write(f"- 时间线时长：{tl.get('duration_seconds', 0):.1f} s，场景 {len(scenes)} 个\n")
            f.write('\n## 每场景旁白密度（上限 4.2 字/秒，见 ANIMATION_GUIDE P2）\n\n| 场景 | 时长 s | 字数 | 字/秒 | 最长停顿 s |\n|---|---|---|---|---|\n')
            total = 0
            for s in scenes:
                segs = s.get('segments', [])
                n = sum(len(''.join(g.get('text', '').split())) for g in segs); total += n
                rate = n / s['duration'] if s.get('duration') else 0
                gap = max((g.get('pause_after_ms', 0) for g in segs), default=0) / 1000
                f.write(f"| {s['id']} | {s['duration']:.1f} | {n} | {rate:.2f}{' **超**' if rate > 4.2 else ''} | {gap:.2f} |\n")
            f.write(f'\n全片 {total} 字（目标 3800–4500）。\n')
        f.write('\n## 文件\n\n' + ''.join(f'- `{os.path.basename(p)}`\n' for p in made))
    print(f'review pack: {len(made)} images, {len(notes)} notes -> {out}')


if __name__ == '__main__':
    main()
