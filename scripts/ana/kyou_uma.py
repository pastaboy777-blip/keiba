#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""今日走る馬の**生涯成績**（楽天の馬ページ）。kyou.py から呼ぶ。

  python3 kyou.py uma  [--R 7-12]        取って uma.json に貯める（同じ日は取り直さない）。気をつける馬を出す
  python3 kyou.py hida [--R 7-12]        左回り巧者の一覧画像（migi なら右回り）
  python3 kyou.py jou 中山 [--R 8-12]    その競馬場で3着以内がある馬

2026-12-23、「右回り巧者を一覧に」「中山で馬券になった馬どれ？」に手作業で答えたのを道具にした。
★ 率は楽天の「回り別戦績」「競馬場別戦績」そのまま（地方・中央・芝を含む生涯）。こちらで足し直さない。
★ 馬の経歴を見るだけで、買い方の成績を過去に遡って測るものではない（最優先ルールの内側）。
"""
import re, os, json, time, subprocess, html as H
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import kyou as K

HERE = os.path.dirname(os.path.abspath(__file__))
URL = 'https://keiba.rakuten.co.jp/horse_detail/detail/HORSEID/'
MIGI = {'大井', '門別', '水沢', '金沢', '笠松', '名古屋', '園田', '姫路', '高知', '佐賀'}      # 残り（浦和・船橋・川崎・盛岡）は左
WAKU = {1: ('#fff', '#111'), 2: ('#1b1b1b', '#fff'), 3: ('#e23b32', '#fff'), 4: ('#2f6fd6', '#fff'),
        5: ('#f2cf2e', '#111'), 6: ('#2f9e57', '#fff'), 7: ('#f08a24', '#111'), 8: ('#f29ab8', '#111')}
FEW, HI, GAP, NEAR = 5, 40, 20, 10      # 「◯走だけ」の線／巧者の線%／大きく落ちる／差が小さい（ポイント）


def mawari(ven, dist):
    return '右' if ven in MIGI and not (ven == '大井' and dist == 1650) else '左'


def flat(g):
    t = re.sub(r'<(script|style).*?</\1>', '', g, flags=re.S)
    return re.sub(r'(\| *)+', '|', re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', '|', t))))


def yomu(g):
    """馬ページ → {回り別, 競馬場別, 馬場状態別, 合計, 履歴}。表は [1着,2着,3着,4着以下,出走]。"""
    t = flat(g); o = {}
    for nm in ('回り別', '競馬場別', '馬場状態別'):
        m = re.search(r'\|%s戦績\|(.*?)(?:■|$)' % nm, t)
        o[nm] = {a: list(map(int, b)) for a, *b in re.findall(r'([^|\d][^|]*)\|(\d+)\|(\d+)\|(\d+)\|(\d+)\|(\d+)(?=\|)', m.group(1))} if m else {}
    m = re.search(r'\|生涯\|合計\|(\d+)\|(\d+)\|(\d+)\|(\d+)\|(\d+)\|', t)
    o['合計'] = list(map(int, m.groups())) if m else None
    o['履歴'] = []
    for d, b in re.findall(r'\|(\d{4}/\d\d/\d\d)\|(.*?)(?=\|\d{4}/\d\d/\d\d\||■|$)', t):
        x = b.split('|'); m = re.search(r'\|(ダ|芝|障)(\d{3,4})\|([^|]*)\|[^|]*\|[^|]*\|([^|]*)\|(\d+)/(\d+)\|', '|' + b)
        if m: o['履歴'].append({'date': d, 'ven': x[0].strip().lstrip('ＪJ'), 'race': x[2].strip(), 'sur': m.group(1), 'dist': int(m.group(2)),
                              'baba': m.group(3), 'nin': m.group(4), 'chaku': int(m.group(5)), 'n': int(m.group(6))})
    return o


def r3(v):
    """[1着,2着,3着,4着以下,出走] → (3着以内, 出走, %)"""
    return (sum(v[:3]), v[4], 100 * sum(v[:3]) / v[4] if v[4] else None) if v else (0, 0, None)


def toru(D, card, base, Rs):
    import syutuba
    p = D + '/uma.json'; U = K.load(p, {}); bad = []

    def race(R):
        hs = [h for h in card[str(R)]['horses'] if '%d-%s' % (R, h['name']) not in U]
        if not hs: return
        g = syutuba.get(syutuba.CARD + '%s%02d' % (base, R)); time.sleep(1.2)
        ids = {}
        for i, n in re.findall(r'HORSEID/(\d+)"[^>]*>\s*(?:<[^>]+>\s*)*([^<\s][^<]*)', g): ids.setdefault(n.strip(), i)
        for h in hs:
            if h['name'] not in ids: bad.append('%dR%s 馬ページが無い' % (R, K.mb(h['ub']))); continue
            s = syutuba.get(URL + ids[h['name']]); time.sleep(1.2); z = yomu(s)
            m = z['回り別']; n = sum(v[4] for v in m.values())
            if h['name'] in s and not z['合計'] and not h['past']: continue      # 新馬。成績の表がまだ無い
            if h['name'] not in s or not z['合計'] or abs(n - z['合計'][4]) > 1:      # 中止などで1走ずれることがある
                bad.append('%dR%s 読めない（回り別の合計%s 対 生涯%s）' % (R, K.mb(h['ub']), n, z['合計'])); continue
            U['%d-%s' % (R, h['name'])] = z
    with ThreadPoolExecutor(2) as ex: list(ex.map(race, Rs))
    K.save(p, U)
    return U, bad


def junbi(a):
    """場・日・カードを決めて、描ける鞍だけ馬ページをそろえる。--R が無ければこれから走る鞍。"""
    ds = sorted(K.glob.glob(os.path.expanduser('~/kawa/day/*/state.json')), key=os.path.getmtime)
    if K.opt(a, '--dir'): D = os.path.expanduser(K.opt(a, '--dir'))
    elif K.opt(a, '--date'): D = os.path.expanduser('~/kawa/day/%s_%s' % (K.opt(a, '--date'), K.opt(a, '--ven')))
    elif ds:      # いちばん新しい開催日。2場あって場を言われていなければ両方
        S = [(K.load(p), os.path.dirname(p)) for p in ds]; d = max(s['ymd'] for s, _ in S)
        S = [(s, q) for s, q in S if s['ymd'] == d and K.opt(a, '--ven') in (None, s['ven'])]
        if not S: K.die('%s のカードがありません' % K.opt(a, '--ven'))
        if len(S) > 1: raise K.Futatsu(d, [s['ven'] for s, _ in S])
        D = S[0][1]
    else: K.die('先に kyou.py zu でカードを取ってください')
    S, card = K.load(D + '/state.json'), K.load(D + '/card.json')
    if not S or not card: K.die('カードがありません: ' + D)
    Rs = [R for R in K.rng(a) if str(R) in card]
    if not K.opt(a, '--R'):
        Rs = [R for R in Rs if not (K.start_at(S['ymd'], card[str(R)]['start']) or K.now()) < K.now()] or Rs
    U, bad = toru(D, card, S['base'], Rs)
    for x in bad: print('★', x)
    return D, S, card, Rs, U


def rows(card, U, R):
    for h in sorted(card[str(R)]['horses'], key=lambda h: h['ub']):
        z = U.get('%d-%s' % (R, h['name']))
        if z: yield h, z


def nashi(card, U, Rs):
    """図では「過去走なし＝中央に仮置き」の馬（中央・海外から来た馬など）の経歴。位置は分からないので、着順と人気だけ書く（新しい順に3走）。"""
    o = []
    for R in Rs:
        v = card[str(R)]
        if not any(h['past'] for h in v['horses']): continue      # 新馬戦
        for h in v['horses']:
            if h['past']: continue
            z = U.get('%d-%s' % (R, h['name'])) or {}; L = z.get('履歴') or []; d = [x for x in L if x['sur'] == 'ダ']
            o.append('- %dR%s%s%s: ' % (R, K.mb(h['ub']), h['name'], '（%s人気）' % h['nin'] if h.get('nin') else '') + (
                ' → '.join('%s%s%d %d着/%d頭(%s人気)' % (x['ven'], x['sur'], x['dist'], x['chaku'], x['n'], x['nin'] or '−') for x in L[:3]) +
                '　ダート%d走で3着以内%d回' % (len(d), sum(x['chaku'] <= 3 for x in d)) if L else '経歴が取れていない（初出走か、まだ uma を走らせていない）'))
    return ['', '**過去走の無い馬（図の位置は仮置き。読まない）**'] + o if o else []


def uma(a):
    """図の上位2頭と穴の札の馬で、今日の回り・場・馬場が合っていない／合っている馬。"""
    D, S, card, Rs, U = junbi(a); ven = S['ven']
    print('| R | 図の馬 | 今日の回り | %s | 馬場「%s」 | 今日と同じ場・距離で3着以内 |\n|---|---|---|---|---|---|' % (ven, S.get('baba') or '未発表'))
    f = lambda v: '%d/%d' % r3(v)[:2] if v else '0/0'
    for R in Rs:
        p = '%s/zu/b%d.html' % (D, R)
        if not os.path.exists(p): continue
        hs = K.zu_read(p)['hs']; pick = {x['ub'] for x in hs[:2]} | {x['ub'] for x in hs if any('穴' in s for s in x['fuda'])}
        dist = card[str(R)]['dist']; k = mawari(ven, dist)
        for h, z in rows(card, U, R):
            if h['ub'] not in pick: continue
            A, B = r3(z['回り別'].get(k + '回り')), r3(z['回り別'].get('右左'[k == '右'] + '回り'))
            w = ' ★大きく落ちる' if A[1] >= FEW and B[1] >= FEW and B[2] - A[2] >= GAP else ''
            sd = [x for x in z['履歴'] if x['ven'] == ven and x['dist'] == dist]
            print('| %d | %s%s %s人気 | %s%s（逆は%s）%s | %s | %s | %d/%d |' % (R, K.mb(h['ub']), h['name'], h.get('nin') or '−', k, f(z['回り別'].get(k + '回り')),
                  f(z['回り別'].get('右左'[k == '右'] + '回り')), w, f(z['競馬場別'].get(ven)), f(z['馬場状態別'].get(S.get('baba') or '')), sum(x['chaku'] <= 3 for x in sd), len(sd)))
    print('\n'.join(nashi(card, U, Rs)))


def jou(a):
    if not a or a[0].startswith('-'): K.die('競馬場の名前を書いてください（例: kyou.py jou 中山 --R 8-12）')
    v, a = a[0], a[1:]; D, S, card, Rs, U = junbi(a); nai = []; tot = 0
    print('| R | 馬 | 人気 | %sで3着以内 | %sの全成績 |\n|---|---|---|---|---|' % (v, v))
    for R in Rs:
        n0 = tot
        for h, z in rows(card, U, R):
            t = z['競馬場別'].get(v)
            if not t or not sum(t[:3]): continue
            tot += 1; L = [x for x in z['履歴'] if x['ven'] == v and x['chaku'] <= 3]
            print('| %d | %s%s | %s | %s | %d走（%d-%d-%d-%d） |' % (R, K.mb(h['ub']), h['name'], h.get('nin') or '−',
                  '・'.join('%s %d着 %s%d' % (x['date'][2:7], x['chaku'], x['sur'], x['dist']) for x in L), t[4], *t[:4]))
        if tot == n0: nai.append('%dR' % R)
    print('\n%d頭。いない鞍: %s　（調べた馬 %d頭・人気は %s 時点）' % (tot, '・'.join(nai) or 'なし', sum(1 for R in Rs for _ in rows(card, U, R)), S.get('card_at')))


def kousha(a, k):
    """右回り／左回り巧者の一覧。2026-12-23 にユーザーへ出した形（馬番順）。"""
    D, S, card, Rs, U = junbi(a); g = '右左'[k == '右']; b = []; n = 0
    kyo = {mawari(S['ven'], card[str(R)]['dist']) for R in Rs}; hd = lambda x: x + '回り' + ('（今日）' if kyo == {x} else '')
    for R in Rs:
        v = card[str(R)]; L, X = [], []
        for h, z in rows(card, U, R):
            A, B = r3(z['回り別'].get(k + '回り')), r3(z['回り別'].get(g + '回り'))
            if A[1] >= 3 and A[2] >= HI: (X if B[1] >= FEW and B[2] > A[2] else L).append((h, A, B))
        n += len(L)
        s = '<div class="race"><div class="rh"><span class="rn">%dR</span><span class="rt">%s</span><span class="rd">ダ<b>%dm</b> ／ %d頭</span></div>' % (R, v['start'], v['dist'], len(v['horses']))
        s += '<div class="t hd"><span></span><span></span><span>%s</span><span>%s</span></div>' % (hd(k), hd(g)) if L else '<div class="ex">当てはまる馬なし</div>'
        for h, A, B in L:
            t = ('few', '%sは%d走だけ' % (k, A[1])) if A[1] < FEW else ('few', '%sは%s' % (g, '%d走だけ' % B[1] if B[1] else '走っていない')) if B[1] < FEW else \
                ('ng', '%sで大きく落ちる' % g) if A[2] - B[2] >= GAP else ('ok', '%sと差が小さい' % g) if A[2] - B[2] <= NEAR else ('few', '%sでは下がる' % g)
            c = lambda x: ('<b>%.0f%%</b><i>%d走で%d回</i>' % (x[2], x[1], x[0])) if x[1] else '<b>−</b><i>0走</i>'
            s += '<div class="t"><span class="n" style="background:%s;color:%s">%d</span><span class="nm">%s<i>%s</i><em class="%s">%s</em></span><span class="v r">%s</span><span class="v">%s</span></div>' % (
                *WAKU[h['waku']], h['ub'], h['name'], '%s人気' % h['nin'] if h.get('nin') else '', *t, c(A), c(B))
        if X: s += '<div class="ex">%sも%d%%以上だが、<b>%sのほうが高い馬</b>：%s</div>' % (k, HI, g, '、'.join('%s%s（%s%.0f・%s%.0f%%）' % (K.mb(h['ub']), h['name'], k, A[2], g, B[2]) for h, A, B in X))
        b.append(s + '</div>')
    dt = datetime.strptime(S['ymd'], '%Y%m%d'); css = ''.join(open(HERE + '/' + f).read() for f in ('tenkai_zu.css', 'kyou_uma.css'))
    lead = '%s回りで3着以内に来た割合が高い馬。' % k + ('<b>今日は%s回り</b>なので、%sの数字も並べました。' % (g, g) if kyo == {g} else '')
    nm = 'migi' if k == '右' else 'hida'
    open('%s/%s.html' % (D, nm), 'w').write('<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>%s回り巧者</title><style>%s</style></head><body><div class="head"><div class="kicker">%s — %s %dR〜%dR</div><h1>%s回り巧者</h1><div class="lead">%s</div></div>%s<div class="ft">載せた馬：%s回りを3走以上走り、3着以内が%d%%以上。%sを%d走以上していて%sのほうが高い馬は、枠の下の行に。<br>札：%d ポイント以上下がる＝「大きく落ちる」、%dポイント以内＝「差が小さい」。%d走に満たない側があれば走数を表示。<br>数字は生涯の全成績（地方・中央、芝も含む）の3着以内率。楽天競馬の回り別戦績より。人気は%s時点。</div></body></html>' % (
        k, css, dt.strftime('%Y.%m.%d ') + dt.strftime('%a').upper(), S['ven'], Rs[0], Rs[-1], k, lead, ''.join(b), k, HI, g, FEW, g, GAP, NEAR, FEW, S.get('card_at')))
    K.save('%s/%s_job.json' % (D, nm), [{'html': '%s/%s.html' % (D, nm), 'png': '%s/%s.png' % (D, nm)}])
    r = subprocess.run(['node', HERE + '/kyou_shot.js', '%s/%s_job.json' % (D, nm)], capture_output=True, text=True)
    if r.returncode: K.die('画像化に失敗: ' + r.stderr[-300:])
    print('%d頭　%s/%s.png' % (n, D, nm))
