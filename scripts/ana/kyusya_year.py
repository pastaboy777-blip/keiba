# -*- coding: utf-8 -*-
"""厩舎の本年成績と前年成績を、競馬ブックの厩舎ページから取る。

  export KEIBABOOK_COOKIE="$(cat scratchpad/.kbcookie4)"
  python3 scripts/ana/kyusya_year.py <out.json> --dates 20261225,20261218 [--place 大井]

## なぜこの形か

`data/samples` は2026年6月までしかない。7〜12月を1鞍ずつ取ると、
実測で1鞍あたり8秒かかり、179日ぶんで10時間になる。

競馬ブックの `/db/kyusya/<コード>` に、**本年と前年の成績が両方**載っている。

```
          1着  2着  3着  着外   勝率   連対率
本年 平地   13   15   14  170  0.061  0.132
2025 平地    4   19   18  178  0.018  0.105
```

厩舎ごとに1回引けば足りる。大井なら50厩舎ほどで、2分で揃う。

コードは出馬表の `/db/kyusya/<コード>` リンクから集める。
何日かぶん集めると、その場の厩舎をほぼ覆える。

競馬ブックは有料サイト。1.0〜1.8秒あける。
"""
import json
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from scripts import keibabook_chokyo as kb                   # noqa: E402
from bs4 import BeautifulSoup                                # noqa: E402

OUT = sys.argv[1]
DATES = sys.argv[sys.argv.index('--dates') + 1].split(',')
PLACE = sys.argv[sys.argv.index('--place') + 1] if '--place' in sys.argv else None


def nap():
    time.sleep(random.uniform(1.0, 1.8))


def codes_from(date):
    """その日の出馬表から {厩舎名: コード} を集める"""
    out = {}
    rs = [r for r in kb.race_ids_for_date(date)
          if (not PLACE or r['place'] == PLACE)]
    nap()
    for r in rs:
        try:
            s = BeautifulSoup(kb._get(f"/chihou/syutuba/{r['id']}"), 'html.parser')
        except Exception as e:
            print(f"  {date} {r['race_no']}R 取得できず {e}", flush=True)
            nap()
            continue
        for a in s.find_all('a', href=re.compile(r'/db/kyusya/')):
            nm = a.get_text(' ', strip=True)
            nm = re.sub(r'^[大小船浦川]\s*', '', nm)      # 先頭の場の略号を落とす
            out.setdefault(nm, a['href'])
        nap()
    return out


NUM = re.compile(r'^-?[\d.]+$')


def stats(href):
    """厩舎ページの成績表（本年・前年）を返す。地方の表＝最後の該当表を採る"""
    s = BeautifulSoup(kb._get(href), 'html.parser')
    name = None
    h = s.find('title')
    if h:
        name = h.get_text(strip=True).split('|')[0].replace('\u3000', '').strip()
    belong = None
    got = None
    for t in s.find_all('table'):
        rows = [[c.get_text(' ', strip=True) for c in r.find_all(['td', 'th'])]
                for r in t.find_all('tr')]
        for r in rows:
            if len(r) >= 2 and r[0] == '所属':
                belong = r[1]
        if not rows or rows[0][:2] != ['', '1着']:
            continue
        d = {}
        for r in rows[1:]:
            if len(r) >= 8 and r[1] == '平地':
                lab = r[0]
                v = r[2:8]
                if all(x == '-' for x in v):
                    continue
                try:
                    d[lab] = dict(w=int(v[0]), p2=int(v[1]), p3=int(v[2]),
                                  out=int(v[3]))
                except ValueError:
                    continue
        if len(d) >= 2 and sum(x['w'] + x['out'] for x in d.values()) > 0:
            got = d                      # 後ろの表（地方）で上書きする
    return name, belong, got


def main():
    if not os.environ.get('KEIBABOOK_COOKIE'):
        sys.exit('KEIBABOOK_COOKIE が未設定')
    C = {}
    for d in DATES:
        c = codes_from(d)
        C.update(c)
        print(f'{d}　厩舎コード 累計 {len(C)}', flush=True)
    M = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    for i, (nm, href) in enumerate(sorted(C.items()), 1):
        if nm in M:
            continue
        try:
            name, belong, d = stats(href)
        except Exception as e:
            print(f'  {nm} 取れず {e}', flush=True)
            nap()
            continue
        M[nm] = dict(name=name, belong=belong, href=href, stats=d)
        json.dump(M, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        if i % 10 == 0:
            print(f'  {i}/{len(C)}　取れた {sum(1 for v in M.values() if v["stats"])}',
                  flush=True)
        nap()
    print(f'\n{len(M)}厩舎　成績が取れた {sum(1 for v in M.values() if v["stats"])}'
          f'　→ {OUT}')


if __name__ == '__main__':
    main()
