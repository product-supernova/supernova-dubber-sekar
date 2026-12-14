"""Listen back to the finished voice: 3-line windows twice, word differences, and repeat checks of one line."""
import difflib, unicodedata
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from .common import SR, rd, sim, words
from . import gem

def _cut(x, rows, i, j):
    return x[int(max(0, rows[i][2]-0.04)*SR):int(min(len(x)/SR, rows[j][3]+0.03)*SR)]

def _groups(n):
    g = [list(range(i, min(i+3, n))) for i in range(0, n, 3)]
    if len(g) > 1 and len(g[-1]) == 1: g[-2] += g.pop()
    return g

def _plain(s):
    out = []
    for w in words(unicodedata.normalize('NFC', s)):
        w = ''.join(c for c in w if unicodedata.category(c)[0] in 'LM' and not ('a' <= c.lower() <= 'z'))
        if w: out.append(w)
    return out

def _diffs(a, b):
    out = {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        x, y = ' '.join(a[i1:i2]), ' '.join(b[j1:j2])
        if tag != 'equal' and x.replace(' ', '') != y.replace(' ', ''): out[i1] = (x, y)
    return out

def listen(job, lang):
    rows = job.read_json(f'layout_{lang}.json'); x = rd(job.work/'chk'/f'voice24_{lang}.wav'); L = job.lines(lang)
    groups = _groups(len(L))
    with ThreadPoolExecutor(8) as ex:
        tx = list(ex.map(lambda g: gem.heard(lang, _cut(x, rows, g[0], g[-1])), [g for g in groups for _ in range(2)]))
    scores = []
    for n, g in enumerate(groups):
        s = ' '.join(L[i] for i in g); a, b = tx[2*n], tx[2*n+1]; sc = max(sim(a, s), sim(b, s)); scores.append(sc)
        if sc < 0.95: print(f'  LOW lines {g[0]+1}-{g[-1]+1} {sc:.3f}\n    heard : {a}\n    script: {s}')
        d1, d2 = _diffs(_plain(s), _plain(a)), _diffs(_plain(s), _plain(b))
        for k in sorted(set(d1) & set(d2)):          # the same word differs in both passes
            print(f'  word  lines {g[0]+1}-{g[-1]+1}: {d1[k][0] or "(added)"} -> {d1[k][1] or "(missing)"} | {d2[k][1] or "(missing)"}')
    print(f'{lang}: mean match {np.mean(scores):.3f}, lowest {min(scores):.3f}')

def recheck(job, lang, line, times=5):
    rows = job.read_json(f'layout_{lang}.json'); x = rd(job.work/'chk'/f'voice24_{lang}.wav')
    seg = _cut(x, rows, line-1, line-1)
    print(f'script: {job.lines(lang)[line-1]}')
    with ThreadPoolExecutor(5) as ex:
        for t in ex.map(lambda _: gem.heard(lang, seg), range(times)): print('  ', t)
