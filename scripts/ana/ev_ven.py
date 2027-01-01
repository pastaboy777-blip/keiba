# 場ごとに隊列図の式（tenkai_zu._mix とペースの帯）を3年分で測る（CLAUDE.md ルール107）。
#   python3 scripts/ana/ev_ven.py [--ven 船橋|大井] [--fit]
# ★ 図の式を写している（row_of の地点そろえ・直近重みづけ・距離の増減・枠・人気へ寄せる k/(本数+k)）。
# ★ リークなし ── 過去走はその日より前の走だけ。rows は馬番順に並べ直してから選ぶ（ルール91）。
# ★ 過去走は harvest_ooi3y / harvest_funa3y / harvest（2026年の南関4場）を合わせて引く。
#   川崎・浦和は2026年しか無いので、2025年の鞍は他場の過去走が欠ける（大井・船橋の走は引ける）。
# ★ 2026-12-12 `--ven 川崎` のときだけ harvest_kawa3y（川崎3年分）も足す。大井・船橋の基準の数字を変えないため、
#   ほかの場の評価には足さない（足すと 2023/12〜2025 の川崎の走が過去走に入り、大井・船橋の数字が少し動く）。
# ★ 2027-01-01 `--ven 浦和` のときだけ harvest_ura3y（浦和3年分）と harvest_kawa3y も足す。ルール136・138 の浦和の数字は足す前（2026年だけ）のもの。
import sys, os, glob, re, json, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ooi_keikou as K
import tenkai as T

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
NCOR = {('大井', 1000): 2, ('大井', 1200): 2, ('大井', 1400): 3, ('大井', 1600): 4,
        ('大井', 1650): 4, ('大井', 1700): 4, ('大井', 1800): 4, ('大井', 2000): 4,
        ('大井', 2400): 6, ('大井', 2600): 6,
        ('川崎', 900): 2, ('川崎', 1400): 4, ('川崎', 1500): 4, ('川崎', 1600): 4,
        ('川崎', 2000): 6, ('川崎', 2100): 6,
        ('浦和', 800): 2, ('浦和', 1300): 4, ('浦和', 1400): 4, ('浦和', 1500): 4, ('浦和', 2000): 4,
        ('船橋', 1000): 2, ('船橋', 1200): 3, ('船橋', 1500): 4, ('船橋', 1600): 4,
        ('船橋', 1700): 4, ('船橋', 1800): 4, ('船橋', 2200): 6, ('船橋', 2400): 6}
PF = {'ooi': '大井', 'fun': '船橋', 'funa': '船橋', 'kaw': '川崎', 'kawa': '川崎', 'ura': '浦和'}


def load_all():
    seen, out = set(), []
    srcs = [('harvest_ooi3y', 'ooi'), ('harvest_funa3y', 'funa')] + \
           ([('harvest_kawa3y', 'kawa')] if VEN in ('川崎', '浦和') else []) + \
           ([('harvest_ura3y', 'ura')] if VEN == '浦和' else []) + \
           [('harvest', p) for p in ('ooi', 'fun', 'kaw', 'ura')]
    for d, p in srcs:
        for r in K.load(os.path.join(HERE, d), p):
            if len(r['day']) == 4:
                r['day'] = '2026' + r['day']
            r['ven'] = PF[p]
            key = (r['ven'], r['day'], int(r['R']))
            if key in seen:
                continue
            seen.add(key); out.append(r)
    out.sort(key=lambda r: (r['day'], r['ven'], int(r['R'])))
    return out


B = json.load(open(T.TOKI))


def lvl(ven, dist, baba):
    if baba:
        c = B.get('%s|%d|%s' % (ven, dist, baba))
        if c and c['n'] >= T.MIN_BABA:
            return c['f3']
    c = B.get('%s|%d' % (ven, dist))
    return c['f3'] if c else None


def wm(xs):
    ws = list(range(len(xs), 0, -1)); return sum(x * w for x, w in zip(xs, ws)) / sum(ws)


