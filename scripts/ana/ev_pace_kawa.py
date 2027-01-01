# 川崎のペースの帯の表（tenkai_zu.py の PACE_DADJ）の出し方を3年分で比べる（2027-01-01）。案は測る前に決めた2つだけ。
# ★ 結果 ── どちらも入れていない。平均は A 50.2→50.7%・B 50.2→50.5% で、2通りとも後半が馬場あり・なしの両方で下がる（1,095鞍）。
#   EVCACHE=<置き場> python3 scripts/ana/ev_pace_kawa.py --ven 川崎 [--re]
# いま … 推定−実際 の中央値を引く（ルール131）／A … 推定−実際−0.18×min(先頭圏,4) の中央値を引く（浦和と同じ。ルール136）
# B … いまの表のまま、先頭圏の項を0にする。表はどれも反対の半分（境 2026/02/01）から出す＝リークなし。
# 採る線 … 4通り（前半/後半×馬場あり/なし）とも下がらない・平均+1.5pt以上・A は ×0.75 と ×1.25 でも平均が上がる。
# ★ 2026/12/14〜 の新しい砂の日は測定に入れない（KIRI より前だけ）。取れていれば、入れる表（全期間）での答え合わせを別に出す。
import sys, os, pickle, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_seido as S
E, VEN, a = S.E, S.VEN, sys.argv[1:]
KIRI = '20261201'
CELL = [('あり前', True, S.H1), ('あり後', True, S.H2), ('なし前', False, S.H1), ('なし後', False, S.H2)]
AN = [('いま', .18, 0, 1.0), ('A ×1.00', .18, .18, 1.0), ('A ×0.75', .18, .18, .75), ('A ×1.25', .18, .18, 1.25), ('B', 0, 0, 1.0)]


def load():
    c = os.path.join(S.SP, 'ev_pace_kawa_%s.pkl' % VEN)
    if os.path.exists(c) and '--re' not in a: return pickle.load(open(c, 'rb'))
    races = S.prep()
    ks = [r for r in E.load_all() if r['ven'] == VEN and r['day'] >= '20250601']
    assert len(ks) == len(races)
    for R, k in zip(races, ks):
        assert (R['day'], R['dist']) == (k['day'], k['dist'])
        R['R'] = int(k['R'])
    pickle.dump(races, open(c, 'wb'))
    return races


def tab(rs, k, minn=15):
    """距離ごとの 推定−実際−k×先頭圏 の中央値"""
    d = collections.defaultdict(list)
    for R in rs: d[R['dist']].append(R['_e'] - R['f3'] - k * min(R['_nf'], 4))
    return {q: st.median(x) for q, x in d.items() if len(x) >= minn}


def band(z): return 'h' if z < -.3 else 's' if z > .2 else 'm'


def obi(R, ub, kz, t, w):
    return band(R['_e'] - R['lv'][ub] - kz * min(R['_nf'], 4) - w * t.get(R['dist'], 0.0))


def main():
    al = load()
    for R in al:
        R['_nf'], R['_e'] = S.nfront(R), S.est(R)
        R['lv'] = {u: E.lvl(VEN, R['dist'], R['baba'] if u else None) for u in (True, False)}
    al = [R for R in al if None not in (R['_e'], R['f3'], *R['lv'].values())]
    for R in al: R['j'] = S.pace_act(R)
    rs = [R for R in al if R['day'] < KIRI]; new = [R for R in al if R['day'] >= KIRI]
    print(VEN, len(rs), '鞍', min(R['day'] for R in rs), '〜', max(R['day'] for R in rs))
    T = {k: (tab(filter(S.H1, rs), k), tab(filter(S.H2, rs), k), tab(rs, k)) for k in (0, .18)}
    f = lambda t: {q: round(x, 2) for q, x in sorted(t.items())}
    for k in T: print('表 k=%.2f 前半' % k, f(T[k][0]), '後半', f(T[k][1]), '全期間', f(T[k][2]))
    jn = collections.Counter(R['j'] for R in rs); base = None; P = {}
    for nm, kz, kt, w in AN:
        r = []
        for c, ub, sel in CELL:
            p = [(obi(R, ub, kz, T[kt][1 if S.H1(R) else 0], w), R) for R in rs if sel(R)]
            r.append(100 * sum(x == R['j'] for x, R in p) / len(p)); P[nm, c] = p
        base = base or r; df = [x - y for x, y in zip(r, base)]
        print('%-8s' % nm, ' '.join('%s %.1f(%+.1f)' % (c[0], x, d) for c, x, d in zip(CELL, r, df)), ' 平均 %.2f(%+.2f)' % (st.mean(r), st.mean(df)),
              '線◎' if min(df) >= 0 and st.mean(df) >= 1.5 else '')
        for lab, cs in (('あり', ('あり前', 'あり後')), ('なし', ('なし前', 'なし後'))):
            q = P[nm, cs[0]] + P[nm, cs[1]]
            print('     馬場%s 当たり/出した/実際 ' % lab, '  '.join('%s %d/%d/%d' % (b.upper(), sum(x == b == R['j'] for x, R in q), sum(x == b for x, _ in q), jn[b]) for b in 'hms'),
                  ' 外れ 速すぎ%d 遅すぎ%d' % (sum('hms'.index(x) < 'hms'.index(R['j']) for x, R in q), sum('hms'.index(x) > 'hms'.index(R['j']) for x, R in q)))
    for dist in sorted(T[0][2]):
        print('  %dm 馬場あり当たり ' % dist, ' '.join('%s %d' % (nm, sum(x == R['j'] for c in ('あり前', 'あり後') for x, R in P[nm, c] if R['dist'] == dist)) for nm, *_ in AN),
              '/%d鞍' % sum(R['dist'] == dist for R in rs))
    # 開催日ごとに引き直したときの差の幅（馬場あり・前後半あわせて）
    import random
    rnd = random.Random(1); ds = sorted({R['day'] for R in rs})
    for nm in ('A ×1.00', 'B'):
        d = collections.Counter()
        for c in ('あり前', 'あり後'):
            for (x, R), (y, _) in zip(P[nm, c], P['いま', c]): d[R['day']] += (x == R['j']) - (y == R['j'])
        v = sorted(sum(d[x] for x in rnd.choices(ds, k=len(ds))) / len(rs) * 100 for _ in range(2000))
        print('%s の差（馬場あり）95%%の幅 %+.1f〜%+.1f' % (nm, v[50], v[1949]))
    print('\n== 新しい砂の日（採否に使わない。表は全期間のもの）', len(new), '鞍')
    for d in sorted({R['day'] for R in new}):
        q = [R for R in new if R['day'] == d]
        print(d, q[0]['baba'], len(q), '鞍', ' '.join('%s %d' % (nm, sum(obi(R, True, kz, T[kt][2], w) == R['j'] for R in q)) for nm, kz, kt, w in AN))
        for R in q:
            print('   %2dR %dm 実%s ' % (R['R'], R['dist'], R['j'].upper()), ' '.join('%s=%s' % (nm, obi(R, True, kz, T[kt][2], w).upper()) for nm, kz, kt, w in AN))


if __name__ == '__main__': main()
