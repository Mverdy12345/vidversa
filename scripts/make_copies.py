#!/usr/bin/env python3
"""Render variant copies of one source video with ffmpeg.

Two modes, chosen by the job:
  same  - N copies of the whole video, each varied on its own
  split - the source cut into parts (by count or by length), each part varied

Variation, per copy/part, inside the preset: start offset (same mode only),
speed (video and audio together, pitch kept), zoom + crop shift inside the
frame, contrast/saturation/temperature, loudness + EQ tilt.

Width, height and frame rate always come from the source. Nothing is scaled to
a fixed size, padded or cropped to another aspect.
"""
import glob
import json
import math
import os
import random
import re
import shutil
import subprocess

JOB = os.environ['JOB']
PRESET = os.environ.get('PRESET', 'medium')
COUNT = int(os.environ.get('COUNT', '3'))
MODE = os.environ.get('MODE', 'same')
SPLIT_BY = os.environ.get('SPLIT_BY', 'count')
SPLIT_VALUE = os.environ.get('SPLIT_VALUE', '3')

PRESETS = {
    'light': dict(start=1.5, trim=0.4, spd=0.010, zoom=(1.004, 1.020),
                  con=0.020, sat=0.020, tmp=0.05, eq=0.6),
    'medium': dict(start=3.0, trim=1.0, spd=0.015, zoom=(1.010, 1.035),
                   con=0.040, sat=0.050, tmp=0.10, eq=1.0),
    'strong': dict(start=6.0, trim=2.0, spd=0.030, zoom=(1.020, 1.060),
                   con=0.070, sat=0.080, tmp=0.16, eq=1.8),
}
P = PRESETS.get(PRESET, PRESETS['medium'])


