"""「ここら辺が狙い」の囲み（川崎の直線の図だけ・2027-01-01）。tenkai_zu.py の `--nerai` から呼ぶ。

場所 ＝ 前／中／後ろ（図の並びの3等分）× 内（枠1〜4）／外（枠5〜8）の6つ。図の縦は重なり避けの段で内外の意味が無いので、内外は枠。
前開催（2026/12/14〜18）と 2027/1/1 の数（nerai_kawa.json・ev_nerai_zen.py --tsukuru で作る）から、
ペース想定 → ×当日の傾向 → ×距離 の順に、そのつど10鞍ぶんの重みで広いほうへ縮めて「3着内率÷全体」を出し、
1を超える場所のうち、いちばん高い所とつながっているものを囲む。条件を見ない「いつも同じ所」は `--nerai-kotei`。
★ 1日抜き6日・70鞍で 固定に5勝1敗・物差し +1.5pt（±2.5）。単純な「前3分の1」とは +0.5pt（±2.4）で3勝3敗。**差は誤差の中。**
★ なので**既定は「前3分の1」**（図の並びの前から3等分の1つめ・内外とも）。上の鞍ごとの形は `--nerai-kubun` を付けたときだけ。
当日の傾向は `--nerai-kei 前|差`（書かなければ「まだ分からない」）。数えるのは
  python3 nerai_kakomi.py <その日の res.json> <これから描く鞍>
馬・名前・札・帯には触らない（線は馬の絵の下に敷く）。ほかの場では何も出さない。
"""
import sys, os, json, math, heapq

LINE = 5
TAG_W, TAG_H = 50, 24
PL = ['前内', '前外', '中内', '中外', '後内', '後外']
TON = {0: (1, 2), 1: (0, 3), 2: (0, 3, 4), 3: (1, 2, 5), 4: (2, 5), 5: (3, 4)}     # となり合う場所
HERE = os.path.dirname(os.path.abspath(__file__))
SUU = {'川崎': 'nerai_kawa.json'}


def third(i, n): return 0 if i < n / 3 else 1 if i < 2 * n / 3 else 2


def kyori(d): return 900 if d <= 900 else 1400 if d == 1400 else 1500


def keikou(mae, mu):
    """当日の傾向。mae ＝ 前に終わった鞍の（3着内の前半分率 − 前半分の頭数率）、mu ＝ ふだんの平均"""
    if len(mae) < 4: return '-'
    z = sum(x - mu for x in mae) / (len(mae) + 4)
    return '-' if abs(z) < .04 else '前' if z > 0 else '差'


def mitsu(G, pace, kei, dist):
    """6つの場所の倍率。G ＝ {'': [鞍数, [来た, 頭数]×6], 'h': …, 'h|-': …, 'h|-|1400': …}。pace が None なら条件を見ない"""
    a = G['']; al = sum(x[0] for x in a[1:]) / sum(x[1] for x in a[1:])
    bai = lambda q, c, b: b if not G[q][1 + c][1] else G[q][1 + c][0] / G[q][1 + c][1] / al
    m = [bai('', c, 1) for c in range(6)]
    for q in ((pace, pace + '|' + kei, '%s|%s|%d' % (pace, kei, kyori(dist))) if pace else ()):
        if q in G: m = [(G[q][0] * bai(q, c, m[c]) + 10 * m[c]) / (G[q][0] + 10) for c in range(6)]
    return m


def tsunagu(m):
    """倍率が1を超える所のうち、いちばん高い所とつながっているもの"""
    s = {max(range(6), key=lambda c: m[c])}
    while True:
        t = s | {c for x in s for c in TON[x] if m[c] > 1}
        if t == s: return tuple(sorted(s))
        s = t


def _rects(x, ln, name, lane, fuda):
    """馬1頭ぶんの、線を通したくない四角（絵＋矢印・馬番と名前・札）。x0,y0,x1,y1"""
    y, w = 14 + ln * lane, (31 + 13 * len(name)) / 2
    return [(x - 44, y + 2, x + 48, y + 42), (x - w, y + 42, x + w, y + 68)] + ([(x - 34, y + 68, x + 34, y + 83)] if fuda else [])


