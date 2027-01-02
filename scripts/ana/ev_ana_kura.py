# 「6番人気以下が3着内に来やすい鞍」を発走前に見分けられるかを、南関4場の3年分（harvest_*3y）で測る（2027-01-02）。
#   python3 scripts/ana/ev_ana_kura.py --tashika   # 鞍の数と材料の欠け・値の幅だけ（結果は見ない）
#   python3 scripts/ana/ev_ana_kura.py             # 評価と採否
# ★ 測る前に決めたこと（動かさない・足さない）──
#   対象 … 8頭以上（6〜8番人気がそろう）・人気がそろう・4場の過去走のある馬が1頭はいる鞍。頭数は着順の付いた馬の数。人気は結果の人気（朝の人気とはずれる）。
#   過去走 … 4場の結果を馬名でつなぐ。その日より前・365日以内の近5走。JRA・他地区の走は入らない。2024/11 までは助走（材料の学習に使わない。期待の表には使う）。
#   鞍の期待 … 6番人気以下の3着内の頭数の平均を 場×頭数（8／9／10／11／12／13／14〜）で出し、場×距離の 実際÷期待（20頭ぶん1へ縮める）を掛ける。
#   点数 … 3着内3席のうち何席が6番人気以下かの二項回帰。期待÷3 の対数オッズを係数1で固定して足し、材料15個（ZAI）の係数を0へ縮める（L2）。
#       4場まとめて学習。強さは学習側の中だけ（日ごとの5分割の対数損失）で LAM から選ぶ。点数 ＝ 期待に足した分だけ（頭数の多さでは上がらない）。
#   学習→評価 … ア 2025/5 まで→2025/6〜2026/2、イ 2026/2 まで→2026/3〜2026/11。
#   上・下3分の1 … 評価の場・期間ごとに点数の順で3つに分ける。
#   買い方 … A 6番人気1頭、B 6〜8番人気の3頭。期待 ＝ 人気（12番以下はまとめる）×頭数（〜9／10〜11／12〜）×場の3着内率（学習側だけ・分子+0.5・分母+1）。
#   採る線（川崎）… ア・イとも、上3分の1の B の 実際÷期待 が1.15以上、かつ下3分の1より0.20以上高い。ア・イ合わせた95%の幅（鞍ごとの引き直し）の下が1.00より上。大井・船橋・浦和は参考。
#   確定オッズ … 川崎の 2025/6/16 からだけある（harvest_kako5）。学習の期間に無いので材料にできない。評価の参考だけに使う：
#     オッズの期待（オッズ帯 OBI×頭数の3着内率。ア の鞍はイの期間の表、イ はアの表）、6番人気の単勝回収率、
#     比べる相手として「1番人気の単勝オッズが高い順の上3分の1」でも同じ数を出す。どれも判定に使わない。
#   別の鞍（川崎 2026/12〜）… イの式のまま1回だけ。判定に使わない。
# ★ 結果 ── 採らない（川崎で3つの条件とも届かない）。図も道具も足していない。6〜8番人気3頭の 実際÷期待
#   川崎 ア 上1.146／下1.008・イ 上1.062／下0.875・合わせて 上1.10［0.97〜1.23］／下0.94。オッズの期待と比べると上は0.87、単勝回収68%。
#   参考 大井 1.06／0.86・船橋 1.16／0.86・浦和 1.18／0.93。1番人気のオッズだけで分けても川崎の上は1.18（オッズの期待とは0.90）。
import sys, os, json, math, glob
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_sotomake as SM
from ev_ana_ten import newton, sorou, lo
JOSO = '20241201'
KIKAN = {'ア': ('20250601', '20260301'), 'イ': ('20260301', '20261201')}
LAM = [30, 100, 300, 1000, 3000, 10000]
OBI = [1.5, 2, 3, 5, 7, 10, 15, 20, 30, 50, 100]
ZAI = ['前へ行く馬の数', '上位3頭 前へ行く馬の数', '上位3頭 後ろの馬の数', '上位3頭 距離が200m以上変わる', '上位3頭 場替わり', '上位3頭 休み明け60日〜', '上位3頭 4場の過去走なし',
       '上位3頭 前走3着内の数', '上位3頭の馬番（外ほど大）', '着差のばらつき', '下位と上位の着差の開き', '過去走2走以下の割合', '重・不良', 'レース番号', '月（冬ほど大）']
cell = SM.cell


