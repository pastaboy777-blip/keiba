# 「前へ行った走を持つ馬」を前へ寄せる3つの形を3年分で測る（2027-01-01・測るだけ。tenkai_zu.py は変えない）。
#   EVSRC=<式の写しの scripts/ana> EVCACHE=<場所> python3 scripts/ana/ev_mae.py --ven 大井|川崎|船橋
#   EVSRC=… python3 scripts/ana/ev_mae.py --ven 川崎 --jitsurei <card.json> 6:8,6:3,8:11   # 実例が図のどこへ動くか（人気の入っていない出馬表だけ）
#   EVSRC … tenkai_zu.py・ev_zure*.py を読む場所（無ければこのファイルと同じ所）
# ★ 形（測る前に決めた3つ。足さない）
#   A … スタートの図：過去5走の最初の角の相対位置の最小値（地点は問わない）を重み w で混ぜる
#   B … A を、今の図の値が 0.2 以下の馬が2頭以下の鞍だけで行う
#   C … 直線の図：過去5走の4角の最小値を重み w で混ぜる
#   混ぜる場所は、距離・枠・騎手の項のあと／走1本の寄せ（船橋）と人気へ寄せる前。w は 0.15 と 0.3 だけ（互いに隣）。
# ★ 基準は**いまの図の式**（ルール123まで。場別の表と nashi_coef*.json は本番と同じ）。
#   鞍・過去走は ev_zure.prep（2025/06〜・馬番順・その日より前の5走。リークなし）。南関以外の過去走は入っていない。
# ★ 採る線 … 4通りとも ずれ↑なし・4通りの平均で 0.0015 以上縮む・1番目の先頭率が4通りとも 0.5pt 以上は下がらない・
#   隣の w でも縮む。
# ★ ルール114 の C_min／B_min（直近3走の最小）は大井・船橋で落ちている。こちらは5走・川崎あり・鞍を絞る形(B)つき。
import sys, os, json, pickle, statistics as st
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get('EVSRC', HERE)
sys.path.insert(0, SRC)
import ev_zure as Z
import ev_zure2 as Z2

a = sys.argv[1:]
VEN = a[a.index('--ven') + 1] if '--ven' in a else '大井'
SP = os.environ.get('EVCACHE', '/tmp')
Z.VEN = Z2.VEN = VEN
CELLS = Z.CELLS
VS = dict(Z.VS[VEN])
CC = {ch: dict(Z2.BASE[VEN][ch]) for ch in (False, True)}
if VEN == '川崎':                       # ルール123（tenkai_zu.KAWA3Y）
    VS['other'] = 0.4
    CC[False] = dict(map=('back', 1.0, 'daiyo'), mid=('jk', .15, .4, .7))
NC = json.load(open(os.path.join(SRC, 'nashi_coef.json')))
for k_, v_ in json.load(open(os.path.join(SRC, 'nashi_coef_kawa.json'))).items():
    NC.setdefault(k_, v_)
NASHI = {('船橋', True), ('大井', False), ('大井', True), ('川崎', True)}     # tenkai_zu.VEN_NASHI
IPPON = {('船橋', True): 1.0}                                                 # tenkai_zu.VEN_IPPON


def nashi(h, R, ch, az=True):
    c = NC['%s|%s' % (VEN, '直線' if ch else 'スタート')]
    b = dict(zip(c['cols'], c['b']))
    v = b['const'] + b['w'] * (h['waku'] - 4.5) / 7.0
    if h['jk1'] is not None: v += b['j'] * (h['jk1'] - 0.5) + b['jn']
    if az and all(not x['P'] for x in R['H']): v += b['az']
    return v


def saisho(h, ch):
    xs = [p['r4' if ch else 'r1'] for p in h['P']]
    xs = [x for x in xs if x is not None]
    return min(xs) if xs else None


def chart(R, ch, w, nin_on):
    ps = {}
    for h in R['H']:
        p, n = Z2.pos(h, R, ch, VS, dict(CC[ch], _non=nin_on))
        m = saisho(h, ch)
        if p is not None and w and m is not None:
            p = (1 - w) * p + w * m
        nin = h['nin'] if nin_on else None
        kn = IPPON.get((VEN, ch))
        if p is not None and kn and not nin and n == 1:
            q = kn / (1 + kn); p = (1 - q) * p + q * nashi(h, R, ch, False)
        if nin:
            pr = Z.prior(nin); k = 3.0 if ch else VS['k1']; q = k / (n + k)
            p = pr if p is None else (1 - q) * p + q * pr
        elif p is None and (VEN, ch) in NASHI:
            p = nashi(h, R, ch)
        ps[h['ub']] = p
    kn = [p for p in ps.values() if p is not None]; mid = st.median(kn) if kn else .5
    full = {u: (mid if p is None else p) for u, p in ps.items()}
    return sorted(full, key=lambda u: (full[u], u)), full


def score(races, ch, w, nin_on, sel, usui=False):
    """鞍ごとに (ずれの合計, 頭数, 1番目が先頭か, 手を入れた鞍か)。"""
    key = 'a4' if ch else 'a1'; out = []
    for R in races:
        if not sel(R): continue
        act = [h for h in R['H'] if h[key] is not None]
        if len(act) < 5: continue
        lead = min(act, key=lambda h: h[key])['ub']
        o, full = chart(R, ch, 0, nin_on)
        on = not usui or sum(v <= .2 for v in full.values()) <= 2
        if w and on: o, full = chart(R, ch, w, nin_on)
        n = len(o)
        out.append((sum(abs(o.index(h['ub']) / (n - 1) - h[key]) for h in act), len(act), o[0] == lead, on))
    return out


