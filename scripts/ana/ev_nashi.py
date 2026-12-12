# 過去走0本の馬の置き方を3年分で試す（CLAUDE.md ルール117の★・ルール22）。
#   python3 scripts/ana/ev_nashi.py [--ven 船橋|大井] [--only K12|3]
#   python3 scripts/ana/ev_nashi.py --ven 船橋|大井 --coef   # 本番の係数を nashi_coef.json に書く（tenkai_zu.py の VEN_NASHI が読む）
#   python3 scripts/ana/ev_nashi.py --ven 川崎 --coef --coef-out nashi_coef_kawa.json   # 川崎（2026-12-12）は別のファイルに
#   K … 0本の馬のずれの内訳／1 … スタートの図の案／2 … 直線の図の案／3 … 枠＋騎手の傾きの山と鞍ごとの対の t
# ★ 結果（2026-12-12・notes/live/zure_funa_202612.md）── 2場×2図×15通り＝60通り。
#   「平均＋枠＋騎手（反対の半分で回帰）」が4つ（船橋/大井×スタート/直線）とも4通りを通った。
#   山は 大井の2図・船橋の直線では 傾き×0.25〜1.25 で通り、船橋のスタートだけ ×1.0 の孤立した点（となりは人気なし前半の先頭 −1鞍）。
#   効き目はほぼ人気なし（前日）の図だけ。tenkai_zu.py は変えていない（検証だけ）。
# ★ 鞍・過去走・式は ev_zure2.py と同じ（2025/06〜・馬番順でリークなし・基準はいまの図の式＝ルール116まで）。
#   いまの図では、過去走0本の馬は 人気なし → 鞍の中央（その鞍の他の馬の値の中央値。全頭0本なら0.5＝馬番順）、
#   人気あり → 人気の目安（k/(0+k)=1 なので人気の目安そのもの）。
# ★ 評価の「過去走0本」は南関の harvest に過去走が無い馬。他地区からの転入馬や、2025年の川崎・浦和の走しか無い馬も入る
#   （本番の出馬表は他地区の走も持っているので、本番の「過去走なし」は主に新馬）。新馬戦の代わりは「鞍の全頭が0本」。
#   クラス・年齢は harvest に無いので使えない。調教も3年分に無いので使わない。
# ★ クロスフィット ── 前半(2025/06〜2026/01)の鞍には後半で出した値を、後半の鞍には前半で出した値を使う。
#   騎手の最初の角の平均（h['jk1']）は ev_zure.prep() で「その日より前の日」の直近150騎乗（30騎乗以上）から出してある。
# ★ 案は2つの使い方で測る
#   「人気なしだけ」── 人気なしの図の0本の馬だけ置き換える（人気ありのセルは基準と同じ値になる）
#   「人気ありにも」── 人気ありでも、置いた値を1走ぶん（n0=1）として人気の目安へ寄せる： (v + k·目安)/(1 + k)
# ★ 採る条件（ルール107・109・114・116と同じ）── その場・その図で「前半／後半 × 人気あり／なし」の4通りとも
#   全体のずれが小さく先頭の的中が下がらない。「人気なしだけ」は人気ありのセルが変わらないので、
#   人気なし2セルで ずれ↓・先頭↓なし、人気あり2セルで同じ を「人気なしだけなら通る」（△）と分けて書く。
import sys, os, pickle, statistics as st, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_zure as Z
import ev_zure2 as Z2

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
ONLY = a[a.index('--only') + 1] if '--only' in a else 'K12'
SP = os.environ.get('EVCACHE', '/tmp')
Z.VEN = VEN; Z2.VEN = VEN
H1, H2, CELLS = Z.H1, Z.H2, Z.CELLS


def zero(h): return not h['P']


def allzero(R): return all(zero(h) for h in R['H'])


def dband(d): return 'S' if d <= 1200 else 'M' if d <= 1600 else 'L'


