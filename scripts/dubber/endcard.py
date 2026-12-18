"""The reel's end card is a CTA video that the editor zooms and fades in. Measure that from the original,
then rebuild it with another language's CTA. Settings are measured per video; nothing is hard-coded per reel."""
import subprocess
import numpy as np
from PIL import Image
from .common import ROOT, LANGS
from .media import FF, info

W, H = 1080, 1920
EDGE = 24                                     # minimum side margin for wide headlines
# The original editor brightened mid-tones when it converted the CTA; same curve applied here.
TONE_X = [16, 50, 90, 100, 110, 120, 135, 150, 180, 195, 210, 230, 235]
TONE_ADD = [0, 7, 10, 9, 9, 8, 7, 5, 5, 4, 3, 2, 1]

def cta_path(lang):
    p = ROOT/'assets'/'cta'/f'{lang}.mp4'
    if not p.exists(): raise SystemExit(f'Missing CTA for {LANGS[lang]["name"]}. Run: python scripts/dub.py get-ctas')
    return p

def cta_frames(lang):
    """First 24 frames: the card is still except a looping arrow 24 frames long."""
    raw = subprocess.run([FF, '-loglevel', 'error', '-i', str(cta_path(lang)), '-frames:v', '24', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8)
    return f.reshape(24, H*2, W*2, 3)

def _stream(video, fmt, w, h):
    """Frames at w x h. Scales only when the video is another size (a 720x1280 reel is measured at 1080x1920)."""
    i_ = info(video); size = w*h*3 if fmt == 'rgb24' else w*h*3//2
    if (i_['width'], i_['height']) == (w, h): scale = []
    elif i_['width']*h == i_['height']*w: scale = ['-vf', f'scale={w}:{h}:flags=lanczos']
    else:                                   # taller than the target: scale to the height, centre, smear the side margins (the card was cropped there)
        sw = round(i_['width']*h/i_['height']/2)*2; px = (w-sw)//2
        scale = ['-vf', f'scale={sw}:{h}:flags=lanczos,pad={w}:{h}:{px}:0,fillborders=left={px}:right={w-sw-px}:mode=smear']
    pr = subprocess.Popen([FF, '-loglevel', 'quiet', '-i', str(video), '-map', '0:v:0'] + scale + ['-f', 'rawvideo', '-pix_fmt', fmt, '-'], stdout=subprocess.PIPE)
    try:
        while True:
            b = pr.stdout.read(size)
            if len(b) < size: break
            yield np.frombuffer(b, np.uint8)
    finally:
        pr.kill(); pr.wait()

def yuv_frames(video, w=W, h=H): return _stream(video, 'yuv420p', w, h)
def rgb_frames(video):
    for f in _stream(video, 'rgb24', W, H): yield f.reshape(H, W, 3)

def to_yuv(rgb):
    f = rgb.astype(np.float32); r, g, b = f[..., 0], f[..., 1], f[..., 2]
    y = 0.2126*r + 0.7152*g + 0.0722*b; cb = (b-y)/1.8556; cr = (r-y)/1.5748
    sub = lambda c: (c[0::2, 0::2]+c[1::2, 0::2]+c[0::2, 1::2]+c[1::2, 1::2])/4
    Y = 16 + y*219/255; U = 128 + sub(cb)*224/255 - 0.45; V = 128 + sub(cr)*224/255
    Y = Y + np.interp(Y, TONE_X, TONE_ADD)
    return np.concatenate([np.clip(np.rint(p), 0, 255).astype(np.uint8).ravel() for p in (Y, U, V)])

def _badges(f):
    """Box around the two solid black store badges: their size gives the zoom."""
    d = (f.max(axis=2) < 60); rows = d[500:1650].sum(axis=1); sel = np.where(rows > 230)[0]
    if len(sel) < 8: return None
    br = np.split(sel, np.where(np.diff(sel) > 8)[0]+1); b = max(br, key=len)
    a, z = int(b[0])+500, int(b[-1])+500; cols = np.where(d[a:z+1].mean(axis=0) > 0.2)[0]
    return [int(cols[0]), int(cols[-1]), a, z]

def half_width(cta):
    f = np.asarray(Image.fromarray(cta[0]).resize((W, H), Image.LANCZOS))
    cols = np.where((f[480:1500].min(axis=2) < 150).any(axis=0))[0]
    return max(W//2-int(cols[0]), int(cols[-1])+1-W//2)

def render(cta, p, k, limit=None):
    """Card frame k (0 = first frame of the fade)."""
    Z = p['zoom']; s = Z[min(k, len(Z)-1)]
    if limit is not None:
        end = max(Z)
        if limit < end and end > 1.0: s = 1.0 + (s-1.0)*(limit-1.0)/(end-1.0)
    j = int(round(p['phase'] + p['step']*k)) % 24; ay = p['ay']
    box = (2*(540-540/s), 2*(ay-ay/s), 2*(540+540/s), 2*(ay+(H-ay)/s))
    return np.asarray(Image.fromarray(cta[j]).resize((W, H), Image.LANCZOS, box=box))

def analyse(video, source_lang):
    """Returns None when the video has no full-screen CTA card."""
    i_ = info(video)
    if i_['width']*H > i_['height']*W: raise SystemExit('End-card swap expects a 9:16 video (or a taller one).')
    cta = cta_frames(source_lang)
    ref = _badges(np.asarray(Image.fromarray(cta[0]).resize((W, H), Image.LANCZOS))); rw = ref[1]-ref[0]+1
    flat, boxes, uniform = [], [], []
    for f in rgb_frames(video):
        top = f[20:140, ::4].astype(np.float32); is_flat = bool(top.mean() > 225 and top.std() < 8); flat.append(is_flat); uniform.append(bool(top.std() < 8))
        b = _badges(f) if is_flat else None
        if b is not None and not (0.9 < (b[1]-b[0]+1)/rw < 1.9): b = None
        boxes.append(b)
    n = len(flat); start = n-1
    for j in range(n-1, max(n-4, 0), -1):          # a dimmed last frame (the editor's closing fade) still belongs to the card
        if not flat[j] and uniform[j] and flat[j-1]: flat[j] = True
    if not flat[-1]: return None
    while start > 0 and flat[start-1]: start -= 1
    seen = [(i-start, b) for i, b in enumerate(boxes) if i >= start and b is not None]
    if len(seen) < 10: return None
    k = np.array([i for i, _ in seen], float); s = np.array([(b[1]-b[0]+1)/rw for _, b in seen]); cy = np.array([(b[2]+b[3])/2 for _, b in seen])
    rcy = (ref[2]+ref[3])/2
    if s.max()-s.min() > 0.03:                 # cy = ay + s*(rcy - ay)
        d, ay = np.polyfit(s, cy, 1)
    else:
        ay = 960.0
    N = n-start; full = np.interp(np.arange(N), k, s)
    head = k <= k[0]+20
    if k[0] > 0 and head.sum() > 2:            # frames before the first clean measurement
        slope, base = np.polyfit(k[head], s[head], 1); b = int(k[0]); full[:b] = base + slope*np.arange(b)
    full = np.convolve(np.pad(full, 3, mode='edge'), np.ones(7)/7, mode='valid')
    full[:4] = np.interp(np.arange(4), [0, 4], [max(1.0, 2*full[2]-full[4]), full[4]])
    full = np.maximum(full, 1.0)
    p = {'first': start, 'fade': 0, 'frames': n, 'zoom': [float(v) for v in full], 'ay': float(ay), 'step': 30/i_['fps'], 'phase': 0.0}

    # arrow animation: compare its height frame by frame and fit speed and phase
    def arrow(f, sc):
        y0 = int(p['ay']+sc*(1230-p['ay'])); y1 = min(H, int(p['ay']+sc*(1620-p['ay'])))
        g = f[y0:y1, 390:690].astype(int); m = (g[:, :, 2] > 170) & (g[:, :, 0] < 130) & (g[:, :, 1] < 130)
        return np.nan if m.sum() < 50 else p['ay']+(np.where(m)[0].mean()+y0-p['ay'])/sc
    C = np.array([arrow(np.asarray(Image.fromarray(c).resize((W, H))), 1.0) for c in cta]); C = np.append(C, C[0])
    Y, K = [], []
    for i, f in enumerate(rgb_frames(video)):
        if i >= start+3:
            y = arrow(f, p['zoom'][i-start])
            if not np.isnan(y): Y.append(y); K.append(i-start)
    if len(Y) > 20 and not np.isnan(C).any():
        Y, K = np.array(Y), np.array(K, float); shifts = np.arange(0, 24, 0.1); best = (1e9, p['step'], 0.0)
        for step in np.arange(0, 24, 0.004):
            E = np.abs(np.interp((step*K[None, :]+shifts[:, None]) % 24, np.arange(25), C)-Y).mean(axis=1); j = int(E.argmin())
            if E[j] < best[0]: best = (float(E[j]), float(step), float(shifts[j]))
        p['step'], p['phase'] = best[1], best[2]

    # fade: how many frames before the flat card already show some of it
    look = 9; got = {}
    for i, f in enumerate(rgb_frames(video)):
        if start-look <= i < start: got[i] = f[:, :].astype(np.float32)
        if i >= start: break
    base = got[min(got)]
    strips = lambda a: np.concatenate([a[0:220].ravel(), a[1560:H].ravel()])   # no app icons there
    card = render(cta, p, 0).astype(np.float32)
    d = strips(card-base)
    share = {i: float(np.dot(strips(got[i]-base), d)/max(1.0, np.dot(d, d))) for i in got}
    fade = 0
    for back in range(1, look):
        if share.get(start-back, 0) > 0.015: fade = back
        else: break
    # shift the zoom and arrow so that k counts from the first fade frame
    Z = p['zoom']; step0 = (Z[min(8, len(Z)-1)]-Z[0])/max(1, min(8, len(Z)-1))
    p.update(first=start-fade, fade=fade, zoom=[max(1.0, Z[0]-step0*(fade-i)) for i in range(fade)] + Z,
             phase=float((p['phase']-p['step']*fade) % 24))
    return p

def fade_shares(video, p, source_lang):
    cta = cta_frames(source_lang); need = p['fade']+1; got = {}
    for i, f in enumerate(yuv_frames(video)):
        if p['first']-1 <= i < p['first']+need: got[i] = f.astype(np.float32)
        if i >= p['first']+need: break
    scene = got[p['first']-1]
    strips = lambda a: np.concatenate([a[:W*H].reshape(H, W)[0:220].ravel(), a[:W*H].reshape(H, W)[1560:H].ravel()])
    out = []
    for k in range(need):
        d = strips(to_yuv(render(cta, p, k)).astype(np.float32)-scene)
        out.append(min(1.0, max(0.0, float(np.dot(strips(got[p['first']+k]-scene), d)/max(1.0, np.dot(d, d))))))
    return [1.0 if a > 0.97 else a for a in out]
