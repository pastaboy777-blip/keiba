# 大敗した過去走の重みを下げる（CLAUDE.md ルール109）を3年分で測る。
#   python3 scripts/ana/ev_kinsei.py [--ven 大井|船橋] [--q 0.6] [--a 0.7]
# ★ ev_ven.py と同じ式・同じ鞍（2025/06〜・馬番順でリークなし）。過去走を丸ごと持たせて、走ごとに重みを掛けられるようにしたもの。
#   重み＝直近重み(5,4,3,2,1)×（着順の相対 (着−1)/(頭数−1) が q 以上なら a、それ以外 1）。
# ★ ルール109 で試した54通り（距離・場・馬場・間隔・転入初戦・着差・着順・最前走との混ぜ など）はここには入れていない。
# 過去走を丸ごと持たせた版の prep（ev_ven.prep の写し＋過去走の属性）
import sys, os, pickle, statistics as st, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ev_ven as E
import tenkai as T
SP = os.environ.get('EVCACHE', '/tmp')

def D(s): return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))

def prep(VEN):
    rs = E.load_all()
    hist = {}; races = []
    for r in rs:
        rows = sorted(r['rows'], key=lambda x: x['ub'])
        nt = E.NCOR.get((r['ven'], r['dist'])) or len(r.get('corner_raw') or {}) or None
        tmin = min([x['t'] for x in rows if x.get('t')] or [None]) if any(x.get('t') for x in rows) else None
        if r['ven'] == VEN and r['day'] >= '20250601':
            H = []
            for x in rows:
                P = hist.get(x['name'], [])[:5]
                H.append(dict(ub=x['ub'], waku=x.get('waku') or 4, nin=x.get('nin'), P=P, nt=nt,
                              dd=(r['dist'] - P[0]['dist']) if P else None,
                              a1=x['_r1'], a4=x['_r4'], chaku=x['chaku']))
            races.append(dict(day=r['day'], dist=r['dist'], baba=r['baba'], ven=r['ven'], H=H))
        for x in rows:
            L = hist.setdefault(x['name'], [])
            prev = L[0] if L else None
            gap = (D(r['day']) - D(prev['day'])).days if prev else None
            L.insert(0, dict(r1=x['_r1'], r4=x['_r4'], nt=nt, dist=r['dist'], ven=r['ven'], day=r['day'],
                             baba=r['baba'], gap=gap, first=prev is None, chaku=x['chaku'], N=len(rows),
                             tb=(x['t'] - tmin) if (x.get('t') and tmin) else None))
            del L[6:]
    return races


VS = {'船橋': dict(smx=0.8, k1=1.0), '大井': dict(smx=1.0, k1=1.5),
      '川崎': dict(smx=1.0, k1=1.5)}     # 川崎は共通の式（2026-12-12）
WET = {'重', '不良', '不'}

def prior(nin): return 0.22 + 0.044 * (min(int(nin), 12) - 1)

def wmean(runs, key, f):
    xs = [(p[key], p) for p in runs]
    if not xs: return None
    n = len(xs); ws = [(n - i) * f(p) for i, (_, p) in enumerate(xs)]
    return sum(x * w for (x, _), w in zip(xs, ws)) / sum(ws)

def pos(h, R, choku, f, vs):
    P = h['P']
    r1 = [p for p in P if p['nt'] == h['nt'] and p['r1'] is not None]
    r4 = [p for p in P if p['r4'] is not None]
    g = lambda rr, k: wmean(rr, k, lambda p: f(p, R))
    if choku:
        if not r4 and not r1: return None, 0
        p = g(r4, 'r4') if r4 else g(r1, 'r1'); n = len(r4) or len(r1)
        if r1: p = 0.7 * p + 0.3 * g(r1, 'r1')
    else:
        if not r1 and not r4: return None, 0
        p = g(r1, 'r1') if r1 else g(r4, 'r4'); n = len(r1) or len(r4)
        if r1 and r4 and vs['smx'] < 1: p = vs['smx'] * p + (1 - vs['smx']) * g(r4, 'r4')
    if h['dd'] is not None: p += -0.05 * h['dd'] / 400.0
    if not choku: p += 0.06 * (h['waku'] - 4.5) / 7.0
    return p, n

def chart(R, choku, f, vs, nin_on):
    ps = {}
    for h in R['H']:
        p, n = pos(h, R, choku, f, vs)
        nin = h['nin'] if nin_on else None
        if p is not None and nin:
            k = 3.0 if choku else vs['k1']; w = k / (n + k); p = (1 - w) * p + w * prior(nin)
        elif p is None and nin: p = prior(nin)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u))

def evalc(races, f, vs, nin_on, sel=None, sub=None):
    out = {}
    for choku in (True, False):
        key = 'a4' if choku else 'a1'
        E = N = hit = hit2 = nr = 0
        for R in races:
            if sel and not sel(R): continue
            act = [h for h in R['H'] if h[key] is not None]
            if len(act) < 5: continue
            lead = min(act, key=lambda h: h[key])['ub']
            o = chart(R, choku, f, vs, nin_on); n = len(o)
            for h in act:
                if sub and not sub(h, R): continue
                E += abs(o.index(h['ub']) / (n - 1) - h[key]); N += 1
            hit += o[0] == lead; hit2 += lead in o[:2]; nr += 1
        out['c' if choku else 's'] = (E / max(N, 1), 100 * hit / nr, 100 * hit2 / nr, nr, N)
    return out

H1 = lambda R: R['day'] < '20260201'
H2 = lambda R: R['day'] >= '20260201'


if __name__ == '__main__':
    import pickle
    a = sys.argv[1:]
    VEN = a[a.index('--ven') + 1] if '--ven' in a else '大井'
    q = float(a[a.index('--q') + 1]) if '--q' in a else 0.6
    aa = float(a[a.index('--a') + 1]) if '--a' in a else 0.7
    cache = os.path.join(SP, 'ev_kinsei_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = prep(VEN); pickle.dump(races, open(cache, 'wb'))
    vs = VS[VEN]
    base = lambda p, R: 1.0
    kin = lambda p, R: aa if (p['chaku'] - 1) / max(1, p['N'] - 1) >= q else 1.0
    print(VEN, len(races), '鞍  q=%s a=%s' % (q, aa))
    for nin in (True, False):
        for lab, sel in (('前半〜2026/01', H1), ('後半2026/02〜', H2)):
            b, v = evalc(races, base, vs, nin, sel), evalc(races, kin, vs, nin, sel)
            for ch, nm in (('s', 'スタート'), ('c', '直線')):
                print('人気%s %s %s  ずれ %.4f→%.4f  先頭 %.1f→%.1f%%  前2頭 %.1f→%.1f%%  (%d鞍)' % (
                    'あり' if nin else 'なし', lab, nm, b[ch][0], v[ch][0], b[ch][1], v[ch][1], b[ch][2], v[ch][2], b[ch][3]))
