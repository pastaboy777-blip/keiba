# 川崎の転入馬（JRA・門別・ほかの地区の走がある馬）の置き場所を、その日時点の過去5走（harvest_kako5）で測る（2027-01-01）。
#   export EVCACHE=<ev_zure_川崎.pkl のある所。無ければ作る>
#   python3 scripts/ana/ev_tennyu.py --tashika            # 頁と harvest の4角・最初の角の一致／この式と tenkai_zu.py の並びの一致
#   python3 scripts/ana/ev_tennyu.py --ima                # 仕事1：今の式のまま、馬の分け方ごとのずれと片寄り
#   python3 scripts/ana/ev_tennyu.py --an                 # 仕事2：案A・案B の4通り
#   python3 scripts/ana/ev_tennyu.py --sirusi             # 仕事3：ev_ana_soto.py の印3つ＋転入直後
#   python3 scripts/ana/ev_tennyu.py --saigo <1/1 の card.json>   # 採否のあと1回だけ：12/14〜18＋1/1
# ★ 鞍と結果・騎手は ev_zure.prep のまま、過去走だけ harvest_kako5 に差し替える。全頭過去走なしの鞍は図を作らないので除く。
#   頁の人気・オッズは確定後の値なので読まない（人気は harvest の結果から）。
# ★ 測る前に決めたこと（動かさない）──
#   区分 … 馬は、いちばん新しい南関の外の走で JRA／門別／その他 に分ける。走は1本ずつ分ける。
#   案は**直線の図だけ**に当てる。
#   A … 南関の外の走の4角の相対位置に、区分ごとの値を足す。値は反対の半分で「実際の4角 − 図の値（人気を混ぜる前）」を
#       「その区分の走が図の値に効いている重み」に回帰したもの（切片は全馬共通・0へ縮める強さ50頭ぶん）
#   B … 南関の外の走の重みを半分にする（4角の平均と、同じ地点の最初の角の平均の両方。人気へ寄せる本数は数え方を変えない）
#   採る線 … 4通り（前半/後半×人気あり/なし）で、南関の外の走がある馬のずれが全部下がり平均3%以上・全馬のずれが全部悪くならない・
#            先頭の的中率の平均が下がらない
#   転入直後 … 過去5走に南関の外の走があり、川崎を走ったことが1回以下（過去5走と harvest を合わせて数える）
# ★ 結果 ── A・B・印4つとも線に届かず、図は変えていない（2025/06〜2026/11/13・1,097鞍）。
#   A … 外の走がある馬のずれ 4通りとも下がるが平均 −2.76%（−3.2／−1.4／−1.9／−4.6。線は3%）。効くのは JRA だけ（図が後ろすぎ。値は −0.11〜−0.13）。
#       門別・その他の値は前半と後半で大きさがそろわない。B … −0.20%・後半の人気ありで悪くなる。
#   印（実際÷期待 前半／後半）… ア 0.91／1.09・イ 1.11／0.94・ウ 1.17／1.02・転入直後 1.08／0.94。
import sys, os, json, pickle, statistics as st
if '--ven' not in sys.argv: sys.argv += ['--ven', '川崎']
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_ana_soto as S, tenkai_zu as TZ
V, Z, M, E = S.V, S.Z, S.V.M, S.E
a = sys.argv[1:]
KUB = ['JRA', '門別', 'その他']; KYO = 50.0; TOKU = (900, 2000, 2100)
CELLS = [(True, Z.H1, '人気あり前半'), (True, Z.H2, '人気あり後半'), (False, Z.H1, '人気なし前半'), (False, Z.H2, '人気なし後半')]


def kubun(v): return None if v in TZ.NANKAN4 else 'JRA' if v[0] in 'ＪJ' else '門別' if v == '門別' else 'その他'


def hashiri(p):
    """頁の過去走1本 → ev_zure.prep と同じ形"""
    r = lambda v: (v - 1) / max(1, p['n'] - 1) if v else None
    return dict(r1=TZ.rel(p, 'c1'), r4=TZ.rel(p, 'c4'), rk=[r(v) for v in p['tsuka']], nt=TZ.ncor(p['venue'], p['dist'], p['tsuka']),
                dist=p['dist'], ven=p['venue'], day='20' + p['date'].replace('.', ''), baba=p['baba'], chaku=p['chaku'], N=p['n'],
                pz=None, kub=kubun(p['venue']))


