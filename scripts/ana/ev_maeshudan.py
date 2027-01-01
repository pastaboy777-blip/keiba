# 川崎の直線の図で「4角の前3分の1に来る馬」を当てる3つの案を測る（2027-01-01・測るだけ）。
#   EVCACHE=<dir> python3 scripts/ana/ev_maeshudan.py [--re]                 # 古い期間（2025/06〜2026/11/13）の4通り
#   EVCACHE=<dir> python3 scripts/ana/ev_maeshudan.py --saigo <案> --card <1/1 の card.json>   # 前開催からの72鞍。最後に1回だけ
#   <案> ＝ A0.25 A0.5 B C
# ★ 鞍・過去走・図の式は ev_kawa.py／ev_mae.py と同じ（馬番順・過去走はその日より前の5走）。全頭過去走なしの鞍は図を作らないので除く。
# ★ 測る前に決めたこと ──
#   A … 直線の図の位置に、スタートの図の位置を重み 0.25／0.5 で混ぜる
#   B … L2 付きロジスティック回帰「実際の4角で前3分の1に入る確率」の順。材料は FEAT だけ。強さは学習側の5分割（日ごと）の対数損失で決める
#   C … B の順位と今の順位の平均（同点は馬番順）
#   主 ＝ 図の前3分の1に置いた馬のうち、実際の4角の前3分の1にいた割合。
#   採る線 ＝ 前半/後半×人気あり/なし（反対の半分で学習）で 主がすべて下がらず平均+1.0pt以上・拾えた3着内がどれも下がらない・
#   1番目の先頭率が0.5ptより大きく下がらない・隣の値（Aは隣の重み、Bは強さ10倍と10分の1）でも主の平均が上がる。そのあと72鞍で主と3着内が下がらない。
# ★ 結果 ── 採る線を満たしたものは0。図の式は変えていない。古い期間1,097鞍の主の平均は 今64.4% → A0.25 64.2／A0.5 63.7／B 65.0／C 64.8%
#   （人気順なら62.2%）。B は4通りとも上がるが +0.56pt（95%の幅 +0.0〜+1.1）で線の +1.0 に届かない。強さ10倍 +0.39・10分の1 +0.59。
#   72鞍（図を作る70鞍）は B で主 177→181/272・3着内 112→114/210・勝ち馬 42→43/70（差は誤差の中。採否には使っていない）。
import sys, os, json, math, pickle, statistics as st
if '--ven' not in sys.argv: sys.argv += ['--ven', '川崎']
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_mae as M, ev_nashi as NS
Z = M.Z; NS.VEN = '川崎'
a = sys.argv[1:]
SP = os.environ.get('EVCACHE', '/tmp')
OWARI = '20261113'
LAM = [.1, .3, 1, 3, 10, 30, 100, 300, 1000, 3000]
COLS = ['w', 'j', 'jn', 'az']
FEAT = ['直線', 'スタート', '直線の順位', 'スタートの順位', '直近3走4角', '前走4角', '前3分の1率', '4角なし', '枠', '距離増減', '騎手', '騎手なし', '人気']
mae3 = lambda i, n: i < n / 3


def feats(h, full4, full1, o4, o1, nin_on):
    """1頭ぶんの材料。取れないものは None（学習側の平均に置く）"""
    n = len(o4); q = [p for p in h['P'] if p['r4'] is not None]; x = [p['r4'] for p in q]
    return [full4[h['ub']], full1[h['ub']], o4.index(h['ub']) / (n - 1), o1.index(h['ub']) / (n - 1),
            Z.wmean(x[:3]) if x else None, h['P'][0]['r4'] if h['P'] else None,
            st.mean(mae3(round(p['r4'] * (p['N'] - 1)), p['N']) for p in q) if q else None, float(not x),
            (h['waku'] - 4.5) / 7, h['dd'] / 400 if h['dd'] is not None else None,
            h['jk1'], float(h['jk1'] is None)] + ([(h['nin'] - 1) / (n - 1)] if nin_on else [])


