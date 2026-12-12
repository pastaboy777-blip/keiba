# 過去走の「残り600m地点での先頭との秒差」で次走の位置を当てられるか、3年分で測る（2026-12-12）。
#   EVCACHE=<dir> python3 scripts/ana/ev_g600.py --ven 船橋|大井|川崎 [--re] [--only BSAC...]
# ★ 秒差 g ＝（走破 − 上がり）−（勝ちタイム − ラップの最後の3区間の合計）（ichi_curve.py と同じ）。
#   ラップが無い・最初の区間が 0〜200m に収まらない（最後の3区間が200m×3でない）・ラップの合計が勝ちタイムと
#   0.15秒より離れる鞍は使えない（その走は今までどおり4角の相対順位）。
# ★ 案（直線の図。過去走の4角相対 r4 を置き換える／混ぜる）
#   A  … g ÷ その鞍の g の幅（最大−最小）
#   B  … (1−w)×r4 ＋ w×A（w 0.3／0.5。値の山を見るため 0.7 も）
#   C  … g（秒）を直近重みづけし、今日の鞍の中で 0〜1 に順位化して4角の代表値の代わりに（g の無い馬は今までどおり）
#   D  … A を 0.2秒きざみに丸めた g で出す
#   スタートの図 … 4角の項（船橋 smx0.8 の0.2・4角で代用の馬）に A／B0.5
# ★ 結果（2026-12-12）── 26通り（3場 × 直線6・スタート2 ＋ 船橋スタートのとなりの値2）。**通ったものは0**。tenkai_zu.py は変えていない。
#   秒差が取れた過去走 大井 80,555/80,591本（100.0%）・船橋 42,842/42,869（99.9%）・川崎 49,366/49,391（99.9%）。
#   1本の走の中で r4 と A の相関 0.90／0.87／0.82。
#   直線の図 ── A・C・D は3場とも人気なしでずれが悪くなる（C がいちばん悪い +0.004〜+0.011）。B は人気ありだけ少し良くなるが
#   人気なしで悪くなる（いちばん近い 大井 B0.5: −0.0004/−0.0009/+0.0010/+0.0000、川崎 B0.3: −0.0015/−0.0006/+0.0009/+0.0007）。
#   スタートの図 ── 大井・川崎は4角の項が効く馬がいない（smx1.0・代用の馬は他地点の角）ので差は0。
#   船橋は S-A・S-B0.5・S-B0.7 が ずれ4通りとも小さい（○）が、先頭が人気なしで 0.5〜0.8pt 下がる。
# ★ 鞍・過去走・式は ev_zure*.py / ev_kawa.py と同じ（2025/06〜・馬番順でリークなし）。基準は**いまの図の式**
#   （ルール107〜123。船橋 直線の中団騎手0.3・0本・1本、大井 地点違い0.4・他地点の角・流れ0.04・0本、
#    川崎 地点違い0.4・他地点の角・中団騎手0.15（スタート）・0本（直線））。
# ★ 採る条件（ルール107・109・114・116と同じ）── その図で「前半／後半 × 人気あり／なし」の4通りとも全体のずれが小さく、
#   先頭の的中が下がらない。となりの値で落ちる孤立した点は入れない。
import sys, os, json, pickle, statistics as st
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_ven as E
import ev_zure as Z
import ev_zure2 as Z2

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
ONLY = a[a.index('--only') + 1] if '--only' in a else 'BS'
SP = os.environ.get('EVCACHE', '/tmp')
Z.VEN = Z2.VEN = VEN
H1, H2, CELLS = Z.H1, Z.H2, Z.CELLS


# ---------------------------------------------------------------- 秒差
def race_g(r):
    """その鞍の 馬番 → g（秒）。使えない鞍は {}。"""
    L = r.get('lap') or []
    D = r['dist']; n = len(L)
    if n < 4: return {}
    first = D - 200 * (n - 1)
    if not (0 < first <= 200): return {}
    win = [x for x in r['rows'] if x.get('chaku') == 1 and x.get('t')]
    if not win or abs(win[0]['t'] - sum(L)) > 0.15: return {}
    T600 = sum(L) - sum(L[-3:])
    return {x['ub']: (x['t'] - x['agari']) - T600 for x in r['rows']
            if x.get('chaku') and x.get('t') and x.get('agari')}


class RK(list):
    """corners() の戻り値に g を持たせる入れ物（rk の中身は変えない）。"""
    g = None
    w = None


_GC = {}


def _corners(r, x, N):
    rk = RK(_corners0(r, x, N))
    k = id(r)
    if k not in _GC:
        G = race_g(r)
        _GC[k] = (G, (max(G.values()) - min(G.values())) if len(G) >= 2 else None)
    G, w = _GC[k]
    if x['ub'] in G and w:
        rk.g, rk.w = G[x['ub']], w
    return rk


_corners0 = Z.corners


