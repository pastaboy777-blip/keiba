# 道中で上げる馬の「上げる量」を直線の図で強める案を3年分で測る（mochikoshi.md の3・2026-12-23）。
#   EVCACHE=<場所> python3 scripts/ana/ev_ageru.py --ven 大井|船橋|川崎|浦和 [--only K|1|2|3]
# ★ 鞍・過去走は ev_zure.prep（2025/06〜・馬番順・その日より前の5走。リークなし）。基準は**いまの直線の図の式**
#   ＝ ルール87・89・92・114②・116②・121・122・123（船橋・大井・川崎の過去走0本の置き方と船橋の走1本も本番と同じ係数）。
#   浦和は2026年ぶん（562鞍）だけなので、前半/後半の境を 2026/06/01 に動かす。
# ★ 「上げ幅」… 今日と同じ角の数の走で、最初の角 − 4角（プラスが前へ上げた）。直近重みづけ平均。
#   1 … 上げ型（上げ幅の平均 ≥ g・そういう走が2本以上）だけ、最初の角を混ぜる0.3をやめる（4角の平均そのまま）
#   2 … 上げ型だけ、4角の平均を「0.15以上上げた走」だけで出す（最初の角0.3はそのまま）
#   3 … 0.2以上上げて着順が上半分だった走の重みを、4角の平均で2倍にする（全馬）
# ★ 採る線（先に決めた）… 4通りとも 位置のずれ↓、4角先頭候補（過去走のある馬の前2頭）の的中↓なし。となりの値でも同じ向き。
#   1場でも悪ければその場には入れない。ルール114で落ちた「過去の gain を全馬で延ばす（±0.1・0.2）」とは対象が違う。
import sys, os, pickle, json, statistics as st
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_zure as Z
import ev_zure2 as Z2

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
ONLY = a[a.index('--only') + 1] if '--only' in a else 'K123'
SP = os.environ.get('EVCACHE', '/tmp')
KYOKAI = '20260601' if VEN == '浦和' else '20260201'
H1 = lambda R: R['day'] < KYOKAI
H2 = lambda R: R['day'] >= KYOKAI
CELLS = [(True, H1, 'あり前'), (True, H2, 'あり後'), (False, H1, 'なし前'), (False, H2, 'なし後')]
NC = json.load(open(os.path.join(HERE, 'nashi_coef.json')))
NC.update({k: v for k, v in json.load(open(os.path.join(HERE, 'nashi_coef_kawa.json'))).items() if k not in NC})
PZ = {'大井': 0.04}
NCF = None if VEN == '浦和' else dict(zip(NC[VEN + '|直線']['cols'], NC[VEN + '|直線']['b']))


def nashi(h, R, az=True):
    b = NCF
    v = b['const'] + b['w'] * (h['waku'] - 4.5) / 7.0
    if h['jk1'] is not None: v += b['j'] * (h['jk1'] - 0.5) + b['jn']
    if az and all(not x['P'] for x in R['H']): v += b['az']
    return v


def age(h):
    """同じ地点の走の上げ幅（直近重みづけ平均）と本数。"""
    gs = [p['r1'] - p['r4'] for p in h['P'] if p['nt'] == h['nt'] and p['r1'] is not None and p['r4'] is not None]
    return (Z.wmean(gs), len(gs)) if gs else (None, 0)


def upr(p):   # 走ごとの上げ幅（地点は問わない。その走の最初の角 − 4角）
    return (p['r1'] - p['r4']) if (p['r1'] is not None and p['r4'] is not None) else None


def raw(h, R, c, nin_on):
    P = h['P']
    r1 = [p for p in P if p['nt'] == h['nt'] and p['r1'] is not None]
    r4 = [p for p in P if p['r4'] is not None]
    if not r4 and not r1: return None, 0
    g, ng = age(h)
    is_up = g is not None and ng >= 2 and g >= c.get('g', .25)
    r4u, fs = r4, None
    if c.get('an') == 2 and is_up:
        z = [p for p in r4 if (upr(p) or 0) >= .15]
        if z: r4u = z
    if c.get('an') == 3:
        fs = [c['x'] if ((upr(p) or 0) >= .2 and (p['chaku'] - 1) / max(1, p['N'] - 1) <= .5) else 1.0 for p in r4]
    v4 = Z.wmean([p['r4'] for p in r4u], fs) if r4 else None
    v1 = Z.wmean([p['r1'] for p in r1]) if r1 else None
    p = v4 if r4 else v1; n = len(r4) or len(r1)
    if r1:
        m = 1.0 if (c.get('an') == 1 and is_up) else 0.7
        p = m * p + (1 - m) * v1
    if PZ.get(VEN):
        xs = [q['pz'] for q in r4 if q['pz'] is not None]
        if xs: p += PZ[VEN] * Z.wmean(xs)
    if h['dd'] is not None: p += -0.05 * h['dd'] / 400.0
    if VEN == '船橋' and .4 <= p <= .7 and h['jk1'] is not None: p += .3 * (h['jk1'] - .5)
    if VEN == '船橋' and n == 1 and not (nin_on and h['nin']): p = .5 * p + .5 * nashi(h, R, False)
    return p, n


