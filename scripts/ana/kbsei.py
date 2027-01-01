"""競馬ブックの成績頁から「4角位置」（最内・内・中・外・大外）と通過順を取る（2027-01-02）。

  python3 scripts/ana/kbsei.py 川崎 20261214-20261218      # 取る（1秒に1件・取ってある鞍は飛ばす）

ユーザー「アルティメットみたいな負け方した馬狙いたい」「外々回して伸びきれなかった馬」を探すための材料。
cookie は kb.conf（junbi.curl が読む）。値は出さない。保存は out/kbsei/<場><日>.json（git には入れない。競馬ブックの中身なので）。
"""
import sys, os, re, json, time, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import junbi
OUT = os.path.join(HERE, '..', '..', 'out', 'kbsei')
ICHI = ('最内', '内', '中', '外', '大外')
Z = {c: i for i, c in enumerate('①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱', 1)}


def text(x):
    x = re.sub(r'&nbsp;', ' ', re.sub(r'<[^>]+>', ' ', x))
    return re.sub(r'\s+', ' ', x).strip()


def num(x):
    m = re.search(r'&#(93\d\d);', x)
    return int(m.group(1)) - 9311 if m else Z.get(text(x)) or (int(re.search(r'\d+', text(x)).group()) if re.search(r'\d+', text(x)) else None)


def parse(t):
    """見出しの列名で読む。→ {dist, baba, rows:[{chaku, ub, name, tsuka, ichi, zen, agari, nk, odds}]}"""
    m = re.search(r'<table[^>]*>(?:(?!</table>).)*?位置(?:(?!</table>).)*?</table>', t, re.S)
    if not m: return None
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', m.group(0), re.S):
        td = re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S)
        if len(td) != 21 or not text(td[4]).isdigit(): continue
        x = [text(c) for c in td]
        if x[13] and x[13] not in ICHI: raise SystemExit('4角位置の列が変わった: ' + x[13])
        rows.append(dict(chaku=int(x[0]) if x[0].isdigit() else None, ub=int(x[4]), name=x[5], sa=x[11],
                         tsuka=[num(c) for c in re.findall(r'<li[^>]*>(.*?)</li>', td[12], re.S) if text(c)],
                         ichi=x[13], zen=x[14], agari=x[15], nk=int(x[16]) if x[16].isdigit() else None, odds=x[17]))
    g = re.search(r'(\d{3,4})m', text(t)); b = re.search(r'[晴曇雨雪小]+\s*・\s*(良|稍重|重|不良)', text(t))
    return dict(dist=int(g.group(1)) if g else None, baba=b.group(1) if b else None, rows=rows) if rows else None


if __name__ == '__main__':
    ven, r = sys.argv[1:3]; a, b = [dt.datetime.strptime(x, '%Y%m%d').date() for x in (r.split('-') * 2)[:2]]
    os.makedirs(OUT, exist_ok=True); d = a
    while d <= b:
        h = junbi.kb_head(d, ven); time.sleep(1)
        if h:
            p = os.path.join(OUT, '%s%s.json' % (junbi.SHORT[ven], d.strftime('%Y%m%d'))); J = json.load(open(p)) if os.path.exists(p) else {}
            for R in range(1, 13):
                if str(R) in J: continue
                t = junbi.curl('https://p.keibabook.co.jp/chihou/seiseki/%s%02d%s' % (h, R, d.strftime('%m%d')), True); time.sleep(1)
                v = parse(t)
                if v: J[str(R)] = v
            json.dump(J, open(p, 'w'), ensure_ascii=False); print(d, len(J), '鞍', flush=True)
        d += dt.timedelta(1)
