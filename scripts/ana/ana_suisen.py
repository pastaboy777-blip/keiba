"""川崎の鞍ごとに、6番人気以下から穴を1頭（と2・3番手）選ぶ（ルール147）。

  python3 scripts/ana/ana_suisen.py <junbi の出力フォルダ>            # _card/card.json を読む。日と場はフォルダの親の名前（20270103_kawa）から
  python3 scripts/ana/ana_suisen.py <フォルダ> --day 20270103 --r 5   # 日を言う・1鞍だけ
  python3 scripts/ana/ana_suisen.py <フォルダ> --kensa                # 出馬表から作った材料が、評価に使った材料（結果の頁から作ったもの）と同じか数える。その日の結果が手元にある日だけ（フォルダの代わりに harvest_kako5/kawa<日>.json と --day でもよい）

材料と式は ev_ana_4ba.py と同じ関数。過去走は手元の結果（harvest_*3y）を馬名で引き、手元に無い南関の走だけ出馬表の過去走で足す（上がりの偏差と外々の印は出せないので空）。
点数 ＝ 3着内の見込み ÷ その人気の馬のふつうの3着内率。点数は「人気のわりに来る」で、いちばん来やすい馬ではない（3着内率は6番人気をそのまま選ぶほうが高い）。
人気がまだ無い鞍と、票が薄くて順番が付いていない鞍は「仮」：人気を使わない部分だけで全馬を並べる。この中で6番人気以下になった馬が候補。
"""
import sys, os, re, json, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ev_ana_4ba as F
M = json.load(open(os.path.join(HERE, 'ana_suisen.json')))
NAN = {v: k for k, v in F.VEN.items()}; BABA = {'良': '良', '稍': '稍重', '重': '重', '不': '不良'}
KYO = (1.05, 1.12)          # 強さの境。評価の後ろの期間で選ばれた馬の点数の3分の1ずつ
assert M['zai'] == F.ZAI


def kara(q):
    """出馬表の過去走1本 → 材料の形（同じ鞍のほかの馬が要るものは None）"""
    m = max(1, q['n'] - 1); t = [x for x in q['tsuka'] or [] if x]; k = 1 if q['venue'] == '川崎' and q['dist'] == 900 and len(t) == 3 else 0      # 川崎900mは結果の頁の角が1つ少ない
    return dict(day='20' + q['date'].replace('.', ''), v=NAN[q['venue']], dist=q['dist'], baba=BABA.get((q['baba'] or '良')[0], '良'), chaku=q['chaku'], rc=(q['chaku'] - 1) / m, c4=min(1., (t[-1] - 1) / m) if t else None, c1=min(1., (t[k] - 1) / m) if t else None, ag=None,
                sa=0. if q['chaku'] == 1 else min(5., q['sa'] / (q['dist'] / 1000)) / math.sqrt(q['n'] / 10) if q['sa'] is not None else None, nr=(q['nk'] - 1) / m if q['nk'] else None, soto=0., jk=None)


def rireki(h, KAKO, day, tashi):
    L = list(KAKO.get(h['name'], [])); aru = {p['day'] for p in L}
    for q in h['past']:
        d = '20' + q['date'].replace('.', '')
        if q['venue'] in NAN and q['chaku'] and d not in aru and d < day: L.append(kara(q)); tashi.append((h['name'], q['venue'], d))
    return F.mae5(sorted(L, key=lambda p: p['day'], reverse=True), day)