def sashikae(R, v):
    """鞍 R の過去走を、出馬表 v の過去走に替える"""
    U = {h['ub']: h for h in v['horses']}; assert v['dist'] == R['dist'], (R['day'], R['R'])
    for h in R['H']:
        x = U[h['ub']]; assert x['name'] == h['name'], (R['day'], R['R'], x['name'], h['name'])
        h['P0'] = h['P']; h['P'] = [hashiri(p) for p in x['past'][:5]]; h['P5'] = x['past'][:5]; h['jk'] = x.get('jk')
        h['dd'] = R['dist'] - h['P'][0]['dist'] if h['P'] else None
        q = [p['kub'] for p in h['P'] if p['kub']]; h['kub'] = q[0] if q else None
        h['kawa'] = len({p['day'] for p in h['P'] if p['ven'] == '川崎'} | {d for d in KAWA.get(h['name'], ()) if d < R['day']})


KAWA = {}


def yomu(card=None):
    f = os.path.join(V.SP, 'ev_zure_川崎.pkl')
    if not os.path.exists(f): pickle.dump(Z.prep(), open(f, 'wb'))
    al = pickle.load(open(f, 'rb')); S.tasu(al)
    for r in E.load_all():
        if r['ven'] == '川崎':
            for x in r['rows']: KAWA.setdefault(x['name'], set()).add(r['day'])
    J = {}
    al = [R for R in al if os.path.exists(os.path.join(HERE, 'harvest_kako5', 'kawa%s.json' % R['day']))]   # 過去5走をまだ取っていない日（2027/1/2〜）は除く
    for R in al:
        d = R['day']
        if d not in J: J[d] = json.load(open(card if card and d == '20270101' else os.path.join(HERE, 'harvest_kako5', 'kawa%s.json' % d)))
        sashikae(R, J[d][str(R['R'])])
    return al


def omo(h, an):
    """→ (4角の走, 重み, 同じ地点の走, 重み)。案B は南関の外を半分"""
    k = lambda p: .5 if an == 'B' and p['kub'] else 1.
    P = h['P']; r4 = [p for p in P if p['r4'] is not None]; r1 = [p for p in P if p['nt'] == h['nt'] and p['r1'] is not None]
    w = lambda L: [(len(L) - i) * k(p) for i, p in enumerate(L)]
    return r4, w(r4), r1, w(r1)


def atai(h, an='今', dl=None):
    """直線の図の値（人気を混ぜる前）と本数"""
    r4, w4, r1, w1 = omo(h, an)
    if not r4 and not r1: return None, 0
    f = lambda p: p['r4'] + (dl[p['kub']] if an == 'A' and p['kub'] else 0)
    v4 = sum(f(p) * w for p, w in zip(r4, w4)) / sum(w4) if r4 else None
    v1 = sum(p['r1'] * w for p, w in zip(r1, w1)) / sum(w1) if r1 else None
    p = v4 if r4 else v1
    if r1: p = .7 * p + .3 * v1
    return p - .05 * h['dd'] / 400, len(r4) or len(r1)


def zu(R, nin_on, an='今', dl=None):
    """直線の図の並び"""
    ps = {}
    for h in R['H']:
        p, n = atai(h, an, dl); nin = h['nin'] if nin_on else None
        if nin: q = 3. / (n + 3.); p = Z.prior(nin) if p is None else (1 - q) * p + q * Z.prior(nin)
        elif p is None: p = M.nashi(h, R, True)
        ps[h['ub']] = p
    return sorted(ps, key=lambda u: (ps[u], u))


def sutato(R, nin_on):
    """スタートの図の並び（今の式。他地点で代用するのは本番と同じく南関の走だけ）"""
    Q = dict(R, H=[dict(h, P=([p for p in h['P'] if not p['kub'] or p['r4'] is not None])) for h in R['H']])
    for h in Q['H']:
        if not any(p['nt'] == h['nt'] and p['r1'] is not None for p in h['P']):       # 代用の馬
            nk = [p for p in h['P'] if not p['kub'] and p['r1'] is not None]
            if nk: h['P'] = nk
            else: h['P'] = [dict(p, r1=None) for p in h['P']]                          # 南関の走が無ければ4角で代用
    return M.chart(Q, False, 0, nin_on)[0]


