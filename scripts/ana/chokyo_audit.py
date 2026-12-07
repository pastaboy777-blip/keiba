# -*- coding: utf-8 -*-
"""調教の順位が、その日の結果とどう並んだかを照合する。

  python3 scripts/ana/chokyo_audit.py <dayrank.txt> <raw.jsonl> <payout.jsonl>
      [--ba 船橋] [--ymd 20261207] [--pool 10]

chokyo_dayrank.py の出力をそのまま読む。手で数字を書き写さない。

読む列（1頭1行）
  追日 コース 馬場 ／ 脚色(負荷n) ／ 束組 a/b ／ その日 c/d ／ 同脚色 e/f ／ g本

「その日 c/d」は 追日×コース×馬場 で束ねた中の順位。d が母数。
d が小さいと順位に意味がないので --pool で足切りする（既定10）。

出すもの
  ① その日順位を上位25%／中/下位に割って、3着内率・単勝回収・複勝回収
  ② 脚色ごと ③ 負荷ごと ④ 追い切り本数ごと ⑤ 追日の近さ
  ⑥ 人気薄（6番人気以降）だけで同じこと

**どの群にも平均人気を並べる。**
総評の文字が落ちたのは、群の差が人気の言い換えだったから（chokyo_rank.py）。
平均人気がそろっていない群の差は、調教を見ていない。

1日の結果で条件を評価しない。この道具は「その日に何が起きたか」を
正確に数えるためのもので、条件の検定は judge.py が担当する。
"""
import json
import re
import sys
from collections import defaultdict

SRC, RAW, PAY = sys.argv[1], sys.argv[2], sys.argv[3]
BA = sys.argv[sys.argv.index('--ba') + 1] if '--ba' in sys.argv else None
YMD = sys.argv[sys.argv.index('--ymd') + 1] if '--ymd' in sys.argv else None
POOL = int(sys.argv[sys.argv.index('--pool') + 1]) if '--pool' in sys.argv else 10

HEAD = re.compile(r'^■\s*(\d{8})\s+(\S+)')
RACE = re.compile(r'^■\s*(\d+)R')
ROW = re.compile(
    r'^\s*(\d+)\s+(\S+?)\s+(\d\d/\d\d)\s+(\S+)\s+(\S+)\s*／\s*(\S+?)\s*'
    r'\(負荷([\d.]+|\?)\)\s*／\s*\S+組\s*(\d+)/(\d+)\s*／\s*その日\s*(\d+)/(\d+)'
    r'.*?／\s*(\d+)本')


def parse(path):
    """dayrank.txt → {(R, 馬番): rec}, ymd, ba"""
    out, ymd, ba, R = {}, None, None, None
    for ln in open(path, encoding='utf-8'):
        m = HEAD.match(ln)
        if m:
            ymd, ba = m.group(1), m.group(2)
            continue
        m = RACE.match(ln)
        if m:
            R = int(m.group(1))
            continue
        m = ROW.match(ln)
        if m and R:
            u = int(m.group(1))
            out[(R, u)] = dict(
                nm=m.group(2), day=m.group(3), course=m.group(4), baba=m.group(5),
                kyaku=m.group(6), load=(None if m.group(7) == '?' else float(m.group(7))),
                dr=int(m.group(10)), dn=int(m.group(11)), hon=int(m.group(12)))
    return out, ymd, ba


def ev(S, label, pad=22):
    """3着内率・単勝回収・複勝回収・平均人気。1着の頭数も必ず出す"""
    n = len(S)
    if not n:
        print(f'  {label:<{pad}} ―')
        return
    top3 = sum(1 for x in S if x['f'] and x['f'] <= 3)
    win = sum(1 for x in S if x['f'] == 1)
    tan = sum(x['tan'] for x in S) / n
    fuku = sum(x['fuku'] for x in S) / n
    pops = [x['pop'] for x in S if x['pop']]
    ap = sum(pops) / len(pops) if pops else 0
    print(f'  {label:<{pad}}{n:>4}頭  3着内{100*top3/n:>5.1f}%({top3:>2})'
          f'  1着{win:>2}  単{tan:>6.1f}%  複{fuku:>6.1f}%  平均{ap:>4.1f}番人気')


