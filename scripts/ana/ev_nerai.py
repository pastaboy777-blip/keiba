# 川崎の直線の図で「どこを狙えばよいか」（前／前〜中／中／中〜後ろ）を鞍ごとに決められるかを測る（2027-01-01）。
#   EVCACHE=<dir> python3 scripts/ana/ev_nerai.py [--re] [--only 1|2|3|4|6|7]
# ★ 鞍・過去走・図の式は ev_kawa.py と同じ（2025/06〜・馬番順・過去走はその日より前の5走＝リークなし）。
#   図の並びは今の直線の図（VEN_NASHI の川崎＝反対の半分で出した係数）。ペース想定は tenkai_zu.py のルール97＋131。
# ★ 6・7 は内外（枠1〜4／5〜8）と当日の馬場感を足した版（同じ日の追加の指示）。図の縦は重なり避けの段で、内外の意味を持たないので枠で代用。
#   候補12 ＝ 前後4つ × 全部／内／外。比べる相手は「学習側でいちばん良い固定の候補」。
#   版1（朝）＝ 距離×ペース想定（全馬場の水準）×先頭圏。版2（5R以降）＝ 馬場×距離×ペース想定×先頭圏×馬場感の前後×馬場感の内外。
#   馬場感 ＝ その日の前の鞍の（3着内馬のうち4角で前半分にいた割合 − 前半分の頭数の割合）が、学習側の平均よりどれだけ前か。
#   Σ差/(鞍数+4) で0へ縮め、±0.04 の内は「ふつう」。内外は外枠（5〜8）の割合で同じに出す。
# ★ 測る前に決めたこと ──
#   候補は4つ（図の並びの 0〜40%／0〜60%／30〜70%／50〜100%。境は四捨五入）。
#   物差し ＝ 3着内馬を拾えた割合 − 囲んだ頭数の割合（鞍ごとに出して平均）。
#   見積もり ＝ 反対の半分の平均。組（馬場×距離×ペース想定×先頭圏×頭数）→ 距離 → 全体 の順に、50鞍ぶんの重みで縮める。
#   先頭圏は 0-1／2／3頭以上、頭数は 10以下／11-12／13以上。
#   採る条件 ＝ 前半/後半×人気あり/なしの4通りとも「いつも前」「いつも前〜中」の両方より良い。
#   足し算の形（条件ごとのずれを別々に縮めて足す）は、組が細かすぎて距離だけに戻っていないかを見る確かめ用。採否には使わない。
# ★ 結果（1,097鞍）── 鞍ごとに選ぶ形は、版1・版2・候補12・候補4のどれも「いつも前」を4通りすべてでは上回らなかった。
#   ★ このあとユーザーが「前開催からで良いよ」と範囲を決めたので、図の囲みは ev_nerai_zen.py の6日で決めている。こちらは参考。
#   馬場感は次の鞍に続いていなかった（前後の相関 前半+0.05・後半−0.02）。H×差し寄りの日の外の差しも3着内率は上がっていない。
#   ★ この物差しは足し算になる（全部＝内＋外）ので、片側だけを囲む案は、もう片側がでたらめ以下のときしか勝てない。
import sys, os, pickle, statistics as st, collections, math
if '--ven' not in sys.argv: sys.argv += ['--ven', '川崎']
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_kawa as W, ev_seido as S
import tenkai_zu as TZ
E, Z = W.E, W.Z
a = sys.argv[1:]
ONLY = a[a.index('--only') + 1] if '--only' in a else '123467'
CAND = [('前', 0, .4), ('前〜中', 0, .6), ('中', .3, .7), ('中〜後ろ', .5, 1)]
K0 = 50
rnd = lambda x: int(math.floor(x + .5 + 1e-9))
H1, H2, CELLS = W.H1, W.H2, W.CELLS


def load(nm, f):
    p = os.path.join(W.SP, nm)
    if os.path.exists(p) and '--re' not in a: return pickle.load(open(p, 'rb'))
    r = f(); pickle.dump(r, open(p, 'wb')); return r


def order(R, fs, nin_on):
    """いまの直線の図の並びと、並びの順の位置（W.chart は並びしか返さないので、値は W.sorted で横取りする）。"""
    got = {}
    W.sorted = lambda d, key=None: (got.update(d), sorted(d, key=key))[1]
    try: o = W.chart(R, True, V0, dict(nashi=fs), nin_on)
    finally: del W.sorted
    return o, [got[u] for u in o]


def seg(n, lo, hi): return rnd(n * lo), rnd(n * hi)


