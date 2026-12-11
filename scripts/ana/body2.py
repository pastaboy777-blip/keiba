# -*- coding: utf-8 -*-
"""馬体を、鞍の中の配置として測り直す。

  python3 scripts/ana/body2.py <payout.jsonl> [--ba 船橋] [--baba 不,重]
      [--pop 6,10] [--min 150] [--judge] [--src ...]

## なぜもう一度やるのか

2026-11-14 に「馬体からは何も出ない」と結論を出した。理由はこうだった。

  絶対体重と鞍の中での相対体重の相関が r=+0.8325。
  南関は完走頭数が毎回12〜13頭で、同じ体重分布から引くので
  鞍の中の体重の幅が中央97kg（四分位80〜115kg）とほぼ一定。
  「尺度が毎回変わる」が体重では起きない。

同時にこうも書いた。

  人気薄の1着率は1.8%。母数20頭では1着0.36頭が期待値で、
  単勝回収の前後半比較が成立しない。
  **1,778鞍では場で割った時点で届かない。**

止まったのは母数だった。data/samples は 4,513鞍 51,484頭（2.5倍）あるので、
そこだけ条件が変わっている。だから測り直す。

## 前回と変えたところ

**①「鞍の中の順位」で持つ**
  中央値との差（kg）は絶対体重とほぼ同じものになる。順位なら頭数で割れる。

**② 前回測っていない3つを足す**
  体重のばらつき … その馬自身の過去5走の標準偏差。毎回同じ体で出てくるか
  成長        … 3走前からの差。前走比では短すぎて拾えない
  馬場との掛け  … 不良で重い馬／軽い馬。道悪は馬場が変数になる数少ない場面

**③ 回収率で測る**
  3着内率では測らない（CLAUDE.md）。母数ではなく1着の頭数で判定する。

出す値はすべて前日に分かるもの。当日の馬体重だけは発表が直前なので、
これを使う条件は「締切直前に確定させる」運用とセットになる。
"""
import json
import glob
import os
import re
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PAY = sys.argv[1]


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


BA = opt('--ba')
BABA = opt('--baba')
POP = opt('--pop')
MIN = int(opt('--min', 150))
SRC = opt('--src', 'data/samples/nankan_20*-*.jsonl')
DOJUDGE = '--judge' in sys.argv


def build():
    P = {}
    for l in open(PAY, encoding='utf-8'):
        d = json.loads(l)
        P[d['rid']] = d
    babas = BABA.split(',') if BABA else None
    out = []
    for f in sorted(glob.glob(SRC)):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            if babas and r.get('baba') not in babas:
                continue
            if BA and r.get('place') != BA:
                continue
            pay = P.get(r['race_id'])
            if not pay:
                continue
            H = [h for h in r['horses']
                 if h.get('horse_weight') and h.get('exp_pop') and h.get('finish_pos')]
            n = len(H)
            if n < 6:
                continue
            ws = sorted(h['horse_weight'] for h in H)
            med = st.median(ws)
            # 鞍の中の順位（重い側が0.00、軽い側が1.00）
            order = sorted(H, key=lambda h: -h['horse_weight'])
            rank = {id(h): i / (n - 1) for i, h in enumerate(order)}
            loads = sorted(h['weight_carried'] / h['horse_weight'] for h in H)
            for h in H:
                sg = h.get('signals') or {}
                rr = h.get('recent_runs') or []
                pw = [x['horse_weight'] for x in rr[:5] if x.get('horse_weight')]
                m = re.match(r'(牡|牝|セ)(\d+)', h.get('sex_age') or '')
                ld = h['weight_carried'] / h['horse_weight'] * 100
                out.append(dict(
                    rid=r['race_id'], u=h['umaban'], ymd=r['date'].replace('-', ''),
                    ba=r['place'], R=int(r['race_id'][-2:]), n=n,
                    dist=r.get('distance'), baba=r.get('baba'),
                    nm=h['horse_name'], pop=int(h['exp_pop']), f=int(h['finish_pos']),
                    ptan=pay.get('tan', {}).get(str(h['umaban']), 0),
                    pfuku=pay.get('fuku', {}).get(str(h['umaban']), 0),
                    # ── 馬体 ──
                    wt=h['horse_weight'],
                    wt_med=h['horse_weight'] - med,
                    wt_rank=rank[id(h)],
                    kin=h['weight_carried'], load=ld,
                    load_rank=(sorted(loads).index(h['weight_carried'] / h['horse_weight'])
                               / (n - 1)),
                    diff=sg.get('weight_diff'),
                    rest=sg.get('days_since_last'),
                    # 前回測っていないもの
                    wt_sd=(st.pstdev(pw) if len(pw) >= 3 else None),
                    grow=(h['horse_weight'] - pw[2] if len(pw) >= 3 else None),
                    sx=(m.group(1) if m else None),
                    age=(int(m.group(2)) if m else None)))
    return out


