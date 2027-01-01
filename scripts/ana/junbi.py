"""準備を1本で ── 開催IDの確認 → 出馬表 → 調教 → 図（2枚1組）→ 送る前の検査。

  python3 scripts/ana/junbi.py [asu|kyo|YYYY-MM-DD] [--ven 浦和] [--R 1-12] [--baba 不良]
                               [--namae-only] [--no-cyokyo] [--kasanari-old] [--out DIR]

  日付を書かなければ、日本時間の17時より前は今日、17時からは明日。
  ★ 日本時間0〜5時の asu は「寝て起きた日」＝日付としては今日（夜中の「明日の準備して」）。
  場は楽天のその日の一覧にある南関（浦和・船橋・大井・川崎）。**2場ある日は両方作る**（--ven で片方）。
  --R 6- は6R以降。--baba を書かなければ、発表されていれば出馬表頁から鞍ごとに読む。
  同じ日に前に作った図があれば、先頭・4角先頭候補・帯が変わった鞍を並べる。
  レースID（楽天の16桁・競馬ブックの10桁）は**その日の一覧頁から拾う**。推測しない。

出るもの  out/<YYYYMMDD>_<場>/j<HHMM>/
  _card/card.json  出馬表（1回だけ取る）    cyokyo.json  調教
  <R>R_1start/ <R>R_2choku/ の zu.png       okuru.txt    送る順に並べた画像の一覧
新馬など全頭過去走なしの鞍は作らない。**検査で NG が出たら終了コード1**（送らない）。
調教が取れないときは、cookie切れか未掲載かを見分けて言い、図は調教なしで作る。
"""
import sys, os, re, json, time, subprocess, datetime as dt
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import okuru_mae as OM

CODE = {'浦和': '18', '船橋': '19', '大井': '20', '川崎': '21'}
SHORT = {'浦和': 'ura', '船橋': 'funa', '大井': 'ooi', '川崎': 'kawa'}
JST = dt.timezone(dt.timedelta(hours=9))
CARD = 'https://keiba.rakuten.co.jp/race_card/list/RACEID/%s%02d'
LIST = 'https://keiba.rakuten.co.jp/race_card/list/RACEID/%s0000000000'


def curl(url, conf=False):
    c = ['curl', '-sS', '--max-time', '40'] + (['-K', os.path.join(HERE, 'kb.conf')] if conf else []) + [url]
    for i in range(3):
        r = subprocess.run(c, capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout.decode('utf8', 'replace')
        time.sleep(2 * (i + 1))
    return ''


def day(s=None, now=None):
    now = now or dt.datetime.now(JST)
    if s in (None, ''):
        s = 'kyo' if now.hour < 17 else 'asu'
    if s in ('kyo', '今日'):
        return now.date()
    if s in ('asu', '明日'):
        return now.date() + dt.timedelta(days=0 if now.hour < 5 else 1)
    return dt.date.fromisoformat(s)


def bases(d):
    """その日に開催のある南関の場 → 楽天の base16"""
    h = curl(LIST % d.strftime('%Y%m%d'))
    ids = set(re.findall(r'RACEID/(%s\d{8})00\b' % d.strftime('%Y%m%d'), h))
    return {v: b for v, c in CODE.items() for b in ids if b[8:10] == c}, bool(h)


def kb_head(d, ven):
    """競馬ブックの10桁。場の見出しのすぐ後ろのリンクから取る。"""
    h = curl('https://p.keibabook.co.jp/chihou/nittei/' + d.strftime('%Y%m%d'), True)
    for p in re.split(r'<th colspan="3" class="midasi[^"]*">', h)[1:]:
        if p.startswith(ven):
            m = re.search(r'/chihou/\w+/(\d{10})\d\d%s' % d.strftime('%m%d'), p)
            return m.group(1) if m else None
    return None


def yomi(q, R):
    """図1鞍の要点 … (スタートの先頭, 4角先頭候補, 帯)。読めなければ None"""
    try:
        a, b = (open('%s/%dR_%s/zu.html' % (q, R, k), encoding='utf8').read().split('</style>', 1)[-1] for k in ('1start', '2choku'))
    except OSError:
        return None
    n = re.search(r'class="nmx nige">([^<]*)', a); p = re.search(r'class="pace p-\w"><b>(\w)', a)
    s4 = [re.search(r'class="n"[^>]*>(\d+)<', x).group(1) for x in b.split('<div class="horse')[1:] if 'class="sente4"' in x]
    return (n.group(1) if n else '', '・'.join(s4), p.group(1) if p else '')


def kawari(out, rr):
    """同じ日の、ひとつ前に作ったフォルダと比べる"""
    top = os.path.dirname(out)
    ds = sorted((x for x in (os.path.join(top, f) for f in os.listdir(top)) if os.path.isdir(x) and x != out
                 and re.fullmatch(r'j\d{4}', os.path.basename(x))), key=os.path.getmtime, reverse=True)
    o = []
    for R in rr:
        b = yomi(out, R); a = next((y for y in (yomi(x, R) for x in ds) if y and y[2]), None)
        if a and b and b[2]:
            t = ['%s %s→%s' % (k, x or 'なし', z or 'なし') for k, x, z in zip(('先頭', '4角先頭候補', '帯'), a, b) if x != z]
            if t:
                o.append('%dR ' % R + ' ／ '.join(t))
    return o


def run(cmd, log):
    with open(log, 'w') as f:
        return subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT).returncode


