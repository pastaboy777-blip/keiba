# 浦和のペースの帯（tenkai_zu.py の PACE_DADJ と水準）を3年分で測り直す（2027-01-01）。案は測る前に決めた2つだけ。
# ★ 結果 ── どちらも入れていない。949鞍の平均は いま48.3% → A 46.3%・B 45.1% で、4通りとも下がる（補正なしは40.4%）。
#   EVCACHE=<置き場> python3 scripts/ana/ev_pace_ura.py --ven 浦和 [--re] [--saigo]
# いま … tenkai_zu.py に入っている表のまま（2026年の562鞍から出した表なので、2026年の鞍では「いま」に有利）。
# A … 推定−実際−0.18×min(先頭圏,4) の距離ごとの平均を引く。全体の平均へ (n×距離 + 15×全体)/(n+15) で縮める。1300m も入れる。
# B … A ＋ 推定と比べる水準（場×距離×馬場。8鞍未満は全馬場）も出し直す。
# ★ 表も水準も反対の半分（2025/06〜・境 2026/02/01＝ev_pace_kawa.py と同じ）だけから出す。過去走はその日より前の5走。
# ★ 実際の帯は既存の評価と同じ ＝ toki.json の馬場ありの水準±0.3。B でもここは変えない（物差しを動かさない）。
# ★ 採る線 … 4通りとも今より下がらない・平均 +1.0pt 以上。両方通ったら平均の高いほう。
# ★ 帯の式は人気を使わない（先頭圏は人気へ寄せる前の位置）ので、4通りは 前半/後半×馬場あり/なし で数える（ev_pace_kawa.py と同じ）。
# ★ 12/21〜25 は測定に入れない。--saigo を付けたときだけ、全期間の表で1回見る。
import sys, os, random, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_pace_kawa as W
import tenkai_zu as Z
S, E, VEN = W.S, W.E, W.VEN
KIRI, K0 = '20261221', 15
NOW = {d: x for (v, d), x in Z.PACE_DADJ.items() if v == VEN}


def tabA(rs):
    d = collections.defaultdict(list)
    for R in rs: d[R['dist']].append(R['_e'] - R['f3'] - Z.PACE_K * min(R['_nf'], Z.PACE_CAP))
    al = st.mean(x for v in d.values() for x in v)
    return {q: (sum(v) + K0 * al) / (len(v) + K0) for q, v in d.items()}


def sui(rs):
    d = collections.defaultdict(list)
    for R in rs:
        d[R['dist'], R['baba']].append(R['f3']); d[R['dist'], None].append(R['f3'])
    return {k: st.median(v) for k, v in d.items() if len(v) >= (S.T.MIN_BABA if k[1] else 1)}


def lv(R, ub, L):
    if L is None: return R['lv'][ub]
    return L.get((R['dist'], R['baba'] if ub else None)) or L.get((R['dist'], None)) or R['lv'][ub]


def obi(R, ub, t, L):
    return W.band(R['_e'] - lv(R, ub, L) - Z.PACE_K * min(R['_nf'], Z.PACE_CAP) - t.get(R['dist'], 0.0))


def muki(p):
    return '速すぎ%d 遅すぎ%d' % (sum('hms'.index(x) < 'hms'.index(R['j']) for x, R in p), sum('hms'.index(x) > 'hms'.index(R['j']) for x, R in p))


