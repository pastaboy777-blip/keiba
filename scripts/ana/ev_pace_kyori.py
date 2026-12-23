# 場×距離ごとに、ペースの推定（推定前3F）の片寄りを3年分で測り、直す案を比べる（CLAUDE.md ルール131）。
#   python3 scripts/ana/ev_pace_kyori.py --ven 川崎|大井|船橋|浦和 [--re]
# ★ ev_seido.py の prep()（2025/06〜・馬番順・過去走はその日より前の5走＝リークなし）と帯の式（ルール97）をそのまま使う。
# ★ 片寄り ＝（推定 − 水準）と（実際 − 水準）の差。水準は馬場ありの前3F（馬場別セルが薄ければ全馬場）。
# ★ 案は「反対の半分で出した 場×距離 のずれを z から引く」と「距離ごとの閾値を反対の半分で選ぶ」。
#   採る条件 ── 馬場ありの前半・後半とも上がり、馬場なしの前半・後半とも下がらない。となりの重みでも通ること。
import sys, os, pickle, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_seido as S
E = S.E
VEN = S.VEN
a = sys.argv[1:]
H1, H2 = S.H1, S.H2


def kyokai(races):
    """浦和だけ、前半/後半の境を「鞍数が半々になる開催日」にする（2026年分しか無く、2026/02/01 では前半が約40鞍になる）。
    ほかの場は S.H1 / S.H2（2026/02/01）のまま。"""
    global H1, H2
    if VEN != '浦和': return
    c = collections.Counter(R['day'] for R in races)
    n = 0; best = None
    for d in sorted(c):               # d より前の鞍数がいちばん半分に近い日
        if best is None or abs(n - len(races) / 2) < best[0]: best = (abs(n - len(races) / 2), d)
        n += c[d]
    D = best[1]
    H1, H2 = (lambda R: R['day'] < D), (lambda R: R['day'] >= D)
    print('前半/後半の境', D, ' 前半', sum(map(H1, races)), '後半', sum(map(H2, races)), '鞍')


def act(R, lv):
    return 'h' if R['f3'] < lv - .3 else 's' if R['f3'] > lv + .3 else 'm'


def pred(R, ub, adj=0.0, H=-.3, Sx=.2):
    lv = E.lvl(VEN, R['dist'], R['baba'] if ub else None)
    e = R['_e']
    if e is None or lv is None: return None
    z = (e - lv) - .18 * min(R['_nf'], 4) - adj
    return 'h' if z < H else 's' if z > Sx else 'm'


def score(races, sel, ub, adjf=None, thf=None, dists=None):
    ok = n = 0
    for R in races:
        if not sel(R) or R['f3'] is None: continue
        lva = E.lvl(VEN, R['dist'], R['baba'])
        if lva is None or R['_e'] is None: continue
        adj = adjf(R) if (adjf and (dists is None or R['dist'] in dists)) else 0.0
        H, Sx = thf(R) if (thf and (dists is None or R['dist'] in dists)) else (-.3, .2)
        pc = pred(R, ub, adj, H, Sx)
        ok += pc == act(R, lva); n += 1
    return ok, n


def dtab(races, sel, f=st.median, minn=15):
    d = collections.defaultdict(list)
    for R in races:
        if not sel(R) or R['f3'] is None or R['_e'] is None: continue
        d[R['dist']].append(R['_e'] - R['f3'])
    return {k: f(x) for k, x in d.items() if len(x) >= minn}


