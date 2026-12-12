# ずれ測定（zure_zu.py・ルール115）の上位条件のうち、ルール116・117・121で扱っていない3つを3年分で試す（2026-12-12）。
#   python3 scripts/ana/ev_zure3.py [--ven 船橋|大井] [--only K|1|1b|1c|3]
# ★ 結果（notes/live/zure_funa_202612.md）── 1 は両場で再現（散らばり）、2 は再現しない（試していない）、3 は向きだけ再現。
#   90通り試して通ったのは「船橋の直線・人気なし・1本の走の馬を0本の置き場所へ kn/(1+kn) 寄せる」kn 1.0・1.5 だけ
#   → tenkai_zu.py の VEN_IPPON（kn=1.0）。
# ★ 選んだ条件（船橋 12/7〜12/11 の57鞍・いまの既定の図 2d8e6af で回し直したランキングから。notes/live/zure_funa_202612.md）
#   1 … 過去走1-2本（両方の図。符号つき −0.06＝図が前すぎ）
#   2 … 直線の図の 1000m（65頭 0.242／全体 0.209）
#   3 … 前走1着（符号つき スタート −0.094・直線 −0.137。値の符号つきも全体より −0.05〜−0.06）
# ★ 鞍・過去走・式は ev_zure.py / ev_zure2.py / ev_nashi.py と同じ（2025/06〜・馬番順でリークなし）。
#   基準は**いまの図の式**＝ルール121まで（ルール116の VEN_MAP・VEN_JKMID、ルール121の VEN_NASHI は
#   本番と同じ nashi_coef.json の係数で人気なしの0本の馬を置く）。案を1つずつ足して比べる。
# ★ 採る条件（ルール107・109・114・116と同じ）── その図で「前半／後半 × 人気あり／なし」の4通りとも、
#   全体のずれが小さく先頭の的中が下がらない。となりの値で落ちる孤立した点は入れない。
import sys, os, pickle, json, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_zure as Z
import ev_zure2 as Z2

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
ONLY = a[a.index('--only') + 1] if '--only' in a else 'K'
SP = os.environ.get('EVCACHE', '/tmp')
Z.VEN = VEN; Z2.VEN = VEN
H1, H2, CELLS = Z.H1, Z.H2, Z.CELLS
VEN_NASHI = {('船橋', True), ('大井', False), ('大井', True)}
NC = json.load(open(os.path.join(HERE, 'nashi_coef.json')))


def nashi_v(h, R, choku):
    if (VEN, choku) not in VEN_NASHI: return None
    b = dict(zip(NC['%s|%s' % (VEN, '直線' if choku else 'スタート')]['cols'],
                 NC['%s|%s' % (VEN, '直線' if choku else 'スタート')]['b']))
    v = b['const'] + b['w'] * (h['waku'] - 4.5) / 7.0
    if h['jk1'] is not None: v += b['j'] * (h['jk1'] - 0.5) + b['jn']
    if all(not x['P'] for x in R['H']): v += b['az']
    return v


def chart(R, choku, vs, c, nin_on, val=False):
    cc = dict(Z2.merge(choku, {}), _non=nin_on)
    adj, kf = c.get('adj'), c.get('kf')
    ps = {}
    for h in R['H']:
        p, n = Z2.pos(h, R, choku, vs, cc)
        if p is not None and adj: p = adj(h, R, choku, p, n, nin_on)
        nin = h['nin'] if nin_on else None
        if p is not None and nin:
            k = Z2.kfor(h, R, choku, vs, cc)
            if kf: k = kf(h, R, choku, n, k)
            w = k / (n + k)
            p = (1 - w) * p + w * Z2.prior0(nin)
        elif p is None and nin:
            p = Z2.prior0(nin)
        elif p is None:
            p = nashi_v(h, R, choku)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    o = sorted(full, key=lambda u: (full[u], u))
    return (o, full) if val else o


def evalc(races, choku, vs, c, nin_on, sel, sub=None):
    key = 'a4' if choku else 'a1'
    Er = N = hit = top2 = nr = 0; Es = Ns = 0; Ss = 0
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o = chart(R, choku, vs, c, nin_on); n = len(o)
        for h in act:
            f = o.index(h['ub']) / (n - 1)
            e = abs(f - h[key])
            Er += e; N += 1
            if sub and sub(h, R): Es += e; Ns += 1; Ss += f - h[key]
        hit += o[0] == lead; top2 += lead in o[:2]; nr += 1
    return dict(e=Er / N, hit=100 * hit / nr, top2=100 * top2 / nr,
                es=(Es / Ns if Ns else None), ss=(Ss / Ns if Ns else None), ns=Ns)