def prep():
    Z.corners = _corners
    try:
        races = Z.prep()
    finally:
        Z.corners = _corners0
    for R in races:
        for h in R['H']:
            for p in h['P']:
                rk = p['rk']                    # 同じ走の dict は何鞍もの P で共有されている
                if isinstance(rk, RK):
                    p['g'], p['gw'] = rk.g, rk.w
                    p['rk'] = list(rk)
    return races


# ---------------------------------------------------------------- いまの式
NC = json.load(open(os.path.join(HERE, 'nashi_coef.json')))
NC.update(json.load(open(os.path.join(HERE, 'nashi_coef_kawa.json'))))
NASHI = {('船橋', True), ('大井', False), ('大井', True), ('川崎', True)}
IPPON = {('船橋', True): 1.0}
VS = dict(Z.VS[VEN])
if VEN == '川崎': VS['other'] = 0.4
CC = {'大井': {False: dict(map=('back', 1.0, 'daiyo')), True: {}},
      '船橋': {False: {}, True: dict(mid=('jk', .3, .4, .7))},
      '川崎': {False: dict(map=('back', 1.0, 'daiyo'), mid=('jk', .15, .4, .7)), True: {}}}[VEN]


def nashi_v(h, R, choku, az=True):
    if (VEN, choku) not in NASHI: return None
    c = NC['%s|%s' % (VEN, '直線' if choku else 'スタート')]
    b = dict(zip(c['cols'], c['b']))
    v = b['const'] + b['w'] * (h['waku'] - 4.5) / 7.0
    if h['jk1'] is not None: v += b['j'] * (h['jk1'] - 0.5) + b['jn']
    if az and all(not x['P'] for x in R['H']): v += b['az']
    return v


# ---------------------------------------------------------------- 案（過去走の r4 を置き換える）
def gval(p, rnd=None):
    if p.get('g') is None or not p.get('gw'): return None
    g = p['g']
    if rnd: g = round(g / rnd) * rnd
    return g / p['gw']


def tr_h(h, mode, w):
    """過去走の r4 を案に合わせて差し替えた h。"""
    P2 = []
    for p in h['P']:
        A = gval(p, 0.2 if mode == 'D' else None)
        if A is None:
            P2.append(p); continue
        if mode in ('A', 'D'):
            P2.append(dict(p, r4=A))
        elif mode == 'B':
            P2.append(dict(p, r4=(A if p['r4'] is None else (1 - w) * p['r4'] + w * A)))
        else:
            P2.append(p)
    return dict(h, P=P2)


def tr_C(R):
    """案C ── g（秒）の直近重みづけを鞍の中で 0〜1 に順位化し、その馬の4角の走すべての r4 をその値に。"""
    gs = {}
    for h in R['H']:
        xs = [p['g'] for p in h['P'] if p.get('g') is not None]
        if xs: gs[h['ub']] = Z.wmean(xs)
    if len(gs) < 2: return R
    o = sorted(gs, key=lambda u: (gs[u], u)); m = len(o)
    rk = {u: i / (m - 1) for i, u in enumerate(o)}
    H2_ = []
    for h in R['H']:
        if h['ub'] in rk:
            H2_.append(dict(h, P=[dict(p, r4=rk[h['ub']]) if (p['r4'] is not None or p.get('g') is not None) else p
                                  for p in h['P']]))
        else:
            H2_.append(h)
    return dict(R, H=H2_)


def variant(races, mode, w=None):
    if mode is None: return races
    if mode == 'C': return [tr_C(R) for R in races]
    return [dict(R, H=[tr_h(h, mode, w) for h in R['H']]) for R in races]


# ---------------------------------------------------------------- 図と評価
def chart(R, choku, nin_on):
    cc = dict(CC[choku], _non=nin_on)
    ipn = IPPON.get((VEN, choku))
    ps = {}
    for h in R['H']:
        p, n = Z2.pos(h, R, choku, VS, cc)
        nin = h['nin'] if nin_on else None
        if p is not None and ipn and not nin and n == 1:
            ww = ipn / (1.0 + ipn)
            p = (1 - ww) * p + ww * nashi_v(h, R, choku, az=False)
        if p is not None and nin:
            k = Z2.kfor(h, R, choku, VS, cc); ww = k / (n + k)
            p = (1 - ww) * p + ww * Z2.prior0(nin)
        elif p is None and nin:
            p = Z2.prior0(nin)
        elif p is None:
            p = nashi_v(h, R, choku)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u))


def per_race(races, choku, nin_on, sel):
    key = 'a4' if choku else 'a1'
    out = []
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o = chart(R, choku, nin_on); n = len(o)
        es = [abs(o.index(h['ub']) / (n - 1) - h[key]) for h in act]
        out.append((sum(es), len(es), o[0] == lead, lead in o[:2]))
    return out


