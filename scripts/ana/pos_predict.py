# -*- coding: utf-8 -*-
"""当日の4角位置を、前日に分かる材料でどこまで当てられるかを測る。

  python3 scripts/ana/pos_predict.py <history.jsonl> [--ba 川崎] [--min-runs 3]

## なぜこれを測るのか

2027-01-02 に川崎の2開催（76鞍823頭）を測って、こうなった。

```
当日の4角で上位20%の穴   44頭 3着内54.5% 複374.5%   ← 終わってから分かる
ふだん前（過去5走中央値）の穴 31頭 3着内19.4% 複 67.1%   ← 前日に分かる
```

**馬場の読みは当たっている。落ちているのは「誰が前に行くか」の予想。**
ここを上げれば、同じ馬場の読みがそのまま回収に変わる。

## 絶対と相対を分けて測る

CLAUDE.md の「測るのは馬ではなく、鞍の中の配置」をここに当てる。

  絶対  ふだんの位置そのもの（0.20なら前の馬）
  相対  **その鞍の中で、ふだんの位置が何番目に前か**

12頭立てで全員がふだん0.2の鞍なら、0.20は前ではなく平均。
逆に全員0.8の鞍なら0.50でも先頭になる。**物差しが毎回変わる。**

出すもの
  ① ふだんの位置（絶対）で、当日 上位1/3 に入る率
  ② 鞍の中の順位（相対）で、同じもの
  ③ 前に行く馬が何頭いるか（ahead）で、同じもの
  ④ 枠・頭数・距離を足したときの変化
  ⑤ 相対と絶対のどちらが当たるか（同じ頭数で比べる）
"""
import json
import statistics as st
import sys
from collections import defaultdict


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


SRC = sys.argv[1]
BA = opt('--ba')
MINRUNS = int(opt('--min-runs', 3))
LOOK = 5                     # 過去何走を見るか


def positions(r, n):
    """4角の正規化位置。c4 はリスト（馬番が通過順）か文字列（括弧つき）"""
    c4 = r.get('c4')
    if isinstance(c4, list):
        return {int(u): i / (n - 1) for i, u in enumerate(c4)} if n > 1 else {}
    import re
    out, i = [], 0
    s = c4 or ''
    while i < len(s):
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
    pos, rank = {}, 1
    for g in out:
        for u in g:
            pos[u] = (rank - 1) / (n - 1) if n > 1 else 0
        rank += len(g)
    return pos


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
    races = []
    for l in open(SRC, encoding='utf-8'):
        r = json.loads(l)
        ent = [e for e in r['e'] if str(e.get('f', '')).isdigit()]
        n = len(ent)
        if n < 8:                       # 8頭未満は位置の意味が薄い
            continue
        pos = positions(r, n)
        if len(pos) < n:
            continue
        races.append((r, ent, n, pos))
    races.sort(key=lambda x: (x[0]['ymd'], x[0]['rid']))

    H = defaultdict(list)               # 馬名 → [(ymd, 位置)]
    rows = []
    for r, ent, n, pos in races:
        if BA and r['ba'] != BA:
            # 履歴には入れるが、測定には使わない
            for e in ent:
                u = int(e['u'])
                if u in pos:
                    H[e['nm']].append(pos[u])
            continue
        # ── 前日までの材料をまとめる ──
        me = {}
        for e in ent:
            v = H.get(e['nm'], [])[-LOOK:]
            if len(v) >= MINRUNS:
                me[e['nm']] = (st.median(v), st.pstdev(v) if len(v) > 1 else 0,
                               v[-1], len(v))
        known = [(nm, d[0]) for nm, d in me.items()]
        # 鞍の中の相対（ふだん前の順に0.00〜1.00）。同点は中央値で分ける
        rel = {}
        if len(known) > 1:
            srt = sorted(known, key=lambda x: x[1])
            for i, (nm, _) in enumerate(srt):
                rel[nm] = i / (len(srt) - 1)
        for e in ent:
            nm = e['nm']
            if nm not in me:
                continue
            m, sd, last, k = me[nm]
            ahead = sum(1 for _, v in known if v < m)
            rows.append(dict(
                rid=r['rid'], ymd=r['ymd'], ba=r['ba'], n=n, dist=r.get('dist'),
                nm=nm, u=int(e['u']), waku=waku(int(e['u']), n),
                me=m, sd=sd, last=last, nrun=k,
                rel=rel.get(nm), ahead=ahead,
                known=len(known),
                today=pos[int(e['u'])]))
        for e in ent:
            u = int(e['u'])
            if u in pos:
                H[e['nm']].append(pos[u])
    return rows