def prep():
    rs = load_all()
    hist = {}
    races = []
    for r in rs:
        rows = sorted(r['rows'], key=lambda x: x['ub'])
        nt = NCOR.get((r['ven'], r['dist'])) or len(r.get('corner_raw') or {}) or None
        if r['ven'] == VEN and r['day'] >= '20250601':
            H = []
            for x in rows:
                P = hist.get(x['name'], [])[:5]
                c1 = [p['r1'] for p in P if p['nt'] == nt and p['r1'] is not None]
                c4 = [p['r4'] for p in P if p['r4'] is not None]
                c1a = [p['r1'] for p in P if p['r1'] is not None]
                dd = (r['dist'] - P[0]['dist']) if P else None
                lo, hi = T.band(r['dist'])
                es = [(p['dist'] - 600) / (p['t'] - p['ag']) for p in P
                      if lo <= p['dist'] <= hi and p.get('t') and p.get('ag') and p['t'] > p['ag']]
                H.append(dict(ub=x['ub'], waku=x.get('waku') or 4, nin=x.get('nin'), c1=c1, c1a=c1a, c4=c4, dd=dd,
                              a1=x['_r1'], a4=x['_r4'], e=(st.median(es) if es else None), chaku=x['chaku']))
            es = sorted((h['e'] for h in H if h['e']), reverse=True)[:3]
            races.append(dict(day=r['day'], dist=r['dist'], baba=r['baba'], f3=r['f3'], H=H,
                              est=(600 / st.mean(es) if es else None)))
        for x in rows:
            hist.setdefault(x['name'], []).insert(0, dict(
                r1=x['_r1'], r4=x['_r4'], nt=nt, dist=r['dist'], t=x.get('t'), ag=x.get('agari')))
            del hist[x['name']][6:]
    return races


DEF = dict(pa=0.22, pb=0.044, kyo=0.05, wak=0.06, wak12=None, k1=1.5, k4=3.0, mx=0.7,
           nin=True, prior1=None, smx=1.0, maz=False)


def rob(xs, c):
    m = c.get('rob')
    if not m or len(xs) < 2:
        return wm(xs)
    if m[0] == 'med':           # 直近重みと中央値の混ぜ
        return m[1] * wm(xs) + (1 - m[1]) * st.median(xs)
    if m[0] == 'trim':          # 3走以上で、いちばん後ろの走をはずす（他の走の最大より m[1] 以上後ろのときだけ）
        if len(xs) >= 3:
            i = max(range(len(xs)), key=lambda j: xs[j])
            rest = xs[:i] + xs[i + 1:]
            if xs[i] - max(rest) >= m[1]:
                return wm(rest)
        return wm(xs)
    if m[0] == 'last':          # 直近1走が残りの中央値より m[1] 以上後ろなら、直近の重みを半分に
        if len(xs) >= 3 and xs[0] - st.median(xs[1:]) >= m[1]:
            ws = list(range(len(xs), 0, -1)); ws[0] = ws[0] * m[2]
            return sum(x * w for x, w in zip(xs, ws)) / sum(ws)
        return wm(xs)
    return wm(xs)


def pos(h, c, choku):
    c1, c4 = (h['c1a'] if c.get('maz') else h['c1']), h['c4']
    wm = lambda xs: rob(xs, c)
    if choku:
        if not c4 and not c1: return None, 0
        p = wm(c4) if c4 else wm(c1); n = len(c4) or len(c1)
        if c1: p = c['mx'] * p + (1 - c['mx']) * wm(c1)
    else:
        if not c1 and not c4: return None, 0
        p = wm(c1) if c1 else wm(c4); n = len(c1) or len(c4)
        if c1 and c4 and c.get('smx', 1.0) < 1.0:
            p = c['smx'] * p + (1 - c['smx']) * wm(c4)
    if h['dd'] is not None:
        p += -c['kyo'] * h['dd'] / 400.0
    if not choku:
        wk = c['wak12'] if (c.get('wak12') is not None and c['_d'] <= 1200) else c['wak']
        p += wk * (h['waku'] - 4.5) / 7.0
    return p, n


def prior(c, nin, choku):
    if not choku and c.get('prior1'):
        a_, b_ = c['prior1']
    else:
        a_, b_ = c['pa'], c['pb']
    return a_ + b_ * (min(int(nin), 12) - 1)