def score(R, o, lo, hi):
    n = len(o); i, j = seg(n, lo, hi)
    t3 = R['_t3']
    return len(t3 & set(o[i:j])) / len(t3) - (j - i) / n


def key(R): return (R['baba'], R['dist'], R['_pc'], min(max(R['_nf'], 1), 3), 0 if R['_n'] <= 10 else 1 if R['_n'] <= 12 else 2)


def fit(tr, nin):
    """→ R を渡すと候補4つの見積もり（組→距離→全体）"""
    G = collections.defaultdict(list)
    for R in tr:
        s = R['_s'][nin]
        for k in ('all', ('d', R['dist']), key(R)): G[k].append(s)
        for i, v in enumerate(key(R)): G[('m', i, v)].append(s)
    mean = lambda L, c: sum(x[c] for x in L) / len(L) if L else 0
    def est(R):
        out = []
        for c in range(4):
            m = mean(G['all'], c)
            for k in (('d', R['dist']), key(R)):
                L = G.get(k, []); m = (len(L) * mean(L, c) + K0 * m) / (len(L) + K0)
            out.append(m)
        return out
    def add(R):
        out = []
        for c in range(4):
            g = m = mean(G['all'], c)
            for i, v in enumerate(key(R)):
                L = G.get(('m', i, v), []); m += (mean(L, c) - g) * len(L) / (len(L) + K0) if L else 0
            out.append(m)
        return out
    return est, add


def sb(x): return '良 稍重 重 不良'.split().index(x) if x in '良 稍重 重 不良'.split() else 9


V0 = dict(Z.VS['川崎'])


def junbi():
    races = load('ev_zure_川崎.pkl', Z.prep)
    sd = {}
    for R in load('ev_seido_川崎.pkl', S.prep): sd[(R['day'], R['dist'], tuple((h['ub'], h['nin'], h['chaku']) for h in R['H']))] = R
    fs, _ = W.nashi_fn(races, 1.0)
    use = []; day = {}
    for R in races:
        L = day.setdefault(R['day'], []); R['_mae'] = list(L)      # その鞍より前に終わった鞍の寄りだけ
        x = [h for h in R['H'] if h['a4'] is not None]; t3 = [h for h in x if h['chaku'] and h['chaku'] <= 3]
        if len(x) >= 5 and t3:
            f = lambda g: sum(map(g, t3)) / len(t3) - sum(map(g, x)) / len(x)
            L.append((f(lambda h: h['a4'] < .5), f(lambda h: h['waku'] >= 5)))
        else: L.append(None)
        q = sd[(R['day'], R['dist'], tuple((h['ub'], h['nin'], h['chaku']) for h in R['H']))]
        R['_nf'] = S.nfront(q); e = S.est(q); lv = E.lvl('川崎', R['dist'], R['baba'])
        z = None if e is None or lv is None else (e - lv) - .18 * min(R['_nf'], 4) - TZ.PACE_DADJ.get(('川崎', R['dist']), 0)
        R['_pc'] = 'm' if z is None else 'h' if z < -.3 else 's' if z > .2 else 'm'
        lv0 = E.lvl('川崎', R['dist'], None); z = None if e is None or lv0 is None else (e - lv0) - .18 * min(R['_nf'], 4) - TZ.PACE_DADJ.get(('川崎', R['dist']), 0)
        R['_pc0'] = 'm' if z is None else 'h' if z < -.3 else 's' if z > .2 else 'm'
        R['_n'] = len(R['H']); R['_t3'] = {h['ub'] for h in R['H'] if h['chaku'] and h['chaku'] <= 3}
        R['_w'] = {h['ub'] for h in R['H'] if h['chaku'] == 1}
        # 全頭過去走なし（新馬）は図を作らない
        if R['_n'] < 5 or not R['_t3'] or not any(h['P'] for h in R['H']): continue
        q = {nin: order(R, fs, nin) for nin in (True, False)}
        R['_o'] = {k: v[0] for k, v in q.items()}; R['_p'] = {k: v[1] for k, v in q.items()}
        R['_s'] = {nin: [score(R, R['_o'][nin], lo, hi) for _, lo, hi in CAND] for nin in (True, False)}
        W_ = {h['ub']: h['waku'] for h in R['H']}; R['_s12'] = {}
        for nin in (True, False):
            o = R['_o'][nin]; v = []
            for _, lo, hi in CAND:
                i, j = seg(len(o), lo, hi)
                for g in (o[i:j], [u for u in o[i:j] if W_[u] <= 4], [u for u in o[i:j] if W_[u] >= 5]):
                    v.append(len(R['_t3'] & set(g)) / len(R['_t3']) - len(g) / len(o))
            R['_s12'][nin] = v
        use.append(R)
    return use


