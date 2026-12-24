"""開催ごとの「図の並び」と「実際の並び」のずれを測る（2026-12-11・ユーザーの依頼）。

  ユーザーの言葉 ──「開催ごとに『予想の並びと実際の並びのずれ』を測り、
  ずれが大きい条件（距離・頭数・脚質など）から直していく流れを入れて」。
  **見るのは渡した日だけ**（★★★ 過去開催に遡らない）。3年分の検証はこの道具の仕事ではない。

使い方

  python3 scripts/ana/zure_zu.py \
    --set "label=1207 date=2026-12-07 ven=船橋 card=out/20261207_funa/d5 R=1-5  when=pre  res=out/20261207_funa/res" \
    --set "label=1207 date=2026-12-07 ven=船橋 card=out/20261207_funa/d4 R=6-12 when=pre  res=out/20261207_funa/res" \
    --set "label=1210 date=2026-12-10 ven=船橋 card=out/20261210_funa/d1 R=1-5  when=post res=out/20261210_funa/res" \
    --out out/zure_funa_202612/zure        # → zure.json と zure.md

  --set は何本でも並べてよい（1本＝同じ図・同じ結果の鞍のまとまり）。中身は空白区切りの key=value。
    label  日の名前（表に出る。同じ label は同じ日として数える）
    date   開催日 YYYY-MM-DD（前走からの間隔に使う）
    ven    場（大井・船橋・川崎・浦和）
    card   tojitsu.py の出力ディレクトリ（<dir>/_card/card.json）か card.json そのもの
    R      鞍の範囲（1-5 / 7 など。既定 1-12）
    when   pre（発走前に作った図）／ post（レースのあとに作った図）。既定 pre
    res    結果。harvest 形式の *_res.json（ディレクトリなら中の *_res.json）。
           R・ub・c1（または first）・c4・chaku を持つ行のリスト（all.json）でもよい

  ★ 同じ scripts/ana/ の `zure.py` は**別の道具**（市場の人気との順位差。2026-11-02）。名前が近いので注意。

  --src calc （既定）図の位置を tenkai_zu.py の既定の経路で**計算し直す**
                     （`tojitsu.py --hyojun` と同じ口 ＝ `--pos-nama`。スタートの図＝`row_of` → `arrange`、
                     直線の図＝同じく `CHOKU=True`）。card.json の過去走・人気から出すので、
                     図を作ったあとに式が変わっていれば**いまの式の図**になる。
  --src html        図を作ったときの zu.html（<dir>/<R>R_1start/zu.html・<R>R_2choku/zu.html）の
                     馬の left から順位を読む（図を作った**当時の図**）。値（pos）は出ないので
                     順位のずれだけになる。
  --old a,b         calc のとき tenkai_zu.py の「戻す口」を足す（例 funa-old,kinsei-old）。
                     使える口 … funa-old kinsei-old other-old pz-old map-old jkmid-old nashi-old ippon-old no-ninmix no-shrink
                     no-kyori no-waku1 pos-median pos-mazeru
  --min-n 15        ランキングに載せる条件の最低頭数（既定15）
  --out PREFIX      PREFIX.json（馬ごとの行と集計）と PREFIX.md（表）を書く。無ければ画面だけ

測るもの（数え方）

  ・実際の位置 … 結果頁の通過順。**最初に記録された角**（船橋1200m＝2角・1000m＝3角・1500m以上＝1角）と
    **4角**。同じ括弧（併走）は同じ順位（1,1,3,…の数え方）。**完走した馬だけ**で順位を付け直し、
    相対 (順位−1)/(頭数−1) にする。取消・除外・競走中止の馬は数えない。
    ★ 角が6段ある鞍（川崎2000/2100m・大井2400m・船橋2200/2400m）は harvest の corner が
      札で上書きされていて**最初の角が取れない**。その鞍のスタートの図は数えない（直線は数える）。
  ・図の位置 … 2通り出す。
      順位（既定の「ずれ」）… 図の並び（前から）を完走した馬だけで付け直した順位の相対。
                              これまでの notes の「位置のずれ平均」と同じ数え方。
      値（`pos`）         … `--pos-nama` の図の横位置そのもの（0＝前。人気・距離・枠を混ぜたあと）。
  ・ずれ … |図−実際|。**符号つき**は 図−実際 で、**＋は図が後ろすぎ（実際はもっと前）**、
           −は図が前すぎ。
    ★ 符号つきだけは併走の括弧を**平均順位**（1.5,1.5,3）で数える。1,1,3 の数え方のままだと
      実際の順位が前に寄り、どの条件でも符号つきが＋に出るため。ずれ（絶対値）は notes と同じ 1,1,3。
    ★ 「でたらめなら」… 図の順位 f のまま、実際の位置が0〜1にでたらめに散ったときのずれの期待値
      (f²+(1−f)²)/2。真ん中の馬は小さく（0.25）、端の馬は大きい（0.5）。**「比」＝ずれ÷でたらめなら**
      が1に近いほど、その条件では図が当てずっぽうに近い。
    ★ 符号つきを図の位置（脚質A）で分けると、**順位**のほうは平均への回帰で必ず
      「前に置いた馬は前すぎ・後ろに置いた馬は後ろすぎ」に見える（順位は0〜1に均等に散らすので）。
      図の位置で分けた向きを読むときは**値（pos）の符号つき**を見る。
  ・先頭的中 … 図の1番目（完走した馬の中で）が実際の先頭。「同位含む」は先頭が併走で
    複数いればどれでも当たり、「含まない」は先頭が1頭だけでそれが図の1番目のとき。
  ・前2頭に先頭 … 図の前2頭（完走した馬の中で）に実際の先頭が入る。
    直線の図は「4角先頭候補」の札（図の前2頭・過去走なしを除く・ルール91）も別に数える。
  ・3着内の帯 … 図の並びを**完走した馬だけ**で前から3等分（`--obi` と同じ i<n/3 → 前）。
    取消・除外の馬も描いた図の帯（`--obi`）とは、その鞍だけ境目が1頭ずれることがある
    （12/8 3R⑤ … 描いた12頭なら後ろ、完走11頭なら中）。notes の数字は完走馬で数えている。

条件（馬ごと）
  距離（1000/1200/1500/1600/1700/1800/2000+）・頭数（完走 〜10/11-12/13+）・
  脚質A（スタートの図の値 ≤0.15 逃げ／〜0.4 先行／〜0.7 中団／0.7超 後方）・
  脚質B（過去走の最初の角の直近重みづけ `pos_c1` で同じ区切り）・過去走本数（0/1-2/3-4/5）・
  人気帯（**確定人気**。1/2-3/4-6/7+）・前走の場（同じ場／南関の他場／転入初戦＝南関の走なし）・
  距離の増減（短縮／同／延長）・前走からの間隔（〜14日／15-28／29-56／57-120／121日〜）・
  前走着順（1／2-3／4-5／6-9／10〜）・事前の図か事後の図か・枠（1-2／3-6／7-8）・馬場・
  前走の場名・距離帯の替わり（前走と今日が1300mの両側か）・同じ地点の過去走の本数（スタートの図が使う走。0本＝4角で代用・ルール50）。
  過去走なしの馬は脚質B・本数・前走の条件では「過去走なし」に入る。

★ この道具は**図を1つも変えない**（tenkai_zu.py を読んで呼ぶだけ）。
"""
import sys, os, re, json, glob, datetime as dt, statistics as st
from collections import defaultdict, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

