#!/usr/bin/env python3
"""Supernova reel dubber. Run from the repository folder:  python scripts/dub.py <command> [job] [options]

  check                          is this computer ready?
  get-ctas [--langs hi,ta]       download the end-card videos
  new <job> <video> --source hi  start a job for one video
  prepare <job>                  frame sheet, sound effects, pauses
  transcribe <job>               what is said, with rough timings
  chunks <job> 0,2.4,5.1,30      transcribe each piece between these times (to fix line starts)
  voices <job> [--langs ta]      record the translations and choose the best audio per line
  redo <job> <lang> 3 7          re-record single lines
  mix <job> [--langs ta]         place the lines on the original timing
  lengths <job> <lang>           each line's length against its time slot
  listen <job> [--langs ta]      transcribe the finished voice and compare
  recheck <job> <lang> <line>    transcribe one line several times
  build <job> [--langs ta]       make the videos
  verify <job> [--langs ta]      check the finished videos
"""
import argparse, json, shutil, sys, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dubber.common import ROOT, CONFIG, LANGS, Job, env, rd

def langs_of(job, arg): return arg.split(',') if arg else job.targets

def check(_):
    ok = True
    def line(good, what):
        nonlocal ok; ok = ok and good; print(('  ok   ' if good else '  FIX  ') + what)
    line((3, 9) <= sys.version_info[:2] <= (3, 12), f'Python {sys.version.split()[0]} (needs 3.9 to 3.12)')
    for m in ('numpy', 'PIL', 'imageio_ffmpeg', 'demucs', 'torch'):
        try: __import__(m); line(True, f'package {m}')
        except Exception: line(False, f'package {m} is missing: run the setup script')
    line(bool(env('GEMINI_API_KEY')), 'GEMINI_API_KEY in .env (value not shown)')
    have = [c for c, f in CONFIG['cta_files'].items() if (ROOT/'assets'/'cta'/f'{c}.mp4').exists()]
    line(len(have) == len(CONFIG['cta_files']), f'end cards downloaded: {len(have)} of {len(CONFIG["cta_files"])} (python scripts/dub.py get-ctas)')
    print('Ready.' if ok else 'Fix the lines above.')

def get_ctas(a):
    d = ROOT/'assets'/'cta'; d.mkdir(parents=True, exist_ok=True)
    for code, f in CONFIG['cta_files'].items():
        if a.langs and code not in a.langs.split(','): continue
        p = d/f'{code}.mp4'
        if p.exists() and p.stat().st_size == f['bytes']: print(f'{code}: already there'); continue
        url = f'https://drive.usercontent.google.com/download?id={f["drive_id"]}&export=download&confirm=t'
        tmp = p.with_suffix('.part'); urllib.request.urlretrieve(url, tmp)
        if tmp.stat().st_size != f['bytes']:
            tmp.unlink(); sys.exit(f'{code}: download is incomplete or the file is no longer shared. Get it from {CONFIG["cta_drive_folder"]} and save it as {p}')
        tmp.replace(p); print(f'{code}: downloaded')

def new(a):
    src = Path(a.video).expanduser()
    if not src.exists(): sys.exit(f'Video not found: {src}')
    if a.source not in LANGS: sys.exit(f'--source must be one of {", ".join(LANGS)}')
    d = ROOT/'jobs'/a.job; d.mkdir(parents=True, exist_ok=True)
    if (d/'job.json').exists(): sys.exit(f'jobs/{a.job} already exists')
    shutil.copy2(src, d/'source.mp4')
    cfg = {"video": "source.mp4", "source": a.source, "targets": [c for c in LANGS if c != a.source],
           "name": a.name or a.job + " - {code}", "speakers": {"S1": "male"}, "lines": [{"start": 0.0, "speaker": "S1"}],
           "speech_end": None, "end_card": "auto"}
    (d/'job.json').write_text(json.dumps(cfg, indent=1), encoding='utf-8')
    print(f'Created jobs/{a.job}. Next: prepare, transcribe, then fill "lines" and "speakers" in job.json.')

