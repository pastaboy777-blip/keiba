# 隊列図の精度を上げる案を3年分でまとめて測る（CLAUDE.md ルール114）。
#   python3 scripts/ana/ev_seido.py [--ven 船橋|大井] [--re] [--only A|B|C]
# ★ 入れたもの（大井だけ）── スタートの図「地点の違う最初の角を重み0.4で混ぜる（代用は4角のまま）」・
#   直線の図「過去走の流れの速さ +0.04」。tenkai_zu.py の VEN_OTHER / VEN_PZ。
# ★ ev_ven.py / ev_kinsei.py と同じ式・同じ鞍（2025/06〜・馬番順でリークなし・過去走はその日より前の5走）。
#   いまの図の式（ルール87・89・92・107・109）を写した基準に、案を1つずつ足して比べる。
# ★ A … ペースの帯（ルール97 の z）／B … 直線の図／C … スタートの図。
# ★ 採る条件（ルール107・109と同じ）── 図は「前半／後半 × 人気あり／なし」の4通りとも、ずれが小さく先頭の的中が下がらない。
#   ペースは両半分で的中が上がる（馬場あり）。
import sys, os, pickle, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_ven as E
import tenkai as T

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
ONLY = a[a.index('--only') + 1] if '--only' in a else 'ABC'
SP = os.environ.get('EVCACHE', '/tmp')


def prep():
    rs = E.load_all()
    hist, races = {}, []
    for r in rs:
        rows = sorted(r['rows'], key=lambda x: x['ub'])
        N = len(rows)
        nt = E.NCOR.get((r['ven'], r['dist'])) or len(r.get('corner_raw') or {}) or None
        lv = E.lvl(r['ven'], r['dist'], r['baba'])
        if r['ven'] == VEN and r['day'] >= '20250601':
            H = []
            lo, hi = T.band(r['dist'])
            for x in rows:
                P = hist.get(x['name'], [])[:5]
                es = [(p['dist'] - 600) / (p['t'] - p['ag']) for p in P
                      if lo <= p['dist'] <= hi and p.get('t') and p.get('ag') and p['t'] > p['ag']]
                H.append(dict(ub=x['ub'], waku=x.get('waku') or 4, nin=x.get('nin'), P=P, nt=nt,
                              dd=(r['dist'] - P[0]['dist']) if P else None,
                              e=(st.median(es) if es else None),
                              a1=x['_r1'], a4=x['_r4'], chaku=x['chaku']))
            races.append(dict(day=r['day'], dist=r['dist'], baba=r['baba'], ven=r['ven'], f3=r['f3'], H=H))
        for x in rows:
            L = hist.setdefault(x['name'], [])
            L.insert(0, dict(r1=x['_r1'], r4=x['_r4'], nt=nt, dist=r['dist'], ven=r['ven'], day=r['day'],
                             baba=r['baba'], chaku=x['chaku'], N=N, t=x.get('t'), ag=x.get('agari'),
                             agr=((x['_agr'] - 1) / max(1, N - 1)) if x.get('_agr') else None,
                             pz=((r['f3'] - lv) if (r['f3'] and lv) else None)))
            del L[6:]
    return races


# ── 図の式（tenkai_zu.row_of / _mix / _start_p の写し）
VS = {'船橋': dict(smx=0.8, k1=1.0, kin=None), '大井': dict(smx=1.0, k1=1.5, kin=(0.6, 0.7)),
      '川崎': dict(smx=1.0, k1=1.5, kin=None)}     # 川崎は共通の式（2026-12-12）


def prior(nin): return 0.22 + 0.044 * (min(int(nin), 12) - 1)


def wmean(xs, fs=None):
    if not xs: return None
    n = len(xs); ws = [(n - i) * (fs[i] if fs else 1.0) for i in range(n)]
    return sum(x * w for x, w in zip(xs, ws)) / sum(ws)


def kinw(p, vs):
    if not vs['kin']: return 1.0
    q, aa = vs['kin']
    return aa if (p['chaku'] - 1) / max(1, p['N'] - 1) >= q else 1.0


