# 川崎のペースの帯の表（tenkai_zu.py の PACE_DADJ）の出し方を3年分で比べる（2027-01-01）。案は測る前に決めた2つだけ。
# ★ 結果 ── どちらも入れていない。平均は A 50.2→50.7%・B 50.2→50.5% で、2通りとも後半が馬場あり・なしの両方で下がる（1,095鞍）。
#   EVCACHE=<置き場> python3 scripts/ana/ev_pace_kawa.py --ven 川崎 [--re]
# いま … 推定−実際 の中央値を引く（ルール131）／A … 推定−実際−0.18×min(先頭圏,4) の中央値を引く（浦和と同じ。ルール136）
# B … いまの表のまま、先頭圏の項を0にする。表はどれも反対の半分（境 2026/02/01）から出す＝リークなし。
# 採る線 … 4通り（前半/後半×馬場あり/なし）とも下がらない・平均+1.5pt以上・A は ×0.75 と ×1.25 でも平均が上がる。
#   --kako5 [--saigo <1/1 の card.json>] … 過去走を他地区込みの harvest_kako5 に替えて測り、表を出し直す案1つを比べる（下の kako5() の★）。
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


# ★ --kako5（2027-01-01）── 本番の図と同じ材料（出馬表の過去5走・他地区込み）で測る。推定と先頭圏は本番の関数（tenkai.race・tenkai_zu.row_of）をそのまま呼ぶ。
#   いま … 南関だけの過去走で作った表／案 … kako5 の過去走で同じ作り方（推定−実際 の中央値・15鞍未満は0）で出し直した表。どちらも反対の半分から。
#   「本番の表」は PACE_DADJ の値そのもの（全期間から作ったので、少し良く見える。参考）。0.18・水準・閾値は変えない。
#   採る線（測る前に決めた）… いま→案 が4通りとも下がらず、平均 +1.0pt 以上。
# ★ 結果 ── 入れていない。平均 いま50.50 → 案50.22%（あり前−0.21・あり後−1.45・なし前+0.21・なし後+0.32）。
#   推定は南関の走しか使わない（tenkai.prof）ので、他地区の走は「5走の枠を食う」ことと先頭圏にだけ効く。推定の差は平均−0.05秒。
def kako5():
    import json
    import tenkai as T, tenkai_zu as Z
    card = a[a.index('--saigo') + 1] if '--saigo' in a else None
    c = os.path.join(S.SP, 'ev_pace_kawa_kako5.pkl')
    if os.path.exists(c) and '--re' not in a: al = pickle.load(open(c, 'rb'))
    else:
        al = load(); J = {}; ks = {(r['day'], int(r['R'])): r for r in E.load_all() if r['ven'] == VEN}
        for R in al:
            d = R['day']
            if d not in J: J[d] = json.load(open(os.path.join(HERE, 'harvest_kako5', 'kawa%s.json' % d)))
            R['k5'] = mise(R, J[d][str(R['R'])], ks[d, R['R']], T, Z)
            R['n5'] = (R['_e'], R['_nf']) = S.est(R), S.nfront(R)
        pickle.dump(al, open(c, 'wb'))
    if card:
        D = json.load(open(card)); ks = {int(r['R']): r for r in E.load_all() if r['ven'] == VEN and r['day'] == '20270101'}
        for R in al:
            if R['day'] == '20270101':
                x = mise(R, D[str(R['R'])], ks[R['R']], T, Z)
                if x != R['k5']: print('1/1 %dR 発走前の出馬表と kako5 で値がちがう' % R['R'], R['k5'], '→', x)
                R['k5'] = x
    for R in al: R['lv'] = {u: E.lvl(VEN, R['dist'], R['baba'] if u else None) for u in (True, False)}; R['j'] = S.pace_act(R)
    ok = [R for R in al if None not in (R['n5'][0], R['k5'][0], R['f3'], *R['lv'].values())]
    for R in al:
        if (R['n5'][0] is None) != (R['k5'][0] is None): print('推定が片方だけ無い', R['day'], R['R'], R['n5'], R['k5'])
    rs = [R for R in ok if R['day'] < KIRI]; new = [R for R in ok if R['day'] >= KIRI]
    def kae(L, k): return [dict(R, _e=R[k][0], _nf=R[k][1]) for R in L]
    X = {k: kae(rs, k) for k in ('n5', 'k5')}
    print(VEN, len(rs), '鞍（前半%d・後半%d）' % (sum(map(S.H1, rs)), sum(map(S.H2, rs))))
    df = [R['k5'][0] - R['n5'][0] for R in rs]; dn = [min(R['k5'][1], 4) - min(R['n5'][1], 4) for R in rs]
    print('推定（kako5−南関だけ）変わった%d鞍・0.1秒以上%d 平均%+.3f 速く%d 遅く%d ／先頭圏（上限4）変わった%d鞍 平均%+.3f' % (
        sum(abs(x) > 1e-9 for x in df), sum(abs(x) >= .1 for x in df), st.mean(df), sum(x < -1e-9 for x in df), sum(x > 1e-9 for x in df), sum(x != 0 for x in dn), st.mean(dn)))
    TB = {k: (tab(filter(S.H1, X[k]), 0), tab(filter(S.H2, X[k]), 0), tab(X[k], 0)) for k in X}
    P5 = {d: v for (v0, d), v in Z.PACE_DADJ.items() if v0 == VEN}; TB['本番'] = (P5,) * 3; TB['なし'] = ({},) * 3
    f = lambda t: {q: round(x, 2) for q, x in sorted(t.items())}
    for k in TB: print('表', k, '前半', f(TB[k][0]), '後半', f(TB[k][1]), '全期間', f(TB[k][2]))
    Q = {}; I = lambda R: 1 if S.H1(R) else 0
    for nm, k, t in (('南関だけの過去走・いまの表', 'n5', 'n5'), ('kako5・いまの表', 'k5', 'n5'), ('kako5・案（出し直した表）', 'k5', 'k5'), ('南関だけ・本番の表', 'n5', '本番'), ('kako5・本番の表', 'k5', '本番'), ('kako5・補正なし', 'k5', 'なし')):
        r = Q[nm] = []
        for _, ub, sel in CELL:
            p = [(obi(R, ub, .18, TB[t][I(R)], 1.), R) for R in X[k] if sel(R)]; d = ['hms'.index(x) - 'hms'.index(R['j']) for x, R in p]
            r.append((100 * d.count(0) / len(d), sum(v < 0 for v in d), sum(v > 0 for v in d), p))
        print('%-16s' % nm, ' '.join('%s %.1f（速%d遅%d）' % (c[0], *x[:3]) for c, x in zip(CELL, r)), '平均 %.2f' % st.mean(x[0] for x in r))
    i, n = Q['kako5・いまの表'], Q['kako5・案（出し直した表）']; g = [y[0] - x[0] for x, y in zip(i, n)]
    print('案−いま', ' '.join('%+.2f' % v for v in g), '平均 %+.2f' % st.mean(g), ' 線', '◎' if min(g) >= 0 and st.mean(g) >= 1 else '届かない')
    for dist in sorted({R['dist'] for R in rs}):
        print('  %dm %d鞍 馬場ありの当たり(速/遅) ' % (dist, sum(R['dist'] == dist for R in rs)), '  '.join('%s %d(%d/%d)' % (nm, *[sum(h('hms'.index(x) - 'hms'.index(R['j'])) for q in Q[nm][:2] for x, R in q[3] if R['dist'] == dist) for h in (lambda v: v == 0, lambda v: v < 0, lambda v: v > 0)]) for nm in list(Q)[:3]))
    if not card: return
    print('\n== 最後の確認（採否に使わない。表は全期間のもの）')
    M_ = [('南関だけ・本番の表', 'n5', '本番'), ('kako5・本番の表', 'k5', '本番'), ('kako5・案', 'k5', 'k5')]; T_ = collections.Counter()
    for d in sorted({R['day'] for R in new}):
        for ub in (True, False):
            o = []
            for nm, k, t in M_:
                v = ['hms'.index(obi(R, ub, .18, TB[t][2], 1.)) - 'hms'.index(R['j']) for R in kae([R for R in new if R['day'] == d], k)]
                c3 = (v.count(0), sum(x < 0 for x in v), sum(x > 0 for x in v)); o.append('%s %d/%d（速%d遅%d）' % (nm, c3[0], len(v), *c3[1:]))
                for q, x in zip('当速遅', c3): T_[nm, ub, d >= '2027', q] += x
            print(d, '馬場あり' if ub else '馬場なし', '  '.join(o))
    for (nm, ub, y, q), v in T_.items():
        if q == '当': print('計', '1/1' if y else '12月', '馬場あり' if ub else '馬場なし', nm, v, '速', T_[nm, ub, y, '速'], '遅', T_[nm, ub, y, '遅'])


def mise(R, v, r, T, Z):
    """出馬表 v の過去5走から、本番の関数で（推定前3F, 先頭圏の頭数）。走った馬だけ（取消は除く）"""
    assert v['dist'] == R['dist']
    U = {h['ub']: h for h in v['horses']}; H = []
    for x in r['rows']:
        h = U[x['ub']]; assert h['name'] == x['name'], (R['day'], R['R'], h['name'], x['name'])
        H.append(dict(h, past=h['past'][:5]))
    q = [Z.row_of(h, R['dist'], {}, VEN)['pos_c1'] for h in H]
    return (T.race(dict(dist=R['dist'], horses=H), VEN)[1] or {}).get('f3'), sum(p is not None and p <= Z.SENTOKEN_TH for p in q)


if __name__ == '__main__': kako5() if '--kako5' in a else main()
