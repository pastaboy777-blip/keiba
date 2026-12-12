# 開催ごとのずれ測定（zure_zu.py・ルール115）で出た「直すべき条件」上位3つを3年分で試す（CLAUDE.md ルール116）。
#   python3 scripts/ana/ev_zure.py [--ven 船橋|大井] [--re] [--only K|1|2|3]
# ★ 入れたもの ── 大井のスタートの図「同じ地点の走が無い馬は他地点の走の最後から同じ番目の角」（案1 'back' 代用の馬だけ）・
#   船橋の直線の図「中団(0.4〜0.7)の馬に騎手の最初の角の平均 ×0.3」（案2 jk）。tenkai_zu.py の VEN_MAP / VEN_JKMID。
# ★ ev_ven.py / ev_kinsei.py / ev_seido.py と同じ鞍・同じ式（2025/06〜・馬番順でリークなし・過去走はその日より前の5走）。
#   基準は「いまの図の式」（ルール87・89・92・107・109・114）。案を1つずつ足して比べる。
# ★ K … 条件の再現（前走の場・同じ地点の過去走の本数・図の値の帯・前走着順ごとのずれ）
#   1 … 前走が他場（とくに浦和）の馬のスタートの図（地点の対応表など）
#   2 … 中団に置いた馬の散らばり
#   3 … 前走で大敗した馬を前へずらす（反対の半分で推定するクロスフィット）
# ★ 採る条件（ルール107・109・114と同じ）── その図で「前半／後半 × 人気あり／なし」の4通りとも、
#   ずれが小さく先頭の的中が下がらない。
import sys, os, pickle, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_ven as E
import ooi_keikou as K
import tenkai as T

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
ONLY = a[a.index('--only') + 1] if '--only' in a else 'K123'
SP = os.environ.get('EVCACHE', '/tmp')


def corners(r, x, N):
    """その走の記録された角ごとの相対位置（若い角から）。"""
    cr = r.get('corner_raw') or {}
    out = []
    for k in sorted(cr, key=lambda z: int(z)):
        p = K.pos_of(K.groups(cr[k]), x['ub'])
        out.append((p - 1) / (N - 1) if p else None)
    return out


_K_LOAD = K.load


def _load_cr(folder, pfx='ooi'):
    """K.load に corner_raw を残した版（K.load は返す鞍に corner_raw を入れないので、ファイルから足す）。"""
    import glob, re, json
    races = _K_LOAD(folder, pfx)
    cr = {}
    for f in sorted(glob.glob(os.path.join(folder, pfx + '*_res.json'))):
        m = re.search(pfx + r'(\d{8}|\d{4})', os.path.basename(f))
        day = m.group(1) if m else ''
        try:
            D = json.load(open(f))
        except Exception:
            continue
        for k, v in D.items():
            cr[(day, k)] = v.get('corner_raw') or {}
    for r in races:
        r['corner_raw'] = cr.get((r['day'], r['R']), {})
    return races


def prep():
    K.load = _load_cr
    try:
        rs = E.load_all()
    finally:
        K.load = _K_LOAD
    hist, races = {}, []
    jk_hist = collections.defaultdict(list)     # 騎手 → 最初の角の相対（前の日まで）
    pend, cur = [], None
    for r in rs:
        if r['day'] != cur:                     # 日が変わったら前の日の騎手の走を足す（同じ日の先の鞍は使わない）
            for j, v in pend:
                jk_hist[j].append(v); del jk_hist[j][:-150]
            pend, cur = [], r['day']
        rows = sorted(r['rows'], key=lambda x: x['ub'])
        N = len(rows)
        nt = E.NCOR.get((r['ven'], r['dist'])) or None      # ev_ven と同じ（corner_raw は数に使わない）
        lv = E.lvl(r['ven'], r['dist'], r['baba'])
        if r['ven'] == VEN and r['day'] >= '20250601':
            H = []
            for x in rows:
                P = hist.get(x['name'], [])[:5]
                jh = jk_hist.get(x.get('jk')) or []
                H.append(dict(ub=x['ub'], waku=x.get('waku') or 4, nin=x.get('nin'), P=P, nt=nt,
                              dd=(r['dist'] - P[0]['dist']) if P else None,
                              jk1=(st.mean(jh) if len(jh) >= 30 else None),
                              a1=x['_r1'], a4=x['_r4'], chaku=x['chaku']))
            races.append(dict(day=r['day'], dist=r['dist'], baba=r['baba'], ven=r['ven'], f3=r['f3'], H=H))
        for x in rows:
            L = hist.setdefault(x['name'], [])
            L.insert(0, dict(r1=x['_r1'], r4=x['_r4'], rk=corners(r, x, N), nt=nt, dist=r['dist'], ven=r['ven'],
                             day=r['day'], baba=r['baba'], chaku=x['chaku'], N=N,
                             pz=((r['f3'] - lv) if (r['f3'] and lv) else None)))
            del L[6:]
            if x.get('jk') and x['_r1'] is not None:
                pend.append((x['jk'], x['_r1']))
    return races


