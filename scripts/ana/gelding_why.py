# -*- coding: utf-8 -*-
"""セン馬の上振れが 11番人気以降で消える理由を分ける。

  python3 scripts/ana/gelding_why.py <payout.jsonl> [--judge]

## 何を確かめるか

セン馬 × 6〜10番人気は5つの関門を通った（1,232頭 1着40 単133.5%・層73.8%）。
ところが **11番人気以降は +2.2pt でほぼ消える**。
市場が一律にセン馬を割り引いているだけなら、帯の端まで効くはず。

## 使える材料が増えた

`exp_odds` は**実オッズ**だった。1着4,469頭のうち4,441頭（99.4%）が
単勝払戻と±10円で一致する。だから人気順位ではなく**オッズそのもの**で
割れる。順位は鞍ごとに意味が変わるが、オッズは変わらない。

オッズから市場の見立てを出す。

  市場の勝率 = (1 / オッズ) × 払戻率
  南関の単勝払戻率はおよそ 0.75

## 11番人気以降は構造的に偏っている

**11番人気は11頭以上の鞍にしか存在しない。**南関は完走12〜13頭が多いので、
「11番人気以降」は自動的に「大きい鞍の最下層」になる。
頭数をそろえずに帯で比べると、頭数の差を人気の差として読むことになる。

出すもの
  ① オッズ帯ごとの 1着率（実測 vs 市場の見立て）
  ② 頭数ごと
  ③ 距離ごと
  ④ R番号ごと（クラスの代わり。南関は1R〜5Rが下、10R〜12Rが上）
  ⑤ 11番人気以降が何に偏っているか
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gelding as G                                          # noqa: E402

TAKEOUT = 0.75          # 南関の単勝払戻率（概算）
DOJUDGE = '--judge' in sys.argv


def line(S, lb, pad=20):
    n = len(S)
    if not n:
        return print(f'  {lb:<{pad}} ―')
    w = sum(1 for x in S if x['ptan'])
    mk = sum(min(1.0, TAKEOUT / x['odds']) for x in S if x.get('odds')) / n
    print(f'  {lb:<{pad}}{n:>6}頭 1着{w:>4}'
          f'  実測{100*w/n:>5.2f}%  市場{100*mk:>5.2f}%  差{100*w/n-100*mk:>+5.2f}pt'
          f'  単{sum(x["ptan"] for x in S)/n:>6.1f}%')


def pair(SE, OT, lb, pad=20):
    print(f'  【{lb}】')
    line(SE, '    セン馬', pad)
    line(OT, '    牡・牝', pad)


def main():
    A = G.build()
    # 実オッズを足す（gelding.build は odds を持っていないので読み直す）
    import glob
    O = {}
    for f in sorted(glob.glob('data/samples/nankan_20*-*.jsonl')):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            for h in r['horses']:
                if h.get('exp_odds'):
                    O[(r['race_id'], h['umaban'])] = h['exp_odds']
    for x in A:
        x['odds'] = O.get((x['rid'], x['u']))
    A = [x for x in A if x.get('odds')]
    SE = [x for x in A if x['sx'] == 'セ']
    OT = [x for x in A if x['sx'] != 'セ']
    print(f'\n■ 南関4場 {len(A):,}頭（実オッズあり）　セン馬 {len(SE):,}頭')

    print('\n── ① オッズ帯ごと（順位ではなくオッズで割る）──')
    EDGE = [(0, 3), (3, 7), (7, 15), (15, 30), (30, 60), (60, 150), (150, 1e9)]
    LB = ['〜2.9倍', '3.0〜6.9倍', '7.0〜14.9倍', '15〜29倍',
          '30〜59倍', '60〜149倍', '150倍〜']
    for (lo, hi), lb in zip(EDGE, LB):
        pair([x for x in SE if lo <= x['odds'] < hi],
             [x for x in OT if lo <= x['odds'] < hi], lb)

    print('\n── ② 完走頭数ごと（人気薄だけ：6番人気以降）──')
    se = [x for x in SE if x['pop'] >= 6]
    ot = [x for x in OT if x['pop'] >= 6]
    for lo, hi, lb in ((6, 10, '6〜10頭'), (11, 12, '11〜12頭'),
                       (13, 14, '13〜14頭'), (15, 99, '15頭以上')):
        pair([x for x in se if lo <= x['n'] <= hi],
             [x for x in ot if lo <= x['n'] <= hi], lb)

    print('\n── ③ 距離ごと（6番人気以降）──')
    for lo, hi, lb in ((0, 1300, '〜1200m'), (1300, 1600, '1300〜1500m'),
                       (1600, 1800, '1600〜1700m'), (1800, 9999, '1800m以上')):
        pair([x for x in se if lo <= x['dist'] < hi],
             [x for x in ot if lo <= x['dist'] < hi], lb)

    print('\n── ④ R番号ごと（クラスの代わり・6番人気以降）──')
    for lo, hi, lb in ((1, 4, '1R〜4R'), (5, 8, '5R〜8R'), (9, 12, '9R〜12R')):
        rr = lambda S: [x for x in S if lo <= int(x['rid'][-2:]) <= hi]  # noqa: E731
        pair(rr(se), rr(ot), lb)

    print('\n── ⑤ 11番人気以降は何に偏っているか ──')
    for lb, S in (('6〜10番人気', [x for x in A if 6 <= x['pop'] <= 10]),
                  ('11番人気以降', [x for x in A if x['pop'] >= 11])):
        n = len(S)
        big = sum(1 for x in S if x['n'] >= 13) / n
        med = sorted(x['odds'] for x in S)[n // 2]
        print(f'  {lb:<14}{n:>6}頭  13頭以上の鞍が{100*big:>5.1f}%'
              f'  オッズの中央値 {med:>6.1f}倍'
              f'  平均頭数 {sum(x["n"] for x in S)/n:>4.1f}頭')

    print('\n── ⑥ 同じオッズ帯の中で、頭数をそろえる（セン馬）──')
    for lo, hi, lb in ((15, 60, 'オッズ15〜59倍'), (60, 1e9, 'オッズ60倍〜')):
        print(f'  【{lb}】')
        for nlo, nhi, nlb in ((6, 12, '12頭以下'), (13, 99, '13頭以上')):
            a = [x for x in SE if lo <= x['odds'] < hi and nlo <= x['n'] <= nhi]
            b = [x for x in OT if lo <= x['odds'] < hi and nlo <= x['n'] <= nhi]
            line(a, f'    セ {nlb}', 22)
            line(b, f'    牡牝 {nlb}', 22)

    if DOJUDGE:
        import judge as J
        print('\n' + '=' * 72)
        for lo, hi, lb in ((15, 60, 'オッズ15〜59倍'), (60, 1e9, 'オッズ60倍〜'),
                           (7, 15, 'オッズ7〜14.9倍')):
            P = [x for x in A if lo <= x['odds'] < hi]
            J.judge([x for x in P if x['sx'] == 'セ'], P, f'セン馬 × {lb}')


if __name__ == '__main__':
    main()
