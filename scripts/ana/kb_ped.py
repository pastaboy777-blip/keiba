# -*- coding: utf-8 -*-
"""競馬ブックの血統ページから「種牡馬 → その父」の対応表を作る。

  export KEIBABOOK_COOKIE="$(cat scratchpad/.kbcookie4)"
  python3 scripts/ana/kb_ped.py <out.json> --dates 20261207,20261208 [--place 船橋]

なぜこの形か：
  母父父は「母父という種牡馬の父」なので、**馬ごとに引く必要がない**。
  名前ごとに1回わかれば、その母父を持つ全頭に同じ値が付く。

  netkeiba は db.netkeiba.com ごと CloudFront で403（2026-12-10時点）。
  検索も馬ページも血統ページも通らない。だから競馬ブックから取る。

  血統ページは1鞍=全出走馬ぶんの5代ツリー（32行テーブル）が1ページに入る。
  32行テーブルの読み方（rowspan 16/8/4/2）
    行0  [父, 父父, 父父父, 父父父父, 父父父父父]
    行8  [父母, 父母父, ...]
    行16 [母, 母父, 母父父, 母父父父, 母父父父父]
    行24 [母母, 母母父, ...]
  つまり1頭から「名前→その父」の組が30本ほど取れる。
  12頭の1ページで数百本。数ページで数百種の種牡馬が埋まる。

  同じ名前に違う父が出たら記録して捨てる（同名別馬）。

競馬ブックは有料サイト。1.0〜1.8秒あける。調教と同じ作法で少量だけ取る。
"""
import json
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))          # リポジトリの根
from scripts import keibabook_chokyo as kb                   # noqa: E402
from bs4 import BeautifulSoup                                # noqa: E402

OUT = sys.argv[1]
DATES = sys.argv[sys.argv.index('--dates') + 1].split(',')
PLACE = sys.argv[sys.argv.index('--place') + 1] if '--place' in sys.argv else None


def nm(cell):
    """セルから和名だけ抜く。'アメリカンファラオUSA American Pharoah 鹿毛 2012' → 'アメリカンファラオ'
    外国産は和名表記がある。和名が取れないセルは捨てる（英字だけの祖先）。"""
    t = cell.get_text(' ', strip=True).replace('\xa0', '　')
    m = re.match(r'([ァ-ヶー　・]{2,})', t)
    if not m:
        return None
    s = m.group(1).replace('　', ' ').strip()
    return s if len(s) >= 2 else None


def pairs_from(table):
    """32行テーブル1つ（＝1頭）から (子, その父) の組を返す"""
    rows = table.find_all('tr')
    if len(rows) != 32:
        return []
    out = []
    # 各行の先頭セルが「その世代の馬」、2番目がその父。
    # rowspanの都合で、ある行に出るセル列は [世代k, 世代k+1, ...] と続く。
    for r in rows:
        cs = r.find_all('td')
        names = [nm(c) for c in cs]
        for a, b in zip(names, names[1:]):
            if a and b and a != b:
                out.append((a, b))
    return out


def main():
    if not os.environ.get('KEIBABOOK_COOKIE'):
        sys.exit('KEIBABOOK_COOKIE が未設定')
    M, clash = {}, {}
    if os.path.exists(OUT):
        M = json.load(open(OUT, encoding='utf-8'))
        print(f'すでに {len(M)}種')
    n_page = 0
    for d in DATES:
        rs = sorted([r for r in kb.race_ids_for_date(d)
                     if (not PLACE or r['place'] == PLACE)],
                    key=lambda x: x['race_no'])
        time.sleep(random.uniform(1.0, 1.8))
        print(f'{d} {PLACE or "全場"} {len(rs)}鞍', flush=True)
        for r in rs:
            try:
                s = BeautifulSoup(kb._get(f"/chihou/kettou/{r['id']}"), 'html.parser')
            except Exception as e:
                print(f"  {r['race_no']}R 取得できず {e}", flush=True)
                time.sleep(2)
                continue
            n_page += 1
            got = 0
            for t in s.find_all('table'):
                for a, b in pairs_from(t):
                    if a in M and M[a] != b:
                        clash.setdefault(a, set()).add(M[a])
                        clash[a].add(b)
                        continue
                    if a not in M:
                        M[a] = b
                        got += 1
            # 1鞍ごとに保存する。途中で止まっても取り直さないため
            json.dump(M, open(OUT, 'w', encoding='utf-8'),
                      ensure_ascii=False, indent=0)
            print(f"  {r['race_no']:>2}R  新しく {got}種　累計 {len(M)}", flush=True)
            time.sleep(random.uniform(1.0, 1.8))
    json.dump(M, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'\n{n_page}ページ　→ {len(M)}種　→ {OUT}')
    if clash:
        print(f'同じ名前に違う父が出たもの {len(clash)}種（同名別馬。捨てた）')
        for k, v in list(clash.items())[:8]:
            print('   ', k, sorted(v))


if __name__ == '__main__':
    main()