NANKAN = {'大井', '川崎', '船橋', '浦和'}
SIX = {('川崎', 2000), ('川崎', 2100), ('大井', 2400), ('大井', 2600), ('船橋', 2200), ('船橋', 2400)}
OLD_FLAGS = {
    'funa-old': ('VEN_OLD', True), 'kinsei-old': ('KINSEI_OLD', True),
    'other-old': ('OTHER_OLD', True), 'pz-old': ('PZ_OLD', True),
    'map-old': ('MAP_OLD', True), 'jkmid-old': ('JKMID_OLD', True),
    'nashi-old': ('NASHI_OLD', True), 'ippon-old': ('IPPON_OLD', True),
    'no-ninmix': ('NINMIX', False), 'no-shrink': ('SHRINK', False),
    'no-kyori': ('KYORI', False), 'no-waku1': ('WAKU1', False),
    'pos-median': ('POS_MEDIAN', True), 'pos-mazeru': ('POS_MAZERU', True),
}


# ───────────────────────── 入力

def parse_set(s):
    d = dict(x.split('=', 1) for x in s.split())
    lo, _, hi = d.get('R', '1-12').partition('-')
    d['lo'], d['hi'] = int(lo), int(hi or lo)
    d.setdefault('when', 'pre')
    d.setdefault('ven', '船橋')
    return d


