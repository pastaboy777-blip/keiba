# ずれ測定（zure_zu.py・ルール115）の上位条件のうち、ルール116で扱っていない3つを3年分で試す（CLAUDE.md ルール117）。
#   python3 scripts/ana/ev_zure2.py [--ven 船橋|大井] [--re] [--only K123]
# ★ 選んだ3条件（船橋 12/7〜12/10・いまの既定の図 b01d827 で回し直したランキングから）
#   1 … 直線の図の 4-6人気（144頭 0.262／全体 0.217）
#   2 … 直線の図の 1800m（42頭 0.264）
#   3 … スタートの図の 1500m（80頭 0.263／全体 0.224）
# ★ 鞍・過去走・式は ev_zure.py と同じ（2025/06〜・馬番順でリークなし）。基準は**いまの図の式**
#   （ルール116で入れた 大井スタートの VEN_MAP と 船橋直線の VEN_JKMID を含む）。案を1つずつ足して比べる。
# ★ 結果（ルール117）── K で再現したのは 1 だけ（2・3 は3年分では全体と同じ＝1開催だけの偏り。--only 2/3 は書いたが回していない）。
#   1 は船橋17通り・大井17通りで、4通りとも通ったものは0。tenkai_zu.py は変えていない。
# ★ 採る条件（ルール107・109・114・116と同じ）── その図で「前半／後半 × 人気あり／なし」の4通りとも、
#   ずれが小さく先頭の的中が下がらない。となりの値で落ちる孤立した点は入れない。
import sys, os, pickle, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ev_zure as Z
import tenkai as T

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '船橋'
ONLY = a[a.index('--only') + 1] if '--only' in a else 'K123'
SP = os.environ.get('EVCACHE', '/tmp')
Z.VEN = VEN

# いまの図（ルール116まで）
BASE = {'大井': {False: dict(map=('back', 1.0, 'daiyo')), True: {}},
        '川崎': {False: {}, True: {}},     # 川崎は共通の式（2026-12-12）
        '船橋': {False: {}, True: dict(mid=('jk', .3, .4, .7))}}

prior0 = Z.prior
H1, H2 = Z.H1, Z.H2
CELLS = Z.CELLS


def choku_pos(h, R, vs, c):
    P = h['P']
    r1 = [p for p in P if p['nt'] == h['nt'] and p['r1'] is not None]
    r4 = [p for p in P if p['r4'] is not None]
    dsel = c.get('dsel')
    on = (dsel is None) or (R['dist'] in dsel)
    if on and c.get('band4'):                    # 同じ距離帯の走だけで4角を出す（足りなければ全部）
        lo, hi = T.band(R['dist'])
        b4 = [p for p in r4 if lo <= p['dist'] <= hi]
        if len(b4) >= c['band4']: r4 = b4
        b1 = [p for p in r1 if lo <= p['dist'] <= hi]
        if len(b1) >= c['band4']: r1 = b1
    if on and c.get('long4'):                    # 1500m以上の走だけで4角を出す
        b4 = [p for p in r4 if p['dist'] >= 1500]
        if len(b4) >= c['long4']: r4 = b4
    if not r4 and not r1: return None, 0
    v4 = Z.wmean([p['r4'] for p in r4]) if r4 else None
    v1 = Z.wmean([p['r1'] for p in r1]) if r1 else None
    p = v4 if r4 else v1; n = len(r4) or len(r1)
    w4 = c['w4'] if (on and c.get('w4') is not None) else 0.7
    if r1: p = w4 * p + (1 - w4) * v1
    if on and c.get('c3') and r4:                # 4角の1つ前の角（3角）も混ぜる
        xs = [p_['rk'][-2] for p_ in r4 if len(p_.get('rk') or []) >= 2 and p_['rk'][-2] is not None]
        if xs: p = (1 - c['c3']) * p + c['c3'] * Z.wmean(xs)
    md = c.get('med')                            # (人気lo, 人気hi, w, 何走) 4角の中央値（直近 k 走）を混ぜる。人気なしの図では人気を見ない
    if md and r4 and len(r4) >= 3:
        nn = h['nin'] if c.get('_non') else None
        if md[0] == 0 or (nn and md[0] <= nn <= md[1]):
            xs = [p_['r4'] for p_ in r4][:md[3]]
            p = (1 - md[2]) * p + md[2] * st.median(xs)
    if vs['pz']:
        xs = [p_['pz'] for p_ in r4 if p_['pz'] is not None]
        if xs: p += vs['pz'] * Z.wmean(xs)
    return p, n


