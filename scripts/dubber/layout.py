"""Place each line near its original start (shifting is preferred over speeding up) and match loudness."""
import numpy as np
from .common import SR, rd, wr, frames, tighten, thresh
from .media import resample

GAP, DMAX, STEP = 0.03, 0.7, 0.02

def segments(job, lang):
    sel = job.read_json(f'select_{lang}.json')
    if not sel: raise SystemExit(f'No recordings chosen for {lang}. Run "voices" first.')
    takes = {f: rd(job.work/'takes'/f) for f in {v[0] for v in sel.values()}}
    level = {f: float(np.sqrt(np.mean(x**2))) for f, x in takes.items()}
    ref = float(np.median(list(level.values()))); out = []
    for i in range(len(job.cfg['lines'])):
        f, a, b = sel[str(i+1)]; x = takes[f]
        y = x[int(a*SR):int(min(b, len(x)/SR)*SR)] * (ref/max(1.0, level[f]))
        out.append(tighten(y, thresh(takes[f])*ref/max(1.0, level[f])))
    return out

def starts_and_end(job, info):
    src = [l['start'] for l in job.cfg['lines']]
    src[0] = min(src[0], job.cfg.get('first_line_earliest', 0.25))
    return src, job.cfg.get('speech_end') or info['duration']-0.1

def _solve(d, src, end):
    N = len(d)
    grid = [[src[0]] if i == 0 else [round(src[i]+k*STEP, 3) for k in range(-int(DMAX/STEP), int(DMAX/STEP)+1) if src[i]+k*STEP >= 0] for i in range(N)]
    def cost(i, s, nxt):
        if nxt-GAP-s <= 0.15: return None
        return 400*(max(1, d[i]/(nxt-GAP-s))-1)**2 + (s-src[i])**2*(1 if s < src[i] else 0.8)
    best = [{s: 0.0 for s in grid[0]}]; back = [{}]
    for i in range(1, N):
        cur, bk = {}, {}
        for s in grid[i]:
            for p, v in best[i-1].items():
                c = cost(i-1, p, s)
                if c is not None and (s not in cur or v+c < cur[s]): cur[s] = v+c; bk[s] = p
        if not cur: raise SystemExit(f'Lines {i} and {i+1} start too close together. Fix their start times in job.json.')
        best.append(cur); back.append(bk)
    last = min(best[-1], key=lambda s: best[-1][s] + (cost(N-1, s, end+GAP) if cost(N-1, s, end+GAP) is not None else 1e9))
    S = [last]
    for i in range(N-1, 0, -1): S.insert(0, back[i][S[0]])
    return S

def _active(x, sr):
    r = frames(x, sr//20); a = r[r > max(300, 0.15*np.percentile(r, 95))]
    return float(np.sqrt(np.mean(a**2))) if len(a) else 1.0

def mix_voice(job, lang, info):
    L = segments(job, lang); src, end = starts_and_end(job, info)
    d = [len(s)/SR for s in L]; S = _solve(d, src, end)
    tl = np.zeros(int(info['duration']*SR), np.float32); prev = 0; rows = []
    for i, seg in enumerate(L):
        stop = (S[i+1]-GAP) if i < len(L)-1 else end
        fac = max(1.0, d[i]/(stop-S[i])); y = resample(seg, SR, SR, f'atempo={fac:.5f}') if fac > 1.001 else seg
        k = int(S[i]*SR); y = y[:len(tl)-k]; tl[k:k+len(y)] += y; prev = k+len(y)
        rows.append([i+1, src[i], S[i], prev/SR, fac])
    target = _active(rd(job.work/'orig_voice.wav'), SR)
    c = resample(tl, SR, SR, 'acompressor=threshold=-18dB:ratio=2:attack=15:release=250:makeup=1.4'); v = resample(c, SR, 48000)
    g = target/_active(v, 48000)
    for _ in range(4):
        out = resample(v*g, 48000, 48000, 'alimiter=limit=0.89:attack=3:release=50:level=false'); g *= min(1.12, target/_active(out, 48000))
    wr(job.work/f'voice_{lang}.wav', out, 48000); wr(job.work/'chk'/f'voice24_{lang}.wav', resample(out, 48000, SR))
    job.write_json(f'layout_{lang}.json', rows)
    fast = max(rows, key=lambda r: r[4]); shift = max(rows, key=lambda r: abs(r[2]-r[1]))
    over = [r[0] for r in rows if r[4] > 1.05]
    print(f'{lang}: biggest speed-up {100*(fast[4]-1):.1f}% (line {fast[0]}), biggest start shift {shift[2]-shift[1]:+.2f}s'
          + (f', over 5%: lines {over} -> shorten them and "redo"' if over else ''))

def lengths(job, lang, info):
    src, end = starts_and_end(job, info); nxt = src[1:]+[end]
    for i, s in enumerate(segments(job, lang)):
        d = len(s)/SR; slot = nxt[i]-src[i]
        print(f'  line {i+1}: {d:5.2f}s in a {slot:5.2f}s slot' + ('   <-- long' if d > slot*1.05 else ''))
