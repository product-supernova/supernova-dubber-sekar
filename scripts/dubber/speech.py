"""Record the translated lines and pick the best audio for each one.

For each language and speaker: several takes of that speaker's whole script (keeps one natural delivery),
ranked by length and by how closely a re-transcription matches, then cut into lines at pauses.
work/select_<lang>.json maps line number -> [take file, start, end] and is the only record used for mixing.
"""
import hashlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from .common import LANGS, SR, rd, wr, clean, frames, thresh, tighten, sim, norm
from . import gem

POOL = 3                                     # more parallel speech calls return empty answers

def take(job, lang, name, text, voice):
    """Record one take and return it cleaned. A take is reused only if the text and voice are unchanged."""
    tag = hashlib.sha1(f'{voice}\n{text}'.encode('utf-8')).hexdigest()[:8]
    p = job.work/'takes'/f'{lang}_{name}_{tag}.wav'
    if not p.exists():
        wr(p, clean(gem.speak(text, lang, voice)))
    return p, rd(p)

def _chunks(x, minpause=12):
    h = SR//100; q = frames(x, h) < thresh(x); i = 0; cuts = [0]
    while i < len(q):
        k = i
        while k < len(q) and q[k] == q[i]: k += 1
        if q[i] and k-i >= minpause and i > 0 and k < len(q): cuts.append((i+k)//2*h)
        i = k
    cuts.append(len(x))
    return [(a/SR, b/SR) for a, b in zip(cuts[:-1], cuts[1:]) if frames(x[a:b], h).max() > thresh(x)*2.5]

def align(lang, x, L):
    """Cut a take into its lines. Returns one {a,b,sim} per line."""
    ch = _chunks(x)
    with ThreadPoolExecutor(8) as ex: tx = list(ex.map(lambda s: gem.heard(lang, x[int(s[0]*SR):int(s[1]*SR)]), ch))
    n, m, NEG = len(ch), len(L), -1e9
    def score(i, j, k):
        t = ' '.join(tx[i:j]); s = sim(t, L[k]); return s*(len(norm(L[k]))+len(norm(t)))/2 - (1-s)*len(norm(t))*0.5, s
    best = [[NEG]*(n+1) for _ in range(m+1)]; back = [[None]*(n+1) for _ in range(m+1)]; best[0][0] = 0
    for k in range(m+1):
        for j in range(n+1):
            if best[k][j] <= NEG: continue
            if j < n:                         # skip a stray chunk
                v = best[k][j] - 1.5 - len(norm(tx[j]))*0.6
                if v > best[k][j+1]: best[k][j+1] = v; back[k][j+1] = (k, j, None)
            if k < m:
                for e in range(j+1, min(n, j+9)+1):
                    sc, s = score(j, e, k); v = best[k][j]+sc
                    if v > best[k+1][e]: best[k+1][e] = v; back[k+1][e] = (k, j, (j, e, s))
    if back[m][n] is None: return [{'a': 0, 'b': 0, 'sim': 0.0, 'text': ''} for _ in L]
    k, j, res = m, n, [None]*m
    while (k, j) != (0, 0):
        pk, pj, g = back[k][j]
        if g: res[pk] = g
        k, j = pk, pj
    return [{'a': 0, 'b': 0, 'sim': 0.0, 'text': ''} if r is None else
            {'a': ch[r[0]][0], 'b': ch[r[1]-1][1], 'sim': r[2], 'text': ' '.join(tx[r[0]:r[1]])} for r in res]

def _whole(lang, x, script):
    n = 3 if len(x) > 12*SR else 1; s = len(x)/n
    parts = [gem.heard(lang, x[int(max(0, k*s-SR/2)):int(min(len(x), (k+1)*s+SR/2))]) for k in range(n)]
    return sim(' '.join(parts), script)

def record(job, lang, takes=4):
    L = job.lines(lang); select = job.read_json(f'select_{lang}.json', {}); weak = []
    speakers = sorted({job.speaker(i) for i in range(len(L))})
    for spk in speakers:
        idx = [i for i in range(len(L)) if job.speaker(i) == spk]
        script = ' '.join(L[i] for i in idx); voice = job.voice_for(spk)
        with ThreadPoolExecutor(POOL) as ex:
            got = list(ex.map(lambda t: take(job, lang, f'{spk}_take{t}', script, voice), range(1, takes+1)))
        ranked = sorted(got, key=lambda g: len(tighten(g[1], thresh(g[1]))))
        cands = ranked[:3]
        scores = [_whole(lang, x, script) for _, x in cands]
        order = sorted(range(len(cands)), key=lambda i: (-round(scores[i], 2), i))
        p, x = cands[order[0]]; al = align(lang, x, [L[i] for i in idx])
        choice = [(p, a) for a in al]
        if any(a['sim'] < 0.9 for a in al) and len(order) > 1:     # second opinion for weak lines
            p2, x2 = cands[order[1]]; al2 = align(lang, x2, [L[i] for i in idx])
            choice = [(p2, b) if b['sim'] > a['sim'] else (p, a) for a, b in zip(al, al2)]
        for i, (f, a) in zip(idx, choice):
            select[str(i+1)] = [f.name, round(a['a'], 2), round(a['b'], 2)]
            if a['sim'] < 0.9: weak.append((i+1, round(a['sim'], 2), a['text'], L[i]))
        print(f'{lang} {spk} ({voice}): take lengths {[round(len(g[1])/SR, 1) for g in ranked]}, best match {max(scores):.3f}')
    job.write_json(f'select_{lang}.json', select)
    print(f'{lang}: {len(weak)} weak line(s)' + ('' if not weak else ' -> check them, then use "redo"'))
    for n, s, h, t in weak: print(f'   line {n} ({s}): heard : {h}\n              script: {t}')

def redo(job, lang, numbers, tries=3):
    """Record single lines on their own; keep the shortest take that transcribes correctly."""
    L = job.lines(lang); select = job.read_json(f'select_{lang}.json', {})
    for n in numbers:
        text = L[n-1]; voice = job.voice_for(job.speaker(n-1)); have = len(list((job.work/'takes').glob(f'{lang}_line{n}_*.wav')))
        res = []
        for t in range(have+1, have+1+tries):
            p, x = take(job, lang, f'line{n}_take{t}', text, voice); y = tighten(x, thresh(x))
            h = [gem.heard(lang, y) for _ in range(2)]
            res.append((min(sim(v, text) for v in h), len(y)/SR, p, h))
        good = [r for r in res if r[0] >= 0.95]
        best = min(good, key=lambda r: r[1]) if good else max(res, key=lambda r: r[0])
        select[str(n)] = [best[2].name, 0, 999]
        print(f'{lang} line {n}: {best[1]:.2f}s match {best[0]:.3f}' + ('' if good else '  <-- still unclear, reword it'))
        print(f'   heard: {best[3][0]}')
    job.write_json(f'select_{lang}.json', select)
