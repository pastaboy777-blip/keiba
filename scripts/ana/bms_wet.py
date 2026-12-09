# -*- coding: utf-8 -*-
"""道悪の母父を、回収率と5つの関門で測る。

  python3 scripts/ana/bms_wet.py <payout.jsonl> [--ba 船橋] [--baba 不,重]
      [--pop 6] [--min 20] [--judge]

data/samples/nankan_YYYY-MM.jsonl（父・母父・最終人気つき）と、
fetch_nankan_payout.py で取った払戻を突き合わせる。

**exp_pop は最終人気そのもの**（生データと14,067頭で照合して13,615頭一致。
残り452頭は取消で両方空）。朝のオッズではない。

3着内率では測らない。CLAUDE.md のとおり回収率で測る。
母数ではなく**1着の頭数**で判定する。

--judge をつけると judge.py の5つの関門に全部かける。
"""
import json
import glob
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PAY = sys.argv[1]
MAP = sys.argv[sys.argv.index('--map') + 1] if '--map' in sys.argv else None
GBY = sys.argv[sys.argv.index('--by') + 1] if '--by' in sys.argv else 'bms'
SRC = (sys.argv[sys.argv.index('--src') + 1] if '--src' in sys.argv
       else 'data/samples/nankan_20*-*.jsonl')   # 高知なら kochi_20*-*.jsonl
BA = sys.argv[sys.argv.index('--ba') + 1] if '--ba' in sys.argv else None
BABA = (sys.argv[sys.argv.index('--baba') + 1] if '--baba' in sys.argv
        else '不,重').split(',')
POPMIN = int(sys.argv[sys.argv.index('--pop') + 1]) if '--pop' in sys.argv else 0
MIN = int(sys.argv[sys.argv.index('--min') + 1]) if '--min' in sys.argv else 20
DOJUDGE = '--judge' in sys.argv


def load_map():
    """種牡馬 → その父。data/samples の馬名は12文字で切られている
    （「スウェプトオーヴァーボ」＝スウェプトオーヴァーボード）ので前方一致も見る。"""
    if not MAP:
        return {}, (lambda s: None)
    M = json.load(open(MAP, encoding='utf-8'))
    keys = sorted(M)
    cache = {}

    def father(s):
        if s is None:
            return None
        if s in cache:
            return cache[s]
        v = M.get(s)
        if v is None:
            hit = [k for k in keys if k.startswith(s)]
            v = M[hit[0]] if len(hit) == 1 else None
        cache[s] = v
        return v
    return M, father


def build():
    P = {}
    for l in open(PAY, encoding='utf-8'):
        d = json.loads(l)
        P[d['rid']] = d
    _, father = load_map()
    out = []
    for f in sorted(glob.glob(SRC)):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            if r.get('baba') not in BABA:
                continue
            if BA and r.get('place') != BA:
                continue
            rid = r['race_id']
            pay = P.get(rid)
            if not pay:
                continue
            n = len(r['horses'])
            for h in r['horses']:
                p = h.get('exp_pop')
                if not p or not h.get('finish_pos'):
                    continue
                u = str(h['umaban'])
                pr = (h.get('recent_runs') or [{}])[0]
                c = pr.get('corner') or []
                fs = pr.get('field_size')
                out.append(dict(
                    rid=rid, u=h['umaban'], ymd=r['date'].replace('-', ''),
                    ba=r['place'], R=int(rid[-2:]), n=n, dist=r.get('distance'),
                    baba=r.get('baba'), nm=h['horse_name'], pop=int(p),
                    f=int(h['finish_pos']),
                    sire=h.get('sire'), bms=h.get('broodmare_sire'),
                    bmss=father(h.get('broodmare_sire')),   # 母父父
                    ss=father(h.get('sire')),               # 父父
                    ptan=pay.get('tan', {}).get(u, 0),
                    pfuku=pay.get('fuku', {}).get(u, 0),
                    # 前走4角（前日に分かる材料）
                    pc4=((c[-1] - 1) / (fs - 1) if c and fs and fs > 1 else None)))
    return out


def ev(S, lb, pad=20):
    n = len(S)
    if not n:
        return print(f'  {lb:<{pad}} ―')
    w = sum(1 for x in S if x['ptan'])
    t3 = sum(1 for x in S if x['f'] <= 3)
    tan = sum(x['ptan'] for x in S) / n
    fuku = sum(x['pfuku'] for x in S) / n
    ap = sum(x['pop'] for x in S) / n
    dd = len({x['ymd'] for x in S})
    print(f'  {lb:<{pad}}{n:>5}頭  1着{w:>3}  3着内{100*t3/n:>5.1f}%'
          f'  単{tan:>6.1f}%  複{fuku:>6.1f}%  平均{ap:>4.1f}人気  {dd:>3}日')


def main():
    A = build()
    if POPMIN:
        A = [x for x in A if x['pop'] >= POPMIN]
    lab = (BA or '南関4場') + ' ' + '・'.join(BABA) + \
          (f' × {POPMIN}番人気以降' if POPMIN else ' × 人気を問わない')
    print(f'\n■ {lab}')
    ev(A, '層（ぜんぶ）')
    print(f"  開催日 {len({x['ymd'] for x in A})}日　鞍 {len({x['rid'] for x in A})}")

    LB = {'bms': '母父', 'bmss': '母父父', 'sire': '父', 'ss': '父父'}[GBY]
    g = defaultdict(list)
    for x in A:
        if x.get(GBY):
            g[x[GBY]].append(x)
    cov = sum(len(v) for v in g.values())
    big = {k: v for k, v in g.items() if len(v) >= MIN}
    print(f'\n── {LB}ごと（{MIN}頭以上の {len(big)}種／{LB}が分かるのは'
          f' {cov:,}/{len(A):,}頭 = {100*cov/len(A):.1f}%・全{len(g)}種） ──')
    base = sum(x['ptan'] for x in A) / len(A)
    rows = sorted(big.items(), key=lambda kv: -sum(x['ptan'] for x in kv[1]) / len(kv[1]))
    for k, v in rows:
        ev(v, k)
    print(f'  層の単勝回収 {base:.1f}%')

    if DOJUDGE:
        import judge as J
        print('\n' + '=' * 70)
        print('5つの関門（judge.py）')
        print('=' * 70)
        for k, v in rows:
            J.judge(v, A, f'{LB} {k}（{lab}）')


if __name__ == '__main__':
    main()