def main():
    CH, ymd, ba = parse(SRC)
    ymd, ba = (YMD or ymd), (BA or ba)
    R = {}
    for l in open(RAW, encoding='utf-8'):
        r = json.loads(l)
        if r['ymd'] == ymd and r['ba'] == ba:
            R[r['R']] = r
    P = {}
    for l in open(PAY, encoding='utf-8'):
        d = json.loads(l)
        if d['ymd'] == ymd and d['ba'] == ba:
            P[d['R']] = d
    if not R:
        sys.exit(f'{ymd} {ba} の結果がない')

    A = []                                  # 調教が取れて結果もある馬
    nodate = 0
    for Rn, r in sorted(R.items()):
        pay = P.get(Rn, {})
        for e in r['e']:
            if not str(e.get('f', '')).isdigit():
                continue
            u = int(e['u'])
            c = CH.get((Rn, u))
            p = str(e.get('pop', ''))
            rec = dict(R=Rn, u=u, nm=e['nm'], f=int(e['f']),
                       pop=int(p) if p.isdigit() else None,
                       tan=pay.get('tan', {}).get(str(u), 0),
                       fuku=pay.get('fuku', {}).get(str(u), 0))
            if c is None:
                nodate += 1
                continue
            rec.update(c)
            rec['q'] = (c['dr'] - 1) / (c['dn'] - 1) if c['dn'] > 1 else None
            A.append(rec)

    tot = sum(len([e for e in r['e'] if str(e.get('f', '')).isdigit()])
              for r in R.values())
    print(f'\n■ {ymd} {ba} {len(R)}鞍 完走{tot}頭'
          f'　／ 日付のある追い切りあり {len(A)}頭　なし {nodate}頭\n')
    ev([x for x in A if True], '追い切りあり（層）')
    ev([dict(f=int(e['f']), pop=(int(str(e.get('pop'))) if str(e.get('pop','')).isdigit() else None),
             tan=P.get(Rn, {}).get('tan', {}).get(str(e['u']), 0),
             fuku=P.get(Rn, {}).get('fuku', {}).get(str(e['u']), 0))
         for Rn, r in R.items() for e in r['e'] if str(e.get('f', '')).isdigit()],
       '完走した全馬')

    U = [x for x in A if x['dn'] >= POOL and x['q'] is not None]
    print(f'\n── ① その日の順位（母数{POOL}本以上の束 {len(U)}頭） ──')
    ev([x for x in U if x['q'] <= .25], '上位25%')
    ev([x for x in U if .25 < x['q'] <= .75], '中ほど')
    ev([x for x in U if x['q'] > .75], '下位25%')
    print()
    ev([x for x in U if x['dr'] <= 5], 'その日5位以内')
    ev([x for x in U if x['dr'] <= 10], 'その日10位以内')

    print('\n── ② 脚色 ──')
    for k in sorted({x['kyaku'] for x in A}, key=lambda s: -len([1 for x in A if x['kyaku'] == s])):
        ev([x for x in A if x['kyaku'] == k], k)

    print('\n── ③ 負荷 ──')
    for lo, hi, lb in ((4, 9, '一杯（負荷4）'), (3, 3.9, '強め（負荷3）'),
                       (1, 2.9, '軽め（負荷1〜2）'), (0, .9, '馬なり（負荷0）')):
        ev([x for x in A if x['load'] is not None and lo <= x['load'] <= hi], lb)

    print('\n── ④ 追い切り本数 ──')
    for lo, hi, lb in ((3, 99, '3本以上'), (2, 2, '2本'), (1, 1, '1本')):
        ev([x for x in A if lo <= x['hon'] <= hi], lb)

    print('\n── ⑤ 追日の近さ ──')
    days = sorted({x['day'] for x in A}, reverse=True)
    for d in days[:5]:
        ev([x for x in A if x['day'] == d], f'{d} に追った')

    print(f'\n── ⑥ 人気薄（6番人気以降）だけ ──')
    Z = [x for x in U if x['pop'] and x['pop'] >= 6]
    ev(Z, '人気薄すべて（層）')
    ev([x for x in Z if x['q'] <= .25], '  うち上位25%')
    ev([x for x in Z if x['q'] > .75], '  うち下位25%')

    print('\n── 今日その日順位の上位に入って走った馬 ──')
    hit = sorted([x for x in U if x['q'] <= .25 and x['f'] <= 3],
                 key=lambda x: x['R'])
    for x in hit:
        print(f"  {x['R']:>2}R {x['u']:>2} {x['nm']:<14}その日{x['dr']:>2}/{x['dn']:<3}"
              f"{x['pop']:>3}人気 {x['f']}着  単{x['tan']:>5} 複{x['fuku']:>5}")
    if not hit:
        print('  なし')


if __name__ == '__main__':
    main()
