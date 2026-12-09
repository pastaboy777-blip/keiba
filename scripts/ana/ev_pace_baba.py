# ペースの推定（推定前3F）に馬場の補正を入れたら帯が当たるかを3年分で測る（CLAUDE.md ルール112）。
#   python3 scripts/ana/ev_pace_baba.py [--ven 船橋|大井] [--re]
# ★ リークなし ── 過去走はその日より前の走だけ（ev_ven.py と同じ取り方）。評価は 2025/06〜。
# ★ 帯は図と同じ ── z ＝（推定 − 水準）− 0.18×min(先頭圏,4)、z<−0.3 で H、z>+0.2 で S（ルール97）。
#   実際は「その鞍の前3F 対 馬場ありの水準 ±0.3」。
import sys, os, json, statistics as st, collections, pickle
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
a = sys.argv[1:]
import ev_ven as E
import tenkai as T
VEN = E.VEN
B = E.B
BABAS = ('良', '稍重', '重', '不良')


def prep():
    rs = E.load_all()
    hist, races = {}, []
    for r in rs:
        rows = sorted(r['rows'], key=lambda x: x['ub'])
        nt = E.NCOR.get((r['ven'], r['dist'])) or len(r.get('corner_raw') or {}) or None
        if r['ven'] == VEN and r['day'] >= '20250601':
            H = []
            for x in rows:
                P = hist.get(x['name'], [])[:5]
                c1 = [p['r1'] for p in P if p['nt'] == nt and p['r1'] is not None]
                c4 = [p['r4'] for p in P if p['r4'] is not None]
                H.append(dict(P=[dict(dist=p['dist'], t=p['t'], ag=p['ag'], ven=p['ven'], baba=p['baba'])
                                 for p in P], c1=c1, c4=c4))
            races.append(dict(day=r['day'], dist=r['dist'], baba=r['baba'], f3=r['f3'], H=H, t=r.get('t'), a3=r.get('a3')))
        for x in rows:
            hist.setdefault(x['name'], []).insert(0, dict(
                r1=x['_r1'], r4=x['_r4'], nt=nt, dist=r['dist'], t=x.get('t'), ag=x.get('agari'),
                ven=r['ven'], baba=r['baba']))
            del hist[x['name']][6:]
    return races


def cell(ven, dist, baba):
    if baba:
        c = B.get('%s|%d|%s' % (ven, dist, baba))
        if c and c['n'] >= T.MIN_BABA:
            return c
        return None
    return B.get('%s|%d' % (ven, dist))


STD3 = None   # 3年分から作った前半区間の水準（mode='front3'）


def std3():
    global STD3
    if STD3 is None:
        d = collections.defaultdict(list)
        for r in E.load_all():
            if r.get('t') and r.get('a3'):
                d['%s|%d|%s' % (r['ven'], r['dist'], r['baba'])].append(r['t'] - r['a3'])
                d['%s|%d' % (r['ven'], r['dist'])].append(r['t'] - r['a3'])
        STD3 = {k: st.median(x) for k, x in d.items() if len(x) >= 15}
    return STD3


def front_std(ven, dist, baba, src='toki'):
    if src == '3y':
        return std3().get('%s|%d|%s' % (ven, dist, baba) if baba else '%s|%d' % (ven, dist))
    c = cell(ven, dist, baba)
    return (c['t'] - c['a3']) if c else None


def est(R, tb, mode, w=1.0):
    """tb … 合わせる馬場（None＝全馬場）。mode … None（補正なし）/ 'front'（t−a3 の水準差）/ 'f3'（前3Fの水準差を区間長で伸ばす）"""
    lo, hi = T.band(R['dist'])
    es = []
    for h in R['H']:
        v = []
        for p in h['P']:
            if not (lo <= p['dist'] <= hi and p.get('t') and p.get('ag') and p['t'] > p['ag']):
                continue
            ft = p['t'] - p['ag']
            if mode:
                if mode in ('front', 'front3'):
                    src = '3y' if mode == 'front3' else 'toki'
                    s0, s1 = front_std(p['ven'], p['dist'], p['baba'], src), front_std(p['ven'], p['dist'], tb, src)
                else:
                    c0, c1 = cell(p['ven'], p['dist'], p['baba']), cell(p['ven'], p['dist'], tb)
                    s0 = c0['f3'] * (p['dist'] - 600) / 600 if c0 else None
                    s1 = c1['f3'] * (p['dist'] - 600) / 600 if c1 else None
                if s0 is not None and s1 is not None:
                    ft += w * (s1 - s0)
            v.append((p['dist'] - 600) / ft)
        if v:
            es.append(st.median(v))
    es = sorted(es, reverse=True)[:3]
    return 600 / st.mean(es) if es else None