def junbi(races):
    out = []
    for R in races:
        H = R['H']; n = len(H); act = [h for h in H if h['a4'] is not None]
        R['_t3'] = {h['ub'] for h in H if h['chaku'] and h['chaku'] <= 3}
        if n < 5 or len(act) < 5 or not R['_t3'] or not any(h['P'] for h in H): continue
        R['_w'] = {h['ub'] for h in H if h['chaku'] == 1}
        R['_act'] = {h['ub']: h['a4'] for h in act}
        R['_mae'] = {h['ub'] for h in act if mae3(round(h['a4'] * (n - 1)), n)}
        R['_lead'] = min(act, key=lambda h: (h['a4'], h['ub']))['ub']
        R['_ninok'] = all(h['nin'] for h in H)
        out.append(R)
    return out


def zairyo(races, nin, coef):
    """鞍ごとに今の並びと材料。coef ＝ 過去走なしの置き場所の係数（学習側で出したもの。None なら本番の値）"""
    if coef is not None: M.NC['川崎|直線'] = dict(cols=['const'] + COLS, b=list(coef))
    D = []
    for R in races:
        on = nin and R['_ninok']; o4, f4 = M.chart(R, True, 0, nin); o1, f1 = M.chart(R, False, 0, nin)
        D.append(dict(R=R, on=on, o=o4, f4=f4, f1=f1, ub=[h['ub'] for h in R['H']],
                      X=[feats(h, f4, f1, o4, o1, on) for h in R['H']]))
    return D


def mat(D, mu=None):
    X = np.array([[np.nan if v is None else v for v in x] for d in D for x in d['X']], float)
    if mu is None:
        m = np.nanmean(X, 0); Y = np.where(np.isnan(X), m, X); mu = (m, np.maximum(Y.std(0), 1e-9))
    return (np.where(np.isnan(X), mu[0], X) - mu[0]) / mu[1], mu


def newton(X, y, lam):
    X = np.c_[np.ones(len(X)), X]; b = np.zeros(X.shape[1]); L = np.full(X.shape[1], float(lam)); L[0] = 0
    for _ in range(40):
        p = 1 / (1 + np.exp(-X @ b)); s = np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + np.diag(L), X.T @ (y - p) - L * b); b += s
        if abs(s).max() < 1e-9: break
    return b


def gaku(D, lam=None):
    """学習。lam が None なら日ごとの5分割の対数損失で選ぶ。→ (係数, (平均, 幅), 強さ)"""
    mk = lambda D: (np.array([u in d['R']['_mae'] for d in D for u in d['ub']], float), np.array([u in d['R']['_act'] for d in D for u in d['ub']]))
    if lam is None:
        days = sorted({d['R']['day'] for d in D}); fo = {x: i % 5 for i, x in enumerate(days)}; ls = dict.fromkeys(LAM, 0.0)
        for k in range(5):
            tr = [d for d in D if fo[d['R']['day']] != k]; te = [d for d in D if fo[d['R']['day']] == k]
            X, mu = mat(tr); y, ok = mk(tr); U, _ = mat(te, mu); v, oj = mk(te)
            for l in LAM:
                b = newton(X[ok], y[ok], l); z = np.c_[np.ones(len(U)), U][oj] @ b; ls[l] += np.sum(np.logaddexp(0, z) - v[oj] * z)
        lam = min(LAM, key=lambda l: ls[l])
    X, mu = mat(D); y, ok = mk(D); return newton(X[ok], y[ok], lam), mu, lam


def jun(d, md):
    """B の並び。md ＝ {人気あり?: 学習したもの}"""
    b, mu, _ = md[d['on']]; X, _ = mat([d], mu); z = np.c_[np.ones(len(X)), X] @ b
    return [u for _, u in sorted((-round(v, 9), u) for v, u in zip(z, d['ub']))]


def narabi(d, an, md):
    if an == '今': return d['o']
    if an == '人気': return [h['ub'] for h in sorted(d['R']['H'], key=lambda h: (h['nin'] or 99, h['ub']))]
    if an[0] == 'A': w = float(an[1:]); return sorted(d['ub'], key=lambda u: (round((1 - w) * d['f4'][u] + w * d['f1'][u], 9), u))
    o = jun(d, md)
    return o if an[0] == 'B' else sorted(d['ub'], key=lambda u: (o.index(u) + d['o'].index(u), u))


