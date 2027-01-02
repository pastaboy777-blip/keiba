#!/usr/bin/env python3
"""位置取りと内外の表（1頭1行）を画像にする。2027-01-02、ユーザー「一頭づつ前走の位置取り」「内外知りたい」「画像に出来る？」。

  python3 kyou_uchi.py <dayのdir> <R>          前走の位置取り → zu/u<R>.png（結果が出ていれば着順も添える）
  python3 kyou_uchi.py <dayのdir> <R> --hon    その鞍の本番の位置取り（着順どおり） → zu/v<R>.png
  python3 kyou_uchi.py <dayのdir> <R> --soto   前走の表に、外々の馬の色と上の一覧を足す（2027-01-03「外々の馬をわかるようにしたい」）

数字＝前から何番手。内・中・外＝横に並んだ馬の中での位置（通過順の括弧は内→外の並び）。単独は内外が分からない。
前走の通過順は ~/kawa/day と ~/kawa/zen の res/、無ければ harvest/（2周する距離は角が重なるので使わない）から。
数字は結果の通過順を先に使う（出馬表の過去走は、6回通る鞍だと最初の2つ＋最後の2つになっている）。
"""
import glob, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
mb = lambda u: chr(0x2460 + int(u) - 1)
WK = {1: ('#fff', '#111'), 2: ('#222', '#fff'), 3: ('#e53935', '#fff'), 4: ('#1e63d6', '#fff'), 5: ('#f5d21f', '#111'), 6: ('#2e9b4f', '#fff'), 7: ('#f28c1e', '#111'), 8: ('#f48fb1', '#111')}
ST = {'内': ('#1f6fd1', '#fff'), '中': ('#7a7a86', '#fff'), '外': ('#ff6b2c', '#111'), '単独': ('transparent', '#8d8d99')}
KAKU = {'１': 0, '1': 0, '２': 1, '2': 1, '向': 1, '３': 2, '3': 2, '４': 3, '4': 3}
load = lambda p: json.load(open(p, encoding='utf-8'))


def narabi(g, u):
    j = g.index(u)
    return ('単独' if len(g) < 2 else '内' if j == 0 else '外' if j == len(g) - 1 else '中', len(g))


def kado(corner, u):
    """[(角の名, 並び)] → 1〜4角の [(内外, 頭数)]。2周する鞍は後の周が残る。"""
    o = [None] * 4
    for k, seq in corner:
        g = next((g for g in seq if u in g), None)
        if g and k[0] in KAKU: o[KAKU[k[0]]] = narabi(g, u)
    return o


def atsume(root=os.path.expanduser('~/kawa')):
    V = {}
    for f in glob.glob(root + '/zen/*/res/r*.json') + glob.glob(root + '/day/*/res/r*.json'):
        r = load(f)
        for u, h in r['horses'].items():
            if r.get('corner') and h.get('chaku'): V[h['name'], r['date'][2:].replace('-', '.')] = (r, int(u), h)
    return V


def harvest(nm, p):
    f = HERE + '/harvest/%s%s_res.json' % ({'川崎': 'kaw', '大井': 'ooi', '船橋': 'fun', '浦和': 'ura'}.get(p['venue'], 'x'), p['date'][3:].replace('.', ''))
    if p['dist'] >= 2000 or not p['date'].startswith('26') or not os.path.exists(f): return [None] * 4
    for g in load(f).values():
        u = next((z['ub'] for z in g['rows'] if z.get('name') == nm), None)
        if u and g['dist'] == p['dist']: return kado(list((g.get('corner') or {}).items()), u)
    return [None] * 4


def zenso(h, V, jra):
    """→ (場, 距離, 着, 頭数, 番手4つ, 内外4つ)"""
    if not h['past']:      # 南関の過去走なし（JRAなど）。通過順は無い
        x = (jra or {}).get('履歴') or [None]
        return (x[0]['ven'], x[0]['dist'], x[0]['chaku'], x[0]['n'], [], [None] * 4) if x[0] else ('−', '', 0, 0, [], [None] * 4)
    p = h['past'][0]; q = V.get((h['name'], p['date'])); t = p['tsuka'] or []
    if p['venue'] in ('川崎', '浦和', '船橋') and p['dist'] >= 2000: t = t[-2:]      # 6回通る鞍の前2つは1周目の番手なので出さない
    return p['venue'], p['dist'], p['chaku'], p['n'], (q and q[2].get('tsuka')) or t, kado([(k['kaku'], k['seq']) for k in q[0]['corner']], q[1]) if q else harvest(h['name'], p)


