# 川崎の直線の図の「前3分の1」の外にいる人気薄のうち、3着内に来る馬を3つの印で拾えるか（2027-01-01・測るだけ）。
#   EVCACHE=<ev_zure_川崎.pkl のある所> python3 scripts/ana/ev_ana_soto.py            # 古い期間 2025/06〜2026/11/13・1,097鞍
#   EVCACHE=… python3 scripts/ana/ev_ana_soto.py --saigo                            # 12/14〜18＋1/1 の70鞍。最後に1回だけ
# ★ 対象 … 図（人気なし・ev_maeshudan.py と同じ式）の前3分の1の外 かつ 6番人気以下（最終の人気）。
# ★ 印（測る前に決めた3つ。足さない）── どれも直近5走のどこかで
#   ア 隣り合う角で、順位を頭数の3分の1以上押し上げた（途中の角は harvest の corner_raw に全部ある）
#   イ 3角か4角で前3分の1にいた
#   ウ 今回と同じ距離の川崎を走っていて（上がりあり）、今日の図の終い順位（tenkai.prof・距離±100m・南関）が、順位の付く馬の上位3分の1
# ★ 期待 … 反対の半分の全馬で作った 人気（12番以下はまとめる）×頭数（〜9／10〜11／12〜）の3着内率の合計。幅は鞍ごとの引き直し。
# ★ 採る線 … 前半・後半とも 実際÷期待 1.15以上、印ありが対象の半分以下、全期間の95%の幅の下が1.0超。そのあと70鞍で1.0を下回らない。
# ★ 結果 ── 採る線を満たしたものは0。図は変えていない。実際÷期待（印あり）前半／後半／全期間［幅］・70鞍
#   ア 1.08／1.03／1.04［0.87〜1.22］・1.01（8/71頭）　イ 1.18／0.89／1.00［0.91〜1.09］・0.88（20/200頭。対象の63%に付く）
#   ウ 1.13／0.99／1.05［0.91〜1.20］・1.03（8/59頭）　印なしは 0.93／0.87／0.92。印は少し上を拾うが、人気どおりに戻る程度。
#   発端の 1/1 3R⑤アルティメット（12人気1着）は ア・イ が付き、ウ は付かない（終い順 10頭中7番目）。
# ★ 弱い所 … 過去走に JRA・他地区の走が無い（1/1 を出馬表の過去走で引き直すと23頭で印が変わる）。
import sys, os, json, pickle
if '--ven' not in sys.argv: sys.argv += ['--ven', '川崎']
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_maeshudan as V, ev_ven as E, tenkai as T
Z, mae3 = V.Z, V.mae3
SIRUSI = ['ア 道中で動いた', 'イ 3・4角で前', 'ウ 終い上位']
a = sys.argv[1:]


def tasu(allr):
    """pkl の過去走に上がり・タイムを足す（harvest から。鞍は同じ順に並ぶので、馬番・着順で突き合わせて確かめる）"""
    rs = E.load_all(); D = {(r['ven'], r['day'], x['name']): (x, r) for r in rs for x in r['rows']}
    K = [r for r in rs if r['ven'] == '川崎' and r['day'] >= '20250601']; assert len(K) == len(allr), (len(K), len(allr))
    for R, r in zip(allr, K):
        rows = sorted(r['rows'], key=lambda x: x['ub'])
        assert (R['day'], R['dist']) == (r['day'], r['dist']) and [(h['ub'], h['chaku']) for h in R['H']] == [(x['ub'], x['chaku']) for x in rows]
        R['R'] = int(r['R'])
        if not all(h['nin'] for h in R['H']):          # 取消・中止・同じ人気で番号が並ばない鞍。最下位の行だけ払戻の人気が混じるので、重なれば空いた番号にする
            q = {x['ub']: x.get('nk') for x in r['rows']}; z = r['rows'][-1]['ub']; ta = [v for u, v in q.items() if u != z]
            if not q[z] or q[z] in ta or q[z] > 16: q[z] = min(set(range(1, 30)) - set(ta))
            for h in R['H']: h['nin'] = q[h['ub']]
            R['_naoshi'] = True
        for h, x in zip(R['H'], rows):
            h['name'] = x['name']; h['P5'] = []
            for p in h['P']:
                y, q = D[p['ven'], p['day'], x['name']]; assert (y['chaku'], q['dist']) == (p['chaku'], p['dist'])
                h['P5'].append(dict(venue=p['ven'], dist=p['dist'], baba=p['baba'][0], t=y.get('t'), agari=y.get('agari'), n=p['N']))


def ugoita(p):
    """ア 隣り合う角で、順位を頭数の3分の1以上押し上げた"""
    k = p['rk']; return any(x is not None and y is not None and round((x - y) * (p['N'] - 1)) >= p['N'] / 3 for x, y in zip(k, k[1:]))


def mae34(p):
    """イ 3角か4角で前3分の1（図の前3分の1と同じ数え方）"""
    return any(v is not None and mae3(round(v * (p['N'] - 1)), p['N']) for v in (p['rk'][-2:] or [p['r4']]))


def sirusi(R):
    """馬番 → (ア, イ, ウ)。ウ ＝ 同じ距離の川崎の走（上がりあり）を持ち、今日の図の終い順位（T.prof）が、順位の付く馬の上位3分の1"""
    l = {h['ub']: T.prof(dict(past=h['P5']), R['dist'])[1] for h in R['H']}
    o = sorted((u for u in l if l[u] is not None), key=lambda u: l[u]); up = {u for i, u in enumerate(o) if mae3(i, len(o))}
    return {h['ub']: (any(map(ugoita, h['P'])), any(map(mae34, h['P'])),
                      h['ub'] in up and any(p['venue'] == '川崎' and p['dist'] == R['dist'] and p['agari'] and p['t'] for p in h['P5'])) for h in R['H']}


