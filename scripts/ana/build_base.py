# -*- coding: utf-8 -*-
"""測定の土台を1本にまとめて保存する。

  python3 scripts/ana/build_base.py <payout.jsonl> <out.jsonl> [--map sire_map.json]
      [--src 'data/samples/nankan_20*-*.jsonl']

毎回 data/samples（226MB）を読み直すと遅いので、必要な列だけ抜いて1本にする。

入る列
  鞍     rid ymd ba R n dist baba
  馬     u nm hid pop odds f ptan pfuku
  市場   mk = (1 ÷ odds) × 0.75   ← 南関の単勝払戻率。市場が見ている勝率
  馬体   wt wt_rank load kin diff rest wt_sd grow
  属性   sx age
  血統   sire bms bmss（母父父は --map の対応表から。前方一致も見る）
  去勢   geld_n（セになってから何戦目か）observed（牡の走りを見たか）

**`exp_odds` は実オッズ**。1着4,469頭のうち4,441頭（99.4%）が単勝払戻と
±10円で一致する。`exp_pop` は最終人気そのもの。どちらも朝の値ではない。
"""
import json
import glob
import re
import statistics as st
import sys
from collections import defaultdict

PAY, OUT = sys.argv[1], sys.argv[2]


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


MAP = opt('--map')
SRC = opt('--src', 'data/samples/nankan_20*-*.jsonl')
TAKEOUT = 0.75


def load_map():
    if not MAP:
        return (lambda s: None)
    M = json.load(open(MAP, encoding='utf-8'))
    keys = sorted(M)
    cache = {}

    def father(s):
        if s is None:
            return None
        if s not in cache:
            v = M.get(s)
            if v is None:
                hit = [k for k in keys if k.startswith(s)]
                v = M[hit[0]] if len(hit) == 1 else None
            cache[s] = v
        return cache[s]
    return father


def main():
    father = load_map()
    P = {}
    for l in open(PAY, encoding='utf-8'):
        d = json.loads(l)
        P[d['rid']] = d
    rows = []
    for f in sorted(glob.glob(SRC)):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            pay = P.get(r['race_id'])
            if not pay:
                continue
            H = [h for h in r['horses']
                 if h.get('exp_pop') and h.get('exp_odds') and h.get('finish_pos')]
            n = len(H)
            if n < 6:
                continue
            ws = [h['horse_weight'] for h in H if h.get('horse_weight')]
            med = st.median(ws) if ws else None
            order = sorted([h for h in H if h.get('horse_weight')],
                           key=lambda h: -h['horse_weight'])
            rank = {id(h): i / (len(order) - 1) for i, h in enumerate(order)} \
                if len(order) > 1 else {}
            for h in H:
                m = re.match(r'(牡|牝|セ)(\d+)', h.get('sex_age') or '')
                sg = h.get('signals') or {}
                rr = h.get('recent_runs') or []
                pw = [x['horse_weight'] for x in rr[:5] if x.get('horse_weight')]
                wt = h.get('horse_weight')
                kin = h.get('weight_carried')
                bms = h.get('broodmare_sire')
                rows.append(dict(
                    rid=r['race_id'], ymd=r['date'].replace('-', ''), ba=r['place'],
                    R=int(r['race_id'][-2:]), n=n, dist=r.get('distance'),
                    baba=r.get('baba'), u=h['umaban'], nm=h['horse_name'],
                    hid=h.get('horse_id'), pop=int(h['exp_pop']),
                    odds=float(h['exp_odds']), f=int(h['finish_pos']),
                    ptan=pay.get('tan', {}).get(str(h['umaban']), 0),
                    pfuku=pay.get('fuku', {}).get(str(h['umaban']), 0),
                    mk=min(1.0, TAKEOUT / float(h['exp_odds'])),
                    wt=wt, wt_med=((wt - med) if (wt and med is not None) else None),
                    wt_rank=rank.get(id(h)), kin=kin,
                    load=((kin / wt * 100) if (wt and kin) else None),
                    diff=sg.get('weight_diff'), rest=sg.get('days_since_last'),
                    wt_sd=(st.pstdev(pw) if len(pw) >= 3 else None),
                    grow=((wt - pw[2]) if (wt and len(pw) >= 3) else None),
                    sx=(m.group(1) if m else None),
                    age=(int(m.group(2)) if m else None),
                    sire=h.get('sire'), bms=bms, bmss=father(bms),
                    ss=father(h.get('sire'))))
    # 牡→セ の切り替わり
    byh = defaultdict(list)
    for x in rows:
        if x['hid']:
            byh[x['hid']].append(x)
    for v in byh.values():
        v.sort(key=lambda y: y['ymd'])
        seen, g = False, None
        for x in v:
            if x['sx'] == '牡':
                seen, g = True, None
            elif x['sx'] == 'セ':
                g = 1 if g is None else g + 1
                x['geld_n'], x['observed'] = g, seen
    with open(OUT, 'w', encoding='utf-8') as f:
        for x in rows:
            x.setdefault('geld_n', None)
            x.setdefault('observed', None)
            f.write(json.dumps(x, ensure_ascii=False) + '\n')
    print(f'{len(rows):,}頭　{len({x["rid"] for x in rows}):,}鞍　'
          f'{len({x["ymd"] for x in rows})}日　→ {OUT}')
    print(f'  母父父が分かる {sum(1 for x in rows if x["bmss"]):,}頭'
          f'　セン馬 {sum(1 for x in rows if x["sx"]=="セ"):,}頭')


if __name__ == '__main__':
    main()