def card_path(p):
    if os.path.isfile(p):
        return p
    for c in (os.path.join(p, '_card', 'card.json'), os.path.join(p, 'card.json')):
        if os.path.exists(c):
            return c
    raise SystemExit('card.json が見つかりません: %s' % p)


def load_res(p):
    """鞍 → {'dist', 'baba', 'rows': {ub: {...}}, 'first': [[ub..]..] or None, 'c4': [[..]..]}"""
    if os.path.isdir(p):
        fs = sorted(glob.glob(os.path.join(p, '*_res.json')))
        if not fs:
            raise SystemExit('結果（*_res.json）が見つかりません: %s' % p)
        p = fs[0]
    J = json.load(open(p))
    out = {}
    if isinstance(J, dict) and all(isinstance(v, dict) and 'rows' in v for v in J.values()):
        for R, v in J.items():
            cn = v.get('corner') or {}
            keys = list(cn)
            first = cn[keys[0]] if keys else None
            if keys and (v.get('_ven'), v.get('dist')) in SIX:
                first = None
            out[int(R)] = dict(dist=v.get('dist'), baba=v.get('baba'),
                               rows={r['ub']: r for r in v['rows']},
                               first=first, c4=cn.get('4') or (cn[keys[-1]] if keys else None),
                               firstkey=(keys[0] if keys else None))
        return out
    rows = J.get('ALL') if isinstance(J, dict) else J
    by = defaultdict(list)
    for r in rows:
        by[int(r['R'])].append(r)
    for R, rs in by.items():
        def grp(k):
            vals = sorted({r[k] for r in rs if r.get(k) is not None})
            return [[r['ub'] for r in rs if r.get(k) == x] for x in vals] or None
        out[R] = dict(dist=None, baba=None,
                      rows={r['ub']: dict(r, nk=r.get('nk') or r.get('nin')) for r in rs},
                      first=grp('c1' if any('c1' in r for r in rs) else 'first'),
                      c4=grp('c4'), firstkey=None)
    return out


def midranks(groups, ubs):
    """併走の括弧を**平均順位**にする（1,1,3 ではなく 1.5,1.5,3）。符号つきのずれだけに使う ──
    1,1,3 の数え方だと実際の順位が系統的に小さく（前に）出て、符号つきが＋に寄るため。"""
    if not groups:
        return {}
    rk, k = {}, 0
    for g in groups:
        g2 = [u for u in g if u in ubs]
        for u in g2:
            rk[u] = k + (len(g2) + 1) / 2
        k += len(g2)
    return rk


def ranks(groups, ubs):
    """併走の括弧を同じ順位にして、ubs（完走した馬）だけで順位を付け直す。"""
    if not groups:
        return {}
    rk, k = {}, 0
    for g in groups:
        g2 = [u for u in g if u in ubs]
        for u in g2:
            rk[u] = k + 1
        k += len(g2)
    return rk


# ───────────────────────── 図の位置

def fig_calc(TZ, card, R, ven, choku):
    v = card[R]
    TZ.CHOKU = choku
    rows = [TZ.row_of(h, v['dist'], {}, ven) for h in v['horses']]
    rows = TZ.arrange(rows, [], False)
    return rows


