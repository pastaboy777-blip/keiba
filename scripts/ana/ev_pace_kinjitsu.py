# ペースの帯から「直近の日」「当日ここまで」の片寄りを引く案を3年分で測る（2027-01-01）。
# ★ 結果 ── どの場にも入れていない。船橋の C（N3 wA1.0 wB0.5）だけ線を通るが、--sorou か --kesu を付けると落ちる（読み方4通りのうち1通り）。
#   EVCACHE=<置き場> python3 scripts/ana/ev_pace_kinjitsu.py --ven 大井|川崎|船橋 [--re] [--kesu] [--sorou] [--zurasu]
# ★ ev_seido.py の prep・推定・先頭圏、ev_pace_kyori.py と同じ帯の式（ルール97＋PACE_DADJ）をそのまま使う。
# ★ 片寄り ＝ z −（実際 − その馬場の水準）。z は図と同じ水準（馬場なしの列は全馬場の水準）で出す。
#   --sorou で「C は A と B が両方そろった鞍だけ引く」（付けなければ、片方だけでも引く）。
#   --kesu で「実際の側も z と同じ水準で引く」（水準が消える）読み方。馬場ありの列はどちらでも同じ。
# ★ 案は測る前に決めた14通りだけ。A 直近N開催日（3/5・距離で分けない・その日より前だけ）の中央値×w（0.5/1.0）、
#   B その日の前の鞍（4鞍以上あるとき）の中央値×w、C z − wA×A − wB×B。B と C は 6R 以降だけで、いまの式も同じ鞍で測り直す。
# ★ 採る線 ── 4通り（前半/後半×馬場あり/なし）すべてで下がらない・平均 +1.5pt 以上・隣の値でも平均が上がる。
import sys, os, pickle, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_seido as S
import tenkai_zu as Z
E, VEN, a = S.E, S.VEN, sys.argv[1:]
KESU = '--kesu' in a
SOROU = '--sorou' in a
CELL = [('あり前', True, S.H1), ('あり後', True, S.H2), ('なし前', False, S.H1), ('なし後', False, S.H2)]


def load():
    c = os.path.join(S.SP, 'ev_kinjitsu_%s.pkl' % VEN)
    if os.path.exists(c) and '--re' not in a:
        return pickle.load(open(c, 'rb'))
    races = S.prep()
    ks = [r for r in E.load_all() if r['ven'] == VEN and r['day'] >= '20250601']   # prep と同じ並び。鞍番号を付ける
    assert len(ks) == len(races)
    for R, k in zip(races, ks):
        assert (R['day'], R['dist']) == (k['day'], k['dist'])
        R['R'] = int(k['R'])
    pickle.dump(races, open(c, 'wb'))
    return races


def junbi(races):
    """鞍ごとに z（馬場あり=True/なし=False）・片寄り b と、A（N=3,5）・B の中央値を付ける。見るのは前の日・前の鞍だけ"""
    day = collections.defaultdict(list)
    for R in races:
        R['_nf'], R['_e'] = S.nfront(R), S.est(R)
        lv = {u: E.lvl(VEN, R['dist'], R['baba'] if u else None) for u in (True, False)}
        R['ok'] = None not in (R['_e'], R['f3'], lv[True], lv[False])
        day[R['day']].append(R)
        if not R['ok']: continue
        g = R['_e'] - Z.PACE_K * min(R['_nf'], Z.PACE_CAP) - Z.PACE_DADJ.get((VEN, R['dist']), 0.0)
        R['z'] = {u: g - lv[u] for u in lv}; R['jitsu'] = R['f3'] - lv[True]
        R['b'] = {u: R['z'][u] - (R['f3'] - lv[u] if KESU else R['jitsu']) for u in lv}
    ds = sorted(day)
    for i, d in enumerate(ds):
        for R in day[d]:
            for u in (True, False):
                for N in (3, 5):
                    x = [q['b'][u] for p in ds[i - N:i] for q in day[p] if q['ok']] if i >= N else []
                    R['A', N, u] = st.median(x) if x else 0.0; R['nA', N, u] = bool(x)
                x = [q['b'][u] for q in day[d] if q['R'] < R['R'] and q['ok']]
                R['B', u] = st.median(x) if len(x) >= 4 else 0.0; R['nB', u] = len(x) >= 4
    return day, ds


def band(z): return 'h' if z < Z.PACE_H else 's' if z > Z.PACE_S else 'm'


