# -*- coding: utf-8 -*-
"""ひと開催ぶんの穴傾向を出す。

  python3 scripts/ana/kawasaki_ana.py <raw.jsonl> <payout.jsonl> <odds.jsonl>
      [--ba 川崎] [--lo 15] [--split 20270101]

## 何をするものか

これは**検定の道具ではない**。ひと開催は60鞍ほどしかなく、人気薄の1着率は
1〜2%なので、1着は多くても10頭前後しか出ない。judge.py の5つの関門は通らない。

**いま何が起きているかを正確に数えるため**の道具。
「荒れている気がする」を、数字と頭数に置き換える。

出すもの
  ① 開催ごとの荒れ具合（オッズ帯別の1着・3着内・回収）
  ② 穴が来たときの4角位置
  ③ 枠
  ④ 鞍の中の馬体重順位
  ⑤ 距離・馬場
  ⑥ 騎手・厩舎
  ⑦ 穴で来た馬を全部並べる（何頭で語っているかを隠さない）

穴の線は --lo（既定15倍）以上。人気順位ではなくオッズで切る（CLAUDE.md）。
"""
import json
import re
import sys
from collections import defaultdict, Counter


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


RAW, PAY, ODDS = sys.argv[1], sys.argv[2], sys.argv[3]
BA = opt('--ba', '川崎')
LO = float(opt('--lo', 15))
SPLIT = opt('--split')


def groups(s):
    """'(4,*10,13)(2,7)5' → [[4,10,13],[2,7],[5]] 並びは内→外"""
    out, i = [], 0
    while i < len(s or ''):
        c = s[i]
        if c == '(':
            j = s.find(')', i)
            g = [int(x) for x in re.findall(r'\d+', s[i:j + 1])]
            if g:
                out.append(g)
            i = j + 1
        elif c.isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            out.append([int(s[i:j])])
            i = j
        else:
            i += 1
    return out


def waku(u, n):
    if n < 8:
        return u
    base, rem = divmod(n, 8)
    cnt = [base + (1 if (8 - i) < rem else 0) for i in range(1, 9)]
    s = 0
    for i, c in enumerate(cnt, 1):
        s += c
        if u <= s:
            return i
    return 8


def build():
    P, O = {}, {}
    for l in open(PAY, encoding='utf-8'):
        d = json.loads(l)
        P[d['rid']] = d
    for l in open(ODDS, encoding='utf-8'):
        d = json.loads(l)
        O[d['rid']] = {x['nm']: x for x in d['o']}
    out = []
    for l in open(RAW, encoding='utf-8'):
        r = json.loads(l)
        if r['ba'] != BA:
            continue
        ent = [e for e in r['e'] if str(e.get('f', '')).isdigit()]
        n = len(ent)
        if n < 6:
            continue
        pos, rank = {}, 1
        for g in groups(r.get('c4')):
            for u in g:
                pos[u] = (rank - 1) / (n - 1) if n > 1 else 0
            rank += len(g)
        ws = [int(e['wt']) for e in ent if str(e.get('wt', '')).isdigit()]
        order = sorted([e for e in ent if str(e.get('wt', '')).isdigit()],
                       key=lambda e: -int(e['wt']))
        wr = {e['nm']: i / (len(order) - 1) for i, e in enumerate(order)} \
            if len(order) > 1 else {}
        pay = P.get(r['rid'], {})
        od = O.get(r['rid'], {})
        for e in ent:
            u = int(e['u'])
            o = od.get(e['nm'], {}).get('tan')
            m = re.match(r'(牡|牝|セ)(\d+)', e.get('sx') or '')
            out.append(dict(
                rid=r['rid'], ymd=r['ymd'], R=r['R'], n=n, dist=r.get('dist'),
                baba=r.get('baba'), u=u, nm=e['nm'], f=int(e['f']),
                pop=int(e['pop']) if str(e.get('pop', '')).isdigit() else None,
                odds=o, mk=(min(1.0, .75 / o) if o else None),
                ptan=pay.get('tan', {}).get(str(u), 0),
                pfuku=pay.get('fuku', {}).get(str(u), 0),
                c4=pos.get(u), waku=waku(u, n),
                wt=(int(e['wt']) if str(e.get('wt', '')).isdigit() else None),
                wt_rank=wr.get(e['nm']),
                sx=(m.group(1) if m else None),
                age=(int(m.group(2)) if m else None),
                jk=e.get('jk'), tr=e.get('tr')))
    return out


def ev(S, lb, pad=18):
    if not S:
        return print(f'  {lb:<{pad}} ―')
    n = len(S)
    w = sum(1 for x in S if x['ptan'])
    t3 = sum(1 for x in S if x['f'] <= 3)
    print(f'  {lb:<{pad}}{n:>4}頭 1着{w:>3} 3着内{t3:>3}（{100*t3/n:>4.1f}%）'
          f' 単{sum(x["ptan"] for x in S)/n:>6.1f}% 複{sum(x["pfuku"] for x in S)/n:>6.1f}%')