VS = {'船橋': dict(smx=0.8, k1=1.0, kin=None, other=None, pz=None),
      '大井': dict(smx=1.0, k1=1.5, kin=(0.6, 0.7), other=0.4, pz=0.04),
      '川崎': dict(smx=1.0, k1=1.5, kin=None, other=None, pz=None)}     # 川崎は共通の式（2026-12-12）


def prior(nin): return 0.22 + 0.044 * (min(int(nin), 12) - 1)


def wmean(xs, fs=None):
    if not xs: return None
    n = len(xs); ws = [(n - i) * (fs[i] if fs else 1.0) for i in range(n)]
    return sum(x * w for x, w in zip(xs, ws)) / sum(ws)


def kinw(p, vs):
    if not vs['kin']: return 1.0
    q, aa = vs['kin']
    return aa if (p['chaku'] - 1) / max(1, p['N'] - 1) >= q else 1.0


def map_c(p, NT, mode):
    """地点の違う走から、今日の最初の角に当たる位置を出す（案1）。"""
    rk = [v for v in (p.get('rk') or [])]
    if mode == 'back':                      # 最後から数えて同じ番目の角（無ければいちばん若い角）
        if len(rk) >= NT and rk[-NT] is not None: return rk[-NT]
        return p['r1']
    if mode == 'mix4':                      # 最初の角と4角の中間
        if p['r1'] is not None and p['r4'] is not None: return 0.5 * (p['r1'] + p['r4'])
        return p['r1']
    return p['r1']


def start_pos(h, R, vs, c):
    P, NT = h['P'], h['nt']
    same = [p for p in P if p['nt'] == NT and p['r1'] is not None]
    r4 = [p for p in P if p['r4'] is not None]
    allc = [p for p in P if p['r1'] is not None]
    kw = lambda rr: [kinw(p, vs) for p in rr]
    v1 = wmean([p['r1'] for p in same], kw(same)) if same else None
    n1 = len(same)
    # いまの式 ── 大井は地点の違う走も 0.4 で混ぜる（同じ地点が無ければ4角で代用）
    if vs['other'] is not None and same and len(same) < len(allc):
        fs = [(1.0 if p['nt'] == NT else vs['other']) * kinw(p, vs) for p in allc]
        v1 = wmean([p['r1'] for p in allc], fs); n1 = len(allc)
    # 案1 ── 地点の違う走の対応表
    m = c.get('map')
    if m:
        mode, w, scope = m              # scope: 'all' 全馬／'daiyo' 同じ地点が無い馬だけ／'ura' 地点の違う走が浦和のときだけ
        oth = [p for p in P if p['nt'] != NT and (p['r1'] is not None)]
        if scope == 'ura': oth = [p for p in oth if p['ven'] == '浦和']
        if scope == 'other_ven': oth = [p for p in oth if p['ven'] != R['ven']]
        if scope == 'short' and R['dist'] > 1200: oth = []
        if oth and (scope != 'daiyo' or not same):
            rr = [p for p in P if (p['nt'] == NT and p['r1'] is not None) or p in oth]
            xs = [(p['r1'] if p['nt'] == NT else map_c(p, NT, mode)) for p in rr]
            fs = [(1.0 if p['nt'] == NT else (w if same else 1.0)) * kinw(p, vs) for p in rr]
            if vs['other'] is not None and same:
                fs = [(1.0 if p['nt'] == NT else max(w, 0)) * kinw(p, vs) for p in rr]
            ok = [(x, f) for x, f in zip(xs, fs) if x is not None]
            if ok:
                v1 = wmean([x for x, _ in ok], [f for _, f in ok]); n1 = len(ok)
    use1 = v1 is not None
    v4 = wmean([p['r4'] for p in r4], kw(r4)) if r4 else None
    if not use1 and not r4: return None, 0, None
    p = v1 if use1 else v4; n = n1 or len(r4)
    smx = vs['smx']
    if c.get('smx_oth') is not None and P and P[0]['ven'] != R['ven']:
        smx = c['smx_oth']             # 前走が他場の馬だけ、最初の角と4角の比を変える
    if use1 and r4 and smx < 1:
        p = smx * p + (1 - smx) * v4
    return p, n, (v1, v4, same, r4)


