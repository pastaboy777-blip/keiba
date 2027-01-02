# 川崎の直線の図で「前に置いたのに止まる馬」を減らす2案を、その日時点の過去5走（harvest_kako5・1,097鞍）で測る（2027-01-02・mochikoshi 5番）。
#   export EVCACHE=<ev_zure_川崎.pkl のある所。無ければ作る>
#   python3 scripts/ana/ev_tomaru.py --ima      # 今の図の片寄りだけ（ここで小さければやめる）
#   python3 scripts/ana/ev_tomaru.py --an a     # 案ア
#   python3 scripts/ana/ev_tomaru.py --an i     # 案イ
# ★ 測る前に決めたこと（動かさない）──
#   比べる相手 … いまの本番の図。人気なしは中央の走に −0.13（ルール146）が入った形、人気ありはそのまま。
#   ア … 当てはまる馬＝前走（過去走のいちばん新しい1本。場は問わない）の通過順で、最後の角の順位が1つ前の角より2つ以上うしろ。
#       図の値（人気を混ぜたあと）に1つの値を足す。値＝反対の半分の「実際の4角 − 図の値」の平均（当てはまる馬 − それ以外の馬）。
#       それ以外の馬を引くのは、全馬に共通のずれは並びを変えないため。人気あり／なしは図の値が違うので別々に出す。
#   イ … 今日が11頭以上の鞍だけ。8頭以下の過去走の4角の相対位置に値を足す（先頭だった走・それ以外の走の2値）。
#       値は反対の半分の11頭以上の鞍で「実際の4角 − 図の値（人気を混ぜる前）」を、その走が値に効いている重みに回帰したもの
#       （ev_tennyu.tsukuru と同じ形。切片は全馬共通・0へ縮める強さ50）。2つの図に同じ値。当てはまる馬＝その走が1本でもある馬。
#   やめる線 … 当てはまる馬の片寄り（図の並び − 実際）の4通りの平均が |0.02| 未満。イは2つの群の両方がそうなら。
#   採る線 … ① 当てはまる馬のずれが4通りとも大きくならず、平均 −3%以上
#            ② 全馬のずれ・4角先頭の当たり・前3分の1の当たりが4通りとも悪くならない（0.1pt＝0.001 未満の差は同じと見る）
# ★ 結果 ── 2案とも線に届かず、図は変えていない。当てはまる馬のずれ ア 平均 −0.50%・イ −0.41%（線は −3%）。
#   アの馬は全体では図が後ろすぎ（+0.043）で、値は前へ寄せる側に出た。狙い（後ろへずらす）と逆。
import sys
import numpy as np
import ev_choku2 as C
Y, V, Z = C.Y, C.V, C.Z
a = sys.argv[1:]
JRA = dict(JRA=C.Y.TZ.JRA4_KAWA, 門別=0., その他=0.)


def sagatta(h):
    t = h['P5'][0]['tsuka'] if h['P5'] else []
    return len(t) >= 2 and bool(t[-1]) and bool(t[-2]) and t[-1] - t[-2] >= 2


kuchi = lambda p: None if p['r4'] is None or p['N'] > 8 else 'sen' if p['r4'] == 0 else 'hoka'
ari = lambda h, *k: h['_ooi'] and any(kuchi(p) in k for p in h['P'])
GUN = {'a': [('当てはまる馬', sagatta)],
       'i': [('当てはまる馬', lambda h: ari(h, 'sen', 'hoka')), ('　先頭の走あり', lambda h: ari(h, 'sen')), ('　それ以外だけ', lambda h: ari(h, 'hoka') and not ari(h, 'sen'))]}


def atai(R, nin_on, da=0., di=None):
    """馬番 → 図の値。Y.zu と同じ式に、案アの値 da・案イの値 di を足せる形"""
    ps = {}
    for h in R['H']:
        g = h if not di or not h['_ooi'] else dict(h, P=[dict(p, r4=p['r4'] + di[kuchi(p)]) if kuchi(p) else p for p in h['P']])
        p, n = Y.atai(g, '今' if nin_on else 'A', JRA); nin = h['nin'] if nin_on else None
        if nin: q = 3. / (n + 3.); p = Z.prior(nin) if p is None else (1 - q) * p + q * Z.prior(nin)
        elif p is None: p = Y.M.nashi(h, R, True)
        ps[h['ub']] = p + (da if sagatta(h) else 0.)
    return ps