def hit(S, thr=1 / 3):
    """当日 上位1/3 に入った率"""
    if not S:
        return None
    return 100 * sum(1 for x in S if x['today'] <= thr) / len(S)


def show(S, lb, pad=22):
    if not S:
        return print(f'  {lb:<{pad}} ―')
    n = len(S)
    h = hit(S)
    avg = sum(x['today'] for x in S) / n
    print(f'  {lb:<{pad}}{n:>6}頭  当日 上位1/3 に {h:>5.1f}%'
          f'  平均位置 {avg:.3f}')


def main():
    A = build()
    print(f'\n■ {BA or "南関4場"}　{len(A):,}頭'
          f'（過去{MINRUNS}走以上が分かる馬・8頭立て以上）'
          f'　{len({x["rid"] for x in A}):,}鞍')
    base = hit(A)
    print(f'  層：当日 上位1/3 に入る率 {base:.1f}%\n')

    print('── ① ふだんの位置（絶対）──')
    for lo, hi, lb in ((0, .2, '〜0.19'), (.2, 1 / 3, '0.20〜0.32'),
                       (1 / 3, .5, '0.33〜0.49'), (.5, 2 / 3, '0.50〜0.66'),
                       (2 / 3, 1.01, '0.67〜')):
        show([x for x in A if lo <= x['me'] < hi], lb)

    print('\n── ② 鞍の中の順位（相対）──')
    for lo, hi, lb in ((0, .2, '上位20%'), (.2, 1 / 3, '20〜33%'),
                       (1 / 3, .5, '33〜50%'), (.5, 2 / 3, '50〜66%'),
                       (2 / 3, 1.01, '下位1/3')):
        show([x for x in A if x['rel'] is not None and lo <= x['rel'] < hi], lb)

    print('\n── ③ 自分より前に行く馬の数（ahead）──')
    for k in range(0, 6):
        show([x for x in A if x['ahead'] == k], f'前に{k}頭')
    show([x for x in A if x['ahead'] >= 6], '前に6頭以上')

    print('\n── ④ 絶対と相対を交差させる ──')
    for lo, hi, lb in ((0, .2, 'ふだん〜0.19'), (.2, 1 / 3, 'ふだん0.20〜0.32'),
                       (1 / 3, 2 / 3, 'ふだん0.33〜0.66')):
        B = [x for x in A if lo <= x['me'] < hi and x['rel'] is not None]
        if len(B) < 200:
            continue
        print(f'  【{lb}】{len(B):,}頭')
        for rlo, rhi, rlb in ((0, .25, '鞍の中で上位1/4'),
                              (.25, .75, '鞍の中で中'),
                              (.75, 1.01, '鞍の中で下位1/4')):
            show([x for x in B if rlo <= x['rel'] < rhi], '    ' + rlb, 24)

    print('\n── ⑤ 足すと変わるもの（ahead 0〜1頭に絞って）──')
    F = [x for x in A if x['ahead'] <= 1]
    show(F, 'ahead 0〜1頭', 24)
    for lo, hi, lb in ((1, 2, '1〜2枠'), (3, 4, '3〜4枠'),
                       (5, 6, '5〜6枠'), (7, 8, '7〜8枠')):
        show([x for x in F if lo <= x['waku'] <= hi], '  ' + lb, 24)
    print()
    for lo, hi, lb in ((0, .12, 'ぶれ小 <0.12'), (.12, .22, '0.12〜0.21'),
                       (.22, 1, 'ぶれ大 ≥0.22')):
        show([x for x in F if lo <= x['sd'] < hi], '  ' + lb, 24)
    print()
    for lo, hi, lb in ((8, 10, '8〜10頭'), (11, 12, '11〜12頭'),
                       (13, 20, '13頭以上')):
        show([x for x in F if lo <= x['n'] <= hi], '  ' + lb, 24)


if __name__ == '__main__':
    main()
