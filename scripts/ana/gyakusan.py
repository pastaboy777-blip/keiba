"""逆算 ── その日の「後ろ3ハロン」がいくつになるかを先に決めて、それで残れる馬を出す（ルール141）。

  python3 scripts/ana/gyakusan.py out/20261225_ooi            # 終わった鞍の平均から、残りの鞍を出す
  python3 scripts/ana/gyakusan.py out/20261225_ooi --made 9   # 9Rまで終わった時点に戻して出す
  python3 scripts/ana/gyakusan.py out/20261225_ooi --t 39.8 --R 10   # 秒を自分で決める

材料は kensho.py（途中なら --tochu）の res/*_res.json と、junbi.py の _card/card.json。
数えるもの：過去5走（ダートだけ）で「4角が前から35%以内」かつ「上がりが 決めた秒+0.2 以内」だった回数。
距離や馬場の違いは直していない。人気は見ない。印ではなく、見る馬を絞るための一覧。
"""
import sys, os, glob, json, argparse, re


def rel(q):
    return (q['c4'] - 1) / max(1, (q.get('n') or 2) - 1) if q.get('c4') else 1.0


def kazu(past, t, day, mae=0.35, yo=0.2):
    p = [q for q in past if q.get('agari') and q.get('sur') == 'ダ' and q['date'] < day]
    return sum(rel(q) <= mae and q['agari'] <= t + yo + 1e-6 for q in p), len(p)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('dir'); a.add_argument('--made', type=int); a.add_argument('--t', type=float); a.add_argument('--R', type=int)
    o = a.parse_args()
    d = o.dir.rstrip('/')
    ymd = re.search(r'(\d{8})_', os.path.basename(d) + '_').group(1)
    day = '%s.%s.%s' % (ymd[2:4], ymd[4:6], ymd[6:])
    rs = sorted(glob.glob(d + '/res/*_res.json'))
    res = json.load(open(rs[-1])) if rs else {}
    ato = {int(R): round(sum(x['lap'][-3:]), 1) for R, x in res.items()
           if x.get('lap') and len(x['lap']) >= 4 and (o.made is None or int(R) <= o.made)}
    if o.t is None and not ato:
        raise SystemExit('★ 終わった鞍が無い。--t で秒を決める')
    if ato:
        v = list(ato.values())
        print('後3F ' + ' '.join('%dR %.1f' % k for k in sorted(ato.items())))
        print('平均 %.1f（%.1f〜%.1f・%d鞍）' % (sum(v) / len(v), min(v), max(v), len(v)))
    t = o.t if o.t is not None else round(sum(ato.values()) / len(ato), 1)
    cs = sorted(glob.glob(d + '/j*/_card/card.json'), key=os.path.getmtime)
    if not cs:
        raise SystemExit('★ 出馬表が無い。先に junbi.py')
    card = {}
    for c in cs:
        card.update(json.load(open(c)))
    print('後3F %.1f と置いて、前にいてその上がりで来た回数' % t)
    for R in sorted(card, key=int):
        if (o.R and int(R) != o.R) or (not o.R and int(R) in ato):
            continue
        L = [(h, *kazu(h['past'], t, day)) for h in card[R]['horses']]
        L = sorted([z for z in L if z[1]], key=lambda z: (-z[1], z[2], z[0]['ub']))
        few = sum(len(h['past']) <= 2 for h in card[R]['horses'])
        print('%sR %sm  %s%s' % (R, card[R]['dist'], ' ／ '.join('%d%s %d/%d' % (z[0]['ub'], z[0]['name'], z[1], z[2]) for z in L[:5]) or '該当なし',
                                 '  ※過去走2本以下が%d頭' % few if few else ''))


if __name__ == '__main__':
    main()
