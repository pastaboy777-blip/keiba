# 川崎で1鞍1頭、6番人気以下から穴馬を選ぶ3つの選び方を、その日時点の過去5走（harvest_kako5・1,097鞍）で測る（2027-01-02）。
#   export EVCACHE=<ev_zure_川崎.pkl のある所。無ければ作る>
#   python3 scripts/ana/ev_ana_ten.py --tokucho [<1/2 の card.json>]   # 材料を作って EVCACHE/ev_ana_ten.pkl に置く（最初に1回）
#   python3 scripts/ana/ev_ana_ten.py --hakaru                         # 両方向の評価と採否
#   python3 scripts/ana/ev_ana_ten.py --saigo                          # 採否のあと1回だけ：12/14〜18・1/1・1/2。判定には使わない
# ★ 測る前に決めたこと（動かさない・足さない）──
#   対象 … 結果の人気が6番人気以下の馬。図は人気なしの本番の式（中央の走に −0.13 が入った形＝ev_tomaru.zu）。
#     **人気は結果の人気**。朝に選ぶときの人気とはずれる（朝に選んだ馬があとで人気になると、対象から外れる）。
#   期待 … 人気（12番以下はまとめる）×頭数（〜9／10〜11／12〜）の3着内率（0の升があるので 分子+0.5・分母+1）。全馬から、いつも学習側の半分で作る。
#   P 点数 … 3着内のロジスティック回帰。期待の対数オッズを係数1で固定して足し、材料15個（ZAI）の係数を0へ縮める（L2）。
#       強さは学習側の中だけ（日ごとの5分割の対数損失）で LAM から選ぶ。点数 ＝ 見込み÷期待。鞍でいちばん高い1頭（同点は人気順）。
#   Q 位置だけ … 直線の図の前3分の1にいる6番人気以下のうち、いちばん人気のある1頭。いなければ選ばない。
#   R 比べる相手 … 6番人気の馬。
#   学習と評価 … 前半（〜2026/1/31）で学習→後半で評価、その逆。両方向。
#   上3分の1 … 評価側の半分の中で、P が選んだ馬の点数が高いほうから3分の1の鞍。1通りだけ。R も同じ鞍で比べる。
#   採る線 … 3着内の 実際÷期待 が両方向とも1.15以上、かつ 3着内率が両方向とも R より低くない。全鞍と上3分の1の2つを見る。
#   2〜3頭に広げた数・単勝回収率（頁の確定オッズから）は参考で、線に入れない。
# ★ 材料（欠けたものは学習側の平均に置き、「無い」の印を別に立てる）── 距離の増減は図の位置の式に入っているので入れない。馬体重は当日なので入れない。
#   帯の値×位置 … 図のペースの帯の値 z（馬場未発表の水準・マイナスほど速い）×（直線の図の位置−0.5）
#   終い … tenkai.prof（南関・近い距離）の順位。値の付く馬の中で0〜1。　最高の着順 … 近5走の川崎・±100m、10着より下は10
#   騎手 … 南関4場の、その日より前の全騎乗の（3着内−人気×頭数の期待）の和÷（騎乗数＋100）。期待の表もその日より前だけで作る。
# ★ 結果 ── 採る線を満たしたものは0（全鞍も上3分の1も）。図も道具も足していない。3着内の 実際÷期待 前半／後半（3着内率）
#   全鞍 P 1.37／0.98（19.0／15.5%）・Q 1.14／0.90（18.4／15.4%）・R 0.89／1.11（21.3／23.9%）
#   上3分の1 P 1.82／0.98（22.8／15.0%）・R 1.04／1.32（24.7／28.0%）　別の82鞍 P 0.71・Q 0.96・R 0.91
import sys, os, json, pickle, math
if '--ven' not in sys.argv: sys.argv += ['--ven', '川崎']
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_tomaru as TM, ev_sotomake as SM
Y, V, Z, S = TM.Y, TM.V, TM.Z, TM.Y.S
TZ, T, E = Y.TZ, Y.TZ.T, Y.E
a = sys.argv[1:]
ZAI = ['直線の位置', 'スタートの位置', '帯の値×位置', '終いの順位', '終い無し', '前走の着差', '前走 人気より上の着', '近い条件の最高着', '近い条件無し',
       '前走 外々で負けた', '前走 重・不良', '間隔', '場替わり', '騎手', '過去走無し']