def zu(R, *k): ps = atai(R, *k); return sorted(ps, key=lambda u: (ps[u], u))


def nedan_a(races, n):
    L = [(sagatta(h), h['a4'] - ps[h['ub']]) for R in races for ps in [atai(R, n)] for h in R['H'] if h['a4'] is not None]
    return float(np.mean([v for f, v in L if f]) - np.mean([v for f, v in L if not f]))


def nedan_i(races):
    X, T = [], []
    for R in races:
        for h in R['H']:
            p, n = Y.atai(h)
            if not h['_ooi'] or p is None or h['a4'] is None: continue
            r4, w4, r1, _ = Y.omo(h, '今'); m = .7 if r1 else 1.
            X.append([1.] + [m * sum(w for q, w in zip(r4, w4) if kuchi(q) == k) / sum(w4) if r4 else 0. for k in ('sen', 'hoka')]); T.append(h['a4'] - p)
    X, T = np.array(X), np.array(T); b = np.linalg.solve(X.T @ X + np.diag([0., Y.KYO, Y.KYO]), X.T @ T)
    return dict(sen=float(b[1]), hoka=float(b[2]))


def ima(old):
    for an, G in GUN.items():
        for nm, g in G:
            r = [Y.zure(Y.hyo([R for R in old if h(R)], lambda R: zu(R, n))[0], g) for n, h, _ in Y.CELLS]
            print('%s %-8s 片寄り（＋＝図が後ろすぎ） %s  平均 %+.3f  ずれ %s  %s頭' % (an, nm, ' '.join('%+.3f' % x[1] for x in r), np.mean([x[1] for x in r]), ' '.join('%.4f' % x[0] for x in r), [x[2] for x in r]))


def an(old, k):
    r = []
    for n, h, lab in Y.CELLS:
        A = [R for R in old if h(R)]; B = [R for R in old if not h(R)]; d = (nedan_a(B, n), None) if k == 'a' else (0., nedan_i(B))
        f0, f1 = (lambda R: zu(R, n)), (lambda R: zu(R, n, *d)); x, y = Y.hyo(A, f0), Y.hyo(A, f1); print(lab, '値（反対の半分）', d)
        for nm, g in [('全馬', lambda h: True)] + GUN[k]:
            p, q = Y.zure(x[0], g), Y.zure(y[0], g)
            print('   %-8s ずれ %.4f→%.4f（%+.2f%%・差の幅 %+.4f〜%+.4f） 片寄り %+.3f→%+.3f %d頭' % (nm, p[0], q[0], 100 * (q[0] / p[0] - 1), *Y.haba(x[0], y[0], g), p[1], q[1], p[2]))
            if nm == '全馬': z = [q[0] - p[0]]
            if nm == '当てはまる馬': z += [q[0] / p[0] - 1]
        s = [100 * np.mean(x[1]), 100 * np.mean(y[1]), C.mae(A, f0), C.mae(A, f1)]; r.append(z + [s[1] - s[0], s[3] - s[2]])
        print('   先頭 %.1f→%.1f%%（%d→%d鞍） 前3分の1 %.1f→%.1f%%  並びが変わった鞍 %d/%d' % (s[0], s[1], sum(x[1]), sum(y[1]), s[2], s[3], sum(f0(R) != f1(R) for R in A), len(A)))
    r = np.array(r); m = C.maru
    print('線 ①平均 %+.2f%% 3%%以上%s 4通り%s ②全馬%s 先頭%s 前3分の1%s' % (100 * r[:, 1].mean(), m(r[:, 1].mean() <= -.03), m((r[:, 1] <= 0).all()), m((r[:, 0] < .001).all()), m((r[:, 2] > -.1).all()), m((r[:, 3] > -.1).all())))


if __name__ == '__main__':
    al = V.junbi(Y.yomu())
    for R in al:
        for h in R['H']: h['_ooi'] = len(R['H']) >= 11
    old = [R for R in al if R['day'] <= V.OWARI]
    print('%d鞍（前半%d・後半%d） 今の図が ev_choku2（ルール146）と同じ並び %d' % (len(old), sum(map(Z.H1, old)), sum(map(Z.H2, old)), sum(all(zu(R, n) == C.zu(R, n, '1', JRA) for n in (True, False)) for R in old)))
    if '--ima' in a: ima(old)
    if '--an' in a: an(old, a[a.index('--an') + 1])