C12 = [n + s for n, _, _ in CAND for s in ('', '・内', '・外')]


def kan(R, mu):
    """馬場感（前後・外内）。mu は学習側の平均。4鞍に満たなければ None"""
    L = [x for x in R['_mae'] if x]
    return None if len(L) < 4 else [sum(x[i] - mu[i] for x in L) / (len(L) + 4) for i in (0, 1)]


def heikin(tr):
    L = [x for R in tr for x in R['_mae'][-1:] if x]
    return [st.mean(x[i] for x in L) for i in (0, 1)]


b3 = lambda z: 0 if abs(z) < .04 else 1 if z > 0 else -1
HAN = {'版1': lambda R, mu: (R['dist'], R['_pc0'], min(max(R['_nf'], 1), 3)),
       '版2': lambda R, mu: (R['dist'], R['baba'], R['_pc'], min(max(R['_nf'], 1), 3)) + tuple(map(b3, kan(R, mu)))}


def erabi(te, tr, nin, han, cs):
    """te の鞍ごとに選んだ候補（組→距離→全体）・足し算の形で選んだ候補・学習側でいちばん良い固定の候補"""
    mu = heikin(tr); kf = HAN[han]; G = collections.defaultdict(list)
    if han == '版2': tr = [R for R in tr if kan(R, mu)]
    for R in tr:
        k = kf(R, mu)
        for q in ('all', ('d', k[0]), k, *[('m', i, v) for i, v in enumerate(k)]): G[q].append(R['_s12'][nin])
    M = {q: (len(L), [sum(x[c] for x in L) / len(L) for c in range(12)]) for q, L in G.items()}
    g = M['all'][1]; no = (0, g); best = lambda f: max(cs, key=f); A = []; B = []
    for R in te:
        k = kf(R, mu); m = list(g)
        for q in (('d', k[0]), k):
            n, x = M.get(q, no); m = [(n * x[c] + K0 * m[c]) / (n + K0) for c in range(12)]
        A.append(best(lambda c: m[c]))
        ad = list(g)
        for i, v in enumerate(k):
            n, x = M.get(('m', i, v), no); ad = [ad[c] + (x[c] - g[c]) * n / (n + K0) for c in range(12)]
        B.append(best(lambda c: ad[c]))
    return A, B, best(lambda c: g[c])