def tsukuru(races, key='a4'):
    """A の値。区分 → (縮めた値, 縮める前, 頭数, 走の本数)"""
    X, Y, c = [], [], {k: [0, 0] for k in KUB}
    for R in races:
        for h in R['H']:
            p, n = atai(h)
            if p is None or h[key] is None: continue
            r4, w4, r1, _ = omo(h, '今'); m = .7 if r1 else 1.
            x = [m * sum(w for q, w in zip(r4, w4) if q['kub'] == k) / sum(w4) if r4 else 0. for k in KUB]
            X.append([1.] + x); Y.append(h[key] - p)
            for k, v in zip(KUB, x): c[k][0] += v > 0; c[k][1] += sum(q['kub'] == k for q in r4)
    X, Y = np.array(X), np.array(Y); g = lambda l: np.linalg.solve(X.T @ X + np.diag([0.] + [l] * 3), X.T @ Y)
    b, b0 = g(KYO), g(1e-9)
    return {k: float(b[i + 1]) for i, k in enumerate(KUB)}, {k: (float(b[i + 1]), float(b0[i + 1]), *c[k]) for i, k in enumerate(KUB)}


def hyo(races, narabi, key='a4'):
    """→ [(鞍の番号, 馬, 図, 実際)]、先頭が合った鞍の列"""
    L, hit = [], []
    for i, R in enumerate(races):
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        o = narabi(R); n = len(o); hit.append(o[0] == min(act, key=lambda h: h[key])['ub'])
        L += [(i, h, o.index(h['ub']) / (n - 1), h[key]) for h in act]
    return L, hit


def zure(L, f=lambda h: True):
    x = [(abs(p - q), p - q) for _, h, p, q in L if f(h)]
    return (np.mean([v[0] for v in x]), np.mean([v[1] for v in x]), len(x)) if x else (float('nan'), float('nan'), 0)


soto = lambda h: bool(h['kub'])
WAKE = [('全馬', lambda h: True), ('南関の外の走あり', soto)] + [('　' + k, lambda h, k=k: h['kub'] == k) for k in KUB] + \
       [('　外の走だけ', lambda h: soto(h) and all(p['kub'] for p in h['P'])), ('　南関の走もある', lambda h: soto(h) and not all(p['kub'] for p in h['P'])),
        ('　前走が外', lambda h: soto(h) and h['P'][0]['kub']), ('過去走0本', lambda h: not h['P']), ('南関の走だけ', lambda h: h['P'] and not soto(h))]


def haba(L0, L1, f, m=4000):
    """ずれの差の95%の幅（鞍ごとの引き直し）"""
    g = {}
    for (i, h, p, q), (_, _, p1, _) in zip(L0, L1):
        if f(h): v = g.setdefault(i, [0, 0]); v[0] += abs(p1 - q) - abs(p - q); v[1] += 1
    A = np.array(list(g.values()), float); s = A[np.random.default_rng(1).integers(0, len(A), (m, len(A)))].sum(1)
    return np.percentile(s[:, 0] / s[:, 1], [2.5, 97.5])


def tashika(al):
    D = {(r['ven'], r['day'], x['name']): x for r in E.load_all() for x in r['rows']}; c = {}
    for R in al:
        for h in R['H']:
            for p in h['P']:
                if p['kub']: continue
                e = D.get((p['ven'], p['day'], h['name'])); g = '川崎900・2000・2100' if p['ven'] == '川崎' and p['dist'] in TOKU else 'ほかの角6段' if p['nt'] == 6 else 'ほか'
                v = c.setdefault(g, [0, 0, 0, 0, 0]); v[0] += 1
                if not e or e['_r4'] is None: v[4] += 1; continue
                v[1] += abs(e['_r4'] - p['r4']) < 1e-9; v[2] += abs(e['_r4'] - p['r4']) < .11; v[3] += e['_r1'] is not None and abs(e['_r1'] - p['r1']) < .11
    for g, v in c.items(): print('%s 南関の走%d本 4角が完全一致%d・0.11以内%d／最初の角が0.11以内%d／照合できない%d' % (g, *v))
    K = TZ.KAWA3Y; TZ.VEN_OTHER['川崎'] = K['other']; TZ.VEN_MAP['川崎'] = True; TZ.VEN_JKMID1['川崎'] = K['jkmid1']; TZ.VEN_NASHI.add(('川崎', True)); TZ.POS_NAMA = True
    TZ.T.prof = lambda h, d: (None,) * 3 + (0, 0)               # 位置に使わない読み込みを省く
    for ch in (True, False):
        for non in (False, True):
            ok = n = 0
            for R in al:
                TZ.CHOKU = ch; J = {h['ub']: h['jk1'] for h in R['H']}; rows = []
                for h in sorted(R['H'], key=lambda h: h['ub']):
                    TZ._jk_senko = lambda jk, v=h['jk1']: v      # 騎手はその日より前の値で
                    rows.append(TZ.row_of(dict(ub=h['ub'], waku=h['waku'], name=h['name'], past=h['P5'], jk='x', nin=h['nin'] if non else None), R['dist'], {}, '川崎'))
                o = [r['ub'] for r in TZ.arrange(rows)]; q = zu(R, non) if ch else sutato(R, non); n += 1; ok += o == q
            print('tenkai_zu.py と並びが同じ %s 人気%s %d/%d鞍' % ('直線' if ch else 'スタート', 'あり' if non else 'なし', ok, n))


