#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""開催日の仕事を1本で回す。取得 → 図 → 自己点検 → 読みどころ／結果 → 検証 → 馬場感の画像。

  python3 kyou.py zu    [--R 1-5]   図を作る（場・日・レースID・馬場・新馬戦は自分で判定）
  python3 kyou.py kekka             終わった鞍ぜんぶを取って検証（途中でも最後でも同じ）
  python3 kyou.py uma / hida / migi / jou 中山   馬の生涯成績（kyou_uma.py）。回り巧者の画像・場の実績
  python3 kyou.py maru [--R 6-12]   終い1・2位で後ろから行く馬に赤丸をつけた図（m<R>.png）
  python3 kyou.py maru --mae        直線の図で前目の一帯をひとつの赤丸で囲った図（w<R>.png）。「前目が狙い」を見せるとき
  python3 kyou.py nerai 4:10 3:10,2  発走前に中心に挙げた馬を残す（R:馬番）。kekka が図の1番目・1番人気と並べて答え合わせする
  python3 kyou.py rule 78 [79 ...]  notes/rules.md の項を出す
  python3 kyou.py cookie < 値       競馬ブックの cookie を入れて、読めるか確かめる（値は表示しない）
  python3 kyou.py onaji             tenkai_zu.py を直したとき、直す前（HEAD）と図が同じか

共通の口
  --date 20261222 --ven 浦和   省くと自動。zu は「いま以降でいちばん近い南関開催」、
                               kekka は「いちばん新しい南関開催」
  --dir <dir>                  既定 ~/kawa/day/<日付>_<場>/
zu の口
  --saved     出馬表を取り直さない（保存ずみのカードで引き直すだけ。通信なし）
  --card X    このカードを使う     --baba 重   馬場を手で決める     --no-cyokyo  調教を取らない
  --yoke      札が次の段の馬に隠れないよう段の間隔だけ広げる（既定オフ。形はユーザーが決める）

出るもの（<dir>/）
  zu/r<R>.png  上＝最初のコーナー・下＝直線（いつもの形）   zu/n<R>.png  同じ並びの馬名だけ
  zu/p<R>.png  直線・馬名だけ                              yomi.md      読みどころと点検の結果
  kekka.md / baba.png  検証の表と馬場感の画像              check.json   点検（ng が空でなければ送らない）