def main():
    cache = os.path.join(S.SP, 'ev_seido_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = S.prep(); pickle.dump(races, open(cache, 'wb'))
    for R in races:
        R['_nf'] = S.nfront(R); R['_e'] = S.est(R)
    print(VEN, len(races), '鞍')
    kyokai(races)
    # ── 1. 片寄りの表
    print('\n== 距離別（推定−水準）と（実際−水準）。水準は馬場あり。平均／中央値・前半｜後半')
    d = collections.defaultdict(lambda: collections.defaultdict(list))
    for R in races:
        if R['f3'] is None or R['_e'] is None: continue
        lv = E.lvl(VEN, R['dist'], R['baba'])
        if lv is None: continue
        hf = '前' if H1(R) else '後'
        for k in ('全', hf):
            d[R['dist']][k].append((R['_e'] - lv, R['f3'] - lv))
        d[R['dist']]['馬' + R['baba']].append((R['_e'] - lv, R['f3'] - lv))
    for dist in sorted(d):
        L = d[dist]['全']
        if len(L) < 10: continue
        def s(LL):
            if not LL: return '   -'
            e = [x[0] for x in LL]; r = [x[1] for x in LL]; df = [x[0] - x[1] for x in LL]
            se = st.pstdev(df) / len(df) ** .5 if len(df) > 1 else 0
            return '%3d鞍 推定%+.2f 実際%+.2f 差%+.2f(中%+.2f ±%.2f)' % (len(LL), st.mean(e), st.mean(r), st.mean(df), st.median(df), se)
        print('%dm 全 %s' % (dist, s(L)))
        print('      前 %s' % s(d[dist]['前']))
        print('      後 %s' % s(d[dist]['後']))
        for b in ('良', '稍重', '重', '不良'):
            if len(d[dist]['馬' + b]) >= 10:
                print('      %s %s' % (b, s(d[dist]['馬' + b])))
    # ── 2. 案
    t1, t2 = dtab(races, H1), dtab(races, H2)
    a1, a2 = dtab(races, H1, st.mean), dtab(races, H2, st.mean)
    print('\n反対の半分で出すずれ（中央値）前半で出した値', {k: round(v, 2) for k, v in sorted(t1.items())},
          '後半', {k: round(v, 2) for k, v in sorted(t2.items())})
    def xf(T1, T2, w=1.0, rel=False):
        def f(R):
            t = T2 if H1(R) else T1
            b = t.get(R['dist'])
            if b is None: return 0.0
            if rel:
                allv = st.median(list(t.values()))
                b -= allv
            return w * b
        return f
    V = []
    for w in (.25, .5, .75, 1.0, 1.25, 1.5):
        V.append(('距離ごとのずれ(中央値) ×%.2f 全距離' % w, dict(adjf=xf(t1, t2, w))))
    for w in (.5, 1.0):
        V.append(('距離ごとのずれ(平均) ×%.2f 全距離' % w, dict(adjf=xf(a1, a2, w))))
    dmain = sorted(k for k in set(t1) & set(t2))
    for dist in dmain:
        for w in (.5, 1.0):
            V.append(('距離ごとのずれ(中央値) ×%.2f %dmだけ' % (w, dist), dict(adjf=xf(t1, t2, w), dists={dist})))
    if len(dmain) >= 2:
        # ずれの大きい2距離（全期間の中央値の絶対値）だけ
        big = sorted(dmain, key=lambda k: -abs((t1[k] + t2[k]) / 2))[:2]
        for w in (.75, 1.0, 1.25):
            V.append(('距離ごとのずれ(中央値) ×%.2f %sだけ' % (w, '+'.join('%dm' % x for x in sorted(big))), dict(adjf=xf(t1, t2, w), dists=set(big))))
        top = big[0]
        for w in (.75, 1.25):
            V.append(('距離ごとのずれ(中央値) ×%.2f %dmだけ' % (w, top), dict(adjf=xf(t1, t2, w), dists={top})))
    # 距離ごとの閾値（反対の半分で選ぶ）
    grid = [(h_, s_) for h_ in (-.6, -.5, -.4, -.3, -.2, -.1, 0) for s_ in (-.1, 0, .1, .2, .3, .4, .5)]
    best = {}
    for nm, sel in (('前', H1), ('後', H2)):
        for dist in dmain:
            sd = lambda R, sel=sel, dist=dist: sel(R) and R['dist'] == dist
            best[(nm, dist)] = max(grid, key=lambda g: (score(races, sd, True, thf=lambda R: g)[0], -abs(g[0] + .3) - abs(g[1] - .2)))
    thx = lambda R: best[('後' if H1(R) else '前', R['dist'])] if ('前', R['dist']) in best else (-.3, .2)
    V.append(('距離ごとの閾値（反対の半分で選ぶ）全距離', dict(thf=thx)))
    for dist in dmain:
        V.append(('距離ごとの閾値（反対の半分）%dmだけ' % dist, dict(thf=thx, dists={dist})))
    b = [score(races, sel, ub) for ub in (True, False) for sel in (H1, H2)]
    pc = lambda r: 100 * r[0] / r[1] if r[1] else 0
    print('\n== 帯の的中（馬場あり 前／後 ｜ 馬場なし 前／後）')
    print('　 %-40s あり %5.1f%% %5.1f%% | なし %5.1f%% %5.1f%%  (%d/%d鞍)' % ('いま（ルール97）', *(pc(x) for x in b), b[0][1], b[1][1]))
    passed = []
    for lab, v in V:
        r = [score(races, sel, ub, **v) for ub in (True, False) for sel in (H1, H2)]
        ok = r[0][0] > b[0][0] and r[1][0] > b[1][0] and r[2][0] >= b[2][0] and r[3][0] >= b[3][0]
        print('%s %-40s あり %5.1f%% %5.1f%% | なし %5.1f%% %5.1f%%  差(鞍) %+d %+d | %+d %+d' % (
            '◎' if ok else '　', lab, *(pc(x) for x in r), *(r[i][0] - b[i][0] for i in range(4))))
        if ok: passed.append(lab)
    # 3年分すべてで出した距離ごとのずれ（入れるときの表）
    print('\n全期間のずれ（中央値）', {k: round(v, 2) for k, v in sorted(dtab(races, lambda R: True).items())})
    print('試した数', len(V), '通ったもの', passed)
    if VEN == '浦和': ura3(races)


def ura3(races):
    """浦和の3案（測る前に決めた。2026-12-23）。線 ── 馬場あり・なしの前半・後半とも、×1.0 と となりの ×0.75・×1.25 で上がる。
      案1 ルール131と同じ（推定−実際 の中央値を引く）
      案2 先頭圏の項まで含めた z の片寄り（推定−実際−0.18×先頭圏 の中央値）を引く
      案3 過去走の前半を、その走の 場×距離×馬場 の水準との比で測り直す（引く表は無い）"""
    B = E.B
    def lev(p):
        c = B.get('%s|%d|%s' % (p['ven'], p['dist'], p['baba']))
        if not c or c['n'] < S.T.MIN_BABA: c = B.get('%s|%d' % (p['ven'], p['dist']))
        return c['t'] - c['a3'] if c else None
    lo_hi = S.T.band
    for R in races:
        rs = []
        lo, hi = lo_hi(R['dist'])
        for h in R['H']:
            x = [(p['t'] - p['ag']) / lev(p) for p in h['P']
                 if lo <= p['dist'] <= hi and p.get('t') and p.get('ag') and p['t'] > p['ag'] and lev(p)]
            if x: rs.append(st.median(x))
        R['_q'] = st.mean(sorted(rs)[:3]) - 1 if rs else None
    def tab(sel, k, minn=15):
        d = collections.defaultdict(list)
        for R in races:
            if sel(R) and R['f3'] is not None and R['_e'] is not None:
                d[R['dist']].append(R['_e'] - R['f3'] - k * min(R['_nf'], 4))
        return {q: st.median(x) for q, x in d.items() if len(x) >= minn}
    T1 = {k: (tab(H1, k), tab(H2, k)) for k in (0, .18)}
    def z(R, an, w, ub):
        lv = E.lvl(VEN, R['dist'], R['baba'] if ub else None)
        if an == 3:
            if R['_q'] is None: return None
            return w * R['_q'] * lv - .18 * min(R['_nf'], 4)
        t = T1[0 if an < 2 else .18][1 if H1(R) else 0]     # 反対の半分の表
        return R['_e'] - lv - .18 * min(R['_nf'], 4) - (w * t.get(R['dist'], 0.0) if an else 0)
    band = lambda x: 'h' if x < -.3 else 's' if x > .2 else 'm'
    def sc(an, w, sel, ub):
        ok = n = 0; mix = collections.Counter()
        for R in races:
            lva = E.lvl(VEN, R['dist'], R['baba'])
            if not sel(R) or R['f3'] is None or R['_e'] is None or lva is None: continue
            x = z(R, an, w, ub); pc = band(x) if x is not None else 'm'
            ok += pc == act(R, lva); n += 1; mix[pc] += 1
        return ok, n, mix
    print('\n== 浦和の3案。表（前半で出した／後半で出した） 案1', *[{k: round(v, 2) for k, v in sorted(t.items())} for t in T1[0]],
          ' 案2', *[{k: round(v, 2) for k, v in sorted(t.items())} for t in T1[.18]])
    cell = [(ub, sel) for ub in (True, False) for sel in (H1, H2)]
    b = [sc(0, 0, sel, ub) for ub, sel in cell]
    ac = collections.Counter(act(R, E.lvl(VEN, R['dist'], R['baba'])) for R in races if R['f3'] is not None and R['_e'] is not None)
    print('   実際', dict(ac))
    for an, w in [(0, 0)] + [(an, w) for an in (1, 2, 3) for w in (1.0, .75, 1.25)]:
        r = [sc(an, w, sel, ub) for ub, sel in cell]
        print('%s 案%d ×%.2f あり 前%d/%d=%.1f%% 後%d/%d=%.1f%% | なし 前%.1f%% 後%.1f%%  差(鞍) %+d %+d | %+d %+d  帯(あり) H%d M%d S%d' % (
            '◎' if all(x[0] > y[0] for x, y in zip(r[:2], b)) else '　', an, w, *r[0][:2], 100 * r[0][0] / r[0][1], *r[1][:2], 100 * r[1][0] / r[1][1],
            100 * r[2][0] / r[2][1], 100 * r[3][0] / r[3][1], *(x[0] - y[0] for x, y in zip(r, b)),
            *(r[0][2][k] + r[1][2][k] for k in 'hms')))
    print('   全期間の表 案1', {k: round(v, 2) for k, v in sorted(tab(lambda R: True, 0).items())},
          '案2', {k: round(v, 2) for k, v in sorted(tab(lambda R: True, .18).items())})


main()
