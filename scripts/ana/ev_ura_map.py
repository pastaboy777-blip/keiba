# 浦和800mのスタートの図：地点の違う走を今日の地点に読み替える2案を3年分で測る（2027-01-01）。案は測る前に決めた2つだけ。
# ★ 結果 ── どちらも入れていない。164鞍のずれの平均は いま0.2264 → A 0.2293（4通りとも悪い）・B 0.2271（4通りのうち2つで悪い）。
#   EVCACHE=<置き場> python3 scripts/ana/ev_ura_map.py --ven 浦和 [--re] [--saigo]
# ★ いま … ルール138まで（同じ地点の走がある馬には地点の違う走の最初の角を読み替えずに0.4で混ぜる。無い馬は4角で代用）。
#   A … 同じ地点の走が無い馬だけ、地点の違う走の「最後から同じ番目の角」を使う（VEN_MAP。大井・川崎と同じ形。当てはめる係数は無い）
#   B … A ＋ 同じ地点の走がある馬に混ぜる走も同じ角に読み替える（重みは今の VEN_OTHER と同じ0.4）
# ★ 鞍・過去走は ev_zure.prep（2025/06〜・境 2026/02/01・その日より前の5走。2023/12〜2025/05 は過去走の材料）。
#   2024/06〜 まで広げた数は参考だけ（採否に使わない）。12/21〜25 は測定に入れず、--saigo のときだけ見る。
# ★ 採る線（動かさない）… ずれが4通りとも下がる・4通りの平均で2%以上小さくなる・1番目が実際に先頭の率の平均が下がらない。
# ★ 南関以外・JRA の過去走は入っていない（本番の図では JRA・他地区だけの馬は A でも「4角で代用」のまま）。
import sys, os, pickle, statistics as st
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_zure as Z
SP = os.environ.get('EVCACHE', '/tmp')
Z.VEN, KIRI = '浦和', '20261221'
VS = dict(smx=1.0, k1=1.5, kin=None, other=0.4, pz=None)
AN = [('A', dict(map=('back', 1.0, 'daiyo'))), ('B', dict(map=('back', 0.4, 'all')))]


def daiyo(h):                # 過去走はあるが、同じ地点の走が無い馬（いま4角で代用）
    return bool(h['P']) and not any(p['nt'] == h['nt'] and p['r1'] is not None for p in h['P'])


def score(rs, vs, c, nin):
    """鞍ごとに (ずれの合計, 頭数, 1番目が先頭か, 代用の馬のずれの合計, その頭数)。"""
    out = []
    for R in rs:
        act = [h for h in R['H'] if h['a1'] is not None]
        if len(act) < 5: continue
        o = Z.chart(R, False, vs, c, nin); n = len(o)
        e = {h['ub']: abs(o.index(h['ub']) / (n - 1) - h['a1']) for h in act}
        d = [e[h['ub']] for h in act if daiyo(h)]
        out.append((sum(e.values()), len(act), o[0] == min(act, key=lambda h: h['a1'])['ub'], sum(d), len(d)))
    return out


def agg(s):
    f = lambda i, j: sum(x[i] for x in s) / max(1, sum(x[j] for x in s))
    return f(0, 1), 100 * sum(x[2] for x in s) / len(s), f(3, 4), sum(x[4] for x in s)


def tval(s0, s1):
    d = [y[0] / y[1] - x[0] / x[1] for x, y in zip(s0, s1)]; sd = st.pstdev(d)
    return st.mean(d) / (sd / len(d) ** .5) if sd else 0.0


def hyo(ttl, rs, moto, ato):
    """moto・ato ＝ (名前, 式, 案)。4通りの表を出す。"""
    print('\n== %s' % ttl); D = []
    for nin, sel, l in Z.CELLS:
        q = [R for R in rs if sel(R)]
        if not q: continue
        x, y = score(q, moto[1], moto[2], nin), score(q, ato[1], ato[2], nin); u, v = agg(x), agg(y)
        D.append((u, v))
        print('%s %3d鞍 %s→%s ずれ %.4f→%.4f（%+.1f%% t%+.1f） 先頭 %.1f→%.1f%%（入れ替わり +%d/−%d） 代用の馬%d頭 %.3f→%.3f' % (
            l, len(x), moto[0], ato[0], u[0], v[0], 100 * (v[0] / u[0] - 1), tval(x, y), u[1], v[1],
            sum(b[2] and not a_[2] for a_, b in zip(x, y)), sum(a_[2] and not b[2] for a_, b in zip(x, y)), u[3], u[2], v[2]))
    z0, z1, s0, s1 = (st.mean(d[i][j] for d in D) for j in (0, 1) for i in (0, 1))
    ok = (all(d[1][0] < d[0][0] for d in D), z1 <= z0 * .98, s1 >= s0)
    print('平均 ずれ %.4f→%.4f（%+.1f%%） 先頭 %.1f→%.1f%%  線（全部下がる・2%%・先頭）%s' % (
        z0, z1, 100 * (z1 / z0 - 1), s0, s1, ''.join('○' if k else '×' for k in ok)))


def load(frm, re_):
    f = os.path.join(SP, 'ura_map_%s.pkl' % frm)
    if os.path.exists(f) and not re_: return pickle.load(open(f, 'rb'))
    import inspect                       # 始まりの日だけ替えて ev_zure.prep をそのまま使う
    g = dict(vars(Z)); exec(inspect.getsource(Z.prep).replace("'20250601'", repr(frm)), g)
    K0 = Z.K.load; r = g['prep'](); Z.K.load = K0
    pickle.dump(r, open(f, 'wb')); return r


if __name__ == '__main__':
    al = load('20250601', '--re' in sys.argv); ima = ('いま', VS, {})
    if '--saigo' in sys.argv:
        rs = [R for R in al if R['day'] >= KIRI and R['dist'] == 800]
        for nm, c in AN: hyo('12/21〜25 の800m（参考） %s' % nm, rs, ima, (nm, VS, c))
        sys.exit()
    rs = [R for R in al if R['day'] < KIRI]; r8 = [R for R in rs if R['dist'] == 800]
    for nm, c in AN: hyo('800m %s' % nm, r8, ima, (nm, VS, c))
    w8 = [R for R in load('20240601', '--re' in sys.argv) if R['day'] < KIRI and R['dist'] == 800]
    for nm, c in AN: hyo('参考 2024/06〜 の800m %s' % nm, w8, ima, (nm, VS, c))
    mae = ('混ぜない', dict(VS, other=None), {})
    hyo('ルール138 1300m以上', [R for R in rs if R['dist'] >= 1300], mae, ima)