def _push(p, rs, d):
    """点 p が四角 rs から d より近ければ、いちばん近い辺の外へ押し出す"""
    x, y = p
    for a, b, c, e in rs:
        u, v = min(max(x, a), c), min(max(y, b), e); L = math.hypot(x - u, y - v)
        if L >= d: continue
        if L > 1e-6: x, y = u + (x - u) * d / L, v + (y - v) * d / L
        else:
            k = min((x - a, 0), (c - x, 1), (y - b, 2), (e - y, 3))[1]
            x, y = ((a - d, y), (c + d, y), (x, b - d), (x, e + d))[k]
    return x, y


def _hajime(IN, OUT, W, H, g=4):
    """はじめの輪。囲む馬の四角を、囲まない馬を避けた道でつないだ形の外側をたどる。→ (輪, 道の点)"""
    nx, ny = int(W / g) + 2, int(H / g) + 2
    def nuri(rs, d):
        return {(i, j) for a, b, c, e in rs for i in range(max(0, int((a - d) / g)), min(nx, int((c + d) / g) + 1))
                for j in range(max(0, int((b - d) / g)), min(ny, int((e + d) / g) + 1))}
    kabe = set().union(*[nuri(b, 2) for b in OUT]) if OUT else set()
    isl = [nuri(b, 7) - kabe for b in IN]; M = set(isl[0]); rest = isl[1:]; michi = []
    while rest:
        k = next((k for k, s in enumerate(rest) if s & M), None)
        if k is None:
            D = {c: 0 for c in M}; pr = {}; q = [(0, c) for c in M]; heapq.heapify(q); goal = None
            mk = {c: k for k, s in enumerate(rest) for c in s}
            while q:
                v, c = heapq.heappop(q)
                if v > D[c]: continue
                if c in mk: goal = c; break
                for dx, dy, w in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.42), (1, -1, 1.42), (-1, 1, 1.42), (-1, -1, 1.42)):
                    e = (c[0] + dx, c[1] + dy)
                    if 0 <= e[0] < nx and 0 <= e[1] < ny:
                        u = v + w * (60 if e in kabe else 1)          # 道が無いときだけ、囲まない馬の上を通る
                        if u < D.get(e, 1e9): D[e] = u; pr[e] = c; heapq.heappush(q, (u, e))
            k = mk[goal]; c = goal
            while c in pr:
                michi.append((c[0] * g + g / 2, c[1] * g + g / 2))
                M |= {(c[0] + i, c[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}; c = pr[c]
        M |= rest.pop(k)
    ed = {}
    for i, j in M:
        for o, p, q in (((0, -1), (i, j), (i + 1, j)), ((1, 0), (i + 1, j), (i + 1, j + 1)), ((0, 1), (i + 1, j + 1), (i, j + 1)), ((-1, 0), (i, j + 1), (i, j))):
            if (i + o[0], j + o[1]) not in M: ed.setdefault(p, []).append(q)
    L = []
    while ed:
        s = next(iter(ed)); P = [s]; c = s
        while True:
            n = ed[c].pop()
            if not ed[c]: del ed[c]
            if n == s: break
            P.append(n); c = n
        L.append([(x * g, y * g) for x, y in P])
    men = lambda P: abs(sum(a * d - b * c for (a, b), (c, d) in zip(P, P[1:] + P[:1])))
    return max(L, key=men), michi


def _naka(p, P):
    """点 p が輪 P の中か"""
    x, y = p; c = False
    for (a, b), (u, v) in zip(P, P[1:] + P[:1]):
        if (b > y) != (v > y) and x < (u - a) * (y - b) / (v - b) + a: c = not c
    return c


def _umeru(P, OUT, d=7):
    """輪のへこみのうち、囲まない馬がいない所をまっすぐ埋める（大きいへこみから）"""
    Q = [P[0]]
    for q in P[1:]:
        if math.hypot(q[0] - Q[-1][0], q[1] - Q[-1][1]) >= 16: Q.append(q)
    R = [(a - d, b - d, c + d, e + d) for a, b, c, e in OUT]
    hit = lambda x, y: any(a < x < c and b < y < e for a, b, c, e in R)
    while len(Q) > 8:
        n = len(Q); c = []
        for i in range(n):
            s = 0
            for k in range(1, n // 2 + 1):
                a, b = Q[(i + k - 1) % n], Q[(i + k) % n]; s += a[0] * b[1] - b[0] * a[1]
                if k > 1:
                    A = s + b[0] * Q[i][1] - Q[i][0] * b[1]
                    if A < -60: c.append((A, i, k))               # 輪は右回り。符号が逆＝へこみ
        for A, i, k in sorted(c):
            a, b = Q[i], Q[(i + k) % n]; m = max(3, int(math.hypot(a[0] - b[0], a[1] - b[1]) / 6))
            L = [(a[0] + (b[0] - a[0]) * u / m, a[1] + (b[1] - a[1]) * u / m) for u in range(1, m)]
            if any(hit(*q) for q in L) or any(_naka(q, Q) for q in L[1:-1]): continue
            H = [Q[(i + u) % n] for u in range(k + 1)]
            if any(_naka(((a + c) / 2, (b + e) / 2), H) or any(_naka(z, H) for z in ((a, b), (c, b), (a, e), (c, e))) for a, b, c, e in OUT): continue
            Q = [Q[(i + k + u) % n] for u in range(n - k + 1)]; break
        else: break
    return Q


def _wana(pts, IN, OUT, MI, H):
    """ゴムの輪のように縮めて、囲む馬にそわせる（外の馬は避ける）。角の無い一筆の線になる。"""
    P = []
    for (a, b), (c, d) in zip(pts, pts[1:] + pts[:1]):
        n = max(1, int(math.hypot(c - a, d - b) / 7)); P += [(a + (c - a) * k / n, b + (d - b) * k / n) for k in range(n)]
    for it in range(700):
        n = len(P); Q = []
        for k in range(n):
            (a, b), (x, y), (c, d) = P[k - 1], P[k], P[(k + 1) % n]
            q = ((a + 2 * x + c) / 4, (b + 2 * y + d) / 4)
            q = _push(_push(_push(q, MI, 6), IN, 13), OUT, 6)
            Q.append((q[0], min(max(q[1], 5), H - 5)))
        P = Q
    for _ in range(12):                     # 仕上げに軽くならす
        P = [((P[k - 1][0] + 2 * P[k][0] + P[(k + 1) % len(P)][0]) / 4, (P[k - 1][1] + 2 * P[k][1] + P[(k + 1) % len(P)][1]) / 4) for k in range(len(P))]
    return P


def erabu(cells, left_front, ven, pace, kei, dist, kotei=False, kubun=False):
    """囲む場所の番号と、そこに入る馬番"""
    d = json.load(open(os.path.join(HERE, SUU[ven])))
    pl = tsunagu(mitsu(d['G'], None if kotei else pace, kei or '-', dist)) if kotei or kubun else (0, 1)
    o = sorted(cells, key=lambda c: c[1] if left_front else -c[1]); n = len(o)
    if pl == (0, 1) and not (kotei or kubun):
        # 過去走の無い馬は置き場所に根拠が無いので囲まない。いちばん後ろの馬とほぼ並ぶ馬（馬体の約4分の1・20px以内）は一緒に囲む
        k = [c for i, c in enumerate(o) if third(i, n) == 0 and c[0].get('pos_c4') is not None]
        if not k: return pl, set()
        return pl, {c[0]['ub'] for c in o if c[0].get('pos_c4') is not None and abs(c[1] - o[0][1]) <= abs(k[-1][1] - o[0][1]) + 20}
    return pl, {r['ub'] for i, (r, _, _) in enumerate(o) if 2 * third(i, n) + ((r.get('waku') or 4) >= 5) in pl}


def kakomi(cells, left_front, ven, lane, fuda=(), pace='m', kei=None, dist=1400, kotei=False, W=948, kubun=False, umaban=None):
    """cells ＝ [(馬, x, 段)]。囲みの HTML を返す。fuda ＝ 4角先頭候補の札が付く馬番。umaban を渡すとその馬だけを囲み、字は「穴」"""
    if ven not in SUU or len(cells) < 4:
        return ''
    uma = {umaban} if umaban else erabu(cells, left_front, ven, pace, kei, dist, kotei, kubun)[1]
    if umaban and umaban not in {c[0]['ub'] for c in cells}: raise SystemExit('--nerai-uma %s は出馬表にいません' % umaban)
    if not uma: return ''
    H = (max(c[2] for c in cells) + 1) * lane + 24
    box = [(r['ub'] in uma, _rects(x, ln, r['name'], lane, r['ub'] in fuda)) for r, x, ln in cells]
    IN, OUT = [b for f, b in box if f], [b for f, b in box if not f]
    fl = lambda bs: [q for b in bs for q in b]
    pts, michi = _hajime(IN, OUT, W, H)
    pts = _umeru(pts, fl(OUT))
    P = _wana(pts, fl(IN), fl(OUT), [(x, y, x, y) for x, y in michi[::2]], H)
    # 「狙い」の字 … 線の上の、馬にかからない所。囲みの前の下に近い順
    zen = fl(IN) + fl(OUT); gx = (min if left_front else max)(x for x, _ in P); gy = (min if umaban else max)(y for _, y in P)     # 1頭だけのときは札が下に付くので、字は上
    ok = lambda x, y: (all(x + TAG_W / 2 + 4 < q[0] or x - TAG_W / 2 - 4 > q[2] or y + TAG_H / 2 + 2 < q[1] or y - TAG_H / 2 - 2 > q[3] for q in zen)
                       and TAG_H / 2 < y < H - TAG_H / 2 and 30 < x < 915)
    c = [(math.hypot(x - gx, y - gy), x, y) for x0, y0 in P[::2] for dx in (0, 14, -14, 28, -28) for dy in (0, 12, -12)
         for x, y in ((x0 + dx, y0 + dy),) if ok(x, y)]
    tx, ty = min(c)[1:] if c else (min(max(gx, 30), 915), min(gy + 14, H - 14))
    q = P[::2]; m = [((a + c) / 2, (b + e) / 2) for (a, b), (c, e) in zip(q, q[1:] + q[:1])]
    d = 'M%.1f %.1f' % m[-1] + ''.join('Q%.1f %.1f %.1f %.1f' % (*a, *b) for a, b in zip(q, m)) + 'Z'
    return ('<svg class="nerai" style="position:absolute;left:0;top:0;width:100%%;height:100%%;overflow:visible;pointer-events:none">'
            '<path d="%s" fill="none" stroke="#ff2b2b" stroke-width="%d" stroke-linejoin="round"/></svg>'
            '<div class="neraiT" style="position:absolute;left:%dpx;top:%dpx;width:%dpx;height:%dpx;border-radius:5px;'
            'background:#ff2b2b;color:#fff;font:900 16px/%dpx system-ui,sans-serif;text-align:center">%s</div>'
            % (d, LINE, tx - TAG_W / 2, ty - TAG_H / 2, TAG_W, TAG_H, TAG_H, '穴' if umaban else '狙い'))


if __name__ == '__main__':               # その日の結果から当日の傾向を数える
    d = json.load(open(sys.argv[1])); R0 = int(sys.argv[2]); L = []
    for k in sorted(d, key=int):
        v = [x for x in d[k]['rows'] if x.get('c4')]; t3 = [x for x in v if x['chaku'] and x['chaku'] <= 3]; n = len(d[k]['rows'])
        if int(k) < R0 and len(v) >= 5 and t3:
            f = lambda x: (x['c4'] - 1) / (n - 1) < .5
            L.append(sum(map(f, t3)) / len(t3) - sum(map(f, v)) / len(v))
    k = keikou(L, json.load(open(os.path.join(HERE, SUU['川崎'])))['mu'])
    print('%d鞍から %s' % (len(L), {'-': 'まだ分からない（--nerai-kei は付けない）', '前': '前残り寄り → --nerai-kei 前', '差': '差し寄り → --nerai-kei 差'}[k]))