def nband(n): return 's' if n <= 10 else 'm' if n <= 13 else 'l'


def feats(h, R):
    """0本の馬の手がかり（出馬表で事前にわかるもの）。"""
    return dict(w=(h['waku'] - 4.5) / 7.0, j=(h['jk1'] - 0.5) if h['jk1'] is not None else 0.0,
                jn=1.0 if h['jk1'] is not None else 0.0, az=1.0 if allzero(R) else 0.0)


def chart(R, choku, vs, cc, nin_on, c):
    """ev_zure2.chart と同じ。c が過去走0本の馬の置き方を差し替える。"""
    ps = {}
    cc = dict(cc, _non=nin_on)
    f0 = c.get('f')               # f(h, R, choku) → 値（None なら今までどおり）
    both = c.get('both')          # 人気ありにも n0 で混ぜる
    for h in R['H']:
        p, n = Z2.pos(h, R, choku, vs, cc)
        nin = h['nin'] if nin_on else None
        v = f0(h, R, choku) if (f0 and zero(h)) else None
        if p is not None and nin:
            k = Z2.kfor(h, R, choku, vs, cc); w = k / (n + k)
            p = (1 - w) * p + w * Z2.prior0(nin)
        elif p is None and nin:
            p = Z2.prior0(nin)
            if v is not None and both:
                k = Z2.kfor(h, R, choku, vs, cc)
                p = (both * v + k * Z2.prior0(nin)) / (both + k)
        elif p is None and v is not None:
            p = v
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u))


def evalc(races, choku, vs, c, nin_on, sel):
    key = 'a4' if choku else 'a1'
    cc = Z2.merge(choku, {})
    Er = N = hit = top2 = nr = 0; Ez = Nz = 0; Ea = Na = 0
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o = chart(R, choku, vs, cc, nin_on, c); n = len(o)
        az = allzero(R)
        for h in act:
            e = abs(o.index(h['ub']) / (n - 1) - h[key])
            Er += e; N += 1
            if zero(h):
                Ez += e; Nz += 1
                if az: Ea += e; Na += 1
        hit += o[0] == lead; top2 += lead in o[:2]; nr += 1
    return dict(e=Er / N, hit=100 * hit / nr, top2=100 * top2 / nr, nr=nr,
                ez=Ez / Nz if Nz else None, nz=Nz, ea=Ea / Na if Na else None, na=Na)


# ── クロスフィットの表（反対の半分で出す）
def xtab(races, choku, keyf, minn=30):
    """0本の馬の実際の位置の平均を keyf(h,R) ごとに。返り値 [前半で出した表, 後半で出した表]。"""
    key = 'a4' if choku else 'a1'
    out = []
    for sel in (H1, H2):
        d = collections.defaultdict(list)
        for R in races:
            if not sel(R): continue
            if len([h for h in R['H'] if h[key] is not None]) < 5: continue
            for h in R['H']:
                if zero(h) and h[key] is not None:
                    d[keyf(h, R)].append(h[key]); d['_all'].append(h[key])
        out.append({k: st.mean(v) for k, v in d.items() if len(v) >= minn})
    return out


def xreg(races, choku, cols):
    """0本の馬の実際の位置を 定数＋cols で最小二乗（半分ごと）。返り値 [前半の係数, 後半の係数]。"""
    key = 'a4' if choku else 'a1'
    out = []
    for sel in (H1, H2):
        X, Y = [], []
        for R in races:
            if not sel(R): continue
            if len([h for h in R['H'] if h[key] is not None]) < 5: continue
            for h in R['H']:
                if zero(h) and h[key] is not None:
                    f = feats(h, R)
                    X.append([1.0] + [f[c_] for c_ in cols]); Y.append(h[key])
        b, *_ = np.linalg.lstsq(np.array(X), np.array(Y), rcond=None)
        out.append(b)
    return out


