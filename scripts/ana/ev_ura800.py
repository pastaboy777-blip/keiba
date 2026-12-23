# 2つの案を測る（2026-12-23）。鞍・過去走は ev_zure.prep、直線の基準の式は ev_ageru.py（本番と同じ）。
#   EVCACHE=<場所> python3 scripts/ana/ev_ura800.py --ven 浦和 --what A        # スタートの図：地点の違う走を重み w で混ぜる（VEN_OTHER）
#   EVCACHE=<場所> python3 scripts/ana/ev_ura800.py --ven 大井|船橋|川崎|浦和 --what B   # 直線の図：直近の大敗で後ろに寄りすぎる
# ★ A … 全距離／800mだけ × w 0.3・0.4（本命）・0.5。同じ地点の走が1本も無い馬は4角で代用のまま（VEN_OTHER と同じ）。
# ★ B1 … 大敗（着順の相対 ≥0.6）して最初の角より d 以上下がった走は、4角でなく最初の角の位置を使う（d 0.1 本命・0.05・0.2）
#   B2 … 前で運んで3着内（4角 ≤ f）の走が2本以上ある馬だけ、大敗した走を平均から外す（f 0.2 本命・0.15・0.25）
#   落ちた案（ルール109・116）＝大敗の重みを一律に下げる・直近だけ後ろなら他走の平均・前走10着以下を一律前へ、とは対象が違う。
# ★ 線 … 4通りとも ずれ↓・先頭（A）／4角先頭候補2頭（B）の的中↓なし。となりの値も同じ向き。
import sys, os, pickle, statistics as st
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_ageru as G
import ev_zure as Z
WHAT = sys.argv[sys.argv.index('--what') + 1]
VS = dict(smx=1.0, k1=1.5, kin=None, other=None, pz=None)     # 浦和のスタートの図は共通の式


def lose(p): return (p['chaku'] - 1) / max(1, p['N'] - 1) >= .6


def hB(h, c):
    P = h['P']
    if c.get('d') is not None:
        return dict(h, P4=[dict(p, r4=p['r1']) if (lose(p) and p['r1'] is not None and p['r4'] is not None and p['r4'] - p['r1'] >= c['d']) else p for p in P])
    if c.get('f') is not None:
        if sum(p['r4'] is not None and p['r4'] <= c['f'] and p['chaku'] <= 3 for p in P) >= 2:
            return dict(h, P4=[p for p in P if not lose(p)])
    return h


def rawB(h, R, c, nin_on):       # 4角・最初の角の平均に使う走だけ差し替え。本数 n と流れは元のまま
    q = hB(h, c)
    p0, n0 = _raw(h, R, {}, nin_on)
    if 'P4' not in q or p0 is None: return p0, n0
    if c.get('d') is not None:   # 4角だけ差し替わる
        r4 = [p for p in h['P'] if p['r4'] is not None]
        if not r4: return p0, n0
        a = Z.wmean([p['r4'] for p in r4]); b = Z.wmean([p['r4'] for p in q['P4'] if p['r4'] is not None])
        m = .7 if any(p['nt'] == h['nt'] and p['r1'] is not None for p in h['P']) else 1.0
        return p0 + m * (b - a), n0
    p1, _ = _raw(dict(h, P=q['P4']), R, {}, nin_on)
    return (p0 if p1 is None else p1), n0


_raw = G.raw


def chartA(R, c, nin_on):
    vs = dict(VS, other=(c['w'] if c and (not c.get('only') or R['dist'] == c['only']) else None)); ps = {}
    for h in R['H']:
        p, n = Z.pos(h, R, False, vs, {})
        nin = h['nin'] if nin_on else None
        if nin:
            w = 1.5 / (n + 1.5); p = Z.prior(nin) if p is None else (1 - w) * p + w * Z.prior(nin)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    f = {u: (mid if p is None else p) for u, p in ps.items()}
    return sorted(f, key=lambda u: (f[u], u))


def scoreA(races, c, nin_on, sel):
    out = []
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h['a1'] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h['a1'])['ub']; o = chartA(R, c, nin_on); n = len(o)
        out.append((sum(abs(o.index(h['ub']) / (n - 1) - h['a1']) for h in act), len(act), o[0] == lead, lead in o[:2]))
    return out


if __name__ == '__main__':
    f = os.path.join(G.SP, 'races_%s.pkl' % G.VEN)
    if os.path.exists(f): races = pickle.load(open(f, 'rb'))
    else: Z.VEN = G.VEN; races = Z.prep(); pickle.dump(races, open(f, 'wb'))
    if WHAT == 'A':
        sc = scoreA; V = [('%s w%.1f' % (n, w), dict(w=w, only=o)) for n, o in (('全距離', None), ('800mだけ', 800)) for w in (.4, .3, .5)]
        sets = [('全鞍', races), ('800mの鞍だけ', [R for R in races if R['dist'] == 800])]
    else:
        G.raw = rawB; sc = G.score; sets = [('全鞍', races)]
        V = [('B1 大敗で下がった走は最初の角 d%.2f' % d, dict(d=d)) for d in (.1, .05, .2)] + \
            [('B2 前で好走2本以上なら大敗を外す f%.2f' % x, dict(f=x)) for x in (.2, .15, .25)]
    for nm, rs in sets:
        b = {l: sc(rs, {}, nin, sel) for nin, sel, l in G.CELLS}
        print('== %s %s %s 基準（ずれ/的中/もう一方） ' % (G.VEN, WHAT, nm) + '  '.join('%s %.4f/%.1f/%.1f(%d)' % ((l,) + G.agg(b[l]) + (len(b[l]),)) for l in b))
        for lab, c in V:
            r = {l: sc(rs, c, nin, sel) for nin, sel, l in G.CELLS}
            d = {l: [y - x for x, y in zip(G.agg(b[l]), G.agg(r[l]))] for l in r}
            z = all(v[0] < 0 for v in d.values()); ok = z and all(v[1] >= 0 for v in d.values())
            print('%s %-34s' % ('◎' if ok else '○' if z else '×', lab), '  '.join('%s %+.4f/%+.1f/%+.1f t%+.1f' % ((l,) + tuple(d[l]) + (G.tval(b[l], r[l]),)) for l in d))
