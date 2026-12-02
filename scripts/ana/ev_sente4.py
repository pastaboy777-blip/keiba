# 大井3年分で「4角先頭予想」の選び方を比べる（CLAUDE.md ルール91）。python3 scripts/ana/ev_sente4.py
# ★ rows は着順で並んでいるので、そのまま min() すると同点で上の着の馬を拾う（リーク）。馬番順に直して選ぶ。
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ooi_keikou as K
HERE = os.path.dirname(os.path.abspath(__file__))
rs = sorted(K.load(os.path.join(HERE, 'harvest_ooi3y')), key=lambda r: (r['day'], int(r['R'])))
H4, H1 = {}, {}
def wm(xs):
    ws = list(range(len(xs), 0, -1)); return sum(x * w for x, w in zip(xs, ws)) / sum(ws)
pr = lambda nin: 0.22 + 0.044 * (min(int(nin), 12) - 1)
def chart(h4, h1, nin, lam=0.0):
    p = wm(h4)
    if h1: p = 0.7 * p + 0.3 * wm(h1)
    p += lam * (min(h4[:3]) - wm(h4))
    if nin:
        w = 3 / (len(h4) + 3); p = (1 - w) * p + w * pr(nin)
    return p
V = {'直近3走の4角の最小（いま）': lambda h4, h1, nin: min(h4[:3]),
     '最小と直近重みの平均＋人気×0.02': lambda h4, h1, nin: (min(h4[:3]) + wm(h4)) / 2 + 0.02 * (nin or 8),
     '図の直線の並びの1番目': lambda h4, h1, nin: chart(h4, h1, nin)}
for lam in (0.25, 0.5, 0.75, 1.0):
    V['図の式＋最小へ%.2f寄せる' % lam] = (lambda L: lambda h4, h1, nin: chart(h4, h1, nin, L))(lam)
hit = {k: [0, 0] for k in V}
for r in rs:
    rows = sorted(r['rows'], key=lambda x: x['ub'])
    if r['day'] >= '20250601':
        act = [x for x in rows if x['_r4'] is not None]
        cand = [x for x in rows if H4.get(x['name'])]
        if act and cand:
            lead = min(act, key=lambda x: x['_r4'])['ub']
            for k, f in V.items():
                p = min(cand, key=lambda x: f(H4[x['name']], H1.get(x['name']), x.get('nin')))
                hit[k][0] += p['ub'] == lead; hit[k][1] += 1
    for x in rows:
        if x['_r4'] is not None:
            H4.setdefault(x['name'], []).insert(0, x['_r4']); del H4[x['name']][5:]
        if x['_r1'] is not None:
            H1.setdefault(x['name'], []).insert(0, x['_r1']); del H1[x['name']][5:]
for k, (a, b) in hit.items():
    print('%-26s %.1f%% (%d/%d)' % (k, 100 * a / b, a, b))
