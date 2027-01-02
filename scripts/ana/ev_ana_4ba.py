# 川崎で1鞍1頭、6番人気以下から穴馬を選ぶ点数を、南関4場の3年分ぜんぶで学習して測る（2027-01-02・ev_ana_ten.py の作り直し）。
#   export ANA4=<中間の置き場所>  ANATEN=<ev_ana_ten.pkl（図の前3分の1と確定オッズ。川崎だけ）>  HARVEST=<harvest_*3y のある所>
#   python3 scripts/ana/ev_ana_4ba.py --tokucho     # 材料を作って ANA4/ana4.pkl に置く
#   python3 scripts/ana/ev_ana_4ba.py --hakaru      # 評価と採否
#   python3 scripts/ana/ev_ana_4ba.py --saigo       # 採否のあと1回だけ：川崎 2026/12/14〜2027/1/2。判定には使わない
#   python3 scripts/ana/ev_ana_4ba.py --ato         # 採否のあと：材料の向きと、比が高い条件を探す（あとから見つけたもの）
# ★ 測る前に決めたこと（動かさない・足さない）──
#   過去走 … 4場の結果を馬名でつなぐ。その日より前だけ、近いほうから5走まで。前の走と540日より離れたらそこで切る（同名異馬のよけ。父母も年齢も手元に無い）。
#     他地区の走は無い。「前走」は南関での前走のこと。
#   助走 … 2024/11/30 まで。係数の学習にも評価にも使わない。期待の表（人気×頭数の3着内率）だけは過去走が要らないので、助走も入れて作る。
#   期間 … 前 ＝ 2024/12〜2025/5 で学習 → 2025/6〜2026/2 を評価。後 ＝ 2024/12〜2026/2 で学習 → 2026/3〜2026/11 を評価。川崎のこの期間は ev_ana_ten.py でも見ている。
#   対象 … 結果の人気が6番以下。人気が1頭でも決まらない鞍は、学習にも評価にも使わない（ev_sotomake.jinki）。
#   期待 … 場ごとの 人気（12番以下はまとめる）×頭数（〜9／10〜11／12〜）の3着内率。4場まとめた率を50頭ぶん混ぜる。いつも学習側の最後の日までで作る。
#   型 … 正則化つきロジスティック回帰だけ（sklearn が無いので木は測らない）。全馬で学習、期待の対数オッズを係数1で足す。点数 ＝ 見込み÷期待。同点は人気順。
#     強さは学習側の日を時間順に見て、はじめの1/2・2/3・5/6で学習→次の1/6を当てる3回の、全馬の対数損失の和がいちばん小さいもの。
#   比べる相手 … R＝6番人気（いなければ6番以下でいちばん上）。Q＝直線の図の前3分の1にいる6番人気以下で、いちばん人気のある1頭（川崎だけ）。
#   採る線 … 川崎の前・後とも3着内の 実際÷期待 1.15以上、2つ合わせた95%の幅（鞍の引き直し）の下が1.00より上、両期間とも R の比より高い。
#   大井・船橋・浦和と、単勝回収率（川崎だけ・頁の確定オッズ）は参考。
# ★ 結果 ── 線を満たしたので採った（ルール147・ana_suisen.py）。3着内の 実際÷期待 前／後／計［95%の幅］
#   川崎 点数 1.35／1.18／1.26［1.10〜1.43］（3着内率 18.2／14.9%）・6番人気 1.06／1.17（21.1／23.7%）・図の前 1.12／1.03。参考 大井 1.03・船橋 1.23・浦和 1.09（計）
#   後の期間で6番人気を上回ったのは 1.18 対 1.17 で、1頭ぶんより小さい。単勝回収は 64%（6番人気 84%）。期待を確定オッズから作ると 1.27／1.13。別の79鞍 1.30［0.68〜2.02］
import sys, os, re, json, glob, math, pickle
from datetime import date
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sotomake as S, ev_sotomake as SM
a = sys.argv[1:]
SP = os.environ.get('ANA4', '.'); CACHE = os.path.join(SP, 'ana4.pkl')
JOSO, KUGIRI, OWARI = '20241201', ('20250601', '20260301'), '20261201'
KIKAN = {'前': (KUGIRI[0], KUGIRI[0], KUGIRI[1]), '後': (KUGIRI[1], KUGIRI[1], OWARI)}       # 学習はこの日より前, 評価の始まり, 終わり（含まない）
ZAI = ['4角の位置', '4角の位置の順', '最初の角', '前へ行く馬の数', '先行争い', '上がりの偏差', '上がりの順', '着差', '着差の順', '着差の最高', '人気より上の着', '前走 人気より上の着',
       '近い条件の着', '前走 外々で負けた', '前走 重・不良', '間隔', '距離の増減', '場替わり', '騎手', '厩舎', '乗り替わり', '枠番', '前走の人気', '南関の走の数']