LAM = [30, 100, 300, 1000, 3000, 10000]
CACHE = os.path.join(V.SP, 'ev_ana_ten.pkl')
cell, mae3 = S.cell, V.mae3


def kishu():
    """(日, 騎手) → その日より前だけの上乗せ"""
    c, j, out, L = {}, {}, {}, SM.yomu(); D = {}
    for r in L: D.setdefault(r['day'], []).append(r)
    for d in sorted(D):
        hs = [(h, cell(h['nin'], r['n'])) if h['nin'] else (h, None) for r in D[d] for h in r['rows']]
        for h, _ in hs: q = j.get(h['jk'], (0., 0)); out[d, h['jk']] = q[0] / (q[1] + 100)
        for h, k in hs:                                   # 期待は前の日までの表
            if k and c.get(k, (0, 0))[1] >= 100: q = j.get(h['jk'], (0., 0)); j[h['jk']] = q[0] + (h['chaku'] <= 3) - c[k][0] / c[k][1], q[1] + 1
        for h, k in hs:
            if k: q = c.get(k, (0, 0)); c[k] = q[0] + (h['chaku'] <= 3), q[1] + 1
    return out


def obi(H, dist):
    """図のペースの帯の値 z（本番 tenkai_zu.py と同じ式・馬場未発表）。出せなければ None"""
    e = (T.race(dict(dist=dist, horses=H), '川崎')[1] or {}).get('f3'); s = E.lvl('川崎', dist, None)
    if e is None or s is None: return None
    n = sum(p is not None and p <= TZ.SENTOKEN_TH for p in (TZ.row_of(h, dist, {}, '川崎')['pos_c1'] for h in H))
    return e - s - TZ.PACE_K * min(n, TZ.PACE_CAP) - TZ.PACE_DADJ.get(('川崎', dist), 0.)


def zairyo(day, dist, H, o4, o1, soto, jk):
    """鞍の全馬の材料。H ＝ 出馬表の馬（past つき）、o4・o1 ＝ 直線・スタートの図の並び、soto ＝ {(名前, 日)}、jk ＝ 馬番→騎手の上乗せ"""
    n = len(H); z = obi(H, dist); l = {h['ub']: T.prof(dict(past=h['past']), dist)[1] for h in H}
    lo = sorted((u for u in l if l[u] is not None), key=lambda u: l[u]); X = {}
    for h in H:
        u, P = h['ub'], h['past']; p = P[0] if P else None; x4, x1 = o4.index(u) / (n - 1), o1.index(u) / (n - 1); N = None
        assert all('20' + q['date'].replace('.', '') < day for q in P), (day, h['name'])
        d = '20' + p['date'].replace('.', '') if p else ''; t = [min(q['chaku'], 10) for q in P if q['venue'] == '川崎' and abs(q['dist'] - dist) <= 100]
        X[u] = [x4, x1, z * (x4 - .5) if z is not None else N, sum(l[v] < l[u] for v in lo) / (len(lo) - 1) if u in lo and len(lo) > 1 else N, float(u not in lo or len(lo) < 2),
                N if not p else 0. if p['chaku'] == 1 else min(p['sa'], 5.), (p['nk'] - p['chaku']) / max(1, p['n'] - 1) if p else N, min(t) if t else N, float(not t),
                float(bool(p) and p['venue'] == '川崎' and (h['name'], d) in soto), float(p['baba'][0] in '重不') if p else N,
                math.log(min(max(SM.nichi(d, day), 1), 365)) if p else N, float(p['venue'] != '川崎') if p else N, jk.get(u, 0.), float(not p)]
    return X