def fitall(races, choku, cols):
    """本番用 ── 評価の鞍すべて（2025/06〜・両半分）で xreg と同じ回帰。"""
    key = 'a4' if choku else 'a1'
    X, Y = [], []
    for R in races:
        if len([h for h in R['H'] if h[key] is not None]) < 5: continue
        for h in R['H']:
            if zero(h) and h[key] is not None:
                f = feats(h, R)
                X.append([1.0] + [f[c_] for c_ in cols]); Y.append(h[key])
    b, *_ = np.linalg.lstsq(np.array(X), np.array(Y), rcond=None)
    return [round(float(x), 6) for x in b], len(Y)


def opp(R): return 1 if H1(R) else 0      # 前半の鞍には後半（[1]）の表を使う


def V_tab(races, keyf, scale=1.0):
    T = {ch: xtab(races, ch, keyf) for ch in (False, True)}

    def f(h, R, ch):
        t = T[ch][opp(R)]
        v = t.get(keyf(h, R), t['_all'])
        return 0.5 + scale * (v - 0.5)
    return f, T


def V_reg(races, cols, scale=1.0):
    B = {ch: xreg(races, ch, cols) for ch in (False, True)}

    def f(h, R, ch):
        b = B[ch][opp(R)]; ft = feats(h, R)
        return b[0] + scale * sum(bb * ft[c_] for bb, c_ in zip(b[1:], cols))
    return f, B


def V_fix(base, bw=0.0, bj=0.0):
    def f(h, R, ch):
        ft = feats(h, R)
        return base + bw * ft['w'] + bj * ft['j']
    return f


def kakunin(races, vs):
    print('\n== %s 過去走0本の馬（いまの図の式）── ずれ ±標準誤差／符号つき（＋＝図が後ろすぎ）／実際の平均位置' % VEN)
    for nin_on in (True, False):
        for choku in (False, True):
            key = 'a4' if choku else 'a1'
            cc = Z2.merge(choku, {})
            G = collections.defaultdict(list)
            for R in races:
                act = [h for h in R['H'] if h[key] is not None]
                if len(act) < 5: continue
                o = chart(R, choku, vs, cc, nin_on, {}); n = len(o)
                half = '後半' if H2(R) else '前半'
                az = '全頭0本(新馬戦の代わり)' if allzero(R) else '他に過去走ありの馬がいる鞍'
                for h in act:
                    if not zero(h): continue
                    f = o.index(h['ub']) / (n - 1)
                    x = (abs(f - h[key]), f - h[key], h[key])
                    for g in ('0本 全体', '0本 ' + half, '0本 ' + az, '0本 %s %s' % (az, half),
                              '0本 枠%d' % h['waku'], '0本 距離%s' % dband(R['dist']),
                              '0本 騎手%s' % ('なし' if h['jk1'] is None else '前' if h['jk1'] < .45 else '後' if h['jk1'] > .55 else '中')):
                        G[g].append(x)
            print('-- 人気%s %s' % ('あり' if nin_on else 'なし', '直線' if choku else 'スタート'))
            for kk in sorted(G):
                xs = G[kk]
                if len(xs) < 30: continue
                es = [x[0] for x in xs]
                print('   %-30s n=%5d ずれ %.4f ±%.4f 符号つき %+.4f 実際の平均 %.3f' % (
                    kk, len(xs), st.mean(es), st.pstdev(es) / len(es) ** .5, st.mean(x[1] for x in xs), st.mean(x[2] for x in xs)))


def fmt(r, b):
    return '%+.4f/%+.1f/%+.1f[%+.4f・全頭0本%+.4f]' % (r['e'] - b['e'], r['hit'] - b['hit'], r['top2'] - b['top2'], r['ez'] - b['ez'],
                                                  (r['ea'] or 0) - (b['ea'] or 0))


