"""当日の流れ ── 終わった鞍で「人気のわりに来ている馬の型」を数え、残りの鞍の当てはまる馬を出す（2027-01-01・ユーザー
「たとえば今日なら６歳馬が来まくったわけ」「そういうの考慮できる？」）。

  python3 scripts/ana/nagare.py 2027-01-02 [--ven 川崎] [--made 6]     # --made ＝ 6R まで終わった所で見る

見る型は 年齢（2〜6・7歳以上）／性（牡セ・牝）／枠（1〜4・5〜8）だけ。型を増やすと偶然を拾うので足さない。
「人気なら」は川崎 2026/12/14〜18・2027/1/1 の人気ごとの3着内率（KITAI）から出した頭数。
来ている ＝ 5頭以上走って、3着内が人気なら より 1.5頭以上多い型。
★ **旗が立ったあとの次の1鞍は、同じ6日で46頭・3着内13（人気どおりなら13.5）。人気より上にはなっていない。** 知るための数で、買う理由にはしない。
  （1/1 の6歳は 7Rのあと旗が立ち、残り9頭で3着内4・人気どおりなら2.9。12/16・12/17 の5歳は逆に残りで0）
画面に出すだけで、図には触らない。
"""
import sys, os, re, json, tempfile, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import harvest as H

JYO = {'川崎': '21', '大井': '20', '船橋': '19', '浦和': '18'}
KITAI = json.load(open(os.path.join(HERE, 'nagare_kitai.json')))
MARU = lambda n: chr(0x245f + n)
kita = lambda nk: KITAI[str(min(nk or 12, 12))]


def kata(age, sex, waku):
    return ['%d歳' % age if age < 7 else '7歳以上', '牝' if sex == '牝' else '牡・セン', '内枠(1〜4)' if waku <= 4 else '外枠(5〜8)']


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'): print(__doc__); return
    g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    d = dt.date.fromisoformat(a[0]); ven = g('--ven', '川崎'); made = int(g('--made', 12))
    t = H.rk('https://keiba.rakuten.co.jp/race_card/list/RACEID/%s0000000000' % d.strftime('%Y%m%d'))
    b = sorted({x[:16] for x in re.findall(r'(%s%s\d{8})' % (d.strftime('%Y%m%d'), JYO[ven]), t)})
    if not b: sys.exit('%s の %s の開催が見つからない' % (d, ven))
    b = b[0]
    P = {}; org = H.rk
    def rk(u, *x, **k): P[u] = org(u, *x, **k); return P[u]
    H.rk = rk; H.DATA = tempfile.mkdtemp(); out = sys.stdout; sys.stdout = open(os.devnull, 'w')
    try: H.do_res(b, 'x')
    finally: sys.stdout = out; H.rk = org
    f = os.path.join(H.DATA, 'x_res.json'); res = json.load(open(f)) if os.path.exists(f) else {}
    res = {int(R): v for R, v in res.items() if v.get('rows') and int(R) <= made}
    page = {int(u[-2:]): re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t)) for u, t in P.items()}
    C = collections.defaultdict(lambda: [0, 0, 0, 0.0, []])
    for R, v in sorted(res.items()):
        A = {m[0]: (m[1], int(m[2])) for m in reversed(re.findall(r'([ァ-ヶー]{2,}) ([牡牝セ騸扇])(\d{1,2})', page.get(R, '')))}
        for r in v['rows']:
            if not r['chaku'] or r['name'] not in A: continue
            for k in kata(A[r['name']][1], A[r['name']][0], r['waku']):
                c = C[k]; c[0] += 1; c[1] += r['chaku'] == 1; c[2] += r['chaku'] <= 3; c[3] += kita(r['nk'])
                if r['chaku'] <= 3: c[4].append('%dR%s' % (R, MARU(r['ub'])))
    print('%s %s ── 終わった %d鞍の流れ（3着内の数と、人気どおりならの数）' % (d, ven, len(res)))
    hot = []
    for k in sorted(C):
        n, w, p, e, l = C[k]; s = n >= 5 and p - e >= 1.5
        if s: hot.append(k)
        print('  %s %-9s %3d頭 %d勝 3着内%2d ／ 人気なら%4.1f （%+.1f） %s' % ('★' if s else '　', k, n, w, p, e, p - e, ' '.join(l) if s else ''))
    if len(res) < 4: print('まだ4鞍に届かないので、流れとは言わない'); return
    if not hot: print('人気よりはっきり来ている型は無い'); return
    print('来ている型 … %s。残りの鞍で当てはまる馬' % '・'.join(hot))
    nen = [k for k in hot if '歳' in k] or hot
    for R in range(max(res) + 1, 13):
        u = H.flat(H.rk('https://keiba.rakuten.co.jp/race_card/list/RACEID/%s%02d' % (b, R)))
        Q = re.split(r'(?<!\d)(\d{1,2}) - ◎ ', u); L = []           # 「馬番 - ◎」で1頭ずつ切る
        for ub, x in zip(Q[1::2], Q[2::2]):
            m = re.search(r'([牡牝セ騸扇])(\d{1,2}) [^ ]*毛', x)
            if m: L.append((int(ub), m[1], int(m[2])))
        n = len(L)
        # 枠は型の行だけで見る。年齢の型があれば年齢で、無ければ性で当てはめる
        T = [MARU(ub) for ub, x, r in L if any(k in nen for k in kata(r, x, 1)[:2])]
        print('  %2dR %s' % (R, ' '.join(T) or '−') if n else '  %2dR 出馬表が読めない' % R)


if __name__ == '__main__':
    main()