def hitotsu(k):
    R = AL[k]; H = [dict(ub=h['ub'], waku=h['waku'], name=h['name'], jk=h['jk'], past=h['P5']) for h in R['H']]
    o4, o1 = TM.zu(R, False), Y.sutato(R, False); J = {h['ub']: KI[R['day'], HJ[R['day'], R['R'], h['ub']]] for h in R['H']}
    X = zairyo(R['day'], R['dist'], H, o4, o1, SO, J); n = len(H)
    return dict(day=R['day'], R=R['R'], dist=R['dist'], n=n, H=[dict(ub=h['ub'], name=h['name'], nin=h['nin'], t3=h['ub'] in R['_t3'], w=h['ub'] in R['_w'], mae=h['ub'] in R['_mae'],
                zu=o4.index(h['ub']), odds=h.get('odds'), X=X[h['ub']]) for h in R['H']])


def tokucho(card):
    global AL, KI, HJ, SO
    from multiprocessing import Pool
    al = Y.yomu()
    if card:                                              # 1/2 は発走前に作った出馬表の過去走
        J = json.load(open(card)); ex = pickle.load(open(os.path.join(V.SP, 'ev_zure_川崎.pkl'), 'rb')); S.tasu(ex); ex = [R for R in ex if R['day'] == '20270102']
        for R in ex: Y.sashikae(R, J[str(R['R'])])
        al += ex
    od = {}
    for d in {R['day'] for R in al}:
        f = os.path.join(HERE, 'harvest_kako5', 'kawa%s.json' % d)
        if os.path.exists(f): od.update({(d, int(r), h['ub']): h['odds'] for r, v in json.load(open(f)).items() for h in v['horses']})
    for R in al:
        for h in R['H']: h['_ooi'] = len(R['H']) >= 11; h['odds'] = od.get((R['day'], R['R'], h['ub']))
    AL = [R for R in V.junbi(al) if R['_ninok']]; KI = kishu(); SO = {(x['name'], x['day']) for x in SM.S.sagasu('20230101', '20991231') if x['k'] == 'A'}
    HJ = {(r['day'], r['R'], h['ub']): h['jk'] for r in SM.yomu() if r['v'] == 'kawa' for h in r['rows']}
    with Pool() as p: D = p.map(hitotsu, range(len(AL)), 20)
    pickle.dump(D, open(CACHE, 'wb')); print('%d鞍・除いた鞍（全頭過去走なし・人気がそろわない など）%d' % (len(D), len(al) - len(D)))


def hyou(D):
    d = {}
    for r in D:
        for h in r['H']: c = d.setdefault(cell(h['nin'], r['n']), [0, 0]); c[0] += h['t3']; c[1] += 1
    return {k: (c[0] + .5) / (c[1] + 1) for k, c in d.items()}       # 0頭の升（10〜11頭の11番人気 0/81）があるので半頭足す


lo = lambda p: math.log(p / (1 - p))


def mat(D, tb):
    """6番人気以下 → 材料, 期待の対数オッズ, 3着内, 日"""
    L = [(r, h) for r in D for h in r['H'] if h['nin'] >= 6]
    return (np.array([[np.nan if v is None else v for v in h['X']] for _, h in L], float), np.array([lo(tb[cell(h['nin'], r['n'])]) for r, h in L]),
            np.array([h['t3'] for _, h in L], float), np.array([r['day'] for r, _ in L]))


def sorou(X, mu=None):
    if mu is None: m = np.nanmean(X, 0); mu = m, np.maximum(np.where(np.isnan(X), m, X).std(0), 1e-9)
    return (np.where(np.isnan(X), mu[0], X) - mu[0]) / mu[1], mu


def newton(X, o, y, lam):
    X = np.c_[np.ones(len(X)), X]; b = np.zeros(X.shape[1]); L = np.full(len(b), float(lam)); L[0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-o - X @ b)); s = np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + np.diag(L), X.T @ (y - p) - L * b); b += s
        if abs(s).max() < 1e-9: break
    return b