def paired_t(races, choku, vs, c, nin_on, sel):
    """鞍ごとの全体のずれの差（案 − 基準）の t。"""
    key = 'a4' if choku else 'a1'
    cc = Z2.merge(choku, {})
    ds = []
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        o0 = chart(R, choku, vs, cc, nin_on, {}); o1 = chart(R, choku, vs, cc, nin_on, c); n = len(o0)
        e0 = st.mean(abs(o0.index(h['ub']) / (n - 1) - h[key]) for h in act)
        e1 = st.mean(abs(o1.index(h['ub']) / (n - 1) - h[key]) for h in act)
        ds.append(e1 - e0)
    sd = st.pstdev(ds)
    return st.mean(ds) / (sd / len(ds) ** .5) if sd else 0.0


def run(races, choku, variants, vs):
    nm = '直線' if choku else 'スタート'
    base = {l: evalc(races, choku, vs, {}, nin, sel) for nin, sel, l in CELLS}
    print('\n== %s %s の図 ── 差は 全体のずれ/先頭/前2頭[0本の馬のずれ]' % (VEN, nm))
    print('   基準: ' + '  '.join('%s %.4f/%.1f/%.1f[0本 %.4f n%d・全頭0本 %.4f n%d]' % (
        l, b['e'], b['hit'], b['top2'], b['ez'], b['nz'], b['ea'] or 0, b['na']) for l, b in ((l, base[l]) for _, _, l in CELLS)))
    out = []
    for lab, c in variants:
        res = {l: evalc(races, choku, vs, c, nin, sel) for nin, sel, l in CELLS}
        better = {l: res[l]['e'] < base[l]['e'] and res[l]['hit'] >= base[l]['hit'] for l in res}
        same = {l: res[l]['e'] == base[l]['e'] and res[l]['hit'] == base[l]['hit'] for l in res}
        ok = all(better.values())
        tri = (not ok) and all(better[l] or (same[l] and l.startswith('人気あり')) for l in res) and \
            all(better[l] for l in res if l.startswith('人気なし'))
        mark = '◎' if ok else ('△' if tri else '　')
        print('%s %-42s %s' % (mark, lab, '  '.join(fmt(res[l], base[l]) for _, _, l in CELLS)))
        out.append((lab, mark, res))
    return base, out