def riyuu(h, x, c, q, r):
    """効いた順に短い理由（＋に効いていて、言葉どおりになっているものだけ）"""
    z = dict(zip(F.ZAI, x)); w = dict(zip(F.ZAI, c)); p = q[0] if q else None; g = lambda *k: sum(w[i] for i in k); ok = lambda v, f: v is not None and f(v); L = []
    L.append((g('着差', '着差の順', '着差の最高'), ok(z['着差の順'], lambda v: v <= .4), '近走の負け方が小さい'))
    L.append((g('上がりの偏差', '上がりの順'), ok(z['上がりの偏差'], lambda v: v <= -.2), '近走の終いが速いほう'))
    L.append((g('最初の角', '4角の位置', '4角の位置の順', '先行争い'), ok(z['最初の角'], lambda v: v <= .35), '近走で最初の角を前で回っている'))
    L.append((g('乗り替わり'), bool(p and p['jk'] and p['jk'] != r['jk']), '騎手が上がる（%s→%s）' % (p['jk'] if p else '', r['jk'])))
    L.append((g('騎手'), z['騎手'] > .01, '%sは人気より持ってくる' % r['jk']))
    L.append((g('厩舎'), z['厩舎'] > .01, '%s厩舎は人気より持ってくる' % r['tr']))
    L.append((g('距離の増減'), ok(z['距離の増減'], lambda v: v < 0), '距離短縮（%s→%dm）' % (p['dist'] if p else '', r['dist'])))
    L.append((g('前走 人気より上の着'), ok(z['前走 人気より上の着'], lambda v: v >= .15), '前走は人気より上の着順'))
    L.append((g('枠番'), h['waku'] <= 3, '内の枠'))
    return [t for v, f, t in sorted(L, key=lambda t: -t[0]) if f and v > .01][:3]


def mono(card, day, v):
    """→ 鞍番号 → (馬の一覧, 材料, 過去走), 出馬表で足した走"""
    L = [r for r in F.yomu() if r['day'] < day]; T = []; tashi = []; J = {}
    for R in sorted(card, key=int):
        c = card[R]; H = c['horses']; keshi = [h['name'] for h in H if h.get('odds') is None] if any(h.get('odds') for h in H) else []          # ほかの馬にオッズがあるのに空 ＝ 取消。0.0 は票がまだ無いだけで、走る
        H = [dict(ub=h['ub'], waku=h['waku'], name=h['name'], nin=h.get('nin') or None, past=h['past'], jk=re.sub(r'^[^\w]+', '', h['jk'] or ''), tr=h['tr']) for h in H if h['name'] not in keshi]
        J[R] = dict(R=int(R), v=v, day=day, dist=c['dist'], n=len(H), rows=H, keshi=keshi)
    for d, _, KAKO, jk, tr in F.nagasu(L + [dict(day=day, rows=[])]):
        if d == day: break
    ji = {k.replace(' ', ''): k for k in jk}          # 結果の頁は「武 豊」「所 蛍」と空きが入る
    for r in J.values():
        for h in r['rows']: h['jk'] = ji.get(h['jk'], h['jk'])
        r['P'] = {h['name']: rireki(h, KAKO, day, tashi) for h in r['rows']}; r['X'] = F.zairyo(r, r['P'], jk, tr)
    return J, tashi, max((x['day'] for x in L), default='')


def kiku(r, h):
    """材料ごとの効き（対数オッズ）"""
    x = np.array([np.nan if t is None else t for t in r['X'][h['ub']]], float); mu, sd, b = (np.array(M[k]) for k in ('mu', 'sd', 'b'))
    return (np.where(np.isnan(x), mu, x) - mu) / sd * b[1:]


def narabe(r):
    """→ (仮の理由か '', [(点数, 馬, 効き)] 高い順)"""
    H = r['rows']; k = [h['nin'] for h in H]; out = []
    kari = '人気がまだ無い' if not any(k) else '票の入っていない馬がいる' if not all(k) else '票が薄く、同じ人気の馬が多い' if len(set(k)) < .8 * len(k) else ''
    for h in H:
        c = kiku(r, h)
        if kari: out.append((math.exp(M['b'][0] + c.sum()), h, c)); continue
        if h['nin'] < 6: continue
        k = F.cell(h['nin'], r['n']); e = M['tb']['%s/%d/%d' % (r['v'], *k)]; out.append((1 / (1 + math.exp(-(math.log(e / (1 - e)) + M['b'][0] + c.sum()))) / e, h, c))
    return kari, sorted(out, key=lambda t: (-t[0], t[1]['nin'] or 99, t[1]['ub']))