LAM = [10, 30, 100, 300, 1000, 3000, 10000, 30000, 100000]
cell = SM.cell; VEN = SM.VEN
nichi = SM.nichi


def yomu():
    """鞍の一覧（日の順）。距離つき"""
    h = os.environ.get('HARVEST', HERE); L = []
    for v in VEN:
        for p in glob.glob(h + '/harvest_%s3y/*_res.json' % v):
            d = re.search(r'(\d{8})', os.path.basename(p)).group(1)
            for R, x in json.load(open(p)).items():
                if x['rows']: L.append(dict(v=v, day=d, R=int(R), dist=x['dist'], baba=x['baba'], cr=x.get('corner_raw') or {}, n=len(x['rows']), rows=[dict(r, nin=k) for r, k in zip(x['rows'], SM.jinki(x['rows']))]))
    return sorted(L, key=lambda r: (r['day'], r['v'], r['R']))


def hashiri(r):
    """1鞍 → 馬名ごとの、その走の材料"""
    n = r['n']; C = {c: S.kaku(s) for c, s in r['cr'].items() if s}; ks = sorted(C); m = max(1, n - 1); out = {}
    ag = [h['agari'] for h in r['rows'] if h['agari']]; mu, sd = (np.mean(ag), max(np.std(ag), .3)) if len(ag) > 2 else (None, None)
    t0 = min((h['t'] for h in r['rows'] if h['t']), default=None); c2, c3, c4 = (C.get(k, {}) for k in '234')
    for h in r['rows']:
        u = h['ub']; f = C[ks[0]].get(u) if ks else None; soto = 0.
        if h['chaku'] >= 4 and u in c3 and u in c4 and h['chaku'] >= c4[u][0] and c3[u][1]: soto = float(u in c2 and (c2[u][1] or c2[u][0] - c3[u][0] >= 2))      # sotomake の A（通過順だけで）
        out[h['name']] = dict(day=r['day'], v=r['v'], dist=r['dist'], baba=r['baba'], chaku=h['chaku'], rc=(h['chaku'] - 1) / m, c4=min(1., (c4[u][0] - 1) / m) if u in c4 else None, c1=min(1., (f[0] - 1) / m) if f else None,
                              ag=float(np.clip((h['agari'] - mu) / sd, -2.5, 2.5)) if h['agari'] and mu else None, sa=min(5., (h['t'] - t0) / (r['dist'] / 1000)) / math.sqrt(n / 10) if h['t'] and t0 else None,
                              nr=(h['nin'] - 1) / m if h['nin'] else None, soto=soto, jk=h['jk'])
    return out


def omomi(P, k):
    x = [(.8 ** i, p[k]) for i, p in enumerate(P) if p[k] is not None]
    return sum(w * v for w, v in x) / sum(w for w, _ in x) if x else None


def jun(d):
    """値のある馬の中の順（0〜1・小さいほど0）"""
    s = sorted(v for v in d.values() if v is not None); return {u: None if v is None or len(s) < 2 else (s.index(v) + (s.count(v) - 1) / 2) / (len(s) - 1) for u, v in d.items()}