cell = lambda nin, n: (min(nin, 12), 0 if n <= 9 else 1 if n <= 11 else 2)     # 頭数は 〜9・10〜11・12〜


def hyou(races):
    """人気×頭数の3着内率（全馬）"""
    d = {}
    for R in races:
        for h in R['H']: c = d.setdefault(cell(h['nin'], len(R['H'])), [0, 0]); c[0] += h['ub'] in R['_t3']; c[1] += 1
    return d


def taisho(races, coef, tb):
    """図（人気なし）の前3分の1の外 かつ 6番人気以下。→ [(鞍の番号, 3着内, 期待, 印, 実際の4角の3等分, 馬, 図の順)]"""
    out = []
    for i, d in enumerate(V.zairyo(races, False, coef)):
        R = d['R']; n = len(d['o']); s = sirusi(R)
        for h in R['H']:
            j = d['o'].index(h['ub'])
            if mae3(j, n) or h['nin'] < 6: continue
            c = tb[cell(h['nin'], n)]; k = None if h['a4'] is None else min(2, int(3 * round(h['a4'] * (n - 1)) / n))
            out.append((i, h['ub'] in R['_t3'], c[0] / c[1], s[h['ub']], k, h, j + 1, R))
    return out


def haba(L, m=4000):
    """実際÷期待 の95%の幅（鞍ごとの引き直し）"""
    if not L: return 0, 0
    g = {}
    for x in L: v = g.setdefault((x[7]['day'], x[7]['R']), [0, 0]); v[0] += x[1]; v[1] += x[2]
    A = np.array(list(g.values()), float); q = A[np.random.default_rng(1).integers(0, len(A), (m, len(A)))].sum(1)
    return tuple(np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]))


def dasu(lab, L, zen):
    t, e = sum(x[1] for x in L), sum(x[2] for x in L)
    print('  %-10s %5d頭（%3.0f%%） 3着内 %3d（%.1f%%） 期待 %.1f 比 %.2f［%.2f〜%.2f］' % (lab, len(L), 100 * len(L) / zen, t, 100 * t / max(1, len(L)), e, t / e if e else 0, *haba(L)))
    return t / e if e else 0


if __name__ == '__main__':
    allr = pickle.load(open(os.path.join(V.SP, 'ev_zure_川崎.pkl'), 'rb')); tasu(allr)
    allr = V.junbi(allr); ok = [R for R in allr if R['_ninok']]; old = [R for R in ok if R['day'] <= V.OWARI]; new = [R for R in ok if R['day'] > V.OWARI]
    print('古い期間 %d鞍（前半%d・後半%d） 新しい期間 %d鞍  人気を読み直した鞍 %d・除いた鞍 %d' % (len(old), sum(map(Z.H1, old)), sum(map(Z.H2, old)), len(new), sum('_naoshi' in R for R in ok), len(allr) - len(ok)))
    if '--saigo' not in a:
        P = [p for R in old for h in R['H'] for p in h['P']]
        print('過去走 %d本、途中の角あり %.1f%%、上がりあり %.1f%%' % (len(P), 100 * np.mean([sum(v is not None for v in p['rk']) >= 2 for p in P]), 100 * np.mean([bool(p['agari']) for R in old for h in R['H'] for p in h['P5']])))
        co = V.NS.xreg([R for R in allr if R['day'] <= V.OWARI], True, V.COLS); S = {}
        for k, (te, tr) in enumerate(((Z.H1, Z.H2), (Z.H2, Z.H1))):
            S['前半' if k == 0 else '後半'] = taisho([R for R in old if te(R)], co[1 - k], hyou([R for R in old if tr(R)]))
        S['全期間'] = S['前半'] + S['後半']
    else:
        S = {'新しい期間': taisho(new, None, hyou(old))}
        L = S['新しい期間']; print('3着内に来た馬の実際の4角 前・中・後ろ', [sum(x[1] and x[4] == k for x in L) for k in range(3)])
        for x in L:
            if x[1]: print('   %s %2dR %2d番 %s %d人気 図%d番目/%d頭 4角%s 印 %s' % (x[7]['day'], x[7]['R'], x[5]['ub'], x[5]['name'], x[5]['nin'], x[6], len(x[7]['H']), ['前', '中', '後', '-'][3 if x[4] is None else x[4]], ''.join(c if f else '・' for c, f in zip('アイウ', x[3]))))
    for p, L in S.items(): print(p); dasu('対象ぜんぶ', L, len(L))
    for i, nm in enumerate(SIRUSI):
        print(nm); r = {}
        for p, L in S.items():
            A = [x for x in L if x[3][i]]; r[p] = dasu(p + ' あり', A, len(L)), len(A) / len(L), haba(A)[0]; dasu(p + ' なし', [x for x in L if not x[3][i]], len(L))
        if '--saigo' not in a: print('  線 比1.15 %s・半分以下 %s・幅の下>1.0 %s' % tuple('○' if f else '×' for f in (min(r['前半'][0], r['後半'][0]) >= 1.15, max(v[1] for v in r.values()) <= .5, r['全期間'][2] > 1)))
