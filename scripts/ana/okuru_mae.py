"""送る前の検査 ── 隊列図のフォルダを、出馬表と「決まっている向きの表」に突き合わせる。

  python3 scripts/ana/okuru_mae.py <dir> --ven 浦和 [--R 1-6] [--namae-only]

<dir> は `tojitsu.py --hyojun` の出力（<R>R_1start/ と <R>R_2choku/ が並ぶ所）。
1つでも NG があれば終了コード1。**NG の図は送らない。**

見るもの（どれも過去に実際に外して、ユーザーに直させたもの）
  ・スタートと直線の2枚がそろっている／画像が空でない／HTMLより古くない
  ・新馬など「全頭過去走なし」の鞍が混じっていない（ユーザー「新馬戦はいらない隊列図」）
  ・馬番と馬名が出馬表と同じ・頭数が合う
  ・向き（左右）とラチ沿い（上下）が、ユーザーと決めた表のとおり（ルール39・60・74・102・119・120）
    ★ 表は tenkai_zu.py から読まず、ここに別に書いてある。同じ所から読むと間違いに気づけないため。
    ★ 表に無い距離は NG にする。**当てはめないでユーザーに聞く**。
  ・説明に％が出ていない（ルール47）／帯・逃げ馬・上がりの行がある（ルール85の形）
  ・--namae-only の図に、ペース・終い・道悪などの字が残っていない（ルール98）
"""
import sys, os, re, json, html

# (左右, ラチ) … 左右は「前」の側
START = {
    '浦和': {800: 'L下', 2000: 'L下', 1300: 'R上', 1400: 'R上', 1500: 'R上'},
    '船橋': {1000: 'L下', 1200: 'L下', 2200: 'L下', 2400: 'L下',
             1500: 'R上', 1600: 'R上', 1700: 'R上', 1800: 'R上'},
    '川崎': {900: 'R上', 1400: 'R上', 1500: 'R上', 1600: 'R上', 2000: 'R上', 2100: 'L下'},
    '大井': {1000: 'R上', 1200: 'R下', 1400: 'R下', 1650: 'R上', 2400: 'R下', 2600: 'R下',
             1600: 'L上', 1800: 'L上', 2000: 'L上'},
}
CHOKU = {v: {d: 'R上' for d in START[v]} for v in ('浦和', '船橋', '川崎')}
CHOKU['大井'] = {d: ('R上' if d == 1650 else 'L上') for d in START['大井']}
KAKUSU = ('推定', '水準', '先頭圏', '終い', '道悪', '押し上げ', '追い切り', '過去走なし', '代用',
          '想定', '逃げ馬', '穴', 'の帯')


def kura(s):
    """'6' / '6-12' / '6-'（6R以降） → range"""
    m = re.fullmatch(r'(\d{1,2})(-(\d{1,2})?)?', s or '1-12')
    if not m:
        sys.exit("★ 鞍は '6' か '6-12' か '6-'（6R以降）の形で書く: %s" % s)
    return range(int(m.group(1)), int(m.group(3) or (12 if m.group(2) else m.group(1))) + 1)


def shinba(v):
    return '新馬' in (v.get('cls') or '') or not any(h.get('past') for h in v['horses'])


def read(p):
    t = open(p, encoding='utf8').read().split('</style>', 1)[-1]
    t = re.sub(r'data:image[^"\')]*', '', t)
    hs = {int(a): html.unescape(b) for a, b in re.findall(
        r'<span class="n"[^>]*>(\d+)</span><span class="nm">([^<]*)</span>', t)}
    kd = re.search(r'<div class="kd">(.*?)</div>', t, re.S)
    muki = '?' if not kd else 'L' if '左が前' in kd.group(1) else 'R' if '右が前' in kd.group(1) else '?'
    ra = '下' if '<div class="rachi d">' in t else '上' if '<div class="rachi">' in t else '?'
    # 説明（見解）まで含めた、目に見える字
    vis = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t)))
    return hs, muki + ra, vis


def saki_ok(p, muki):
    """「逃げ馬」の行の馬が、図で（過去走のある馬の中で）いちばん前にいるか"""
    t = open(p, encoding='utf8').read().split('</style>', 1)[-1]
    m = re.search(r'<span class="nmx nige">(.)', t)
    if not m or not 0x2460 <= ord(m.group(1)) <= 0x2473:
        return True
    x = {}
    for b in t.split('<div class="horse')[1:]:
        a, n = re.search(r'left:(-?\d+)px', b), re.search(r'class="n"[^>]*>(\d+)<', b)
        if a and n and '過去走なし' not in b:
            x[int(n.group(1))] = int(a.group(1)) * (-1 if muki[0] == 'L' else 1)
    return not x or x.get(ord(m.group(1)) - 0x245F, -9999) >= max(x.values()) - 2