def dasu(r):
    kari, L = narabe(r); print('%2dR %dm %d頭%s%s' % (r['R'], r['dist'], r['n'], '　仮（%s）' % kari if kari else '', '　取消扱い %s' % '・'.join(r['keshi']) if r['keshi'] else ''))
    if not L: print('   6番人気以下の馬がいない'); return
    for i, (s, h, c) in enumerate(L[:5 if kari else 3]):
        w = riyuu(h, r['X'][h['ub']], c, r['P'][h['name']], dict(h, dist=r['dist'])); k = len(r['P'][h['name']])
        w += ['南関の走なし（騎手・厩舎・枠だけで付けた点数）'] if not k else ['南関の走が%d本だけ' % k] if k < 3 else []
        print('   %s %2d %s%s%s　%s' % ('候補' if kari else '◎' if not i else ' %d' % (i + 1), h['ub'], h['name'], '（いま%d人気）' % h['nin'] if kari and h['nin'] else '' if kari else '（%d人気）' % h['nin'], '' if kari or i else '　強さ：%s' % ('強い' if s >= KYO[1] else 'ふつう' if s >= KYO[0] else '弱い'), '・'.join(w) or '目立つ材料なし'))


def kensa(J, day, v):
    """評価に使った材料（結果の頁から）と、出馬表からの材料を1つずつ比べる"""
    D = {}
    for d, T, KAKO, jk, tr in F.nagasu([r for r in F.yomu() if r['day'] <= day]):
        if d == day: D = {r['R']: (r, F.zairyo(r, {h['name']: F.mae5(KAKO.get(h['name'], []), d) for h in r['rows']}, jk, tr)) for r in T if r['v'] == v}; break
    n = c = 0
    for r in J.values():
        if r['R'] not in D: continue
        q, X = D[r['R']]; U = {h['name']: h['ub'] for h in q['rows']}; z = []
        for h in r['rows']:
            if h['name'] not in U: z.append('%s は結果に無い' % h['name']); continue
            for k, x, y in zip(F.ZAI, r['X'][h['ub']], X[U[h['name']]]):
                n += 1; o = x == y or (x is not None and y is not None and abs(x - y) < 1e-9); c += o
                if not o: z.append('%d %s %s→%s' % (h['ub'], k, *('空' if t is None else '%.3f' % t for t in (y, x))))
        print('%2dR 違い %d %s' % (r['R'], len(z), ' ／ '.join(z[:6])))
    print('同じ %d/%d' % (c, n))


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0].startswith('-'): sys.exit(__doc__)
    op = lambda k: a[a.index(k) + 1] if k in a else None
    f = os.path.abspath(a[0]); fj = f if f.endswith('.json') else os.path.join(f, '_card', 'card.json'); m = re.search(r'(\d{8})_(kawa|ooi|funa|ura)', f) or re.search(r'()(kawa|ooi|funa|ura)\d{8}', f); day = op('--day') or (m and m.group(1)); v = m.group(2) if m else 'kawa'
    if not day: sys.exit('日が分からない。--day 20270103 のように言ってください')
    if v != 'kawa': sys.exit('川崎だけ。ほかの場は線を通っていない（ルール147）')
    J, tashi, made = mono(json.load(open(fj)), day, v)
    if '--kensa' in a: kensa(J, day, v); sys.exit()
    print('%s 川崎　手元の結果は %s まで%s' % (day, made, '。手元に無い南関の走 %d本は出馬表から足した（終いの材料は空）' % len(tashi) if tashi else ''))
    for R, r in J.items():
        if op('--r') in (None, R): dasu(r)
