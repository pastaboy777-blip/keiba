# 川崎で「外々を追走して伸びきれずに負けた馬」の次の走は、同じ人気の馬より来ているか（2027-01-02・測るだけ）。
#   python3 scripts/ana/ev_sotomake.py            # 川崎・大井・船橋・浦和の3年分（harvest_*3y）
#   python3 scripts/ana/ev_sotomake.py --miru 6   # 手で追うための見本（通過順と次の走を並べる）
# ★ 測る前に決めたこと ──
#   対象 … sotomake.sagasu の A（定義はそのまま）。次の走 ＝ 南関4場で次に着順が付いた走、60日以内。
#     ① A 全部　② 次の走も川崎　③ 前走（川崎）の馬場が重・不良
#   対照 … 前走川崎で4着以下・着順が4角の順番より上がっていない・A でも B でもない馬（②③は同じ条件どうしで比べる）
#   期待 … 反対の半分の、4場の全馬で作った 人気（12番以下はまとめる）×頭数（〜9／10〜11／12〜）の3着内率・勝率の合計。幅は馬ごとの引き直し。
#   半分 … 次の走の日で 2025/5/31 まで／2025/6/1 から
#   採る線 … 3着内の 実際÷期待 が前半・後半とも 1.15以上、かつ前半・後半とも対照より高い。
#   次の走は 2026/11/29 まで（そのあとは大井・船橋の結果が手元に無く、次の走を取り違える）。12/14以降に負けた馬は線に入れず、別に1行。
# ★ 結果 ── 線を満たしたものは0（①②③とも前半が届かない）。3着内の 実際÷期待 前半／後半／全期間［95%の幅］
#   ① 1.00／1.18／1.10［0.97〜1.23］662頭（対照 0.91／0.98／0.95）　② 1.10／1.25／1.20［1.04〜1.36］416頭（対照 0.94／0.96／0.95）
#   ③ 1.02／1.22／1.16［0.89〜1.42］168頭（対照 1.01／0.92／0.97）　勝ちは ① 0.99・② 1.11・③ 1.10 で、幅はどれも1をまたぐ。
#   どれも対照よりは上。負けた馬ぜんぶが次に来るのではなく、外を回って負けた馬のほうが少し来る。ただし勝ち切る向きは出ていない。
# ★ 単勝回収率は出せない（harvest に払戻もオッズも無い）。人気は最後の行だけ払戻の数字が混じるので、ほかの行から決まるときだけ直す（jinki）。
import sys, os, re, json, glob
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sotomake as S
SAKAI, OWARI, KIKKAKE = '20250601', '20261129', '20261214'
VEN = {'kawa': '川崎', 'ooi': '大井', 'funa': '船橋', 'ura': '浦和'}


def jinki(rows):
    """人気。最後の行（払戻の数字が混じる）は、ほかの行に無い番号が1つに決まるときだけ入れる。決まらなければ None"""
    k = [r['nk'] for r in rows]; h = k[:-1]; n = len(k)
    if None in h or len(set(h)) < len(h) or max(h) > 16: return [None] * n          # 同着の人気・読めない行がある鞍
    if sorted(h + [k[-1]]) == list(range(1, n + 1)): return k
    m = set(range(1, max(n, max(h)) + 1)) - set(h)
    return h + [m.pop() if len(m) == 1 else None]


def yomu():
    """→ 鞍の一覧（日の順）"""
    L = []
    for v in VEN:
        for p in glob.glob(HERE + '/harvest_%s3y/*_res.json' % v):
            d = re.search(r'(\d{8})', os.path.basename(p)).group(1)
            for R, x in json.load(open(p)).items():
                if x['rows']: L.append(dict(v=v, day=d, R=int(R), baba=x['baba'], cr=x.get('corner_raw') or {}, n=len(x['rows']), rows=[dict(r, nin=k) for r, k in zip(x['rows'], jinki(x['rows']))]))
    return sorted(L, key=lambda r: (r['day'], r['v'], r['R']))


cell = lambda nin, n: (min(nin, 12), 0 if n <= 9 else 1 if n <= 11 else 2)
mae = lambda d: d < SAKAI


def hyou(L):
    d = {}
    for r in L:
        for h in r['rows']:
            if h['nin']: c = d.setdefault(cell(h['nin'], r['n']), [0, 0, 0]); c[0] += 1; c[1] += h['chaku'] <= 3; c[2] += h['chaku'] == 1
    return {k: (c[1] / c[0], c[2] / c[0]) for k, c in d.items()}


def maketa(L):
    """川崎で4着以下・着順が4角の順番より上がっていない馬。k ＝ A／B／''（どちらでもない＝対照）"""
    AB = {(x['day'], x['R'], x['ub']): x for x in S.sagasu('20230101', '20991231')}; out = []
    for r in L:
        if r['v'] != 'kawa': continue
        c3, c4 = S.kaku(r['cr'].get('3')), S.kaku(r['cr'].get('4'))
        for h in r['rows']:
            u = h['ub']
            if h['chaku'] < 4 or u not in c3 or u not in c4 or h['chaku'] < c4[u][0]: continue
            x = AB.pop((r['day'], r['R'], u), None); out.append(dict(r=r, h=h, x=x, k=x['k'] if x else ''))
    assert not AB, len(AB)          # sagasu の A・B は全部この中に入る
    return out


def nichi(a, b):
    from datetime import date
    f = lambda s: date(int(s[:4]), int(s[4:6]), int(s[6:])); return (f(b) - f(a)).days


def tsugi(M, L):
    """次の走を付ける（60日以内）"""
    D = {}
    for r in L:
        for h in r['rows']: D.setdefault(h['name'], []).append((r, h))
    for m in M: m['t'] = next(((r, h) for r, h in D[m['h']['name']] if r['day'] > m['r']['day'] and nichi(m['r']['day'], r['day']) <= 60), None)