def choku_pos(h, R, vs, c):
    P = h['P']
    r1 = [p for p in P if p['nt'] == h['nt'] and p['r1'] is not None]
    r4 = [p for p in P if p['r4'] is not None]
    if not r4 and not r1: return None, 0, None
    v4 = wmean([p['r4'] for p in r4]) if r4 else None
    v1 = wmean([p['r1'] for p in r1]) if r1 else None
    p = v4 if r4 else v1; n = len(r4) or len(r1)
    if r1: p = 0.7 * p + 0.3 * v1
    if vs['pz']:
        xs = [p_['pz'] for p_ in r4 if p_['pz'] is not None]
        if xs: p += vs['pz'] * wmean(xs)
    return p, n, (v1, v4, r1, r4)


def pos(h, R, choku, vs, c):
    p, n, info = (choku_pos if choku else start_pos)(h, R, vs, c)
    if p is None: return None, 0
    P = h['P']
    if h['dd'] is not None: p += -0.05 * h['dd'] / 400.0
    if not choku: p += 0.06 * (h['waku'] - 4.5) / 7.0
    # 案2 ── 中団の馬（p が mid の帯）の手がかり
    f2 = c.get('mid')
    if f2:
        kind, wt, lo, hi = f2
        if lo <= p <= hi:
            key = 'r4' if choku else 'r1'
            same = info[3] if choku else info[2]       # 直線は4角の走、スタートは同じ地点の走
            xs = [q[key] for q in (same or []) if q[key] is not None]
            if kind == 'med' and len(xs) >= 3:
                p = (1 - wt) * p + wt * st.median(xs)
            elif kind == 'last2' and len(xs) >= 2:
                p = (1 - wt) * p + wt * st.mean(xs[:2])
            elif kind == 'band' and xs:
                lo_, hi_ = T.band(R['dist'])
                ys = [q[key] for q in (same or []) if q[key] is not None and lo_ <= q['dist'] <= hi_]
                if len(ys) >= 2: p = (1 - wt) * p + wt * wmean(ys)
            elif kind == 'jk' and h['jk1'] is not None:
                p += wt * (h['jk1'] - 0.5)
            elif kind == 'waku':
                p += wt * (h['waku'] - 4.5) / 7.0
            elif kind == 'min' and xs:
                p = (1 - wt) * p + wt * min(xs[:3])
            elif kind == 'shrink':                 # ばらつきの大きい馬は真ん中へ
                if len(xs) >= 3 and st.pstdev(xs) > 0.25: p = (1 - wt) * p + wt * 0.5
    if c.get('jk_all') and h['jk1'] is not None:      # 案2' 騎手の先行率を全馬に
        p += c['jk_all'] * (h['jk1'] - 0.5)
    # 案3 ── 前走で大敗した馬を前へずらす
    f3 = c.get('lose')
    if f3 and P:
        lb = lose_band(P[0])
        if callable(f3):
            p += f3(R, h, lb, choku)
        else:
            p += f3.get(lb, 0.0)
    return p, n