def zairyo(r, KAKO, jk, tr):
    """鞍の全馬の材料。r ＝ 今日の鞍（結果は読まない：馬番・枠・名前・騎手・厩舎だけ）、KAKO[名前] ＝ 新しい順の過去走、jk・tr ＝ 名前→上乗せ"""
    H = r['rows']; P = {h['ub']: KAKO.get(h['name'], []) for h in H}; X = {}
    assert all(p['day'] < r['day'] for q in P.values() for p in q)
    c4, c1, ag, sa = ({u: omomi(q, k) for u, q in P.items()} for k in ('c4', 'c1', 'ag', 'sa')); j4, ja, js = jun(c4), jun(ag), jun(sa)
    for h in H:
        u = h['ub']; q = P[u]; p = q[0] if q else None; N = None
        k = sum(c1[v] is not None and c1[v] <= .25 for v in c1 if v != u); g = [x['nr'] - x['rc'] for x in q if x['nr'] is not None]; c = [x['rc'] for x in q if x['v'] == r['v'] and abs(x['dist'] - r['dist']) <= 100]
        X[u] = [c4[u], j4[u], c1[u], float(k), k * (.5 - c1[u]) if c1[u] is not None else N, ag[u], ja[u], sa[u], js[u], min((x['sa'] for x in q if x['sa'] is not None), default=N),
                sum(g) / len(g) if g else N, p['nr'] - p['rc'] if p and p['nr'] is not None else N, (sum(c) + 1) / (len(c) + 2), p['soto'] if p else N, float(p['baba'] in ('重', '不良')) if p else N,
                math.log(min(max(nichi(p['day'], r['day']), 1), 365)) if p else N, float(np.clip((r['dist'] - p['dist']) / 400, -2, 2)) if p else N, float(p['v'] != r['v']) if p else N,
                jk.get(h['jk'], 0.), tr.get(h['tr'], 0.) if h['tr'] else 0., jk.get(h['jk'], 0.) - jk.get(p['jk'], 0.) if p and p['jk'] else N, h['waku'] / 8, p['nr'] if p else N, len(q) / 5]
    return X


def mae5(L, d):
    """新しい順の過去走から、材料に使う5走"""
    q = []; e = d
    for p in L[:5]:
        if nichi(p['day'], e) > 540: break
        q.append(p); e = p['day']
    return q


def nagasu(L):
    """日ごとに (日, その日の鞍, KAKO, 騎手の上乗せ, 厩舎の上乗せ) を出す。出した時点では前の日までの数だけ。その日の結果は次に進むときに足す"""
    KAKO = {}; J, K, c = {}, {}, {}; D = {}
    for r in L: D.setdefault(r['day'], []).append(r)
    for d in sorted(D):
        yield (d, D[d], KAKO, *({k: q[0] / (q[1] + 100) for k, q in M.items()} for M in (J, K)))
        for r in D[d]:
            for h in r['rows']:
                if h['nin'] and c.get(cell(h['nin'], r['n']), (0, 0))[1] >= 100:
                    x = c[cell(h['nin'], r['n'])]; e = (h['chaku'] <= 3) - x[0] / x[1]
                    for M, k in ((J, h['jk']), (K, h['tr'])):
                        if k: q = M.get(k, (0., 0)); M[k] = q[0] + e, q[1] + 1
            for m, p in hashiri(r).items(): KAKO.setdefault(m, []).insert(0, p)
        for r in D[d]:
            for h in r['rows']:
                if h['nin']: q = c.get(cell(h['nin'], r['n']), (0, 0)); c[cell(h['nin'], r['n'])] = q[0] + (h['chaku'] <= 3), q[1] + 1


def tokucho():
    out = []
    for d, T, KAKO, jk, tr in nagasu(yomu()):
        for r in T:
            X = zairyo(r, {h['name']: mae5(KAKO.get(h['name'], []), d) for h in r['rows']}, jk, tr)
            out.append(dict(v=r['v'], day=d, R=r['R'], dist=r['dist'], n=r['n'], baba=r['baba'], ok=all(h['nin'] for h in r['rows']), H=[dict(ub=h['ub'], name=h['name'], nin=h['nin'], t3=h['chaku'] <= 3, w=h['chaku'] == 1, X=X[h['ub']]) for h in r['rows']]))
    pickle.dump(out, open(CACHE, 'wb')); print('%d鞍・人気がそろわない鞍 %d' % (len(out), sum(not r['ok'] for r in out)))


lo = lambda p: np.log(p / (1 - p))


def hyou(D):
    """(場, 升) → 3着内率。D ＝ 学習側の最後の日まで（助走も入れる）"""
    A, B = {}, {}
    for r in D:
        for h in r['H']:
            k = cell(h['nin'], r['n'])
            for M, q in ((A, k), (B, (r['v'], k))): x = M.setdefault(q, [0, 0]); x[0] += h['t3']; x[1] += 1
    A = {k: (x[0] + .5) / (x[1] + 1) for k, x in A.items()}
    return {(v, k): (B.get((v, k), (0, 0))[0] + 50 * p) / (B.get((v, k), (0, 0))[1] + 50) for v in VEN for k, p in A.items()}


