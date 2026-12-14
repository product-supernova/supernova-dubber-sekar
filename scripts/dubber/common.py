"""Paths, settings, the .env file, job folders and small audio helpers. Works on Windows and Mac."""
import json, os, re, sys, wave, difflib, unicodedata
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
LANGS = CONFIG['languages']
SR = 24000                                   # sample rate of Gemini speech

try:                                         # a fresh python.org install on Mac has no certificates of its own
    import certifi; os.environ.setdefault('SSL_CERT_FILE', certifi.where())
except ImportError:
    pass

for _s in (sys.stdout, sys.stderr):          # Windows consoles default to a code page that cannot print Indic text
    try: _s.reconfigure(encoding='utf-8')
    except Exception: pass

def env(name, required=False):
    """Value from the environment, else from .env. The value is never printed."""
    v = os.environ.get(name, '')
    f = ROOT / '.env'
    if not v and f.exists():
        for line in f.read_text(encoding='utf-8-sig').splitlines():
            line = line.strip()
            if line.startswith('export '): line = line[7:]
            k, sep, val = line.partition('=')
            if sep and k.strip() == name: v = val.strip().strip('"').strip("'")
    if required and not v:
        sys.exit(f'{name} is missing. Copy .env.example to .env and fill it in.')
    return v

# ---------------------------------------------------------------- jobs
class Job:
    def __init__(self, name):
        self.name = name
        self.dir = ROOT / 'jobs' / name
        if not (self.dir / 'job.json').exists():
            sys.exit(f'No job "{name}". Create it with: python scripts/dub.py new {name} <video file>')
        self.cfg = json.loads((self.dir / 'job.json').read_text(encoding='utf-8'))
        self.work = self.dir / 'work'
        for d in ('work', 'work/takes', 'work/chk', 'translations', 'out'):
            (self.dir / d).mkdir(parents=True, exist_ok=True)

    @property
    def video(self): return self.dir / self.cfg['video']

    @property
    def targets(self):
        t = self.cfg.get('targets') or [c for c in LANGS if c != self.cfg['source']]
        return [c for c in t if c != self.cfg['source']]

    def save(self):
        (self.dir / 'job.json').write_text(json.dumps(self.cfg, indent=1, ensure_ascii=False), encoding='utf-8')

    def lines(self, lang):
        """Translated lines, one per line of job.json's "lines"."""
        f = self.dir / 'translations' / f'{lang}.txt'
        if not f.exists(): sys.exit(f'Missing translation: {f}')
        L = [s.strip() for s in f.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
        if len(L) != len(self.cfg['lines']):
            sys.exit(f'{f.name} has {len(L)} lines but job.json lists {len(self.cfg["lines"])}.')
        return L

    def speaker(self, i): return self.cfg['lines'][i].get('speaker', 'S1')

    def voice_for(self, speaker):
        kind = self.cfg.get('speakers', {}).get(speaker, 'male')
        v = CONFIG['voices'].get(kind, '')
        if not v: sys.exit(f'No voice set for "{kind}" (speaker {speaker}). Set it in config.json.')
        return v

    def read_json(self, name, default=None):
        f = self.work / name
        return json.loads(f.read_text(encoding='utf-8')) if f.exists() else default

    def write_json(self, name, data):
        (self.work / name).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')

    def out_name(self, lang):
        n = self.cfg.get('name') or self.name + ' - {code}'
        return n.format(code=LANGS[lang]['notion_code'], lang=LANGS[lang]['name']) + '.mp4'

# ---------------------------------------------------------------- audio
def rd(path):
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
        return x.reshape(-1, w.getnchannels()) if w.getnchannels() > 1 else x

def wr(path, x, sr=SR):
    x = np.clip(np.round(x), -32767, 32767).astype(np.int16)
    with wave.open(str(path), 'wb') as o:
        o.setnchannels(1 if x.ndim == 1 else x.shape[1]); o.setsampwidth(2); o.setframerate(sr); o.writeframes(x.tobytes())

def frames(x, h): return np.array([np.sqrt(np.mean(x[i:i+h]**2)) for i in range(0, len(x)-h+1, h)])
def thresh(x): return max(150, 0.06*float(np.sqrt(np.mean(x**2))))

def clean(x):
    """Gemini speech usually ends with a full-volume double beep: 50 ms, 30 ms gap, 90 ms (the last 0.17 s).
    Remove exactly that pattern. Never trim back to an earlier pause: that cuts off real speech."""
    h = SR//100
    if len(x) < 20*h: return x
    r = frames(x[-17*h:], h)
    beep = r[-9:].min() > 10000 and r[-12:-9].max() < 2000 and r[-16:-12].min() > 10000
    return x[:-17*h] if beep else x

def fade(x, ms=8):
    n = int(SR*ms/1000); x = x.copy()
    if len(x) > 2*n: x[:n] *= np.linspace(0, 1, n); x[-n:] *= np.linspace(1, 0, n)
    return x

def tighten(seg, th, cap=0.14):
    """Trim the ends and shorten long pauses."""
    h = SR//100; r = frames(seg, h); loud = np.where(r > th)[0]
    if len(loud) == 0: return seg[:0]
    a = max(0, loud[0]-3); b = min(len(r), loud[-1]+6); q = r < th; out = []; i = a; last = a
    while i < b:
        k = i
        while k < b and q[k] == q[i]: k += 1
        if q[i] and (k-i)*0.01 > cap and i > a and k < b:
            keep = int(cap*100); hd = keep//2; out.append(seg[last*h:(i+hd)*h]); last = k-(keep-hd)
        i = k
    out.append(seg[last*h:b*h])
    return np.concatenate([fade(p) for p in out])

# ---------------------------------------------------------------- comparing what was heard with the script
# App names are spelled many ways. Each becomes one marker so that they COUNT when lines are matched.
_APPS = [
 ['facebook','फेसबुक','ஃபேஸ்புக்','ಫೇಸ್ಬುಕ್','ഫേസ്ബുക്ക്','ফেসবুক','ఫేస్‌బుక్'],
 ['whatsapp','व्हाट्सऐप','व्हॉट्सॲप','வாட்ஸ்அப்','ವಾಟ್ಸಾಪ್','വാട്സ്ആപ്പ്','വാട്സാപ്പ്','হোয়াটসঅ্যাপ','వాట్సాప్'],
 ['instagram','इंस्टाग्राम','इन्स्टाग्राम','இன்ஸ்டாகிராம்','ಇನ್ಸ್ಟಾಗ್ರಾಮ್','ഇൻസ്റ്റാഗ്രാം','ইনস্টাগ্রাম','ఇన్‌స్టాగ్రామ్'],
 ['telegram','टेलीग्राम','टेलिग्राम','டெலிகிராம்','ಟೆಲಿಗ್ರಾಮ್','ടെലിഗ്രാം','টেলিগ্রাম','టెలిగ్రామ్'],
 ['gmail','जीमेल','ஜிமெயில்','ಜಿಮೇಲ್','ജിമെയിൽ','জিমেইল','జీమెయిల్']]
def _bare(w):
    return ''.join(c for c in unicodedata.normalize('NFD', w) if unicodedata.category(c)[0] in 'LM' and c not in '‌‍़')
_VAR = [(_bare(v), i) for i, names in enumerate(_APPS) for v in names[1:]]
def _app(tok):
    low = ''.join(c for c in tok.lower() if c.isalpha())
    for i, names in enumerate(_APPS):
        if low == names[0]: return i
    n = _bare(tok)
    if len(n) < 4: return None
    best = max(((difflib.SequenceMatcher(None, n, v, autojunk=False).ratio(), i) for v, i in _VAR
                if abs(len(n)-len(v)) <= max(2, 0.2*len(v))), default=(0, None))
    return best[1] if best[0] >= 0.72 else None

def words(s): return [w for w in re.split(r'[\s,.!?।:;"\'\-]+', s) if w]
def norm(s):
    out = []
    for tok in words(s):
        i = _app(tok)
        if i is not None: out.append(chr(0x13a0+i)*6); continue
        t = unicodedata.normalize('NFD', tok)
        out.append(''.join(c for c in t if unicodedata.category(c)[0] in 'LM' and not ('a' <= c.lower() <= 'z') and c not in '‌‍'))
    return ''.join(out)
def sim(a, b): return difflib.SequenceMatcher(None, norm(a), norm(b), autojunk=False).ratio()