def ima(old):
    print('鞍 %d（前半%d・後半%d）・人気がそろわない鞍 %d' % (len(old), sum(map(Z.H1, old)), sum(map(Z.H2, old)), sum(not R['_ninok'] for R in old)))
    for ch in (True, False):
        for lab, sel in ((('全距離', lambda R: 1), ('900・2000・2100m', lambda R: R['dist'] in TOKU)) if ch else (('1400〜1600m', lambda R: R['dist'] not in TOKU), ('900・2000・2100m', lambda R: R['dist'] in TOKU))):
            X = [hyo([R for R in old if sel(R) and h(R)], (lambda R, n=n: zu(R, n)) if ch else (lambda R, n=n: sutato(R, n)), 'a4' if ch else 'a1') for n, h, _ in CELLS]
            print('\n%s %s  先頭 %s\n  %-12s %s' % ('直線' if ch else 'スタート', lab, ' '.join('%.1f%%' % (100 * np.mean(x[1])) for x in X), '', '  '.join(c[2] for c in CELLS) + '   ずれ／片寄り（＋＝図が後ろすぎ）'))
            for nm, f in WAKE: print('  %-12s %s' % (nm, '  '.join('%.4f/%+.3f(%d)' % zure(x[0], f) for x in X)))
    # 過去走を差し替える前（南関だけ）と、同じ鞍で
    for lab, sel in (('全距離', lambda R: 1), ('900・2000・2100m', lambda R: R['dist'] in TOKU), ('ほか', lambda R: R['dist'] not in TOKU)):
        A = [R for R in old if sel(R)]; B = [dict(R, H=[dict(h, P=[dict(p, kub=None) for p in h['P0']], dd=R['dist'] - h['P0'][0]['dist'] if h['P0'] else None) for h in R['H']]) for R in A]
        for n in (True, False):
            x, y = hyo(A, lambda R: zu(R, n)), hyo(B, lambda R: zu(R, n))
            g = lambda L, f: '%.4f' % np.mean([abs(p - q) for (_, h, p, q), (_, h0, _, _) in zip(L, x[0]) if f(h0)])
            print('差し替え前→後 直線 %s 人気%s ずれ 全馬 %s→%s・外の走あり %s→%s・南関だけ %s→%s 先頭 %.1f→%.1f%%' % (lab, 'あり' if n else 'なし', *[g(L, f) for f in (WAKE[0][1], soto, WAKE[-1][1]) for L in (y[0], x[0])], 100 * np.mean(y[1]), 100 * np.mean(x[1])))


def an2(old):
    DL = {}
    for h, lab in ((Z.H1, '前半'), (Z.H2, '後半')):
        DL[lab], q = tsukuru([R for R in old if h(R)]); print('A の値（%sで作る）' % lab, '  '.join('%s %+.3f（縮める前%+.3f・%d頭・%d走）' % (k, *v) for k, v in q.items()))
    T = {}
    for an in 'AB':
        r = []
        for n, h, lab in CELLS:
            Rs = [R for R in old if h(R)]; dl = DL['後半' if '前半' in lab else '前半']
            x, y = hyo(Rs, lambda R: zu(R, n)), hyo(Rs, lambda R: zu(R, n, an, dl)); f = [zure(L, g)[0] for g in (soto, WAKE[0][1]) for L in (x[0], y[0])]; r.append((*f, 100 * np.mean(x[1]), 100 * np.mean(y[1])))
            print('%s %s 外の走あり %.4f→%.4f（%+.1f%%・差の幅%+.4f〜%+.4f） 全馬 %.4f→%.4f 先頭 %.1f→%.1f%%  %s' % (an, lab, f[0], f[1], 100 * (f[1] / f[0] - 1), *haba(x[0], y[0], soto), f[2], f[3], *r[-1][4:],
                  ' '.join('%s%+.4f' % (k, zure(y[0], g)[0] - zure(x[0], g)[0]) for k, g in ((k, lambda h, k=k: h['kub'] == k) for k in KUB))))
        av = st.mean(v[1] / v[0] - 1 for v in r) * 100; hd = st.mean(v[5] - v[4] for v in r)
        print('%s 平均 %+.2f%%・先頭 %+.2fpt  線 4つとも下がる%s 3%%以上%s 全馬が悪くならない%s 先頭%s' % (an, av, hd, *['○' if z else '×' for z in (all(v[1] < v[0] for v in r), av <= -3, all(v[3] <= v[2] for v in r), hd >= 0)]))