def ev(S, lb, pad=26):
    n = len(S)
    if not n:
        return print(f'  {lb:<{pad}} ―')
    w = sum(1 for x in S if x['ptan'])
    t3 = sum(1 for x in S if x['f'] <= 3)
    print(f"  {lb:<{pad}}{n:>6}頭 1着{w:>4} 3着内{100*t3/n:>5.1f}%"
          f" 単{sum(x['ptan'] for x in S)/n:>6.1f}% 複{sum(x['pfuku'] for x in S)/n:>6.1f}%"
          f" 平均{sum(x['pop'] for x in S)/n:>4.1f}人気 {len({x['ymd'] for x in S}):>3}日")


def cuts(A, key, edges, labels):
    out = []
    for (lo, hi), lb in zip(edges, labels):
        S = [x for x in A if x.get(key) is not None and lo <= x[key] < hi]
        out.append((lb, S))
    return out


def main():
    A = build()
    if POP:
        lo, hi = (int(v) for v in POP.split(','))
        A = [x for x in A if lo <= x['pop'] <= hi]
    lab = (BA or '南関4場') + (f' {BABA}' if BABA else '') + \
          (f' × {POP}番人気' if POP else ' × 人気を問わない')
    print(f'\n■ {lab}')
    ev(A, '層')
    print(f"  {len({x['rid'] for x in A})}鞍　{len({x['ymd'] for x in A})}日")

    GROUPS = [
        ('① 馬体重そのもの', 'wt',
         [(0, 440), (440, 470), (470, 500), (500, 9999)],
         ['〜439kg', '440〜469kg', '470〜499kg', '500kg〜']),
        ('② 鞍の中の順位（重い側が0.00）', 'wt_rank',
         [(0, .25), (.25, .5), (.5, .75), (.75, 1.01)],
         ['上位1/4（重い側）', '2番目の1/4', '3番目の1/4', '下位1/4（軽い側）']),
        ('③ 負担率（斤量÷体重 %）', 'load',
         [(0, 11), (11, 11.8), (11.8, 12.6), (12.6, 99)],
         ['〜11.0%', '11.0〜11.8%', '11.8〜12.6%', '12.6%〜']),
        ('④ 前走からの増減', 'diff',
         [(-99, -8), (-8, -1), (-1, 2), (2, 9), (9, 99)],
         ['−8kg以下', '−7〜−2kg', '±1kg', '+2〜+8kg', '+9kg以上']),
        ('⑤ 休養日数', 'rest',
         [(0, 15), (15, 29), (29, 71), (71, 121), (121, 9999)],
         ['中14日以内', '中15〜28日', '中29〜70日', '中71〜120日', '中121日以上']),
        ('⑥ 体重のばらつき（過去5走の標準偏差）★前回なし', 'wt_sd',
         [(0, 4), (4, 8), (8, 14), (14, 999)],
         ['4kg未満（毎回同じ）', '4〜8kg', '8〜14kg', '14kg以上']),
        ('⑦ 3走前からの成長 ★前回なし', 'grow',
         [(-999, -10), (-10, -3), (-3, 4), (4, 11), (11, 999)],
         ['−10kg以下', '−9〜−4kg', '±3kg', '+4〜+10kg', '+11kg以上']),
    ]
    sets = {}
    for title, key, edges, labels in GROUPS:
        print(f'\n── {title} ──')
        for lb, S in cuts(A, key, edges, labels):
            ev(S, lb)
            if len(S) >= MIN:
                sets[f'{key} {lb}'] = S

    print('\n── ⑧ 性 ──')
    for s in ('牡', '牝', 'セ'):
        S = [x for x in A if x['sx'] == s]
        ev(S, s)
        if len(S) >= MIN:
            sets[f'性 {s}'] = S

    if DOJUDGE:
        import judge as J
        print('\n' + '=' * 72)
        print(f'5つの関門（judge.py）　{len(sets)}通り')
        print('=' * 72)
        ok = []
        for k, S in sets.items():
            r = J.judge(S, A, k, verbose=False)
            mark = '★通った' if r['pass'] else '　　　 '
            print(f"  {mark} {k:<34}{r['n']:>6}頭 1着{r.get('win',0):>4}"
                  f" 単{r.get('tan',0):>6.1f}%（層{r.get('base',0):>5.1f}%）"
                  + ('' if r['pass'] else '  ' + ' / '.join(r['why'])[:58]))
            if r['pass']:
                ok.append((k, S))
        print(f'\n  → 通った {len(ok)}通り')
        for k, S in ok:
            J.judge(S, A, k)


if __name__ == '__main__':
    main()