def fig_html(path, ubs_all):
    t = open(path).read()
    kd = re.search(r'class="kd">([^<]*)<', t)          # 「直線　→ 右が前…」の1行（--no-pct）
    if kd:
        front_left = '←' in kd.group(1)
    else:                                                # 無ければ見出しの向きの文
        front_left = bool(re.search(r'[^─]← 左が前（', t))
    xs = []
    ms = list(re.finditer(r'<div class="horse[^"]*" style="left:(-?\d+)px;top:(-?\d+)px">', t))
    for i, m in enumerate(ms):
        blk = t[m.end():(ms[i + 1].start() if i + 1 < len(ms) else len(t))]
        n = re.search(r'class="n"[^>]*>(\d+)<', blk)
        if n:
            xs.append((int(m.group(1)), int(n.group(1)), '過去走なし' in blk, '4角先頭候補' in blk))
    xs.sort(key=lambda z: z[0], reverse=not front_left)
    return [dict(ub=u, pos=None, nopos=np_, s4=s4) for _, u, np_, s4 in xs]


# ───────────────────────── 条件

def bin_dist(d):
    if d is None:
        return None
    if d >= 2000:
        return '2000+'
    return str(d)


def bin_n(n):
    return '〜10頭' if n <= 10 else ('11-12頭' if n <= 12 else '13頭+')


def bin_kyaku(p):
    if p is None:
        return '過去走なし'
    return '逃げ型(≤0.15)' if p <= 0.15 else ('先行(〜0.4)' if p <= 0.4 else ('中団(〜0.7)' if p <= 0.7 else '後方(0.7超)'))


def bin_runs(k):
    return '0本' if k == 0 else ('1-2本' if k <= 2 else ('3-4本' if k <= 4 else '5本'))


def bin_nin(n):
    if not n:
        return '人気なし'
    return '1人気' if n == 1 else ('2-3人気' if n <= 3 else ('4-6人気' if n <= 6 else '7人気〜'))


def pdate(s):
    try:
        y, m, d = s.split('.')
        return dt.date(2000 + int(y), int(m), int(d))
    except Exception:
        return None


TZN = None          # tenkai_zu（ncor を借りる）。main() で入れる


CONDS = OrderedDict([
    ('距離', 'dist'), ('頭数', 'nb'), ('脚質A（スタートの図の値）', 'kyA'),
    ('脚質B（過去走の最初の角）', 'kyB'), ('過去走本数', 'runsb'), ('人気帯（確定）', 'ninb'),
    ('前走の場', 'zenba'), ('距離の増減', 'ddb'), ('前走からの間隔', 'intb'),
    ('前走着順', 'zench'), ('事前/事後', 'when'), ('枠', 'wakub'), ('馬場', 'baba'),
    ('前走の場名', 'zenmei'), ('距離帯の替わり（1300m境）', 'dband'), ('同じ地点の過去走（スタートの図）', 'samept'),
])


