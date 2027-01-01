# 川崎の「狙いの場所」を前開催（2026/12/14〜18）と 2027/1/1 の6日だけで決める（ユーザー「前開催からで良いよ」・2027-01-01）。
#   EVCACHE=<dir> [NERAI_HV=<scripts/ana の場所>] python3 scripts/ana/ev_nerai_zen.py [--re] [--tsukuru]（＝図が読む nerai_kawa.json を書く）
# ★ 図の位置とペース想定 ── 1/1 は発走前の図（ZU11。無ければ作り直した値）。12/14〜18 は図が残っていないので、今の直線の図の式で作り直した
#   （人気なし・その日より前の走だけ・ペースは全馬場の水準）。harvest に 11/14〜12/13 の他場の走が無いので、本物の図より粗い。
# ★ 測る前に決めたこと ── 場所は 前／中／後ろ（図の並びの3等分）× 内（枠1〜4）／外（枠5〜8）の6つ。
#   条件 ＝ ペース想定 → ×当日の傾向 → ×距離（900／1400／1500以上）の順に細かくし、そのつど10鞍ぶんの重みで広いほうへ縮める。
#   「3着内率 ÷ 全体の3着内率」が1を超える場所のうち、いちばん高い所とつながっているものを囲む。
#   当日の傾向 ＝ 前の鞍の（3着内の前半分率 − 前半分の頭数率）が決める側の日の平均よりどれだけ前か。Σ差/(鞍数+4)。4鞍未満か ±0.04 の内は「まだ分からない」。
#   比べる相手 ＝ 条件を見ずに同じ決め方で選んだ「いつも同じ所」。どちらも1日抜き。物差しは 拾えた割合 − 頭数の割合。
import sys, os, re, glob, statistics as st, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
if '--ven' not in sys.argv: sys.argv += ['--ven', '川崎']
import ev_nerai as N, nerai_kakomi as NK, json
S, E = N.S, N.E
HV = os.environ.get('NERAI_HV')
if HV:
    _l = E.K.load
    E.K.load = N.Z._K_LOAD = lambda f, p='ooi': _l(os.path.join(HV, os.path.basename(f)), p)
    _c = N.Z._load_cr
    N.Z._load_cr = lambda f, p='ooi': _c(os.path.join(HV, os.path.basename(f)), p)
DAYS = ['20261214', '20261215', '20261216', '20261217', '20261218', '20270101']
ZU11 = os.environ.get('ZU11', os.path.join(os.path.dirname(os.path.dirname(HERE)), 'out/20270101_kawa/j2347'))
PL, third = NK.PL, NK.third


def zu(R):
    """発走前の図（直線）→ 並び・ペース"""
    t = open('%s/%dR_2choku/zu.html' % (ZU11, R), encoding='utf8').read().split('</style>', 1)[1]
    h = [(int(x), int(u)) for x, u in re.findall(r'class="horse[^"]*" style="left:(-?\d+)px.*?class="n"[^>]*>(\d+)<', t, re.S)]
    return [u for x, u in sorted(h, key=lambda q: -q[0])], re.search(r'class="pace p-(\w)', t).group(1)


def junbi():
    allr = N.junbi(); out = []
    for d in DAYS:
        for R in [R for R in allr if R['day'] == d]:
            R['_no'] = len(R['_mae']) + 1; R['_ord'], R['_p'] = R['_o'][False], R['_pc0']; R['_src'] = '作り直し'
            if d == '20270101' and os.path.isdir(ZU11):
                o, p = zu(R['_no'])
                if set(o) >= {h['ub'] for h in R['H']}:
                    k = {h['ub'] for h in R['H']}; R['_ord'], R['_p'], R['_src'] = [u for u in o if u in k], p, '発走前の図'
            W = {h['ub']: h['waku'] for h in R['H']}; n = len(R['_ord'])
            R['_cell'] = {u: 2 * third(i, n) + (W[u] >= 5) for i, u in enumerate(R['_ord'])}
            out.append(R)
    return out


def kei(R, mu): return NK.keikou([x[0] for x in R['_mae'] if x], mu)


def tsukuru(tr):
    """決める側の鞍 → (条件で選ぶ関数, いつも同じ所, 数, ふだんの平均)"""
    by = {R['day']: R for R in tr}
    mu = st.mean(x[0] for R in by.values() for x in R['_mae'] if x)
    G = collections.defaultdict(lambda: [0] + [[0, 0] for _ in range(6)])
    for R in tr:
        k = (R['_p'], kei(R, mu), str(NK.kyori(R['dist'])))
        for q in ('', k[0], '|'.join(k[:2]), '|'.join(k)):
            G[q][0] += 1
            for u, c in R['_cell'].items(): G[q][1 + c][0] += u in R['_t3']; G[q][1 + c][1] += 1
    return (lambda R: NK.tsunagu(NK.mitsu(G, R['_p'], kei(R, mu), R['dist']))), NK.tsunagu(NK.mitsu(G, None, '-', 0)), G, mu


