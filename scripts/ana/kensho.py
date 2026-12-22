"""1日ぶんの結果を取り、図と突き合わせた数字を出す（毎日の検証の「数える部分」）。

  python3 scripts/ana/kensho.py 2026-12-22 --zu out/20261222_ura/d2 [--zu DIR2:6-12 ...]
                                [--ven 浦和] [--cyokyo JSON] [--zu-post] [--tochu]

  日付の kyo は、日本時間の朝9時までは**前の日**（夜中の「今日の結果検証して」）。2場ある日は --ven が要る。
  --zu DIR[:R-R]  **発走前に作った図**のフォルダ（送ったもの）。鞍で分かれていれば何本でも（6- は6R以降）。
                  書かなければ out/<日>_<場>/okutta.txt（送ったときに見張りが書く）。送っていない鞍は、発走前に作ったいちばん新しい j<時刻>
  --torinaoshi    結果を取り直す（★ が出たとき。その日のうちに取った結果は、付けなくても最後の検証で取り直す）
  --zu-post       レースのあとに作った図のとき付ける（数字に「事後」と書く）
  --out DIR       出力先を変える（既定 out/<日>_<場>）
  --tochu         途中経過。まだ終わっていない鞍があってもよい

出るもの  out/<日>_<場>/an/  matome.md（まとめの数字）  races.md（鞍ごと）  all.json（馬ごと）
          out/<日>_<場>/res/ 結果（harvest 形式）と結果頁。**scripts/ana/harvest/ には書かない**

数え方は zure_zu.py と notes/live/20261222_ura.md と同じ（完走馬だけ・併走は同じ順位）。
見るのは渡した1日だけ（★★★ 過去開催に遡らない）。**なぜそうなったかの説明は書かない** ── それは人（Claude）の仕事。
結果の人気が 1〜n にそろわない・勝ち馬の人気が払戻と合わないときは ★ を出す（ルール34・78・128）。
"""
import sys, os, re, json, glob, html, subprocess, tempfile, datetime as dt, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import harvest as H, tenkai as T, junbi as J, okuru_mae as OM, zure_zu as ZZ

C = lambda n: '⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱'[n]
CS = lambda xs: ''.join(C(x) for x in xs) or 'なし'
RT = lambda k, n: '%.1f%%(%d中%d)' % (100 * k / n, n, k) if n else '-(0頭)'
top3 = lambda g: sum(r['ch'] <= 3 for r in g)


def fetch(d, ven, B, again, soft):
    """結果を取る。頁も残す（払戻を読むため）"""
    rd = os.path.join(B, 'res'); os.makedirs(rd + '/pages', exist_ok=True)
    label = J.SHORT[ven] + d.strftime('%Y%m%d')
    base = J.bases(d)[0].get(ven) or sys.exit('★ %s に %s の開催が見つかりません' % (d, ven))
    H.DATA = rd
    f = '%s/%s_res.json' % (rd, label)
    # 途中で取った結果は人気が「-」のことがある（ルール128）。日付が変わる前に取ったものは、最後の検証で取り直す
    if os.path.exists(f) and (again or not soft and dt.datetime.fromtimestamp(os.path.getmtime(f), J.JST).date() <= d):
        os.replace(f, f + '.old')
    rk0 = H.rk

    def rk(url):
        t = rk0(url)
        m = re.search(r'(\d{2})$', url)
        if m and 'performance' in url:
            open('%s/pages/%s.html' % (rd, m.group(1)), 'w').write(t)
        return t
    H.rk = rk
    H.do_res(base, label)
    if not os.path.exists('%s/%s_res.json' % (rd, label)) or not H.load(label, 'res'):
        sys.exit('★ %s %s はまだ1鞍も結果が出ていません' % (d, ven))
    return json.load(open('%s/%s_res.json' % (rd, label))), '%s/%s_res.json' % (rd, label)


def J_dir(d, ven):
    return os.path.join(ROOT, 'out', '%s_%s' % (d.strftime('%Y%m%d'), J.SHORT[ven]))