def conds(h, v, r1, ven, date, when, nfin, baba, kyA, nin=None):
    P = h.get('past') or []
    c = dict(dist=bin_dist(v['dist']), nb=bin_n(nfin), kyA=kyA, ninb=bin_nin(nin),
             kyB=bin_kyaku(r1.get('pos_c1')) if r1 else '過去走なし',
             runsb=bin_runs(len(P)), when=('事前の図' if when == 'pre' else '事後の図'),
             baba=baba or '?')
    w = h.get('waku')
    c['wakub'] = None if not w else ('1-2枠' if w <= 2 else ('3-6枠' if w <= 6 else '7-8枠'))
    # 今日と同じ地点（記録される角の数が同じ）の過去走の本数。0本ならスタートの図は4角で代用（ルール50）
    if TZN is not None and P:
        nt = TZN.ncor(ven, v['dist'])
        k = sum(1 for p in P if TZN.ncor(p.get('venue'), p.get('dist'), p.get('tsuka')) == nt
                and p.get('c1')) if nt else None
        c['samept'] = ('?' if k is None else '0本（4角で代用）' if k == 0 else
                       '1-2本' if k <= 2 else '3本以上')
    else:
        c['samept'] = '過去走なし'
    c['zenmei'] = (P[0].get('venue') or '?') if P else '過去走なし'
    try:
        a_, b_ = int(P[0]['dist']) <= 1300, int(v['dist']) <= 1300
        c['dband'] = ('同じ帯' if a_ == b_ else '短→中（延長）' if a_ else '中→短（短縮）')
    except Exception:
        c['dband'] = '過去走なし' if not P else '?'
    if not P:
        for k in ('zenba', 'ddb', 'intb', 'zench'):
            c[k] = '過去走なし'
        return c
    p0 = P[0]
    if not any(p.get('venue') in NANKAN for p in P):
        c['zenba'] = '転入初戦（南関の走なし）'
    elif p0.get('venue') == ven:
        c['zenba'] = '前走 同じ場'
    elif p0.get('venue') in NANKAN:
        c['zenba'] = '前走 南関の他場'
    else:
        c['zenba'] = '前走 南関外（南関の走あり）'
    try:
        dd = int(v['dist']) - int(p0['dist'])
        c['ddb'] = '短縮' if dd < 0 else ('同距離' if dd == 0 else '延長')
    except Exception:
        c['ddb'] = '?'
    d0 = pdate(p0.get('date', ''))
    if d0 and date:
        iv = (date - d0).days
        c['intb'] = ('〜14日' if iv <= 14 else '15-28日' if iv <= 28 else '29-56日' if iv <= 56
                     else '57-120日' if iv <= 120 else '121日〜')
    else:
        c['intb'] = '?'
    ch = p0.get('chaku')
    c['zench'] = ('?' if not isinstance(ch, int) else '1着' if ch == 1 else '2-3着' if ch <= 3
                  else '4-5着' if ch <= 5 else '6-9着' if ch <= 9 else '10着〜')
    return c


# ───────────────────────── 本体