def base_pos(h, choku, vs, c):
    P = h['P']
    r1 = [p for p in P if p['nt'] == h['nt'] and p['r1'] is not None]
    r4 = [p for p in P if p['r4'] is not None]
    if c.get('C_other') is not None and not choku:
        # 地点の違う過去走の最初の角も、重み C_other で混ぜる（地点をそろえる／混ぜるの間）
        r1o = [p for p in P if p['r1'] is not None]
    if choku:
        if not r4 and not r1: return None, 0, None
        v4 = wmean([p['r4'] for p in r4]) if r4 else None
        v1 = wmean([p['r1'] for p in r1]) if r1 else None
        p = v4 if r4 else v1; n = len(r4) or len(r1)
        if r1:
            mx = c.get('B_mx', 0.7)
            if c.get('B_nige_mx') is not None and v1 is not None and v1 <= 0.15:
                mx = c['B_nige_mx']
            p = mx * p + (1 - mx) * v1
        info = (v1, v4)
    else:
        f = lambda rr: [kinw(p, vs) for p in rr] if vs['kin'] else None
        v1 = wmean([p['r1'] for p in r1], f(r1)) if r1 else None
        n1 = len(r1)
        if c.get('C_other') is not None and r1o:
            w = c['C_other']
            if c.get('C_other_keep_daiyo') and not r1:
                pass                     # 同じ地点の走が無い馬は今までどおり4角で代用
            elif c.get('C_other_only_daiyo'):
                if not r1:
                    v1 = wmean([p['r1'] for p in r1o], f(r1o)); n1 = len(r1o)
            else:
                fs = [(1.0 if p['nt'] == h['nt'] else w) * kinw(p, vs) for p in r1o]
                v1 = wmean([p['r1'] for p in r1o], fs); n1 = len(r1o)
        use1 = v1 is not None
        v4 = wmean([p['r4'] for p in r4], f(r4)) if r4 else None
        if not use1 and not r4: return None, 0, None
        p = v1 if use1 else v4; n = n1 or len(r4)
        if use1 and r4 and vs['smx'] < 1:
            p = vs['smx'] * p + (1 - vs['smx']) * v4
        info = (v1, v4)
    if h['dd'] is not None: p += -0.05 * h['dd'] / 400.0
    if not choku:
        wk = 0.06
        if c.get('C_wak_d') and h['_dist'] in c['C_wak_d']:
            wk = c['C_wak_d'][h['_dist']]
        p += wk * (h['waku'] - 4.5) / 7.0
    return p, n, info


def pos(h, R, choku, vs, c):
    h['_dist'] = R['dist']
    p, n, info = base_pos(h, choku, vs, c)
    if p is None: return None, 0
    P = h['P']
    if choku:
        lo, hi = R['dist'] - 200, R['dist'] + 200
        if c.get('B_agr'):            # 同じ距離帯の上がり順位（0が最速）。良い馬を前へ（係数が負）
            xs = [p_['agr'] for p_ in P if p_['agr'] is not None and lo <= p_['dist'] <= hi]
            if xs: p += c['B_agr'] * (st.mean(xs) - 0.5)
        if c.get('B_gain'):           # 過去の gain（最初の角−4角）の平均を、さらに先へ延ばす
            gs = [p_['r1'] - p_['r4'] for p_ in P if p_['r1'] is not None and p_['r4'] is not None and p_['nt'] == h['nt']]
            if gs: p -= c['B_gain'] * wmean(gs)
        if c.get('B_min'):            # 直近3走の4角でいちばん前を少し混ぜる
            xs = [p_['r4'] for p_ in P[:3] if p_['r4'] is not None]
            if xs: p = (1 - c['B_min']) * p + c['B_min'] * min(xs)
        if c.get('B_chaku'):          # 直近の着順の相対（0が勝ち）。好走馬を前へ
            xs = [(p_['chaku'] - 1) / max(1, p_['N'] - 1) for p_ in P[:3]]
            if xs: p += c['B_chaku'] * (wmean(xs) - 0.5)
        if c.get('B_hfront') and R.get('_nf', 0) >= c['B_hfront'][0] and info[0] is not None and info[0] <= 0.15:
            p += c['B_hfront'][1]     # 先頭圏が多い鞍では、逃げ型の4角予想を後ろへ
        if c.get('B_pz'):             # 過去走が速い流れだった走の4角は割り引く（流れの速さ×係数）
            xs = [(p_['r4'], p_['pz']) for p_ in P if p_['r4'] is not None and p_['pz'] is not None]
            if xs: p += c['B_pz'] * wmean([z for _, z in xs])
    else:
        if c.get('C_min'):
            xs = [p_['r1'] for p_ in P[:3] if p_['r1'] is not None and p_['nt'] == h['nt']]
            if xs: p = (1 - c['C_min']) * p + c['C_min'] * min(xs)
        if c.get('C_nige_waku') and info[0] is not None and info[0] <= 0.2:
            p += c['C_nige_waku'] * (h['waku'] - 4.5) / 7.0
    return p, n