def paired_t(races, choku, vs, c, nin_on, sel):
    key = 'a4' if choku else 'a1'
    ds = []
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        o0 = chart(R, choku, vs, {}, nin_on); o1 = chart(R, choku, vs, c, nin_on); n = len(o0)
        ds.append(st.mean(abs(o1.index(h['ub']) / (n - 1) - h[key]) - abs(o0.index(h['ub']) / (n - 1) - h[key]) for h in act))
    sd = st.pstdev(ds)
    return st.mean(ds) / (sd / len(ds) ** .5) if sd else 0.0


def run(races, choku, variants, vs, sub=None, title=''):
    base = {l: evalc(races, choku, vs, {}, nin, sel, sub) for nin, sel, l in CELLS}
    nm = '直線' if choku else 'スタート'
    print('\n== %s %s の図 %s ── 差は 全体のずれ/先頭/前2頭[該当のずれ・符号つき]' % (VEN, nm, title))
    print('   基準: ' + '  '.join('%s %.4f/%.1f/%.1f[%.4f %+.4f n%d]' % (l, b['e'], b['hit'], b['top2'], b['es'] or 0, b['ss'] or 0, b['ns'])
                                  for l, b in ((l, base[l]) for _, _, l in CELLS)))
    out = []
    for lab, c in variants:
        res = {l: evalc(races, choku, vs, c, nin, sel, sub) for nin, sel, l in CELLS}
        ok = all(res[l]['e'] < base[l]['e'] and res[l]['hit'] >= base[l]['hit'] for _, _, l in CELLS)
        okz = all(res[l]['e'] < base[l]['e'] for _, _, l in CELLS)
        mark = '◎' if ok else ('○' if okz else '　')
        print('%s %-34s %s' % (mark, lab, '  '.join('%+.4f/%+.1f/%+.1f[%+.4f %+.4f]' % (
            res[l]['e'] - base[l]['e'], res[l]['hit'] - base[l]['hit'], res[l]['top2'] - base[l]['top2'],
            (res[l]['es'] or 0) - (base[l]['es'] or 0), (res[l]['ss'] or 0) - (base[l]['ss'] or 0)) for _, _, l in CELLS)))
        out.append((lab, mark, c))
    return out


def gap(R, h):
    P = h['P']
    if not P: return None
    from datetime import date
    d0 = date(int(R['day'][:4]), int(R['day'][4:6]), int(R['day'][6:]))
    d1 = date(int(P[0]['day'][:4]), int(P[0]['day'][4:6]), int(P[0]['day'][6:]))
    return (d0 - d1).days


def kakunin(races, vs):
    print('\n== %s 条件の再現（いまの図の式＝ルール121まで）── ずれ ±標準誤差／比／符号つき（順位）／符号つき（値）。＋＝図が後ろすぎ' % VEN)
    for nin_on in (True, False):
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
                    x = (abs(f - h[key]), f - h[key], (f * f + (1 - f) ** 2) / 2, full[h['ub']] - h[key])
                    P = h['P']; k = len(P)
                    gs = ['全体', '全体 %s半' % half, '距離 %d' % R['dist'], '距離 %d %s半' % (R['dist'], half),
                          '過去走 %s' % ('0本' if k == 0 else '1-2本' if k <= 2 else '3-4本' if k <= 4 else '5本'),
                          '枠 %s' % ('1-2' if h['waku'] <= 2 else '3-6' if h['waku'] <= 6 else '7-8')]
                    if 1 <= k <= 2: gs.append('過去走 1-2本 %s半' % half); gs.append('過去走 %d本' % k)
                    if P:
                        cb = P[0]['chaku']
                        gs.append('前走 %s' % ('1着' if cb == 1 else '2-3着' if cb <= 3 else '4-5着' if cb <= 5 else '6-9着' if cb <= 9 else '10着〜'))
                        if cb == 1: gs.append('前走 1着 %s半' % half)
                        pv = full[h['ub']]
                        gs.append('値 %s' % ('〜0.15' if pv <= .15 else '〜0.4' if pv <= .4 else '〜0.7' if pv <= .7 else '0.7〜'))
                    if 1 <= k <= 2 and h['waku']: pass
                    for g in gs: G[g].append(x)
            print('-- 人気%s %s' % ('あり' if nin_on else 'なし', '直線' if choku else 'スタート'))
            for kk in sorted(G):
                xs = G[kk]
                if len(xs) < 30: continue
                es = [x[0] for x in xs]; rr = st.mean(x[2] for x in xs)
                print('   %-20s n=%6d ずれ %.4f ±%.4f 比 %.3f 符号 %+.4f 値符号 %+.4f' % (
                    kk, len(xs), st.mean(es), st.pstdev(es) / len(es) ** .5, st.mean(es) / rr,
                    st.mean(x[1] for x in xs), st.mean(x[3] for x in xs)))


