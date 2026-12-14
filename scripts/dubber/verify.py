"""Checks on the finished MP4 itself."""
import re, subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw
from .common import SR, sim
from .media import FF, info, audio, resample
from . import gem, endcard as ec
from .build import card_settings
from .checks import _groups

def _ffmpeg_text(args):
    return subprocess.run([FF] + [str(a) for a in args], capture_output=True).stderr.decode('utf-8', 'replace')

def _count(p): return int(re.findall(r'frame=\s*(\d+)', _ffmpeg_text(['-i', p, '-map', '0:v:0', '-c', 'copy', '-f', 'null', '-']))[-1])

def _nth(p, n):
    for i, f in enumerate(ec.rgb_frames(p)):
        if i == n: return f.copy()

def verify(job, lang):
    out = job.dir/'out'/job.out_name(lang); p = card_settings(job); problems = []
    n0, n1 = _count(job.video), _count(out)
    if n0 != n1: problems.append(f'frame count {n1}, original {n0}')
    report = [f'{n1} frames']
    upto = p['first'] if p else n0
    t = _ffmpeg_text(['-i', out, '-i', job.video, '-lavfi', f'[0:v]trim=end_frame={upto},setpts=PTS-STARTPTS[a];[1:v]trim=end_frame={upto},setpts=PTS-STARTPTS[b];[a][b]psnr', '-an', '-f', 'null', '-'])
    psnr = float(re.search(r'average:([\d.]+|inf)', t).group(1)); report.append(f'picture {psnr:.1f} dB')
    if psnr < 40: problems.append('main picture differs from the original')
    strip = [_nth(out, min(48, n1-1))]
    if p:
        k = min(p['fade']+40, n1-1-p['first']); f = _nth(out, p['first']+k)
        diffs = {}
        for name in [lang] + [c for c in ec.LANGS if c != lang and (ec.ROOT/'assets'/'cta'/f'{c}.mp4').exists()]:
            cta = ec.cta_frames(name); diffs[name] = float(np.abs(ec.render(cta, p, k, (540-ec.EDGE)/ec.half_width(cta))[430:720].astype(float)-f[430:720]).mean())
        best = min(diffs, key=diffs.get); report.append(f'end card reads {best}')
        if best != lang: problems.append(f'end card looks like {best}, not {lang}')
        last = _nth(out, n1-1); cols = np.where((last[480:1750].min(axis=2) < 150).any(axis=0))[0]
        if min(cols[0], ec.W-1-cols[-1]) < 10: problems.append('end card text touches the screen edge')
        strip += [f, last]
    a = audio(out, sr=48000, ch=2); m = audio(job.work/f'mix_{lang}.wav', sr=48000, ch=2); k_ = min(len(a), len(m))
    snr = 10*np.log10(np.sum(m[:k_]**2)/max(1, np.sum((a[:k_]-m[:k_])**2))); report.append(f'audio match {snr:.0f} dB')
    if snr < 25: problems.append('audio differs from the mix')
    y = resample(a.mean(axis=1), 48000, SR); rows = job.read_json(f'layout_{lang}.json'); L = job.lines(lang)
    groups = _groups(len(L))
    def one(g): return sim(gem.heard(lang, y[int(max(0, rows[g[0]][2]-0.04)*SR):int(min(len(y)/SR, rows[g[-1]][3]+0.03)*SR)]), ' '.join(L[i] for i in g))
    with ThreadPoolExecutor(5) as ex: sc = list(ex.map(one, groups))
    report.append(f'words {np.mean(sc):.3f} (lowest {min(sc):.3f})')
    for g, s in zip(groups, sc):
        if s < 0.93: problems.append(f'lines {g[0]+1}-{g[-1]+1} heard at only {s:.2f}')
    S = Image.new('RGB', (270*len(strip), 480), (30, 30, 30))
    for j, fr in enumerate(strip): S.paste(Image.fromarray(np.ascontiguousarray(fr)).resize((270, 480)), (270*j, 0))
    sheet = job.work/'chk'/f'final_{lang}.png'; S.save(sheet)
    print(f'{lang}: ' + ' | '.join(report) + (' | OK' if not problems else ''))
    for q in problems: print('   PROBLEM:', q)
    print('   look at', sheet)