def hitotsu(r, K):
    """鞍の材料15個。K ＝ 馬名→その日より前の近走（新しい順）。上位3頭 ＝ 1〜3番人気"""
    n, H = r['n'], r['rows']; P = [[q for q in K.get(h['name'], []) if SM.nichi(q['day'], r['day']) <= 365][:5] for h in H]; T = [i for i, h in enumerate(H) if h['nin'] <= 3]
    pos = [[q['pos'] for q in p if q['pos'] is not None] for p in P]; mae = [bool(x) and sum(v <= .2 for v in x) * 2 >= len(x) for x in pos]; ato = [bool(x) and np.mean(x) >= .6 for x in pos]
    s = [[q['sa'] for q in p[:3] if q['sa'] is not None] for p in P]; s = [float(np.mean(x)) if x else None for x in s]
    ue = [s[i] for i in T if s[i] is not None]; sh = [x for x, h in zip(s, H) if h['nin'] >= 6 and x is not None]; zen = [x for x in s if x is not None]
    f = lambda g: float(sum(bool(P[i]) and g(P[i][0]) for i in T)); ub = sorted(h['ub'] for h in H)
    return [float(sum(mae)), float(sum(mae[i] for i in T)), float(sum(ato[i] for i in T)), f(lambda q: abs(q['dist'] - r['dist']) >= 200), f(lambda q: q['v'] != r['v']),
            f(lambda q: SM.nichi(q['day'], r['day']) >= 60), float(sum(not P[i] for i in T)), f(lambda q: q['chaku'] <= 3), float(np.mean([ub.index(H[i]['ub']) / (n - 1) for i in T])),
            float(np.std(zen)) if len(zen) >= 4 else None, float(np.mean(sh) - np.mean(ue)) if sh and ue else None, sum(len(p) <= 2 for p in P) / n,
            float(r['baba'][0] in '重不') if r['baba'] else None, float(r['R']), math.cos(2 * math.pi * (int(r['day'][4:6]) - 1) / 12)], any(P)


def yomu():
    """→ [鞍]。日の順に、その日の鞍の材料を作ってから、その日の結果を過去走に足す"""
    ds = {}
    for v in SM.VEN:
        for p in glob.glob(HERE + '/harvest_%s3y/*_res.json' % v):
            for R, x in json.load(open(p)).items(): ds[v, os.path.basename(p)[len(v):len(v) + 8], int(R)] = x['dist']
    K, D, out, nuke = {}, {}, [], dict(人気=0, 八頭未満=0, 過去走なし=0)
    for r in SM.yomu(): D.setdefault(r['day'], []).append(dict(r, dist=ds[r['v'], r['day'], r['R']]))
    for d in sorted(D):
        for r in D[d]:
            k = [h['nin'] for h in r['rows']]
            if r['n'] < 8: nuke['八頭未満'] += 1; continue
            if None in k or sorted(k) != list(range(1, r['n'] + 1)): nuke['人気'] += 1; continue
            X, aru = hitotsu(r, K)
            if not aru: nuke['過去走なし'] += d >= JOSO
            out.append(dict(day=d, v=r['v'], R=r['R'], n=r['n'], dist=r['dist'], X=X, aru=aru, y=sum(h['nin'] >= 6 and h['chaku'] <= 3 for h in r['rows']),
                            H=[(h['nin'], h['chaku'] <= 3, h['chaku'] == 1, h['ub']) for h in r['rows']]))
        for r in D[d]:
            t = [h['t'] for h in r['rows'] if h['t']]
            for h in r['rows']:
                K.setdefault(h['name'], []).insert(0, dict(day=d, v=r['v'], dist=r['dist'], chaku=h['chaku'], pos=(h['c1'] - 1) / (r['n'] - 1) if h['c1'] and r['n'] > 1 else None, sa=min(h['t'] - min(t), 5.) if h['t'] else None))
    return out, nuke


def kitai(D):
    """鞍の期待（6番人気以下の3着内の頭数）を返す関数"""
    a, b = {}, {}; nb = lambda r: (r['v'], min(r['n'], 14))
    for r in D: q = a.setdefault(nb(r), [0., 0]); q[0] += r['y']; q[1] += 1
    m = {k: (q[0] + .5) / (q[1] + 1) for k, q in a.items()}; zen = sum(r['y'] for r in D) / len(D)
    for r in D: q = b.setdefault((r['v'], r['dist']), [20., 20.]); q[0] += r['y']; q[1] += m[nb(r)]
    return lambda r: min(max(m.get(nb(r), zen) * (lambda q: q[0] / q[1])(b.get((r['v'], r['dist']), (1., 1.))), .1), 2.7)


def hyou(D):
    d = {}
    for r in D:
        for h in r['H']: c = d.setdefault((r['v'],) + cell(h[0], r['n']), [0, 0]); c[0] += h[1]; c[1] += 1
    return {k: (c[0] + .5) / (c[1] + 1) for k, c in d.items()}