def gaku(D):
    """→ 学習したもの（期待の表, 係数, 平均と幅, 強さ）"""
    tb = hyou(D); X, o, y, dy = mat(D, tb); fo = {d: i % 5 for i, d in enumerate(sorted(set(dy)))}; k = np.array([fo[d] for d in dy]); ls = {}
    for l in LAM:
        s = 0.
        for i in range(5): A, mu = sorou(X[k != i]); B, _ = sorou(X[k == i], mu); b = newton(A, o[k != i], y[k != i], l); z = o[k == i] + b[0] + B @ b[1:]; s += np.sum(np.logaddexp(0, z) - y[k == i] * z)
        ls[l] = s
    lam = min(LAM, key=lambda l: ls[l]); A, mu = sorou(X); return dict(tb=tb, b=newton(A, o, y, lam), mu=mu, lam=lam, ls=ls, nashi=float(np.sum(np.logaddexp(0, o) - y * o)))


def ten(r, M):
    """6番人気以下の (点数, 馬, 材料ごとの効き) を高い順に"""
    L = [h for h in r['H'] if h['nin'] >= 6]
    if not L: return []
    X, _ = sorou(np.array([[np.nan if v is None else v for v in h['X']] for h in L], float), M['mu']); out = []
    for h, x in zip(L, X):
        e = M['tb'][cell(h['nin'], r['n'])]; z = lo(e) + M['b'][0] + x @ M['b'][1:]; out.append((1 / (1 + math.exp(-z)) / e, h, x * M['b'][1:]))
    return sorted(out, key=lambda t: (-t[0], t[1]['nin']))


def erabu(r, M, k=1):
    """選び方ごとに k 頭"""
    A = sorted((h for h in r['H'] if h['nin'] >= 6), key=lambda h: h['nin'])
    return dict(P=[t[1] for t in ten(r, M)[:k]], Q=[h for h in A if mae3(h['zu'], r['n'])][:k], R=A[:k])


def kazu(L, m=4000):
    """L ＝ [(馬, 期待)]（1鞍1頭）"""
    if not L: return None
    A = np.array([(h['t3'], e, h['w'], h['mae']) for h, e in L], float); s = A.sum(0); q = A[np.random.default_rng(1).integers(0, len(A), (m, len(A)))].sum(1)
    od = [(h['odds'] or 0) * h['w'] for h, _ in L] if all(h['odds'] for h, _ in L) else None
    return dict(n=len(A), t=s[0], r3=100 * s[0] / len(A), w=s[2], rw=100 * s[2] / len(A), e=s[1], hi=s[0] / s[1], h=np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]), mae=100 * s[3] / len(A), kai=100 * np.mean(od) if od else None)


def dasu(lab, L):
    k = kazu(L)
    if k: print('  %-14s %4d頭 3着内 %3d（%4.1f%%）期待 %5.1f 比 %.2f［%.2f〜%.2f］ 勝ち %2d（%.1f%%） 4角前3分の1 %.0f%% 単勝回収 %s' % (lab, k['n'], k['t'], k['r3'], k['e'], k['hi'], *k['h'], k['w'], k['rw'], k['mae'], '%.0f%%' % k['kai'] if k['kai'] is not None else '—'))
    return k