def lose_band(p0):
    c = p0['chaku']
    return 'c1' if c == 1 else 'c2' if c <= 3 else 'c4' if c <= 5 else 'c6' if c <= 9 else 'c10'


def lose_band_rel(p0):
    q = (p0['chaku'] - 1) / max(1, p0['N'] - 1)
    return 'q0' if q < .2 else 'q2' if q < .4 else 'q4' if q < .6 else 'q6' if q < .8 else 'q8'


def chart(R, choku, vs, c, nin_on, val=False):
    ps = {}
    for h in R['H']:
        p, n = pos(h, R, choku, vs, c)
        nin = h['nin'] if nin_on else None
        if p is not None and nin:
            k = 3.0 if choku else vs['k1']; w = k / (n + k)
            p = (1 - w) * p + w * prior(nin)
        elif p is None and nin:
            p = prior(nin)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    o = sorted(full, key=lambda u: (full[u], u))
    return (o, full) if val else o


H1 = lambda R: R['day'] < '20260201'
H2 = lambda R: R['day'] >= '20260201'
CELLS = [(True, H1, '人気あり前半'), (True, H2, '人気あり後半'), (False, H1, '人気なし前半'), (False, H2, '人気なし後半')]


def evalc(races, choku, vs, c, nin_on, sel, sub=None):
    key = 'a4' if choku else 'a1'
    Er = N = hit = nr = 0; Es = Ns = 0
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o = chart(R, choku, vs, c, nin_on); n = len(o)
        for h in act:
            e = abs(o.index(h['ub']) / (n - 1) - h[key])
            Er += e; N += 1
            if sub and sub(h, R): Es += e; Ns += 1
        hit += o[0] == lead; nr += 1
    return Er / N, 100 * hit / nr, nr, (Es / Ns if Ns else None), Ns


def run(races, choku, variants, vs, sub=None, title=''):
    base = {lab: evalc(races, choku, vs, {}, nin, sel, sub) for nin, sel, lab in CELLS}
    nm = '直線' if choku else 'スタート'
    print('\n== %s %s の図 %s\n   基準: %s' % (VEN, nm, title, '  '.join(
        '%s %.4f/%.1f%%%s' % (l, base[l][0], base[l][1], (' [該当%.3f n%d]' % (base[l][3], base[l][4]) if base[l][3] is not None else ''))
        for _, _, l in CELLS)))
    passed = []
    for lab, c in variants:
        res = {l: evalc(races, choku, vs, c, nin, sel, sub) for nin, sel, l in CELLS}
        ok = all(res[l][0] < base[l][0] and res[l][1] >= base[l][1] for _, _, l in CELLS)
        okz = all(res[l][0] < base[l][0] for _, _, l in CELLS)
        print('%s %-36s %s' % ('◎' if ok else ('○' if okz else '　'), lab,
              '  '.join('%+.4f/%+.1f%s' % (res[l][0] - base[l][0], res[l][1] - base[l][1],
                        ('[%+.3f]' % (res[l][3] - base[l][3]) if res[l][3] is not None and base[l][3] is not None else ''))
                        for _, _, l in CELLS)))
        if ok: passed.append(lab)
    return len(variants), passed