def obi_ok(p, muki):
    """帯の名前の頭数と、その色の所にいる馬の数が合うか（ルール142）。帯の無い図は見ない。"""
    s = open(p, encoding='utf8').read()
    n = [int(x) for x in re.findall(r'(?:前|中)の帯\u3000(\d+)頭', s)][:2]
    b = sorted(float(x) for x in re.findall(r'class="obiL" style="left:(-?[\d.]+)px', s))[:2]
    xs = [float(x) for x in re.findall(r'class="horse[^"]*" style="left:(-?[\d.]+)px', s)]
    if len(n) < 2 or len(b) < 2 or not xs:
        return True
    if muki[0] == 'R':
        xs, b = [-x for x in xs], sorted(-x for x in b)
    # 7 は馬の絵の中心。境目の2頭がほぼ並ぶ鞍があるので、線の前後4pxはどちらに数えてもよい
    kazu = lambda lim: sum(x + 7 <= lim for x in xs)
    return all(kazu(t - 4) <= m <= kazu(t + 4) for t, m in zip(b, (n[0], n[0] + n[1])))


def check(d, ven, rr, namae=False, card=None):
    ng, ok = [], 0
    for R in rr:
        two = {k: os.path.join(d, '%dR_%s' % (R, k)) for k in ('1start', '2choku')}
        have = [k for k in two if os.path.exists(os.path.join(two[k], 'zu.html'))]
        cp = card or next((p for p in (os.path.join(d, '_card/card.json'), os.path.join(d, 'card.json'),
                                       os.path.join(two['1start'], 'card.json')) if os.path.exists(p)), None)
        v = json.load(open(cp)).get(str(R)) if cp else None
        if not v:
            ng.append('%dR 出馬表が無い' % R); continue
        if shinba(v):
            if have:
                ng.append('%dR 全頭過去走なし（新馬）なのに図がある。送らない' % R)
            continue
        want = {h['ub']: h['name'] for h in v['horses']}
        for k, name, tbl in (('1start', 'スタート', START), ('2choku', '直線', CHOKU)):
            w = '%dR %s' % (R, name); n0 = len(ng)
            if k not in have:
                ng.append(w + ' の図が無い（2枚で1組）'); continue
            hp = os.path.join(two[k], 'zu.html')
            pngs = [f for f in os.listdir(two[k]) if re.fullmatch(r'zu(_\d)?\.png', f)]
            if not pngs:
                ng.append(w + ' 画像が無い')
            for f in pngs:
                p = os.path.join(two[k], f)
                if os.path.getsize(p) < 30000:
                    ng.append(w + ' 画像が小さすぎる（空の疑い）')
                if os.path.getmtime(p) < os.path.getmtime(hp):
                    ng.append(w + ' 画像がHTMLより古い')
            hs, muki, vis = read(hp)
            if hs != want:
                ng.append(w + ' 馬が出馬表と違う（図%d頭・出馬表%d頭）' % (len(hs), len(want)))
            exp = tbl.get(ven, {}).get(v['dist'])
            if exp is None:
                ng.append(w + ' %s%sm の向きは決まっていない。ユーザーに聞く' % (ven, v['dist']))
            elif muki != exp:
                ng.append(w + ' 向きが違う（図 %s・決まり %s。L/R＝前の側、上/下＝ラチ）' % (muki, exp))
            if '%' in vis or '％' in vis:
                ng.append(w + ' ％が出ている')
            if namae:
                left = [x for x in KAKUSU if x in vis]
                if left:
                    ng.append(w + ' 馬名だけの図に残っている: ' + '・'.join(left))
            elif k == '1start' and not saki_ok(hp, muki):
                ng.append(w + ' 「逃げ馬」の行と、図のいちばん前の馬が違う')
            elif not obi_ok(hp, muki):
                ng.append(w + ' 帯の頭数と、色の所にいる馬の数が違う')
            elif 'の帯' not in vis or ('逃げ馬' if k == '1start' else '上がり') not in vis:
                ng.append(w + ' いつもの形（ルール85）の行が無い')
            ok += len(ng) == n0
    return ng, ok


def kasanari(d, rr):
    """段を広げても名前・札の重なりが消えなかった図（tojitsu.py が残す kasanari.txt）。NG にはしない"""
    o = []
    for R in rr:
        for k, name in (('1start', 'スタート'), ('2choku', '直線')):
            p = os.path.join(d, '%dR_%s' % (R, k), 'kasanari.txt')
            if os.path.exists(p):
                o.append('重なりあり %dR %s 馬番 %s' % (R, name, open(p, encoding='utf8').read().strip()))
    return o


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith('-'):
        print(__doc__); return
    g = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if g('--ven') not in START:
        sys.exit('--ven は ' + '・'.join(START))
    ng, ok = check(a[0], g('--ven'), kura(g('--R', '1-12')), '--namae-only' in a, g('--card'))
    for x in ng:
        print('NG ' + x)
    for x in kasanari(a[0], kura(g('--R', '1-12'))):
        print(x)
    print('検査  合格 %d枚 ／ NG %d件' % (ok, len(ng)))
    sys.exit(1 if ng or not ok else 0)


if __name__ == '__main__':
    main()