def tenkou(h): return soto(h) and h['kawa'] <= 1


def sirusi4(L):
    """S.taisho の行に4つめの印を足す"""
    return [(*x[:3], (*x[3], tenkou(x[5])), *x[4:]) for x in L]


NM = S.SIRUSI + ['エ 転入直後']


def sirusi(al, old):
    ok = [R for R in old if R['_ninok']]; co = V.NS.xreg([R for R in al if R['day'] <= V.OWARI], True, V.COLS); L = {}
    for k, (te, tr) in enumerate(((Z.H1, Z.H2), (Z.H2, Z.H1))):
        L['前半' if k == 0 else '後半'] = sirusi4(S.taisho([R for R in ok if te(R)], co[1 - k], S.hyou([R for R in ok if tr(R)])))
    L['全期間'] = L['前半'] + L['後半']; print('%d鞍' % len(ok))
    for p, x in L.items(): print(p, end=''); S.dasu('対象ぜんぶ', x, len(x))
    for i, nm in enumerate(NM):
        print(nm); r = {}
        for p, x in L.items():
            A = [y for y in x if y[3][i]]; r[p] = S.dasu(p + ' あり', A, len(x)), len(A) / len(x), S.haba(A)[0]; S.dasu(p + ' なし', [y for y in x if not y[3][i]], len(x))
        print('  線 比1.15 %s・半分以下 %s・幅の下>1.0 %s' % tuple('○' if f else '×' for f in (min(r['前半'][0], r['後半'][0]) >= 1.15, max(v[1] for v in r.values()) <= .5, r['全期間'][2] > 1)))


def saigo(al, old):
    new = [R for R in al if R['day'] > V.OWARI]; dl, q = tsukuru(old); print('%d鞍 A の値（古い期間ぜんぶ）' % len(new), {k: round(v, 3) for k, v in dl.items()})
    for n in (False, True):
        for an in ('今', 'A', 'B'):
            x = hyo(new, lambda R: zu(R, n, an, dl)); print('人気%s %s 外の走あり %.4f/%+.3f(%d) 全馬 %.4f 先頭 %d/%d' % ('あり' if n else 'なし', an, *zure(x[0], soto), zure(x[0])[0], sum(x[1]), len(x[1])))
    L = sirusi4(S.taisho([R for R in new if R['_ninok']], None, S.hyou([R for R in old if R['_ninok']]))); S.dasu('対象ぜんぶ', L, len(L))
    for i, nm in enumerate(NM): S.dasu(nm, [x for x in L if x[3][i]], len(L))
    for x in L:
        if x[1]: print('   %s %2dR %2d番 %s %d人気 図%d番目/%d頭 印 %s' % (x[7]['day'], x[7]['R'], x[5]['ub'], x[5]['name'], x[5]['nin'], x[6], len(x[7]['H']), ''.join(c if f else '・' for c, f in zip('アイウエ', x[3]))))
    R = next(R for R in al if R['day'] == '20270101' and R['R'] == 3); h = next(h for h in R['H'] if h['ub'] == 5)
    print('1/1 3R⑤', h['name'], '過去走', [(p['ven'], p['dist'], round(p['r4'], 2), p['chaku']) for p in h['P']], '実際の4角 %.2f 着%d' % (h['a4'], h['chaku']), '川崎の経験', h['kawa'],
          {an: '%d/%d' % (zu(R, False, an, dl).index(5) + 1, len(R['H'])) for an in ('今', 'A', 'B')})


if __name__ == '__main__':
    al = V.junbi(yomu(a[a.index('--saigo') + 1] if '--saigo' in a else None)); old = [R for R in al if R['day'] <= V.OWARI]
    if '--tashika' in a: tashika(al)
    if '--ima' in a: ima(old)
    if '--an' in a: an2(old)
    if '--sirusi' in a: sirusi(al, old)
    if '--saigo' in a: saigo(al, old)