def mae(d, ven, R):
    c = []
    for x in glob.glob(J_dir(d, ven) + '/j[0-9]*'):
        h, k = '%s/%dR_1start/zu.html' % (x, R), x + '/_card/card.json'
        if not (os.path.exists(h) and os.path.exists(k)) or 'class="pbar' not in open(h, encoding='utf8').read().split('</style>', 1)[-1]:
            continue
        v = json.load(open(k)).get(str(R)) or {}
        m = re.match(r'(\d+):(\d+)', v.get('start') or '')
        t = dt.datetime.fromtimestamp(os.path.getmtime(h), J.JST)
        if m and t < dt.datetime(d.year, d.month, d.day, int(m.group(1)), int(m.group(2)), tzinfo=J.JST):
            c.append((t, x))
    return max(c)[1] if c else None


def pay(rd, R):
    p = '%s/pages/%02d.html' % (rd, R)
    if not os.path.exists(p):
        return {}
    t = H.flat(open(p).read()); s = t[t.find('払戻金', t.find('全着順')):][:1300]
    f = lambda k: re.search(r'(?<![馬連])' + k + r'\s+([\d\-]+)\s+([\d,]+)\s*円\s+(\d+)番人気', s)
    return {k: f(k).groups() for k in ('単勝', '馬単', '三連単') if f(k)}


def zu_text(p):
    t = re.sub(r'<style.*?</style>', '', open(p, encoding='utf8').read(), flags=re.S)
    s4 = [int(re.search(r'class="n"[^>]*>(\d+)<', b).group(1)) for b in t.split('<div class="horse')[1:] if 'class="sente4"' in b]
    return html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', re.sub(r'<img[^>]*>', '', t)))), s4


def f3(lap):
    l = lap[1:] if lap[0] < 10 else lap
    return round(sum(l[:3]), 1)


def hms(x, lo, hi):
    return 'H' if x < lo else 'S' if x > hi else 'M'


