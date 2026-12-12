# 川崎3年分（harvest_kawa3y）で隊列図の式を測り直す（2026-12-12）。
#   python3 scripts/ana/ev_kawa.py [--re] [--only B|1..8|X]
# ★ 川崎は tenkai_zu.py の場別の表（VEN_START・VEN_KINSEI・VEN_OTHER・VEN_PZ・VEN_MAP・VEN_JKMID・VEN_NASHI・VEN_IPPON）に
#   入っていない＝共通の式。その基準の数字を出し、大井・船橋で入れた場別の項を1つずつ川崎に足して比べる。
#     1 … ルール107  スタートの図 smx（最初の角と4角の比）・k1（人気へ寄せる k）
#     2 … ルール109  スタートの図 大敗した走の重み
#     3 … ルール114① スタートの図 地点の違う走を重み w で混ぜる
#     4 … ルール114② 直線の図 過去走の流れ（前3F − 水準）
#     5 … ルール116① スタートの図 同じ地点が無い馬は他地点の角で代用（back／mix4）
#     6 … ルール116② 中団の馬に騎手の最初の角の平均
#     7 … ルール121  人気なしの過去走0本を 平均＋枠＋騎手（反対の半分で回帰）
#     8 … ルール122  人気なしで1本の走から位置を出す馬を 平均＋枠＋騎手へ寄せる
#     X … 通ったものを合わせた形
# ★ 鞍・過去走・式は ev_zure.py / ev_zure2.py / ev_zure3.py / ev_nashi.py と同じ（2025/06〜・馬番順でリークなし・
#   過去走はその日より前の5走）。--ven 川崎 のときだけ ev_ven.load_all が harvest_kawa3y を足す。
# ★ 採る条件（ルール107・109・114・116と同じ）── その図で「前半／後半 × 人気あり／なし」の4通りとも全体のずれが小さく、
#   先頭の的中が下がらない（◎）。人気なしだけに効く案（7・8）は、人気ありのセルが同じなら △（人気なしだけなら通る）。
#   となりの値で落ちる孤立した点は入れない。
# ★ 結果（2026-12-12・川崎 2025/06〜 1,151鞍＝前半504・後半647）── 1回目36通り＋となりの値4通り＋合わせた形3通り＝43通り。
#   通った（tenkai_zu.py の KAWA3Y・戻す口 --kawa3y-old）── 3 地点違い w0.2〜0.6（0.4 を採用）／5 back 代用の馬だけ／
#   6 スタートの図の中団騎手 w0.1〜0.2（0.15 を採用。0.3 で先頭↓）／7 直線の図の0本 ×0.5〜1.5（×1.0。係数は nashi_coef_kawa.json）。
#   通らなかった ── 1（smx/k1）・2（大敗）・4（流れ。0.04 だけ通る孤立点）・6 直線・7 スタート（×1.0 だけの孤立点）・8。
import sys, os, pickle, statistics as st
if '--ven' not in sys.argv:
    sys.argv += ['--ven', '川崎']
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_ven as E
import ev_zure as Z
import ev_zure2 as Z2
import ev_nashi as NS

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1]
ONLY = a[a.index('--only') + 1] if '--only' in a else 'B12345678'   # Y（となりの値）・X（合わせた形）は --only で
SP = os.environ.get('EVCACHE', '/tmp')
Z.VEN = Z2.VEN = NS.VEN = VEN
H1, H2, CELLS = Z.H1, Z.H2, Z.CELLS
COLS = ['w', 'j', 'jn', 'az']


def chart(R, choku, vs, c, nin_on):
    """ev_zure3.chart と同じ（川崎は VEN_NASHI に無いので、案7・8が無ければ 0本の馬は鞍の中央）。"""
    cc = dict(c.get('cc') or {}, _non=nin_on)
    nf, ipn = c.get('nashi'), c.get('ippon')
    ps = {}
    for h in R['H']:
        p, n = Z2.pos(h, R, choku, vs, cc)
        nin = h['nin'] if nin_on else None
        if p is not None and ipn and not nin and n == 1:
            w = ipn[0] / (1.0 + ipn[0])
            p = (1 - w) * p + w * ipn[1](h, R, choku, False)
        if p is not None and nin:
            k = Z2.kfor(h, R, choku, vs, cc); w = k / (n + k)
            p = (1 - w) * p + w * Z2.prior0(nin)
        elif p is None and nin:
            p = Z2.prior0(nin)
        elif p is None and nf:
            p = nf(h, R, choku, True)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u))


def evalc(races, choku, vs, c, nin_on, sel):
    key = 'a4' if choku else 'a1'
    Er = N = hit = top2 = nr = 0
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o = chart(R, choku, vs, c, nin_on); n = len(o)
        for h in act:
            Er += abs(o.index(h['ub']) / (n - 1) - h[key]); N += 1
        hit += o[0] == lead; top2 += lead in o[:2]; nr += 1
    return dict(e=Er / N, hit=100 * hit / nr, top2=100 * top2 / nr, nr=nr)