def mat(D, f): return np.array([[np.nan if v is None else v for v in r['X']] for r in D], float), np.array([lo(f(r) / 3) for r in D]), np.array([r['y'] / 3 for r in D])


def gaku(D):
    """D ＝ 学習側の全鞍（助走も）→ 期待・表・係数"""
    f = kitai(D); L = [r for r in D if r['day'] >= JOSO and r['aru']]; X, o, y = mat(L, f); dy = [r['day'] for r in L]; fo = {d: i % 5 for i, d in enumerate(sorted(set(dy)))}; k = np.array([fo[d] for d in dy])
    son = lambda z, y: 3 * float(np.sum(np.logaddexp(0, z) - y * z)); ls = {}
    for l in LAM:
        s = 0.
        for i in range(5): A, mu = sorou(X[k != i]); B, _ = sorou(X[k == i], mu); b = newton(A, o[k != i], y[k != i], l / 3); s += son(o[k == i] + b[0] + B @ b[1:], y[k == i])     # 3席ぶんの尤度なので、縮める強さも3で割ってそろえる
        ls[l] = s
    lam = min(LAM, key=lambda l: ls[l]); A, mu = sorou(X); return dict(f=f, tb=hyou(D), b=newton(A, o, y, lam / 3), mu=mu, lam=lam, ls=ls, nashi=son(o, y), n=len(L))


def ten(D, M): X, _ = sorou(mat(D, M['f'])[0], M['mu']); return X @ M['b'][1:]


def odds():
    """(日, R) → {馬番: 単勝}。川崎だけ"""
    O = {}
    for p in glob.glob(HERE + '/harvest_kako5/kawa*.json'):
        for R, x in json.load(open(p)).items():
            o = {h['ub']: h['odds'] for h in x['horses'] if h.get('odds')}
            if o: O[os.path.basename(p)[4:12], int(R)] = o
    return O


ob = lambda o, n: (sum(o >= b for b in OBI), cell(1, n)[1])


def ohyou(D, O):
    d = {}
    for r in D:
        for h in r['H']:
            o = O.get((r['day'], r['R']), {}).get(h[3])
            if o: c = d.setdefault(ob(o, r['n']), [0, 0]); c[0] += h[1]; c[1] += 1
    return {k: (c[0] + .5) / (c[1] + 1) for k, c in d.items()}


def kazu(L, lab, nin, O=None, m=4000):
    """L ＝ [(鞍, 人気×頭数×場の表, オッズの表)]"""
    A = []; od = []
    for r, tb, ot in L:
        hs = [h for h in r['H'] if h[0] in nin]; w = (O or {}).get((r['day'], r['R']), {})
        A.append((sum(h[1] for h in hs), sum(tb[(r['v'],) + cell(h[0], r['n'])] for h in hs)))
        if ot and all(h[3] in w for h in hs): od.append((A[-1][0], sum(ot.get(ob(w[h[3]], r['n']), .05) for h in hs), sum(w[h[3]] * h[2] for h in hs) / len(hs)))
    A = np.array(A, float); s = A.sum(0); q = A[np.random.default_rng(1).integers(0, len(A), (m, len(A)))].sum(1); q = np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]); z = np.array(od, float)
    print('    %-9s %4d鞍 3着内 %4d/%4d（%4.1f%%）期待 %6.1f 比 %.2f［%.2f〜%.2f］%s' % (lab, len(A), s[0], len(A) * len(nin), 100 * s[0] / len(A) / len(nin), s[1], s[0] / s[1], *q,
          '  オッズの期待との比 %.2f・単勝回収 %.0f%%（%d鞍）' % (z[:, 0].sum() / z[:, 1].sum(), 100 * z[:, 2].mean(), len(z)) if len(z) else ''))
    return s[0] / s[1], q


def wake(D, key):
    """点数の高い順に3つ"""
    W = [r for _, r in sorted(zip(key, D), key=lambda x: (-x[0], x[1]['day'], x[1]['v'], x[1]['R']))]; k = round(len(W) / 3); return dict(上=W[:k], 中=W[k:-k], 下=W[-k:])