if __name__ == '__main__':
    cache = os.path.join(SP, 'ev_zure_%s.pkl' % VEN)
    races = pickle.load(open(cache, 'rb')) if os.path.exists(cache) else Z.prep()
    vs = Z.VS[VEN]
    print(VEN, len(races), '鞍')
    if '--coef' in a:        # 本番の係数（案6・傾き×1.0）を nashi_coef.json に足す／書き換える
        import json
        fn = os.path.join(HERE, 'nashi_coef.json')
        if '--coef-out' in a:    # 2026-12-12 川崎は別のファイル（nashi_coef_kawa.json）に書く。nashi_coef.json は触らない
            fn = os.path.join(HERE, a[a.index('--coef-out') + 1])
        J = json.load(open(fn)) if os.path.exists(fn) else {}
        cols = ['w', 'j', 'jn', 'az']
        for choku in (False, True):
            b, n = fitall(races, choku, cols)
            J['%s|%s' % (VEN, '直線' if choku else 'スタート')] = dict(cols=['const'] + cols, b=b, n=n,
                                                                      days='%s-%s' % (races[0]['day'], races[-1]['day']))
            print('  %s %s n=%d b=%s' % (VEN, '直線' if choku else 'スタート', n, b))
        json.dump(J, open(fn, 'w'), ensure_ascii=False, indent=1, sort_keys=True)
        print('->', fn)
        sys.exit()
    if 'K' in ONLY:
        kakunin(races, vs)
    tot = {}
    if '3' in ONLY:          # 値の山（枠＋騎手の傾きの倍率）と、鞍ごとの対の t
        for choku in (False, True):
            V = []
            for sc in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5):
                f, _ = V_reg(races, ['w', 'j', 'jn', 'az'], scale=sc)
                V.append(('枠＋騎手 傾き×%.2f' % sc, dict(f=f)))
            for sc in (0.5, 1.0):
                f, _ = V_reg(races, ['j', 'jn', 'az'], scale=sc)
                V.append(('騎手だけ 傾き×%.2f' % sc, dict(f=f)))
            base, out = run(races, choku, V, vs)
            for lab, mark, res in out:
                print('   t %-24s %s' % (lab, '  '.join('%s %+.1f' % (l, paired_t(races, choku, vs, dict(V)[lab], nin, sel))
                                                       for nin, sel, l in CELLS)))
        sys.exit()
    for choku in (False, True):
        if ('1' if not choku else '2') not in ONLY: continue
        V = []
        # 1 実際の平均（反対の半分）
        f, T = V_tab(races, lambda h, R: '_')
        print('  %s 0本の平均（前半で出した値／後半で出した値）: %.3f / %.3f' % ('直線' if choku else 'スタート', T[choku][0]['_all'], T[choku][1]['_all']))
        V.append(('平均位置（クロスフィット）', dict(f=f)))
        # 2 全頭0本の鞍かどうか × 距離帯 × 頭数帯
        f, T = V_tab(races, lambda h, R: (allzero(R), dband(R['dist'])))
        V.append(('平均 × 全頭0本か × 距離帯', dict(f=f)))
        f, T = V_tab(races, lambda h, R: (allzero(R), dband(R['dist']), nband(len(R['H']))))
        V.append(('平均 × 全頭0本か × 距離帯 × 頭数帯', dict(f=f)))
        # 3 枠（回帰・反対の半分）
        f, B = V_reg(races, ['w', 'az'])
        print('  %s 枠の回帰 前半/後半: %s / %s' % ('直線' if choku else 'スタート', np.round(B[choku][0], 3), np.round(B[choku][1], 3)))
        V.append(('平均＋枠（回帰）', dict(f=f)))
        # 4 騎手（回帰）
        f, B = V_reg(races, ['j', 'jn', 'az'])
        print('  %s 騎手の回帰 前半/後半: %s / %s' % ('直線' if choku else 'スタート', np.round(B[choku][0], 3), np.round(B[choku][1], 3)))
        V.append(('平均＋騎手（回帰）', dict(f=f)))
        # 5 枠＋騎手（回帰）と、その値の山
        f, B = V_reg(races, ['w', 'j', 'jn', 'az'])
        print('  %s 枠＋騎手の回帰 前半/後半: %s / %s' % ('直線' if choku else 'スタート', np.round(B[choku][0], 3), np.round(B[choku][1], 3)))
        V.append(('平均＋枠＋騎手（回帰）', dict(f=f)))
        for s in (0.5, 1.5):
            f, _ = V_reg(races, ['w', 'j', 'jn', 'az'], scale=s)
            V.append(('平均＋枠＋騎手（回帰）傾き×%.1f' % s, dict(f=f)))
        # 6 固定の値（クロスフィットを使わない）
        V.append(('固定 0.5＋枠0.15＋騎手0.5', dict(f=V_fix(0.5, .15, .5))))
        # 7 人気ありにも（n0=1）
        f, _ = V_reg(races, ['w', 'j', 'jn', 'az'])
        V.append(('平均＋枠＋騎手（回帰）人気ありにも n0=1', dict(f=f, both=1.0)))
        f, _ = V_reg(races, ['w', 'j', 'jn', 'az'])
        V.append(('平均＋枠＋騎手（回帰）人気ありにも n0=0.5', dict(f=f, both=0.5)))
        tot[choku] = run(races, choku, V, vs)
    print('\n試した数:', {('直線' if k else 'スタート'): len(v[1]) for k, v in tot.items()},
          ' ◎:', {('直線' if k else 'スタート'): [x[0] for x in v[1] if x[1] == '◎'] for k, v in tot.items()},
          ' △:', {('直線' if k else 'スタート'): [x[0] for x in v[1] if x[1] == '△'] for k, v in tot.items()})