def start_pos(h, R, vs, c):
    dsel = c.get('dsel')
    on = (dsel is None) or (R['dist'] in dsel)
    vs2 = dict(vs)
    if on and c.get('smx') is not None: vs2['smx'] = c['smx']
    hh = h
    if on and c.get('band1'):                    # 同じ距離帯の走だけ（足りなければ全部）
        lo, hi = T.band(R['dist'])
        P2 = [p for p in h['P'] if lo <= p['dist'] <= hi]
        if len(P2) >= c['band1']: hh = dict(h, P=P2)
    p, n, info = Z.start_pos(hh, R, vs2, c)
    return p, n


def pos(h, R, choku, vs, c):
    p, n = (choku_pos if choku else start_pos)(h, R, vs, c)
    if p is None: return None, 0
    dsel = c.get('dsel')
    on = (dsel is None) or (R['dist'] in dsel)
    if h['dd'] is not None:
        kd = c['kd'] if (on and c.get('kd') is not None) else -0.05
        p += kd * h['dd'] / 400.0
    if not choku:
        kw = c['kwaku'] if (on and c.get('kwaku') is not None) else 0.06
        p += kw * (h['waku'] - 4.5) / 7.0
    m = c.get('mid')
    if m and m[2] <= p <= m[3] and h['jk1'] is not None:
        p += m[1] * (h['jk1'] - 0.5)
    if on and c.get('jk') and h['jk1'] is not None:   # 騎手の最初の角の平均を全馬に
        p += c['jk'] * (h['jk1'] - 0.5)
    return p, n


def kfor(h, R, choku, vs, c):
    k = 3.0 if choku else vs['k1']
    dsel = c.get('dsel')
    on = (dsel is None) or (R['dist'] in dsel)
    if on and c.get('k') is not None: k = c['k']
    kn = c.get('kn')                             # (人気lo, 人気hi, k) その人気帯だけ k を変える
    if kn and h['nin'] and kn[0] <= h['nin'] <= kn[1]: k = kn[2]
    return k


def chart(R, choku, vs, c, nin_on, val=False):
    ps = {}
    c = dict(c, _non=nin_on)
    pt = c.get('ptab')                           # 人気の目安を表で置き換える（反対の半分で出す）
    for h in R['H']:
        p, n = pos(h, R, choku, vs, c)
        nin = h['nin'] if nin_on else None
        if nin:
            pr = prior0(nin)
            if pt:
                t = pt[(choku, nin_on)][1 if H1(R) else 0]
                pr = t.get(min(int(nin), 12), pr)
        if p is not None and nin:
            k = kfor(h, R, choku, vs, c); w = k / (n + k)
            p = (1 - w) * p + w * pr
        elif p is None and nin:
            p = pr
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (p if p is not None else mid) for u, p in ps.items()}
    o = sorted(full, key=lambda u: (full[u], u))
    return (o, full) if val else o


def merge(choku, c):
    d = dict(BASE[VEN][choku]); d.update(c); return d


def evalc(races, choku, vs, c, nin_on, sel, sub=None):
    key = 'a4' if choku else 'a1'
    cc = merge(choku, c)
    Er = N = hit = nr = 0; Es = Ns = 0
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o = chart(R, choku, vs, cc, nin_on); n = len(o)
        for h in act:
            e = abs(o.index(h['ub']) / (n - 1) - h[key])
            Er += e; N += 1
            if sub and sub(h, R): Es += e; Ns += 1
        hit += o[0] == lead; nr += 1
    return Er / N, 100 * hit / nr, nr, (Es / Ns if Ns else None), Ns