def chart(R, choku, vs, c, nin_on):
    ps = {}
    for h in R['H']:
        p, n = pos(h, R, choku, vs, c)
        nin = h['nin'] if nin_on else None
        if p is not None and nin:
            k = c.get('k4', 3.0) if choku else c.get('k1', vs['k1']); w = k / (n + k)
            p = (1 - w) * p + w * prior(nin)
        elif p is None and nin:
            p = prior(nin)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u))


def nfront(R):
    n = 0
    for h in R['H']:
        r1 = [p['r1'] for p in h['P'] if p['nt'] == h['nt'] and p['r1'] is not None]
        r4 = [p['r4'] for p in h['P'] if p['r4'] is not None]
        h['_p1'] = (wmean(r1) if r1 else wmean(r4)) if (r1 or r4) else None
        if r1 or r4:
            n += h['_p1'] <= 0.15
    return n


H1 = lambda R: R['day'] < '20260201'
H2 = lambda R: R['day'] >= '20260201'


def evalc(races, choku, vs, c, nin_on, sel):
    key = 'a4' if choku else 'a1'
    Er = N = hit = nr = hit2 = 0
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o = chart(R, choku, vs, c, nin_on); n = len(o)
        Er += sum(abs(o.index(h['ub']) / (n - 1) - h[key]) for h in act); N += len(act)
        hit += o[0] == lead; hit2 += lead in o[:2]; nr += 1
    return Er / N, 100 * hit / nr, 100 * hit2 / nr, nr


CELLS = [(True, H1, '人気あり前半'), (True, H2, '人気あり後半'), (False, H1, '人気なし前半'), (False, H2, '人気なし後半')]


def run_fig(races, choku, variants, vs):
    base = {lab: evalc(races, choku, vs, {}, nin, sel) for nin, sel, lab in CELLS}
    nm = '直線' if choku else 'スタート'
    print('\n== %s %s の図  基準: %s' % (VEN, nm, '  '.join('%s %.4f/%.1f%%' % (l, *base[l][:2]) for _, _, l in CELLS)))
    passed = []
    for lab, c in variants:
        res = {l: evalc(races, choku, vs, c, nin, sel) for nin, sel, l in CELLS}
        ok = all(res[l][0] < base[l][0] and res[l][1] >= base[l][1] for _, _, l in CELLS)
        okz = all(res[l][0] < base[l][0] for _, _, l in CELLS)
        print('%s %-30s %s' % ('◎' if ok else ('○' if okz else '　'), lab,
              '  '.join('%+.4f/%+.1f' % (res[l][0] - base[l][0], res[l][1] - base[l][1]) for _, _, l in CELLS)))
        if ok: passed.append(lab)
    return len(variants), passed


# ── ペースの帯
def est(R, topn=3, front=None):
    hs = R['H']
    if front is not None:          # 先頭圏（最初の角 ≤ front）の馬の前半速度だけで推定（3頭に満たなければ全馬から足す）
        f = [h for h in hs if h.get('_p1') is not None and h['_p1'] <= front]
        rest = [h for h in hs if h not in f]
        es = sorted((h['e'] for h in f if h['e']), reverse=True)[:topn]
        if len(es) < topn:
            es += sorted((h['e'] for h in rest if h['e']), reverse=True)[:topn - len(es)]
        return 600 / st.mean(es) if es else None
    es = sorted((h['e'] for h in hs if h['e']), reverse=True)[:topn]
    return 600 / st.mean(es) if es else None


def pace_pred(R, v, use_baba=True):
    lv = E.lvl(VEN, R['dist'], R['baba'] if use_baba else None)
    e = est(R, v.get('topn', 3), v.get('front'))
    if e is None or lv is None: return None
    if v.get('old'):
        z = e - lv
        return 'h' if z < -.3 else 's' if z > .3 else 'm'
    K_ = v['Kd'][dband(R['dist'])] if v.get('Kd') else v.get('K', .18)
    z = (e - lv) - K_ * min(R['_nf'], 4)
    if v.get('bias'):
        z -= v['bias'](R)
    return 'h' if z < v.get('H', -.3) else 's' if z > v.get('S', .2) else 'm'