def mat(D, tb):
    L = [(r, h) for r in D for h in r['H']]
    return np.array([[np.nan if v is None else v for v in h['X']] for _, h in L], float), lo(np.array([tb[r['v'], cell(h['nin'], r['n'])] for r, h in L])), np.array([h['t3'] for _, h in L], float)


def sorou(X, mu=None):
    if mu is None: m = np.nanmean(X, 0); mu = m, np.maximum(np.where(np.isnan(X), m, X).std(0), 1e-9)
    return (np.where(np.isnan(X), mu[0], X) - mu[0]) / mu[1], mu


def newton(X, o, y, lam):
    X = np.c_[np.ones(len(X)), X]; b = np.zeros(X.shape[1]); L = np.full(len(b), float(lam)); L[0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-o - X @ b)); s = np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + np.diag(L), X.T @ (y - p) - L * b); b += s
        if abs(s).max() < 1e-9: break
    return b


def gaku(D, made, lam=None):
    """made より前だけで学習"""
    Z = [r for r in D if r['day'] < made and r['ok']]; G = [r for r in Z if r['day'] >= JOSO]; ls = {}; ns = 0.
    if lam is None:
        ds = sorted({r['day'] for r in G}); f = [ds[len(ds) * i // 6] for i in (3, 4, 5)] + [made]
        for s, e in zip(f, f[1:]):
            tb = hyou([r for r in Z if r['day'] < s]); X, o, y = mat([r for r in G if r['day'] < s], tb); A, mu = sorou(X); X, p, q = mat([r for r in G if s <= r['day'] < e], tb); B, _ = sorou(X, mu)
            ns += float(np.sum(np.logaddexp(0, p) - q * p))
            for l in LAM: b = newton(A, o, y, l); z = p + b[0] + B @ b[1:]; ls[l] = ls.get(l, 0.) + float(np.sum(np.logaddexp(0, z) - q * z))
        lam = min(LAM, key=ls.get)
    tb = hyou(Z); X, o, y = mat(G, tb); A, mu = sorou(X)
    return dict(tb=tb, b=newton(A, o, y, lam), mu=mu, lam=lam, ls=ls, nashi=ns, n=len(G), m=len(y))


def ten(r, M):
    """6番人気以下の (点数, 馬, 期待, 材料ごとの効き) を高い順に"""
    L = [h for h in r['H'] if h['nin'] >= 6]
    if not L: return []
    X, _ = sorou(np.array([[np.nan if v is None else v for v in h['X']] for h in L], float), M['mu']); out = []
    for h, x in zip(L, X): e = M['tb'][r['v'], cell(h['nin'], r['n'])]; z = lo(e) + M['b'][0] + x @ M['b'][1:]; out.append((1 / (1 + math.exp(-z)) / e, h, e, x * M['b'][1:]))
    return sorted(out, key=lambda t: (-t[0], t[1]['nin']))


def kazu(L, m=4000):
    """L ＝ [(馬, 期待)]（1鞍1頭）"""
    A = np.array([(h['t3'], e, h['w']) for h, e in L], float); s = A.sum(0); q = A[np.random.default_rng(1).integers(0, len(A), (m, len(A)))].sum(1); od = [h['odds'] * h['w'] for h, _ in L if h.get('odds')]
    return dict(n=len(A), t=int(s[0]), r3=100 * s[0] / len(A), e=s[1], hi=s[0] / s[1], h=np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]), w=int(s[2]), kai='%.0f%%（%d鞍）' % (100 * np.mean(od), len(od)) if od else '—', nin=np.mean([h['nin'] for h, _ in L]))


def dasu(lab, L):
    if not L: return print('  %-10s なし' % lab)
    k = kazu(L); print('  %-10s %4d鞍 3着内 %3d（%4.1f%%）期待 %5.1f 比 %.2f［%.2f〜%.2f］ 勝ち %2d 平均%.1f人気 単勝回収 %s' % (lab, k['n'], k['t'], k['r3'], k['e'], k['hi'], *k['h'], k['w'], k['nin'], k['kai'])); return k