def main():
    A = build()
    A = [x for x in A if x['odds']]
    Z = [x for x in A if x['odds'] >= LO]
    days = sorted({x['ymd'] for x in A})
    meets = {}
    if SPLIT:
        meets['前開催'] = [x for x in A if x['ymd'] < SPLIT]
        meets['今開催'] = [x for x in A if x['ymd'] >= SPLIT]
    else:
        meets['全体'] = A
    print(f'\n■ {BA}　{len(A):,}頭 {len({x["rid"] for x in A})}鞍 {len(days)}日'
          f'　穴＝単勝{LO:.0f}倍以上 {len(Z):,}頭')

    print('\n══ ① 開催ごと・オッズ帯ごと ══')
    BANDS = [(1, 3, '〜2.9倍'), (3, 7, '3.0〜6.9倍'), (7, 15, '7.0〜14.9倍'),
             (15, 30, '15〜29倍'), (30, 60, '30〜59倍'),
             (60, 150, '60〜149倍'), (150, 1e9, '150倍〜')]
    for mk, M in meets.items():
        print(f'\n【{mk}】{len({x["rid"] for x in M})}鞍 {len({x["ymd"] for x in M})}日')
        for lo, hi, lb in BANDS:
            ev([x for x in M if lo <= x['odds'] < hi], lb)

    print('\n══ ② 穴の4角位置 ══')
    for mk, M in meets.items():
        print(f'【{mk}】')
        ZM = [x for x in M if x['odds'] >= LO and x['c4'] is not None]
        for lo, hi, lb in ((0, 1 / 3, '前（上位1/3）'), (1 / 3, 2 / 3, '中団'),
                           (2 / 3, 1.01, '後ろ（下位1/3）')):
            ev([x for x in ZM if lo <= x['c4'] < hi], '  ' + lb, 20)

    print('\n══ ③ 穴の枠 ══')
    for mk, M in meets.items():
        print(f'【{mk}】')
        ZM = [x for x in M if x['odds'] >= LO]
        for lo, hi, lb in ((1, 2, '1〜2枠'), (3, 4, '3〜4枠'),
                           (5, 6, '5〜6枠'), (7, 8, '7〜8枠')):
            ev([x for x in ZM if lo <= x['waku'] <= hi], '  ' + lb, 20)

    print('\n══ ④ 穴の馬体重（鞍の中の順位。0.00が最重量）══')
    for mk, M in meets.items():
        print(f'【{mk}】')
        ZM = [x for x in M if x['odds'] >= LO and x['wt_rank'] is not None]
        for lo, hi, lb in ((0, .25, '重い側1/4'), (.25, .75, '中'),
                           (.75, 1.01, '軽い側1/4')):
            ev([x for x in ZM if lo <= x['wt_rank'] < hi], '  ' + lb, 20)

    print('\n══ ⑤ 距離と馬場（穴だけ）══')
    for lb, fn in (('〜1200m', lambda x: x['dist'] <= 1200),
                   ('1300〜1500m', lambda x: 1300 <= x['dist'] <= 1500),
                   ('1600m以上', lambda x: x['dist'] >= 1600)):
        ev([x for x in Z if x['dist'] and fn(x)], lb)
    for b in sorted({x['baba'] for x in A if x['baba']}):
        ev([x for x in Z if x['baba'] == b], f'馬場 {b}')

    print('\n══ ⑥ 穴を持ってきた騎手・厩舎（3着内に入った穴）══')
    for key, lab in (('jk', '騎手'), ('tr', '厩舎')):
        c = Counter(x[key] for x in Z if x['f'] <= 3 and x[key])
        tot = Counter(x[key] for x in Z if x[key])
        print(f'  【{lab}】3着内の多い順')
        for k, v in c.most_common(8):
            print(f'    {k:<10}{v:>2}/{tot[k]:>3}頭')

    print(f'\n══ ⑦ 3着内に来た穴（{LO:.0f}倍以上）を全部 ══')
    H = sorted([x for x in Z if x['f'] <= 3], key=lambda x: (x['ymd'], x['R']))
    print(f'  {len(H)}頭')
    for x in H:
        pay = x['ptan'] or x['pfuku']
        c4 = f"{x['c4']:.2f}" if x['c4'] is not None else ' ―  '
        wr = f"{x['wt_rank']:.2f}" if x['wt_rank'] is not None else ' ― '
        pp = f"{x['pop']:>3}" if x['pop'] is not None else '  ?'
        wt = f"{x['wt']}" if x['wt'] is not None else '  ?'
        print(f"  {x['ymd'][4:6]}/{x['ymd'][6:]} {x['R']:>2}R {x['nm']:<13}"
              f"{pp}人 {x['odds']:>6.1f}倍 {x['f']}着 4角{c4}"
              f" {x['waku']}枠 {wt}kg 体重順{wr}"
              f"  {x['jk'] or '?':<5}{x['tr'] or '?':<5} 払{pay:>6}")


if __name__ == '__main__':
    main()