def chart(R, c, nin_on):
    ps = {}
    for h in R['H']:
        p, n = raw(h, R, c, nin_on)
        nin = h['nin'] if nin_on else None
        if nin:
            pr = Z.prior(nin); w = 3.0 / (n + 3.0)
            p = pr if p is None else (1 - w) * p + w * pr
        elif p is None and NCF: p = nashi(h, R)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (mid if p is None else p) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u))


def score(races, c, nin_on, sel):
    """鞍ごとの (ずれの合計, 頭数, 候補2頭に4角先頭がいたか, 1番目が4角先頭か)"""
    out = []
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h['a4'] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h['a4'])['ub']
        o = chart(R, c, nin_on); n = len(o); has = {h['ub'] for h in R['H'] if h['P']}
        out.append((sum(abs(o.index(h['ub']) / (n - 1) - h['a4']) for h in act), len(act),
                    lead in [u for u in o if u in has][:2], o[0] == lead))
    return out


def agg(s): return sum(x[0] for x in s) / sum(x[1] for x in s), 100 * sum(x[2] for x in s) / len(s), 100 * sum(x[3] for x in s) / len(s)


def tval(s0, s1):
    d = [y[0] / y[1] - x[0] / x[1] for x, y in zip(s0, s1)]; sd = st.pstdev(d)
    return st.mean(d) / (sd / len(d) ** .5) if sd else 0.0


def shindan(races):
    print('-- K 上げ幅ごとの 図−実際（直線の図。＋＝図が後ろすぎ）／図の後ろ半分に置いて4角0.2以内だった率')
    for nin_on, sel, l in CELLS:
        G = {}
        for R in races:
            if not sel(R): continue
            act = [h for h in R['H'] if h['a4'] is not None]
            if len(act) < 5: continue
            o = chart(R, {}, nin_on); n = len(o)
            for h in act:
                g, ng = age(h)
                if ng < 2: continue
                k = '〜-.1' if g < -.1 else '±.1' if g < .1 else '.1-.25' if g < .25 else '.25-.4' if g < .4 else '.4〜'
                f = o.index(h['ub']) / (n - 1); G.setdefault(k, []).append((f - h['a4'], f, h['a4'], abs(f - h['a4'])))
        print('  ', l, '  '.join('%s n%d 符号%+.3f 図%.2f 実%.2f ずれ%.3f 率%.0f%%' % (
            k, len(G[k]), st.mean(x[0] for x in G[k]), st.mean(x[1] for x in G[k]), st.mean(x[2] for x in G[k]), st.mean(x[3] for x in G[k]),
            100 * sum(x[2] <= .2 for x in G[k] if x[1] >= .5) / max(1, sum(x[1] >= .5 for x in G[k]))) for k in ('〜-.1', '±.1', '.1-.25', '.25-.4', '.4〜') if k in G))


if __name__ == '__main__':
    races = pickle.load(open(os.path.join(SP, 'races_%s.pkl' % VEN), 'rb')) if os.path.exists(os.path.join(SP, 'races_%s.pkl' % VEN)) else None
    if races is None:
        Z.VEN = VEN; races = Z.prep(); pickle.dump(races, open(os.path.join(SP, 'races_%s.pkl' % VEN), 'wb'))
    base = {l: score(races, {}, nin, sel) for nin, sel, l in CELLS}
    print('== %s 直線の図 %d鞍 基準（ずれ/候補2頭/1番目） ' % (VEN, len(races)) + '  '.join('%s %.4f/%.1f/%.1f(%d鞍)' % ((l,) + agg(base[l]) + (len(base[l]),)) for _, _, l in CELLS))
    if 'K' in ONLY: shindan(races)
    V = []
    if '1' in ONLY: V += [('1 上げ型は最初の角なし g%.2f' % g, dict(an=1, g=g)) for g in (.25, .2, .3)]
    if '2' in ONLY: V += [('2 上げた走だけで4角 g%.2f' % g, dict(an=2, g=g)) for g in (.25, .2, .3)]
    if '3' in ONLY: V += [('3 上げて好走の重み×%.1f' % x, dict(an=3, x=x)) for x in (2.0, 1.5, 3.0)]
    for lab, c in V:
        r = {l: score(races, c, nin, sel) for nin, sel, l in CELLS}
        d = {l: [y - x for x, y in zip(agg(base[l]), agg(r[l]))] for l in r}
        ok = all(v[0] < 0 and v[1] >= 0 for v in d.values())
        print('%s %-26s %s' % ('◎' if ok else '○' if all(v[0] < 0 for v in d.values()) else '×', lab,
              '  '.join('%s %+.4f/%+.1f/%+.1f t%+.1f' % ((l,) + tuple(d[l]) + (tval(base[l], r[l]),)) for l in d)))
