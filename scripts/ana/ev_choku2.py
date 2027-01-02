# 川崎の直線の図（4角の並び）の2案を、その日時点の過去5走（harvest_kako5・1,097鞍）で測る（2027-01-02）。
#   export EVCACHE=<ev_zure_川崎.pkl のある所。無ければ作る>
#   python3 scripts/ana/ev_choku2.py --an1                          # 案1
#   python3 scripts/ana/ev_choku2.py --an2                          # 案2
#   python3 scripts/ana/ev_choku2.py --tashika                      # 入れたあとの tenkai_zu.py との一致
#   python3 scripts/ana/ev_choku2.py --saigo [<1/2 の card.json>]    # 採否のあと1回だけ：12/14〜18＋1/1（＋1/2）
# ★ 鞍・過去走・今の式は ev_tennyu.py のまま（tenkai_zu.py と並びが一致することは ev_tennyu.py --tashika で見る）。
# ★ 測る前に決めたこと（動かさない）──
#   案1 … 人気なしの図だけ。過去走のうち中央（JRA）の走の4角の相対位置に1つの値を足す（前へ寄せる）。値は ev_tennyu.tsukuru
#       （切片＋JRA・門別・その他の3つ、0へ縮める強さ50）を反対の半分で出し、JRA の値だけ使う。人気ありの図は変えない。
#     線 … ① 南関の外の走がある馬（案Aと同じ数え方）のずれが、人気なしの前半・後半とも下がり平均 −3%以上
#          ② 全馬のずれ・4角先頭の当たり・前3分の1の当たり が4通りとも悪くならない
#          ③ 前半で出した値を後半に当てて、①の馬のずれの差の95%の幅（鞍ごとの引き直し）の上が0未満
#   案2 … 1600m以上の鞍だけ。川崎の、今日と±100m以内の過去走の重みを2倍にする（4角の平均と、0.3混ぜる最初の角の平均の両方。
#       人気へ寄せる本数は数え方を変えない）。人気あり・なし両方の図。
#     今の式との関係 … 最初の角の0.3は「角の数が同じ走」だけで出すが、4角の平均（0.7）は場も距離も見ない。同じ重みではないので測る。
#     線 … 1600m以上の鞍で、全馬のずれが4通りとも下がり平均 −2%以上、4角先頭の当たりが4通りとも下がらない
#   前3分の1の当たり … 図の前3分の1に置いた馬のうち、実際の4角の前3分の1にいた割合（ev_maeshudan.py の「主」）
# ★ 結果 ── 案1は線を全部通ったので tenkai_zu.py に入れた（VEN_JRA4・値 −0.13・戻す口 --kawa-jra-old・ルール146）。
#   人気なしで外の走がある馬のずれ 前半 0.2540→0.2481・後半 0.2452→0.2334（平均 −3.56%）。案2は4つのうち3つで悪くなり、採らない（平均 +0.80%）。
import sys, os, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_tennyu as Y
V, Z = Y.V, Y.Z
a = sys.argv[1:]
_OMO = Y.omo


def omo(h, an):
    """案2 は印（_bai）の付いた走の重みを2倍。ほかは ev_tennyu のまま"""
    r4, w4, r1, w1 = _OMO(h, an)
    if an != '2': return r4, w4, r1, w1
    k = lambda L, w: [v * (2. if p['_bai'] else 1.) for p, v in zip(L, w)]
    return r4, k(r4, w4), r1, k(r1, w1)


Y.omo = omo


def shirushi(al):
    for R in al:
        for h in R['H']:
            for p in h['P']: p['_bai'] = R['dist'] >= 1600 and p['ven'] == '川崎' and abs(p['dist'] - R['dist']) <= 100
    return al


def zu(R, nin_on, an, dl=None):
    if an == '1': return Y.zu(R, nin_on) if nin_on else Y.zu(R, nin_on, 'A', dict(dl, 門別=0., その他=0.))
    return Y.zu(R, nin_on, an)


def mae(races, f):
    """前3分の1の当たり（％）"""
    s = np.sum([V.suu(dict(R=R), f(R))[:2] for R in races], 0); return 100 * s[0] / s[1]


jra = lambda h: any(p['kub'] == 'JRA' for p in h['P'])
GUN = {'1': [('外の走あり', Y.soto), ('JRAの走あり', jra)], '2': [('2倍の走あり', lambda h: any(p['_bai'] for p in h['P'])), ('2倍の走と別の走が両方', lambda h: 0 < sum(p['_bai'] for p in h['P']) < len(h['P']))]}


def hikaku(races, an, n, dl=None):
    """今と案を並べて → dict"""
    f0, f1 = (lambda R: Y.zu(R, n)), (lambda R: zu(R, n, an, dl)); x, y = Y.hyo(races, f0), Y.hyo(races, f1); r = {}
    for nm, g in [('全馬', lambda h: True)] + GUN[an]:
        p, q = Y.zure(x[0], g), Y.zure(y[0], g); d = (0., 0.) if p[0] == q[0] else Y.haba(x[0], y[0], g); r[nm] = p[0], q[0], d
        print('   %-12s ずれ %.4f→%.4f（%+.2f%%・差の幅 %+.4f〜%+.4f） 片寄り %+.3f→%+.3f %d頭' % (nm, p[0], q[0], 100 * (q[0] / p[0] - 1), *d, p[1], q[1], p[2]))
    r['先頭'] = 100 * np.mean(x[1]), 100 * np.mean(y[1]); r['前3分の1'] = mae(races, f0), mae(races, f1)
    print('   先頭 %d→%d/%d鞍（%.1f→%.1f%%・＋%d/−%d） 前3分の1 %.1f→%.1f%%  並びが変わった鞍 %d' % (sum(x[1]), sum(y[1]), len(x[1]), *r['先頭'],
          sum(q and not p for p, q in zip(x[1], y[1])), sum(p and not q for p, q in zip(x[1], y[1])), *r['前3分の1'], sum(f0(R) != f1(R) for R in races)))
    return r