def sh(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def probe_from_ffmpeg(path):
    """Fallback when ffprobe is missing: read the stream info ffmpeg prints."""
    p = subprocess.run(['ffmpeg', '-hide_banner', '-i', path], capture_output=True, text=True)
    txt = p.stderr
    streams = []
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', txt)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    vm = re.search(r'Stream #\d+:\d+.*?: Video: .*?(\d{2,5})x(\d{2,5})', txt)
    fm = re.search(r'Stream #\d+:\d+.*?: Video: .*?(\d+(?:\.\d+)?) fps', txt)
    if vm:
        streams.append({'codec_type': 'video', 'width': vm.group(1), 'height': vm.group(2),
                        'r_frame_rate': '%s/1' % (fm.group(1) if fm else '25')})
    if re.search(r'Stream #\d+:\d+.*?: Audio: ', txt):
        streams.append({'codec_type': 'audio'})
    return {'streams': streams, 'format': {'duration': str(dur)}}


def rotation_of(stream):
    for sd in (stream.get('side_data_list') or []):
        if 'rotation' in sd:
            try:
                return int(float(sd['rotation']))
            except Exception:
                return 0
    return 0


def even(n):
    return n - (n % 2)


def main():
    job_dir = os.path.join('jobs', JOB)
    meta = json.load(open(os.path.join(job_dir, 'job.json')))
    ext = meta.get('ext', '.mp4')

    src = os.environ.get('SRC_FILE') or ''
    if src and os.path.exists(src):
        print('source from link: %s (%d bytes)' % (src, os.path.getsize(src)))
    else:
        parts = sorted(glob.glob(os.path.join(job_dir, 'part-*')))
        src = os.path.join('/tmp', 'source' + ext)
        with open(src, 'wb') as out:
            for p in parts:
                with open(p, 'rb') as f:
                    shutil.copyfileobj(f, out)
        print('source assembled: %d bytes from %d parts' % (os.path.getsize(src), len(parts)))

    if shutil.which('ffprobe'):
        probe = json.loads(sh(['ffprobe', '-v', 'error', '-print_format', 'json',
                               '-show_streams', '-show_format', src]).stdout)
    else:
        probe = probe_from_ffmpeg(src)

    v = next(s for s in probe['streams'] if s['codec_type'] == 'video')
    has_audio = any(s['codec_type'] == 'audio' for s in probe['streams'])

    # display size: a phone clip can be stored landscape with a rotation flag,
    # and ffmpeg turns it upright while decoding. Size the frame the way it is
    # actually shown, never the stored numbers.
    w0, h0 = int(v['width']), int(v['height'])
    rot = rotation_of(v)
    if rot % 180 != 0:
        w0, h0 = h0, w0
    W, H = even(w0), even(h0)

    dur = float(probe['format'].get('duration') or 0)
    try:
        num, den = v['r_frame_rate'].split('/')
        fps = float(num) / float(den)
    except Exception:
        fps = 25.0
    fps = max(5.0, min(120.0, fps))
    print('source: %dx%d (stored %dx%d, rotation %d) %.2fs %.3ffps audio=%s'
          % (W, H, int(v['width']), int(v['height']), rot, dur, fps, has_audio))

    os.makedirs('out', exist_ok=True)
    rows = []

    # ---- what to render -------------------------------------------------
    if MODE == 'split':
        if SPLIT_BY == 'length':
            part_len = max(3.0, float(SPLIT_VALUE))
            n = max(1, int(math.ceil(dur / part_len)))
        else:
            n = max(2, min(20, int(float(SPLIT_VALUE))))
            part_len = dur / n
        spans = []
        for i in range(n):
            s = i * part_len
            l = min(part_len, dur - s)
            if l < 1:
                break
            spans.append((round(s, 3), round(l, 3)))
        print('split: %d parts of %.2fs' % (len(spans), part_len))
    else:
        spans = []
        for i in range(1, COUNT + 1):
            rng = random.Random('%s-%d' % (JOB, i))
            start = round(rng.uniform(0, P['start']), 2)
            if dur - start < 3:
                start = 0.0
            trim = round(rng.uniform(0, P['trim']), 2)
            spans.append((start, round(max(2.0, dur - start - trim), 2)))

    for i, (start, length) in enumerate(spans, 1):
        rng = random.Random('%s-%d' % (JOB, i))
        speed = round(1 + rng.uniform(-P['spd'], P['spd']), 4)
        zoom = round(rng.uniform(*P['zoom']), 4)
        con = round(1 + rng.uniform(-P['con'], P['con']), 4)
        sat = round(1 + rng.uniform(-P['sat'], P['sat']), 4)
        tmp = round(rng.uniform(-P['tmp'], P['tmp']), 4)
        vol = round(rng.uniform(-1.0, 1.0), 2)
        bass = round(rng.uniform(-P['eq'], P['eq']), 2)
        treble = round(rng.uniform(-P['eq'], P['eq']), 2)

        # zoom in by `zoom`, then cut the window back to the source size and
        # slide it inside the extra margin. Output is always WxH.
        w2 = max(W, int(round(W * zoom / 2)) * 2)
        h2 = max(H, int(round(H * zoom / 2)) * 2)
        mx, my = w2 - W, h2 - H
        x = int(round(mx * rng.uniform(0.15, 0.85))) if mx > 0 else 0
        y = int(round(my * rng.uniform(0.15, 0.85))) if my > 0 else 0

        vf = ('scale=%d:%d:flags=lanczos,crop=%d:%d:%d:%d,'
              'eq=contrast=%s:saturation=%s,'
              'colorbalance=rs=%s:bs=%s,setpts=PTS/%s'
              % (w2, h2, W, H, x, y, con, sat, tmp, -tmp, speed))
        af = ('atempo=%s,volume=%sdB,bass=g=%s,treble=g=%s,'
              'loudnorm=I=-16:TP=-1.5:LRA=11' % (speed, vol, bass, treble))

        name = ('part-%02d.mp4' if MODE == 'split' else 'copy-%02d.mp4') % i
        outpath = os.path.join('out', name)
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
               '-ss', str(start), '-i', src, '-t', str(length), '-vf', vf]
        if has_audio:
            cmd += ['-af', af, '-c:a', 'aac', '-b:a', '128k', '-ar', '48000']
        else:
            cmd += ['-an']
        cmd += ['-r', str(round(fps, 3)), '-c:v', 'libx264', '-preset', 'veryfast',
                '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', outpath]

        print('%d/%d: %s' % (i, len(spans), ' '.join(cmd)))
        sh(cmd)

        rows.append(dict(
            index=i, file=name, bytes=os.path.getsize(outpath),
            start_s=start, length_s=length, speed=speed, zoom=zoom,
            crop_x=x, crop_y=y, contrast=con, saturation=sat,
            temperature=tmp, volume_db=vol, bass_db=bass, treble_db=treble,
            fps=round(fps, 3), size='%dx%d' % (W, H),
        ))

    report = dict(job=JOB, preset=PRESET, mode=MODE,
                  split=dict(by=SPLIT_BY, value=SPLIT_VALUE) if MODE == 'split' else None,
                  count=len(rows),
                  source=dict(file=meta.get('filename'), width=W, height=H,
                              duration_s=round(dur, 2), fps=round(fps, 3),
                              audio=has_audio, rotation=rot),
                  files=rows)
    with open('report.json', 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    head = ('نسخ الفيديو — %s' % JOB,
            'البريست: %s — الوضع: %s' % (PRESET, 'تقسيم' if MODE == 'split' else 'نفس الطول'),
            'الأصل: %s (%dx%d, %.2f ثانية, %.3f إطار/ثانية)'
            % (meta.get('filename'), W, H, dur, fps), '')
    lines = list(head)
    for r in rows:
        lines.append(
            '%s: من %.2f ث، طول %.2f ث، سرعة %s، زوم %s، إزاحة %d/%d، '
            'تباين %s، تشبع %s، حرارة %s، صوت %s dB، باس %s dB، تريبل %s dB، %s، %.1f ميجا'
            % (r['file'], r['start_s'], r['length_s'], r['speed'], r['zoom'],
               r['crop_x'], r['crop_y'], r['contrast'], r['saturation'],
               r['temperature'], r['volume_db'], r['bass_db'], r['treble_db'],
               r['size'], r['bytes'] / 1048576))
    with open('report.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
