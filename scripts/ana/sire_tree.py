# -*- coding: utf-8 -*-
"""種牡馬の名前から、その馬自身の父と母父を引く。

  python3 scripts/ana/sire_tree.py <out.jsonl> <names.txt> [--sleep 1.5]

なぜ名前ごとか：
  **母父父は「母父という種牡馬の父」**なので、馬1頭ずつ血統表を引く必要がない。
  母父の名前ごとに1回引けば、その母父を持つ全頭に同じ値が付く。
  道悪12,262頭の母父は576種。10頭以上に限れば214種で87.6%を覆う。
  馬ごとに引けば12,262回、名前ごとなら214回。

  同じ理屈で、母父の母父（＝母父母父）も一緒に取れる。

出す形（1行1種牡馬）
  {"nm":"クロフネ", "hid":"...", "sire":"フレンチデピュティ", "bms":"Classic Go Go"}

引けなかった名前も theory を残さず記録する（nm と why だけ）。
あとで「引けていないから除いた」のか「引いたが親が無い」のかを
区別できないと、母数の勘定が狂う。
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

# fetch_ped5 は import すると本体（出走馬を集めて取りに行く処理）が走るので
# 使わない。必要な3つだけここに持つ。中身は fetch_ped5 と同じ。

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36')


def labels():
    out = []

    def rec(path):
        out.append(path)
        if len(path) < 5:
            rec(path + '父')
            rec(path + '母')
    rec('父')
    rec('母')
    return out


LAB = labels()
assert len(LAB) == 62, len(LAB)


def get(u, tries=3):
    for i in range(tries):
        try:
            r = urllib.request.Request(u, headers={'User-Agent': UA})
            return urllib.request.urlopen(r, timeout=30).read().decode('euc_jp', 'replace')
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 ** i * 2)


def clean(h):
    h = re.sub(r'<[^>]+>', '', h).replace('&nbsp;', ' ').replace('&amp;', '&')
    return re.sub(r'\s+', ' ', h).strip()


def cellname(c):
    c = re.sub(r'\[血統\]|\[産駒\]', ' ', c)
    c = re.sub(r'\b\d{4}\b.*$', '', c)
    c = re.sub(r'\s*\((?:[^)]{1,6})\)\s*$', '', c.strip())
    c = re.sub(r'\s*\((?:米|英|愛|仏|独|加|豪|新|伊|日|南阿|亜|伯|智|UAE|香|印)\)', '', c)
    c = re.sub(r'\s+[\d]{1,2}-[a-z]\s*$', '', c)
    return c.strip()


def horse_id(nm):
    """馬名検索は EUC-JP で渡す（UTF-8 だと該当なしになる）"""
    q = urllib.parse.quote(nm.encode('euc_jp'))
    t = get(f'https://db.netkeiba.com/?pid=horse_list&word={q}')
    if '該当データが存在しません' in t:
        return None, 'なし'
    m = re.search(r'<link[^>]+rel="canonical"[^>]+href="[^"]*?/horse/(\d{10})/?"', t)
    if m:
        return m.group(1), 'canonical'
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S):
        i = re.search(r'/horse/(\d{10})/', r)
        if not i:
            continue
        cs = [clean(x) for x in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S)]
        if cs and nm in ' '.join(cs[:3]):
            return i.group(1), '候補'
    return None, '行なし'


def ped(hid):
    t = get(f'https://db.netkeiba.com/horse/ped/{hid}/')
    m = re.search(r'blood_table.*?</table>', t, re.S)
    if not m:
        return None
    tds = re.findall(r'<td[^>]*>(.*?)</td>', m.group(0), re.S)
    if len(tds) != 62:
        return None
    return {lab: cellname(clean(td)) for lab, td in zip(LAB, tds)}


OUT, NAMES = sys.argv[1], sys.argv[2]
SLEEP = float(sys.argv[sys.argv.index('--sleep') + 1]) if '--sleep' in sys.argv else 1.5

have = set()
if os.path.exists(OUT):
    for l in open(OUT, encoding='utf-8'):
        try:
            have.add(json.loads(l)['nm'])
        except Exception:
            pass

want = [n.strip() for n in open(NAMES, encoding='utf-8') if n.strip()]
todo = [n for n in want if n not in have]
print(f'対象 {len(want)}種　すでにある {len(want)-len(todo)}　これから {len(todo)}',
      flush=True)

f = open(OUT, 'a', encoding='utf-8')
ok = ng = 0
for i, nm in enumerate(todo, 1):
    rec = dict(nm=nm, hid=None, sire=None, bms=None, why=None)
    try:
        hid, how = horse_id(nm)
        time.sleep(SLEEP)
        if not hid:
            rec['why'] = f'馬が見つからない({how})'
        else:
            rec['hid'] = hid
            p = ped(hid)
            time.sleep(SLEEP)
            if not p:
                rec['why'] = '血統表が読めない'
            else:
                rec['sire'] = p.get('父')
                rec['bms'] = p.get('母父')
    except Exception as e:
        rec['why'] = f'{type(e).__name__}: {str(e)[:60]}'
    f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    f.flush()
    if rec['sire']:
        ok += 1
    else:
        ng += 1
    if i % 10 == 0 or i == len(todo):
        print(f'  {i}/{len(todo)}　引けた {ok}　引けない {ng}', flush=True)
f.close()
print(f'完了　引けた {ok}　引けない {ng}　→ {OUT}')
