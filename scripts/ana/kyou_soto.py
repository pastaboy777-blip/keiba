#!/usr/bin/env python3
"""前走で外々を追走して負けた馬を覚えておき、次に出てきたら知らせる（ルール192）。

  python3 kyou_soto.py <結果のdir>…    res/r*.json を読んで soto_make.json に足す（kyou.py kekka は自動で足す）

外々 ＝ 2角と3角（向こう正面の入口と出口。900mは向角と3角）の通過順で、並んだ馬の外にいた。
進出 ＝ 3角で外にいて、そこまでに3番手以上上げた（1/1川崎3Rアルティメットの前走の形）。
負け ＝ 4着以下。分かるのはコーナーで並んだときの内外だけで、途中の通り道や何頭ぶん外かは分からない。
"""
import glob, json, os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'soto_make.json')
mb = lambda u: chr(0x2460 + int(u) - 1)


def michi(corner, u):
    """→ 'ずっと外' / '外から進出' / None"""
    L = []
    for k in corner or []:
        g = next((g for g in k['seq'] if u in g), None)
        if g: L.append((k['kaku'][0], len(g) > 1 and g.index(u) > 0, sum(map(len, k['seq'][:k['seq'].index(g)])) + g.index(u) + 1))
    i = max((i for i, a in enumerate(L) if a[0] in '３3'), default=0)
    if not i or not L[i][1]: return None
    return 'ずっと外' if L[i - 1][1] else '外から進出' if L[i - 1][2] - L[i][2] >= 3 else None


def hirou(res):
    """1日ぶんの結果 [dict] → {馬名|日付: 1行}"""
    o = {}
    for r in res:
        n = sum(1 for h in r['horses'].values() if h.get('chaku'))
        for u, h in r['horses'].items():
            m = michi(r.get('corner'), int(u)) if (h.get('chaku') or 0) >= 4 else None
            if m: o['%s|%s' % (h['name'], r['date'][2:].replace('-', '.'))] = '%s %s%d%s　%s　通過%s → %d着/%d頭（%s人気）' % (
                r['date'][5:].lstrip('0').replace('-0', '/').replace('-', '/'), r['venue'], r['dist'], r.get('baba') or '', m, '-'.join(map(str, h.get('tsuka') or [])), h['chaku'], n, h.get('nin'))
    return o


def tasu(res, p=P):
    d = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    n = len(d); d.update(hirou(res))
    json.dump(dict(sorted(d.items(), key=lambda t: (t[0].split('|')[1], t[0]))), open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    return len(d) - n


def gaitou(card, Rs, d=None):
    """前走がそれに当たる馬 → [(R, 馬番, 馬名, 1行, 勝ち馬との差)]。外から進出した馬を先に。"""
    if d is None: d = json.load(open(P, encoding='utf-8')) if os.path.exists(P) else {}
    o = []
    for R in Rs:
        for h in card[str(R)]['horses'] if str(R) in card else []:
            p = (h.get('past') or [None])[0]; s = d.get('%s|%s' % (h['name'], p['date'])) if p else None
            if s: o.append((int(R), h['ub'], h['name'], s, p.get('sa')))
    return o


def chikai(sa):
    """前走の負けが2.0秒以内か。1/1・1/2川崎：以内17頭で3着内6・1着4、超えた6頭は全部着外。頭数が少なく、消す理由にはしない。"""
    try: return float(sa) <= 2.0
    except (TypeError, ValueError): return True


def shirase(card, Rs, d=None):
    G = gaitou(card, Rs, d)
    return ['', '**前走で外々を追走して負けた馬（巻き返しの候補。該当馬がいたら必ず伝える）**'] + [
        '- %s%dR%s%s: %s %s秒差%s' % ('★ ' if '外から進出' in s else '', R, mb(u), n, s, sa, '' if chikai(sa) else '（2秒より負けている＝薄い）') for R, u, n, s, sa in sorted(G, key=lambda g: not chikai(g[4]))] + ['★＝外から一気に上がって止まった形'] if G else []


def kotae(card, res, d=None):
    G = [(R, u, (res[R]['horses'].get(str(u)) or {}), chikai(sa)) for R, u, n, s, sa in gaitou(card, sorted(res), d)]; G = [g for g in G if g[2].get('chaku')]
    K = [h for _, _, h, k in G if k]
    return ['', '**前走で外々を追走して負けた馬の答え合わせ** %d頭中 3着内%d・1着%d（うち2.0秒以内の負け %d頭中 3着内%d・1着%d）: ' % (len(G), sum(h['chaku'] <= 3 for _, _, h, _ in G), sum(h['chaku'] == 1 for _, _, h, _ in G), len(K), sum(h['chaku'] <= 3 for h in K), sum(h['chaku'] == 1 for h in K))
            + ' '.join('%dR%s%d着(%s人気)' % (R, mb(u), h['chaku'], h.get('nin')) for R, u, h, _ in G)] if G else []


if __name__ == '__main__':
    for D in sys.argv[1:]:
        fs = sorted(glob.glob(os.path.join(os.path.expanduser(D), 'res', 'r*.json')))
        print(D, len(fs), '鞍', '＋%d頭' % tasu([json.load(open(f)) for f in fs]))