def suu(d, o):
    """→ 主の分子・分母、3着内の分子・分母、勝ち馬、1番目が先頭、ずれの和・頭数"""
    R = d['R']; n = len(o); f = {u for i, u in enumerate(o) if mae3(i, n)}
    return [len(f & R['_mae']), len(f & set(R['_act'])), len(f & R['_t3']), len(R['_t3']), bool(f & R['_w']), 1, o[0] == R['_lead'], 1,
            sum(abs(o.index(u) / (n - 1) - v) for u, v in R['_act'].items()), len(R['_act'])]


def ritsu(S): s = np.sum(S, 0); return s[..., ::2] / s[..., 1::2] * np.array([100, 100, 100, 100, 1])


def haba(S0, S1, n=4000, seed=1):
    """主の差・3着内の差の95%の幅（鞍ごとの引き直し）"""
    r = np.random.default_rng(seed); A, B = np.array(S0, float), np.array(S1, float); D = []
    for i in range(0, n, 500):
        ix = r.integers(0, len(A), (500, len(A))); D.append(ritsu(B[ix].swapaxes(0, 1)) - ritsu(A[ix].swapaxes(0, 1)))
    return np.concatenate(D)


fh = lambda D, c: '%+.1f〜%+.1f' % tuple(np.percentile(D[:, c], [2.5, 97.5]))
if __name__ == '__main__':
    f = os.path.join(SP, 'ev_zure_川崎.pkl')
    if os.path.exists(f) and '--re' not in a: allr = pickle.load(open(f, 'rb'))
    else: allr = Z.prep(); pickle.dump(allr, open(f, 'wb'))
    for R in allr: R['_no'] = sum(Q['day'] == R['day'] for Q in allr[:next(i for i, Q in enumerate(allr) if Q is R)]) + 1 if R['day'] == '20270101' else None
    allr = junbi(allr); old = [R for R in allr if R['day'] <= OWARI]
    if '--saigo' not in a:
        co = NS.xreg([R for R in old], True, COLS); print('川崎 %d鞍（前半%d・後半%d） 人気のそろわない鞍 %d' % (len(old), sum(map(Z.H1, old)), sum(map(Z.H2, old)), sum(not R['_ninok'] for R in old)))
        AN = ['今', '人気', 'A0.25', 'A0.5', 'B', 'C', 'B×10', 'B÷10', 'C×10', 'C÷10']; T = {}
        for k, (te_, tr_) in enumerate(((Z.H1, Z.H2), (Z.H2, Z.H1))):
            c = co[1 - k]; tr = [R for R in old if tr_(R)]; te = [R for R in old if te_(R)]
            base = {on: zairyo(tr, on, c) for on in (True, False)}
            base[True] = [d for d in base[True] if d['on']]; md = {}
            md[''] = {on: gaku(base[on]) for on in base}
            for s, m in (('×10', 10), ('÷10', .1)): md[s] = {on: gaku(base[on], md[''][on][2] * m) for on in base}
            for nin in (True, False):
                lab = '人気%s%s' % ('あり' if nin else 'なし', '前半' if k == 0 else '後半'); D = zairyo(te, nin, c)
                print('%s 正則化の強さ %g  係数 %s' % (lab, md[''][nin][2], ' '.join('%s%+.2f' % (n_, v) for n_, v in zip(FEAT, md[''][nin][0][1:]))))
                for an in AN: T[an, lab] = [suu(d, narabi(d, an, md[an[1:] if an[0] in 'BC' else ''])) for d in D]
        L = ['人気あり前半', '人気あり後半', '人気なし前半', '人気なし後半']
        print('\n案（主／3着内／勝ち馬／1番目が先頭／ずれ）'); r = {k: ritsu(v) for k, v in T.items()}
        for an in AN:
            print('%-6s %s  平均 %s' % (an, '  '.join('%s %.1f/%.1f/%.1f/%.1f/%.4f' % (l, *r[an, l]) for l in L), '/'.join('%.2f' % st.mean(r[an, l][c] for l in L) for c in range(4))))
        print('\n今との差（主［95%の幅］／3着内［95%の幅］／1番目）')
        for an in AN[2:]:
            d = {l: r[an, l] - r['今', l] for l in L}; HB = [haba(T['今', l], T[an, l], seed=1 + i % 2) for i, l in enumerate(L)]   # 同じ半分は同じ引き直し
            # 前半・後半それぞれで人気あり/なしは同じ鞍なので、同じ種で引いて平均する
            av = [st.mean(d[l][c] for l in L) for c in range(4)]; ln = [all(d[l][0] >= 0 for l in L), av[0] >= 1, all(d[l][1] >= 0 for l in L), all(d[l][3] >= -.5 for l in L)]
            print('%-6s %s\n       平均 主%+.2f［%s］ 3着内%+.2f［%s］ 1番目%+.2f  線 %s' % (an, '  '.join('%s %+.1f［%s］/%+.1f［%s］/%+.1f' % (l, d[l][0], fh(h, 0), d[l][1], fh(h, 1), d[l][3]) for l, h in zip(L, HB)),
                  av[0], fh(sum(HB) / 4, 0), av[1], fh(sum(HB) / 4, 1), av[3], ''.join('○' if x else '×' for x in ln)))
    else:                                # 前開催からの72鞍（うち全頭過去走なしを除く）。人気なし・式は古い期間ぜんぶで作る
        an = a[a.index('--saigo') + 1]; OUT = a[a.index('--card') + 1] if '--card' in a else None      # 1/1 の発走前の出馬表（図と同じ材料）
        md = {False: gaku(zairyo(old, False, None))}; new = [R for R in allr if R['day'] > OWARI]; D = zairyo(new, False, None)
        if OUT:
            import tenkai_zu as TZ
            K = TZ.KAWA3Y; TZ.VEN_OTHER['川崎'] = K['other']; TZ.VEN_MAP['川崎'] = True; TZ.VEN_JKMID1['川崎'] = K['jkmid1']; TZ.VEN_NASHI.add(('川崎', True)); TZ.POS_NAMA = True
            C = json.load(open(OUT))
            for d in D:
                if d['R']['day'] != '20270101': continue
                v = C[str(d['R']['_no'])]; assert v['dist'] == d['R']['dist'] and set(d['f4']) <= {h['ub'] for h in v['horses']}
                pos = {}
                for ch in (True, False):
                    TZ.CHOKU = ch; pos[ch] = {r['ub']: r['pos'] for r in TZ.arrange([TZ.row_of(h, v['dist'], {}, '川崎') for h in v['horses']])}
                H = []
                for h in v['horses']:
                    if h['ub'] not in d['f4']: continue
                    P = [dict(r4=TZ.rel(p, 'c4'), N=p['n']) for p in h['past'][:5]]
                    H.append(dict(ub=h['ub'], waku=h['waku'], P=P, jk1=TZ._jk_senko(h['jk']), dd=(v['dist'] - h['past'][0]['dist']) if h['past'] and h['past'][0].get('dist') else None))
                f4, f1 = [{h['ub']: pos[c][h['ub']] for h in H} for c in (True, False)]
                o4, o1 = [sorted(x, key=lambda u: (x[u], u)) for x in (f4, f1)]
                d.update(o=o4, f4=f4, f1=f1, ub=[h['ub'] for h in H], X=[feats(h, f4, f1, o4, o1, False) for h in H])
        T = {x: [suu(d, narabi(d, x, md)) for d in D] for x in ('今', '人気', an)}
        print('%d鞍 強さ %g' % (len(D), md[False][2]))
        for x, S in T.items():
            s = np.sum(S, 0); print('%-5s 主 %.1f（%d/%d） 3着内 %d/%d 勝ち馬 %d/%d 1番目が先頭 %d ずれ %.4f' % (x, 100 * s[0] / s[1], *s[:6], s[6], s[8] / s[9]))
        h = haba(T['今'], T[an]); print('差の95%%の幅 主 %s  3着内 %s' % (fh(h, 0), fh(h, 1)))
        for dd in sorted({d['R']['day'] for d in D}):
            print(' ', dd, '  '.join('%s %d/%d・%d・%d' % (x, *[sum(s[i] for s, d in zip(S, D) if d['R']['day'] == dd) for i in (0, 1, 2, 4)]) for x, S in T.items()))