def run(races, choku, variants, vs, sub=None, title=''):
    base = {lab: evalc(races, choku, vs, {}, nin, sel, sub) for nin, sel, lab in CELLS}
    nm = '直線' if choku else 'スタート'
    print('\n== %s %s の図 %s\n   基準: %s' % (VEN, nm, title, '  '.join(
        '%s %.4f/%.1f%%%s' % (l, base[l][0], base[l][1], (' [該当%.4f n%d]' % (base[l][3], base[l][4]) if base[l][3] is not None else ''))
        for _, _, l in CELLS)))
    passed = []
    for lab, c in variants:
        res = {l: evalc(races, choku, vs, c, nin, sel, sub) for nin, sel, l in CELLS}
        ok = all(res[l][0] < base[l][0] and res[l][1] >= base[l][1] for _, _, l in CELLS)
        okz = all(res[l][0] < base[l][0] for _, _, l in CELLS)
        print('%s %-40s %s' % ('◎' if ok else ('○' if okz else '　'), lab,
              '  '.join('%+.4f/%+.1f%s' % (res[l][0] - base[l][0], res[l][1] - base[l][1],
                        ('[%+.4f]' % (res[l][3] - base[l][3]) if res[l][3] is not None and base[l][3] is not None else ''))
                        for _, _, l in CELLS)))
        if ok: passed.append(lab)
    return len(variants), passed


def ninband(n):
    if not n: return '人気なし'
    return '1人気' if n == 1 else '2-3人気' if n <= 3 else '4-6人気' if n <= 6 else '7人気〜'


def kakunin(races, vs):
    print('\n== %s 条件の再現（いまの図の式）── ずれ ±標準誤差／でたらめなら／比／符号つき（＋＝図が後ろすぎ）' % VEN)
    for nin_on in (True, False):
        for choku in (False, True):
            key = 'a4' if choku else 'a1'
            G = collections.defaultdict(list)
            cc = merge(choku, {})
            for R in races:
                act = [h for h in R['H'] if h[key] is not None]
                if len(act) < 5: continue
                o = chart(R, choku, vs, cc, nin_on); n = len(o)
                half = '後' if H2(R) else '前'
                for h in act:
                    f = o.index(h['ub']) / (n - 1)
                    x = (abs(f - h[key]), f - h[key], (f * f + (1 - f) ** 2) / 2)
                    G['全体'].append(x)
                    G['距離 %d' % R['dist']].append(x)
                    G['距離 %d %s半' % (R['dist'], half)].append(x)
                    G[ninband(h['nin'])].append(x)
                    G[ninband(h['nin']) + ' ' + half + '半'].append(x)
                    k = len(h['P'])
                    G['過去走 %s' % ('0本' if k == 0 else '1-2本' if k <= 2 else '3-4本' if k <= 4 else '5本')].append(x)
            print('-- 人気%s %s' % ('あり' if nin_on else 'なし', '直線' if choku else 'スタート'))
            for kk in sorted(G):
                xs = G[kk]
                if len(xs) < 30: continue
                es = [x[0] for x in xs]; rr = st.mean(x[2] for x in xs)
                print('   %-22s n=%6d ずれ %.4f ±%.4f でたらめ %.3f 比 %.3f 符号つき %+.4f' % (
                    kk, len(xs), st.mean(es), st.pstdev(es) / len(es) ** .5, rr, st.mean(es) / rr, st.mean(x[1] for x in xs)))


def ptab(races, vs):
    """人気ごとの実際の位置の平均を、前半・後半で別に出す（反対の半分に使う）。"""
    out = {}
    for choku in (False, True):
        key = 'a4' if choku else 'a1'
        for nin_on in (True, False):
            ts = []
            for sel in (H1, H2):
                d = collections.defaultdict(list)
                for R in races:
                    if not sel(R): continue
                    for h in R['H']:
                        if h[key] is not None and h['nin']:
                            d[min(int(h['nin']), 12)].append(h[key])
                ts.append({k: st.mean(v) for k, v in d.items() if len(v) >= 50})
            out[(choku, nin_on)] = ts
    return out