maru = lambda f: '○' if f else '×'


def an1(old):
    DL = {}
    for h, lab in ((Z.H1, '前半'), (Z.H2, '後半')):
        DL[lab], q = Y.tsukuru([R for R in old if h(R)]); print('中央の値（%sで作る） %+.3f（縮める前 %+.3f・%d頭・%d走）' % (lab, *q['JRA']))
    r = {}
    for n, h, lab in Y.CELLS: print(lab); r[lab] = hikaku([R for R in old if h(R)], '1', n, DL['後半' if '前半' in lab else '前半'])
    N = [r['人気なし前半'], r['人気なし後半']]; av = 100 * np.mean([v['外の走あり'][1] / v['外の走あり'][0] - 1 for v in N]); e = 1e-9
    print('線 ①外の走がある馬 平均 %+.2f%% 両方下がる%s 3%%以上%s ②全馬%s 先頭%s 前3分の1%s ③前半の値が後半で効く%s' % (av, maru(all(v['外の走あり'][1] < v['外の走あり'][0] for v in N)), maru(av <= -3),
          maru(all(v['全馬'][1] <= v['全馬'][0] + e for v in r.values())), *[maru(all(v[k][1] >= v[k][0] - e for v in r.values())) for k in ('先頭', '前3分の1')], maru(N[1]['外の走あり'][2][1] < 0)))


def an2(old):
    r = {}
    for n, h, lab in Y.CELLS: print(lab); r[lab] = hikaku([R for R in old if h(R) and R['dist'] >= 1600], '2', n)
    av = 100 * np.mean([v['全馬'][1] / v['全馬'][0] - 1 for v in r.values()])
    print('線 1600m以上の全馬 平均 %+.2f%% 4つとも下がる%s 2%%以上%s 先頭%s（参考 前3分の1%s）' % (av, maru(all(v['全馬'][1] < v['全馬'][0] for v in r.values())), maru(av <= -2),
          *[maru(all(v[k][1] >= v[k][0] - 1e-9 for v in r.values())) for k in ('先頭', '前3分の1')]))
    for d in (1600, 2000, 2100):
        for n in (True, False): print('（内訳）%dm 人気%s' % (d, 'あり' if n else 'なし')); hikaku([R for R in old if R['dist'] == d], '2', n)


def tashika(al):
    """入れたあとの tenkai_zu.py（直線の図）と、ここの式の並びが同じか"""
    TZ = Y.TZ; K = TZ.KAWA3Y; TZ.VEN_NASHI.add(('川崎', True)); TZ.POS_NAMA = TZ.CHOKU = True; TZ.T.prof = lambda h, d: (None,) * 3 + (0, 0)
    for b in (TZ.JRA4_KAWA, None):
        TZ.VEN_JRA4 = {'川崎': b} if b else {}; dl = dict(JRA=b or 0.)
        for non in (False, True):
            ok = ugoku = 0
            for R in al:
                rows = []
                for h in sorted(R['H'], key=lambda h: h['ub']):
                    TZ._jk_senko = lambda jk, v=h['jk1']: v
                    rows.append(TZ.row_of(dict(ub=h['ub'], waku=h['waku'], name=h['name'], past=h['P5'], jk='x', nin=h['nin'] if non else None), R['dist'], {}, '川崎'))
                o = [r['ub'] for r in TZ.arrange(rows)]; ok += o == zu(R, non, '1', dl); ugoku += o != Y.zu(R, non)
            print('中央の値 %s 人気%s 並びが同じ %d/%d鞍・今までと違う %d鞍' % (b, 'あり' if non else 'なし', ok, len(al), ugoku))


def saigo(new, old):
    dl, q = Y.tsukuru(old); print('%d鞍 %s  中央の値（古い期間ぜんぶ） %+.3f' % (len(new), sorted({R['day'] for R in new}), dl['JRA']))
    print('案1 人気なし'); hikaku(new, '1', False, dl)
    for n in (True, False): print('案2 1600m以上 人気%s' % ('あり' if n else 'なし')); hikaku([R for R in new if R['dist'] >= 1600], '2', n)
    for R in new:
        if (R['day'], R['R']) == ('20270102', 12):
            for n in (True, False): print('1/2 12R⑦ 人気%s' % ('あり' if n else 'なし'), {an: '%d/%d' % (zu(R, n, an, dl).index(7) + 1, len(R['H'])) for an in '今12'})


if __name__ == '__main__':
    card = next((x for x in a if x.endswith('.json')), None)
    al = Y.yomu()
    if card:                                    # 1/2 は harvest_kako5 に無いので、前日に作った出馬表の過去走で足す
        import pickle
        J = json.load(open(card)); J = {str(v['R']): v for v in (J.values() if isinstance(J, dict) else J)}
        ex = [R for R in pickle.load(open(os.path.join(V.SP, 'ev_zure_川崎.pkl'), 'rb'))]; Y.S.tasu(ex)
        ex = [R for R in ex if R['day'] == '20270102']
        for R in ex: Y.sashikae(R, J[str(R['R'])])
        al += ex
    al = shirushi(V.junbi(al)); old = [R for R in al if R['day'] <= V.OWARI]
    print('古い期間 %d鞍（前半%d・後半%d）' % (len(old), sum(map(Z.H1, old)), sum(map(Z.H2, old))))
    if '--an1' in a: an1(old)
    if '--an2' in a: an2(old)
    if '--tashika' in a: tashika(al)
    if '--saigo' in a: saigo([R for R in al if R['day'] > V.OWARI], old)
