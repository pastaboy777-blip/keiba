#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""隊列図の精度を、その日1日だけで測る。

  python3 zu_kensho.py <カードjson> <結果ディレクトリ> --ven 浦和 [--half] [--cy 調教json]

  開催ぶんまとめて「どの条件でずれが大きいか」と「口の効き目」を出すのは `--joken`（KUCHI の★★）
  python3 zu_kensho.py --joken --ven 船橋 --day <card.json> <結果dir> [--day ... ...]

なぜ道具にしたか（2026-11-27）:
  毎日その場で python を書いて測っていたら、**図が描いている値と別の値を測る事故**を
  起こした。直線の図は `pos`（CHOKU=True のときの直近重みづけ）で並ぶのに、
  手書きでは `pos4`（中央値）を読んでいて、11/25 の「直線の先頭的中 1/12」は誤り
  （正しくは 5/12）。**図と同じ関数から値を取る**ことをコードで固定する。
  CLAUDE.md ルール77（自己改善）の①そのもの。

出すもの（その日だけ。★★★ 最優先 ── 過去開催とは並べない）:
  ① 4角／最初の角の相対位置 → 3着内率
  ② 位置 × 当日の上がり
  ③ 押し上げ（最初の角 − 4角）
  ④ 枠
  ⑤ ペース（前3F・勝ち時計 を その距離・その馬場の水準とくらべる）
  ⑥ **図の精度** … 1枚目／直線それぞれの先頭的中・上位2頭・位置のずれ
  ⑦ 図で隣どうしの2頭が3着内だった鞍（CLAUDE.md ルール76）
  ⑧ 1番人気
  ⑨ **残り600mでの差** と **後3F−前3Fのペース3分類**（2026-11-28 に取り込んだ。nokori の★）
  ★ `--half` を付けると **前半と後半に割って出す**。
    2026-11-27 は10鞍まで前有利だったのに **11R・12Rで後ろから決まり**、
    10鞍ぶんの傾向をそのまま最終に当てたのがこの日いちばんの失点だった。