if __name__ == '__main__':
    use = junbi()
    print('川崎 %d鞍（前半%d・後半%d）' % (len(use), sum(map(H1, use)), sum(map(H2, use))))
    if '1' in ONLY:
        print('\n== 1 図の前から k ／ 人気順に同じ頭数  （3着内を拾えた%／勝ち馬%／1頭あたり3着内%）')
        for nin, sel, lab in CELLS:
            for k in (.4, .5, .6):
                r = []
                for src in ('図', '人気'):
                    t = tt = w = m = nr = 0
                    for R in filter(sel, use):
                        o = R['_o'][nin] if src == '図' else [h['ub'] for h in sorted(R['H'], key=lambda h: (h['nin'] or 99, h['ub']))]
                        s = set(o[:rnd(k * len(o))]); t += len(s & R['_t3']); tt += len(R['_t3']); w += bool(s & R['_w']); m += len(s); nr += 1
                    r.append('%s %.1f／%.1f／%.1f' % (src, 100 * t / tt, 100 * w / nr, 100 * t / m))
                print('  %s %d%%  %s' % (lab, k * 100, '   '.join(r)))
    if '2' in ONLY:
        print('\n== 2 鞍ごとの場所決め（拾えた割合 − 頭数の割合・pt）')
        for nin, sel, lab in CELLS:
            te = [R for R in use if sel(R)]; tr = [R for R in use if not sel(R)]
            est, add = fit(tr, nin); out = []
            fx = [100 * st.mean(R['_s'][nin][c] for R in te) for c in range(4)]
            for nm, f in (('組→距離→全体', est), ('足し算（確かめ用）', add)):
                ch = []
                for R in te:
                    v = f(R); ch.append(v.index(max(v)))
                d = [R['_s'][nin][c] for R, c in zip(te, ch)]
                se = lambda b: 100 * st.pstdev([x - R['_s'][nin][b] for x, R in zip(d, te)]) / len(d) ** .5
                mm = 100 * st.mean(d)
                out.append('%s %.2f（前との差%+.2f±%.2f・前〜中との差%+.2f±%.2f）選んだ数 %s' % (nm, mm, mm - fx[0], se(0), mm - fx[1], se(1),
                           ' '.join('%s%d' % (CAND[c][0], ch.count(c)) for c in range(4))))
            print('  %s %d鞍 固定: %s' % (lab, len(te), '  '.join('%s %.2f' % (CAND[c][0], fx[c]) for c in range(4))))
            for x in out: print('      ' + x)
        allm = [st.mean(100 * st.mean(R['_s'][nin][c] for R in use if sel(R)) for nin, sel, _ in CELLS) for c in range(4)]
        print('  4通りの平均 ' + '  '.join('%s %.2f' % (CAND[c][0], allm[c]) for c in range(4)))
    if '3' in ONLY:
        print('\n== 3 条件ごとに、固定4つの物差し（人気なし・前半｜後半）')
        for nm, f in (('馬場', lambda R: R['baba']), ('距離', lambda R: R['dist']), ('ペース想定', lambda R: R['_pc'].upper()),
                      ('先頭圏', lambda R: key(R)[3]), ('頭数', lambda R: ('10以下', '11-12', '13以上')[key(R)[4]])):
            for v in sorted({f(R) for R in use}, key=lambda v: (sb(v), str(v))):
                r = []
                for sel in (H1, H2):
                    L = [R['_s'][False] for R in use if sel(R) and f(R) == v]
                    r.append('%4d鞍 %s' % (len(L), ' '.join('%5.1f' % (100 * st.mean(x[c] for x in L)) if L else '-' for c in range(4))))
                print('  %s %-5s %s' % (nm, v, ' ｜ '.join(r)))
        print('\n== 3b 図の3分の1ごとの3着内率（馬場×距離×ペース想定・人気なし）。中か後ろが前を上回る組')
        G = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0])
        for R in use:
            o = R['_o'][False]; n = len(o)
            for hf in ('全', '前半' if H1(R) else '後半'):
                g = G[(R['baba'], R['dist'], R['_pc'].upper(), hf)]; g[6] += 1
                for i, u in enumerate(o):
                    b = 0 if i < n / 3 else 1 if i < 2 * n / 3 else 2
                    g[b] += u in R['_t3']; g[b + 3] += 1
        rt = lambda g: [100 * g[i] / g[i + 3] if g[i + 3] else 0 for i in range(3)]
        ks = {k[:3] for k in G}; both = []
        for k in sorted(ks, key=lambda k: (sb(k[0]), k[1:])):
            g = G[k + ('全',)]; r = rt(g); h = [rt(G[k + (x,)]) if k + (x,) in G else None for x in ('前半', '後半')]
            up = [x is not None and max(x[1:]) > x[0] for x in h]
            if all(up): both.append(k)
            if max(r[1:]) > r[0] or all(up): print('  %s %dm %s %d鞍%s 前%.1f 中%.1f 後ろ%.1f  前半/後半とも上回る:%s' % (*k, g[6], '' if g[6] >= 100 else '（参考）', *r, all(up)))
        print('  組の数 %d・100鞍以上 %d・両半分とも前以外が上 %d' % (len(ks), sum(G[k + ('全',)][6] >= 100 for k in ks), len(both)))
    if '4' in ONLY:
        print('\n== 4 実際の4角の3分の1ごとの3着内率（川崎3年分すべて。ペース想定だけは過去走の引ける2025/06〜）')
        def tab(items, nm, f):
            G = collections.defaultdict(lambda: [0] * 7)
            for R, rows in items:
                x = [(r4, c) for r4, c in rows if r4 is not None]; n = len(rows)
                if len(x) < 5: continue
                g = G[f(R)]; g[6] += 1
                for r4, c in x:
                    i = round(r4 * (n - 1)); b = 0 if i < n / 3 else 1 if i < 2 * n / 3 else 2
                    g[b] += bool(c and c <= 3); g[b + 3] += 1
            for v in sorted(G, key=lambda v: (sb(v), str(v))):
                g = G[v]; print('  %s %-4s %4d鞍  前 %.1f  中 %.1f  後ろ %.1f' % (nm, v, g[6], *[100 * g[i] / g[i + 3] for i in range(3)]))
        al = [(r, [(x['_r4'], x['chaku']) for x in r['rows']]) for r in E.load_all() if r['ven'] == '川崎']
        tab(al, '全体', lambda R: '')
        tab(al, '馬場', lambda R: R['baba']); tab(al, '距離', lambda R: R['dist'])
        u = [(R, [(h['a4'], h['chaku']) for h in R['H']]) for R in use]
        tab(u, '図のペース想定', lambda R: R['_pc'].upper())
        def pa(R): x = S.pace_act(R); return x.upper() if x else '-'
        tab(u, '実際のペース', pa)
    if '6' in ONLY:
        for cs, nm in ((range(12), '前後×内外の12'), (range(0, 12, 3), '前後4つだけ')):
            print('\n== 6 鞍ごとの場所決め 候補 %s（拾えた割合 − 頭数の割合・pt。[ ]は足し算の形＝確かめ用）' % nm)
            for nin, sel, lab in CELLS:
                tr = [R for R in use if not sel(R)]; mu = heikin(tr); cs = list(cs)
                for han in ('版1', '版2'):
                    te = [R for R in use if sel(R) and (han == '版1' or kan(R, mu))]
                    v = lambda ch: [100 * R['_s12'][nin][c] for R, c in zip(te, ch)]
                    A, B, fx = erabi(te, tr, nin, han, cs); F = v([fx] * len(te)); a_, b_ = v(A), v(B)
                    df = lambda x, y: '%+.2f±%.2f' % (st.mean(x) - st.mean(y), st.pstdev([p - q for p, q in zip(x, y)]) / len(x) ** .5)
                    s = ''
                    if han == '版2': s = ' 同じ鞍の版1 %.2f（版1との差 %s）' % (st.mean(v(erabi(te, tr, nin, '版1', cs)[0])), df(a_, v(erabi(te, tr, nin, '版1', cs)[0])))
                    cn = collections.Counter(A); cb = collections.Counter(B)
                    sh = lambda c: ' '.join('%s%d' % (C12[k], n) for k, n in c.most_common())
                    print('  %s %s %d鞍 固定[%s] %.2f  鞍ごと %.2f（差 %s）選 %s%s  [足し算 差 %s 選 %s]' % (
                        lab, han, len(te), C12[fx], st.mean(F), st.mean(a_), df(a_, F), sh(cn), s, df(b_, F), sh(cb)))
        print('  固定12の物差し（人気なし・前半｜後半） ' + '  '.join('%s %.1f｜%.1f' % (C12[c], *[100 * st.mean(R['_s12'][False][c] for R in use if s(R)) for s in (H1, H2)]) for c in range(12)))
    if '7' in ONLY:
        mu = heikin(use); u = [R for R in use if kan(R, mu)]
        print('\n== 7 図のペース × 当日の傾向（前の鞍が平均より前寄り＝前残り／後ろ寄り＝差し）ごとの3着内率（5R以降 %d鞍・内外は枠1〜4／5〜8）' % len(u))
        for src in ('実際の4角', '図（人気なし）'):
            print('  ' + src)
            for pc in 'hms':
                for kd, kn in ((1, '前残り'), (-1, '差し')):
                    for nm, s in (('', lambda R: 1), ('前半', H1), ('後半', H2)):
                        L = [R for R in u if R['_pc'] == pc and (kan(R, mu)[0] > 0) == (kd > 0) and s(R)]; g = [[0, 0] for _ in range(4)]
                        for R in L:
                            o = R['_o'][False]
                            for h in R['H']:
                                x = h['a4'] if src[0] == '実' else o.index(h['ub']) / (len(o) - 1)
                                if x is None: continue
                                q = g[(0 if x < .5 else 2) + (h['waku'] >= 5)]; q[0] += h['ub'] in R['_t3']; q[1] += 1
                        print('    %s×%s%s %d鞍  %s' % (pc.upper(), kn, nm and '（%s）' % nm, len(L), '  '.join('%s %.1f' % (a_, 100 * q[0] / max(1, q[1])) for a_, q in zip(('前内', '前外', '後内', '後外'), g))))
        print('  朝から続くか：前の鞍の寄り（縮めた値）と、その鞍の寄りの相関')
        for i, nm in enumerate(('前後', '外内')):
            for s, lab in ((H1, '前半'), (H2, '後半')):
                P = []
                for R in filter(s, u):
                    x = [h for h in R['H'] if h['a4'] is not None]; t3 = [h for h in x if h['ub'] in R['_t3']]
                    if len(x) < 5 or not t3: continue
                    f = (lambda h: h['a4'] < .5) if i == 0 else (lambda h: h['waku'] >= 5)
                    P.append((kan(R, mu)[i], sum(map(f, t3)) / len(t3) - sum(map(f, x)) / len(x)))
                print('    %s %s r=%.3f（%d鞍）' % (nm, lab, st.correlation(*zip(*P)), len(P)))