def kazu(T, m=4000):
    """頭数, 3着内, 期待, 比, 勝ち, 期待, 比, 3着内の比の幅, 勝ちの比の幅"""
    X = {}
    for t in T: v = X.setdefault(t['h']['name'], np.zeros(4)); v += t['z']
    A = np.array(list(X.values())); s = A.sum(0); g = np.random.default_rng(1)
    q = np.array([A[g.integers(0, len(A), len(A))].sum(0) for _ in range(m)]); f = lambda i: np.percentile(q[:, i] / q[:, i + 1], [2.5, 97.5])
    return dict(n=len(T), t=s[0], et=s[1], rt=s[0] / s[1], w=s[2], ew=s[3], rw=s[2] / s[3], ht=f(0), hw=f(2))


def dasu(lab, T):
    k = kazu(T); print('  %-14s %5d頭  3着内 %4d（%4.1f%%）期待 %6.1f 比 %.2f［%.2f〜%.2f］  勝ち %3d 期待 %5.1f 比 %.2f［%.2f〜%.2f］' % (lab, k['n'], k['t'], 100 * k['t'] / k['n'], k['et'], k['rt'], *k['ht'], k['w'], k['ew'], k['rw'], *k['hw'])); return k['rt']


if __name__ == '__main__':
    L = yomu(); M = maketa(L); tsugi(M, L)
    H = {True: hyou([r for r in L if mae(r['day'])]), False: hyou([r for r in L if not mae(r['day']) and r['day'] <= OWARI])}
    T, sute = [], {'次の走なし': 0, '11/30以降': 0, '人気が決まらない': 0}; ato = []
    for m in M:
        if m['r']['day'] >= KIKKAKE: ato.append(m); continue
        if not m['t']: sute['次の走なし'] += m['k'] == 'A'; continue
        r, h = m['t']
        if r['day'] > OWARI: sute['11/30以降'] += m['k'] == 'A'; continue
        if not h['nin']: sute['人気が決まらない'] += m['k'] == 'A'; continue
        e = H[not mae(r['day'])][cell(h['nin'], r['n'])]; m['z'] = np.array([h['chaku'] <= 3, e[0], h['chaku'] == 1, e[1]], float); T.append(m)
    nin = [h['nin'] for r in L for h in r['rows']]
    print('%d鞍・人気が決まった馬 %.1f%%。負けた馬 A %d・B %d・対照 %d（2026/12/13まで）。A で外したもの %s' % (len(L), 100 * np.mean([x is not None for x in nin]), *(sum(m['k'] == k and m['r']['day'] < KIKKAKE for m in M) for k in ('A', 'B', '')), sute))
    for lab, f in (('① 全部', lambda m: 1), ('② 次の走も川崎', lambda m: m['t'][0]['v'] == 'kawa'), ('③ 前走の馬場が重・不良', lambda m: m['r']['baba'] in ('重', '不良'))):
        for sub, g in (('全人気', lambda m: 1), ('6番人気以下', lambda m: m['t'][1]['nin'] >= 6)):
            print('%s・%s' % (lab, sub)); q = {}
            for k, nm in (('A', 'A'), ('', '対照')):
                U = [m for m in T if m['k'] == k and f(m) and g(m)]
                q[k] = [dasu(nm + ' ' + p, V) for p, V in (('前半', [m for m in U if mae(m['t'][0]['day'])]), ('後半', [m for m in U if not mae(m['t'][0]['day'])]), ('全期間', U))]
            print('  線 前後半とも1.15以上 %s・対照より高い %s' % ('○' if min(q['A'][:2]) >= 1.15 else '×', '○' if all(x > y for x, y in zip(q['A'][:2], q[''][:2])) else '×'))
    U = [m for m in ato if m['k'] == 'A']; V = [m for m in U if m['t']]
    print('別に（線の外）12/14以降に負けた A %d頭、手元の結果で次を走った %d頭: %s' % (len(U), len(V), ' '.join('%s%s %s人気%d着' % (m['h']['name'], m['t'][0]['day'][4:], m['t'][1]['nin'] or '?', m['t'][1]['chaku']) for m in V)))
    # 次の走が川崎のとき、過去5走（harvest_kako5・他地区も入る）の前走の日と合うか
    K = {}; ok = ng = 0
    for m in T:
        if m['k'] != 'A' or m['t'][0]['v'] != 'kawa': continue
        d = m['t'][0]['day']; p = HERE + '/harvest_kako5/kawa%s.json' % d
        if d not in K: K[d] = {h['name']: h['past'] for x in json.load(open(p)).values() for h in x['horses']} if os.path.exists(p) else {}
        if K[d].get(m['h']['name']): z = K[d][m['h']['name']][0]['date'].replace('.', '') == m['r']['day'][2:]; ok += z; ng += not z
    print('検査 次の走が川崎の A で、過去5走（2025/6〜）の前走の日が一致 %d・不一致 %d（間に他地区などの走）' % (ok, ng))
    if '--miru' in sys.argv:
        W = [m for m in T if m['k'] == 'A']
        for i in np.random.default_rng(3).choice(len(W), int(sys.argv[sys.argv.index('--miru') + 1]), replace=False):
            m = W[i]; r, h = m['t']; print('\n%s %dR %s ⓤ%d %s %d着/%d頭\n   %s\n   → %s %s %dR %s人気 %d着/%d頭 期待 %.2f' % (m['r']['day'], m['r']['R'], m['r']['baba'], m['h']['ub'], m['h']['name'], m['h']['chaku'], m['r']['n'], m['r']['cr'], r['day'], VEN[r['v']], r['R'], h['nin'], h['chaku'], r['n'], m['z'][1]))
