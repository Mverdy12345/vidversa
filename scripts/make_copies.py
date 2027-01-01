#!/usr/bin/env python3
"""Render N variant copies of one source video with ffmpeg.

Every copy gets its own random values inside the chosen preset:
start offset, end trim, speed (video+audio, pitch kept), zoom + crop shift,
contrast/saturation/temperature, loudness + EQ tilt.

The original file is never modified: it is read from the job folder and each
copy is written to out/. Every value used is written to report.json/report.txt.
"""
import glob
import json
import os
import random
import shutil
import subprocess

JOB = os.environ['JOB']
PRESET = os.environ.get('PRESET', 'medium')
COUNT = int(os.environ.get('COUNT', '3'))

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
    p = subprocess.run(['ffmpeg', '-hide_banner', '-i', path],
                       capture_output=True, text=True)
    txt = p.stderr
    import re
    streams = []
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', txt)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    vm = re.search(r'Stream #\d+:\d+.*?: Video: .*?(\d{2,5})x(\d{2,5})', txt)
    fm = re.search(r'Stream #\d+:\d+.*?: Video: .*?(\d+(?:\.\d+)?) fps', txt)
    if vm:
        streams.append({'codec_type': 'video', 'width': vm.group(1),
                        'height': vm.group(2),
                        'r_frame_rate': '%s/1' % (fm.group(1) if fm else '25')})
    if re.search(r'Stream #\d+:\d+.*?: Audio: ', txt):
        streams.append({'codec_type': 'audio'})
    return {'streams': streams, 'format': {'duration': str(dur)}}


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
    W, H = int(v['width']), int(v['height'])
    dur = float(probe['format'].get('duration') or 0)
    try:
        num, den = v['r_frame_rate'].split('/')
        fps = float(num) / float(den)
    except Exception:
        fps = 25.0
    fps = max(12.0, min(60.0, fps))
    print('source: %dx%d %.2fs %.3ffps audio=%s' % (W, H, dur, fps, has_audio))

    os.makedirs('out', exist_ok=True)
    rows = []

    for i in range(1, COUNT + 1):
        rng = random.Random('%s-%d' % (JOB, i))
        start = round(rng.uniform(0, P['start']), 2)
        if dur - start < 3:
            start = 0.0
        trim = round(rng.uniform(0, P['trim']), 2)
        length = round(max(2.0, dur - start - trim), 2)
        speed = round(1 + rng.uniform(-P['spd'], P['spd']), 4)
        zoom = round(rng.uniform(*P['zoom']), 4)
        con = round(1 + rng.uniform(-P['con'], P['con']), 4)
        sat = round(1 + rng.uniform(-P['sat'], P['sat']), 4)
        tmp = round(rng.uniform(-P['tmp'], P['tmp']), 4)
        vol = round(rng.uniform(-1.0, 1.0), 2)
        bass = round(rng.uniform(-P['eq'], P['eq']), 2)
        treble = round(rng.uniform(-P['eq'], P['eq']), 2)

        wc = W - (W % 2)
        hc = H - (H % 2)
        w2 = max(wc, int(round(W * zoom / 2)) * 2)
        h2 = max(hc, int(round(H * zoom / 2)) * 2)
        mx, my = w2 - wc, h2 - hc
        x = int(round(mx * rng.uniform(0.15, 0.85))) if mx > 0 else 0
        y = int(round(my * rng.uniform(0.15, 0.85))) if my > 0 else 0

        vf = ('scale=%d:%d:flags=lanczos,crop=%d:%d:%d:%d,'
              'eq=contrast=%s:saturation=%s,'
              'colorbalance=rs=%s:bs=%s,setpts=PTS/%s'
              % (w2, h2, wc, hc, x, y, con, sat, tmp, -tmp, speed))
        af = ('atempo=%s,volume=%sdB,bass=g=%s,treble=g=%s,'
              'loudnorm=I=-16:TP=-1.5:LRA=11' % (speed, vol, bass, treble))

        name = 'copy-%02d.mp4' % i
        outpath = os.path.join('out', name)
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
               '-ss', str(start), '-i', src, '-t', str(length), '-vf', vf]
        if has_audio:
            cmd += ['-af', af, '-c:a', 'aac', '-b:a', '128k', '-ar', '48000']
        else:
            cmd += ['-an']
        cmd += ['-r', str(round(fps, 3)), '-c:v', 'libx264', '-preset', 'veryfast',
                '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', outpath]

        print('copy %d/%d: %s' % (i, COUNT, ' '.join(cmd)))
        sh(cmd)

        rows.append(dict(
            copy=i, file=name, bytes=os.path.getsize(outpath),
            start_s=start, length_s=length, speed=speed, zoom=zoom,
            crop_x=x, crop_y=y, contrast=con, saturation=sat,
            temperature=tmp, volume_db=vol, bass_db=bass, treble_db=treble,
            fps=round(fps, 3), size='%dx%d' % (wc, hc),
        ))

    report = dict(job=JOB, preset=PRESET, count=COUNT,
                  source=dict(file=meta.get('filename'), width=W, height=H,
                              duration_s=round(dur, 2), fps=round(fps, 3),
                              audio=has_audio),
                  copies=rows)
    with open('report.json', 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    lines = ['نسخ الفيديو — %s' % JOB,
             'البريست: %s — عدد النسخ: %d' % (PRESET, COUNT),
             'الأصل: %s (%dx%d, %.2f ثانية)' % (meta.get('filename'), W, H, dur),
             '']
    for r in rows:
        lines.append(
            'نسخة %d (%s): بداية %.2f ث، طول %.2f ث، سرعة %s، زوم %s، '
            'إزاحة %d/%d، تباين %s، تشبع %s، حرارة %s، صوت %s dB، '
            'باس %s dB، تريبل %s dB، %s، %.1f ميجا'
            % (r['copy'], r['file'], r['start_s'], r['length_s'], r['speed'],
               r['zoom'], r['crop_x'], r['crop_y'], r['contrast'],
               r['saturation'], r['temperature'], r['volume_db'],
               r['bass_db'], r['treble_db'], r['size'],
               r['bytes'] / 1048576))
    with open('report.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