def main():
    a = sys.argv[1:]
    if not a or '-h' in a or '--help' in a:
        print(__doc__)
        return
    sets = [parse_set(a[i + 1]) for i, x in enumerate(a) if x == '--set']
    src = a[a.index('--src') + 1] if '--src' in a else 'calc'
    minn = int(a[a.index('--min-n') + 1]) if '--min-n' in a else 15
    outp = a[a.index('--out') + 1] if '--out' in a else None
    olds = [x for x in (a[a.index('--old') + 1].split(',') if '--old' in a else []) if x]

    import tenkai_zu as TZ
    global TZN
    TZN = TZ
    # tojitsu.py --hyojun の既定（main() が `--x not in a` で立てる値）をそのまま置く
    for k, val in dict(POS_NAMA=True, NINMIX=True, SHRINK=True, KYORI=True, WAKU1=True,
                       VEN_OLD=False, KINSEI_OLD=False, OTHER_OLD=False, PZ_OLD=False,
                       MAP_OLD=False, JKMID_OLD=False, NASHI_OLD=False, IPPON_OLD=False,
                       POS_MEDIAN=False, POS_MAZERU=False, OLD_C4=False, OLD_NOMB=False,
                       SWAPDU=False, NOPAST_CENTER=False).items():
        setattr(TZ, k, val)
    for o in olds:
        if o not in OLD_FLAGS:
            raise SystemExit('--old に知らない口: %s（使えるのは %s）' % (o, ' '.join(OLD_FLAGS)))
        setattr(TZ, *OLD_FLAGS[o])

    H = []          # 馬ごとの行
    RACES = []      # 鞍ごとの行
    for s in sets:
        date = dt.date.fromisoformat(s['date']) if s.get('date') else None
        ven = s['ven']
        if ven == '大井':
            TZ.WK.update(TZ.WK_OOI)
        cpath = card_path(s['card'])
        card = {int(v['R']): v for v in json.load(open(cpath)).values()}
        res = load_res(s['res'])
        for R in sorted(card):
            if not (s['lo'] <= R <= s['hi']) or R not in res:
                continue
            v, rv = card[R], res[R]
            fin = {u for u, r in rv['rows'].items()
                   if isinstance(r.get('chaku'), int) and r['chaku'] > 0}
            hb = {h['ub']: h for h in v['horses']}
            fin &= set(hb)
            if len(fin) < 2:
                continue
            six = (ven, v['dist']) in SIX
            act1 = {} if six else ranks(rv['first'], fin)
            act4 = ranks(rv['c4'], fin)
            mid1 = {} if six else midranks(rv['first'], fin)
            mid4 = midranks(rv['c4'], fin)
            nfin = len(fin)
            figs = {}
            for tag, choku in (('s', False), ('c', True)):
                if src == 'html':
                    d = os.path.dirname(os.path.dirname(cpath)) if cpath.endswith('_card/card.json') else os.path.dirname(cpath)
                    fp = os.path.join(d, '%dR_%s' % (R, '2choku' if choku else '1start'), 'zu.html')
                    rows = fig_html(fp, set(hb))
                else:
                    rows = fig_calc(TZ, card, R, ven, choku)
                figs[tag] = rows
            # pos_c1（脚質B）は calc の行から（html のときも計算する）
            rs_s = fig_calc(TZ, card, R, ven, False) if src == 'html' else figs['s']
            r1 = {r['ub']: r for r in rs_s}
            rk = {}
            for tag, rows in figs.items():
                allord = [r['ub'] for r in rows]
                ford = [u for u in allord if u in fin]
                nf = len(ford)
                band = {u: ('前' if i < nf / 3 else '中' if i < 2 * nf / 3 else '後')
                        for i, u in enumerate(ford)}
                rk[tag] = dict(order=ford, rank={u: i + 1 for i, u in enumerate(ford)},
                               val={r['ub']: r.get('pos') for r in rows}, band=band,
                               nopos={r['ub']: bool(r.get('nopos')) for r in rows},
                               s4=([r['ub'] for r in rows if r.get('s4')] if src == 'html' else
                                   [r['ub'] for r in rows if not r.get('nopos')][:2]))
            # 鞍の行
            rec = dict(label=s['label'], R=R, dist=v['dist'], n=nfin, when=s['when'],
                       baba=rv.get('baba'), six=six)
            for tag, act in (('s', act1), ('c', act4)):
                if not act:
                    rec[tag] = None
                    continue
                lead = {u for u, x in act.items() if x == 1}
                o = rk[tag]['order']
                rec[tag] = dict(top=o[0], lead=sorted(lead),
                                hit=o[0] in lead, hit_strict=(len(lead) == 1 and o[0] in lead),
                                top2=bool(lead & set(o[:2])),
                                s4=bool(lead & set(rk[tag]['s4'])) if tag == 'c' else None)
            RACES.append(rec)
            # 馬の行
            for u in sorted(fin):
                h = hb[u]
                rr = rv['rows'][u]
                vs = rk['s']['val'].get(u)
                c = conds(h, v, r1.get(u), ven, date, s['when'], nfin, rv.get('baba'), bin_kyaku(vs) if vs is not None else ('過去走なし' if r1.get(u, {}).get('nopos') else '?'),
                          rr.get('nk') or rr.get('nin'))
                if src == 'html' and vs is None:
                    vs0 = r1.get(u, {}).get('pos')
                    c['kyA'] = bin_kyaku(vs0) if vs0 is not None else '?'
                row = dict(label=s['label'], R=R, ub=u, name=h['name'], chaku=rr.get('chaku'),
                           nin=rr.get('nk'), card_nin=h.get('nin'), dist=v['dist'], n=nfin,
                           nopast=not (h.get('past')), cond=c)
                for tag, act, mid in (('s', act1, mid1), ('c', act4, mid4)):
                    x = act.get(u)
                    fr = rk[tag]['rank'][u]
                    row[tag] = None if x is None else dict(
                        fig_rank=fr, fig_rel=(fr - 1) / (nfin - 1), act_rank=x,
                        act_rel=(x - 1) / (nfin - 1), fig_val=rk[tag]['val'].get(u),
                        band=rk[tag]['band'][u])
                    if row[tag]:
                        z = row[tag]
                        z['err'] = abs(z['fig_rel'] - z['act_rel'])
                        z['act_mid'] = (mid[u] - 1) / (nfin - 1)
                        z['sgn'] = z['fig_rel'] - z['act_mid']
                        # でたらめに置いたときの期待値 E|f−U|（U は0〜1の一様）
                        z['rnd'] = (z['fig_rel'] ** 2 + (1 - z['fig_rel']) ** 2) / 2
                        if z['fig_val'] is not None:
                            z['err_v'] = abs(z['fig_val'] - z['act_rel'])
                            z['sgn_v'] = z['fig_val'] - z['act_mid']
                H.append(row)

    rep = summarize(H, RACES, minn)
    md = to_md(rep, H, RACES, minn, src, olds)
    print(md)
    if outp:
        os.makedirs(os.path.dirname(outp) or '.', exist_ok=True)
        json.dump(dict(summary=rep, races=RACES, horses=H), open(outp + '.json', 'w'),
                  ensure_ascii=False, indent=1)
        open(outp + '.md', 'w').write(md)


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def summarize(H, RACES, minn):
    rep = {}
    for tag in ('s', 'c'):
        hs = [h for h in H if h[tag]]
        rs = [r for r in RACES if r[tag]]
        D = dict(nh=len(hs), nr=len(rs),
                 err=mean([h[tag]['err'] for h in hs]),
                 rnd=mean([h[tag]['rnd'] for h in hs]),
                 sgn=mean([h[tag]['sgn'] for h in hs]),
                 err_v=mean([h[tag]['err_v'] for h in hs if 'err_v' in h[tag]]),
                 hit=sum(r[tag]['hit'] for r in rs), hit_strict=sum(r[tag]['hit_strict'] for r in rs),
                 top2=sum(r[tag]['top2'] for r in rs),
                 s4=(sum(1 for r in rs if r[tag]['s4']) if tag == 'c' else None))
        band = defaultdict(int)
        for h in hs:
            if isinstance(h['chaku'], int) and h['chaku'] <= 3:
                band[h[tag]['band']] += 1
        D['band3'] = dict(band)
        # 日ごと
        D['days'] = {}
        for lab in sorted({h['label'] for h in hs}):
            h2 = [h for h in hs if h['label'] == lab]
            r2 = [r for r in rs if r['label'] == lab]
            b2 = defaultdict(int)
            for h in h2:
                if isinstance(h['chaku'], int) and h['chaku'] <= 3:
                    b2[h[tag]['band']] += 1
            D['days'][lab] = dict(nh=len(h2), nr=len(r2), err=mean([h[tag]['err'] for h in h2]),
                                  err_v=mean([h[tag]['err_v'] for h in h2 if 'err_v' in h[tag]]),
                                  hit=sum(r[tag]['hit'] for r in r2),
                                  hit_strict=sum(r[tag]['hit_strict'] for r in r2),
                                  top2=sum(r[tag]['top2'] for r in r2),
                                  s4=(sum(1 for r in r2 if r[tag]['s4']) if tag == 'c' else None),
                                  band3=dict(b2))
        # 条件別
        C = {}
        for cname, key in CONDS.items():
            g = defaultdict(list)
            for h in hs:
                g[h['cond'].get(key)].append(h)
            C[cname] = {str(k): dict(n=len(v), err=mean([h[tag]['err'] for h in v]),
                                     se=(st.stdev([h[tag]['err'] for h in v]) / len(v) ** .5
                                         if len(v) > 1 else None),
                                     rnd=mean([h[tag]['rnd'] for h in v]),
                                     sgn=mean([h[tag]['sgn'] for h in v]),
                                     err_v=mean([h[tag]['err_v'] for h in v if 'err_v' in h[tag]]),
                                     sgn_v=mean([h[tag]['sgn_v'] for h in v if 'sgn_v' in h[tag]]),
                                     back=sum(1 for h in v if h[tag]['sgn'] >= 0.25),
                                     front=sum(1 for h in v if h[tag]['sgn'] <= -0.25))
                        for k, v in g.items()}
        D['cond'] = C
        D['rank'] = sorted(((cn, k, x['n'], x['err'], x['sgn']) for cn, d in C.items()
                            for k, x in d.items() if x['n'] >= minn and k not in ('過去走なし', '?', 'None')),
                           key=lambda z: -z[3])
        rep[tag] = D
    return rep


