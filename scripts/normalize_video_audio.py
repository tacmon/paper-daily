#!/usr/bin/env python3
"""Two-pass loudness normalization; copy video and verify the encoded audio.

Never overwrites the input or an existing output. Requires FFmpeg with loudnorm.
LUFS are measured on the encoded channel layout, without dual-mono compensation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


def executable(runtime=None):
    found = shutil.which('ffmpeg')
    if found:
        return found
    if runtime:
        sys.path.insert(0, str(Path(runtime).resolve()))
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as exc:
        raise RuntimeError('FFmpeg not found; provide --runtime or install FFmpeg') from exc


def run(ffmpeg, args):
    result = subprocess.run([str(ffmpeg), '-hide_banner', '-nostdin', *args],
                            capture_output=True, text=True, timeout=900)
    if result.returncode:
        raise RuntimeError(result.stderr[-3000:])
    return result


def stats_from_log(log):
    for block in reversed(re.findall(r'\{[^{}]+\}', log, flags=re.S)):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if 'input_i' in data:
            for key in ('input_i', 'input_tp', 'input_lra', 'input_thresh', 'target_offset'):
                if not math.isfinite(float(data[key])):
                    raise ValueError('Silent or invalid audio: non-finite loudness')
            return data
    raise ValueError('FFmpeg did not return loudness measurements')


def measure(ffmpeg, path, target_i=-14, target_tp=-1.5, target_lra=7):
    result = run(ffmpeg, ['-i', str(path), '-map', '0:a:0', '-vn', '-sn', '-dn',
        '-af', f'loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:dual_mono=false:print_format=json',
        '-f', 'null', '-'])
    return stats_from_log(result.stderr), result.stderr


def video_hash(ffmpeg, path):
    return run(ffmpeg, ['-v', 'error', '-i', str(path), '-map', '0:v:0',
        '-c:v', 'copy', '-f', 'hash', '-hash', 'sha256', '-']).stdout.strip()


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as file:
        for block in iter(lambda: file.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def normalize_video(ffmpeg, source, output, target_i=-14, target_tp=-1.5, target_lra=7):
    source, output = Path(source).resolve(), Path(output).resolve()
    if not source.is_file() or source == output:
        raise ValueError('Need an existing input and a distinct output')
    report = output.with_suffix('.audio.json')
    if output.exists() or report.exists():
        raise FileExistsError('Choose a new revision; output or report already exists')
    output.parent.mkdir(parents=True, exist_ok=True)
    before, before_log = measure(ffmpeg, source, target_i, target_tp, target_lra)
    print(json.dumps({'phase': 'measured', 'input_i': before['input_i'],
                      'input_tp': before['input_tp'], 'source': str(source)}), flush=True)
    filter_text = (f'loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}'
        f':measured_I={before["input_i"]}:measured_TP={before["input_tp"]}'
        f':measured_LRA={before["input_lra"]}:measured_thresh={before["input_thresh"]}'
        f':offset={before["target_offset"]}:linear=true:dual_mono=false:print_format=json')
    # Dynamic fallback is expected if raising the level would exceed the peak target.
    # Only audio is recoded; captions already burned into the image stay byte-identical.
    with tempfile.TemporaryDirectory(prefix='.audio-', dir=output.parent) as temporary:
        temp = Path(temporary)/'video.mp4'
        encoded = run(ffmpeg, ['-n', '-i', str(source), '-map', '0:v:0', '-map', '0:a:0',
            '-map', '0:s?', '-map_metadata', '0', '-map_chapters', '0',
            '-c:v', 'copy', '-c:s', 'copy', '-af', filter_text,
            '-ar', '48000', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(temp)])
        after, after_log = measure(ffmpeg, temp, target_i, target_tp, target_lra)
        passed = (abs(float(after['input_i'])-target_i) <= 1
                  and float(after['input_tp']) <= target_tp + .5)
        if not passed:
            raise ValueError(f'Encoded output outside target tolerance: {after}')
        original_video_hash, revised_video_hash = video_hash(ffmpeg, source), video_hash(ffmpeg, temp)
        if original_video_hash != revised_video_hash:
            raise ValueError('Video payload changed; refusing to publish')
        data = {'schema_version': 1, 'checked_at': datetime.now(timezone.utc).isoformat(),
            'source': str(source), 'output': str(output), 'source_sha256': sha256(source),
            'output_sha256': sha256(temp), 'target_i_lufs': target_i,
            'target_true_peak_dbtp': target_tp, 'encoded_peak_ceiling_dbtp': target_tp+.5, 'target_lra_lu': target_lra,
            'dual_mono': False, 'before': before, 'after': after,
            'processing': stats_from_log(encoded.stderr)['normalization_type'],
            'loudness_passed': passed, 'video_payload_unchanged': True,
            'video_payload_hash': revised_video_hash, 'audio_listening_checked': False,
            'scope': 'Encoded audio measured end-to-end; no subjective listening validation'}
        output.with_suffix('.before.log').write_text(before_log)
        output.with_suffix('.encode.log').write_text(encoded.stderr)
        output.with_suffix('.after.log').write_text(after_log)
        # Publish only after the encoded file passes measurement and picture checks.
        if output.exists() or report.exists():
            raise FileExistsError('Output created during processing; refusing overwrite')
        temp.rename(output)
        report.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')
    return data


def finish_render(ffmpeg, raw_video, destination, target_i=-14, target_tp=-1.5, target_lra=7):
    """For renderers that own destination: publish only a verified audio master."""
    destination = Path(destination)
    with tempfile.TemporaryDirectory(prefix='.audio-master-', dir=destination.parent) as temp:
        mastered = Path(temp)/'video.mp4'
        result = normalize_video(ffmpeg, raw_video, mastered, target_i, target_tp, target_lra)
        result['output'] = str(destination.resolve())
        result['source_is_renderer_intermediate'] = True
        for kind in ('before', 'encode', 'after'):
            shutil.copy2(mastered.with_suffix(f'.{kind}.log'),
                         destination.with_suffix(f'.audio.{kind}.log'))
        mastered.replace(destination)
        destination.with_suffix('.audio.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--runtime', type=Path)
    parser.add_argument('--ffmpeg', type=Path)
    args = parser.parse_args()
    result = normalize_video(args.ffmpeg or executable(args.runtime), args.source, args.output)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
