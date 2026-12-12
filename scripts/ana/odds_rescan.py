# -*- coding: utf-8 -*-
"""これまで人気順位で測ってきた狙い目を、オッズで区切って測り直す。

  python3 scripts/ana/odds_rescan.py <base.jsonl> [--only セン馬] [--judge]

## なぜ

人気順位は**鞍ごとに意味が変わる**。11番人気は11頭以上の鞍にしか存在しない。
だから「人気薄 = 6番人気以降」で測ると、8頭立ての6番人気（オッズ20倍）と
16頭立ての6番人気（オッズ15倍）と、16頭立ての13番人気（オッズ200倍）が
同じ袋に入る。

セン馬で実際に起きた。

```
セン馬 × 11番人気以降（順位で切る）      +2.2pt    ← 消えたように見えた
セン馬 × オッズ15〜59倍 の11番人気以降  +196.7pt  ← 残っていた
```

オッズは鞍をまたいでも同じ尺度。**市場が付けた値段そのもの**なので、
「市場がどこで間違えているか」を直接見られる。

  市場の見立て = (1 ÷ オッズ) × 0.75     南関の単勝払戻率

## 出すもの

条件ごとに、オッズ帯の表を出す。各帯で

  実測の1着率 ／ 市場の見立て ／ その差 ／ 単勝回収 ／ 複勝回収 ／ 日数

**差が市場の見立てを上回っている帯だけが、買える候補**。
そのうえで judge.py の5つの関門にかける。層は**同じオッズ帯**から取る。
層を全体から取ると、オッズ帯の違いを条件の効果として読んでしまう。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SRC = sys.argv[1]


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


ONLY = opt('--only')
MINN = int(opt('--min-n', 200))
MINW = int(opt('--min-win', 8))
DOJUDGE = '--judge' in sys.argv

BANDS = [(1.0, 3), (3, 7), (7, 15), (15, 30), (30, 60), (60, 150), (150, 1e9)]
BLAB = ['〜2.9倍', '3.0〜6.9倍', '7.0〜14.9倍', '15〜29倍',
        '30〜59倍', '60〜149倍', '150倍〜']

# ── 測り直す条件 ──────────────────────────────────────────
# これまで人気順位で測ってきたもの。宣言・取り下げ・落としたものを全部入れる。
COND = [
    ('セン馬', lambda x: x['sx'] == 'セ'),
    ('セン馬 × 3〜4歳', lambda x: x['sx'] == 'セ' and x['age'] and 3 <= x['age'] <= 4),
    ('6〜7歳', lambda x: x['age'] and 6 <= x['age'] <= 7),
    ('8歳以上', lambda x: x['age'] and x['age'] >= 8),
    ('負担率 11.0〜11.8%', lambda x: x['load'] and 11.0 <= x['load'] < 11.8),
    ('負担率 12.6%以上', lambda x: x['load'] and x['load'] >= 12.6),
    ('鞍の中で重い側1/4', lambda x: x['wt_rank'] is not None and x['wt_rank'] <= .25),
    ('鞍の中で軽い側1/4', lambda x: x['wt_rank'] is not None and x['wt_rank'] > .75),
    ('母父父エンドスウィープ', lambda x: x['bmss'] == 'エンドスウィープ'),
    ('母父父エンドスウィープ × 道悪',
     lambda x: x['bmss'] == 'エンドスウィープ' and x['baba'] in ('不', '重')),
    ('母父父サンデーサイレンス', lambda x: x['bmss'] == 'サンデーサイレンス'),
    ('道悪（不・重）', lambda x: x['baba'] in ('不', '重')),
    ('中71日以上の休み明け', lambda x: x['rest'] and x['rest'] >= 71),
    ('前走から−2kg以上絞れた', lambda x: x['diff'] is not None and x['diff'] <= -2),
    ('前走から+2kg以上増えた', lambda x: x['diff'] is not None and x['diff'] >= 2),
    ('牝馬', lambda x: x['sx'] == '牝'),
    ('13頭以上の鞍', lambda x: x['n'] >= 13),
    ('1200m以下', lambda x: x['dist'] and x['dist'] <= 1200),
    ('1800m以上', lambda x: x['dist'] and x['dist'] >= 1800),
]


def ev(S, lb, pad=22):
    n = len(S)
    if not n:
        return print(f'  {lb:<{pad}} ―')
    w = sum(1 for x in S if x['ptan'])
    mk = sum(x['mk'] for x in S) / n
    hit, mkp = 100 * w / n, 100 * mk
    print(f'  {lb:<{pad}}{n:>6}頭 1着{w:>4}  実測{hit:>5.2f}% 市場{mkp:>5.2f}%'
          f' 差{hit-mkp:>+6.2f}pt  単{sum(x["ptan"] for x in S)/n:>6.1f}%'
          f' 複{sum(x["pfuku"] for x in S)/n:>5.1f}% {len({x["ymd"] for x in S}):>3}日')


def main():
    A = [json.loads(l) for l in open(SRC, encoding='utf-8')]
    print(f'\n■ 土台 {len(A):,}頭 {len({x["rid"] for x in A}):,}鞍 '
          f'{len({x["ymd"] for x in A})}日')
    print('\n── 層そのもの（オッズ帯ごと）──')
    for (lo, hi), lb in zip(BANDS, BLAB):
        ev([x for x in A if lo <= x['odds'] < hi], lb)

    cands = []
    for name, fn in COND:
        if ONLY and ONLY not in name:
            continue
        S = [x for x in A if fn(x)]
        print(f'\n═══ {name}　{len(S):,}頭 ═══')
        for (lo, hi), lb in zip(BANDS, BLAB):
            a = [x for x in S if lo <= x['odds'] < hi]
            b = [x for x in A if lo <= x['odds'] < hi]
            ev(a, lb)
            if len(a) >= MINN and sum(1 for x in a if x['ptan']) >= MINW:
                cands.append((f'{name} × {lb}', a, b))

    print(f'\n■ 母数{MINN}頭・1着{MINW}頭以上の候補 {len(cands)}通り')
    if DOJUDGE and cands:
        import judge as J
        print('=' * 76)
        ok = []
        for lb, S, POOL in cands:
            r = J.judge(S, POOL, lb, verbose=False)
            mark = '★通った' if r['pass'] else '　　　 '
            print(f"  {mark} {lb:<36}{r['n']:>5}頭 1着{r.get('win',0):>3}"
                  f" 単{r.get('tan',0):>6.1f}%（層{r.get('base',0):>5.1f}%）"
                  + ('' if r['pass'] else '  ' + ' / '.join(r['why'])[:48]))
            if r['pass']:
                ok.append((lb, S, POOL))
        print(f'\n  → 通った {len(ok)}通り')
        for lb, S, POOL in ok:
            J.judge(S, POOL, lb)


if __name__ == '__main__':
    main()