def nfront(R):
    return sum(1 for h in R['H'] if (h['c1'] or h['c4']) and
               (E.wm(h['c1']) if h['c1'] else E.wm(h['c4'])) <= 0.15)


def judge(R, v, use_baba):
    lv = E.lvl(VEN, R['dist'], R['baba'] if use_baba else None)
    if v['mode'] == 'off' or (v.get('only') and (not use_baba or R['baba'] not in v['only'])):
        e = est(R, None, None)
    else:
        e = est(R, R['baba'] if use_baba else None, v['mode'], v.get('w', 1.0))
    if e is None or lv is None:
        return None
    z = (e - lv) - .18 * min(nfront(R), 4)
    if v.get('xfit') and use_baba:     # 反対の半分で出した「馬場ごとのずれ − 全体のずれ」を引く（クロスフィット）
        z -= v['xfit'][('後' if R['day'] < '20260201' else '前')].get(R['baba'], 0)
    return 'h' if z < -.3 + v.get('dh', 0) else 's' if z > .2 + v.get('ds', 0) else 'm'


def run(races, v):
    res = {}
    for ub in (True, False):
        c = collections.defaultdict(lambda: [0, 0])
        for R in races:
            if R['f3'] is None: continue
            lva = E.lvl(VEN, R['dist'], R['baba'])
            if lva is None: continue
            pc = judge(R, v, ub)
            if pc is None: continue
            act = 'h' if R['f3'] < lva - .3 else 's' if R['f3'] > lva + .3 else 'm'
            hf = '前' if R['day'] < '20260201' else '後'
            for k in ('全', hf, R['baba'], hf + R['baba']):
                c[k][0] += pc == act; c[k][1] += 1
            c['pred_' + pc][1] += 1
        res[ub] = c
    return res


def fmt(c, k):
    o, n = c[k]
    return '%5.1f%%(%4d)' % (100 * o / n, n) if n else '   -  '


def bias(races):
    """半分ごと・馬場ごとの（推定−水準）−（実際−水準）の中央値から全体の中央値を引いたもの"""
    out = {}
    for hf in ('前', '後'):
        d = collections.defaultdict(list)
        for R in races:
            if ('前' if R['day'] < '20260201' else '後') != hf or R['f3'] is None: continue
            lv = E.lvl(VEN, R['dist'], R['baba'])
            e = est(R, None, None)
            if e is None or lv is None: continue
            d[R['baba']].append((e - lv) - (R['f3'] - lv)); d['全'].append(d[R['baba']][-1])
        m = st.median(d['全'])
        out[hf] = {b: st.median(x) - m for b, x in d.items() if b != '全' and len(x) >= 20}
    return out


if __name__ == '__main__':
    cache = os.path.join(os.environ.get('EVCACHE', '/tmp'), 'ev_pace_baba_%s.pkl' % VEN)
    if os.path.exists(cache) and '--re' not in a:
        races = pickle.load(open(cache, 'rb'))
    else:
        races = prep(); pickle.dump(races, open(cache, 'wb'))
    print(VEN, len(races), '鞍')
    V = [('いま（ルール97）', dict(mode='off')),
         ('前半区間の水準差 ×1.0', dict(mode='front')),
         ('前半区間の水準差 ×0.5', dict(mode='front', w=.5)),
         ('前3Fの水準差 ×1.0', dict(mode='f3')),
         ('前3Fの水準差 ×0.5', dict(mode='f3', w=.5)),
         ('前半区間（3年分の水準）×1.0', dict(mode='front3')),
         ('前半区間（3年分の水準）×0.5', dict(mode='front3', w=.5)),
         ('前半区間×1.0 今日が不良のときだけ', dict(mode='front', only=('不良',))),
         ('前半区間×1.0 今日が重・不良のときだけ', dict(mode='front', only=('重', '不良'))),
         ('馬場ごとのずれ（反対の半分で出す）', dict(mode='off', xfit=bias(races))),
         ('同 ×0.5', dict(mode='off', xfit={k: {b: x * .5 for b, x in d.items()} for k, d in bias(races).items()}))]
    print('ずれ（推定が実際より遅い秒・全体との差）', {k: {b: round(x, 2) for b, x in d.items()} for k, d in bias(races).items()})
    for lab, v in V:
        r = run(races, v)
        for ub in (True, False):
            c = r[ub]
            print('%-22s 馬場%s 全%s 前%s 後%s | 良%s 稍%s 重%s 不%s | H%d M%d S%d' % (
                lab, 'あり' if ub else 'なし', fmt(c, '全'), fmt(c, '前'), fmt(c, '後'),
                *(fmt(c, b) for b in BABAS), c['pred_h'][1], c['pred_m'][1], c['pred_s'][1]))