def pace_act(R):
    lva = E.lvl(VEN, R['dist'], R['baba'])
    if R['f3'] is None or lva is None: return None
    return 'h' if R['f3'] < lva - .3 else 's' if R['f3'] > lva + .3 else 'm'


def pace_score(races, v, sel, use_baba=True):
    ok = n = 0
    for R in races:
        if not sel(R): continue
        act = pace_act(R)
        if act is None: continue
        pc = pace_pred(R, v, use_baba)
        if pc is None: continue
        ok += pc == act; n += 1
    return 100 * ok / n if n else 0, n


def dband(d): return 'S' if d <= 1200 else 'L'


def bias_tab(races, sel, key):
    """sel の鞍で（推定−実際）の中央値を key ごとに。全体の中央値も返す"""
    d = collections.defaultdict(list)
    for R in races:
        if not sel(R) or R['f3'] is None: continue
        e = est(R)
        if e is None: continue
        d[key(R)].append(e - R['f3']); d['_all'].append(e - R['f3'])
    return {k: st.median(x) for k, x in d.items() if len(x) >= 15}


def xfit_bias(races, key, rel=True, w=1.0):
    t1, t2 = bias_tab(races, H1, key), bias_tab(races, H2, key)
    def f(R):
        t = t2 if H1(R) else t1        # 反対の半分で出した値を使う
        b = t.get(key(R))
        if b is None: return 0.0
        return w * (b - (t['_all'] if rel else 0.0))
    return f


def run_pace(races):
    print('\n== %s ペースの帯（馬場あり／馬場なし・前半／後半）' % VEN)
    V = [('ルール97（いま）', {}), ('ルール93（旧）', dict(old=True))]
    for K_ in (0, .09, .27, .36):
        V.append(('先頭圏の重み K=%.2f' % K_, dict(K=K_)))
    for tn in (1, 2, 4, 5):
        V.append(('推定に使う頭数 %d' % tn, dict(topn=tn)))
    V.append(('先頭圏(≤0.3)の馬の前半速度で推定', dict(front=.3)))
    V.append(('先頭圏(≤0.2)の馬の前半速度で推定', dict(front=.2)))
    V.append(('K 1200m以下.18／1500m以上.36', dict(Kd={'S': .18, 'L': .36})))
    V.append(('K 1200m以下.36／1500m以上.18', dict(Kd={'S': .36, 'L': .18})))
    V.append(('距離帯のずれ（反対の半分）全体との差', dict(bias=xfit_bias(races, lambda R: dband(R['dist'])))))
    V.append(('距離帯のずれ（反対の半分）そのまま', dict(bias=xfit_bias(races, lambda R: dband(R['dist']), rel=False))))
    V.append(('距離ごとのずれ（反対の半分）全体との差', dict(bias=xfit_bias(races, lambda R: R['dist']))))
    V.append(('距離ごとのずれ ×0.5', dict(bias=xfit_bias(races, lambda R: R['dist'], w=.5))))
    V.append(('距離×馬場のずれ（反対の半分）', dict(bias=xfit_bias(races, lambda R: (R['dist'], R['baba'])))))
    # 閾値：反対の半分で選んだ値を当てる（クロスフィット）
    grid = [(h_, s_) for h_ in (-.6, -.5, -.4, -.3, -.2, -.1, 0) for s_ in (-.1, 0, .1, .2, .3, .4, .5)]
    best = {}
    for nm, sel in (('前', H1), ('後', H2)):
        best[nm] = max(grid, key=lambda g: (pace_score(races, dict(H=g[0], S=g[1]), sel)[0], -abs(g[0] + .3) - abs(g[1] - .2)))
    print('  閾値の最良（前半で選ぶ）H=%.1f S=%.1f ／（後半で選ぶ）H=%.1f S=%.1f' % (*best['前'], *best['後']))
    rows = []
    for lab, v in V:
        r = [pace_score(races, v, sel, ub) for ub in (True, False) for sel in (H1, H2)]
        rows.append((lab, r))
    # クロスフィットの閾値（前半は後半で選んだ値、後半は前半で選んだ値）
    r_ab = pace_score(races, dict(H=best['後'][0], S=best['後'][1]), H1)
    r_ba = pace_score(races, dict(H=best['前'][0], S=best['前'][1]), H2)
    r_ab2 = pace_score(races, dict(H=best['後'][0], S=best['後'][1]), H1, False)
    r_ba2 = pace_score(races, dict(H=best['前'][0], S=best['前'][1]), H2, False)
    rows.append(('閾値（反対の半分で選ぶ）', [r_ab, r_ba, r_ab2, r_ba2]))
    b = rows[0][1]
    for lab, r in rows:
        ok = r[0][0] > b[0][0] and r[1][0] > b[1][0]
        print('%s %-34s あり 前%5.1f%% 後%5.1f%% | なし 前%5.1f%% 後%5.1f%%  (%d/%d鞍)' % (
            '◎' if ok else '　', lab, r[0][0], r[1][0], r[2][0], r[3][0], r[0][1], r[1][1]))
    return len(rows) - 1, [lab for lab, r in rows[1:] if r[0][0] > b[0][0] and r[1][0] > b[1][0]]


