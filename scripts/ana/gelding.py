# -*- coding: utf-8 -*-
"""セン馬を「いつセン馬になったか」で分ける。

  python3 scripts/ana/gelding.py <payout.jsonl> [--pop 6,10] [--judge]

## なぜ

2026-12-11 に「セン馬 × 6〜10番人気」が5つの関門を通った
（1,232頭 1着40 単133.5%・層73.8%・偽薬200回 0/200）。
だが**効く理由が分かっていない**。

読みとしては「気性難を矯正した馬を市場が見落とす」だが、それなら
**去勢してからの最初の何走か**に偏るはずで、ずっとセン馬の馬には出ないはず。
出なければ読みが違う。出れば、前日に分かる材料として使える。

## どう判定するか

`recent_runs` に性別は入っていない。そこで同じ `horse_id` を日付順に並べ、
**牡 → セ の切り替わり**を見つける。切り替わった最初の走りが「セン馬初戦」。

  馬A  2025-03 牡 → 2025-05 牡 → 2025-09 セ ← ここが初戦（セ1戦目）
                                  2025-10 セ ← セ2戦目

## 左側打ち切りに注意

データは2025年1月からなので、**それ以前に去勢された馬は最初からセ**で、
何戦目かが分からない。これを「初戦でない」に混ぜると、初戦の効果を
薄める方向に働く。だから3つに分ける。

  初戦が観測できた … 牡の走りを見てからセになった馬
  初戦が観測できない … 最初から最後までセだった馬（何戦目か不明）
  牡・牝          … それ以外

**去勢は休養とセット**になりやすい。休養明けの効果と見分けるため、
休養日数をそろえた比較も出す。
"""
import json
import glob
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PAY = sys.argv[1]


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


POP = opt('--pop')
SRC = opt('--src', 'data/samples/nankan_20*-*.jsonl')
DOJUDGE = '--judge' in sys.argv


def build():
    P = {}
    for l in open(PAY, encoding='utf-8'):
        d = json.loads(l)
        P[d['rid']] = d
    rows = []
    for f in sorted(glob.glob(SRC)):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            pay = P.get(r['race_id'])
            if not pay:
                continue
            for h in r['horses']:
                m = re.match(r'(牡|牝|セ)(\d+)', h.get('sex_age') or '')
                if not (m and h.get('exp_pop') and h.get('finish_pos')
                        and h.get('horse_id')):
                    continue
                sg = h.get('signals') or {}
                rows.append(dict(
                    rid=r['race_id'], u=h['umaban'], ymd=r['date'].replace('-', ''),
                    ba=r['place'], n=len(r['horses']), dist=r.get('distance'),
                    baba=r.get('baba'), hid=h['horse_id'], nm=h['horse_name'],
                    pop=int(h['exp_pop']), f=int(h['finish_pos']),
                    sx=m.group(1), age=int(m.group(2)),
                    rest=sg.get('days_since_last'),
                    ptan=pay.get('tan', {}).get(str(h['umaban']), 0),
                    pfuku=pay.get('fuku', {}).get(str(h['umaban']), 0)))
    # ── 馬ごとに日付順に並べて 牡→セ を探す ──
    byh = defaultdict(list)
    for x in rows:
        byh[x['hid']].append(x)
    for hid, v in byh.items():
        v.sort(key=lambda y: y['ymd'])
        seen_male = False
        geld_n = None                      # セになってから何戦目か
        for x in v:
            if x['sx'] == '牡':
                seen_male = True
                geld_n = None
            elif x['sx'] == 'セ':
                if geld_n is None:
                    geld_n = 1
                else:
                    geld_n += 1
                x['geld_n'] = geld_n
                # 牡の走りを見てからセになった＝初戦が観測できた馬
                x['observed'] = seen_male
        for x in v:
            x.setdefault('geld_n', None)
            x.setdefault('observed', None)
            x['runs_in_data'] = len(v)
    return rows


def ev(S, lb, pad=30):
    n = len(S)
    if not n:
        return print(f'  {lb:<{pad}} ―')
    w = sum(1 for x in S if x['ptan'])
    t3 = sum(1 for x in S if x['f'] <= 3)
    print(f"  {lb:<{pad}}{n:>5}頭 1着{w:>4} 3着内{100*t3/n:>5.1f}%"
          f" 単{sum(x['ptan'] for x in S)/n:>6.1f}% 複{sum(x['pfuku'] for x in S)/n:>6.1f}%"
          f" 平均{sum(x['pop'] for x in S)/n:>4.1f}人気 {len({x['ymd'] for x in S}):>3}日")


def main():
    A = build()
    if POP:
        lo, hi = (int(v) for v in POP.split(','))
        A = [x for x in A if lo <= x['pop'] <= hi]
    lab = ('南関4場' + (f' × {POP}番人気' if POP else ' × 人気を問わない'))
    print(f'\n■ {lab}')
    ev(A, '層')

    SE = [x for x in A if x['sx'] == 'セ']
    OBS = [x for x in SE if x['observed']]
    UNK = [x for x in SE if not x['observed']]
    print(f'\n── セン馬 {len(SE)}頭ぶんの走りを3つに分ける ──')
    ev(SE, 'セン馬ぜんぶ')
    ev(OBS, '  牡の走りを見てからセ（何戦目か分かる）')
    ev(UNK, '  最初からセ（何戦目か分からない）')

    print('\n── セン馬になってから何戦目か（分かる馬だけ）──')
    for k in (1, 2, 3):
        ev([x for x in OBS if x['geld_n'] == k], f'セ{k}戦目')
    ev([x for x in OBS if x['geld_n'] and 4 <= x['geld_n'] <= 6], 'セ4〜6戦目')
    ev([x for x in OBS if x['geld_n'] and x['geld_n'] >= 7], 'セ7戦目以降')

    print('\n── 休養日数をそろえる（去勢は休養とセットになりやすい）──')
    for lo, hi, lb in ((0, 29, '中28日以内'), (29, 71, '中29〜70日'),
                       (71, 121, '中71〜120日'), (121, 9999, '中121日以上')):
        a = [x for x in OBS if x['geld_n'] == 1 and x['rest'] is not None
             and lo <= x['rest'] < hi]
        b = [x for x in A if x['sx'] != 'セ' and x['rest'] is not None
             and lo <= x['rest'] < hi]
        c = [x for x in SE if (not x['observed'] or x['geld_n'] != 1)
             and x['rest'] is not None and lo <= x['rest'] < hi]
        print(f'  【{lb}】')
        ev(a, '    セ1戦目', 28)
        ev(c, '    それ以外のセン馬', 28)
        ev(b, '    牡・牝', 28)

    if DOJUDGE:
        import judge as J
        print('\n' + '=' * 72)
        print('5つの関門（judge.py）')
        print('=' * 72)
        cands = [
            ('セ1戦目', [x for x in OBS if x['geld_n'] == 1]),
            ('セ1〜3戦目', [x for x in OBS if x['geld_n'] and x['geld_n'] <= 3]),
            ('セ4戦目以降', [x for x in OBS if x['geld_n'] and x['geld_n'] >= 4]),
            ('最初からセ（何戦目か不明）', UNK),
            ('セン馬ぜんぶ', SE),
        ]
        for lb, S in cands:
            J.judge(S, A, lb)


if __name__ == '__main__':
    main()
