# 大井3年分で「逃げ型（過去走の最初の角 直近重みづけ ≤ TH）の頭数」と、後ろから届くかを比べる（CLAUDE.md ルール91）。
# python3 scripts/ana/ev_nige.py
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ooi_keikou as K
HERE = os.path.dirname(os.path.abspath(__file__))
rs = sorted(K.load(os.path.join(HERE, 'harvest_ooi3y')), key=lambda r: (r['day'], int(r['R'])))
def wm(xs):
    ws = list(range(len(xs), 0, -1)); return sum(x * w for x, w in zip(xs, ws)) / sum(ws)
hist = {}
TH = float(sys.argv[1]) if len(sys.argv) > 1 else 0.15
agg = collections.defaultdict(lambda: [0, 0, 0, 0, 0])   # 鞍, 後ろ半分の3着内, 3着内の数, 4角先頭が3着内, 前3F速い
for r in rs:
    rows = r['rows']
    if r['day'] >= '20250601':
        nn = sum(1 for x in rows if hist.get(x['name']) and wm(hist[x['name']]) <= TH)
        k = min(nn, 4); d = agg[(k, r['dist'] <= 1400)]
        t3 = [x for x in rows if x['chaku'] <= 3 and x['_r4'] is not None]
        d[0] += 1; d[1] += sum(x['_r4'] >= 0.5 for x in t3); d[2] += len(t3)
        l4 = min((x for x in rows if x['_r4'] is not None), key=lambda x: x['_r4'], default=None)
        d[3] += bool(l4 and l4['chaku'] <= 3)
    for x in rows:
        if x['_r1'] is not None:
            hist.setdefault(x['name'], []).insert(0, x['_r1']); del hist[x['name']][5:]
for (k, short), d in sorted(agg.items()):
    print('%s 逃げ型%s頭 %4d鞍  3着内のうち4角後ろ半分 %.1f%%  4角先頭が3着内 %.1f%%' % (
        '1400m以下' if short else '1500m以上', '4+' if k == 4 else k, d[0], 100 * d[1] / d[2], 100 * d[3] / d[0]))
