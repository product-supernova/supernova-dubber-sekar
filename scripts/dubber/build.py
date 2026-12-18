"""Finished videos: original picture up to the end card, then the language's CTA; sound effects + new voice."""
import os, shutil, subprocess
from pathlib import Path
import numpy as np
from PIL import Image
from .common import LANGS, env, rd, wr
from .media import FF, info, audio, run
from . import endcard as ec

def card_settings(job):
    if job.cfg.get('end_card', 'auto') is False: return None
    p = job.read_json('endcard.json')
    if p is None:
        print('measuring the end card (a few minutes, done once per video)...')
        p = ec.analyse(job.video, job.cfg['source'])
        if p: p['shares'] = ec.fade_shares(job.video, p, job.cfg['source'])
        job.write_json('endcard.json', p or {})
    return p or None

def mix(job, lang):
    fx = rd(job.work/'effects.wav'); n = len(audio(job.video, sr=48000, ch=2))
    e = np.zeros((n, 2), np.float32); m = min(n, len(fx)); e[:m] = fx[:m]
    v = rd(job.work/f'voice_{lang}.wav'); vv = np.zeros(n, np.float32); m = min(n, len(v)); vv[:m] = v[:m]
    v2 = np.clip(vv[:, None], -32700-e, 32700-e)            # if the sum would overshoot, trim the voice only
    out = job.work/f'mix_{lang}.wav'; wr(out, np.clip(e+v2, -32767, 32767), 48000)
    return out

def build(job, lang):
    i_ = info(job.video); p = card_settings(job); track = mix(job, lang)
    out = job.dir/'out'/job.out_name(lang)
    aac = ['-c:a', 'aac', '-b:a', '320k', '-movflags', '+faststart']
    if p is None:                                           # no end card: picture copied untouched
        run(['-y', '-loglevel', 'error', '-i', job.video, '-i', track, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy'] + aac + [out])
    else:
        w, h = i_['width'], i_['height']                    # the output keeps the reel's own size
        cta = ec.cta_frames(lang); limit = (min(ec.W, w*ec.H/h)/2-ec.EDGE)/ec.half_width(cta)   # taller reels show a cropped card: keep the margin inside what is visible
        tags = ['-vf', 'setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv'] if i_['bt709'] else []
        enc = subprocess.Popen([FF, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', f'{w}x{h}', '-r', i_['rate'], '-i', '-',
                                '-i', str(track), '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'libx264'] + tags +
                               ['-preset', 'medium', '-crf', str(job.cfg.get('crf', 16)), '-pix_fmt', 'yuv420p', '-profile:v', 'high'] + aac + [str(out)], stdin=subprocess.PIPE)
        scene = None
        for n, f in enumerate(ec.yuv_frames(job.video, w, h)):
            if n < p['first']: scene = f; enc.stdin.write(f.tobytes()); continue
            k = n-p['first']; rgb = ec.render(cta, p, k, limit)
            if w*ec.H != h*ec.W:                            # taller than 9:16: the card covers the frame and is cropped at the sides
                sw = round(ec.W*h/ec.H); x0 = (sw-w)//2
                rgb = np.asarray(Image.fromarray(rgb).resize((sw, h), Image.LANCZOS))[:, x0:x0+w]
            elif (w, h) != (ec.W, ec.H): rgb = np.asarray(Image.fromarray(rgb).resize((w, h), Image.LANCZOS))
            card = ec.to_yuv(rgb)
            a = p['shares'][k] if k < len(p['shares']) else 1.0
            if a < 1: card = np.rint((1-a)*scene + a*card).astype(np.uint8)
            enc.stdin.write(card.tobytes())
        enc.stdin.close()
        if enc.wait(): raise RuntimeError('video encoding failed')
    dest = env('OUTPUT_DIR')
    if dest:
        d = Path(os.path.expanduser(dest)); d.mkdir(parents=True, exist_ok=True); shutil.copy2(out, d/out.name)
    print(f'{lang}: {os.path.getsize(out)/1e6:.0f} MB -> {out}' + (f' (copied to {dest})' if dest else ''))