def prepare(a):
    from dubber import media
    job = Job(a.job)
    media.contact_sheet(job.video, job.work/'sheet.png'); print('frames   :', job.work/'sheet.png')
    print('separating voice from effects (a few minutes)...'); media.separate(job.video, job.work)
    gaps = media.pauses(rd(job.work/'orig_voice.wav'))
    print('effects  :', job.work/'effects.wav'); print('pauses   :', '  '.join(f'{s:.2f}-{e:.2f}' for s, e in gaps))
    print('video    :', media.info(job.video))

def transcribe(a):
    from dubber import gem, media
    job = Job(a.job); name = LANGS[job.cfg['source']]['name']
    t = gem.ask(f'Transcribe this {name} ad audio VERBATIM in native script (keep English words as spoken). Split into short lines at pauses or speaker changes. '
                'For each line give: start and end time in plain seconds, speaker (S1, S2...), apparent gender (F or M), then the text. Do not translate or correct.',
                media.audio(job.video))
    (job.work/'transcript.txt').write_text(t, encoding='utf-8'); print(t)

def chunks(a):
    from dubber import gem
    job = Job(a.job); x = rd(job.work/'orig_voice.wav'); cuts = [float(v) for v in a.cuts.split(',')]
    for s, e in zip(cuts[:-1], cuts[1:]):
        print(f'{s:6.2f}-{e:6.2f}  {gem.heard(job.cfg["source"], x[int(s*24000):int(e*24000)])}')

def voices(a):
    from dubber import speech
    job = Job(a.job)
    for l in langs_of(job, a.langs): speech.record(job, l, a.takes)

def redo(a):
    from dubber import speech
    speech.redo(Job(a.job), a.lang, a.lines)

def mix(a):
    from dubber import layout, media
    job = Job(a.job); i = media.info(job.video)
    for l in langs_of(job, a.langs): layout.mix_voice(job, l, i)

def lengths(a):
    from dubber import layout, media
    job = Job(a.job); layout.lengths(job, a.lang, media.info(job.video))

def listen(a):
    from dubber import checks
    job = Job(a.job)
    for l in langs_of(job, a.langs): checks.listen(job, l)

def recheck(a):
    from dubber import checks
    checks.recheck(Job(a.job), a.lang, a.line, a.times)

def build(a):
    from dubber import build as b
    job = Job(a.job)
    for l in langs_of(job, a.langs): b.build(job, l)

def verify(a):
    from dubber import verify as v
    job = Job(a.job)
    for l in langs_of(job, a.langs): v.verify(job, l)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    def cmd(name, fn, job=True, langs=False):
        p = sub.add_parser(name); p.set_defaults(fn=fn)
        if job: p.add_argument('job')
        if langs: p.add_argument('--langs', help='comma separated, e.g. ta,hi (default: all targets)')
        return p
    cmd('check', check, job=False); cmd('get-ctas', get_ctas, job=False, langs=True)
    p = cmd('new', new); p.add_argument('video'); p.add_argument('--source', required=True); p.add_argument('--name', help='output file name; use {code} for HSM/TN/...')
    cmd('prepare', prepare); cmd('transcribe', transcribe)
    cmd('chunks', chunks).add_argument('cuts')
    cmd('voices', voices, langs=True).add_argument('--takes', type=int, default=4)
    p = cmd('redo', redo); p.add_argument('lang'); p.add_argument('lines', type=int, nargs='+')
    cmd('mix', mix, langs=True)
    cmd('lengths', lengths).add_argument('lang')
    cmd('listen', listen, langs=True)
    p = cmd('recheck', recheck); p.add_argument('lang'); p.add_argument('line', type=int); p.add_argument('--times', type=int, default=5)
    cmd('build', build, langs=True); cmd('verify', verify, langs=True)
    a = ap.parse_args(); a.fn(a)

if __name__ == '__main__':
    main()