def main():
    a = sys.argv[1:]
    if '-h' in a or '--help' in a:
        print(__doc__); return
    g = lambda k, x=None: a[a.index(k) + 1] if k in a else x
    t0 = time.time()
    d = day(a[0] if a and not a[0].startswith('-') else None)
    B, got = bases(d)
    if not got:
        sys.exit('★ 楽天につながりません。ルール129の南関公式（keiba.go.jp）に切り替える')
    ven = g('--ven')
    if not ven:
        if not B:
            sys.exit('★ %s に南関の開催はありません' % d)
        if len(B) > 1:                       # 2場ある日は1場ずつ、両方作る
            if '--out' in a:
                sys.exit('★ 2場（%s）ある日に --out を使うなら --ven で選ぶ' % '・'.join(B))
            print('★ この日は %s の%d場開催。両方作ります' % ('・'.join(B), len(B)), flush=True)
            r = [a[0]] if a and not a[0].startswith('-') else []
            sys.exit(max(subprocess.run([sys.executable, __file__, d.isoformat(), '--ven', v] + a[len(r):]).returncode for v in B))
        ven = next(iter(B))
    if ven not in B:
        sys.exit('★ %s に %s の開催はありません（あるのは %s）' % (d, ven, '・'.join(B) or 'なし'))
    rr = OM.kura(g('--R', '1-12'))
    out = os.path.abspath(g('--out') or os.path.join(ROOT, 'out', '%s_%s' % (d.strftime('%Y%m%d'), SHORT[ven]),
                                                     'j' + dt.datetime.now(JST).strftime('%H%M')))
    os.makedirs(out + '/_card', exist_ok=True)
    card, cyo = out + '/_card/card.json', out + '/cyokyo.json'
    py = sys.executable

    def f_cyo():
        if '--no-cyokyo' in a:
            return '使わない'
        hd = kb_head(d, ven)
        if not hd:
            return '競馬ブックの一覧に %s が無い' % ven
        run([py, HERE + '/cyokyo.py', hd, d.strftime('%m%d')] + [str(R) for R in rr] + ['--json', cyo], out + '/cyokyo.log')
        n = sum(len(v) for v in json.load(open(cyo)).values()) if os.path.exists(cyo) else 0
        if n:
            return '%d頭' % n
        if os.path.exists(cyo):
            os.remove(cyo)
        # 前に取れた頁がいまも取れるかで、切れたのか未掲載なのかを分ける
        old = curl('https://p.keibabook.co.jp/chihou/cyokyo/1/0/2026121302011222', True)
        return '未掲載（ログインは生きている）' if 'default cyokyo' in old else '★ cookie切れ。ユーザーに貼り直してもらう'

    def f_baba():
        now = dt.datetime.now(JST); o = {}
        if g('--baba') or d != now.date() or now.hour < 9:      # 馬場の発表は当日の朝から
            return o
        for R in rr:
            m = re.search(r'ダ：\s*(良|稍重|重|不良)', re.sub(r'<[^>]+>', ' ', curl(CARD % (B[ven], R))))
            if m:
                o[R] = m.group(1)
            time.sleep(1)
        return o

    with ThreadPoolExecutor(3) as ex:
        fc, fb = ex.submit(f_cyo), ex.submit(f_baba)
        rc = run([py, HERE + '/syutuba.py', B[ven], card, '--R', '%d-%d' % (rr[0], rr[-1])], out + '/syutuba.log')
        cy, baba = fc.result(), fb.result()
    if rc or not os.path.exists(card):
        sys.exit('★ %s %s の出馬表がまだ出ていないか、取れません（%s/syutuba.log）' % (d, ven, out))
    C = json.load(open(card))
    miss = [R for R in rr if str(R) not in C]
    new = [R for R in rr if str(R) in C and OM.shinba(C[str(R)])]
    todo = [R for R in rr if str(R) in C and R not in new]
    date = d.strftime('%Y.%m.%d ') + d.strftime('%a').upper()

    def one(R):
        c = [py, HERE + '/tojitsu.py', '--card', card, '--ven', ven, '--date', date, '--R', str(R), '--hyojun', '--out', out]
        b = g('--baba') or baba.get(R)
        c += ['--baba', b] if b else []
        c += ['--cyokyo', cyo] if os.path.exists(cyo) else []
        c += ['--kasanari-old'] if '--kasanari-old' in a else []
        ato = [x for x in ('--namae-only', '--nerai') if x in a]                 # --nerai ＝ 狙いの囲み（頼まれた時だけ）
        u = dict(x.split(':') for x in (g('--ana') or '').split(',') if x).get(str(R))        # --ana 1:4,2:2 ＝ 鞍ごとに選んだ穴1頭を囲む
        ato += [x for x in ('--nerai',) if u and x not in ato] + (['--nerai-uma', u] if u else [])
        c += ['--'] + ato if ato else []
        return R, run(c, '%s/%dR.log' % (out, R))
    with ThreadPoolExecutor(3) as ex:
        bad = [R for R, c in ex.map(one, todo) if c]
    ng, ok = OM.check(out, ven, [R for R in rr if str(R) in C], '--namae-only' in a)
    ng += ['%dR 図を作るコマンドが失敗（%s/%dR.log）' % (R, out, R) for R in bad]
    ng += ['%dR 出馬表に無い' % R for R in miss]
    pn = []
    for R in todo:
        for k in ('1start', '2choku'):
            q = '%s/%dR_%s' % (out, R, k)
            pn += ['%s/%s' % (q, f) for f in sorted(os.listdir(q)) if re.fullmatch(r'zu(_\d)?\.png', f)] if os.path.isdir(q) else []
    open(out + '/okuru.txt', 'w').write('\n'.join(pn) + '\n')
    hs = [h for R in todo for h in C[str(R)]['horses']]
    print('%s %s  楽天 %s' % (d, ven, B[ven]))
    print('図 %d鞍 %d枚 ／ 馬場 %s ／ 調教 %s ／ 人気の入っている馬 %d/%d頭' % (
        len(todo), len(pn), g('--baba') or '・'.join('%s %dR' % (b, sum(x == b for x in baba.values())) for b in dict.fromkeys(baba.values())) + ('（頁から）' if baba else '未発表'), cy, sum(bool(h.get('nin')) for h in hs), len(hs)))
    if new:
        print('作らなかった鞍（全頭過去走なし） ' + ' '.join('%dR' % R for R in new))
    thin = [R for R in todo if sum(len(h['past']) for h in C[str(R)]['horses']) / len(C[str(R)]['horses']) <= 2]
    if thin:
        print('過去走が平均2本以下で精度が出ない鞍 ' + ' '.join('%dR' % R for R in thin))
    for x in kawari(out, todo):
        print('前と変わった ' + x)
    for x in ng:
        print('NG ' + x)
    for x in OM.kasanari(out, todo):
        print(x)
    print('検査 合格 %d枚 ／ NG %d件 ／ %.0f秒' % (ok, len(ng), time.time() - t0))
    print('送る順 → %s/okuru.txt' % out)
    sys.exit(1 if ng else 0)


if __name__ == '__main__':
    main()