def sai(R, pl):
    s = {u for u, c in R['_cell'].items() if c in pl}
    return len(s), len(s & R['_t3']), len(R['_t3']), bool(s & R['_w']), len(s & R['_t3']) / len(R['_t3']) - len(s) / len(R['_cell'])


nm = lambda p: '＋'.join(PL[c] for c in p)
if __name__ == '__main__':
    use = junbi()
    print('使えた鞍 %d ／ 位置の元: %s' % (len(use), dict(collections.Counter((R['day'], R['_src']) for R in use))))
    print('\n== 1日抜き（頭数・拾えた3着内・勝ち馬・物差しpt）')
    T = {'条件で選ぶ': [0] * 5, 'いつも同じ所': [0] * 5}; win = [0, 0, 0]; M = 0
    for d in DAYS:
        te = [R for R in use if R['day'] == d]; tr = [R for R in use if R['day'] != d]
        f, fx, _, _ = tsukuru(tr); r = {}
        for lab, g in (('条件で選ぶ', f), ('いつも同じ所', lambda R: fx)):
            x = [sai(R, g(R)) for R in te]; r[lab] = [sum(q[i] for q in x) for i in range(5)]
            T[lab] = [a + b for a, b in zip(T[lab], r[lab])]
        a, b = r['条件で選ぶ'][4], r['いつも同じ所'][4]; win[0 if a > b + 1e-9 else 1 if b > a + 1e-9 else 2] += 1
        print('  %s %d鞍 %d頭  ' % (d, len(te), sum(len(R['_cell']) for R in te)) + '  '.join('%s %d頭 3着内%d/%d 勝ち%d %.1f' % (k, v[0], v[1], v[2], v[3], 100 * v[4] / len(te)) for k, v in r.items())
              + '  固定=%s 選んだ形 %s' % (nm(fx), ' '.join('%s:%d' % (nm(k), n) for k, n in collections.Counter(map(f, te)).most_common())))
    print('  合計（全%d頭）  ' % sum(len(R['_cell']) for R in use) + '  '.join('%s %d頭 3着内%d/%d 勝ち%d/%d %.1f' % (k, v[0], v[1], v[2], v[3], len(use), 100 * v[4] / len(use)) for k, v in T.items()) + '  日の勝ち%d負け%d分け%d' % tuple(win))
    f, fx, G, mu = tsukuru(use); base = NK.mitsu(G, None, '-', 0)
    if '--tsukuru' in sys.argv: json.dump(dict(days=DAYS, kura=len(use), mu=mu, G=G), open(os.path.join(HERE, 'nerai_kawa.json'), 'w'), ensure_ascii=False, sort_keys=True)
    print('\n6日ぜんぶで決めた「いつも同じ所」 %s ／ 図の場所ごとの倍率 %s' % (nm(fx), ' '.join('%s%.2f' % (p, b) for p, b in zip(PL, base))))
    # ── 実際の4角の表（新馬を含む全鞍）
    R6 = [r for r in E.load_all() if r['ven'] == '川崎' and r['day'] in DAYS]
    mae = collections.defaultdict(list); hyo = collections.defaultdict(lambda: [0] + [[0, 0] for _ in range(6)])
    zk = {(R['day'], R['_no']): R for R in use}
    for r in R6:
        rows = [x for x in r['rows'] if x['_r4'] is not None]; n = len(r['rows']); d = r['day']
        pa = S.pace_act(dict(dist=r['dist'], baba=r['baba'], f3=r['f3'])) if r['f3'] else None
        q = dict(_mae=list(mae[d])); k = kei(q, mu) if len(mae[d]) >= 4 else '-'
        t3 = [x for x in rows if x['chaku'] and x['chaku'] <= 3]
        mae[d].append((sum(x['_r4'] < .5 for x in t3) / len(t3) - sum(x['_r4'] < .5 for x in rows) / len(rows), 0) if t3 else None)
        z = zk.get((d, int(r['R'])))
        ks = ['0全体', '1実際のペース ' + (pa or '-').upper(), '2馬場 ' + r['baba'], '3距離 %04d' % r['dist'], '4日 ' + d, '5当日の傾向 ' + k, '6実際のペース×傾向 %s×%s' % ((pa or '-').upper(), k)]
        if z: ks.append('7図のペース×傾向 %s×%s' % (z['_p'].upper(), k))
        for kk in ks:
            hyo[kk][0] += 1
            for x in rows:
                g = hyo[kk][1 + 2 * third(round(x['_r4'] * (n - 1)), n) + ((x.get('waku') or 4) >= 5)]; g[0] += x['chaku'] is not None and x['chaku'] <= 3; g[1] += 1
    print('\n== 実際の4角の場所ごとの3着内率（%d鞍。前/中/後ろ＝3等分、内＝枠1〜4・外＝枠5〜8。（来た/頭数））' % len(R6))
    for k in sorted(hyo):
        g = hyo[k]; print('  %-22s %2d鞍%s  %s' % (k[1:], g[0], '（参考）' if g[0] < 10 else '', '  '.join('%s %d%%(%d/%d)' % (p, 100 * a / max(1, b) + .5, a, b) for p, (a, b) in zip(PL, g[1:]))))