if __name__ == '__main__':
    cache = os.path.join(SP, 'ev_zure_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = Z.prep(); pickle.dump(races, open(cache, 'wb'))
    vs = Z.VS[VEN]
    print(VEN, len(races), '鞍')
    tot = {}
    if 'K' in ONLY:
        kakunin(races, vs)
    if '1' in ONLY:          # 直線の図の 4-6人気
        sub = lambda h, R: h['nin'] and 4 <= h['nin'] <= 6
        PT = ptab(races, vs)
        V = []
        for k in (1.5, 2.0, 4.0, 6.0):
            V.append(('4-6人気だけ k4=%.1f' % k, dict(kn=(4, 6, k))))
        for k in (2.0, 4.0):
            V.append(('全馬 k4=%.1f' % k, dict(k=k)))
        V.append(('人気の目安を表で（反対の半分）', dict(ptab=PT)))
        for w in (.6, .8):
            V.append(('4角%.1f＋最初の角%.1f' % (w, 1 - w), dict(w4=w)))
        for j in (.1, .2):
            V.append(('騎手の最初の角の平均 全馬 %.1f' % j, dict(jk=j)))
        V.append(('同じ距離帯の走だけ（2本以上）', dict(band4=2)))
        for w in (.3, .6):
            V.append(('4-6人気だけ 4角の中央値 %.1f' % w, dict(med=(4, 6, w, 5))))
        V.append(('4-6人気だけ 直近3走の中央値 0.3', dict(med=(4, 6, .3, 3))))
        for w in (.2, .4):
            V.append(('全馬 4角の中央値 %.1f' % w, dict(med=(0, 99, w, 5))))
        tot['1'] = run(races, True, V, vs, sub=sub, title='（[]は4-6人気のずれ）')
    if '2' in ONLY:          # 直線の図の 1800m
        D = {1800} if VEN == '船橋' else {1800}
        sub = lambda h, R: R['dist'] in D
        V = []
        for w in (.5, .6, .8, .9):
            V.append(('1800m 4角%.1f＋最初の角%.1f' % (w, 1 - w), dict(dsel=D, w4=w)))
        for k in (1.5, 6.0):
            V.append(('1800m k4=%.1f' % k, dict(dsel=D, k=k)))
        for kd in (-.10, 0.0):
            V.append(('1800m 距離の増減 %.2f' % kd, dict(dsel=D, kd=kd)))
        V.append(('1800m 同じ距離帯の走だけ', dict(dsel=D, band4=2)))
        V.append(('1800m 1500m以上の走だけ', dict(dsel=D, long4=2)))
        for c3 in (.2, .4):
            V.append(('1800m 3角も混ぜる %.1f' % c3, dict(dsel=D, c3=c3)))
        V.append(('1700m以上 4角0.6＋最初の角0.4', dict(dsel={1700, 1800, 2000}, w4=.6)))
        tot['2'] = run(races, True, V, vs, sub=sub, title='（[]は1800mのずれ）')
    if '3' in ONLY:          # スタートの図の 1500m（大井は1500mが無いので 1400・1600m で同じ形を見る）
        D = {1500} if VEN == '船橋' else {1400, 1600}
        sub = lambda h, R: R['dist'] in D
        V = []
        for s in (.6, .9, 1.0):
            V.append(('%s 最初の角%.1f＋4角' % (sorted(D), s), dict(dsel=D, smx=s)))
        for kw in (0.0, .12, .18):
            V.append(('%s 枠 %.2f' % (sorted(D), kw), dict(dsel=D, kwaku=kw)))
        for k in (.5, 2.0):
            V.append(('%s k1=%.1f' % (sorted(D), k), dict(dsel=D, k=k)))
        for kd in (-.10, 0.0):
            V.append(('%s 距離の増減 %.2f' % (sorted(D), kd), dict(dsel=D, kd=kd)))
        V.append(('%s 同じ距離帯の走だけ' % sorted(D), dict(dsel=D, band1=2)))
        V.append(('%s 騎手の最初の角 0.2' % sorted(D), dict(dsel=D, jk=.2)))
        tot['3'] = run(races, False, V, vs, sub=sub, title='（[]は%sのずれ）' % sorted(D))
    print('\n試した数と通ったもの:', tot)