★ 図の数字は**出した図のHTMLから**読む。同じ値を別の式で組み直さない（ルール106）。
★ 過去の開催とは並べない（CLAUDE.md の最優先ルール）。`--build` は呼ばない。
"""
import sys, os, re, json, glob, subprocess, time, statistics as st, html as H, tempfile, shutil
import kyou_soto
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
JST = timezone(timedelta(hours=9))
VEN = {'18': '浦和', '19': '船橋', '20': '大井', '21': '川崎'}
MARU = '⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱'
A1 = ['--pos-nama', '--no-pct', '--obi', '--obi-noname', '--nige', '--anatag', '--pos-mazeru']
B1 = ['--pos-nama', '--no-pct', '--obi', '--obi-noname', '--age', '--anatag', '--pos-mazeru', '--chokusen']
P1 = ['--pos-nama', '--plain', '--pos-mazeru', '--chokusen']
Q1 = ['--pos-nama', '--plain', '--pos-mazeru']
WAYS = {'a': A1, 'b': B1, 'p': P1, 'q': Q1}

# 図の向き。ユーザーに確かめた・公式の図で確かめたものだけ（ルール39・60・74・130・154）。
# tenkai_zu.py とは**別に**持つ。コード側が動いたら点検で食い違いとして出る。
#   (1枚目の前, 1枚目のラチ, 直線の前)   直線のラチは全部「上」
MUKI = {}
for v, ds, m in (('川崎', (900, 2000, 2100), '左下右'), ('川崎', (1400, 1500, 1600), '右上右'),
                 ('浦和', (800, 2000), '左下右'), ('浦和', (1300, 1400, 1500), '右上右'),
                 ('船橋', (1000, 1200), '左下右'), ('船橋', (1500, 1600, 1700, 1800), '右上右'),
                 ('大井', (1200, 1400, 2400, 2600), '右下左'), ('大井', (1600, 1800, 2000), '左上左'), ('大井', (1650,), '右上右')):
    for d in ds:
        MUKI[(v, d)] = m


def now():
    return datetime.now(JST)


def die(s):
    print('★ 止めました:', s); sys.exit(1)


def mb(u):
    return MARU[u] if 0 < u < len(MARU) else '(%d)' % u


def pct(a, b):
    return '%.1f%%(%d中%d)' % (100 * a / b, b, a) if b else '−'


def opt(a, k, d=None):
    return a[a.index(k) + 1] if k in a else d


def py(*args, **kw):
    return subprocess.run([sys.executable] + [str(x) for x in args], cwd=kw.get('cwd', HERE),
                          capture_output=True, text=True)


# ───────── 開催を見つける ─────────
def kaisai(ymd):
    """その日の南関開催 {場: base16}。IDは推測せず一覧から拾う（ルール185）。"""
    import syutuba
    h = syutuba.get(syutuba.CARD + ymd + '0000000000')
    return {VEN[i[8:10]]: i for i in re.findall(r'RACEID/(%s\d{8})\d\d' % ymd, h) if i[8:10] in VEN}


def pick(a, back):
    """(日付, 場, base16)。back=True なら終わった側、False ならこれから走る側を探す。"""
    want, ymd = opt(a, '--ven'), opt(a, '--date')
    t = now()
    if ymd:
        days = [ymd]
    elif back:
        days = [(t - timedelta(d)).strftime('%Y%m%d') for d in range(0 if t.hour >= 12 else 1, 9)]
    else:   # 21時を過ぎたらその日は終わり。0時台の「明日の準備」は日付の上では今日になる
        days = [(t + timedelta(d)).strftime('%Y%m%d') for d in range(1 if t.hour >= 21 else 0, 9)]
    import syutuba
    for d in days:
        try:
            k = kaisai(d)
        except syutuba.Blocked as e:
            die('楽天が読めません（%s）。保存ずみのカードで引くなら --saved --date %s --ven <場>' % (e, d))
        if want:
            k = {v: b for v, b in k.items() if v == want}
        if not back and not ymd and d == t.strftime('%Y%m%d') and t.hour >= 16:
            k = {v: b for v, b in k.items() if not owatta(d, b)}
        if len(k) > 1:
            raise Futatsu(d, list(k))
        if k:
            return (d,) + next(iter(k.items()))
    die('南関の開催が見つかりません（%s〜%s）' % (days[0], days[-1]))


class Futatsu(Exception):
    """同じ日に南関が2場ある。"""


def ryoho(f, name, a):
    """f(a) を動かす。場を言われていない日に2場あれば、両方を並べて動かす。"""
    try:
        return f(a)
    except Futatsu as e:
        d, vs = e.args
    print('%s/%s は %s の%d場。両方やります。\n' % (d[4:6], d[6:], '・'.join(vs), len(vs)), flush=True)
    ps = [subprocess.Popen([sys.executable, HERE + '/kyou.py', name] + a + ['--date', d, '--ven', v], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for v in vs]
    out = [p.communicate()[0] for p in ps]
    print(('\n' + '─' * 30 + '\n').join(out))
    sys.exit(max(p.returncode for p in ps))


def owatta(ymd, base):
    """最終レースの発走を過ぎたか。読めなければ「まだ」とみなす。"""
    import syutuba
    for R in (12, 11, 10):
        try:
            v = syutuba.one(base, R)
        except syutuba.Blocked:
            v = None
        if v and v.get('start'):
            s = start_at(ymd, v['start']); return bool(s and s < now())
    return False


def daydir(a, ymd, ven):
    d = os.path.expanduser(opt(a, '--dir') or '~/kawa/day/%s_%s' % (ymd, ven))
    os.makedirs(d + '/zu', exist_ok=True); os.makedirs(d + '/res', exist_ok=True)
    return d


def load(p, d=None):
    return json.load(open(p)) if os.path.exists(p) else d


def save(p, v):
    json.dump(v, open(p, 'w'), ensure_ascii=False, indent=1)


def start_at(ymd, hm):
    try:
        return datetime.strptime(ymd + hm, '%Y%m%d%H:%M').replace(tzinfo=JST)
    except ValueError:
        return None


# ───────── 結果 ─────────
def res_ok(d):
    """通過順・人気・上がり・払戻がそろっているか。早く引くと人気や通過順だけ空のことがある。"""
    if not d:
        return ['未掲載']
    run = [h for h in d['horses'].values() if h.get('chaku')]
    ng = []
    if not run: ng.append('着順')
    if not d.get('corner'): ng.append('通過順')
    if any(not h.get('nin') for h in run): ng.append('人気')
    if any(not h.get('agari') for h in run): ng.append('上がり')
    if not (d.get('pay') or {}).get('三連単'): ng.append('払戻')
    return ng


def get_res(D, base, R):
    p = '%s/res/r%02d.json' % (D, R)
    if not res_ok(load(p)):
        return []
    r = py('kekka.py', '%s%02d' % (base, R), '--json', p + '.new')
    if os.path.exists(p + '.new'):
        os.replace(p + '.new', p)
    elif r.returncode == 1:
        return ['楽天が読めない']
    return res_ok(load(p))


def baba_now(D, base, ymd, card):
    """終わった鞍のうちいちばん新しい馬場。無ければ None（未発表なら付けない ── ルール27）。"""
    fin = [int(R) for R, v in card.items()
           if start_at(ymd, v['start']) and start_at(ymd, v['start']) + timedelta(minutes=12) < now()]
    for R in sorted(fin, reverse=True)[:4]:
        get_res(D, base, R)
        d = load('%s/res/r%02d.json' % (D, R))
        if d and d.get('baba'):
            return d['baba'], R
    return None, None


# ───────── 図を読む ─────────
def txt(s):
    return H.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def zu_read(p):
    """出した図から 並び・向き・札 を読む。left が3px以内は「同じ位置」。"""
    h = re.sub(r'data:image/png;base64,[A-Za-z0-9+/=]+', '', open(p, encoding='utf-8').read())
    h = h[h.index('</style>'):]
    kd = re.search(r'class="kd">(.*?)</div>', h)
    sub = re.search(r'class="sub">(.*?)</div>', h)
    muki = txt((kd or sub).group(1)) if (kd or sub) else ''
    hs = []
    for m in re.finditer(r'<div class="horse" style="left:([\d.-]+)px;top:([\d.-]+)px">(<div class="fig">.*?</div><div class="lab">.*?</div>.*?)</div>', h, re.S):
        g = m.group(3)
        hs.append({'ub': int(re.search(r'class="n"[^>]*>(\d+)', g).group(1)),
                   'name': txt(re.search(r'class="nm"[^>]*>(.*?)</span>', g).group(1)),
                   'x': float(m.group(1)), 'y': float(m.group(2)),
                   'fuda': [txt(x) for x in re.findall(r'<span class="(?!n"|nm")[^"]*">(.*?)</span>', g)]})
    left = '左が前' in muki
    hs.sort(key=lambda z: z['x'] if left else -z['x'])
    grp = []
    for z in hs:
        if grp and abs(grp[-1][0]['x'] - z['x']) <= 3:
            grp[-1].append(z)
        else:
            grp.append([z])
    hdl = {k: txt(v) for k, v in re.findall(r'class="nmx (\w+)">(.*?)</span>', h)}
    pace = re.search(r'class="pace p-(\w)"', h)
    return {'mae': '左' if left else '右' if '右が前' in muki else '?',
            'rachi': '下' if 'class="rachi d"' in h else '上' if 'class="rachi"' in h else '?',
            'hs': hs, 'grp': grp, 'hdl': hdl, 'pace': pace.group(1).upper() if pace else '?',
            'head': txt(re.search(r'class="kicker">(.*?)</div>', h).group(1))}


def narabi(z, n=99):
    out, c = [], 0
    for g in z['grp']:
        if c >= n: break
        out.append('/'.join(mb(x['ub']) for x in g)); c += len(g)
    return ' '.join('[%s]' % s if '/' in s else s for s in out)


# ───────── 図を作る ─────────
def rng(a):
    v = opt(a, '--R')
    if not v: return list(range(1, 13))
    out = []
    for s in v.split(','):
        lo, _, hi = s.partition('-'); out += range(int(lo), int(hi or lo) + 1)
    return out


def cookie_kbn(ymd, card):
    """競馬ブックの頭10桁。日程から候補を拾い、**1頭目の馬名がカードと合うもの**だけ採る（ルール48・141）。"""
    import cyokyo
    conf = os.path.join(HERE, 'kb.conf')
    if not os.path.exists(conf): return None, 'cookie なし'
    r = subprocess.run(['curl', '-sS', '--max-time', '40', '-K', conf,
                        'https://p.keibabook.co.jp/chihou/nittei/' + ymd], capture_output=True)
    heads = sorted({x[:10] for x in re.findall(r'/chihou/[a-z_]+/(\d{16})', r.stdout.decode('utf-8', 'replace'))
                    if x.endswith(ymd[4:])})
    if not heads: return None, '日程が読めない'
    R = min(card, key=int); names = {h['name'] for h in card[R]['horses']}
    dead = 0
    for hd in heads:
        g = cyokyo.get('%s%02d%s' % (hd, int(R), ymd[4:]))
        dead += len(g.encode()) < 30000
        if len(names & {z['name'] for z in cyokyo.parse(g)}) >= max(2, len(names) // 2):
            return hd, None
    return None, 'cookie が切れています（ログイン前のページが返る）' if dead == len(heads) else 'この日の調教がまだ無い'


def zu(a):
    t0 = time.time(); Rs = rng(a); memo = []
    if '--saved' in a and '--date' not in a:
        ds = sorted(glob.glob(os.path.expanduser('~/kawa/day/*/state.json')), key=os.path.getmtime)
        if not ds: die('保存ずみのカードがありません')
        s = load(ds[-1]); a = a + ['--date', s['ymd'], '--ven', s['ven'], '--dir', os.path.dirname(ds[-1])]
    off = '--saved' in a or '--card' in a
    if off:
        ymd, ven = opt(a, '--date'), opt(a, '--ven')
        if not (ymd and ven): die('--card には --date と --ven が要ります')
        base = None
    else:
        ymd, ven, base = pick(a, False)
    D = daydir(a, ymd, ven); S = load(D + '/state.json', {})
    base = base or S.get('base')
    old = load(D + '/card.json', {})
    if '--saved' in a:
        card = old
    elif '--card' in a:
        card = load(os.path.expanduser(opt(a, '--card')))
    else:
        r = py('syutuba.py', base, D + '/card_new.json', '--R', '%d-%d' % (min(Rs), max(Rs)))
        card = load(D + '/card_new.json', {})
        if r.returncode or not card: die('出馬表が取れません\n' + r.stdout[-400:] + r.stderr[-400:])
    card = {R: v for R, v in card.items() if int(R) in Rs and v['horses'] and v.get('dist')}      # 11Rまでの日もある
    if not off:
        done = [R for R, v in card.items() if start_at(ymd, v['start']) and start_at(ymd, v['start']) < now()
                and (not opt(a, '--R') or os.path.exists('%s/zu/b%s.html' % (D, R)))]
        card = {R: v for R, v in card.items() if R not in done}
        if done: memo.append('発走ずみの%sは出した図のまま残した' % '・'.join(R + 'R' for R in done))
        if not card: die('描く鞍がありません（%s は発走ずみ）' % '・'.join(R + 'R' for R in done))
    if not card: die('%s のカードがありません' % opt(a, '--R'))
    for R, v in card.items():
        gone = {h['ub'] for h in old.get(R, {}).get('horses', [])} - {h['ub'] for h in v['horses']}
        if gone: memo.append('%sR 取消 %s' % (R, ''.join(map(mb, sorted(gone)))))
    old.update(card); save(D + '/card.json', old)
    baba, bR = opt(a, '--baba'), None
    if not baba and base and not off: baba, bR = baba_now(D, base, ymd, old)
    if not baba and off: baba = S.get('baba')
    S.update(ymd=ymd, ven=ven, base=base, baba=baba, card_at=S.get('card_at') if off else now().strftime('%m/%d %H:%M'))
    save(D + '/state.json', S)

    shin = [R for R, v in card.items() if not any(h['past'] for h in v['horses'])]
    todo = [R for R in card if R not in shin]
    dt = datetime.strptime(ymd, '%Y%m%d')
    com = ['--ven', ven, '--date', dt.strftime('%Y.%m.%d ') + dt.strftime('%a').upper()] + (['--baba', baba] if baba else [])
    save(D + '/zu/card_draw.json', card)

    def draw(j):
        k, R = j
        r = py('tenkai_zu.py', D + '/zu/card_draw.json', '%s/zu/%s%s.html' % (D, k, R), '--R', R, *com, *WAYS[k])
        return None if r.returncode == 0 else '%sR %s: %s' % (R, k, r.stderr.strip()[-200:])
    jobs = [(k, R) for R in todo for k in WAYS]
    for k, R in jobs:
        for e in ('html', 'png'):
            if os.path.exists('%s/zu/%s%s.%s' % (D, k, R, e)): os.remove('%s/zu/%s%s.%s' % (D, k, R, e))
    ex = ThreadPoolExecutor(os.cpu_count() or 2)
    fcy = None if off or '--no-cyokyo' in a else ex.submit(cyo, D, ymd, old, Rs)
    ng = [x for x in ex.map(draw, jobs) if x]
    sj = [{'html': '%s/zu/%s%s.html' % (D, k, R), 'png': '%s/zu/%s%s.png' % (D, k, R), 'yoke': '--yoke' in a}
          for k, R in jobs if os.path.exists('%s/zu/%s%s.html' % (D, k, R))]
    save(D + '/zu/jobs.json', sj)
    r = subprocess.run(['node', HERE + '/kyou_shot.js', D + '/zu/jobs.json'], capture_output=True, text=True)
    if r.returncode: die('画像化に失敗: ' + r.stderr[-300:])
    kak = {os.path.basename(x['png'])[:-4]: x['kakure'] for x in json.loads(r.stdout)}
    list(ex.map(lambda R: (tate(D, R, 'a', 'b', 'r'), tate(D, R, 'q', 'p', 'n')), todo))
    n2, warn = tenken(D, card, todo, ven, baba, kak)
    ng += n2
    save(D + '/check.json', {'at': now().isoformat(), 'R': todo, 'ng': ng, 'warn': warn})
    md = yomi(D, card, todo, shin, ymd, ven, S, bR, memo, warn, ng, fcy.result() if fcy else None)
    open(D + '/yomi.md', 'w').write(md)
    print(md)
    print('\n送る画像: ' + ' '.join('%s/zu/r%s.png' % (D, R) for R in todo))
    print('馬名だけ: 同じ所の n<R>.png（2枚組）／p<R>.png（直線だけ）   所要 %.0f秒' % (time.time() - t0))
    if ng: sys.exit(3)


def oi_uma(a, b):
    """終いの札が1位・2位で、1枚目の図で後ろ半分にいる馬 → (丸をつける馬番, 前にいるので外した馬番)。"""
    up = [x['ub'] for x in a['hs']]; f = {x['ub'] for z in (a, b) for x in z['hs'] if {'終い1位', '終い2位'} & set(x['fuda'])}
    m = [u for u in up if u in f and up.index(u) + 1 > len(up) / 2]
    return m, [u for u in up if u in f and u not in m]


def mae_n(v):
    """前に行く馬の数。近5走までの最初の角の相対位置の平均が前2割以内（kawa_pace.py と同じ数え方）。"""
    a = [[(p['c1'] - 1) / (p['n'] - 1) for p in h['past'] if p.get('c1') and (p.get('n') or 0) > 1] for h in v['horses']]
    return sum(st.mean(x) < .2 for x in a if x)


def nerau(ven, baba, n):
    """馬場と、前に行く馬の数から、狙う一帯 → (広げるか, 図に書く1行)。川崎687鞍で測った（notes/live/202701_kawasaki_pace.md）。ほかの場は測っていない。"""
    if ven != '川崎': return False, '狙い：前'
    ms = '前に行く馬が%d頭%s' % (n, 'で速くなりやすい' if n >= 3 else '')
    if not baba: return False, '狙い：前　（%s。馬場は未発表%s）' % (ms, '、良なら中まで広げる' if n >= 3 else '')
    if baba == '良' and n >= 3: return True, '狙い：前〜中　（良で、%s。前が苦しくなる）' % ms
    return False, '狙い：前%s　（%sで、%s）' % ('。並んだら外の馬' if baba in ('重', '不良') else '', baba, ms)


def mae_uma(b, hiro=False):
    """直線の図で狙う前目の一帯。前から4頭〜半分の間で、次の馬との間がいちばん空いた所で切る（同じ空きなら狭いほう）。
    hiro＝前〜中を狙う鞍は、半分〜3分の2の間で切る。
    過去走の無い馬は仮置きなので、切る場所を決めるのには使わない。1/1川崎12鞍：囲んだ59頭に3着内36頭中26頭（前半分で切ると71頭に27頭）。"""
    hs = [x for x in b['hs'] if '過去走なし' not in x['fuda']]; n = len(hs); hi = min(n - 1, (n + 1) // 2); lo = min(4, hi)
    if hiro: lo, hi = hi, min(n - 1, -(-2 * n // 3))
    if n < 3: return [x['ub'] for x in hs]
    k = max(range(lo, hi + 1), key=lambda k: (abs(hs[k - 1]['x'] - hs[k]['x']), -k))
    return [x['ub'] for x in hs[:k]]


IRO = {'--ana': '#ffd60a', '--ana2': '#2f9bff'}


def iro(p):
    """黄と青の丸。光も同じ色にし、同じ馬に両方つくときは青をひと回り大きくして二重丸にし、「重なり」の札を添える。"""
    h = open(p, encoding='utf-8').read(); seen = set()
    def f(m):
        c, x, y, w, t = m[1], *map(int, m.groups()[1:]); k = 13 if (x, y) in seen else 0; seen.add((x, y))
        o = '<div class="ring" style="border-color:%s;box-shadow:0 0 12px %s;left:%dpx;top:%dpx;width:%dpx;height:%dpx"></div>' % (c, c, x - k, y - k, w + 2 * k, t + 2 * k)
        return o + ('<div style="position:absolute;z-index:60;left:%dpx;top:%dpx;padding:1px 9px;border-radius:9px;font-size:15px;font-weight:800;line-height:1.35;white-space:nowrap;color:#111;background:linear-gradient(90deg,%s 50%%,%s 50%%)">重なり</div>' % (x + w - 8, y - 6, IRO['--ana'], c) if k else '')
    h = re.sub(r'<div class="ring" style="border-color:(#\w+);left:(-?\d+)px;top:(-?\d+)px;width:(\d+)px;height:(\d+)px"></div>', f, h)
    open(p, 'w', encoding='utf-8').write(h)


def riyu_bar(ki, ao, nm, W):
    """図のいちばん上に載せる「〇＋馬名＋ひとこと理由」。同じ馬は1行にまとめて二重丸。W＝{'黄': 理由, '青': 理由}"""
    o = lambda c, sz: '<span style="display:inline-block;box-sizing:border-box;width:%dpx;height:%dpx;border:5px solid %s;border-radius:50%%;flex:none"></span>' % (sz, sz, c)
    y, b = IRO['--ana'], IRO['--ana2']; L = []
    for u in dict.fromkeys(ki + ao):
        k2 = u in ki and u in ao; w = '／'.join(x for x in ((W.get('黄') if u in ki else ''), (W.get('青') if u in ao else '')) if x)
        mk = '<span style="display:inline-flex;align-items:center;justify-content:center;width:44px;height:44px;box-sizing:border-box;border:5px solid %s;border-radius:50%%;flex:none">%s</span>' % (b, o(y, 24)) if k2 else '<span style="width:44px;display:inline-flex;justify-content:center;flex:none">%s</span>' % o(y if u in ki else b, 36)
        ai = '<span style="font-size:24px;font-weight:800;white-space:nowrap;flex:none">%s</span>' % '・'.join('<span style="color:%s">%s</span>' % z for z in ((y, 'AI1'), (b, 'AI2')) if u in (ki if z[1] == 'AI1' else ao))
        L.append('<div style="display:flex;align-items:center;gap:14px;margin:7px 0">%s<span style="font-size:30px;font-weight:800;white-space:nowrap">%s%s</span><span style="font-size:25px;line-height:1.35;color:#dcdce0">%s%s</span></div>' % (mk + ai, mb(u), H.escape(nm[u]), '<b>重なり</b>　' if k2 else '', H.escape(w)))
    return '<div class="riyu" style="border:2px solid #3a3a42;border-radius:12px;padding:10px 16px;margin-bottom:22px"><div style="display:inline-block;background:#ff453a;color:#fff;font-size:27px;font-weight:800;border-radius:8px;padding:2px 18px;margin-bottom:4px">穴狙い</div>%s</div>' % ''.join(L)


def maru_nobasu(p, t=''):
    """前目の丸。楕円だと角の馬と札に線がかかるので、角の丸い形にして下の札まで延ばす（位置は tenkai_zu の ring のまま）。"""
    h = open(p, encoding='utf-8').read()
    f = lambda m: 'class="ring" style="border-radius:80px;left:%dpx;top:%spx;width:%dpx;height:%dpx"' % (int(m[1]) + 10, m[2], int(m[3]) - 10, int(m[4]) + 34)
    h, n = re.subn(r'class="ring" style="left:(-?\d+)px;top:(-?\d+)px;width:(\d+)px;height:(\d+)px"', f, h)
    if t: h = h.replace('<div class="track"', '<div style="margin:12px 16px 4px;font-size:21px;font-weight:800;color:#ff6b61;line-height:1.4">%s</div><div class="track"' % H.escape(t), 1)
    open(p, 'w', encoding='utf-8').write(h)
    return n


def maru(a):
    """出してある図に、後ろから行く終い1・2位の馬へ赤丸をつけた別の1枚（m<R>.png）。図の中身・元の r<R>.png は変えない。"""
    ds = [(load(p), os.path.dirname(p)) for p in glob.glob(os.path.expanduser('~/kawa/day/*/state.json'))]
    d = opt(a, '--date') or max((s['ymd'] for s, _ in ds), default=None)
    ds = [(s, q) for s, q in ds if s['ymd'] == d and opt(a, '--ven') in (None, s['ven'])]
    if not ds: die('先に kyou.py zu で図を作ってください')
    if len(ds) > 1: raise Futatsu(d, [s['ven'] for s, _ in ds])
    M1 = '--mae' in a; PQ, out = (('e', 'f'), 'w') if M1 else (('c', 'd'), 'm')
    g = lambda k: {k: [int(u) for u in v.split(',')] for k, v in (x.split(':') for x in (opt(a, k) or '').split())}
    KI, AO = g('--uma'), g('--ao')      # 穴の1頭だけに丸（h<R>.png）。--uma＝こちらが選んだ馬は黄、--ao＝もうひとつの方が選んだ馬は青
    U1 = {R: list(dict.fromkeys(KI.get(R, []) + AO.get(R, []))) for R in {**KI, **AO}}
    if U1: PQ, out = ('g', 'i'), 'h'
    S, D = ds[0]; z = D + '/zu/'; card = load(D + '/card.json'); dt = datetime.strptime(d, '%Y%m%d')
    RI = load(D + '/riyu.json', {}) if U1 else {}      # 図の上に載せるひとこと理由。{"1": {"黄": "…", "青": "…"}}
    if U1 and opt(a, '--riyu'): RI.update(load(os.path.expanduser(opt(a, '--riyu')), {})); save(D + '/riyu.json', RI)
    Rs = [str(R) for R in rng(a) if os.path.exists(z + 'b%d.html' % R) and (not U1 or str(R) in U1)]
    for R in U1:
        if R not in Rs or set(U1[R]) - {h['ub'] for h in card[R]['horses']}: die('%sR の図か、その馬番がありません' % R)
    com = ['--ven', S['ven'], '--date', dt.strftime('%Y.%m.%d ') + dt.strftime('%a').upper()] + (['--baba', S['baba']] if S.get('baba') else [])
    bb = opt(a, '--baba') or S.get('baba'); NR = {R: nerau(S['ven'], bb, mae_n(card[R])) for R in Rs} if M1 else {}
    pick_ = {R: (mae_uma(zu_read(z + 'b%s.html' % R), NR[R][0]), []) for R in Rs} if M1 else {R: oi_uma(zu_read(z + 'a%s.html' % R), zu_read(z + 'b%s.html' % R)) for R in Rs}

    if U1: pick_ = {R: (U1[R], []) for R in Rs}

    def draw(j):
        k, o, R = j; m = [] if M1 and k == 'a' else pick_[R][0]      # 前目の丸は直線の図にだけ、ひとつ
        r = py('tenkai_zu.py', D + '/card.json', z + o + R + '.html', '--R', R, *com, *WAYS[k], '--no-marulegend', *((['--each'] if not M1 else []) + ['--ana', '%s:%s' % (R, ','.join(map(str, m)))] if m and not U1 else []),
               *(['--each', '--each2'] if U1 else []), *[x for c, c2, G in (('--ana', '--ring-color', KI), ('--ana2', '--ring-color2', AO)) if G.get(R) for x in (c, '%s:%s' % (R, ','.join(map(str, G[R]))), c2, IRO[c])])
        if r.returncode: return '%sR 図: %s' % (R, r.stderr.strip()[-200:])
        if M1 and m and maru_nobasu(z + o + R + '.html', NR[R][1]) != 1: return '%sR 丸が描けていない' % R
        if U1:
            iro(z + o + R + '.html')
            if k == 'a' and RI.get(R):
                h = open(z + o + R + '.html', encoding='utf-8').read(); open(z + o + R + '.html', 'w', encoding='utf-8').write(h.replace('<body>', '<body>' + riyu_bar(KI.get(R, []), AO.get(R, []), {x['ub']: x['name'] for x in card[R]['horses']}, RI[R]), 1))
        x, y = zu_read(z + k + R + '.html'), zu_read(z + o + R + '.html')
        n = open(z + o + R + '.html', encoding='utf-8').read().count('class="ring"')
        if x['hs'] != y['hs'] or n != (len(KI.get(R, [])) + len(AO.get(R, [])) if U1 else min(1, len(m)) if M1 else len(m)): return '%sR 元の図と違う（丸%d・馬%d）' % (R, n, len(m))
    jobs = [(k, o, R) for R in Rs for k, o in zip('ab', PQ)]
    with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
        ng = [x for x in ex.map(draw, jobs) if x]
        if ng: die('\n'.join(ng))
        save(z + 'maru.json', [{'html': z + o + R + '.html', 'png': z + o + R + '.png'} for _, o, R in jobs])
        r = subprocess.run(['node', HERE + '/kyou_shot.js', z + 'maru.json'], capture_output=True, text=True)
        if r.returncode: die('画像化に失敗: ' + r.stderr[-300:])
        list(ex.map(lambda R: tate(D, R, *PQ, out), Rs))
    nm = {R: {h['ub']: h['name'] for h in card[R]['horses']} for R in Rs}; f = lambda R, us: '、'.join(mb(u) + nm[R][u] for u in us) or '−'
    if U1:
        for p, G in (('/ana.json', KI), ('/ao.json', AO)):
            N = load(D + p, {}); N.update({R: G[R] for R in Rs if R in G and (start_at(d, card[R]['start']) or now()) > now()}); save(D + p, N)
        print('| R | 黄＝AI1の穴馬 | 青＝AI2の穴馬 |\n|---|---|---|\n' + '\n'.join('| %s | %s | %s |' % (R, f(R, KI.get(R, [])), f(R, AO.get(R, []))) for R in Rs))
    elif M1:
        N = load(D + '/nerau.json', {})      # 検証は発走前に囲んだ馬で数える。発走した鞍は書き直さない
        N.update({R: pick_[R][0] for R in Rs if (start_at(d, card[R]['start']) or now()) > now()}); save(D + '/nerau.json', N)
        print('| R | 狙う所 | 赤丸の馬 | 丸の中の1番手 | 丸の外の1〜3人気（消さない） |\n|---|---|---|---|---|\n' + '\n'.join('| %s | %s | %s | %s | %s |' % (
            R, NR[R][1], f(R, pick_[R][0]), f(R, naka(card[R], pick_[R][0])[:1]),
            f(R, [h['ub'] for h in sorted(card[R]['horses'], key=lambda h: h.get('nin') or 99) if (h.get('nin') or 99) <= 3 and h['ub'] not in pick_[R][0]]) if any(h.get('nin') for h in card[R]['horses']) else 'オッズ未発表') for R in Rs))
    else: print('| R | 赤丸（終い1・2位で、1枚目の後ろ半分） | 終い1・2位だが前にいる馬（丸なし） |\n|---|---|---|')
    for R in Rs if not M1 and not U1 else []: print('| %s | %s | %s |' % (R, f(R, pick_[R][0]), f(R, pick_[R][1])))
    print('\n%s %s　カード %s\n送る画像: %s' % (d, S['ven'], S.get('card_at'), ' '.join(z + '%s%s.png' % (out, R) for R in Rs)))


def tate(D, R, up, dn, out):
    from PIL import Image
    ims = [Image.open('%s/zu/%s%s.png' % (D, k, R)).convert('RGB') for k in (up, dn)]
    w = max(i.width for i in ims); o = Image.new('RGB', (w, sum(i.height for i in ims)), (12, 12, 14)); y = 0
    for i in ims: o.paste(i, (0, y)); y += i.height
    o.save('%s/zu/%s%s.png' % (D, out, R))


def cyo(D, ymd, card, Rs):
    hd, why = cookie_kbn(ymd, card)
    if not hd: return why
    p = D + '/cyokyo_new.json'
    py('cyokyo.py', hd, ymd[4:], *[R for R in Rs if str(R) in card], '--json', p)
    new = {R: v for R, v in (load(p) or {}).items() if v}
    c = load(D + '/cyokyo.json', {}); c.update(new); save(D + '/cyokyo.json', c)
    return new or 'この鞍の調教が空'


def tenken(D, card, todo, ven, baba, kak):
    """送る前の自己点検。ng は送ってはいけないもの、warn は添えて言うもの。"""
    from PIL import Image
    ng, warn = [], []
    for R in todo:
        v = card[R]; want = {h['ub']: h['name'] for h in v['horses']}
        nin = {h['ub']: h.get('nin') for h in v['horses']}
        m = MUKI.get((ven, v['dist']))
        if not m: warn.append('%sR %s%dm は向きをまだ確かめていない ── ユーザーに聞く' % (R, ven, v['dist']))
        for k in WAYS:
            p = '%s/zu/%s%s' % (D, k, R)
            if not os.path.exists(p + '.png'): ng.append('%sR %s が無い' % (R, k)); continue
            z = zu_read(p + '.html'); got = {x['ub']: x['name'] for x in z['hs']}
            if got != want: ng.append('%sR %s 馬がカードと違う: %s' % (R, k, sorted(set(got.items()) ^ set(want.items()))))
            if m:
                w = (m[2], '上') if k in 'bp' else (m[0], m[1])
                if (z['mae'], z['rachi']) != w: ng.append('%sR %s 向き: 図は%sが前・ラチ%s／正しくは%sが前・ラチ%s' % (R, k, z['mae'], z['rachi'], *w))
            if baba and baba not in z['head']: ng.append('%sR %s 馬場「%s」が見出しに無い' % (R, k, baba))
            if ven not in z['head']: ng.append('%sR %s 場が違う: %s' % (R, k, z['head']))
            if k in 'ab':
                for x in z['hs']:
                    if any('穴' in f for f in x['fuda']) and not (nin[x['ub']] or 0) >= 6:
                        ng.append('%sR 穴の札が条件外 %s %s人気' % (R, mb(x['ub']), nin[x['ub']]))
            if kak.get(k + R): warn.append('%sR %s 札が隠れている %s' % (R, {'a': '上', 'b': '下'}.get(k, '馬名だけ'), '・'.join(kak[k + R])))
        w = Image.open('%s/zu/r%s.png' % (D, R)).width
        if w != 2136: ng.append('%sR 画像の幅が %d（2136のはず）' % (R, w))
    return ng, warn


def pos1(card, R, ven):
    """1枚目の pos（数字）。先頭圏の頭数にだけ使う。並びは図から読む。"""
    import tenkai_zu as TZ
    TZ.POS_NAMA = TZ.POS_MAZERU = True
    return sorted(r['pos'] for r in (TZ.row_of(h, card[R]['dist'], {}, ven) for h in card[R]['horses'])
                  if r.get('pos') is not None)


def kyusha(card, ymd, ven, w):
    """知らせてと頼まれた厩舎の馬（notes/live/chui_kyusha.json）。出馬表の名前は3文字で切れている。期限を過ぎたら出さない。"""
    if not w or ven != w['場'] or ymd > w['まで']: return []
    out = []
    for k in w['厩舎']:
        z = ['%sR%s%s%s' % (R, mb(h['ub']), h['name'], '(%s人)' % h['nin'] if h.get('nin') else '') for R, v in card.items() for h in v['horses'] if (h.get('tr') or '').strip() == k[:3]]
        out.append('- %s: %s' % (k, ' '.join(z) or 'なし'))
    return ['', '**要注意の厩舎**（%s/%sまで知らせる約束）' % (w['まで'][4:6], w['まで'][6:])] + out


def wareru(nin, jun):
    """1番人気が直線の図で5番目以降＝図と人気が割れた鞍。知らせるだけで図は変えない（人気馬を図だけで降ろさない。ルール55・68）。"""
    return ['図と人気が割れた（1番人気%sは直線%d番目）' % (mb(u), i + 1) for i, u in enumerate(jun) if i >= 4 and nin.get(u) == 1]


def kinso(v, us):
    """過去走（最大5走）のうち3着以内だった数。→ [(馬番, 3着以内, 走数)]。過去走の無い馬は出さない。"""
    P = {h['ub']: [p['chaku'] for p in h['past'] if p.get('chaku')] for h in v['horses']}
    return [(u, sum(c <= 3 for c in P[u]), len(P[u])) for u in us if P.get(u)]


def naka(v, us):
    """丸の中を、近5走の勝ち馬との着差（新しい走ほど重い平均。勝ちは0・上限4秒）が小さい順に。着差の取れない馬は入れない。"""
    def g(h):
        x = [0 if p['chaku'] == 1 else min(4, p['sa']) for p in h['past'] if p.get('chaku') and (p['chaku'] == 1 or p.get('sa') is not None)]
        return sum(a * (len(x) - i) for i, a in enumerate(x)) / (len(x) * (len(x) + 1) / 2) if x else None
    G = {h['ub']: g(h) for h in v['horses']}
    return sorted((u for u in us if G.get(u) is not None), key=lambda u: G[u])


def toshi_hyo(res, card={}):
    """その日の年齢別（3歳だけ・2歳だけの鞍は除く）。頭数どおりに来た場合の数と並べる。
    3鞍以上で3頭以上・頭数どおりの1.4倍以上来た年齢は「偏り」とし、残りの鞍の該当馬を挙げる。1日の中だけの偏りで、次の日には持ち越さない。"""
    T, k = {}, 0
    for R in sorted(res):
        H = [(int(re.search(r'\d+', h['sei']).group()), h) for h in res[R]['horses'].values() if h.get('chaku') and re.search(r'\d', h.get('sei') or '')]
        if len({a for a, _ in H}) < 2: continue
        k += 1
        for a, h in H:
            t = T.setdefault(a, [0, 0, 0, 0., 0, 0]); t[0] += 1; t[1] += h['chaku'] <= 3; t[2] += h['chaku'] == 1; t[3] += 3 / len(H)
            if (h.get('nin') or 0) >= 4: t[4] += 1; t[5] += h['chaku'] <= 3
    hot = [a for a, t in sorted(T.items()) if k >= 3 and t[1] >= 3 and t[1] >= 1.4 * t[3]]; nk = []
    for R in sorted(map(int, card)):
        hs = card[str(R)]['horses']
        if R not in res and len({h.get('age') for h in hs}) > 1:
            us = [(h['ub'], h['name'], h['age']) for h in hs if h.get('age') in hot]
            if us: nk.append('- %dR %s' % (R, '、'.join('%s%s(%d歳)' % (mb(u), n, a) for u, n, a in us)))
    nk = (['', '★ いまのところ%sがよく来ている。' % '・'.join('%d歳' % a for a in hot) + ('残りの鞍の該当馬:' if nk else '')] + nk) if hot else []
    return ['', '**年齢別（年齢の混ざった%d鞍）**' % k, '', '| 年齢 | 3着内 | 1着 | 頭数どおりなら3着内 | 4番人気以下で3着内 |', '|---|---|---|---|---|'] + [
        '| %d歳 | %s | %d | %.1f | %d中%d |' % (a, pct(t[1], t[0]), t[2], t[3], t[4], t[5]) for a, t in sorted(T.items())] + nk if k else []


def ana_hyo(G, res, nm='AI1の穴馬（黄の丸）'):
    """発走前に「穴」で丸をつけた馬が、どうだったか。"""
    X = [(int(R), u, res[int(R)]['horses'].get(str(u)) or {}) for R, us in sorted(G.items(), key=lambda t: int(t[0])) if int(R) in res for u in us]
    return ['', '**%s**: ' % nm + ' '.join('%dR%s%s着(%s人気)' % (R, mb(u), h.get('chaku') or '−', h.get('nin') or '−') for R, u, h in X)] if X else []


def shirase_hyo(card, res, Z, N={}):
    """図に添えた知らせ2つ（近走で3着以内が少ない・図と人気が割れた）が、その日どうだったか。"""
    A, B, C = [], [], []
    for R in sorted(Z):
        H = res[R]['horses']; jun = [x['ub'] for x in Z[R][1]['hs']]; c = lambda u: (H.get(str(u)) or {}).get('chaku')
        if str(R) not in card: continue
        for u, k, n in kinso(card[str(R)], jun[:2]):
            if c(u) and (2 * k >= n or n >= 3): (A if 2 * k >= n else B).append((R, u, c(u)))      # 1〜2走で少ない馬は判断しない
        C += [(R, u, c(u)) for i, u in enumerate(jun) if i >= 4 and (H.get(str(u)) or {}).get('nin') == 1 and c(u)]
    f = lambda nm, X: '| %s | %s | %d |' % (nm, pct(sum(x[2] <= 3 for x in X), len(X)), sum(x[2] == 1 for x in X))
    W = [(R, [c(u) for u in N.get(str(R)) or mae_uma(Z[R][1]) if c(u)]) for R in sorted(Z) for H in [res[R]['horses']] for c in [lambda u, H=H: (H.get(str(u)) or {}).get('chaku')]]
    i3 = [sum(x <= 3 for x in v) for _, v in W]
    T1, T2, NS = [], [], []
    for R in sorted(Z):
        H = res[R]['horses']; us = N.get(str(R)) or mae_uma(Z[R][1]); c = lambda u: (H.get(str(u)) or {}).get('chaku')
        q = [u for u in naka(card[str(R)], us) if c(u)] if str(R) in card else []
        T1 += [(R, u, c(u)) for u in q[:1]]; T2 += [(R, u, c(u)) for u in [x['ub'] for x in Z[R][1]['hs']][:1] if c(u)]
        NS += [(R, int(u), h['chaku']) for u, h in H.items() if h.get('chaku') and (h.get('nin') or 99) <= 3 and int(u) not in us]
    maru_ = ['', '**前目の赤丸の答え合わせ（%d鞍）** 囲んだ%d頭から3着内%d頭。勝ち馬が入った %d鞍・3着内が2頭以上 %d鞍・3頭とも %d鞍' % (len(W), sum(len(v) for _, v in W), sum(i3), sum(1 in v for _, v in W), sum(x >= 2 for x in i3), sum(x >= 3 for x in i3)),
             '鞍ごと（3着内／囲んだ頭数）: ' + ' '.join('%dR %d/%d' % (R, x, len(v)) for (R, v), x in zip(W, i3))] if W else []
    if maru_: maru_ += ['', '| 赤丸まわり | 3着内 | 1着 |', '|---|---|---|', f('丸の中で近走の着差が小さい1番手', T1), f('（比べる）図の1番目', T2), f('丸の外の1〜3番人気', NS),
                        '', '丸の外の1〜3番人気: ' + ' '.join('%dR%s%d着' % (R, mb(u), x) for R, u, x in NS)]
    return maru_ + ['', '**図に添えた知らせの答え合わせ**', '', '| 馬 | 3着内 | 1着 |', '|---|---|---|', f('直線の上位2頭・近走の半分以上で3着以内', A),
            f('直線の上位2頭・半分未満（3走以上。知らせた馬）', B), f('1番人気が直線の図で5番目以降', C)] if A or B or C else maru_


def nerai(a):
    """発走前に中心に挙げた馬を残す。発走した鞍は足しも直しもしない（あとから良く見せないため）。"""
    xs = [x for x in a if re.fullmatch(r'\d+:\d+(,\d+)*', x)]
    ymd, ven = opt(a, '--date'), opt(a, '--ven')
    if not xs: die('例: nerai 4:10 3:10,2（R:馬番）')
    if not (ymd and ven): ymd, ven, _ = pick(a, False)
    D = daydir(a, ymd, ven); card = load(D + '/card.json', {}); N = load(D + '/nerai.json', {})
    for x in xs:
        R, us = x.split(':'); us = [int(u) for u in us.split(',')]; v = card.get(R)
        if not v: die('%sRのカードが無い。先に zu' % R)
        if set(us) - {h['ub'] for h in v['horses']}: die('%sRにいない馬番: %s' % (R, x))
        s = start_at(ymd, v['start'])
        if not s or s <= now(): print('%sRは発走ずみ（か時刻なし）なので残さない' % R); continue
        N[R] = {'ub': us, 'at': now().strftime('%m/%d %H:%M')}
    save(D + '/nerai.json', N)
    print('%s %s　' % (ymd, ven) + ' '.join('%sR%s' % (R, ''.join(map(mb, N[R]['ub']))) for R in sorted(N, key=int)))


def nerai_hyo(N, res, Z):
    """挙げた鞍だけで、挙げた馬・図の1番目・1番人気を並べる。1鞍に2頭挙げても1鞍と数え、頭数も出す。"""
    Rs = [R for R in sorted(res) if str(R) in N and R in Z]
    if not Rs: return []
    c = lambda R, u: (res[R]['horses'].get(str(u)) or {}).get('chaku') or 99
    fv = lambda R: [int(u) for u, h in res[R]['horses'].items() if h.get('nin') == 1]
    o = ['', '**発走前に挙げた馬（挙げた%d鞍・のべ%d頭）**' % (len(Rs), sum(len(N[str(R)]['ub']) for R in Rs)), '', '| 選び方 | 3着内 | 1着 |', '|---|---|---|']
    for nm, f in (('挙げた馬', lambda R: N[str(R)]['ub']), ('直線の図の1番目', lambda R: [Z[R][1]['hs'][0]['ub']]), ('1番人気', fv)):
        o.append('| %s | %d/%d鞍 | %d |' % (nm, sum(any(c(R, u) <= 3 for u in f(R)) for R in Rs), len(Rs), sum(any(c(R, u) == 1 for u in f(R)) for R in Rs)))
    t = lambda x: '外' if x == 99 else '%d着' % x
    o += ['', ' '.join('%dR%s' % (R, '・'.join('%s%s' % (mb(u), t(c(R, u))) for u in N[str(R)]['ub'])) for R in Rs)]
    no = [R for R in sorted(res) if str(R) not in N]
    return o + (['挙げていない鞍: ' + ' '.join('%dR' % R for R in no)] if no else [])


def yomi(D, card, todo, shin, ymd, ven, S, bR, memo, warn, ng, cy):
    o = ['# %s/%s %s　馬場 %s　カード %s' % (ymd[4:6], ymd[6:], ven,
         ('「%s」' % S['baba'] + ('（%dRの結果）' % bR if bR else '')) if S.get('baba') else '未発表', S.get('card_at') or '保存ぶん'), '']
    if ng: o += ['## ★★ 送らない。先に直す', ''] + ['- ' + x for x in ng] + ['']
    o += ['| R | 発走 | 距離 | 1枚目（前から） | 直線（前から） | 穴の札 | 気をつける |', '|---|---|---|---|---|---|---|']
    for R in todo:
        v = card[R]; nin = {h['ub']: h.get('nin') for h in v['horses']}
        z1, z2 = zu_read('%s/zu/a%s.html' % (D, R)), zu_read('%s/zu/b%s.html' % (D, R))
        f = lambda u: mb(u) + ('%s人' % nin[u] if nin.get(u) else '')
        ana = [x['ub'] for x in z2['hs'] if any('穴' in s for s in x['fuda'])]
        p = pos1(card, R, ven); n0 = sum(x < .2 for x in p); ki = []
        if len(z1['grp'][0]) > 1: ki.append('1枚目の先頭は%sが同じ位置' % '・'.join(mb(x['ub']) for x in z1['grp'][0]))
        if len(z2['grp'][0]) > 1: ki.append('直線の先頭は%sが同じ位置' % '・'.join(mb(x['ub']) for x in z2['grp'][0]))
        if n0 == 0: ki.append('先頭圏0頭')
        elif n0 >= 5: ki.append('先頭圏%d頭' % n0)
        kp = [h['ub'] for h in v['horses'] if not h['past']]
        if kp: ki.append('過去走なし%s＝中央に仮置き' % ''.join(map(mb, kp)))
        us = [x['ub'] for x in z2['hs'][-(len(z2['hs']) // 3):] if x['ub'] in ana]
        if us: ki.append('穴%sは直線でも後ろ3分の1' % '・'.join(map(mb, us)))
        if (ven, v['dist']) == ('川崎', 2000): ki.append('ルール41の距離')
        t2 = [x['ub'] for x in z2['hs'][:2]]
        few = [(u, k, n) for u, k, n in kinso(v, t2) if n >= 3 and 2 * k < n]
        if few: ki.append('上位2頭でも近走で3着以内が少ない' + '・'.join('%s(%d/%d)' % (mb(u), k, n) for u, k, n in few))
        ki += wareru(nin, [x['ub'] for x in z2['hs']])
        o.append('| %s | %s | %d | %s | **%s** → %s | %s | %s |' % (R, v['start'], v['dist'], narabi(z1, 4),
                 '・'.join(map(f, t2)), narabi({'grp': [[x] for x in z2['hs'][2:]]}, 3), ' '.join(map(f, ana)) or '−', '、'.join(ki) or '−'))
    import kyou_uma as KU
    o += KU.nashi(card, load(D + '/uma.json', {}), [int(R) for R in todo])
    o += kyou_soto.shirase(card, [int(R) for R in todo])
    if shin: o += ['', '新馬戦（全頭が過去走0本）なので図なし: ' + '・'.join(R + 'R' for R in shin)]
    if memo: o += ['', '変わったこと: ' + '／'.join(memo)]
    if not any(h.get('nin') for v in card.values() for h in v['horses']): o += ['', 'オッズがまだ無いので穴の札は出ない（当日に取り直すと出る）。']
    if isinstance(cy, str): o += ['', '調教: ' + cy]
    elif cy: o += ['', '調教: %d頭ぶん保存（cyokyo.json）。↗ ' % sum(map(len, cy.values())) +
                   ' '.join('%sR%s' % (R, ''.join(mb(int(u)) for u, z in v.items() if z['ya'] == '↗')) for R, v in cy.items() if any(z['ya'] == '↗' for z in v.values()))]
    o += kyusha(card, ymd, ven, load(REPO + '/notes/live/chui_kyusha.json'))
    if warn: o += ['', '点検で気づいたこと'] + ['- ' + x for x in warn]
    return '\n'.join(o)


# ───────── 検証 ─────────
def soui(seq):
    n = sum(map(len, seq)); o, k = {}, 1       # 括弧＝同位（ルール170）
    for g in seq:
        for u in g: o[u] = (k, (k - 1) / (n - 1) if n > 1 else 0.0)
        k += len(g)
    return o


def pace(d):
    """(前, 後, 差, H/M/S)。後3F−前3F。800mだけ半分割りで閾値も別（ルール87・116・126）。"""
    L = d.get('lap') or []
    if len(L) < 4: return None
    if len(L) == 4: f, b, hi, lo = sum(L[:2]), sum(L[2:]), 2.5, 1.5
    else: f, b, hi, lo = sum(L[1:4] if L[0] < 8 else L[:3]), sum(L[-3:]), 1.5, -.5
    s = round(b - f, 1)
    return round(f, 1), round(b, 1), s, 'H' if s >= hi else 'S' if s <= lo else 'M'


def rows(res):
    """1頭1行。すべての表はここからだけ作る。"""
    out = []
    for R, d in sorted(res.items()):
        a, b = soui(d['corner'][0]['seq']), soui(d['corner'][-1]['seq'])
        run = {int(u): h for u, h in d['horses'].items() if h.get('chaku')}
        ag = sorted({h['agari'] for h in run.values() if h.get('agari')})   # 同着は詰めて数える（1位が2頭なら次は2位）
        mn = min((h['t'] - h['agari'] for h in run.values() if h.get('t') and h.get('agari')), default=None)
        for u, h in run.items():
            out.append({'R': R, 'ub': u, 'name': h['name'], 'chaku': h['chaku'], 'nin': h.get('nin'), 'waku': h.get('waku'),
                        'dw': h.get('dw'), 'agari': h.get('agari'), 'tsuka': h.get('tsuka'), 'in3': h['chaku'] <= 3,
                        'c1': a.get(u, (None, None))[1], 'b4': b.get(u, (None, None))[0], 'c4': b.get(u, (None, None))[1],
                        'ar': ag.index(h['agari']) + 1 if h.get('agari') else 99,
                        'nk': round(h['t'] - h['agari'] - mn, 2) if mn is not None and h.get('t') and h.get('agari') else None})
    return out


def ato(Rs, start, made):
    """発走より後に作った図の鞍。予想として出していないので、答え合わせで断る（2026-12-25 浦和6〜8R）。"""
    return [R for R in Rs if start.get(R) and made[R] > start[R]]


def ato_bun(M):
    if not M.get('ato'): return ''
    z = [x for x in M['zu'] if x['R'] not in M['ato']]; an = [y for x in z for y in x['ana']]
    t = '%sRの図は発走後に作ったもの。' % '・'.join(map(str, M['ato']))
    if not z: return t + '発走前に作った図は無い。'
    return t + 'のぞくと、上位2頭のどちらかが来たのは%d鞍中%d鞍' % (len(z), sum(x['hit'] > 0 for x in z)) + ('、穴の札は%d頭中%d頭が着外。' % (len(an), sum(y[2] > 3 for y in an)) if an else '。')


def kekka(a):
    ymd = opt(a, '--date'); ven = opt(a, '--ven')
    if '--saved' in a:
        if not (ymd and ven): die('--saved には --date と --ven が要ります')
        base = None
    else:
        ymd, ven, base = pick(a, True)
    D = daydir(a, ymd, ven); S = load(D + '/state.json', {}); card = load(D + '/card.json', {})
    mada = {}
    for R in range(1, 13):
        p = '%s/res/r%02d.json' % (D, R)
        s = start_at(ymd, card[str(R)]['start']) if str(R) in card else None
        if base and not (s and s + timedelta(minutes=8) > now()):
            x = get_res(D, base, R)
        else:
            x = res_ok(load(p))
        if x: mada[R] = x
        if x == ['楽天が読めない']: break
    res = {R: load('%s/res/r%02d.json' % (D, R)) for R in range(1, 13) if os.path.exists('%s/res/r%02d.json' % (D, R))}
    res = {R: d for R, d in res.items() if d.get('corner') and any(h.get('chaku') for h in d['horses'].values())}
    if not res: die('読める結果がまだありません: ' + ' '.join('%dR%s' % (R, '/'.join(x)) for R, x in mada.items()))
    Z = {R: (zu_read('%s/zu/a%d.html' % (D, R)), zu_read('%s/zu/b%d.html' % (D, R))) for R in res if os.path.exists('%s/zu/b%d.html' % (D, R))}
    M = matome(res, Z, load(D + '/cyokyo.json'))
    M['ato'] = ato([R for R in Z], {R: start_at(ymd, card[str(R)]['start']) for R in Z if str(R) in card},
                   {R: datetime.fromtimestamp(os.path.getmtime('%s/zu/b%d.html' % (D, R)), JST) for R in Z})
    bb = sorted({d['baba'] for d in res.values() if d.get('baba')})
    mada = {R: x for R, x in mada.items() if x != ['未掲載'] or not card or str(R) in card}      # 11Rまでの日の12Rは足りない鞍ではない
    md = hyo(M, res, Z, ymd, ven, bb, mada, nerai_hyo(load(D + '/nerai.json', {}), res, Z) + shirase_hyo(card, res, Z, load(D + '/nerau.json', {})) + ana_hyo(load(D + '/ana.json', {}), res) + ana_hyo(load(D + '/ao.json', {}), res, 'AI2の穴馬（青の丸）') + kyou_soto.kotae(card, res) + toshi_hyo(res, card))
    if base: kyou_soto.tasu(res.values())      # 次に出てきたときに知らせる（soto_make.json はコミットする）
    open(D + '/kekka.md', 'w').write(md); save(D + '/matome.json', M)
    print(md)
    baba_png(D, M, ymd, ven, bb, len(res))
    print('\n馬場感の画像: %s/baba.png' % D)


def wari(rs, key, bands):
    return [(nm, sum(r['in3'] for r in rs if key(r) is not None and lo <= key(r) < hi),
             sum(1 for r in rs if key(r) is not None and lo <= key(r) < hi)) for nm, lo, hi in bands]


GO = [('0.0-0.2', 0, .2), ('0.2-0.4', .2, .4), ('0.4-0.6', .4, .6), ('0.6-0.8', .6, .8), ('0.8-1.0', .8, 1.01)]


def matome(res, Z, CY):
    rs = rows(res); M = {'n': len(rs), 'in3': sum(r['in3'] for r in rs), 'sum': {R: 0 for R in res}}
    # 割り切れる境目（0.6など）が浮動小数でこぼれないよう丸めて比べる
    q = lambda k: (lambda r: None if r[k] is None else round(r[k], 6))
    M['c4'], M['c1'] = wari(rs, q('c4'), GO), wari(rs, q('c1'), GO)
    M['nk'] = wari(rs, q('nk'), [('0-0.5秒', 0, .5), ('0.5-1.0', .5, 1), ('1.0-1.5', 1, 1.5), ('1.5-2.5', 1.5, 2.5), ('2.5以上', 2.5, 99)])
    M['waku'] = wari(rs, q('waku'), [('1-2枠', 1, 3), ('3-4枠', 3, 5), ('5-6枠', 5, 7), ('7-8枠', 7, 9)])
    M['dw'] = wari(rs, lambda r: int(r['dw']) if r['dw'] not in (None, '') else None, [('−6以下', -99, -5), ('−5〜−1', -5, 0), ('±0', 0, 1), ('+1〜+5', 1, 6), ('+6以上', 6, 99)])
    g = lambda c: [sum(r['in3'] for r in c), len(c)]
    f = lambda r: r['c4'] is not None and r['c4'] <= .2 + 1e-9
    M['cell'] = {'前×上がり3位内': g([r for r in rs if f(r) and r['ar'] <= 3]), '前×4位以下': g([r for r in rs if f(r) and r['ar'] > 3]),
                 '前以外×上がり3位内': g([r for r in rs if not f(r) and r['ar'] <= 3]), '前以外×4位以下': g([r for r in rs if not f(r) and r['ar'] > 3])}
    mv = [r for r in rs if r['c1'] is not None and r['c4'] is not None]
    M['michi'] = {'上げた': g([r for r in mv if r['c1'] - r['c4'] > 1e-9]), '変わらず': g([r for r in mv if abs(r['c1'] - r['c4']) <= 1e-9]),
                  '下げた': g([r for r in mv if r['c1'] - r['c4'] < -1e-9])}
    M['fav'] = {'勝': sum(r['chaku'] == 1 for r in rs if r['nin'] == 1), '3内': sum(r['in3'] for r in rs if r['nin'] == 1), '鞍': len({r['R'] for r in rs if r['nin'] == 1})}
    M['pay'] = {R: d['pay']['三連単'][0]['yen'] for R, d in res.items() if (d.get('pay') or {}).get('三連単')}
    M['pace'] = {R: pace(d) for R, d in res.items()}
    M['win'] = [r for r in rs if r['chaku'] == 1]
    M['late'] = [r for r in rs if r['in3'] and r['c4'] is not None and r['c4'] >= .6 - 1e-9]
    by = {(r['R'], r['ub']): r for r in rs}; zz = []
    jun = {'1枚目': {}, '直線': {}}
    for R, (z1, z2) in Z.items():
        d = res[R]; g1 = [x['ub'] for x in z1['grp'][0]]; hana, h4 = d['corner'][0]['seq'][0], d['corner'][-1]['seq'][0]
        nig = [MARU.index(c) for c in z1['hdl'].get('nige', '') if c in MARU][:1] or g1[:1]
        top = [x['ub'] for x in z2['hs'][:2]]; i3 = {u for (r, u), v in by.items() if r == R and v['in3']}
        w = {u for (r, u), v in by.items() if r == R and v['chaku'] == 1}
        ana = [x['ub'] for x in z2['hs'] if any('穴' in s for s in x['fuda'])]
        for nm, z in (('1枚目', z1), ('直線', z2)):
            for i, x in enumerate(z['hs']):
                r = by.get((R, x['ub']))
                if r:
                    k = '1番目' if i == 0 else '2番目' if i == 1 else '3-6番目' if i < 6 else '7番目以降'
                    c = jun[nm].setdefault(k, [0, 0]); c[1] += 1; c[0] += r['in3']
        rk = {nm: {x['ub']: i + 1 for i, x in enumerate(z['hs'])} for nm, z in (('1枚目', z1), ('直線', z2))}
        zz.append({'R': R, 'nige': nig[0], 'hana': hana, 'o1': nig[0] in hana, 'o1t': bool(set(g1) & set(hana)), 'top2': top, 'o4': top[0] in h4,
                   'hit': len(set(top) & i3), 'win': bool(set(top) & w), 'pace': z1['pace'],
                   'ana': [[u, by[(R, u)]['nin'], by[(R, u)]['chaku']] for u in ana if (R, u) in by],
                   'in3': [[r['ub'], r['name'], r['nin'], rk['1枚目'].get(r['ub']), rk['直線'].get(r['ub'])] for r in sorted((v for (x, _), v in by.items() if x == R and v['in3']), key=lambda r: r['chaku'])]})
    M['zu'], M['jun'] = zz, jun
    if CY:
        ho = {}; ya = {}
        for r in rs:
            z = CY.get(str(r['R']), {}).get(str(r['ub']))
            if not z: continue
            n = sum(1 for x in z['runs'] if re.search(r'\d', x['date']))   # 日付の入った本数（ルール182）
            for t, k in ((ho, '%s本' % min(n, 3) + ('以上' if n >= 3 else '')), (ya, z['ya'] or 'なし')):
                c = t.setdefault(k, [0, 0]); c[1] += 1; c[0] += r['in3']
        M['cyo'] = {'日付入り': ho, '矢印': ya}
    # 自己点検：どの割り方でも頭数と3着内の合計が元に戻ること
    for k in ('c4', 'michi', 'cell'):
        v = M[k].values() if isinstance(M[k], dict) else [(h, n) for _, h, n in M[k]]
        t = tuple(map(sum, zip(*[(x[0], x[1]) for x in v])))
        miss = sum(1 for r in rs if (r['c4'] is None if k != 'michi' else r['c1'] is None or r['c4'] is None)) if k != 'cell' else 0
        if t[1] + miss != M['n']: die('検算が合わない %s: %s 対 %s' % (k, t, M['n']))
    return M


def hyo(M, res, Z, ymd, ven, bb, mada, ne=()):
    n = len(res); o = ['# %s/%s %s　%d鞍ぶん・完走%d頭　馬場 %s' % (ymd[4:6], ymd[6:], ven, n, M['n'], '→'.join(bb)), '']
    if mada: o += ['まだ・足りない鞍: ' + ' '.join('%dR(%s)' % (R, '・'.join(x)) for R, x in mada.items()), '']
    if M['n'] and n < 6: o += ['※ %d鞍しかない。「いまのところ」と書く（ルール171）。' % n, '']
    z = M['zu']
    if z:
        k = len(z); an = [(x['R'], *y) for x in z for y in x['ana']]
        o += ['## 図の答え合わせ（図のある%d鞍）' % k, '', '| 物差し | 結果 |', '|---|---|',
              '| 逃げ馬の札 | %d/%d（同じ位置も入れて%d） |' % (sum(x['o1'] for x in z), k, sum(x['o1t'] for x in z)),
              '| 直線の先頭＝実際の4角1番手 | %d/%d |' % (sum(x['o4'] for x in z), k),
              '| 直線の上位2頭 | どちらか3着内 **%d/%d**・勝ち馬 %d・2頭とも %d |' % (sum(x['hit'] > 0 for x in z), k, sum(x['win'] for x in z), sum(x['hit'] == 2 for x in z)),
              '| 穴の札 | %s |' % (pct(sum(x[3] <= 3 for x in an), len(an)) + '　' + ' '.join('%dR%s(%s人気%d着・%s円)' % (R, mb(u), ni, c, format(M['pay'].get(R, 0), ',')) for R, u, ni, c in an if c <= 3) if an else '札なし'),
              '| ペースの帯 | %d/%d（帯 %s） |' % (sum(x['pace'] == (M['pace'][x['R']] or '???x')[3] for x in z), k, ' '.join('%d%s' % (x['R'], x['pace']) for x in z)), '',
              '| 図の順位 | 1番目 | 2番目 | 3-6番目 | 7番目以降 |', '|---|---|---|---|---|']
        o += ['| %s | %s |' % (nm, ' | '.join(pct(*M['jun'][nm].get(q, (0, 0))) for q in ('1番目', '2番目', '3-6番目', '7番目以降'))) for nm in ('1枚目', '直線')]
        if ato_bun(M): o += ['', '★ ' + ato_bun(M)]
        o += list(ne)
        ms = sorted([x for x in z if not x['hit']] + [x for x in z if x['hit'] and M['pay'].get(x['R'], 0) == max(M['pay'].values(), default=-1)], key=lambda x: -M['pay'].get(x['R'], 0))
        if ms:
            o += ['', '外した鞍と、いちばん荒れた鞍']
            o += ['- %dR %s円　' % (x['R'], format(M['pay'].get(x['R'], 0), ',')) + ' → '.join('%s%s(%s人気・図は1枚目%s位／直線%s位)' % (mb(u), nm, ni, r1, r2) for u, nm, ni, r1, r2 in x['in3']) for x in ms]
    T = lambda t, b: ['', '**%s**' % t, '', '| ' + ' | '.join(x[0] for x in b) + ' |', '|' + '---|' * len(b), '| ' + ' | '.join(pct(x[1], x[2]) for x in b) + ' |']
    dd = lambda d: [(k, v[0], v[1]) for k, v in d.items()]
    o += ['', '## その日の形（すべて3着内率）'] + T('4角の相対位置', M['c4']) + T('最初の角の相対位置', M['c1']) + T('4角の位置（前＝0.2以内）×当日の上がり', dd(M['cell'])) + \
        T('最初の角→4角', dd(M['michi'])) + T('残り600mで先頭から', M['nk']) + T('枠', M['waku']) + T('馬体重の増減', M['dw'])
    if M.get('cyo'): o += T('調教・日付の入った追い切り', sorted(dd(M['cyo']['日付入り']))) + T('調教・矢印', dd(M['cyo']['矢印']))
    o += ['', '## 鞍ごと', '', '| R | 勝ち馬 | 人気 | 通過 | 4角 | 上がり | ペース | 三連単 |', '|---|---|---|---|---|---|---|---|']
    for r in M['win']:
        p = M['pace'][r['R']]
        o.append('| %d | %s%s | %s | %s | %s番手 | %s（%s位） | %s | %s |' % (r['R'], mb(r['ub']), r['name'], r['nin'], '-'.join(map(str, r['tsuka'] or [])), r['b4'], r['agari'], r['ar'], '%s %+.1f' % (p[3], p[2]) if p else '−', format(M['pay'].get(r['R'], 0), ',')))
    ys = sorted(M['pay'].values()); pc = [p[3] for p in M['pace'].values() if p]
    o += ['', '- 1番人気 %d勝・3着内%d（%d鞍）' % (M['fav']['勝'], M['fav']['3内'], M['fav']['鞍']),
          '- 三連単 中央値 %s円・1万円未満%d鞍・最高 %s円' % (format(int(st.median(ys)), ','), sum(y < 10000 for y in ys), format(ys[-1], ',')) if ys else '- 払戻なし',
          '- ペース H%d/M%d/S%d' % tuple(pc.count(x) for x in 'HMS'),
          '- 4角0.6以降から3着内: ' + (' '.join('%dR%s(%s人気%d着・上がり%d位)' % (r['R'], mb(r['ub']), r['nin'], r['chaku'], r['ar']) for r in M['late']) or 'なし')]
    return '\n'.join(o)


def baba_png(D, M, ymd, ven, bb, n):
    css = open(HERE + '/tenkai_zu.css').read() + open(HERE + '/kyou_baba.css').read()
    dt = datetime.strptime(ymd, '%Y%m%d'); r = lambda x: 100 * x[0] / x[1] if x[1] else 0
    def bar(lb, x):      # 棒の長さは率そのもの（いちばん高い所を100にしない）
        v = r(x); c = 'hot' if v >= 35 else 'mid' if v >= 15 else 'cold'
        return '<div class="row %s"><div class="lb">%s</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="pc">%.0f%%<i>%d/%d頭</i></div></div>' % (c, lb, v, v, x[0], x[1])
    c4 = [(h, k) for _, h, k in M['c4']]; mae = (c4[0][0] + c4[1][0], c4[0][1] + c4[1][1]); ush = (c4[3][0] + c4[4][0], c4[3][1] + c4[4][1])
    kt = '4コーナーで前にいた馬が来た' if r(c4[0]) >= 55 and r(ush) <= 8 else '後ろからも届いた' if r(ush) >= 15 else '前が優勢'
    ce, mi, wn = M['cell'], M['michi'], M['win']; nn = sum(w['b4'] == 1 for w in wn)
    ys = sorted(M['pay'].values()); hi = max(M['pay'], key=M['pay'].get) if ys else 0; pc = [p[3] for p in M['pace'].values() if p]
    b = ['<div class="head"><div class="kicker">%s — %s　%d鞍「%s」</div><h1>馬場感</h1><div class="lead">ひとことで言うと <span>「%s」</span></div></div>' % (dt.strftime('%Y.%m.%d ') + dt.strftime('%a').upper(), ven, n, '→'.join(bb), kt),
         '<div class="gsec"><div class="gh"><em>1</em>4コーナーの位置と、3着以内に来た割合</div><div class="box">' + ''.join(bar(l, x) for l, x in zip(('前2割', '前より', 'まん中', '後ろより', '後ろ2割'), c4)) +
         '<div class="gp">後ろ4割にいた<b>%d頭のうち、3着以内は%d頭</b>。勝ち馬は<b>%d頭中%d頭が4コーナー先頭</b>、うち最初の角でも先頭だったのは<b>%d頭</b>。</div></div></div>' % (ush[1], ush[0], len(wn), nn, sum(w['b4'] == 1 and w['c1'] == 0 for w in wn)),
         '<div class="gsec"><div class="gh"><em>2</em>位置と終い</div><div class="two"><div class="box"><div class="huge"><div class="num">%d/%d</div><div class="t">が3着以内（来た／いた）<br>4コーナーで前2割＋終いも速かった馬</div></div></div><div class="box"><div class="huge"><div class="num c">%d/%d</div><div class="t">が3着以内（来た／いた）<br>前2割にいなくて、終いも速くなかった馬</div></div></div></div><div class="gp">終いは<b>この日の結果の上がり3位以内</b>。発走前には分からない。</div></div>' % (*ce['前×上がり3位内'], *ce['前以外×4位以下']),
         '<div class="gsec"><div class="gh"><em>3</em>最初の角 → 4コーナーの動きと、3着以内に来た割合</div><div class="box">' + ''.join(bar(k, mi[k]) for k in mi) + '</div></div>',
         '<div class="gsec"><div class="gh"><em>4</em>この日の決着</div><ul class="ul"><li><b>1番人気は%d勝</b>、3着以内は%d鞍中%d鞍</li>' % (M['fav']['勝'], M['fav']['鞍'], M['fav']['3内']) +
         ('<li>三連単は<b>%d鞍中%d鞍が1万円未満</b>、<b>10万円以上は%d鞍</b>（いちばん高いのは%dRの%s円）</li>' % (len(ys), sum(y < 10000 for y in ys), sum(y >= 100000 for y in ys), hi, format(ys[-1], ',')) if ys else '') +
         '<li>ペースは<b>ハイ%d・ミドル%d・スロー%d</b></li></ul></div>' % tuple(pc.count(x) for x in 'HMS')]
    if M['zu']:
        z = M['zu']; an = [y for x in z for y in x['ana']]
        k = len(z); ok = sum(x['pace'] == (M['pace'][x['R']] or '???x')[3] for x in z); one = {x['pace'] for x in z}
        b.append('<div class="ng"><div class="gp"><b>外したこと</b><br>図の「逃げ馬」は<b>%d鞍中%d鞍で外れ</b>。穴の札は<b>%s</b>。ペースの帯は<b>%d鞍で外れ</b>%s。<br>直線の図の上位2頭は、<b>%d鞍中%d鞍でどちらかが3着以内</b>（うち2頭とも来たのは%d鞍）。%d鞍は2頭とも来なかった。%s</div></div>' % (
            k, k - sum(x['o1'] for x in z), '%d頭中%d頭が着外' % (len(an), sum(y[2] > 3 for y in an)) if an else '1頭も付けていない', k - ok,
            '（全鞍「%s」と書いていた）' % {'H': 'ハイ', 'M': 'ミドル', 'S': 'スロー'}.get(min(one), '') if len(one) == 1 else '', k, sum(x['hit'] > 0 for x in z), sum(x['hit'] == 2 for x in z), sum(x['hit'] == 0 for x in z), ('<br>図を描いていない%d鞍（新馬戦など）は入れていない。' % (n - k) if n > k else '') + ('<br>' + ato_bun(M) if ato_bun(M) else '')))
    b.append('<div class="note"><div class="gp">この日%d鞍だけの数字です。馬場は日で動きます。</div></div>' % n)
    open(D + '/baba.html', 'w').write('<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>馬場感</title><style>%s</style></head><body>%s</body></html>' % (css, ''.join(b)))
    save(D + '/baba_job.json', [{'html': D + '/baba.html', 'png': D + '/baba.png'}])
    q = subprocess.run(['node', HERE + '/kyou_shot.js', D + '/baba_job.json'], capture_output=True, text=True)
    if q.returncode: print('★ 馬場感の画像に失敗:', q.stderr[-200:])


# ───────── 道具を直したときの点検 ─────────
def onaji(a):
    """作業中の scripts/ana と HEAD で同じカードを描き、HTML がバイト単位で同じかを見る。"""
    cards = sorted(glob.glob(REPO + '/tests/cards/*.json'))
    if not cards: die('tests/cards/ が空です')
    tmp = tempfile.mkdtemp(); wt = tmp + '/wt'
    subprocess.run(['git', '-C', REPO, 'worktree', 'add', '--detach', '-q', wt, opt(a, '--rev', 'HEAD')], check=True)
    try:
        jobs = []
        for c in cards:
            ven = os.path.basename(c)[:-5].split('_')[0]
            jobs += [(c, ven, k, way) for k, way in list(WAYS.items()) + [('既定', []), ('c4', ['--c4'])]]

        def one(j):
            c, ven, k, way = j; got = []
            for root in (REPO, wt):
                o = '%s/%d_%s_%s.html' % (tmp, root == wt, ven, k)
                r = py('tenkai_zu.py', c, o, '--ven', ven, '--date', 'TEST', *way, cwd=root + '/scripts/ana')
                got.append(open(o, 'rb').read() if r.returncode == 0 else b'ERR' + r.stderr.encode()[-200:])
            return '%s %s' % (ven, k), got[0] == got[1], got
        res = list(ThreadPoolExecutor(os.cpu_count() or 2).map(one, jobs))
    finally:
        subprocess.run(['git', '-C', REPO, 'worktree', 'remove', '--force', wt])
    bad = [n for n, ok, _ in res if not ok]; er = [n for n, _, g in res if g[0][:3] == b'ERR']
    print('%d通り中 %d通りが同じ' % (len(res), len(res) - len(bad)))
    for n in bad: print('  違う:', n)
    for n in er: print('  描けない:', n)
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if bad or er else 0)


def cookie(a):
    """競馬ブックの cookie を標準入力から入れる。値は画面に出さない。効かなければ元に戻す。"""
    import cyokyo
    v = ' '.join(sys.stdin.read().split())
    v = re.sub(r'^(header\s*=\s*)?["\']?\s*(cookie\s*:)?\s*', '', v, flags=re.I).rstrip('"\'').strip()
    if '=' not in v or '"' in v: die('cookie の形をしていません（name=value; name=value …）')
    p = os.path.join(HERE, 'kb.conf'); old = open(p).read() if os.path.exists(p) else None
    def put(x):
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600); os.write(fd, x.encode()); os.close(fd)
    put('header = "Cookie: %s"\n' % v)
    n = len(cyokyo.get('2026181001011130').encode())      # 11/30 大井1R。生きていれば40KB以上（ルール140）
    if n < 30000:
        if old is not None: put(old)
        die('この cookie では読めません（%d バイト＝ログイン前のページ）。元に戻しました' % n)
    print('OK。調教が読めます（%d バイト）' % n)


def rule(a):
    t = open(REPO + '/notes/rules.md', encoding='utf-8').read()
    for n in a:
        m = re.search(r'^%s\. .*?(?=^\d+\. |^#|\Z)' % re.escape(n), t, re.M | re.S)
        print(m.group(0).rstrip() if m else 'ルール%s は見つかりません' % n, '\n')


if __name__ == '__main__':
    sys.path.insert(0, HERE); os.chdir(HERE)
    sys.modules['kyou'] = sys.modules['__main__']
    import kyou_uma as KU
    c = {'uma': lambda a: ryoho(KU.uma, 'uma', a), 'jou': lambda a: ryoho(KU.jou, 'jou', a),
         'migi': lambda a: ryoho(lambda x: KU.kousha(x, '右'), 'migi', a), 'hida': lambda a: ryoho(lambda x: KU.kousha(x, '左'), 'hida', a),
         'zu': lambda a: ryoho(zu, 'zu', a), 'maru': lambda a: ryoho(maru, 'maru', a), 'kekka': lambda a: ryoho(kekka, 'kekka', a), 'nerai': nerai, 'onaji': onaji, 'rule': rule, 'cookie': cookie}.get(sys.argv[1] if len(sys.argv) > 1 else '')
    c(sys.argv[2:]) if c else print(__doc__)
