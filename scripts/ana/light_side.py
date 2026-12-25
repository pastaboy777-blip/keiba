# -*- coding: utf-8 -*-
"""鞍の中で軽い側を測る。

  python3 scripts/ana/light_side.py <base.jsonl> [--judge] [--cells]

## きっかけ

2026-12-25 大井9R（不良・1200m・14頭・牝馬限定）で、
1着が鞍の最軽量434kg（中央値480kgより-46kg・鞍内順位1.00）だった。
4着0.77・6着0.85も軽い側。127.7倍。

宣言中の条件は「重い側1/4 × オッズ60〜149倍」なので、真逆を指していた。

## ただし全体では軽い側は負けている

60〜149倍の層で、軽い側1/4は -0.15pt・単59.0%。重い側1/4の +0.57pt・単129.4% と
正反対。だから「軽い側が効く」とすれば、**どこかの条件の中でだけ**になる。

## 試す切り口は先に決める（あとから選ばない）

  馬場     良 / 稍 / 重 / 不
  距離     〜1200 / 1300〜1500 / 1600〜1700 / 1800〜
  牝馬限定  完走馬が全部 牝 の鞍か
  頭数     〜12頭 / 13頭以上

オッズ帯は 30〜59 / 60〜149 の2つだけに絞る（CLAUDE.md「ズブ穴を探す場所は
30〜149倍」）。試すセルの数を先に数えて、いくつ通ったかと並べて報告する。
**数百通り試せばいくつかは通る。** 通った数が偶然の期待より多いかを見る。
"""
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SRC = sys.argv[1]
DOJUDGE = '--judge' in sys.argv

BANDS = [(30, 60, 'オッズ30〜59倍'), (60, 150, 'オッズ60〜149倍')]


def load():
    A = [json.loads(l) for l in open(SRC, encoding='utf-8')]
    # 鞍ごとの性別構成
    sx = defaultdict(set)
    for x in A:
        if x['sx']:
            sx[x['rid']].add(x['sx'])
    for x in A:
        s = sx.get(x['rid'], set())
        x['all_mare'] = (s == {'牝'})
    return A


def ev(S, lb, pad=26):
    if not S:
        return print(f'  {lb:<{pad}} ―')
    n = len(S)
    w = sum(1 for x in S if x['ptan'])
    mk = 100 * sum(x['mk'] for x in S) / n
    hit = 100 * w / n
    print(f'  {lb:<{pad}}{n:>5}頭 1着{w:>3} 実測{hit:>5.2f}% 市場{mk:>5.2f}%'
          f' 差{hit-mk:>+5.2f}pt 単{sum(x["ptan"] for x in S)/n:>6.1f}%'
          f' 複{sum(x["pfuku"] for x in S)/n:>5.1f}% {len({x["ymd"] for x in S}):>3}日')


SLICES = [
    ('馬場 良', lambda x: x['baba'] == '良'),
    ('馬場 稍', lambda x: x['baba'] == '稍'),
    ('馬場 重', lambda x: x['baba'] == '重'),
    ('馬場 不', lambda x: x['baba'] == '不'),
    ('〜1200m', lambda x: x['dist'] and x['dist'] <= 1200),
    ('1300〜1500m', lambda x: x['dist'] and 1300 <= x['dist'] <= 1500),
    ('1600〜1700m', lambda x: x['dist'] and 1600 <= x['dist'] <= 1700),
    ('1800m以上', lambda x: x['dist'] and x['dist'] >= 1800),
    ('牝馬限定', lambda x: x['all_mare']),
    ('牝馬限定でない', lambda x: not x['all_mare']),
    ('〜12頭', lambda x: x['n'] <= 12),
    ('13頭以上', lambda x: x['n'] >= 13),
    ('不 × 〜1200m', lambda x: x['baba'] == '不' and x['dist'] and x['dist'] <= 1200),
    ('不・重 × 〜1200m',
     lambda x: x['baba'] in ('不', '重') and x['dist'] and x['dist'] <= 1200),
    ('不・重 × 牝馬限定', lambda x: x['baba'] in ('不', '重') and x['all_mare']),
    ('〜1200m × 牝馬限定', lambda x: x['dist'] and x['dist'] <= 1200 and x['all_mare']),
    ('不・重 × 〜1200m × 牝馬限定',
     lambda x: x['baba'] in ('不', '重') and x['dist'] and x['dist'] <= 1200
     and x['all_mare']),
]


def main():
    A = load()
    L = [x for x in A if x['wt_rank'] is not None and x['wt_rank'] > .75]
    print(f'\n■ 土台 {len(A):,}頭　軽い側1/4 {len(L):,}頭'
          f'　牝馬限定の鞍 {len({x["rid"] for x in A if x["all_mare"]}):,}鞍')

    print('\n── まず全体。軽い側1/4をオッズ帯で ──')
    for lo, hi, lb in [(1, 3, '〜2.9倍'), (3, 7, '3.0〜6.9倍'), (7, 15, '7.0〜14.9倍'),
                       (15, 30, '15〜29倍'), (30, 60, '30〜59倍'),
                       (60, 150, '60〜149倍'), (150, 1e9, '150倍〜')]:
        B = [x for x in A if lo <= x['odds'] < hi and x['wt_rank'] is not None]
        S = [x for x in B if x['wt_rank'] > .75]
        base = sum(x['ptan'] for x in B) / len(B)
        ev(S, f'{lb}（層 単{base:.1f}%）')

    cells = []
    for blo, bhi, blab in BANDS:
        print(f'\n═══ {blab} の中で、軽い側1/4を切り口ごとに ═══')
        B = [x for x in A if blo <= x['odds'] < bhi and x['wt_rank'] is not None]
        base = sum(x['ptan'] for x in B) / len(B)
        print(f'  （この帯の層 {len(B):,}頭 単{base:.1f}%）')
        for name, fn in SLICES:
            BB = [x for x in B if fn(x)]
            if len(BB) < 150:
                continue
            S = [x for x in BB if x['wt_rank'] > .75]
            ev(S, name)
            if len(S) >= 150 and sum(1 for x in S if x['ptan']) >= 5:
                cells.append((f'軽い側1/4 × {blab} × {name}', S, BB))

    print(f'\n■ 試したセル {len(cells)}通り（母数150頭・1着5頭以上のもの）')
    if DOJUDGE and cells:
        import judge as J
        print('=' * 76)
        ok = []
        for lb, S, POOL in cells:
            r = J.judge(S, POOL, lb, verbose=False)
            mark = '★通った' if r['pass'] else '　　　 '
            print(f"  {mark} {lb:<44}{r['n']:>5}頭 1着{r.get('win',0):>3}"
                  f" 単{r.get('tan',0):>6.1f}%（層{r.get('base',0):>5.1f}%）"
                  + ('' if r['pass'] else '  ' + ' / '.join(r['why'])[:40]))
            if r['pass']:
                ok.append((lb, S, POOL))
        print(f'\n  → 通った {len(ok)}/{len(cells)}通り'
              f'　（偶然なら5%前後＝{0.05*len(cells):.1f}通りが期待値）')
        for lb, S, POOL in ok:
            J.judge(S, POOL, lb)


if __name__ == '__main__':
    main()