def paired_t(races, choku, vs0, c0, vs1, c1, nin_on, sel):
    key = 'a4' if choku else 'a1'
    ds = []
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        o0 = chart(R, choku, vs0, c0, nin_on); o1 = chart(R, choku, vs1, c1, nin_on); n = len(o0)
        ds.append(st.mean(abs(o1.index(h['ub']) / (n - 1) - h[key]) - abs(o0.index(h['ub']) / (n - 1) - h[key]) for h in act))
    sd = st.pstdev(ds)
    return st.mean(ds) / (sd / len(ds) ** .5) if sd else 0.0


def nashi_fn(races, scale=1.0):
    """平均＋枠＋騎手（反対の半分で回帰）。az=False なら全頭0本の項を足さない（案8の寄せ先）。"""
    B = {ch: NS.xreg(races, ch, COLS) for ch in (False, True)}

    def f(h, R, ch, az):
        b = B[ch][NS.opp(R)]; ft = NS.feats(h, R)
        v = b[0] + scale * sum(bb * ft[c_] for bb, c_ in zip(b[1:], COLS) if c_ != 'az')
        if az: v += b[COLS.index('az') + 1] * ft['az']
        return v
    return f, B


def run(races, choku, variants, vs0, c0=None, title=''):
    c0 = c0 or {}
    base = {l: evalc(races, choku, vs0, c0, nin, sel) for nin, sel, l in CELLS}
    nm = '直線' if choku else 'スタート'
    print('\n== %s %s の図 %s ── 差は 全体のずれ/先頭/前2頭' % (VEN, nm, title))
    print('   基準: ' + '  '.join('%s %.4f/%.1f/%.1f' % (l, base[l]['e'], base[l]['hit'], base[l]['top2'])
                                  for _, _, l in CELLS))
    out = []
    for lab, vs1, c1 in variants:
        res = {l: evalc(races, choku, vs1, c1, nin, sel) for nin, sel, l in CELLS}
        better = {l: res[l]['e'] < base[l]['e'] and res[l]['hit'] >= base[l]['hit'] for l in res}
        same = {l: abs(res[l]['e'] - base[l]['e']) < 1e-12 and res[l]['hit'] == base[l]['hit'] for l in res}
        ok = all(better.values())
        tri = (not ok) and all(better[l] for l in res if l.startswith('人気なし')) and \
            all(better[l] or same[l] for l in res if l.startswith('人気あり'))
        okz = all(res[l]['e'] < base[l]['e'] for l in res)
        mark = '◎' if ok else '△' if tri else '○' if okz else '　'
        ts = ''
        if mark in '◎△':
            ts = '  t ' + ' '.join('%+.1f' % paired_t(races, choku, vs0, c0, vs1, c1, nin, sel) for nin, sel, _ in CELLS)
        print('%s %-34s %s%s' % (mark, lab, '  '.join('%+.4f/%+.1f/%+.1f' % (
            res[l]['e'] - base[l]['e'], res[l]['hit'] - base[l]['hit'], res[l]['top2'] - base[l]['top2'])
            for _, _, l in CELLS), ts))
        out.append((lab, mark))
    return base, out