def k0(c):
    runs = c.get('runs')
    return c.get('nrun', 0) == 0 if runs is None else not any(re.match(r'\d', r.get('date') or '') for r in runs)


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith('-'):
        print(__doc__); return
    now = dt.datetime.now(J.JST)
    d = J.day(a[0]) - dt.timedelta(days=1 if a[0] in ('kyo', '今日') and now.hour < 9 else 0); vals = lambda k: [a[i + 1] for i, x in enumerate(a) if x == k]
    zu = {}
    for z in vals('--zu'):
        p, _, r = z.partition(':')
        for R in OM.kura(r):
            zu[R] = os.path.abspath(p)
    ven = (vals('--ven') or [None])[0]
    if not ven:
        vs = list(J.bases(d)[0]); ven = vs[0] if len(vs) == 1 else sys.exit('★ --ven で場を選ぶ（%s）' % '・'.join(vs))
    B = os.path.join(ROOT, 'out', '%s_%s' % (d.strftime('%Y%m%d'), J.SHORT[ven]))
    B = os.path.abspath(vals('--out')[0]) if vals('--out') else B; os.makedirs(B + '/an', exist_ok=True)
    if not zu:
        ok = os.path.join(ROOT, 'out', os.path.basename(J_dir(d, ven)), 'okutta.txt')
        if os.path.exists(ok):
            for l in open(ok):
                _, q, R = l.rstrip('\n').split('\t'); zu[int(R)] = q
        for R in range(1, 13):               # 送っていない鞍は、発走前に作った中でいちばん新しい普通の版
            if R not in zu:
                q = mae(d, ven, R)
                if q:
                    zu[R] = q
    res, rp = fetch(d, ven, B, '--torinaoshi' in a, '--tochu' in a)
    warn, info = [], []
    if zu:
        info.append('使った図 ' + ' ／ '.join('%s（%s）' % (os.path.relpath(q, ROOT), ' '.join('%dR' % R for R in sorted(zu) if zu[R] == q)) for q in dict.fromkeys(zu.values())))
    want = sorted(zu) or list(range(1, 13))
    miss = [R for R in want if str(R) not in res or not res[str(R)].get('rows')]
    if miss:
        (info if '--tochu' in a else warn).append('結果がまだ無い鞍 ' + ' '.join('%dR' % R for R in miss))
    for R, v in res.items():
        nk = sorted(x['nk'] or 0 for x in v['rows']); w = [x for x in v['rows'] if x['chaku'] == 1]
        p = pay(B + '/res', int(R)).get('単勝')
        if len(set(nk)) == len(nk) and nk[0] >= 1 and nk[-1] == len(nk) + 1:
            info.append('%sR %s番人気が完走していない（中止など）' % (R, (set(range(1, nk[-1])) - set(nk)).pop()))
        elif nk != list(range(1, len(nk) + 1)):
            warn.append('%sR 人気が1〜%dにそろわない %s（同率なら問題なし。頁で確かめる）' % (R, len(nk), nk))
        if p and w and str(w[0]['nk']) != p[2]:
            warn.append('%sR 勝ち馬の人気 %s が払戻の %s と合わない' % (R, w[0]['nk'], p[2]))
        if any(x['agari'] is None for x in v['rows']):
            warn.append('%sR 上がりが空の馬がいる' % R)
    # 図のある鞍 → zure_zu.py（並びの順位を図のHTMLから読む）
    Z, ZR = {}, {}
    OK = [R for R in zu if str(R) in res and os.path.exists('%s/%dR_2choku/zu.html' % (zu[R], R))]
    cardp = lambda R: next((q for q in (zu[R] + '/_card/card.json', zu[R] + '/card.json', '%s/%dR_1start/card.json' % (zu[R], R))
                            if os.path.exists(q) and str(R) in json.load(open(q))), None)
    if OK:
        # zure_zu.py は「<dir>/_card/card.json と <dir>/<R>R_*」の形しか読まない。
        # 鞍ごとに別のフォルダでも、card.json が鞍の中にしか無くても回るよう、寄せ集めた置き場を作る。
        G = tempfile.mkdtemp(); os.makedirs(G + '/_card')
        OK = [R for R in OK if cardp(R) and not OM.shinba(json.load(open(cardp(R)))[str(R)])]   # 新馬の鞍は図の数に入れない
        json.dump({str(R): json.load(open(cardp(R)))[str(R)] for R in OK}, open(G + '/_card/card.json', 'w'), ensure_ascii=False)
        for R in OK:
            for k in ('1start', '2choku'):
                os.symlink('%s/%dR_%s' % (zu[R], R, k), '%s/%dR_%s' % (G, R, k))
        c = [sys.executable, HERE + '/zure_zu.py', '--src', 'html', '--out', B + '/an/zure']
        for R in OK:
            c += ['--set', 'label=%s date=%s ven=%s card=%s R=%d when=%s res=%s' % (
                d.strftime('%m%d'), d, ven, G, R, 'post' if '--zu-post' in a else 'pre', rp)]
        r = subprocess.run(c, capture_output=True, text=True, cwd=ROOT)
        if r.returncode:
            sys.exit('★ zure_zu.py が止まりました\n' + r.stderr[-1500:])
        j = json.load(open(B + '/an/zure.json')); Z = {(h['R'], h['ub']): h for h in j['horses']}; ZR = {x['R']: x for x in j['races']}
    cy = {}
    for p in vals('--cyokyo') or sorted({q + '/cyokyo.json' for q in zu.values()}):
        if os.path.exists(p):
            for R, v in json.load(open(p)).items():
                cy.setdefault(R, {}).update(v)
    rows, races = [], []
    for R in sorted(map(int, res)):
        v = res[str(R)]; rs = v['rows']; n = len(rs)
        if n < 2:
            continue
        ag = sorted(x['agari'] for x in rs if x['agari'] is not None)
        ks = list(v['corner_raw']); grp = lambda k: rel(v['corner_raw'][k], [x['ub'] for x in rs])
        k1, k4 = (ks[0], '4' if '4' in ks else ks[-1]) if ks else (None, None)
        r1, r4 = (grp(k1), grp(k4)) if ks else ({}, {})
        if (ven, v['dist']) in ZZ.SIX:       # 角が6つある鞍は札が上書きされる。最初の角は行の c1 から付け直す
            cs = {x['ub']: x['c1'] for x in rs if x.get('c1')}
            r1 = {u: (1 + sum(q < z for q in cs.values()), sum(q < z for q in cs.values()) / max(1, n - 1)) for u, z in cs.items()}
        cv = json.load(open(cardp(R)))[str(R)] if R in OK and cardp(R) else None
        if R in OK and not cv:
            warn.append('%dR 図の出馬表が無い' % R)
        past = {h['ub']: h.get('past') or [] for h in cv['horses']} if cv else {}
        rc = dict(R=R, dist=v['dist'], cls=(cv or {}).get('cls', ''), tenko=v.get('tenko'), baba=v.get('baba'), n=n, lap=v['lap'], k1=k1, zu=zu.get(R) if R in OK else None)
        rc['pay'] = pay(B + '/res', R)
        win = [x for x in rs if x['chaku'] == 1][0]
        if v['lap'] and len(v['lap']) >= 4:
            bf = T.sui(ven, v['dist'], v['baba']) or {}
            rc.update(act=f3(v['lap']), a3=round(sum(v['lap'][-3:]), 1), sui=bf.get('f3'), suisrc=bf.get('src'), t=win['t'], sui_t=bf.get('t'), sui_a3=bf.get('a3'))
            if bf.get('f3'):
                rc['jissai'] = hms(round(rc['act'] - bf['f3'], 1), -0.3, 0.3)
        if R in OK:
            ts, _ = zu_text('%s/%dR_1start/zu.html' % (zu[R], R)); _, rc['s4'] = zu_text('%s/%dR_2choku/zu.html' % (zu[R], R))
            m = re.search(r' ([HMS]) (?:ハイ|ミドル|スロー)', ts); rc['fig'] = m and m.group(1)
            if not m:
                warn.append('%dR 図にペースの帯が無い（馬名だけの版？ 同じ時の普通の版を --zu に渡す）' % R)
            m = re.search(r'先頭圏 (\d+)頭', ts); rc['nf'] = m and int(m.group(1))
            rc['est'] = (T.race(cv, ven, None)[1] or {}).get('f3') if cv else None
        for x in rs:
            z = Z.get((R, x['ub']), {}); c = cy.get(str(R), {}).get(str(x['ub'])); u = x['ub']
            if u not in r4:
                warn.append('%dR%s 通過順に無い（4角の数えから外した）' % (R, C(u)))
            f = lambda k, q: (z.get(k) or {}).get(q)
            rows.append(dict(R=R, ub=u, name=x['name'], waku=x['waku'], ch=x['chaku'], nk=x['nk'], dw=x['dw'], jk=x['jk'], agari=x['agari'],
                ag=ag.index(x['agari']) + 1 if x['agari'] is not None else 99, n=n,
                c1r=r1.get(u, (None, None))[0], c1=r1.get(u, (None, None))[1], c4r=r4.get(u, (None, None))[0], c4=r4.get(u, (None, None))[1],
                rk1=f('s', 'fig_rank'), rk2=f('c', 'fig_rank'), rel1=f('s', 'fig_rel'), rel2=f('c', 'fig_rel'), band=f('c', 'band'),
                ya=c and c.get('ya'), k0=k0(c) if c else None, sohyo=c and c.get('tanpyo'),
                past=['%s %s%s%s %s %s着/%s頭 %s人' % (p['date'], p['venue'], p['dist'], p['baba'], '-'.join(map(str, p.get('tsuka') or [])), p['chaku'], p.get('n'), p['nk']) for p in past.get(u, [])]))
        races.append(rc)
    json.dump(dict(rows=rows, races=races), open(B + '/an/all.json', 'w'), ensure_ascii=False, indent=0)
    M = matome(d, ven, rows, races, warn, info, '--zu-post' in a)
    open(B + '/an/matome.md', 'w').write(M); open(B + '/an/races.md', 'w').write(kogoto(rows, races, res))
    print(M); print('→ %s/an/ に matome.md・races.md・all.json' % B)
    sys.exit(1 if warn else 0)