# ── 条件の再現
def kakunin(races, vs):
    print('\n== %s 条件の再現（いまの式・人気なし＝前日の図／人気あり）' % VEN)
    for nin_on in (False, True):
        for choku in (False, True):
            key = 'a4' if choku else 'a1'
            G = collections.defaultdict(list)
            for R in races:
                act = [h for h in R['H'] if h[key] is not None]
                if len(act) < 5: continue
                o, full = chart(R, choku, vs, {}, nin_on, val=True); n = len(o)
                half = '後' if H2(R) else '前'
                for h in act:
                    f = o.index(h['ub']) / (n - 1)
                    e, s = abs(f - h[key]), f - h[key]
                    P = h['P']
                    G['全体'].append((e, s))
                    G['全体' + half].append((e, s))
                    pv = full[h['ub']]
                    if P:
                        pv0 = P[0]['ven']
                        tag = '前走同場' if pv0 == R['ven'] else '前走' + pv0
                        G[tag].append((e, s))
                        if half == '後': G[tag + '(後半)'].append((e, s))
                        sd = 'S' if R['dist'] <= 1200 else 'L'
                        G[tag + '→' + ('〜1200' if sd == 'S' else '1500〜')].append((e, s))
                        nsame = sum(1 for p in P if p['nt'] == h['nt'] and p['r1'] is not None)
                        G['同じ地点 %s' % ('0本' if nsame == 0 else '1-2本' if nsame <= 2 else '3本+')].append((e, s))
                        if pv0 != R['ven'] and sd == 'S':
                            G['前走他場→〜1200 同じ地点%s' % ('0本' if nsame == 0 else 'あり')].append((e, s))
                        G['前走' + {'c1': '1着', 'c2': '2-3着', 'c4': '4-5着', 'c6': '6-9着', 'c10': '10着〜'}[lose_band(P[0])]].append((e, s))
                    else:
                        G['過去走なし'].append((e, s))
                    G['図の値 %s' % ('〜0.15' if pv <= .15 else '〜0.4' if pv <= .4 else '0.4〜0.7' if pv <= .7 else '0.7〜')].append((e, s))
            print('-- 人気%s %s' % ('あり' if nin_on else 'なし', '直線' if choku else 'スタート'))
            for k in sorted(G, key=lambda k: -len(G[k])):
                xs = G[k]
                if len(xs) < 30: continue
                es = [x[0] for x in xs]
                print('   %-28s n=%6d ずれ %.4f ±%.4f 符号つき %+.4f' % (
                    k, len(xs), st.mean(es), st.pstdev(es) / len(es) ** .5, st.mean(x[1] for x in xs)))


# ── 案3 クロスフィット
def xfit(races, vs, choku, nin_on, bandf, w=1.0):
    def tab(sel):
        d = collections.defaultdict(list)
        key = 'a4' if choku else 'a1'
        for R in races:
            if not sel(R): continue
            act = [h for h in R['H'] if h[key] is not None]
            if len(act) < 5: continue
            o = chart(R, choku, vs, {}, nin_on); n = len(o)
            for h in act:
                if not h['P']: continue
                d[bandf(h['P'][0])].append(h[key] - o.index(h['ub']) / (n - 1))   # ＋＝実際が後ろ
                d['_all'].append(h[key] - o.index(h['ub']) / (n - 1))
        return {k: st.mean(v) for k, v in d.items() if len(v) >= 50}
    t1, t2 = tab(H1), tab(H2)

    def f(R, h, lb, ch):
        t = t2 if H1(R) else t1
        b = bandf(h['P'][0])
        if b not in t: return 0.0
        return w * (t[b] - t['_all'])
    return f, t1, t2