if __name__ == '__main__':
    cache = os.path.join(SP, 'ev_zure_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = Z.prep(); pickle.dump(races, open(cache, 'wb'))
    V0 = dict(Z.VS[VEN])
    print(VEN, len(races), '鞍', races[0]['day'], '…', races[-1]['day'],
          ' 前半', sum(1 for R in races if H1(R)), ' 後半', sum(1 for R in races if H2(R)))
    tot = {}
    if 'B' in ONLY:
        for choku in (False, True):
            print('\n== 基準（いまの既定の式・川崎は共通の式） %s' % ('直線' if choku else 'スタート'))
            for nin, sel, l in CELLS:
                r = evalc(races, choku, V0, {}, nin, sel)
                print('   %s ずれ %.4f 先頭 %.1f%% 前2頭 %.1f%% (%d鞍)' % (l, r['e'], r['hit'], r['top2'], r['nr']))

    def vs_(**kw): d = dict(V0); d.update(kw); return d
    if '1' in ONLY:
        V = [('smx0.8 k1 1.0（船橋の値）', vs_(smx=0.8, k1=1.0), {}),
             ('smx0.9', vs_(smx=0.9), {}), ('smx0.8', vs_(smx=0.8), {}), ('smx0.7', vs_(smx=0.7), {}),
             ('k1 1.0', vs_(k1=1.0), {}), ('k1 2.0', vs_(k1=2.0), {})]
        tot['1 スタート'] = run(races, False, V, V0, title='ルール107')[1]
    if '2' in ONLY:
        V = [('大敗 q0.6 a0.7（大井の値）', vs_(kin=(0.6, 0.7)), {}), ('大敗 q0.6 a0.5', vs_(kin=(0.6, 0.5)), {}),
             ('大敗 q0.5 a0.7', vs_(kin=(0.5, 0.7)), {}), ('大敗 q0.7 a0.7', vs_(kin=(0.7, 0.7)), {})]
        tot['2 スタート'] = run(races, False, V, V0, title='ルール109')[1]
    if '3' in ONLY:
        V = [('地点違い w%.1f' % w, vs_(other=w), {}) for w in (0.2, 0.4, 0.6)]
        tot['3 スタート'] = run(races, False, V, V0, title='ルール114①')[1]
    if '4' in ONLY:
        V = [('流れ b%.2f' % b, vs_(pz=b), {}) for b in (0.02, 0.04, 0.06)]
        tot['4 直線'] = run(races, True, V, V0, title='ルール114②')[1]
    if '5' in ONLY:
        V = [('他地点の角 back 代用の馬だけ', V0, dict(cc=dict(map=('back', 1.0, 'daiyo')))),
             ('他地点の角 mix4 代用の馬だけ', V0, dict(cc=dict(map=('mix4', 1.0, 'daiyo'))))]
        tot['5 スタート'] = run(races, False, V, V0, title='ルール116①')[1]
    if '6' in ONLY:
        for choku in (False, True):
            V = [('中団 騎手 w%.1f' % w, V0, dict(cc=dict(mid=('jk', w, .4, .7)))) for w in (0.2, 0.3, 0.4)]
            tot['6 ' + ('直線' if choku else 'スタート')] = run(races, choku, V, V0, title='ルール116②')[1]
    if '7' in ONLY or '8' in ONLY:
        fs = {sc: nashi_fn(races, sc) for sc in (0.5, 1.0, 1.5)}
        for ch in (False, True):
            print('  %s 0本の回帰（const w j jn az）前半で出した値 %s／後半 %s' % (
                '直線' if ch else 'スタート', [round(float(x), 3) for x in fs[1.0][1][ch][0]],
                [round(float(x), 3) for x in fs[1.0][1][ch][1]]))
        if '7' in ONLY:
            for choku in (False, True):
                V = [('0本 平均＋枠＋騎手 傾き×%.1f' % sc, V0, dict(nashi=fs[sc][0])) for sc in (0.5, 1.0, 1.5)]
                tot['7 ' + ('直線' if choku else 'スタート')] = run(races, choku, V, V0, title='ルール121')[1]
        if '8' in ONLY:
            for choku in (False, True):
                V = [('1本 → 平均＋枠＋騎手 kn%.1f' % kn, V0, dict(ippon=(kn, fs[1.0][0]))) for kn in (0.5, 1.0, 1.5)]
                tot['8 ' + ('直線' if choku else 'スタート')] = run(races, choku, V, V0, title='ルール122')[1]
    if 'Y' in ONLY:       # 2回目 ── 1回目で ◎ が1点だけだった案（4・6スタート）のとなりの値
        V = [('流れ b%.2f' % b, vs_(pz=b), {}) for b in (0.03, 0.05)]
        tot['Y4 直線'] = run(races, True, V, V0, title='ルール114② となりの値')[1]
        V = [('中団 騎手 w%.2f' % w, V0, dict(cc=dict(mid=('jk', w, .4, .7)))) for w in (0.1, 0.15)]
        tot['Y6 スタート'] = run(races, False, V, V0, title='ルール116② となりの値')[1]
    if 'X' in ONLY:       # 通ったものを合わせた形（1回目の結果から）
        fs = nashi_fn(races, 1.0)[0]
        S1 = vs_(other=0.4)
        V = [('地点違い0.4＋他地点の角 back', S1, dict(cc=dict(map=('back', 1.0, 'daiyo')))),
             ('地点違い0.4＋他地点の角 back＋中団騎手0.15', S1, dict(cc=dict(map=('back', 1.0, 'daiyo'), mid=('jk', .15, .4, .7))))]
        tot['X スタート'] = run(races, False, V, V0, title='合わせた形')[1]
        V = [('0本 ×1.0（直線）', V0, dict(nashi=fs)),
             ('0本 ×1.0＋流れ0.04', vs_(pz=0.04), dict(nashi=fs))]
        tot['X 直線'] = run(races, True, V, V0, title='合わせた形')[1]
    if tot:
        print('\n試した数と結果:')
        n = 0
        for k, out in tot.items():
            n += len(out)
            print('  %s: %d通り ◎=%s △=%s ○=%s' % (k, len(out), [x[0] for x in out if x[1] == '◎'],
                                                [x[0] for x in out if x[1] == '△'], [x[0] for x in out if x[1] == '○']))
        print('  計 %d通り' % n)