def main():
    D, nuke = yomu(); print('%d鞍 除いた鞍 %s' % (len(D), nuke)); O = odds()
    if '--tashika' in sys.argv:
        L = [r for r in D if r['day'] >= JOSO and r['aru']]; X = mat(L, lambda r: 1.)[0]
        for i, z in enumerate(ZAI): print('  %-16s 欠け %4.1f%% 平均 %6.2f 幅 %5.2f 最小 %.2f 最大 %.2f' % (z, 100 * np.isnan(X[:, i]).mean(), np.nanmean(X[:, i]), np.nanstd(X[:, i]), np.nanmin(X[:, i]), np.nanmax(X[:, i])))
        for v in SM.VEN: print('  ', SM.VEN[v], {k: sum(r['v'] == v and a <= r['day'] < b for r in L) for k, (a, b) in KIKAN.items()})
        k = [(r, O[r['day'], r['R']]) for r in L if r['v'] == 'kawa' and (r['day'], r['R']) in O]
        au = [sorted(r['H'], key=lambda h: o.get(h[3], 1e9))[i][0] == i + 1 for r, o in k for i in range(8)]
        print('  川崎のオッズ %d鞍・オッズの順と結果の人気が合う割合（8番人気まで） %.1f%%' % (len(k), 100 * np.mean(au))); return
    M = {k: gaku([r for r in D if r['day'] < a]) for k, (a, b) in KIKAN.items()}; E = {k: [r for r in D if a <= r['day'] < b and r['aru']] for k, (a, b) in KIKAN.items()}
    for k, m in M.items(): print('%s の学習 %d鞍 強さ %g 対数損失 材料なし %.1f → %s' % (k, m['n'], m['lam'], m['nashi'], ' '.join('%g:%.1f' % x for x in m['ls'].items())))
    print('係数（材料の幅1つぶん・＋＝荒れる側） ア／イ'); [print('  %-16s %+.3f／%+.3f %s' % (z, p, q, '同じ向き' if p * q > 0 else '')) for z, p, q in zip(ZAI, M['ア']['b'][1:], M['イ']['b'][1:])]
    KE = {k: [r for r in v if r['v'] == 'kawa'] for k, v in E.items()}; OT = {'ア': ohyou(KE['イ'], O), 'イ': ohyou(KE['ア'], O)}; G = {}
    for v in SM.VEN:
        print('■ %s' % SM.VEN[v]); W = {}
        for k in KIKAN:
            L = [r for r in E[k] if r['v'] == v]; w = wake(L, ten(L, M[k])); o = O if v == 'kawa' else None; print('  %s %d鞍 6番人気以下の3着内の頭数 %s' % (k, len(L), ' '.join('%s %.2f' % (g, np.mean([r['y'] for r in x])) for g, x in w.items())))
            for g in w:
                W[k, g] = [(r, M[k]['tb'], OT[k] if o else None) for r in w[g]]
                kazu(W[k, g], g + ' 6番', {6}, o); G[v, k, g] = kazu(W[k, g], g + ' 6〜8番', {6, 7, 8}, o)[0]
        print('  ア・イ合わせて')
        for g in '上中下': kazu(W['ア', g] + W['イ', g], g + ' 6番', {6}, o); G[v, g] = kazu(W['ア', g] + W['イ', g], g + ' 6〜8番', {6, 7, 8}, o)
    c = [all(G['kawa', k, '上'] >= 1.15 for k in KIKAN), all(G['kawa', k, '上'] - G['kawa', k, '下'] >= .2 for k in KIKAN), G['kawa', '上'][1][0] > 1]
    print('線（川崎） 上が1.15以上 %s・下より0.20以上 %s・幅の下が1.00より上 %s → %s' % (*['○' if x else '×' for x in c], '採る' if all(c) else '採らない'))
    print('参考：川崎を1番人気の単勝オッズが高い順に分けたとき'); W = {}
    for k in KIKAN:
        L = [r for r in KE[k] if (r['day'], r['R']) in O]; w = wake(L, [min(O[r['day'], r['R']].values()) for r in L]); t = ten(L, M[k])
        print('  %s 点数と1番人気のオッズの相関 %.2f' % (k, np.corrcoef(t, np.log([min(O[r['day'], r['R']].values()) for r in L]))[0, 1]))
        for g in '上下': W[k, g] = [(r, M[k]['tb'], OT[k]) for r in w[g]]; kazu(W[k, g], g + ' 6〜8番', {6, 7, 8}, O)
    for g in '上下': kazu(W['ア', g] + W['イ', g], '計' + g, {6, 7, 8}, O)
    L = [r for r in D if r['day'] >= '20261201' and r['v'] == 'kawa' and r['aru']]; w = wake(L, ten(L, M['イ'])); print('別の川崎 %d鞍（判定に使わない）' % len(L))
    for g in '上中下': kazu([(r, M['イ']['tb'], None) for r in w[g]], g + ' 6〜8番', {6, 7, 8})


if __name__ == '__main__': main()