def soto(t, io):
    """外々か。横に並んだ馬が内にいた角（中・外）を数え、2角と3角の両方か、3か所以上（内にいた角なし）なら '外々'。3角だけ外で3番手以上上げていれば '外から上昇'。"""
    t = t[-4:]; t = [None] * (4 - len(t)) + t; x = [bool(a) and a[0] in '中外' for a in io]
    if x[1] and x[2] or sum(x) >= 3 and not any(a and a[0] == '内' for a in io): return '外々'
    return '外から上昇' if x[2] and t[1] and t[2] and t[1] - t[2] >= 3 else ''


def gyo(h, l2, t, io, fuda=''):
    t = t[-4:]; t = [None] * (4 - len(t)) + t; td = ''
    for a, s in zip(t, io):
        b = '<div class="t" style="color:#8d8d99">−</div>' if not s else '<div class="t" style="background:%s;color:%s">%s</div>' % (*ST[s[0]], s[0] if s[0] == '単独' else '%s<small>%d頭</small>' % s)
        td += '<td><div class="p">%s</div>%s</td>' % (a or '−', b)
    return ('<tr class="so">' if fuda else '<tr>') + '<td class="n"><span class="u" style="background:%s;color:%s">%d</span><div><b>%s%s</b><i>%s</i></div></td>%s</tr>' % (*WK[h['waku']], h['ub'], h['name'], '<span class="fu">%s</span>' % fuda if fuda else '', l2, td)


chaku = lambda c, n='': '<em style="color:%s">%s</em>%s' % ('#ffd60a' if c and c <= 3 else '#fff', '%d着' % c if c else '着外', '/%d頭' % n if n else '')
CSS = '''*{box-sizing:border-box}body{margin:0;background:#101014;color:#f2f2f5;font-family:"Noto Sans CJK JP","Noto Sans JP",sans-serif;width:720px;padding:22px 18px}
h1{font-size:30px;margin:0 0 4px}.s{color:#b9b9c4;font-size:17px;margin-bottom:12px}.l{font-size:17px;margin-bottom:12px;color:#d5d5de;line-height:1.9}.l span{border-radius:6px;padding:2px 10px;font-weight:700;margin-right:6px}
table{border-collapse:collapse;width:100%}th{font-size:17px;color:#b9b9c4;padding:6px 2px;border-bottom:2px solid #3a3a44}td{border-bottom:1px solid #2b2b33;padding:8px 3px;text-align:center}td.n{display:flex;align-items:center;gap:10px;text-align:left;height:78px}
.u{flex:none;width:38px;height:38px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:20px;border:1px solid #777}b{font-size:21px;display:block;white-space:nowrap}i{font-style:normal;font-size:15px;color:#b9b9c4;white-space:nowrap}em{font-style:normal;font-weight:800;font-size:17px}
.p{font-size:22px;font-weight:800;line-height:1.1}.t{width:68px;margin:4px auto 0;border-radius:6px;font-size:17px;font-weight:800;padding:1px 0}small{font-size:12px;font-weight:600;margin-left:3px}.f{color:#a5a5b0;font-size:15px;line-height:1.6;margin-top:12px}
tr.so td{background:#40200f}tr.so td.n{box-shadow:inset 6px 0 #ff6b2c;padding-left:12px}.fu{background:#ff6b2c;color:#111;border-radius:5px;font-size:14px;font-weight:800;padding:1px 6px;margin-left:7px;vertical-align:3px}
.so1{border:2px solid #ff6b2c;border-radius:10px;padding:10px 14px;margin-bottom:12px;font-size:19px;line-height:1.7;font-weight:700}.so1 span{color:#ff9a6b}.so2{font-size:15px;color:#b9b9c4;line-height:1.6;margin:0 0 12px}.so1 small{font-size:15px;color:#b9b9c4;margin:0}'''