結果ディレクトリは `kekka.py --json` が吐いた `r01.json` … `r12.json` を置いた場所。
カードjsonは `syutuba.py` が吐いたもの（人気が空なら結果ページの人気で埋める）。
"""
import sys, os, json, glob, collections, itertools, contextlib
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tenkai as T
import tenkai_zu as TZ

BK = [(0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)]

# ★★ 2026-12-18、**同着（括弧）を平たく数えていたのを直した**（CLAUDE.md ルール170）。
#   旧に戻す口は `--kado-old`。
KADO_OLD = '--kado-old' in sys.argv


def kado_rank(sq):
    """コーナーの並び（`kekka.py` の `seq()` が作るグループ列）→ `{馬番: 順位}`。

    **括弧の中は同位**で、次のグループは同位の頭数ぶん飛ばす（標準の競技順位）。
    `(7,9),4` なら **7:1 / 9:1 / 4:3**。`kekka.py` の `pos_of()` と同じ数え方で、
    結果jsonの `c1` / `c4` も当日捕捉（`tsuka_data.jsonl`）もこちらに揃っている。

    ★★ 2026-12-18 まで、このファイルだけが**括弧を平たく数えていた**
      （`{u: i+1 for i, u in enumerate(平らにした列)}`。`(7,9),4` を 7:1 / 9:**2** / 4:3）。
      12/14 川崎の1R〜3R（27頭）で突き合わせると**同位版が27/27・平たい版は17/27**
      （CLAUDE.md ルール170）。**4角は同着がほとんど無いので値はほぼ動かず、
      動くのは「最初の角」の表のほう。**
    ★ 旧の数え方に戻す口は **`--kado-old`**。
    """
    out, p = {}, 1
    for g in sq:
        for i, u in enumerate(g):
            out[u] = (p + i) if KADO_OLD else p
        p += len(g)
    return out


def rel(x, n):
    return None if (x is None or n < 2) else (x - 1) / (n - 1)


def rows_of(card, R, ven, choku):
    """**図が描いている値**をそのまま取る。`pos` が図の横位置を決めている値。"""
    TZ.CHOKU = choku
    try:
        return [TZ.row_of(h, card[str(R)]['dist'], {}, ven) for h in card[str(R)]['horses']]
    finally:
        TZ.CHOKU = False


def zu_meas(card, rs, R, ven, choku):
    """**1鞍ぶん、図の並びと実際の通過順を突き合わせる**。`run()` と `joken()` の共通の口。

    返すのは `(図の並び, 実際の列, 相対位置の辞書)`。
      図の並び … `rows_of()`（＝`TZ.row_of()`）の `pos` で並べたもの。**図の横位置そのもの**
      実際の列 … 結果jsonの `corner` の、1枚目なら**最初の**角・直線なら**最後の**角のグループ列
      相対位置 … `(順位-1)/(頭数-1)`（先頭0・最後方1）。**順位は括弧＝同位**（`kado_rank()`）

    ★ 2026-12-11 に `run()` の中から切り出した。**数え方を2つ持たないため**
      ── `joken()` が別の数え方を書くと、ルール106（図と別の値を測る事故）を
      こんどは検証スクリプトの中で繰り返すことになる。
      切り出しただけで式は1つも変えていない（`--joken` を付けないときの出力はバイト単位で同じ）。"""
    d = rs[R]
    if not d.get('corner'):
        return None
    pp = sorted([r for r in rows_of(card, R, ven, choku) if r.get('pos') is not None],
                key=lambda r: r['pos'])
    if len(pp) < 2:
        return None
    gs = d['corner'][-1 if choku else 0]['seq']
    seq = [u for g in gs for u in g]
    rk = kado_rank(gs)                       # ★ 括弧＝同位（ルール170）。旧は `--kado-old`
    return pp, seq, {u: (rk[u] - 1) / (len(seq) - 1) for u in seq}


def load(resdir):
    out = {}
    for p in sorted(glob.glob(os.path.join(resdir, 'r*.json'))):
        d = json.load(open(p))
        if any(v.get('chaku') for v in d['horses'].values()):
            out[d['R']] = d
    return out


def bars(title, pairs):
    print('  %s' % title)
    for (a, b), (n, k) in pairs:
        print('    %.1f-%.1f  %5.1f%%  (%d頭中%d)' % (a, b, 100 * k / n if n else 0, n, k))


BN = [(0, 1 / 3, '前'), (1 / 3, 2 / 3, '中'), (2 / 3, 1.01, '後')]

# ★ 調教の総評の言葉（2026-11-27 に足した）。**この2つの並びはこちらが手で作ったもの**で、
#   競馬ブックが定めた分類ではない。浦和3日391頭で当てはめた結果が下のとおりだったので
#   残してあるが、**言葉を増やすほど当てはめが良くなる性質のもの**なので、
#   これを根拠に図や印を変えてはいけない（ルール77④・ルール31★）。
#
#     全頭      良い言葉33.3%(93) ／ 悪い言葉20.0%(55) ／ どちらでもない24.6%(268)
#     前3分の1   良い **58.8%**(34中20) ／ 悪い35.7%(14中5) ／ 帯だけ44.3%
#     中3分の1   良い20.0%(20) ／ 悪い **31.2%**(16) ← **逆転する**
#     後3分の1   良い12.1%(33) ／ 悪い4.2%(24)
#
#   **矢印（↗）は効かない。** 浦和3日は ↗19.2%(26頭) 対 →24.9%(365頭) で↗のほうが低く、
#   前の帯の中でも ↗30.0%(10頭) 対 →45.5%(121頭)。11/16 大井（ルール53）の
#   21.4% 対 25.4% と**場も開催も違うのに同じ向き**。
CYO_YOI = ('好調', '良化', '上々', '上向', '仕上がり良', '素軽', '気配良', '動き良', '絞れ')
CYO_WARU = ('手控え', '今ひと息', '平凡', '重め', 'フラつ', '物足り', 'ひと息', '案外', 'もう少し')


def cyokyo(card, rs, ven, Rs, CY):
    """調教が、直線の図の帯の上に何か足すか。`--cy <cyokyo.json>` を渡したときだけ出る。"""
    rows = []
    for R in Rs:
        d = rs[R]
        ch = {int(u): v['chaku'] for u, v in d['horses'].items() if v.get('chaku')}
        cyr = CY.get(str(R)) or {}
        if not cyr:
            continue
        z = sorted([r for r in rows_of(card, R, ven, True) if r.get('pos') is not None],
                   key=lambda r: r['pos'])
        N = len(z) or 1
        for i, r in enumerate(z):
            c = ch.get(r['ub'])
            if c is None:
                continue
            k = cyr.get(str(r['ub'])) or {}
            t = k.get('tanpyo') or ''
            fr = i / max(1, N - 1)
            rows.append(dict(in3=c <= 3, ya=k.get('ya'),
                             oi=sum(1 for x in (k.get('runs') or []) if x.get('oikiri')),
                             yoi=any(w in t for w in CYO_YOI),
                             waru=any(w in t for w in CYO_WARU),
                             band='前' if fr < 1 / 3 else ('中' if fr < 2 / 3 else '後')))
    if not rows:
        return

    def pr(nm, g):
        if g:
            print('    %-20s %5.1f%%  (%3d頭中%2d)' % (
                nm, 100 * sum(x['in3'] for x in g) / len(g), len(g), sum(x['in3'] for x in g)))

    print('  ■ 調教（のべ%d頭）  ★矢印は効かない・言葉のほうを見る（CYO_YOI の★）' % len(rows))
    for y in ('↗', '→', '↓'):
        pr('矢印 %s' % y, [r for r in rows if r['ya'] == y])
    pr('追い切り0本', [r for r in rows if r['oi'] == 0])
    pr('追い切り1本以上', [r for r in rows if r['oi'] >= 1])
    for b in ('前', '中', '後'):
        g = [r for r in rows if r['band'] == b]
        pr('%s3分の1 ぜんぶ' % b, g)
        pr('  %s × 良い言葉' % b, [r for r in g if r['yoi']])
        pr('  %s × 悪い言葉' % b, [r for r in g if r['waru']])


def erabu(card, rs, ven, Rs):
    """**どちらの図のどこから3着内が出たか**（＝印をどの図で選ぶか）。

    ★ 2026-11-27 に足した。浦和4日（46鞍）で測ったら、**直線の図のほうが桁ちがいに割れた**。

        前の3分の1   1枚目 36.5%  ／ 直線 **43.5%**
        後ろの3分の1 1枚目 17.2%  ／ 直線 **10.2%**
        開き         1枚目 19.3pt ／ 直線 **33.3pt**

      上位2頭は 直線 58.7% / 55.6%（勝率26.1% / 24.4%）に対し 1枚目 50.0% / 34.8%。
      **直線の上位2頭のどちらかが3着内 39/46鞍＝84.8%、勝ち馬が入ったのが50.0%。**
      さらに CLAUDE.md ルール66 では「前の帯と中の帯は分けない」だったが、
      **直線の図だと分かれる**（前×終い3位以内 57.1% 対 中×終い3位以内 20.5%）。
      ルール66は1枚目の帯で測った話なので、取り消さずに**図ごとに分ける**。"""
    cnt = {k: collections.Counter() for k in 'sz'}
    hit = {k: collections.Counter() for k in 'sz'}
    rk = {k: collections.Counter() for k in 'sz'}
    rh = {k: collections.Counter() for k in 'sz'}
    rw = {k: collections.Counter() for k in 'sz'}
    cc = collections.Counter(); chh = collections.Counter()
    t2 = [0, 0, 0, 0]
    for R in Rs:
        d = rs[R]
        ch = {int(u): v['chaku'] for u, v in d['horses'].items() if v.get('chaku')}
        o = {}
        for k, cho in (('s', False), ('z', True)):
            o[k] = sorted([r for r in rows_of(card, R, ven, cho) if r.get('pos') is not None],
                          key=lambda r: r['pos'])
        if len(o['z']) < 4:
            continue
        for k in 'sz':
            N = len(o[k])
            for i, r in enumerate(o[k]):
                c = ch.get(r['ub'])
                if c is None:
                    continue
                for a, b, nm in BN:
                    if a <= i / (N - 1) < b:
                        cnt[k][nm] += 1; hit[k][nm] += c <= 3
                        break
                if i < 3:
                    rk[k][i] += 1; rh[k][i] += c <= 3; rw[k][i] += c == 1
        ed = sorted([r for r in o['z'] if r.get('l') is not None], key=lambda r: r['l'])
        er = {r['ub']: i + 1 for i, r in enumerate(ed)}
        N = len(o['z'])
        for i, r in enumerate(o['z']):
            c = ch.get(r['ub'])
            if c is None:
                continue
            bd = next(nm for a, b, nm in BN if a <= i / (N - 1) < b)
            sm = '終い3位以内' if er.get(r['ub'], 99) <= 3 else '札なし'
            cc[(bd, sm)] += 1; chh[(bd, sm)] += c <= 3
        tt = [r['ub'] for r in o['z'][:2]]
        g = [u for u in tt if ch.get(u, 99) <= 3]
        t2[0] += 1; t2[1] += len(g) == 2; t2[2] += len(g) >= 1
        t2[3] += any(ch.get(u) == 1 for u in tt)
    if not t2[0]:
        return
    print('  ■ 図の位置 → 3着内率（印をどちらの図で選ぶか）')
    print('              1枚目（最初の角）        直線の図（4角）')
    for _, _, nm in BN:
        if cnt['s'][nm] and cnt['z'][nm]:
            print('    %s3分の1  %5.1f%% (%3d頭中%2d)     %5.1f%% (%3d頭中%2d)' % (
                nm, 100 * hit['s'][nm] / cnt['s'][nm], cnt['s'][nm], hit['s'][nm],
                100 * hit['z'][nm] / cnt['z'][nm], cnt['z'][nm], hit['z'][nm]))
    for i in range(3):
        if rk['s'][i] and rk['z'][i]:
            print('    %d番目    %5.1f%% / 勝%4.1f%%          %5.1f%% / 勝%4.1f%%' % (
                i + 1, 100 * rh['s'][i] / rk['s'][i], 100 * rw['s'][i] / rk['s'][i],
                100 * rh['z'][i] / rk['z'][i], 100 * rw['z'][i] / rk['z'][i]))
    print('  ■ 直線の図の位置 × 終いの札')
    for bd in ('前', '中', '後'):
        for sm in ('終い3位以内', '札なし'):
            if cc[(bd, sm)]:
                print('    %s3分の1 × %-10s %5.1f%%  (%3d頭中%2d)' % (
                    bd, sm, 100 * chh[(bd, sm)] / cc[(bd, sm)], cc[(bd, sm)], chh[(bd, sm)]))
    print('  ■ 直線の図の上位2頭（%d鞍）  どちらかが3着内 %d鞍 %.1f%% ／ 勝ち馬 %d鞍 %.1f%% ／ 2頭とも %d鞍' % (
        t2[0], t2[2], 100 * t2[2] / t2[0], t2[3], 100 * t2[3] / t2[0], t2[1]))


LAP_OLD = '--lap-old' in __import__('sys').argv   # 2026-12-04 以前の1000mの割り方に戻す


def nokori(rs, Rs):
    """**残り600mでの差** と **後3F−前3Fのペース3分類**。

    2026-11-28、ユーザーが別スレッドで作った「11/27 浦和 全12R 好走理由の解析」
    （`notes/live/20261127_urawa_kousou.md`）から取り込んだ2つの物差し。
    ユーザーの言葉 ──「取り込んで！」「**これを次の開催に活かすよ**」。

      残り600mでの差 = （走破 − 上がり3F） − その鞍の最小値
        ＝ 残り600m地点で先頭から何秒後ろにいたか。
        元の解析は「逃げ馬がそのまま先頭」とみなしているが、ここは
        **最小値（実際にいちばん早くその地点を通った馬）**を0に置く。同じ量になる。

      ペース = 後3F − 前3F（800mは 後半400m − 前半400m）。
        **+1.5以上をハイ、−0.5以下をスロー**、あいだをミドル。
        ★ ルール30の「前半3F−後半3F」と**符号が逆**。こちらは**プラスが大きいほど前半が速い**。
          ルール37の「前3F 対 前3Fの水準」とも別の量。**3つを混ぜない。**

    11/27 浦和で元の解析が読み取ったこと（次の開催で確かめる）
      - ミドル以下では前が止まらない（1R・3R・7R・8R・10R は逃げ馬か2番手が勝ち）
      - ハイで逃げが残ったのは3鞍だけ（力上位の2R と、テンの速さがそのままの800m 5R・6R）
      - **1400m以上でハイになると差しが届く**（9R・11R・12R の勝ち馬は
        残り600mで先頭から1.0〜1.5秒後ろ＋上がりメンバー最速か2位）
    """
    PB = [(-9, -0.5, 'スロー'), (-0.5, 1.5, 'ミドル'), (1.5, 99, 'ハイ')]
    NB = [(0, .5, '0.0-0.5'), (.5, 1.0, '0.5-1.0'), (1.0, 1.5, '1.0-1.5'),
          (1.5, 2.5, '1.5-2.5'), (2.5, 99, '2.5以上')]
    cn = collections.Counter(); chh = collections.Counter()
    xc = collections.Counter(); xh = collections.Counter()
    pl = []
    for R in Rs:
        d = rs[R]
        hs = [v for v in d['horses'].values() if v.get('chaku') and v.get('t') and v.get('agari')]
        if len(hs) < 4:
            continue
        base = min(v['t'] - v['agari'] for v in hs)
        ag = sorted(hs, key=lambda v: v['agari'])
        ar = {v['ub']: i + 1 for i, v in enumerate(ag)}
        lap = d.get('lap') or []
        pc = None
        # ★ 2026-12-04、**1000m（ラップ5本）が壊れていた**。
        #   半分で割ると「後半3F − 前半**2F**」になり、長さの違うものを引いていた
        #   （12/4 大井1R は 36.5 − 24.0 = +12.5。正しくは前3F 36.1・後3F 36.5 で **+0.4**）。
        #   harvest の 大井1000m 中央値 +13.20（9鞍）も同じ経路で焼かれている。
        #   **半分割りは 800m（4本）だけ**にして、5本以上は下の一般の式に落とす。
        #   旧に戻す口は `--lap-old`。
        if d['dist'] <= 1000 and len(lap) == 4 or (LAP_OLD and d['dist'] <= 1000 and len(lap) >= 4):
            pc = round(sum(lap[len(lap) // 2:]) - sum(lap[:len(lap) // 2]), 1)
        elif len(lap) >= 5:
            f3 = sum(lap[1:4]) if lap[0] < 8 else sum(lap[:3])
            pc = round(sum(lap[-3:]) - f3, 1)
        nm = next((n for a, b, n in PB if pc is not None and a <= pc < b), None)
        w = min(hs, key=lambda v: v['chaku'])
        if nm:
            pl.append((R, d['dist'], nm, pc, w['ub'], w.get('c4'),
                       round((w['t'] - w['agari']) - base, 1), ar.get(w['ub'])))
        for v in hs:
            z = (v['t'] - v['agari']) - base
            bd = next(n for a, b, n in NB if a <= z < b)
            cn[bd] += 1; chh[bd] += v['chaku'] <= 3
            if nm:
                k = (nm, '差1.0秒以上' if z >= 1.0 else '差1.0秒未満')
                xc[k] += 1; xh[k] += v['chaku'] <= 3
    if not cn:
        return
    print('  ■ 残り600mでの差 → 3着内率（取り込んだ物差し・nokori の★）')
    for _, _, n in [(0, 0, x[2]) for x in NB]:
        if cn[n]:
            print('    %-8s %5.1f%%  (%3d頭中%2d)' % (n, 100 * chh[n] / cn[n], cn[n], chh[n]))
    if xc:
        print('  ■ ペース（後3F−前3F） × 残り600mでの差')
        for nm in ('スロー', 'ミドル', 'ハイ'):
            for z in ('差1.0秒未満', '差1.0秒以上'):
                k = (nm, z)
                if xc[k]:
                    print('    %-5s × %-10s %5.1f%%  (%3d頭中%2d)' % (
                        nm, z, 100 * xh[k] / xc[k], xc[k], xh[k]))
    if pl:
        print('  ■ 鞍ごと（勝ち馬）')
        for R, ds, nm, pc, ub, c4, z, a in pl:
            print('    %2dR %5dm %-4s(%+.1f)  勝ち %2d番  4角%s  残り600m %+.1f秒  上がり%s位'
                  % (R, ds, nm, pc, ub, c4 if c4 else '-', z, a if a else '-'))


# ★★ 2026-12-11、**`--joken`**。ユーザーの指示 ── 手で python を書いて測るのをやめ、
#   開催ぶんまとめて「**どの条件でずれが大きいか**」と「**口の効き目**」を
#   **毎回同じ手順で**出す。ルール77（自己改善）の①そのもの。
#
#     python3 zu_kensho.py --joken --ven 船橋 --day <card.json> <結果dir> [--day ... ...]
#
#   出すもの
#     ① **口の総当たり**（1枚目だけ）… 既定 / `--pos-soft β=0.4` / `--no-pos-trim` / 両方。
#        物差しは **先頭的中・上位2頭・位置のずれ** の3つ（ルール143の表と同じ）。
#        あわせて**既定と比べて図の1番目が入れ替わった鞍の一覧**・勝敗・**日ごとの先頭的中**。
#     ② **条件別の位置のずれ**（既定の値で。1枚目と直線の両方）… 距離／図の帯／
#        **今日と同じ地点の合う過去走の本数**／頭数。番手に直した値も添える。
#     ③ **符号つきの偏り**（帯ごと）。プラスなら図が後ろに置きすぎ、マイナスなら前に置きすぎ。
#
#   ★★ **`--c4-bure` / `--c4-saki` は総当たりに入れられない**（CLAUDE.md ルール144）。
#     どちらも効かせているのが `TZ.pos_c4b()` と `tenkai_zu.main()` の中で、
#     **`row_of()` の戻り値には入らない**。ここで `TZ.C4_BURE = True` を立てても
#     結果が1つも動かない（「効かなかった」ではなく「**測っていない**」）。
#     この2つを測るときは `tenkai_zu.py` を口付きで実際に走らせ、出たHTMLから並びを読む。
#   ★ **渡された日の分だけを集計する**（★★★ 最優先 ── 過去の開催に遡って測りに行かない）。
#     回収率・的中率の期間比較や「平均と比べてz=」のような相対化は出さない。
#   ★ 値はすべて `zu_meas()`（＝`TZ.row_of()`）経由（ルール106）。自前で pos を組み直さない。
#
#   ★★ **ずれは「図が馬を置いた横位置」で測る**（＝`i/(n-1)`。`TZ.rankify()` を通した値）。
#     `row_of()` が返す `pos` **そのもの**ではない ── 図は `rankify()` で
#     **pos の順位どおり等間隔**に置き直し、測った値は `pos0` に退避している。
#     つまり `pos` は**図が描いていない値**で、これで測るのはルール106の事故にあたる。
#
#     2026-12-11 に突き合わせたところ、ルール143の表のずれ（既定0.2373／β0.4で0.2327／
#     `--no-pos-trim` 0.2269／両方0.2231）は **4つとも生の `pos` で測った値**だった
#     （船橋48鞍でこの道具と4桁まで一致する）。**図の横位置で測り直すと**
#     **既定0.2310／β0.4で0.2261／`--no-pos-trim` 0.2302／両方0.2249。**
#     先頭的中（12/48・15/48）と上位2頭（22/48・27/48）は**どちらの測り方でも同じ**
#     （順番は `rankify()` で変わらないため）。
#     ★ **結論が1つ変わる** ── `--no-pos-trim` 単独のずれは、生の pos では −0.0104 の改善だが
#       **図の横位置では −0.0008＝実質動かない**。両方（β0.4つき）は
#       どちらの測り方でも改善する（−0.0142／−0.0061）。
#     ★ ルール145の条件別のずれ（船橋1500m 0.2881・中の帯 0.2593・合う走1本 0.2609）は、
#       頭数（75頭・81頭）は一致するが**値はどの測り方からも出てこない**
#       （1500mは 生pool 0.2774／生の鞍平均 0.2796／図の横位置 0.2659）。
#       別の使い捨てスクリプトの値なので、**これからはこの道具の数字を使う。**
KUCHI = [('既定', True, False), ('--pos-soft β=0.4', True, True),
         ('--no-pos-trim', False, False), ('両方', False, True)]
SOFT_B = 0.4
AU = [(0, '0本（★代用）'), (1, '1本'), (2, '2本'), (3, '3本以上')]
TOSU = [(0, 10, '10頭以下'), (11, 12, '11-12頭'), (13, 99, '13頭以上')]


@contextlib.contextmanager
def kuchi(trim, soft, b=SOFT_B):
    """口を `TZ` のモジュール変数に立てて `row_of()` を呼び直す。**抜けるとき必ず元に戻す。**"""
    o = (TZ.POS_TRIM, TZ.POS_SOFT, TZ.POS_SOFT_B)
    TZ.POS_TRIM, TZ.POS_SOFT, TZ.POS_SOFT_B = trim, soft, b
    try:
        yield
    finally:
        TZ.POS_TRIM, TZ.POS_SOFT, TZ.POS_SOFT_B = o


def au_n(card, R, ven, ub):
    """その馬の「**今日と同じ地点の合う過去走**」の本数。

    ★ `row_of()` の `runs` は **持ち走の合計**で、これではない（ルール142）。
      12/8 の準備でこれを取り違えて一覧を誤って報告した。数えるのは `ncor()` の一致。"""
    nt = TZ.ncor(ven, card[str(R)]['dist'])
    if not nt:
        return None
    h = next((x for x in card[str(R)]['horses'] if x['ub'] == ub), None)
    return sum(1 for p in ((h or {}).get('past') or [])
               if TZ.ncor(p.get('venue'), p.get('dist'), p.get('tsuka')) == nt)


def joken_meas(days, ven, trim, soft, choku=False):
    """口を立てて、**渡された全日**を測る。鞍ごとに1件の辞書を返す。"""
    out = []
    with kuchi(trim, soft):
        for lab, card, rs, Rs in days:
            for R in Rs:
                a = zu_meas(card, rs, R, ven, choku)
                if not a:
                    continue
                pp, seq, rl = a
                N = len(pp)
                hs = []
                for i, r in enumerate(pp):
                    if r['ub'] not in rl:
                        continue
                    x = i / (N - 1)
                    hs.append(dict(ub=r['ub'], x=x, jitsu=rl[r['ub']],
                                   err=abs(x - rl[r['ub']]), sgn=x - rl[r['ub']],
                                   band=next(nm for a2, b2, nm in BN if a2 <= x < b2),
                                   au=au_n(card, R, ven, r['ub'])))
                out.append(dict(day=lab, R=R, dist=rs[R]['dist'], n=N,
                                saki=pp[0]['ub'], t2=[r['ub'] for r in pp[:2]],
                                jitsu=seq[0], hs=hs))
    return out


def _ms(m):
    n = len(m)
    h = sum(1 for x in m if x['saki'] == x['jitsu'])
    t = sum(1 for x in m if x['jitsu'] in x['t2'])
    e = [v['err'] for x in m for v in x['hs']]
    return n, h, t, (sum(e) / len(e) if e else 0)


def joken_kuchi(days, ven):
    """① 口の総当たり（1枚目だけ）。"""
    ms = [(nm, joken_meas(days, ven, tr, sf)) for nm, tr, sf in KUCHI]
    n = len(ms[0][1])
    print('■ ① 口の総当たり（1枚目・%d鞍）' % n)
    print('    %-20s %-12s %-12s %s' % ('口', '先頭的中', '上位2頭', 'ずれ'))
    for nm, m in ms:
        k, h, t, e = _ms(m)
        print('    %-20s %2d/%-2d %5.1f%%  %2d/%-2d %5.1f%%  %.4f' % (
            nm, h, k, 100 * h / k if k else 0, t, k, 100 * t / k if k else 0, e))
    base = {(x['day'], x['R']): x for x in ms[0][1]}
    for nm, m in ms[1:]:
        ch = [(base[(x['day'], x['R'])], x) for x in m
              if (x['day'], x['R']) in base and base[(x['day'], x['R'])]['saki'] != x['saki']]
        w = sum(1 for b, x in ch if x['saki'] == x['jitsu'] and b['saki'] != b['jitsu'])
        l = sum(1 for b, x in ch if b['saki'] == b['jitsu'] and x['saki'] != x['jitsu'])
        print('  ◆ 既定 → %s … 図の1番目が入れ替わった鞍 %d鞍（先頭的中 %d勝%d敗）' % (
            nm, len(ch), w, l))
        for b, x in ch:
            print('    %-5s %2dR %4dm  1番目 %2d→%2d  実際の1番手 %2d  %s→%s' % (
                x['day'], x['R'], x['dist'], b['saki'], x['saki'], x['jitsu'],
                '○' if b['saki'] == b['jitsu'] else '×',
                '○' if x['saki'] == x['jitsu'] else '×'))
    print('  ◆ 日ごとの先頭的中')
    print('    %-6s %s' % ('日', '  '.join('%-14s' % nm for nm, _, _ in KUCHI)))
    for lab, _c, _r, _R in days:
        cl = []
        for nm, m in ms:
            g = [x for x in m if x['day'] == lab]
            cl.append('%2d/%-2d        ' % (sum(1 for x in g if x['saki'] == x['jitsu']), len(g)))
        print('    %-6s %s' % (lab, '  '.join(cl)))


def joken_cond(days, ven):
    """② 条件別の位置のずれ（**既定の値で**。1枚目と直線の両方）と ③ 符号つきの偏り。"""
    tr, sf = KUCHI[0][1], KUCHI[0][2]
    for cho, nm in ((False, '1枚目（最初の角）'), (True, '直線の図（4角）')):
        m = joken_meas(days, ven, tr, sf, cho)
        hs = [dict(v, dist=x['dist'], n=x['n']) for x in m for v in x['hs']]
        if not hs:
            continue
        print('■ ② 条件別の位置のずれ … %s（%d鞍・のべ%d頭）  ぜんぶ ずれ %.4f  番手 %.2f' % (
            nm, len(m), len(hs), sum(v['err'] for v in hs) / len(hs),
            sum(v['err'] * (v['n'] - 1) for v in hs) / len(hs)))

        def pr(ttl, gs):
            print('    %s' % ttl)
            for k, g in gs:
                if not g:
                    continue
                e = sum(v['err'] for v in g) / len(g)
                b = sum(v['err'] * (v['n'] - 1) for v in g) / len(g)
                print('      %-14s %4d頭  ずれ %.4f  番手 %.2f' % (k, len(g), e, b))

        pr('距離', [('%dm' % d, [v for v in hs if v['dist'] == d])
                    for d in sorted({v['dist'] for v in hs})])
        pr('図が置いた帯', [('%s3分の1' % b, [v for v in hs if v['band'] == b])
                            for _a, _b, b in BN])
        pr('合う過去走の本数', [(t, [v for v in hs
                                     if v['au'] is not None and (v['au'] == k if k < 3 else v['au'] >= 3)])
                                for k, t in AU] +
           [('地点が不明', [v for v in hs if v['au'] is None])])
        pr('頭数', [(t, [v for v in hs if a <= v['n'] <= b]) for a, b, t in TOSU])
        print('    ③ 符号つきの偏り（＋は図が後ろに置きすぎ・−は前に置きすぎ）')
        for _a, _b, b in BN:
            g = [v for v in hs if v['band'] == b]
            if g:
                print('      %s3分の1       %4d頭  %+.4f' % (b, len(g), sum(v['sgn'] for v in g) / len(g)))


def joken(days, ven):
    joken_kuchi(days, ven)
    joken_cond(days, ven)


def run(card, rs, ven, Rs, lab, CY=None):
    if not Rs:
        return
    tot = sum(len([v for v in rs[R]['horses'].values() if v.get('chaku')]) for R in Rs)
    print('\n===== %s … %d鞍・完走のべ%d頭' % (lab, len(Rs), tot))

    c4 = [[0, 0] for _ in BK]
    c1 = [[0, 0] for _ in BK]
    cells = collections.Counter(); hit = collections.Counter()
    gcnt = collections.Counter(); ghit = collections.Counter()
    nw = collections.Counter(); dw = collections.Counter()
    for R in Rs:
        d = rs[R]
        hs = [v for v in d['horses'].values() if v.get('chaku')]
        n = len(hs)
        ag = sorted([v for v in hs if v.get('agari')], key=lambda v: v['agari'])
        ar = {v['ub']: i + 1 for i, v in enumerate(ag)}
        # ★ 括弧＝同位（ルール170）。`(7,9),4` は 7:1 / 9:1 / 4:3。旧は `--kado-old`
        fc = kado_rank(d['corner'][0]['seq']) if d.get('corner') else {}
        for v in hs:
            in3 = v['chaku'] <= 3
            w = v.get('waku')
            if w:
                dw[w] += 1
                nw[w] += in3
            p = rel(v.get('c4'), n)
            p1 = rel(fc.get(v['ub']), n)
            for arr, val in ((c4, p), (c1, p1)):
                if val is None:
                    continue
                for i, (a, b) in enumerate(BK):
                    if a <= val < b:
                        arr[i][0] += 1
                        arr[i][1] += in3
                        break
            if p is not None and ar.get(v['ub']):
                k = ('4角0.2以内' if p < 0.2 else '0.2超',
                     '上がり3位以内' if ar[v['ub']] <= 3 else '上がり4位以下')
                cells[k] += 1
                hit[k] += in3
            if p is not None and p1 is not None:
                kk = '上げた' if p1 - p > .02 else ('変わらず' if p1 - p >= -.02 else '下げた')
                gcnt[kk] += 1
                ghit[kk] += in3

    bars('■ 4角の相対位置 → 3着内率', list(zip(BK, c4)))
    bars('■ 最初に記録された角', list(zip(BK, c1)))
    print('  ■ 位置 × 当日の上がり')
    for k in sorted(cells):
        print('    %-9s × %-11s %5.1f%%  (%d頭中%d)' % (k[0], k[1], 100 * hit[k] / cells[k], cells[k], hit[k]))
    print('  ■ 押し上げ（最初の角 − 4角）')
    for k in ('上げた', '変わらず', '下げた'):
        if gcnt[k]:
            print('    %-6s %5.1f%%  (%d頭中%d)' % (k, 100 * ghit[k] / gcnt[k], gcnt[k], ghit[k]))
    a = sum(nw[w] for w in (1, 2, 3, 4)); b = sum(dw[w] for w in (1, 2, 3, 4))
    c = sum(nw[w] for w in (5, 6, 7, 8)); e = sum(dw[w] for w in (5, 6, 7, 8))
    if b and e:
        print('  ■ 枠  1-4枠 %.1f%% (%d中%d) ／ 5-8枠 %.1f%% (%d中%d)' % (100 * a / b, b, a, 100 * c / e, e, c))

    df = []; dt = []
    for R in Rs:
        d = rs[R]
        lap = d.get('lap') or []
        f3 = (round(sum(lap[1:4]), 1) if (len(lap) >= 4 and lap[0] < 8)
              else (round(sum(lap[:3]), 1) if len(lap) >= 3 else None))
        s = T.sui(ven, d['dist'], d.get('baba'))
        w = min((v['t'] for v in d['horses'].values() if v.get('t')), default=None)
        if f3 and s and s.get('f3'):
            df.append(f3 - s['f3'])
        if w and s and s.get('t'):
            dt.append(w - s['t'])
    if df:
        print('  ■ ペース  前3F 対水準 中央値 %+.2f（速いほう %d/%d）／ 勝ち時計 %+.2f（%d/%d）' % (
            st.median(df), sum(1 for x in df if x < 0), len(df),
            st.median(dt), sum(1 for x in dt if x < 0), len(dt)))

    # ── 図の精度。**図と同じ関数から値を取る**（この取り違えで一度まちがえた）
    h1 = h2 = t1 = n2 = ton = tonz = 0
    e1 = []; e2 = []
    detail = []
    for R in Rs:
        d = rs[R]
        a1 = zu_meas(card, rs, R, ven, False)
        a4 = zu_meas(card, rs, R, ven, True)
        if not a1 or not a4:
            continue
        p1, f, r1 = a1
        p4, l, r4 = a4
        n2 += 1
        ok1 = p1[0]['ub'] == f[0]; ok2 = p4[0]['ub'] == l[0]
        h1 += ok1; h2 += ok2
        t1 += f[0] in (p1[0]['ub'], p1[1]['ub'])
        for i, r in enumerate(p1):
            if r['ub'] in r1:
                e1.append(abs(i / (len(p1) - 1) - r1[r['ub']]))
        for i, r in enumerate(p4):
            if r['ub'] in r4:
                e2.append(abs(i / (len(p4) - 1) - r4[r['ub']]))
        # ★ 隣どうし（ルール76）は**2枚それぞれ**で数える。
        #   2026-11-27 に浦和4日で数えたら **直線 30/46＝65.2% 対 1枚目 50.0%** で、
        #   4日とも直線が上（8/10・8/12・6/12・8/12）。1枚目だけ出していたので取り違えていた。
        in3 = {int(u) for u, v in d['horses'].items() if v.get('chaku') and v['chaku'] <= 3}
        ads = []
        for pp in (p1, p4):
            idx = {r['ub']: i for i, r in enumerate(pp)}
            ads.append([(x, y) for x, y in itertools.combinations(in3, 2)
                        if x in idx and y in idx and abs(idx[x] - idx[y]) == 1])
        ton += bool(ads[0]); tonz += bool(ads[1])
        detail.append('%2dR 1枚目 %2d→%2d %s  直線 %2d→%2d %s  隣 1枚目 %-7s 直線 %s' % (
            R, p1[0]['ub'], f[0], '○' if ok1 else '×',
            p4[0]['ub'], l[0], '○' if ok2 else '×',
            ' '.join('%d-%d' % p for p in ads[0]) or 'なし',
            ' '.join('%d-%d' % p for p in ads[1]) or 'なし'))
    if n2:
        print('  ■ 図の精度')
        for x in detail:
            print('    ' + x)
        print('    1枚目の先頭 %d/%d（上位2頭 %d/%d）  ずれ %.4f' % (h1, n2, t1, n2, sum(e1) / len(e1)))
        print('    直線の先頭   %d/%d                ずれ %.4f' % (h2, n2, sum(e2) / len(e2)))
        print('    隣どうしが3着内 … 1枚目 %d/%d鞍 ／ **直線 %d/%d鞍**' % (ton, n2, tonz, n2))

    erabu(card, rs, ven, Rs)
    nokori(rs, Rs)
    if CY:
        cyokyo(card, rs, ven, Rs, CY)

    w1 = i3 = nn = 0
    for R in Rs:
        nin = {h['ub']: h.get('nin') for h in card[str(R)]['horses']}
        f = [v for u, v in rs[R]['horses'].items()
             if (v.get('nin') or nin.get(int(u))) == 1 and v.get('chaku')]
        if f:
            nn += 1
            w1 += f[0]['chaku'] == 1
            i3 += f[0]['chaku'] <= 3
    if nn:
        print('  ■ 1番人気  勝ち%d・3着内%d（%d鞍）' % (w1, i3, nn))


def daylab(rs, Rs, cardp):
    """日の見出し。結果jsonの `date`（2026-12-07）から `12/7` を作る。無ければファイル名。"""
    d = (rs[Rs[0]].get('date') or '') if Rs else ''
    p = d.split('-')
    return '%d/%d' % (int(p[1]), int(p[2])) if len(p) == 3 else os.path.basename(cardp)


def load_day(cardp, resdir):
    card = json.load(open(os.path.expanduser(cardp)))
    rs = load(os.path.expanduser(resdir))
    Rs = sorted(rs)
    return daylab(rs, Rs, cardp), card, rs, Rs


def main():
    a = sys.argv[1:]
    ven = a[a.index('--ven') + 1] if '--ven' in a else '大井'
    # ★ `--joken` は `--day <card> <結果dir>` を**何回でも**取れる（渡された全日をひとまとめに）。
    #   位置引数（card, resdir）での従来の呼び方はそのまま効く。
    dd = [(a[i + 1], a[i + 2]) for i in range(len(a) - 2) if a[i] == '--day']
    if '--joken' in a:
        if not dd:                      # `--joken <card> <結果dir>` の1日だけでも受ける
            pos, i = [], 0
            while i < len(a):
                if a[i] == '--day':
                    i += 3
                elif a[i] in ('--ven', '--cy'):
                    i += 2
                elif a[i].startswith('-'):
                    i += 1
                else:
                    pos.append(a[i]); i += 1
            if len(pos) >= 2:
                dd = [(pos[0], pos[1])]
        days = [load_day(c, r) for c, r in dd]
        days = [d for d in days if d[3]]
        if not days:
            print('--joken には --day <card.json> <結果ディレクトリ> が要る')
            return
        joken(days, ven)
        return
    if len(a) < 2:
        print(__doc__)
        return
    cardp, resdir = a[0], a[1]
    card = json.load(open(os.path.expanduser(cardp)))
    rs = load(os.path.expanduser(resdir))
    Rs = sorted(rs)
    if not Rs:
        print('結果が1鞍も無い'); return
    CY = json.load(open(os.path.expanduser(a[a.index('--cy') + 1]))) if '--cy' in a else None
    run(card, rs, ven, Rs, '1日ぜんぶ', CY)
    if '--half' in a:
        h = len(Rs) // 2
        run(card, rs, ven, Rs[:h], '前半（%dR〜%dR）' % (Rs[0], Rs[h - 1]))
        run(card, rs, ven, Rs[h:], '後半（%dR〜%dR）' % (Rs[h], Rs[-1]))


main()