def f3(x):
    return '-' if x is None else '%.3f' % x


def fs(x):
    return '-' if x is None else '%+.3f' % x


def to_md(rep, H, RACES, minn, src, olds):
    L = []
    nm = {'s': 'スタートの図（最初の角）', 'c': '直線の図（4角）'}
    L.append('# 図の並びと実際の並びのずれ（zure_zu.py）\n')
    L.append('- 図の位置: %s%s' % ('tenkai_zu.py の既定の経路で計算し直した（`--hyojun` と同じ口）' if src == 'calc'
                                  else '図を作ったときの zu.html の left から読んだ順位',
                                  ('／戻す口 ' + ','.join(olds)) if olds else ''))
    L.append('- ずれ＝|図の相対順位−実際の相対順位|（完走馬だけで順位を付け直す）。符号つき＝図−実際（**＋は図が後ろすぎ**）')
    L.append('- 「値」は `--pos-nama` の横位置そのもの（pos）と実際の相対の差\n')
    for tag in ('s', 'c'):
        D = rep[tag]
        L.append('## %s\n' % nm[tag])
        L.append('| 日 | 鞍 | 頭 | ずれ（順位） | ずれ（値） | 先頭 同位含む | 先頭 含まない | 前2頭に先頭 | %s3着内の帯 前/中/後 |'
                 % ('4角先頭候補 | ' if tag == 'c' else ''))
        L.append('|---|---|---|---|---|---|---|---|%s---|' % ('---|' if tag == 'c' else ''))
        rows = list(D['days'].items()) + [('計', D)]
        for lab, d in rows:
            b = d['band3']
            L.append('| %s | %d | %d | %s | %s | %d/%d | %d/%d | %d/%d | %s%d/%d/%d |' % (
                lab, d['nr'], d['nh'], f3(d['err']), f3(d['err_v']), d['hit'], d['nr'],
                d['hit_strict'], d['nr'], d['top2'], d['nr'],
                ('%d/%d | ' % (d['s4'], d['nr'])) if tag == 'c' else '',
                b.get('前', 0), b.get('中', 0), b.get('後', 0)))
        L.append('\n全体の符号つき平均 %s（＋＝図が後ろすぎ）／でたらめに並べたときのずれの期待値 %s\n'
                 % (fs(D['sgn']), f3(D['rnd'])))
        L.append('### ずれが大きい条件（頭数%d以上。「過去走なし」は過去走本数の「0本」だけに出す）\n' % minn)
        L.append('| 順 | 条件 | 区分 | 頭 | ずれ | ±（標準誤差） | でたらめなら | 比 | 符号つき | 図が後ろすぎ(≥+0.25) | 図が前すぎ(≤−0.25) |')
        L.append('|---|---|---|---|---|---|---|---|---|---|---|')
        for i, (cn, k, n, e, sg) in enumerate(D['rank'][:15], 1):
            x = D['cond'][cn][k]
            L.append('| %d | %s | %s | %d | %s | %s | %s | %.2f | %s | %d | %d |' % (
                i, cn, k, n, f3(e), f3(x['se']), f3(x['rnd']), e / x['rnd'], fs(sg), x['back'], x['front']))
        L.append('\n### 条件別（すべて）\n')
        for cn, d in D['cond'].items():
            L.append('**%s**\n' % cn)
            L.append('| 区分 | 頭 | ずれ | でたらめなら | 符号つき | ずれ（値） | 符号つき（値） |')
            L.append('|---|---|---|---|---|---|---|')
            for k, x in sorted(d.items(), key=lambda z: str(z[0])):
                L.append('| %s | %d | %s | %s | %s | %s | %s |' % (k, x['n'], f3(x['err']), f3(x['rnd']),
                                                                fs(x['sgn']), f3(x['err_v']), fs(x['sgn_v'])))
            L.append('')
    return '\n'.join(L)


if __name__ == '__main__':
    main()