def rel(s, ubs):
    """通過順の文字列 → 馬番: (順位, 相対)。括弧の中は同じ順位。完走馬だけで付け直す"""
    out, k = {}, 0
    for g in re.findall(r'\(([^)]*)\)|(\d+)', s):
        us = [int(u) for u in re.findall(r'\d+', g[0] or g[1])]; us = [u for u in us if u in ubs]
        for u in us:
            out[u] = (k + 1, k / max(1, len(ubs) - 1))
        k += len(us)
    return out


def bins(rows, key):
    E = [0, .2, .4, .6, .8, 9]; o = []
    for i in range(5):
        g = [r for r in rows if r[key] is not None and (E[i] < r[key] <= E[i + 1] or i == 0 and r[key] == 0)]
        o.append(RT(top3(g), len(g)))
    return o


def matome(d, ven, rows, races, warn, info, post):
    L = ['# %s %s ── 数えた結果（kensho.py）' % (d, ven), '']
    L += ['★ ' + w for w in warn] + ['- ' + w for w in info] + ([''] if warn or info else [])
    L += ['- %d鞍・完走%d頭・馬場 %s' % (len(races), len(rows), '／'.join('%s %s' % (b, ''.join('%dR ' % r['R'] for r in races if r['baba'] == b).strip()) for b in dict.fromkeys(r['baba'] for r in races)))]
    L += ['', '| 相対位置 → 3着内率 | 0.0-0.2 | 0.2-0.4 | 0.4-0.6 | 0.6-0.8 | 0.8以降 |', '|---|---|---|---|---|---|',
          '| 4角 | ' + ' | '.join(bins(rows, 'c4')) + ' |', '| 最初の角 | ' + ' | '.join(bins(rows, 'c1')) + ' |', '']
    Q = [r for r in rows if r['c4'] is not None]
    x = [r for r in Q if r['c4'] <= .2 and r['ag'] <= 3]; y = [r for r in Q if r['c4'] > .2 and r['ag'] >= 4]; t = [r for r in Q if r['c4r'] == 1]
    nm = lambda r: '%dR%s%s（%s人気%d着・4角%.2f・上がり%d位）' % (r['R'], C(r['ub']), r['name'], r['nk'], r['ch'], r['c4'] if r['c4'] is not None else -1, r['ag'])
    L += ['- 4角0.2以内×上がり3位以内 %d頭中%d頭 ／ 4角0.2超×上がり4位以下 %d頭中%d頭' % (len(x), top3(x), len(y), top3(y)),
          '- 4角先頭（同位含む） %d頭中 3着内%d・%d勝' % (len(t), top3(t), sum(r['ch'] == 1 for r in t)),
          '- 勝ち馬の上がり順位 ' + '・'.join(str(r['ag']) for r in rows if r['ch'] == 1)]
    f = [r for r in rows if r['nk'] == 1]; lo = [r for r in rows if (r['nk'] or 0) >= 6]
    L += ['- 1番人気 %d勝・3着内%d/%d。消えたのは %s' % (sum(r['ch'] == 1 for r in f), top3(f), len(f), '、'.join(nm(r) for r in f if r['ch'] > 3) or 'なし'),
          '- 6人気以下の3着内 %d頭中%d頭 ── %s' % (len(lo), top3(lo), '、'.join(nm(r) for r in lo if r['ch'] <= 3) or 'なし')]
    F = [r for r in races if r.get('zu')]
    if F:
        g = [r for r in rows if r['rk2'] is not None]; one = lambda R, k: next((r for r in g if r['R'] == R and r[k] == 1), None)
        L += ['', '## 図（%s・%d鞍%d頭）' % ('★事後に作った図' if post else '発走前に作った図', len(F), len(g)), '']
        a4 = [one(r['R'], 'rk2') for r in F]
        L += ['- 直線の図の1番目が4角先頭 %d/%d ／ 4角先頭候補2頭に4角先頭 %d/%d' % (
            sum(bool(q and q['c4r'] == 1) for q in a4), len(F),
            sum(any(r['c4r'] == 1 for r in g if r['R'] == q['R'] and r['ub'] in q['s4']) for q in F), len(F))]
        s = [r for r in g if r['rk1'] is not None and r['c1'] is not None]; SR = sorted({r['R'] for r in s})
        L += ['- スタートの図の1番目が最初の角の先頭 %d/%d' % (sum(bool(one(R, 'rk1') and one(R, 'rk1')['c1r'] == 1) for R in SR), len(SR)),
              '- 位置のずれ 直線 %.3f%s' % (st.mean(abs(r['rel2'] - r['c4']) for r in g if r['c4'] is not None), ' ／ スタート %.3f' % st.mean(abs(r['rel1'] - r['c1']) for r in s) if s else ''),
              '- 3着内の帯 ' + '・'.join('%s%d' % (b, sum(r['ch'] <= 3 and r['band'] == b for r in g)) for b in ('前', '中', '後'))]
        P = [r for r in F if r.get('fig') and r.get('jissai')]; cnt = lambda k: '・'.join('%s%d' % (z, sum(r[k] == z for r in P)) for z in 'HMS')
        L += ['- ペースの帯 %d/%d（図 %s ／ 実際 %s。実際＝前3F 対 その馬場の水準±0.3）' % (sum(r['fig'] == r['jissai'] for r in P), len(P), cnt('fig'), cnt('jissai'))]
        for D in sorted({r['dist'] for r in P if r.get('est')}):
            e = [r for r in P if r['dist'] == D and r.get('est')]
            L.append('  - %dm（%d鞍） 推定−水準 %+.2f ／ 実際−水準 %+.2f' % (D, len(e), st.mean(r['est'] - r['sui'] for r in e), st.mean(r['act'] - r['sui'] for r in e)))
        det = lambda r: '- %s 図 直線%d/%d・スタート%s、最初の角%s番手%s' % (nm(r), r['rk2'], r['n'], r['rk1'] or '-', r['c1r'], ''.join('\n    - ' + p for p in r['past']))
        L += ['', '### 図の後ろ半分に置いて、実際は4角0.2以内で3着内（いちばん直したい外し方）', ''] + ([det(r) for r in g if r['rel2'] >= .5 and r['c4'] is not None and r['c4'] <= .2 and r['ch'] <= 3] or ['- なし'])
        L += ['', '### 図の前2頭に置いて着外', ''] + ([det(r) for r in g if r['rk2'] <= 2 and r['ch'] > 3] or ['- なし'])
    K = [r for r in rows if r['ya'] is not None]
    if K:
        u = [r for r in K if r['ya'] == '↗']; o = [r for r in K if r['k0']]
        L += ['', '## 調教（%d頭）' % len(K), '', '- ↗ %d頭中%d頭 ／ 追い切りなし %d頭中%d頭（前走が南関の別の場なら状態の話として読まない・ルール133/134）' % (len(u), top3(u), len(o), top3(o))]
    return '\n'.join(L) + '\n'