if __name__ == '__main__':
    cache = os.path.join(SP, 'ev_seido_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = prep(); pickle.dump(races, open(cache, 'wb'))
    for R in races:
        R['_nf'] = nfront(R)
    vs = VS[VEN]
    print(VEN, len(races), '鞍')
    tot = {}
    if 'A' in ONLY:
        tot['A'] = run_pace(races)
    if 'B' in ONLY:
        VB = []
        for b in (-.10, -.05, .05):
            VB.append(('上がり順位 %+.2f' % b, dict(B_agr=b)))
        for g in (.1, .2, -.1):
            VB.append(('過去の gain を延ばす %+.1f' % g, dict(B_gain=g)))
        for w in (.1, .2):
            VB.append(('直近3走の4角の最前 %.1f 混ぜ' % w, dict(B_min=w)))
        for b in (-.05, -.1):
            VB.append(('直近の着順 %+.2f' % b, dict(B_chaku=b)))
        for m in (.5, .3, .85):
            VB.append(('逃げ型(≤0.15)の4角/最初の角 %.2f' % m, dict(B_nige_mx=m)))
        for mx in (.6, .8):
            VB.append(('全馬 4角/最初の角 %.1f' % mx, dict(B_mx=mx)))
        for nf, d in ((3, .03), (3, .06), (2, .03), (4, .06)):
            VB.append(('先頭圏%d頭以上で逃げ型を後ろへ %.2f' % (nf, d), dict(B_hfront=(nf, d))))
        for z in (.01, .02, .03, .04, .05, .06, .08, -.02):
            VB.append(('過去走の流れの速さ %+.2f' % z, dict(B_pz=z)))
        for k in (2.0, 4.0):
            VB.append(('人気へ寄せる k4=%.1f' % k, dict(k4=k)))
        tot['B'] = run_fig(races, True, VB, vs)
    if 'C' in ONLY:
        VC = []
        for w in (.1, .2, .3, .4, .5, .6, .7, 1.0):
            VC.append(('地点の違う最初の角を重み %.1f で混ぜる' % w, dict(C_other=w)))
        VC.append(('同 0.4・同じ地点が無い馬は4角で代用（採用形）', dict(C_other=.4, C_other_keep_daiyo=True)))
        VC.append(('同じ地点が無い馬だけ他地点の最初の角', dict(C_other=1.0, C_other_only_daiyo=True)))
        for w in (.1, .2):
            VC.append(('直近3走の最初の角の最前 %.1f 混ぜ' % w, dict(C_min=w)))
        for d, w in ((1200, .0), (1200, .12), (1000, .12), (1000, .0)):
            if VEN == '船橋' or d != 1200:
                VC.append(('枠 %dm だけ %.2f' % (d, w), dict(C_wak_d={d: w})))
        for w in (.04, .08, -.04):
            VC.append(('逃げ型(≤0.2)だけ枠を足す %+.2f' % w, dict(C_nige_waku=w)))
        tot['C'] = run_fig(races, False, VC, vs)
    print('\n試した数と通ったもの:', {k: (v[0], v[1]) for k, v in tot.items()})