def zu(D):
    """川崎の鞍に、直線の図の位置と確定オッズを付ける（ev_ana_ten.py --tokucho の中間から）"""
    T = {(r['day'], r['R']): {h['name']: h for h in r['H']} for r in pickle.load(open(os.environ['ANATEN'], 'rb'))}; c = 0
    for r in D:
        t = T.get((r['day'], r['R'])) if r['v'] == 'kawa' else None
        if not t: continue
        c += 1
        for h in r['H']:
            x = t.get(h['name'])
            if x: h['zu'] = x['zu'] / len(t); h['odds'] = x['odds']
    return c


def erabu(D, M):
    """→ 選び方 → [(馬, 期待)]、点数つきの鞍"""
    G = dict(P=[], Q=[], R=[]); W = []
    for r in D:
        s = ten(r, M)
        if not s: continue
        A = sorted(s, key=lambda t: t[1]['nin']); G['P'].append((s[0][1], s[0][2])); G['R'].append((A[0][1], A[0][2])); W.append((s, r)); q = [t for t in A if t[1].get('zu', 9) < 1 / 3]
        if q: G['Q'].append((q[0][1], q[0][2]))
    return G, W


def hakaru(D):
    print('図と確定オッズを付けた川崎の鞍', zu(D)); M = {k: gaku(D, v[0]) for k, v in KIKAN.items()}
    for k, m in M.items(): print('%s 学習 %d鞍%d頭 強さ %g 時間順の対数損失 材料なし %.1f → %s' % (k, m['n'], m['m'], m['lam'], m['nashi'], ' '.join('%g:%.1f' % x for x in m['ls'].items())))
    print('係数（材料の幅1つぶん・＋＝来る側）前／後'); [print('  %-12s %+.3f／%+.3f' % (z, p, q)) for z, p, q in zip(ZAI, M['前']['b'][1:], M['後']['b'][1:])]
    for v in VEN:
        print('■', VEN[v], '' if v == 'kawa' else '（参考）'); E = {}
        for k, (_, s, e) in KIKAN.items():
            T = [r for r in D if r['v'] == v and r['ok'] and s <= r['day'] < e]; E[k] = erabu(T, M[k])[0]; E[k]['全'] = [(h, M[k]['tb'][v, cell(h['nin'], r['n'])]) for r in T for h in r['H'] if h['nin'] >= 6]
        K = {}
        for g, lab in (('P', '点数'), ('R', '6番人気'), ('Q', '図の前'), ('全', '6番以下全部')):
            if g == 'Q' and v != 'kawa': continue
            for k in KIKAN: K[g, k] = dasu(lab + ' ' + k, E[k][g])
            K[g, '計'] = dasu(lab + ' 計', E['前'][g] + E['後'][g])
        m = lambda x: '○' if x else '×'
        print('  線 1.15以上 %s 幅の下>1 %s 6番人気より高い %s' % (''.join(m(K['P', k]['hi'] >= 1.15) for k in KIKAN), m(K['P', '計']['h'][0] > 1), ''.join(m(K['P', k]['hi'] > K['R', k]['hi']) for k in KIKAN)))


def saigo(D):
    zu(D); m = gaku(D, OWARI); T = [r for r in D if r['v'] == 'kawa' and r['ok'] and r['day'] >= '20261214']; G, W = erabu(T, m); print('別の %d鞍（判定に使わない） 強さ %g' % (len(W), m['lam']))
    for g, lab in (('P', '点数'), ('R', '6番人気'), ('Q', '図の前')): dasu(lab, G[g])


def oddsato(D):
    """川崎：期待を人気でなく確定オッズから作ったら比はどうなるか（オッズ・頭数で3着内を当てる式を、同じ期間の全馬に当てはめたもの）"""
    for k, (_, s, e) in KIKAN.items():
        T = [r for r in D if r['v'] == 'kawa' and r['ok'] and s <= r['day'] < e and all(h.get('odds') for h in r['H'])]; L = [(r, h) for r in T for h in r['H']]
        f = lambda r, h: [math.log(h['odds']), math.log(h['odds']) ** 2, r['n'] / 10]; X = np.array([f(r, h) for r, h in L]); y = np.array([h['t3'] for _, h in L], float); b = newton(X, np.zeros(len(y)), y, 1e-6)
        p = {(r['day'], r['R'], h['ub']): q for (r, h), q in zip(L, 1 / (1 + np.exp(-b[0] - X @ b[1:])))}; W = erabu(T, gaku(D, KIKAN[k][0], dict(前=1000, 後=100)[k]))[1]
        for lab, g in (('点数', lambda t: t[0][1]), ('6番人気', lambda t: min((x[1] for x in t), key=lambda h: h['nin']))): dasu('%s %s' % (lab, k), [(h, p[r['day'], r['R'], h['ub']]) for t, r in W for h in [g(t)]])
        dasu('全部 ' + k, [(h, p[r['day'], r['R'], h['ub']]) for r, h in L if h['nin'] >= 6])