def main(D, R, hon, sot=False):
    v = load(D + '/card.json')[R]; ymd, ven = os.path.basename(D.rstrip('/')).split('_'); f = D + '/res/r%02d.json' % int(R)
    res = load(f) if os.path.exists(f) else None; G = (res or {}).get('horses', {}); hs = v['horses']; ju = '%s.%s.%s' % (ymd[:4], ymd[4:6], ymd[6:])
    if hon:
        if not res or not res.get('corner'): sys.exit('この鞍の通過順がまだありません')
        hs = sorted((h for h in hs if str(h['ub']) in G), key=lambda h: G[str(h['ub'])].get('chaku') or 99)
        C = [(k['kaku'], k['seq']) for k in res['corner']]
        tr = ''.join(gyo(h, '%s　%s人気　上がり%s' % (chaku(g.get('chaku')), g.get('nin') or '−', g.get('agari') or '−'), g.get('tsuka') or [], kado(C, h['ub'])) for h in hs for g in [G[str(h['ub'])]])
        dai, sub = '本番の位置取りと内外', '馬場 %s　着順どおり' % (res.get('baba') or '−')
    else:
        V = atsume(); J = load(D + '/uma.json') if os.path.exists(D + '/uma.json') else {}; tr = ''; S = {'負': [], '好': [], '不明': []}; owa = any(g.get('chaku') for g in G.values())
        for h in hs:
            ve, di, c, n, t, io = zenso(h, V, J.get('%s-%s' % (R, h['name']))); g = G.get(str(h['ub']), {})
            fu = soto(t, io) if sot else ''
            if fu: S['好' if c and c <= 3 else '負'].append(mb(h['ub']))
            elif all(a is None or a[0] == '単独' for a in io): S['不明'].append(mb(h['ub']))
            tr += gyo(h, ('この日 %s %s人気　' % (chaku(g.get('chaku')), g.get('nin') or '−') if owa else '%s人気　' % h['nin'] if h['nin'] else '') + ('前走 %s%s%s　%s' % (h['past'][0]['date'][3:].replace('.', '/') + ' ' if sot and h['past'] else '', ve, di, '%d着/%d頭' % (c, n) if owa else chaku(c, n)) if di else '前走の記録なし'), t, io, fu)
        dai = '前走の位置取りと内外'; sub = '%d頭' % len(hs) + ('' if owa else '　人気は%s時点' % load(D + '/state.json')['card_at'][-5:] if any(h['nin'] for h in hs) else '　オッズ未発表')
    ht = '<meta charset=utf-8><style>%s</style><h1>%s%sR　%s</h1><div class=s>%s　%s発走　%dm　%s</div>' % (CSS, ven, R, dai, ju, v['start'], v['dist'], sub)
    ht += '<div class=l>数字＝前から何番手　<span style="background:#1f6fd1">内</span><span style="background:#7a7a86">中</span><span style="background:#ff6b2c;color:#111">外</span>＝横に並んだ馬の中での位置%s<br><span style="color:#8d8d99;padding:0">単独</span>＝横に並ぶ馬なし（内外は分からない）</div>' % ('<br>「外 2頭」＝2頭並んだ外側' if sot else '')
    if sot and not hon:
        ht += '<div class=so1><span>外々で4着以下</span>　%s<br><span>外々でも3着以内</span>　%s%s</div>' % (*(' '.join(S[k]) or 'なし' for k in '負好'), '<br><small>内外が分からない馬　%s</small>' % ' '.join(S['不明']) if S['不明'] else '')
        ht += '<div class=so2>外々＝2角と3角の両方、または3か所以上で、自分より内に馬がいた（「中」も数える）%s</div>' % ('<br>外から上昇＝2角から3角で、外から3番手以上上げた' if '外から上昇' in tr else '')
    ht += '<table><tr><th style="text-align:left">馬</th><th>1角</th><th>%s</th><th>3角</th><th>4角</th></tr>%s</table>' % ('2角<br><small>900は向正面</small>' if v['dist'] == 900 else '2角', tr)
    ht += '<div class=f>%s「−」はその角が無いか、内外が分からない所。<br>内外は公式の通過順から読んだもので、ラチから何頭ぶん外かまでは分かりません。</div>' % ('' if v['dist'] == 900 or sot and not any(h['past'] and h['past'][0]['dist'] >= 2000 for h in hs) else 'コーナーを6回通る鞍（2000mなど）は最後の4つ。')
    o = '%s/zu/%s%s' % (os.path.abspath(D), 'v' if hon else 'u', R); open(o + '.html', 'w', encoding='utf-8').write(ht)
    js = "const{chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:720,height:900},deviceScaleFactor:2});await p.goto('file://'+process.argv[1]+'.html');await p.screenshot({path:process.argv[1]+'.png',fullPage:true});await b.close()})()"
    subprocess.run(['node', '-e', js, o], check=True); print(o + '.png')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], '--hon' in sys.argv, '--soto' in sys.argv)