def summ(pr):
    E_ = sum(x[0] for x in pr); N = sum(x[1] for x in pr); nr = len(pr)
    return dict(e=E_ / N, hit=100 * sum(x[2] for x in pr) / nr, top2=100 * sum(x[3] for x in pr) / nr, nr=nr)


def tstat(p0, p1):
    ds = [b[0] / b[1] - a_[0] / a_[1] for a_, b in zip(p0, p1)]
    sd = st.pstdev(ds)
    return st.mean(ds) / (sd / len(ds) ** .5) if sd else 0.0


def run(races, choku, variants, title=''):
    nm = '直線' if choku else 'スタート'
    P0 = {l: per_race(races, choku, nin, sel) for nin, sel, l in CELLS}
    base = {l: summ(P0[l]) for l in P0}
    print('\n== %s %s の図 %s ── 差は 全体のずれ/先頭/前2頭' % (VEN, nm, title))
    print('   基準: ' + '  '.join('%s %.4f/%.1f/%.1f(%d)' % (l, base[l]['e'], base[l]['hit'], base[l]['top2'], base[l]['nr'])
                                  for _, _, l in CELLS))
    out = []
    for lab, mode, w in variants:
        rv = variant(races, mode, w)
        P1 = {l: per_race(rv, choku, nin, sel) for nin, sel, l in CELLS}
        res = {l: summ(P1[l]) for l in P1}
        ok = all(res[l]['e'] < base[l]['e'] and res[l]['hit'] >= base[l]['hit'] for l in res)
        okz = all(res[l]['e'] < base[l]['e'] for l in res)
        mark = '◎' if ok else '○' if okz else '　'
        ts = '  t ' + ' '.join('%+.1f' % tstat(P0[l], P1[l]) for _, _, l in CELLS)
        print('%s %-22s %s%s' % (mark, lab, '  '.join('%+.4f/%+.1f/%+.1f' % (
            res[l]['e'] - base[l]['e'], res[l]['hit'] - base[l]['hit'], res[l]['top2'] - base[l]['top2'])
            for _, _, l in CELLS), ts))
        out.append((lab, mark, {l: (res[l]['e'] - base[l]['e'], res[l]['hit'] - base[l]['hit']) for l in res}))
    return base, out


if __name__ == '__main__':
    cache = os.path.join(SP, 'ev_g600_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = prep(); pickle.dump(races, open(cache, 'wb'))
    print(VEN, len(races), '鞍', races[0]['day'], '…', races[-1]['day'],
          ' 前半', sum(1 for R in races if H1(R)), ' 後半', sum(1 for R in races if H2(R)))
    # 秒差が取れた過去走の割合
    nP = ng = n4 = ng4 = 0
    for R in races:
        for h in R['H']:
            for p in h['P']:
                nP += 1; ng += p['g'] is not None
                if p['r4'] is not None: n4 += 1; ng4 += p['g'] is not None
    print('過去走 %d本のうち秒差あり %d（%.1f%%）／4角のある走 %d本のうち %d（%.1f%%）' % (
        nP, ng, 100 * ng / nP, n4, ng4, 100 * ng4 / n4))
    if 'P' in ONLY:     # 1本の走の中での相関（r4 と A）
        xs = [(p['r4'], gval(p)) for R in races for h in R['H'] for p in h['P'] if p['r4'] is not None and gval(p) is not None]
        mx = st.mean(x for x, _ in xs); my = st.mean(y for _, y in xs)
        cov = sum((x - mx) * (y - my) for x, y in xs) / len(xs)
        print('r4 と A の相関 %.3f（%d本）' % (cov / (st.pstdev([x for x, _ in xs]) * st.pstdev([y for _, y in xs])), len(xs)))
    tot = {}
    if 'B' in ONLY:
        V = [('A g÷幅', 'A', None), ('B w0.3', 'B', 0.3), ('B w0.5', 'B', 0.5), ('B w0.7', 'B', 0.7),
             ('C 秒の順位', 'C', None), ('D 0.2秒丸め', 'D', None)]
        tot['直線'] = run(races, True, V, '（4角相対を秒差で）')[1]
    if 'S' in ONLY:
        V = [('S-A g÷幅', 'A', None), ('S-B w0.5', 'B', 0.5)]
        tot['スタート'] = run(races, False, V, '（4角の項を秒差で）')[1]
    if 'Y' in ONLY:
        V = [('B w0.2', 'B', 0.2), ('B w0.4', 'B', 0.4), ('B w0.6', 'B', 0.6)]
        tot['直線Y'] = run(races, True, V, '（となりの値）')[1]
    if 'Z' in ONLY:
        V = [('S-B w0.3', 'B', 0.3), ('S-B w0.7', 'B', 0.7)]
        tot['スタートZ'] = run(races, False, V, '（となりの値）')[1]
    n = sum(len(v) for v in tot.values())
    print('\n計 %d通り: %s' % (n, {k: [(x[0], x[1]) for x in v] for k, v in tot.items()}))