def hakaru(D):
    old = [r for r in D if r['day'] <= V.OWARI]; H = {'前半': [r for r in old if Z.H1(r)], '後半': [r for r in old if Z.H2(r)]}; M = {k: gaku(v) for k, v in H.items()}
    print('%d鞍（前半%d・後半%d） 6番人気以下 %d頭' % (len(old), len(H['前半']), len(H['後半']), sum(h['nin'] >= 6 for r in old for h in r['H'])))
    for k, v in M.items(): print('%sで学習 強さ %g  5分割の対数損失 材料なし（期待だけ）%.1f → %s' % (k, v['lam'], v['nashi'], ' '.join('%g:%.1f' % x for x in v['ls'].items())))
    print('係数（材料の幅1つぶん・＋＝来る側）前半／後半'); [print('  %-14s %+.3f／%+.3f %s' % (z, p, q, '同じ向き' if p * q > 0 else '')) for z, p, q in zip(ZAI, M['前半']['b'][1:], M['後半']['b'][1:])]
    G = {}; U = {}; KA = {}
    for te, tr in (('前半', '後半'), ('後半', '前半')):
        m = M[tr]; W = []
        for r in H[te]:
            s = ten(r, m)
            if not s: continue
            c = erabu(r, m, 3); e = lambda h: m['tb'][cell(h['nin'], r['n'])]; W.append((s[0][0], r, {k: (v[0], e(v[0])) for k, v in c.items() if v}))
            t3 = {h['ub'] for h in r['H'] if h['t3'] and h['nin'] >= 6}
            for k in 'PQR':
                for i in (1, 2, 3): q = KA.setdefault((k, i), [0, 0, 0, 0]); f = {h['ub'] for h in c[k][:i]} & t3; q[0] += len(f); q[1] += len(t3); q[2] += bool(f); q[3] += bool(t3)
        W.sort(key=lambda x: (-x[0], x[1]['day'], x[1]['R'])); up = W[:round(len(W) / 3)]; print('%s 上3分の1の境の点数 %.3f' % (te, up[-1][0]))
        for g, X in (('全鞍', W), ('上3分の1', up)):
            for k in 'PQR': G[g, k, te] = [x[2][k] for x in X if k in x[2]]
    for g in ('全鞍', '上3分の1'):
        print(g); K = {}
        for k in 'PQR':
            for te in ('前半', '後半'): K[k, te] = dasu('%s %sで評価' % (k, te), G[g, k, te])
            dasu('%s あわせて' % k, G[g, k, '前半'] + G[g, k, '後半'])
        for k in 'PQ': print('  線 %s 比1.15以上 %s・R より3着内率が低くない %s' % (k, *['／'.join('○' if f(te) else '×' for te in ('前半', '後半')) for f in (lambda te: K[k, te]['hi'] >= 1.15, lambda te: K[k, te]['r3'] >= K['R', te]['r3'])]))
        for k in 'PQ': c = [h['nin'] for te in ('前半', '後半') for h, _ in G[g, k, te]]; print('  %s が選んだ馬の人気 %s' % (k, ' '.join('%d人気%d' % (i, c.count(i)) for i in range(6, 15))))
    print('広げたとき 6番人気以下の3着内馬を拾えた割合（馬）／そういう馬がいる鞍で1頭でも拾えた割合')
    for k in 'PQR': print('  %s %s' % (k, '  '.join('%d頭 %.0f%%／%.0f%%' % (i, 100 * q[0] / q[1], 100 * q[2] / q[3]) for i in (1, 2, 3) for q in [KA[k, i]])))


def saigo(D):
    old = [r for r in D if r['day'] <= V.OWARI]; new = [r for r in D if r['day'] > V.OWARI]; m = gaku(old); W = []
    for r in new:
        s = ten(r, m)
        if s: W.append((s[0][0], r, {k: (v[0], m['tb'][cell(v[0]['nin'], r['n'])]) for k, v in erabu(r, m).items() if v}))
    W.sort(key=lambda x: -x[0]); print('別の %d鞍（判定に使わない） 強さ %g' % (len(new), m['lam']))
    for g, X in (('全鞍', W), ('上3分の1', W[:round(len(W) / 3)])): print(g); [dasu(k, [x[2][k] for x in X if k in x[2]]) for k in 'PQR']
    for s, r, c in sorted(W, key=lambda x: (x[1]['day'], x[1]['R'])):
        if r['day'] >= '20270102': h = c['P'][0]; print('   %s %2dR P %2d %s %d人気 点数%.2f %s' % (r['day'], r['R'], h['ub'], h['name'], h['nin'], s, '3着内' if h['t3'] else ''))


if __name__ == '__main__':
    if '--tokucho' in a: tokucho(next((x for x in a if x.endswith('.json')), None))
    D = pickle.load(open(CACHE, 'rb')) if '--hakaru' in a or '--saigo' in a else None
    if '--hakaru' in a: hakaru(D)
    if '--saigo' in a: saigo(D)