if __name__ == '__main__':
    cache = os.path.join(SP, 'ev_zure_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = prep(); pickle.dump(races, open(cache, 'wb'))
    vs = VS[VEN]
    print(VEN, len(races), '鞍')
    tot = {}
    if 'K' in ONLY:
        kakunin(races, vs)
    if '1' in ONLY:
        V = []
        for mode in ('back', 'mix4'):
            for w in (1.0, .7, .4):
                V.append(('対応表 %s w%.1f 全馬' % (mode, w), dict(map=(mode, w, 'all'))))
            V.append(('対応表 %s 代用の馬だけ' % mode, dict(map=(mode, 1.0, 'daiyo'))))
            V.append(('対応表 %s w1.0 浦和の走だけ' % mode, dict(map=(mode, 1.0, 'ura'))))
            V.append(('対応表 %s w1.0 他場の走だけ' % mode, dict(map=(mode, 1.0, 'other_ven'))))
        for w in (.2, .4, .7, 1.0):
            V.append(('対応表 back w%.1f 今日1200m以下だけ' % w, dict(map=('back', w, 'short'))))
        V.append(('対応表 back w0.2 全馬', dict(map=('back', .2, 'all'))))
        V.append(('最初の角(地点違いも) w0.4 全馬', dict(map=('r1', .4, 'all'))))
        V.append(('最初の角(地点違いも) 代用の馬だけ', dict(map=('r1', 1.0, 'daiyo'))))
        for s in (.5, .6, .7, 1.0):
            V.append(('前走他場は 最初の角%.1f/4角' % s, dict(smx_oth=s)))
        oth = lambda h, R: bool(h['P']) and h['P'][0]['ven'] != R['ven'] and R['dist'] <= 1200
        tot['1'] = run(races, False, V, vs, sub=oth, title='（[]は前走他場→1200m以下の馬のずれ）')
    if '2' in ONLY:
        midsub = lambda h, R: True
        for choku in (False, True):
            V = []
            for kind, wts in (('med', (.3, .6)), ('last2', (.2, .4)), ('band', (.3, .6)), ('jk', (.1, .2, .3, .4, .6, .8)),
                              ('waku', (.04, .08)), ('min', (.2,)), ('shrink', (.3,))):
                for wt in wts:
                    V.append(('中団(0.4〜0.7) %s %.2f' % (kind, wt), dict(mid=(kind, wt, .4, .7))))
            for lo, hi in ((.3, .7), (.4, .8), (.3, .8), (.45, .65)):
                V.append(('中団(%.2f〜%.2f) jk 0.20' % (lo, hi), dict(mid=('jk', .2, lo, hi))))
            for wt in (.1, .2, .3):
                V.append(('騎手の最初の角の平均 全馬 %.1f' % wt, dict(jk_all=wt)))
            tot['2' + ('c' if choku else 's')] = run(races, choku, V, vs, title='')
    if '3' in ONLY:
        for choku in (False, True):
            V = []
            for d in (-.02, -.04, -.06):
                V.append(('前走10着〜 一律 %+.2f' % d, dict(lose={'c10': d})))
            V.append(('前走10着〜 -.03／1着 +.03', dict(lose={'c10': -.03, 'c1': .03})))
            for nin_on in (True, False):
                pass
            # クロスフィット（人気あり・なしで別に推定するので、それぞれのセルで別の関数を使う）
            res_v = []
            for bf, nm in ((lose_band, '着順の帯'), (lose_band_rel, '相対着順の帯')):
                for w in (1.0, .5):
                    fs = {nin_on: xfit(races, vs, choku, nin_on, bf, w) for nin_on in (True, False)}
                    if w == 1.0:
                        for nin_on in (True, False):
                            print('  %s %s 人気%s 前半で出した値 %s' % ('直線' if choku else 'スタート', nm, 'あり' if nin_on else 'なし',
                                  {k: round(v - fs[nin_on][1].get('_all', 0), 3) for k, v in sorted(fs[nin_on][1].items()) if k != '_all'}))
                    res_v.append(('クロスフィット %s ×%.1f' % (nm, w), fs))
            n0, p0 = run(races, choku, V, vs)
            # クロスフィットは人気あり／なしで関数が違うので個別に
            base = {lab: evalc(races, choku, vs, {}, nin, sel) for nin, sel, lab in CELLS}
            passed = list(p0)
            for lab, fs in res_v:
                res = {l: evalc(races, choku, vs, dict(lose=fs[nin][0]), nin, sel) for nin, sel, l in CELLS}
                ok = all(res[l][0] < base[l][0] and res[l][1] >= base[l][1] for _, _, l in CELLS)
                print('%s %-36s %s' % ('◎' if ok else '　', lab,
                      '  '.join('%+.4f/%+.1f' % (res[l][0] - base[l][0], res[l][1] - base[l][1]) for _, _, l in CELLS)))
                if ok: passed.append(lab)
            tot['3' + ('c' if choku else 's')] = (n0 + len(res_v), passed)
    print('\n試した数と通ったもの:', tot)