def sc(races, ub, sel, w):
    """w ＝（N, wA, wB）"""
    ok = n = 0
    for R in races:
        if not R['ok'] or not sel(R): continue
        A, B = R['A', w[0], ub], R['B', ub]
        if SOROU and w[1] and w[2] and not (R['nA', w[0], ub] and R['nB', ub]): A = B = 0
        ok += band(R['z'][ub] - w[1] * A - w[2] * B) == S.pace_act(R); n += 1
    return ok, n


A_ = [(N, w, 0) for N in (3, 5) for w in (.5, 1.)]
B_ = [(3, 0, w) for w in (.5, 1.)]
C_ = [(N, u, w) for N in (3, 5) for u in (.5, 1.) for w in (.5, 1.)]
P = lambda r: 100 * r[0] / r[1]


def hakaru(races):
    """案 → (4通り, いまとの差4つ, 線を通ったか)"""
    late = [R for R in races if R['R'] >= 6]; o = {}
    for L, rs in ((A_, races), (B_, late), (C_, late)):
        b = [P(sc(rs, ub, sel, (3, 0, 0))) for _, ub, sel in CELL]
        D = {w: [P(sc(rs, ub, sel, w)) for _, ub, sel in CELL] for w in L}
        df = {w: [x - y for x, y in zip(D[w], b)] for w in L}
        for w in L:
            tonari = [q for q in L if sum(x != y for x, y in zip(w, q)) == 1]      # N・wA・wB のどれか1つだけ違う案
            o[w] = D[w], df[w], min(df[w]) >= 0 and st.mean(df[w]) >= 1.5 and all(st.mean(df[q]) > 0 for q in tonari)
    return o


def zurasu(races, day, ds):
    """偶然で通る割合：引く値だけを k 日ずらした別の日のものに差し替え、14通りのどれかが線を通る回数を数える"""
    key = [('A', N, u) for N in (3, 5) for u in (True, False)] + [('B', u) for u in (True, False)]
    org = {(R['day'], R['R']): {k: R[k] for k in key} for R in races}; n = hit = 0
    for k in range(10, len(ds) - 10):
        for i, d in enumerate(ds):
            src = ds[(i + k) % len(ds)]
            for R in day[d]:
                R.update(org.get((src, R['R'])) or org[src, day[src][-1]['R']])
        hit += any(v[2] for v in hakaru(races).values()); n += 1
    print('引く値を別の日のものにずらしても、14通りのどれかが通った %d/%d' % (hit, n))


def corr(x, y):
    mx, my = st.mean(x), st.mean(y)
    return sum((p - mx) * (q - my) for p, q in zip(x, y)) / (sum((p - mx) ** 2 for p in x) * sum((q - my) ** 2 for q in y)) ** .5


def main():
    races = load(); day, ds = junbi(races)
    print('\n==', VEN, len(races), '鞍', len(ds), '日', ds[0], '〜', ds[-1], '（水準を消す）' if KESU else '', '（そろった鞍だけ）' if SOROU else '')
    for nm, rs in (('全鞍', races), ('6R以降', [R for R in races if R['R'] >= 6])):
        b = [sc(rs, ub, sel, (3, 0, 0)) for _, ub, sel in CELL]
        print('いま %-7s' % nm, ' '.join('%s %5.1f' % (c[0], P(x)) for c, x in zip(CELL, b)), ' 平均 %.1f  鞍' % st.mean(map(P, b)), [x[1] for x in b])
    for (N, u, w), (r, df, ok) in hakaru(races).items():
        lab = 'B wB%.1f' % w if not u else 'A N%d wA%.1f' % (N, u) if not w else 'C N%d wA%.1f wB%.1f' % (N, u, w)
        print('%s %-18s' % ('◎' if ok else '　', lab), ' '.join('%5.1f(%+.1f)' % q for q in zip(r, df)), ' 平均 %+.2f' % st.mean(df))
    # 片寄りのどちら側が日をまたいで続くか（日ごとの中央値。推定側＝z、馬場側＝実際−水準。馬場あり）
    g = {}
    for d in ds:
        q = [R for R in day[d] if R['ok']]
        if len(q) >= 6: g[d] = [st.median(f(R) for R in q) for f in (lambda R: R['b'][True], lambda R: R['z'][True], lambda R: R['jitsu'])]
    k = sorted(g)
    for j, nm in enumerate(('片寄り', '推定側', '馬場側')):
        v = [g[d][j] for d in k]
        print('日ごとの%s 中央値%+.2f ばらつき%.2f  前3日の平均との相関 %.2f' % (nm, st.median(v), st.pstdev(v), corr([st.mean(v[i - 3:i]) for i in range(3, len(v))], v[3:])))
    if '--zurasu' in a: zurasu(races, day, ds)


if __name__ == '__main__': main()