def agg(s): return sum(x[0] for x in s) / sum(x[1] for x in s), 100 * sum(x[2] for x in s) / len(s)


def tval(s0, s1):
    d = [y[0] / y[1] - x[0] / x[1] for x, y in zip(s0, s1)]; sd = st.pstdev(d)
    return st.mean(d) / (sd / len(d) ** .5) if sd else 0.0


def shindan(races, ch):
    """図の後ろ半分に置いた馬を、前へ行った走（最小値≤0.2）の有無で分けて、実際の位置を見る。"""
    key = 'a4' if ch else 'a1'
    for nin_on in (True, False):
        G = {}
        for R in races:
            act = [h for h in R['H'] if h[key] is not None]
            if len(act) < 5: continue
            o, _ = chart(R, ch, 0, nin_on); n = len(o)
            for h in act:
                m = saisho(h, ch)
                if m is None: continue
                f = o.index(h['ub']) / (n - 1)
                G.setdefault(('後ろ半分' if f >= .5 else '前半分', '前の走あり' if m <= .2 else 'なし'), []).append((f, h[key]))
        for k in sorted(G):
            x = G[k]
            print('   人気%s %s・%s n%d 図%.3f 実%.3f（図−実 %+.3f）実際0.2以内 %.1f%%' % (
                'あり' if nin_on else 'なし', *k, len(x), st.mean(v[0] for v in x), st.mean(v[1] for v in x),
                st.mean(v[0] - v[1] for v in x), 100 * sum(v[1] <= .2 for v in x) / len(x)))


def jitsurei(card, uma):
    """本番の row_of → arrange をそのまま通し、_mix の出口（人気なしなら寄せの前と同じ）で最小値を混ぜる。"""
    import tenkai_zu as TZ
    if VEN == '川崎':
        TZ.VEN_OTHER = dict(TZ.VEN_OTHER, 川崎=TZ.KAWA3Y['other']); TZ.VEN_MAP = dict(TZ.VEN_MAP, 川崎=True)
        TZ.VEN_JKMID1 = dict(TZ.VEN_JKMID1, 川崎=TZ.KAWA3Y['jkmid1']); TZ.VEN_NASHI = TZ.VEN_NASHI | {('川崎', True)}
    C = json.load(open(card))
    for x in uma.split(','):
        r_, u = x.split(':'); u = int(u); D = C[r_]
        assert not any(h.get('nin') for h in D['horses']), '人気が入っている出馬表では測れない'
        for ch in (False, True):
            TZ.CHOKU = ch; out = []
            for w in (0, .15, .3):
                rows = [TZ.row_of(h, D['dist'], {}, VEN) for h in D['horses']]
                for h, r in zip(D['horses'], rows):
                    ms = [v for v in (TZ.rel(p, 'c4' if ch else 'c1') for p in h['past'][:5]) if v is not None]
                    if r['pos'] is not None and ms: r['pos'] = (1 - w) * r['pos'] + w * min(ms)
                    if h['ub'] == u: mi = min(ms)
                if not w: nf = sum(r['pos'] is not None and r['pos'] <= .2 for r in rows)     # arrange は pos を順位に置き換えるので前に数える
                v = [r['pos'] for r in rows if r['ub'] == u][0]
                rows = TZ.arrange(rows); o = sorted(rows, key=lambda r: (r['pos'], r['ub']))
                i = [r['ub'] for r in o].index(u)
                out.append('w%.2f %d/%d（値%.2f）' % (w, i + 1, len(o), v))
            print('%sR %d番 %s 最小%.2f 値0.2以下 %d頭  %s' % (r_, u, '直線' if ch else 'スタート', mi, nf, '  '.join(out)))


if __name__ == '__main__':
    if '--jitsurei' in a:
        i_ = a.index('--jitsurei'); jitsurei(a[i_ + 1], a[i_ + 2]); sys.exit()
    f = os.path.join(SP, 'ev_zure_%s.pkl' % VEN)
    if os.path.exists(f): races = pickle.load(open(f, 'rb'))
    else: races = Z.prep(); pickle.dump(races, open(f, 'wb'))
    print('==', VEN, len(races), '鞍', races[0]['day'], '…', races[-1]['day'])
    for ch, forms in ((False, (('A', False), ('B', True))), (True, (('C', False),))):
        base = {l: score(races, ch, 0, nin, sel) for nin, sel, l in CELLS}
        print('-- %s 基準 ' % ('直線' if ch else 'スタート') +
              '  '.join('%s %.4f/%.1f%%(%d)' % ((l,) + agg(base[l]) + (len(base[l]),)) for l in base))
        for nm, usui in forms:
            D = {}
            for w in (.15, .3):
                r = {l: score(races, ch, w, nin, sel, usui) for nin, sel, l in CELLS}
                D[w] = (r, {l: [y - x for x, y in zip(agg(base[l]), agg(r[l]))] for l in r})
            for w, z in ((.15, .3), (.3, .15)):
                r, d = D[w]; av = st.mean(v[0] for v in d.values()); az = st.mean(v[0] for v in D[z][1].values())
                c = [all(v[0] <= 0 for v in d.values()), av <= -.0015, all(v[1] > -.5 for v in d.values()), az < 0]
                print('%s %s w%.2f 平均%+.4f 線%s %s' % ('◎' if all(c) else '×', nm, w, av, ''.join('○' if x else '×' for x in c),
                      '  '.join('%s →%.4f/%.1f%%（%+.4f/%+.1f t%+.1f%s）' % ((l,) + agg(r[l]) + tuple(d[l]) + (
                          tval(base[l], r[l]), ' 対象%d鞍' % sum(x[3] for x in r[l]) if usui else '')) for l in d)))
        shindan(races, ch)