def ato(D):
    zu(D); print('期待を確定オッズから作り直したとき（川崎）'); oddsato(D); print('材料の向き：場×時期の8通りで別々に学習（強さ100）。＋の数／8'); B = []
    for v in VEN:
        for s, e in ((JOSO, '20251201'), ('20251201', OWARI)): G = [r for r in D if r['v'] == v and r['ok'] and s <= r['day'] < e]; X, o, y = mat(G, hyou([r for r in D if r['ok'] and r['day'] < OWARI])); B.append(newton(sorou(X)[0], o, y, 100)[1:])
    for z, b in sorted(zip(ZAI, np.array(B).T), key=lambda t: -abs(t[1].mean())): print('  %-12s %d/8 平均 %+.3f  %s' % (z, (b > 0).sum(), b.mean(), ' '.join('%+.2f' % x for x in b)))
    for v in VEN:
        L = []
        for k, (_, s, e) in KIKAN.items():
            W = erabu([r for r in D if r['v'] == v and r['ok'] and s <= r['day'] < e], gaku(D, KIKAN[k][0], dict(前=1000, 後=100)[k]))[1]; q = np.quantile([t[0][0] for t, _ in W], [1 / 3, 2 / 3]); L += [(k, int(np.searchsorted(q, t[0][0])), t, r) for t, r in W]; print(VEN[v], k, '点数の3分の1の境 %.3f %.3f' % tuple(q))
        for nm, f in (('点数', lambda x: '弱中強'[x[1]]), ('選んだ人気', lambda x: '6〜7' if x[2][0][1]['nin'] < 8 else '8〜9' if x[2][0][1]['nin'] < 10 else '10〜'), ('距離', lambda x: x[3]['dist']), ('馬場', lambda x: '良・稍' if x[3]['baba'] in ('良', '稍重') else '重・不'), ('頭数', lambda x: '〜9' if x[3]['n'] <= 9 else '10〜11' if x[3]['n'] <= 11 else '12〜')):
            if v != 'kawa' and nm != '点数': continue
            for g in sorted({f(x) for x in L}, key=str):
                print('  %s %s' % (nm, g), ' ｜ '.join('%s %d鞍 %.2f（%.0f%%）' % (k, len(Y), c['hi'], c['r3']) for k in ('前', '後', '前後') for Y in [[(x[2][0][1], x[2][0][2]) for x in L if f(x) == g and x[0] in k]] if Y for c in [kazu(Y, 10)]))


def manabu(D):
    """本番（ana_suisen.py）の係数。2026/11/30 までの全部で学習"""
    m = gaku(D, OWARI); f = lambda x: [float('%.5g' % v) for v in x]
    json.dump(dict(made=OWARI, lam=m['lam'], n=m['n'], zai=ZAI, b=f(m['b']), mu=f(m['mu'][0]), sd=f(m['mu'][1]), tb={'%s/%d/%d' % (v, *k): float('%.5g' % p) for (v, k), p in sorted(m['tb'].items())}), open(os.path.join(HERE, 'ana_suisen.json'), 'w'), ensure_ascii=False, indent=0)
    print('%d鞍 強さ %g' % (m['n'], m['lam']))


if __name__ == '__main__':
    if '--tokucho' in a: tokucho()
    D = pickle.load(open(CACHE, 'rb')) if set(a) & {'--hakaru', '--saigo', '--ato', '--manabu'} else None
    if '--hakaru' in a: hakaru(D)
    if '--saigo' in a: saigo(D)
    if '--ato' in a: ato(D)
    if '--manabu' in a: manabu(D)