def main():
    al = W.load()
    for R in al:
        R['_nf'], R['_e'] = S.nfront(R), S.est(R)
        R['lv'] = {u: E.lvl(VEN, R['dist'], R['baba'] if u else None) for u in (True, False)}
    n0 = len(al)
    al = [R for R in al if None not in (R['_e'], R['f3'], *R['lv'].values())]
    for R in al: R['j'] = S.pace_act(R)
    rs = [R for R in al if R['day'] < KIRI]; new = [R for R in al if R['day'] >= KIRI]
    h = [list(filter(f, rs)) for f in (S.H1, S.H2)]
    print(VEN, '全%d鞍 → 推定か実際の無い鞍を除き、測るのは %d鞍（前半%d 後半%d）' % (n0, len(rs), *map(len, h)), rs[0]['day'], '〜', rs[-1]['day'])
    f = lambda t: {q: round(x, 2) for q, x in sorted(t.items())}
    T = [tabA(x) for x in h]; L = [sui(x) for x in h]; Tz, Lz = tabA(rs), sui(rs)
    print('いまの表', f(NOW), '\nA の表 前半', f(T[0]), '後半', f(T[1]), '全期間', f(Tz), '鞍', dict(sorted(collections.Counter(R['dist'] for R in rs).items())))
    M = [st.median(R['_e'] - R['f3'] - .18 * min(R['_nf'], 4) for R in x) for x in h]
    print('片寄りの中央値（全距離） 前半%+.2f 後半%+.2f' % tuple(M))
    opp = lambda R: 1 if S.H1(R) else 0
    AN = [('いま', lambda R: (NOW, None)), ('A', lambda R: (T[opp(R)], None)), ('B', lambda R: (T[opp(R)], L[opp(R)])),
          ('補正なし（参考。案ではない）', lambda R: ({}, None))]
    base = None; P = {}
    for nm, g in AN:
        r = []
        for c, ub, sel in W.CELL:
            P[nm, c] = p = [(obi(R, ub, *g(R)), R) for R in rs if sel(R)]
            r.append(100 * sum(x == R['j'] for x, R in p) / len(p))
        base = base or r; df = [x - y for x, y in zip(r, base)]
        print('%-3s' % nm, ' '.join('%s %.1f(%+.1f)' % (c[0], x, d) for c, x, d in zip(W.CELL, r, df)), ' 平均 %.2f(%+.2f)' % (st.mean(r), st.mean(df)),
              '線◎' if nm in 'AB' and min(df) >= 0 and st.mean(df) >= 1.0 else '')
        for c, *_ in W.CELL:
            p = P[nm, c]
            print('     %s 当たり%d/%d 外れ %s  出した' % (c, sum(x == R['j'] for x, R in p), len(p), muki(p)), dict(sorted(collections.Counter(x for x, _ in p).items())), '実際', dict(sorted(collections.Counter(R['j'] for _, R in p).items())))
    for d in sorted(Tz):
        print('  %dm（%d鞍）馬場あり当たり ' % (d, sum(R['dist'] == d for R in rs)), ' '.join('%s %d' % (nm, sum(x == R['j'] for c in ('あり前', 'あり後') for x, R in P[nm, c] if R['dist'] == d)) for nm, _ in AN))
    rnd = random.Random(1); ds = sorted({R['day'] for R in rs})
    for nm in 'AB':
        d = collections.Counter()
        for c, *_ in W.CELL:
            for (x, R), (y, _) in zip(P[nm, c], P['いま', c]): d[R['day']] += ((x == R['j']) - (y == R['j'])) / 2
        v = sorted(sum(d[x] for x in rnd.choices(ds, k=len(ds))) / len(rs) * 100 for _ in range(2000))
        print('%s の差（馬場あり・なしの平均）開催日ごとに引き直した95%%の幅 %+.1f〜%+.1f' % (nm, v[50], v[1949]))
    if '--saigo' not in sys.argv: return
    print('\n== 12/21〜25（採否に使わない。表は全期間のもの・馬場あり）')
    AZ = [('いま', NOW, None), ('A', Tz, None), ('B', Tz, Lz)]
    for d in sorted({R['day'] for R in new}) + ['']:
        q = [R for R in new if R['day'] == d or not d]
        print(d or '5日', len(q), '鞍', ' ／ '.join('%s %d %s' % (nm, sum(obi(R, True, t, l) == R['j'] for R in q), muki([(obi(R, True, t, l), R) for R in q])) for nm, t, l in AZ))


if __name__ == '__main__': main()
