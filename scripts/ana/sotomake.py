"""前開催で「向こう正面を外々で回って伸びきれずに負けた馬」を探す（2027-01-02・ユーザー「アルティメットみたいな負け方した馬狙いたい」）。

  python3 scripts/ana/sotomake.py 20261214-20261218 <card.json> …     # その期間の川崎で負けた馬のうち、出馬表にいる馬を並べる
  python3 scripts/ana/sotomake.py 20261214-20261218 --tsugi           # その馬たちの次の走（手元に結果がある分）

通過順のかっこは内→外。外 ＝ 2頭以上の併走のいちばん外。
  A … 3角で外 かつ（2角でも外 か、2角→3角で2つ以上上げた）   B … 3角で外だけ、または 2角で外 か 2角→3角で3つ以上上げた のどれか
共通 … 4着以下 かつ 着順が4角の順番より上がっていない。4角位置（最内〜大外）は out/kbsei にあれば添える（kbsei.py）。
★ 内外は併走しているときしか分からない。前後に馬がいない所を外々で回った馬は拾えない。
"""
import sys, os, re, json, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..')


def kaku(s):
    """'5,(8,12,11)-2' → {馬番: (順位, 併走のいちばん外か)}"""
    o, n = {}, 1
    for g in re.findall(r'\(([^)]*)\)|(\d+)', s or ''):
        m = [int(x) for x in re.findall(r'\d+', g[0] or g[1])]
        for i, u in enumerate(m): o[u] = (n, len(m) > 1 and i == len(m) - 1, len(m))
        n += len(m)
    return o


def sagasu(a, b):
    L = []
    for p in sorted(glob.glob(HERE + '/harvest_kawa3y/kawa*_res.json')):
        day = re.search(r'(\d{8})', os.path.basename(p)).group(1)
        if not a <= day <= b: continue
        k = os.path.join(ROOT, 'out', 'kbsei', 'kawa%s.json' % day); K = json.load(open(k)) if os.path.exists(k) else {}
        for R, v in json.load(open(p)).items():
            C = {c: kaku(s) for c, s in (v.get('corner_raw') or {}).items()}; c3, c4 = C.get('3', {}), C.get('4', {}); c2 = C.get('2') or {}
            I = {r['ub']: r for r in K.get(R, {}).get('rows', [])}
            for r in v['rows']:
                u = r['ub']
                if not r['chaku'] or r['chaku'] < 4 or u not in c3 or u not in c4 or r['chaku'] < c4[u][0]: continue
                t = I.get(u, {}).get('tsuka') or []
                n2 = c2[u][0] if u in c2 else t[-3] if len(t) >= 3 else None; up = n2 - c3[u][0] if n2 else 0; s2 = u in c2 and c2[u][1]; s3 = c3[u][1]
                k = 'A' if s3 and (s2 or up >= 2) else 'B' if s3 or s2 or up >= 3 else None
                if k: L.append(dict(k=k, day=day, R=int(R), dist=v['dist'], n=len(v['rows']), ub=u, name=r['name'], chaku=r['chaku'], nk=r['nk'], agari=r['agari'], ajun=1 + sum((x['agari'] or 99) < (r['agari'] or 99) for x in v['rows']),
                                   n2=n2, n3=c3[u][0], n4=c4[u][0], s2=s2, s3=s3, h3=c3[u][2], s4=c4[u][1], ichi=I.get(u, {}).get('ichi', '?')))
    return L


def line(x):
    return '%s %s/%s %dR %dm %d着/%d頭 %s人気 2角%s%s→3角%d%s→4角%d（4角位置 %s） 上がり%d位' % (x['k'], x['day'][4:6], x['day'][6:], x['R'], x['dist'], x['chaku'], x['n'], x['nk'], x['n2'] or '?', '外' if x['s2'] else '', x['n3'], '外' if x['s3'] else '', x['n4'], x['ichi'], x['ajun'])


if __name__ == '__main__':
    a, b = (sys.argv[1].split('-') * 2)[:2]; L = sagasu(a, b); print('拾えた %d頭（A %d・B %d）' % (len(L), sum(x['k'] == 'A' for x in L), sum(x['k'] == 'B' for x in L)))
    for p in [x for x in sys.argv[2:] if not x.startswith('-')]:
        C = json.load(open(p))
        for R in sorted(C, key=int):
            for h in C[R]['horses']:
                for x in L:
                    if x['name'].startswith(h['name'][:8]) and h['name'].startswith(x['name'][:8]):
                        q = h['past'][0] if h['past'] else {}; mae = q.get('date', '').replace('.', '') == x['day'][2:]
                        print('%-22s %2sR %dm %2d %-10s %s｜%s%s' % (p.split('/')[-4][:8] if 'out/' in p else '', R, C[R]['dist'], h['ub'], h['name'], h['jk'], line(x), '' if mae else '  ※そのあと1走あり %s %s着' % (q.get('date'), q.get('chaku'))))
    if '--tsugi' in sys.argv:            # 次の走 ＝ 3年分の結果 ＋ 検証ずみの日（out/<日>_<場>/an/all.json）
        D = {}
        for p in glob.glob(HERE + '/harvest_*3y/*_res.json'):
            d = re.search(r'(\d{8})', os.path.basename(p)).group(1)
            if d > a: D.setdefault((d, os.path.basename(p)[:3]), [(r['name'], r['nk'], r['chaku'], int(R), v['dist'], len(v['rows'])) for R, v in json.load(open(p)).items() for r in v['rows']])
        for p in glob.glob(ROOT + '/out/*/an/all.json'):
            d, v = os.path.basename(os.path.dirname(os.path.dirname(p))).split('_')
            if d > a: D.setdefault((d, v[:3]), [(r['name'], r['nk'], r['ch'], r['R'], None, r['n']) for r in json.load(open(p))['rows']])
        print('\n次の走（結果がある日 %s）' % ' '.join('%s%s' % (v, d[4:]) for d, v in sorted(D) if d > b or v != 'kaw'))
        for k in 'AB':
            T = []
            for x in L:
                t = next(((d, v, *r[1:]) for (d, v), q in sorted(D.items()) if d > x['day'] for r in q if r[0] == x['name']), None)
                if t and x['k'] == k: T.append(t); print(line(x), x['name'], '→', t)
            print(k, '次に走った %d頭 1着%d 3着内%d' % (len(T), sum(t[3] == 1 for t in T), sum((t[3] or 99) <= 3 for t in T)))