if __name__ == '__main__':
    races = pickle.load(open(os.path.join(SP, 'ev_zure_%s.pkl' % VEN), 'rb'))
    vs = Z.VS[VEN]
    print(VEN, len(races), '鞍')
    if 'K' in ONLY:
        kakunin(races, vs)

    tot = {}
    import ev_nashi as NS
    NS.VEN = VEN
    if '1' in ONLY:          # 過去走1-2本（両方の図）
        sub = lambda h, R: 1 <= len(h['P']) <= 2
        Bx = {ch: NS.xreg(races, ch, ['w', 'j', 'jn', 'az']) for ch in (False, True)}

        def anchor(h, R, ch):
            b = Bx[ch][1 if H1(R) else 0]; ft = NS.feats(h, R)
            return b[0] + sum(bb * ft[c_] for bb, c_ in zip(b[1:], ['w', 'j', 'jn', 'az']))

        def kA(m):            # 人気あり：1-2本の馬だけ人気の目安へ寄せる k を m 倍
            return lambda h, R, ch, n, k: k * m if 1 <= n <= 2 else k

        def aB(kn, to, nmax=2):   # 人気なし：1-2本の馬を、平均＋枠＋騎手（反対の半分の回帰）か0.5へ kn/(n+kn) 寄せる
            def f(h, R, ch, p, n, nin_on):
                if not (1 <= len(h['P']) <= nmax) or (nin_on and h['nin']): return p
                v = anchor(h, R, ch) if to == 'reg' else 0.5
                w = kn / (n + kn); return (1 - w) * p + w * v
            return f

        def aD(wj):           # 1-2本の馬だけ騎手の最初の角の平均を足す
            def f(h, R, ch, p, n, nin_on):
                if 1 <= len(h['P']) <= 2 and h['jk1'] is not None: return p + wj * (h['jk1'] - 0.5)
                return p
            return f
        for choku in (False, True):
            V = []
            if 'c' in ONLY:   # 3回目（船橋の直線で「1本だけ kn=1.0」が通ったので、となりの値）
                for kn in (0.75, 1.5, 2.0):
                    V.append(('B 人気なし 1本だけ→回帰 kn=%.2f' % kn, dict(adj=aB(kn, 'reg', 1))))
                tot[('1c', choku)] = run(races, choku, V, vs, sub=sub, title='（[]は過去走1-2本）')
                continue
            if 'b' in ONLY:   # 2回目（1回目で B が人気なしのずれを下げたが先頭が落ちたので、弱い形だけ）
                V.append(('B 人気なし 1-2本→回帰 kn=0.25', dict(adj=aB(0.25, 'reg'))))
                for kn in (0.5, 1.0):
                    V.append(('B 人気なし 1本だけ→回帰 kn=%.1f' % kn, dict(adj=aB(kn, 'reg', 1))))
                tot[('1b', choku)] = run(races, choku, V, vs, sub=sub, title='（[]は過去走1-2本）')
                continue
            for m in (1.5, 2.0, 3.0):
                V.append(('A 人気あり 1-2本 k×%.1f' % m, dict(kf=kA(m))))
            for kn in (0.5, 1.0, 2.0):
                V.append(('B 人気なし 1-2本→回帰 kn=%.1f' % kn, dict(adj=aB(kn, 'reg'))))
            for kn in (0.5, 1.0):
                V.append(('C 人気なし 1-2本→0.5 kn=%.1f' % kn, dict(adj=aB(kn, 'half'))))
            for wj in (0.2, 0.4):
                V.append(('D 1-2本 騎手 %.1f' % wj, dict(adj=aD(wj))))
            for m, kn in ((2.0, 1.0), (1.5, 0.5)):
                V.append(('A×%.1f＋B kn=%.1f' % (m, kn), dict(kf=kA(m), adj=aB(kn, 'reg'))))
            tot[('1', choku)] = run(races, choku, V, vs, sub=sub, title='（[]は過去走1-2本）')
    if '3' in ONLY:          # 前走1着
        sub = lambda h, R: h['P'] and h['P'][0]['chaku'] == 1

        def a3(d):
            return lambda h, R, ch, p, n, nin_on: p + d if (h['P'] and h['P'][0]['chaku'] == 1) else p

        def k3(m):
            return lambda h, R, ch, n, k: k * m if (h['P'] and h['P'][0]['chaku'] == 1) else k
        for choku in (False, True):
            V = []
            for d in (0.01, 0.02, 0.03, 0.05):
                V.append(('前走1着 +%.2f（後ろへ）' % d, dict(adj=a3(d))))
            for m in (1.5, 2.0):
                V.append(('前走1着 k×%.1f（人気あり）' % m, dict(kf=k3(m))))
            tot[('3', choku)] = run(races, choku, V, vs, sub=sub, title='（[]は前走1着）')
    if tot:
        print('\n試した数と結果:')
        for k, out in tot.items():
            print('  %s %s: %d通り ◎=%s ○=%s' % (k[0], '直線' if k[1] else 'スタート', len(out),
                                             [x[0] for x in out if x[1] == '◎'], [x[0] for x in out if x[1] == '○']))