def chart(R, c, choku):
    c = dict(c, _d=R['dist'])
    ps = {}
    for h in R['H']:
        p, n = pos(h, c, choku)
        nin = h['nin'] if c['nin'] else None
        if p is not None and nin:
            k = c['k4'] if choku else c['k1']
            w = k / (n + k)
            p = (1 - w) * p + w * prior(c, nin, choku)
        elif p is None and nin:
            p = prior(c, nin, choku)
        ps[h['ub']] = p
    known = [p for p in ps.values() if p is not None]
    mid = st.median(known) if known else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u))


def evalc(races, c, sel=None):
    out = {}
    for choku in (True, False):
        key = 'a4' if choku else 'a1'
        E = N = hit = hit2 = nr = 0
        for R in races:
            if sel and not sel(R): continue
            act = [h for h in R['H'] if h[key] is not None]
            if len(act) < 5: continue
            lead = min(act, key=lambda h: h[key])['ub']
            o = chart(R, c, choku); n = len(o)
            E += sum(abs(o.index(h['ub']) / (n - 1) - h[key]) for h in act); N += len(act)
            hit += o[0] == lead; hit2 += lead in o[:2]; nr += 1
        out['choku' if choku else 'start'] = (E / N, 100 * hit / nr, 100 * hit2 / nr, nr)
    return out


def show(lab, d):
    s, t = d['choku'], d['start']
    print('%-34s 直線 ずれ %.4f 先頭 %.1f%% 前2頭 %.1f%% | スタート ずれ %.4f 先頭 %.1f%% 前2頭 %.1f%% (%d鞍)'
          % (lab, s[0], s[1], s[2], t[0], t[1], t[2], s[3]))


H1 = lambda R: R['day'] < '20260201'
H2 = lambda R: R['day'] >= '20260201'


def pace_eval(races, rule, H_, S_, K_, cap=4, use_baba=True, sel=None):
    ok = n = 0
    cnt = collections.Counter()
    for R in races:
        if sel and not sel(R): continue
        if R['est'] is None or R['f3'] is None: continue
        lv = lvl(VEN, R['dist'], R['baba'] if use_baba else None)
        lva = lvl(VEN, R['dist'], R['baba'])     # 実際は馬場ありの水準で測る
        if lv is None or lva is None: continue
        act = 'h' if R['f3'] < lva - .3 else 's' if R['f3'] > lva + .3 else 'm'
        nf = sum(1 for h in R['H'] if (h['c1'] or h['c4']) and
                 (wm(h['c1']) if h['c1'] else wm(h['c4'])) <= 0.15)
        if rule == 'old':
            z = R['est'] - lv
            pc = ('h' if z < -.3 else 's' if z > .3 else 'm') if use_baba else 'm'
        else:
            z = (R['est'] - lv) - K_ * min(nf, cap); pc = 'h' if z < H_ else 's' if z > S_ else 'm'
        ok += pc == act; n += 1; cnt[act] += 1
    return 100 * ok / n if n else 0, n, dict(cnt)


if __name__ == '__main__':
    import pickle
    cache = os.path.join(os.environ.get('EVCACHE', '/tmp'), 'ev_ven_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = prep(); pickle.dump(races, open(cache, 'wb'))
    print(VEN, len(races), '鞍')
    for nin in (True, False):
        print('── 人気', 'あり' if nin else 'なし（前日の出馬表）')
        c = dict(DEF, nin=nin)
        for lab, sel in (('全体', None), ('前半〜2026/01', H1), ('後半2026/02〜', H2)):
            show('いま ' + lab, evalc(races, c, sel))
    for ub in (True, False):
        for lab, sel in (('全体', None), ('前半', H1), ('後半', H2)):
            print('ペース 馬場%s %s  97: %.1f%% (%d) %s  93: %.1f%%' % (
                'あり' if ub else 'なし', lab, *pace_eval(races, 'new', -.3, .2, .18, use_baba=ub, sel=sel),
                pace_eval(races, 'old', 0, 0, 0, use_baba=ub, sel=sel)[0]))
