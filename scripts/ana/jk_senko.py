"""騎手ごとの「最初に記録された角の相対位置」の平均（直近150騎乗）を作る（CLAUDE.md ルール116）。

  python3 scripts/ana/jk_senko.py --build      # → jk_senko.json を作り直す
  python3 scripts/ana/jk_senko.py <騎手名>      # 1人分を見る（減量記号・空白は落として引く）

  ★ tenkai_zu.py の VEN_JKMID（船橋の直線の図で、中団に置いた馬を騎手の先行の度合いで少し動かす）が読む。
  ★ 元データは ev_ven.load_all() と同じ（harvest_ooi3y / harvest_funa3y / harvest の南関4場）。
    3年分の評価（ev_zure.py）と同じく、騎手ごとに日付順の**直近150騎乗**の平均、30騎乗未満は載せない。
  ★ soto.json / jk_soto.json / toki.json と同じく**黙って古くなる**（ルール15・38）。harvest を足したら回す。
    `--build` は harvest が空なら書かずに止まる（ルール38★★）。
"""
import sys, os, re, json, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, 'jk_senko.json')
LAST, MIN = 150, 30


def key(name):
    n = re.sub(r'^[△▲◇☆★◎]+', '', (name or '').strip())
    return re.sub(r'[\s　]+', '', n)


def build():
    import glob
    if not glob.glob(os.path.join(HERE, 'harvest', '*_res.json')):
        raise SystemExit('harvest/ が空なので作らない（ルール38★★）')
    import ev_ven as E
    H = collections.defaultdict(list)
    for r in E.load_all():
        for x in r['rows']:
            if x.get('jk') and x.get('_r1') is not None:
                H[key(x['jk'])].append(x['_r1'])
    out = {}
    for k, xs in H.items():
        xs = xs[-LAST:]
        if len(xs) >= MIN:
            out[k] = [len(xs), round(sum(xs) / len(xs), 4)]
    with open(OUT, 'w') as f:            # 1人1行
        f.write('{\n' + ',\n'.join('%s: %s' % (json.dumps(k, ensure_ascii=False), json.dumps(out[k]))
                                     for k in sorted(out)) + '\n}\n')
    print('jk_senko.json', len(out), '人')


if __name__ == '__main__':
    a = sys.argv[1:]
    if '--build' in a:
        build()
    elif a:
        D = json.load(open(OUT))
        print(' '.join(a), D.get(key(''.join(a))))
