"""FFmpeg (bundled with the imageio-ffmpeg package), separation of voice from effects, and source analysis."""
import io, re, subprocess
import numpy as np
import imageio_ffmpeg
from PIL import Image, ImageDraw
from .common import SR, wr, frames

FF = imageio_ffmpeg.get_ffmpeg_exe()

def run(args, data=None):
    r = subprocess.run([FF] + [str(a) for a in args], input=data, capture_output=True)
    if r.returncode: raise RuntimeError('ffmpeg failed: ' + r.stderr.decode('utf-8', 'replace')[-800:])
    return r.stdout

def info(path):
    t = subprocess.run([FF, '-hide_banner', '-i', str(path)], capture_output=True).stderr.decode('utf-8', 'replace')
    h, m, s = re.search(r'Duration: (\d+):(\d+):([\d.]+)', t).groups()
    video = next(l for l in t.splitlines() if ' Video: ' in l)
    w, ht = map(int, re.search(r', (\d{3,5})x(\d{3,5})', video).groups())
    fps = float(re.search(r'([\d.]+) fps', video).group(1))
    exact = {23.98: 24000/1001, 29.97: 30000/1001, 59.94: 60000/1001}
    rate = {23.98: '24000/1001', 29.97: '30000/1001', 59.94: '60000/1001'}
    return {'duration': int(h)*3600 + int(m)*60 + float(s), 'width': w, 'height': ht, 'fps': exact.get(fps, fps),
            'rate': rate.get(fps, f'{fps:g}'), 'bt709': 'bt709' in video}

def audio(path, sr=SR, ch=1, start=None, end=None):
    cmd = ['-loglevel', 'error'] + (['-ss', start, '-t', end-start] if start is not None else []) + \
          ['-i', path, '-vn', '-ac', ch, '-ar', sr, '-f', 'f32le', '-']
    x = np.frombuffer(run(cmd), np.float32).copy()*32768
    return x.reshape(-1, ch) if ch > 1 else x

def resample(x, sr, out_sr, af=None):
    cmd = ['-loglevel', 'error', '-f', 'f32le', '-ar', sr, '-ac', 1, '-i', '-'] + (['-af', af] if af else []) + \
          ['-f', 'f32le', '-ar', out_sr, '-ac', 1, '-']
    return np.frombuffer(run(cmd, (x/32768).astype(np.float32).tobytes()), np.float32).copy()*32768

def contact_sheet(video, out, n=18, cols=9, width=180):
    d = info(video)['duration']; ts = [round(0.4 + i*(d-0.6)/(n-1), 1) for i in range(n)]; ims = []
    for t in ts:
        png = run(['-loglevel', 'error', '-ss', t, '-i', video, '-frames:v', 1, '-vf', f'scale={width}:-2', '-f', 'image2pipe', '-vcodec', 'png', '-'])
        ims.append(Image.open(io.BytesIO(png)).convert('RGB'))
    h = ims[0].height; S = Image.new('RGB', (width*cols, (h+16)*((n+cols-1)//cols)), (255, 0, 255)); dr = ImageDraw.Draw(S)
    for i, (t, im) in enumerate(zip(ts, ims)):
        x, y = (i % cols)*width, (i//cols)*(h+16); S.paste(im, (x, y+16)); dr.rectangle([x, y, x+width-1, y+15], fill=(0, 0, 0)); dr.text((x+4, y+2), f'{t}s', fill=(255, 255, 0))
    S.save(out)

def separate(video, work):
    """Split the original sound into the speaker's voice and everything else (Demucs, runs on this computer)."""
    import torch
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    x = audio(video, sr=44100, ch=2)/32768
    wav = torch.from_numpy(x.T.copy()); ref = wav.mean(0); mean, std = ref.mean(), ref.std()
    model = get_model('htdemucs'); model.eval()
    src = apply_model(model, ((wav-mean)/std)[None], shifts=6, overlap=0.5, split=True, progress=True)[0]*std + mean
    v = model.sources.index('vocals')
    voice = src[v].numpy().T; rest = sum(src[i] for i in range(len(model.sources)) if i != v).numpy().T
    for name, arr, sr, ch in (('effects.wav', rest, 48000, 2), ('orig_voice.wav', voice, 24000, 1)):
        raw = run(['-loglevel', 'error', '-f', 'f32le', '-ar', 44100, '-ac', 2, '-i', '-', '-ac', ch, '-ar', sr, '-f', 's16le', '-'],
                  np.clip(arr, -1, 1).astype(np.float32).tobytes())
        y = np.frombuffer(raw, np.int16).astype(np.float32)
        wr(work/name, y.reshape(-1, ch) if ch > 1 else y, sr)

def pauses(voice):
    """Quiet gaps in the original voice: good places to cut between lines."""
    r = frames(voice, SR//100); q = r < 0.12*np.percentile(r, 95); out = []; i = 0
    while i < len(q):
        k = i
        while k < len(q) and q[k] == q[i]: k += 1
        if q[i] and k-i >= 6: out.append((i/100, k/100))
        i = k
    return out