def kogoto(rows, races, res):
    L = []
    for q in races:
        g = [r for r in rows if r['R'] == q['R']]; p = q['pay']
        L += ['### %dR %dm %s（%s・%s）%d頭' % (q['R'], q['dist'], q['cls'], q['tenko'], q['baba'], q['n']), '',
              '- ラップ ' + '-'.join('%.1f' % x for x in q['lap'] or []) + (' ／ 前3F %.1f（水準 %s）・後3F %.1f（水準 %s）→ 実際 %s ／ 図 %s' % (q['act'], q['sui'], q['a3'], q['sui_a3'], q.get('jissai'), q.get('fig') or 'なし') if q.get('act') else ''),
              '- 通過 ' + '　'.join('%s角 %s' % kv for kv in res[str(q['R'])]['corner_raw'].items()),
              '- ' + ' ／ '.join('%s %s %s円（%s番人気）' % ((k,) + tuple(v)) for k, v in p.items())]
        if q.get('zu'):
            L.append('- 4角先頭候補 %s ／ 実際の4角先頭 %s' % (CS(q['s4']), CS([r['ub'] for r in g if r['c4r'] == 1])))
        L += ['', '| 着 | 馬 | 人気 | 最初の角 | 4角 | 上がり | 増減 | 直線の図 | スタートの図 |', '|---|---|---|---|---|---|---|---|---|']
        for r in sorted(g, key=lambda r: r['ch']):
            if r['ch'] <= 3 or r['nk'] == 1 or 1 in (r['rk1'], r['rk2']):
                L.append('| %d | %s%s | %s | %s | %s | %s（%d位） | %s | %s | %s |' % (r['ch'], C(r['ub']), r['name'], r['nk'], r['c1r'], '-' if r['c4'] is None else '%d（%.2f）' % (r['c4r'], r['c4']), r['agari'], r['ag'], r['dw'], r['rk2'] or '-', r['rk1'] or '-'))
        L.append('')
    return '\n'.join(L)


if __name__ == '__main__':
    main()
