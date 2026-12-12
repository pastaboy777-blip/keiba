#!/usr/bin/env python3
"""各馬の位置の曲線 x(t) を1鞍の結果から作る試作（隊列図の「任意の地点」版）。

使い方
    python3 scripts/ana/ichi_curve.py <res.json> <R> [--ven 船橋] [--out out/ichi_curve] [--bashin 0.17]
    python3 scripts/ana/ichi_curve.py out/20261211_funa/res/fun20261211_res.json 11
    python3 scripts/ana/ichi_curve.py out/20261211_funa/res/fun20261211_res.json 9 --out out/ichi_curve

    入力  harvest 形式の結果 json（{"R": {"dist","lap","corner_raw","rows":[{ub,chaku,t,agari,...}]}}）と鞍番号。
    出力  <out>/<R>R_curve.csv   … 各馬の x(t)（0.5秒きざみ・走った距離 m）
          <out>/<R>R_anchor.txt  … 置いた点（地点ごとの先頭との秒差）・区間速度・確かめ（4角の並び／ゴールの並び／残り600m）
          <out>/<R>R_snap.html   … 5地点の隊列（静的 SVG）
          <out>/<R>R_anim.html   … スタート→ゴールのアニメーション（SVG＋JS・外部ライブラリなし）
    新しく取りに行くものは無い。json は読むだけ。

考え方
    T_i(d) ＝ 馬 i が地点 d（スタートからの距離 m）を通った時刻。x_i(t) はその逆関数。
    T_i(d) ＝ T_L(d) ＋ g_i(d)。T_L は先頭の曲線（ラップ）、g_i は先頭との秒差。

    実測の点（2つ）
      ゴール      g ＝ 走破タイム − 先頭のゴール時刻（＝ラップの合計＝勝ちタイム）
      残り600m    g ＝（走破 − 上がり3F）− T_L(D−600)
    仮に置く点
      スタート    g ＝ 0（全馬同時に出る）
      角          残り600m より前にある「記録された角」だけ。通過順の群ごとに秒差を積む
                  ( ) 併走＝同じ値 ／ , ＝ 0.5馬身 ／ - ＝ 1.5馬身 ／ = ＝ 4馬身（harvest.py の記号の説明から当てた値）
                  1馬身 ＝ 0.17秒（--bashin）
    点のあいだの g は距離について線形。先頭の T_L も区間内は等速（線形）。
    ただし残り600m→ゴールだけは g(d) ＝ g600 ＋（gゴール − g600）×((d − D+600)/600)^p（既定 p=2＝直線に入ってから差がつく）。
      12/11 船橋12鞍（130頭）で、曲線から逆に出した4角の並びが実際と2つ以上ずれた馬は p=1 で29頭、p=2 で8頭、p=3 で13頭。
      ★ 同じ日の結果で選んだ値（3つから1つ）。--p 1 で距離に比例の形に戻る。
    残り600m より後ろの角（船橋は 3角・4角がここに入る）は**置かない**。曲線から逆に並びを出して実際と突き合わせる（確かめ）。

    コース（船橋。仮定。ゴールから逆向きに測った「記録される地点」）── 下の COURSE を参照。
"""
import argparse
import json
import os
import re
import sys

# ---------------------------------------------------------------- コース（仮定）
# 船橋は外回り1周1400m・内回り1周1250m・最後の直線308m（検索結果の記述。出典は報告に書く）。
# 角の長さ・向正面の長さは公表値が手に入らなかったので、
#   「ホームの直線＝向正面の直線、カーブ2つは同じ長さ」とし、
#   ホームの直線＝308m（4角出口→ゴール）＋ゴール→1角入口 30m＝338m（内）／360m（外）と置いた。
#   通過順の「角」は、カーブを2つに割った半分ずつの真ん中で記録されると仮定。
# どの距離をどちらで走るかは、記録される角の並び（CLAUDE.md ルール102）と周長の割り算が合う方に当てた
#   1000m・1200m … 内回り（1200m は2角奥のポケットから、1000m は向正面から）
#   1500m・1600m・1700m・1800m・2200m・2400m … 外回り（1700m ＝ 1400＋300 でスタンド前の直線から）
def _oval(lap, straight_home, final=308.0):
    c = (lap - 2 * straight_home) / 2.0          # カーブ1つの長さ
    back0 = final + c                            # 向正面の終わり（3角入口）
    back1 = back0 + straight_home                # 向正面の始まり（2角出口）
    return {'lap': lap, 'curve': c, 'straight': straight_home,
            # ゴールから逆向きに測った、各角の記録地点
            'pts': {'4': final + 0.25 * c, '3': final + 0.75 * c,
                    '2': back1 + 0.25 * c, '1': back1 + 0.75 * c}}

COURSE = {
    '船橋': {'inner': _oval(1250.0, 338.0), 'outer': _oval(1400.0, 360.0),
             'use': lambda D: 'inner' if D <= 1200 else 'outer'},
}

BASHIN_M = 2.4          # 1馬身の長さ（m）。図の横軸を m にするときだけ使う
SEP_BASHIN = {',': 0.5, '-': 1.5, '=': 4.0, '': 0.5}


# ---------------------------------------------------------------- 材料
def parse_corner(raw):
    """'10,(11,6,7),1-(4,3)=9' → [(順位の群番号, 先頭からの馬身, [馬番(内→外)])]"""
    out, acc, k = [], 0.0, 0
    sep = None
    for m in re.finditer(r"\(([^)]*)\)|(\d+)|([,\-=])", raw):
        if m.group(3):
            sep = m.group(3)
            continue
        ubs = [int(x) for x in re.findall(r"\d+", m.group(1))] if m.group(1) is not None else [int(m.group(2))]
        if out:
            acc += SEP_BASHIN.get(sep or ',', 0.5)
        k += 1
        out.append((k, acc, ubs))
        sep = None
    return out


def leader_curve(D, lap):
    """先頭の (距離, 時刻) の折れ線。最初の区間は端数（D − 200×(n−1)）。"""
    n = len(lap)
    first = D - 200 * (n - 1)
    ds, ts = [0.0], [0.0]
    d, t = 0.0, 0.0
    for i, s in enumerate(lap):
        d += first if i == 0 else 200
        t += s
        ds.append(d)
        ts.append(t)
    return ds, ts


def interp(x, xs, ys):
    if x <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            a = (x - xs[i - 1]) / (xs[i] - xs[i - 1]) if xs[i] != xs[i - 1] else 0
            return ys[i - 1] + a * (ys[i] - ys[i - 1])
    return ys[-1]


def corner_dist(ven, D, keys):
    """記録された角（keys の並び）→ スタートからの距離。周回のうち、D より手前で最後に通るもの。"""
    cs = COURSE[ven]
    c = cs[cs['use'](D)]
    out = {}
    for k in keys:
        g = c['pts'].get(k)
        if g is None:
            continue
        # ゴールから g（＋周回）手前。D より手前で、スタートから最も遠い＝最後の通過
        cands = [D - (g + j * c['lap']) for j in range(4) if D - (g + j * c['lap']) > 0]
        if cands:
            out[k] = min(cands, key=lambda s: abs(s - (D - g)))
    return out, c


# ---------------------------------------------------------------- 本体
def build(race, ven, bashin):
    D = race['dist']
    lap = race['lap']
    LD, LT = leader_curve(D, lap)
    if abs(LD[-1] - D) > 1e-6:
        raise SystemExit('ラップと距離が合わない')
    TL = lambda d: interp(d, LD, LT)
    TLD = LT[-1]
    d600 = D - 600.0
    raw = race.get('corner_raw') or {}
    keys = list(raw.keys())
    cdist, course = corner_dist(ven, D, keys)

    rows = [r for r in race['rows'] if r.get('t')]
    horses = {}
    for r in rows:
        horses[r['ub']] = dict(r=r, pts=[(0.0, 0.0, 'スタート(仮)')])

    # 角（残り600m より前のものだけ置く）
    placed, checked = [], []
    for k in keys:
        if k not in cdist:
            continue
        dk = cdist[k]
        if dk < d600 - 1e-6:
            placed.append(k)
            for grp, bs, ubs in parse_corner(raw[k]):
                for ub in ubs:
                    if ub in horses:
                        horses[ub]['pts'].append((dk, bs * bashin, '%s角(仮)' % k))
        else:
            checked.append(k)
    # 実測：残り600m・ゴール
    for ub, h in horses.items():
        r = h['r']
        if r.get('agari'):
            h['g600'] = (r['t'] - r['agari']) - TL(d600)
            h['pts'].append((d600, h['g600'], '残り600m(実測)'))
        else:
            h['g600'] = None
        h['pts'].append((float(D), r['t'] - TLD, 'ゴール(実測)'))
        h['pts'].sort()
        h['gd'] = [p[0] for p in h['pts']]
        h['gg'] = [p[1] for p in h['pts']]
    return dict(D=D, lap=lap, LD=LD, LT=LT, TL=TL, d600=d600, cdist=cdist, course=course,
                placed=placed, checked=checked, horses=horses, raw=raw)


def T_of(M, ub, d):
    h = M['horses'][ub]
    p = M.get('p', 1.0)
    if p != 1.0 and h.get('g600') is not None and d > M['d600']:
        # 最後の600mの秒差の変化を後ろ寄せにする（p>1 で直線に入ってから差がつく形）
        gD = h['gg'][-1]
        a = (d - M['d600']) / (M['D'] - M['d600'])
        return M['TL'](d) + h['g600'] + (gD - h['g600']) * a ** p
    return M['TL'](d) + interp(d, h['gd'], h['gg'])


def x_of(M, ub, t, step=1.0):
    """時刻 t での走った距離（T の逆関数。1m きざみの表から線形補間）"""
    h = M['horses'][ub]
    if 'tab' not in h:
        ds = [i * step for i in range(int(M['D'] / step) + 1)]
        if ds[-1] < M['D']:
            ds.append(float(M['D']))
        h['tab'] = (ds, [T_of(M, ub, d) for d in ds])
    ds, ts = h['tab']
    if t >= ts[-1]:
        return float(M['D'])
    return interp(t, ts, ds)


def ranks_at(M, d):
    """地点 d を通った時刻の早い順（同時は同順位）"""
    ts = {ub: T_of(M, ub, d) for ub in M['horses']}
    order = sorted(ts, key=lambda u: ts[u])
    rk, prev, out = 0, None, {}
    for i, u in enumerate(order):
        if prev is None or ts[u] - prev > 1e-6:
            rk = i + 1
        out[u] = rk
        prev = ts[u]
    return out, ts


def check(M, race, bashin):
    lines = []
    W = lines.append
    horses = M['horses']
    names = {ub: h['r']['name'] for ub, h in horses.items()}
    # 4角（と残り600m より後ろの角）の並び
    for k in M['checked']:
        dk = M['cdist'][k]
        grp = parse_corner(M['raw'][k])
        act = {}
        actb = {}
        pos = 0
        for g, bs, ubs in grp:
            for ub in ubs:
                act[ub] = pos + 1            # 群の頭の順位（同じ群は同順位）
                actb[ub] = bs
            pos += len(ubs)
        rk, ts = ranks_at(M, dk)
        t0 = min(ts.values())
        W('')
        W('■ %s角（スタートから %.0fm・残り %.0fm。ここは置いていない＝曲線から逆に出した並び）' % (k, dk, M['D'] - dk))
        W('  実際: %s' % M['raw'][k])
        W('  曲線: %s' % ' '.join('%d(%+.2f)' % (u, ts[u] - t0) for u in sorted(ts, key=lambda u: ts[u])))
        W('  馬番 実際順位 曲線順位  実際の差(馬身)  曲線の差(馬身)  判定')
        bad = []
        for ub in sorted(horses, key=lambda u: (act.get(u, 99), rk[u])):
            if ub not in act:
                continue
            # 同じ群の頭数ぶんは許す
            size = sum(1 for v in act.values() if v == act[ub])
            ok = act[ub] - 1 <= rk[ub] - 1 <= act[ub] - 1 + size - 1 + 1
            dd = (ts[ub] - t0) / bashin
            j = '' if abs(rk[ub] - act[ub]) <= max(1, size - 1) else '× 順位が%+d' % (rk[ub] - act[ub])
            if j:
                bad.append(ub)
            W('  %4d %6d %8d %12.1f %14.1f   %s %s' % (ub, act[ub], rk[ub], actb[ub], dd, j, names[ub]))
        W('  合わない馬（順位が2以上ずれる・同じ群は除く）: %s' % (', '.join('%d %s' % (u, names[u]) for u in bad) or 'なし'))
    # ゴール
    rk, ts = ranks_at(M, M['D'])
    W('')
    W('■ ゴールの並び（曲線）と着順')
    bad = [ub for ub, h in horses.items() if rk[ub] != h['r']['chaku']
           and not any(abs(ts[ub] - ts[v]) < 1e-6 and horses[v]['r']['chaku'] == rk[ub] for v in horses)]
    tie = [ub for ub, h in horses.items() if rk[ub] != h['r']['chaku'] and ub not in bad]
    W('  合わない馬: %s' % (', '.join('%d(着%d/曲線%d)' % (u, horses[u]['r']['chaku'], rk[u]) for u in bad) or 'なし'))
    if tie:
        W('  同タイムで着差（ハナ・アタマ等）だけの違い: %s' % ', '.join('%d(着%d/曲線%d)' % (u, horses[u]['r']['chaku'], rk[u]) for u in tie))
    # 残り600m の秒差と、その直後の角（4角）の並びの食い違い
    W('')
    W('■ 残り600m（実測の秒差）と 4角の通過順')
    k4 = '4' if '4' in M['raw'] else (M['checked'][-1] if M['checked'] else None)
    if k4:
        act = {}
        pos = 0
        for g, bs, ubs in parse_corner(M['raw'][k4]):
            for ub in ubs:
                act[ub] = (pos + 1, bs)
            pos += len(ubs)
        g6 = {ub: h['g600'] for ub, h in horses.items() if h['g600'] is not None}
        order = sorted(g6, key=lambda u: g6[u])
        r6 = {}
        for i, u in enumerate(order):
            r6[u] = 1 + sum(1 for v in order if g6[v] < g6[u] - 1e-6)
        W('  馬番 4角順位 4角(馬身) 600m秒差 600m順位 600m(馬身) 上がり  差')
        bad = []
        for ub in sorted(g6, key=lambda u: act.get(u, (99, 0))[0]):
            a, bs = act.get(ub, (None, None))
            if a is None:
                continue
            d = r6[ub] - a
            if abs(d) >= 3:
                bad.append(ub)
            W('  %4d %7d %8.1f %8.2f %8d %9.1f %6.1f  %+d %s' % (ub, a, bs, g6[ub], r6[ub], g6[ub] / bashin,
                                                         horses[ub]['r']['agari'], d, names[ub]))
        W('  4角の順位と残り600mの順位が3以上ちがう馬: %s' % (', '.join('%d %s' % (u, names[u]) for u in bad) or 'なし'))
        spread4 = max(bs for _, (a, bs) in act.items()) if act else 0
        spread6 = (max(g6.values()) - min(g6.values())) / bashin if g6 else 0
        W('  隊列の長さ  4角の通過順の記号から %.1f馬身 ／ 残り600mの実測 %.1f馬身' % (spread4, spread6))
        W('  ★ 走破と上がりは0.1秒単位なので、600mの秒差は1頭ごとに ±0.1秒（約0.6馬身）の丸めを持つ')
    return lines


# ---------------------------------------------------------------- 出力
WAKU_COL = {1: ('#ffffff', '#000'), 2: ('#222222', '#fff'), 3: ('#e33', '#fff'), 4: ('#36c', '#fff'),
            5: ('#ec3', '#000'), 6: ('#3a3', '#fff'), 7: ('#f80', '#000'), 8: ('#f7a', '#000')}


def snap_points(M):
    D = M['D']
    first = min(M['cdist'].values()) if M['cdist'] else None
    first_k = min(M['cdist'], key=M['cdist'].get) if M['cdist'] else None
    pts = [(200.0, 'スタート後200m')]
    if first is not None:
        pts.append((first, '最初の角（%s角・%.0fm）' % (first_k, first)))
    pts += [(D - 600.0, '残り600m（実測）'), (D - 200.0, '残り200m'), (float(D), 'ゴール（実測）')]
    return pts


def pack(xs, prev=None, gap=1.6):
    """横（馬身）が近い馬を段に分ける。prev があれば前の段を優先して保つ"""
    rows = {}
    occ = {}
    for ub in sorted(xs, key=lambda u: xs[u]):
        want = [prev[ub]] if prev and ub in prev else []
        for r in want + list(range(20)):
            if all(abs(xs[ub] - xs[o]) >= gap for o in occ.get(r, [])):
                rows[ub] = r
                occ.setdefault(r, []).append(ub)
                break
    return rows


def write_outputs(M, race, R, ven, out, bashin, chk):
    os.makedirs(out, exist_ok=True)
    horses = M['horses']
    ubs = sorted(horses, key=lambda u: horses[u]['r']['chaku'])
    tmax = max(h['r']['t'] for h in horses.values())
    # CSV
    with open(os.path.join(out, '%dR_curve.csv' % R), 'w', encoding='utf-8') as f:
        f.write('t,' + ','.join('%d' % u for u in ubs) + '\n')
        t = 0.0
        while t <= tmax + 1e-9:
            f.write('%.1f,' % t + ','.join('%.1f' % x_of(M, u, t) for u in ubs) + '\n')
            t += 0.5
    # anchor / 速度 / 確かめ
    L = []
    W = L.append
    W('%s %dR %dm %s  ラップ %s（合計 %.1f）' % (ven, R, M['D'], race.get('baba'), '-'.join('%.1f' % x for x in M['lap']), M['LT'][-1]))
    W('コース: %s回り 1周%.0fm・直線(ホーム)%.0fm・カーブ%.0fm（仮定）' % (
        '内' if M['course']['lap'] < 1300 else '外', M['course']['lap'], M['course']['straight'], M['course']['curve']))
    W('記録された角の地点（スタートから）: %s' % '  '.join('%s角 %.0fm' % (k, v) for k, v in M['cdist'].items()))
    W('置いた角: %s ／ 置かずに確かめる角（残り600mより後ろ）: %s' % (','.join(M['placed']) or 'なし', ','.join(M['checked']) or 'なし'))
    W('最後の600mの秒差の変化の形 p = %.1f（1＝距離に比例）' % M.get('p', 1.0))
    W('1馬身 = %.2f秒（仮定）。通過順の記号 , %.1f馬身 / - %.1f馬身 / = %.1f馬身（仮定）' % (bashin, SEP_BASHIN[','], SEP_BASHIN['-'], SEP_BASHIN['=']))
    W('')
    W('■ 置いた点（先頭との秒差）と区間の平均速度（m/s）')
    for u in ubs:
        h = horses[u]
        r = h['r']
        seg = []
        for (d0, g0, _), (d1, g1, _) in zip(h['pts'], h['pts'][1:]):
            if d1 > d0:
                dt = (M['TL'](d1) + g1) - (M['TL'](d0) + g0)
                seg.append('%.0f-%.0fm %.2f' % (d0, d1, (d1 - d0) / dt))
        W('%2d着 %2d %-10s 走破%.1f 上がり%s  点: %s' % (r['chaku'], u, r['name'], r['t'], r['agari'],
                                                    '  '.join('%s %.0fm %+.2f' % (lab, d, g) for d, g, lab in h['pts'])))
        W('             速度: %s  （最後の600mは実測 600/上がり = %.2f）' % (' | '.join(seg), 600 / r['agari'] if r['agari'] else float('nan')))
    L += chk
    with open(os.path.join(out, '%dR_anchor.txt' % R), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')

    # 静的 HTML（5地点）
    pts = snap_points(M)
    blocks = []
    for d, lab in pts:
        rk, ts = ranks_at(M, d)
        t0 = min(ts.values())
        xs = {u: (ts[u] - t0) / bashin for u in ts}
        rows = pack(xs)
        span = max(12.0, max(xs.values()) + 2)
        Wd, H = 900, 40 + 34 * (max(rows.values()) + 1)
        sx = lambda b: Wd - 40 - b * (Wd - 80) / span
        svg = ['<svg viewBox="0 0 %d %d" width="100%%">' % (Wd, H)]
        for b in range(0, int(span) + 1, 2):
            svg.append('<line x1="%.1f" x2="%.1f" y1="14" y2="%d" class="g"/><text x="%.1f" y="11" class="ax">%d</text>' % (sx(b), sx(b), H - 4, sx(b), b))
        for u, b in xs.items():
            bg, fg = WAKU_COL.get(horses[u]['r']['waku'], ('#999', '#000'))
            y = 34 + 34 * rows[u]
            svg.append('<g><title>%d %s 先頭から %.2f秒 (%.1f馬身)</title><circle cx="%.1f" cy="%d" r="13" fill="%s" stroke="#555"/>'
                       '<text x="%.1f" y="%d" class="n" fill="%s">%d</text></g>' % (u, horses[u]['r']['name'], ts[u] - t0, b, sx(b), y, bg, sx(b), y + 5, fg, u))
        svg.append('</svg>')
        order = ' '.join('%d' % u for u in sorted(ts, key=lambda u: ts[u]))
        blocks.append('<section><h2>%s <small>スタートから %.0fm・先頭の通過 %.1f秒</small></h2>%s<p class="o">前から: %s</p></section>'
                      % (lab, d, M['TL'](d), ''.join(svg), order))
    legend = ''.join('<tr><td>%d</td><td>%d</td><td>%s</td><td>%.1f</td><td>%s</td><td>%s</td></tr>' % (
        horses[u]['r']['chaku'], u, horses[u]['r']['name'], horses[u]['r']['t'], horses[u]['r']['agari'],
        '%.2f' % horses[u]['g600'] if horses[u]['g600'] is not None else '-') for u in ubs)
    css = """:root{--bg:#fff;--fg:#222;--mu:#777;--ln:#ddd;--pn:#f6f6f2}
@media (prefers-color-scheme:dark){:root{--bg:#16181c;--fg:#e6e6e6;--mu:#999;--ln:#333;--pn:#1f2228}}
body{background:var(--bg);color:var(--fg);font-family:system-ui,sans-serif;margin:0 auto;max-width:960px;padding:16px}
h1{font-size:20px}h2{font-size:15px;margin:18px 0 4px}small,.o,.mu{color:var(--mu);font-size:12px}
section{background:var(--pn);border-radius:8px;padding:8px 12px;margin:10px 0}
.g{stroke:var(--ln)}.ax{fill:var(--mu);font-size:10px;text-anchor:middle}.n{font-size:12px;font-weight:700;text-anchor:middle}
table{border-collapse:collapse;font-size:12px}td,th{border-bottom:1px solid var(--ln);padding:2px 8px;text-align:right}"""
    note = ('横＝その地点を先頭が通ってからの秒差を馬身に直したもの（1馬身＝%.2f秒・右が前）。縦は重なり避けの段で、内外ではない。'
            '残り600mとゴールは実測、それ以外は通過順から置いた仮の値を線形につないだもの。' % bashin)
    html = ('<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s%dR 位置の曲線</title><style>%s</style></head><body><h1>%s %dR %dm %s ── 地点ごとの隊列（試作）</h1>'
            '<p class="mu">%s</p>%s<h2>着順・走破・上がり・残り600mの秒差</h2><table><tr><th>着</th><th>馬番</th><th>馬名</th><th>走破</th><th>上がり</th><th>600m秒差</th></tr>%s</table>'
            '</body></html>') % (ven, R, css, ven, R, M['D'], race.get('baba') or '', note, ''.join(blocks), legend)
    with open(os.path.join(out, '%dR_snap.html' % R), 'w', encoding='utf-8') as f:
        f.write(html)

    # アニメーション（0.1秒ごとのフレームを埋め込み、JS で再生）
    frames = []
    prev = None
    t = 0.0
    while t <= tmax + 0.05:
        xs = {u: x_of(M, u, t) for u in ubs}
        lead = max(xs.values())
        back = {u: (lead - xs[u]) / BASHIN_M for u in ubs}
        rows = pack(back, prev)
        prev = rows
        frames.append([round(t, 1), round(lead, 1)] + [[u, round(xs[u], 2), rows[u]] for u in ubs])
        t += 0.1
    meta = {str(u): [horses[u]['r']['name'], horses[u]['r']['waku'], horses[u]['r']['chaku']] for u in ubs}
    cmarks = [[k, round(v, 1)] for k, v in M['cdist'].items()] + [['残600', M['D'] - 600.0]]
    js = """
const F=%s, META=%s, D=%d, CM=%s, BM=%.1f;
const WC={1:['#fff','#000'],2:['#222','#fff'],3:['#e33','#fff'],4:['#36c','#fff'],5:['#ec3','#000'],6:['#3a3','#fff'],7:['#f80','#000'],8:['#f7a','#000']};
const svg=document.getElementById('sv'), bar=document.getElementById('bar'), lab=document.getElementById('lab'), rng=document.getElementById('rng');
const NS='http://www.w3.org/2000/svg'; const W=900,H=300, SPAN=60; // 先頭から後ろ60m を描く
const sx=m=>W-30-(m)*(W-60)/SPAN;
const g={};
for(const u in META){const e=document.createElementNS(NS,'g');const c=document.createElementNS(NS,'circle');c.setAttribute('r',12);
 const w=WC[META[u][1]]||['#999','#000'];c.setAttribute('fill',w[0]);c.setAttribute('stroke','#555');
 const t=document.createElementNS(NS,'text');t.textContent=u;t.setAttribute('class','n');t.setAttribute('fill',w[1]);t.setAttribute('y',4);
 const ti=document.createElementNS(NS,'title');ti.textContent=u+' '+META[u][0]+'（'+META[u][2]+'着）';
 e.append(c,t,ti);svg.appendChild(e);g[u]=e;}
for(let m=0;m<=SPAN;m+=BM*2){const l=document.createElementNS(NS,'line');l.setAttribute('x1',sx(m));l.setAttribute('x2',sx(m));l.setAttribute('y1',10);l.setAttribute('y2',H-6);l.setAttribute('class','g');svg.insertBefore(l,svg.firstChild);}
let i=0, play=true, last=0;
rng.max=F.length-1;
function draw(k){const f=F[k];const lead=f[1];
 for(let j=2;j<f.length;j++){const [u,x,r]=f[j];g[u].setAttribute('transform','translate('+sx(Math.min(lead-x,SPAN))+','+(30+28*r)+')');
   g[u].style.opacity=(lead-x)>SPAN?0.25:1;}
 const marks=CM.map(c=>Math.abs(c[1]-lead)<25?(' ← '+c[0]+(c[0].startsWith('残')?'':'角')):'').join('');
 lab.textContent=f[0].toFixed(1)+'秒  先頭 '+lead.toFixed(0)+'m / '+D+'m'+marks;
 bar.style.width=(100*lead/D)+'%%'; rng.value=k;}
function step(ts){if(play&&ts-last>50){last=ts;i=Math.min(i+1,F.length-1);draw(i);if(i==F.length-1)play=false;}requestAnimationFrame(step);}
document.getElementById('pp').onclick=()=>{if(i>=F.length-1)i=0;play=!play;};
rng.oninput=()=>{play=false;i=+rng.value;draw(i);};
draw(0);requestAnimationFrame(step);
""" % (json.dumps(frames, ensure_ascii=False, separators=(',', ':')), json.dumps(meta, ensure_ascii=False),
       M['D'], json.dumps(cmarks, ensure_ascii=False), BASHIN_M)
    anim = ('<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s%dR 隊列の動き</title><style>%s #prog{height:6px;background:var(--ln);border-radius:3px}#bar{height:6px;background:#c33;border-radius:3px;width:0}'
            'button{font-size:14px;padding:4px 12px}#rng{width:100%%}</style></head><body><h1>%s %dR %dm ── スタート→ゴールの隊列（試作）</h1>'
            '<p class="mu">横＝先頭からの距離（右が前・目盛りは2馬身＝%.1fmごと・後ろ60mまで。それより後ろの馬は左端に薄く置く）。縦は重なり避けの段。'
            '0.1秒ぶんを0.05秒で進める（実時間の約2倍の速さ）。残り600mとゴールは実測、それより前は通過順からの仮置き。</p>'
            '<div id="prog"><div id="bar"></div></div><p id="lab"></p>'
            '<svg id="sv" viewBox="0 0 900 300" width="100%%"></svg><p><button id="pp">再生／停止</button></p><input id="rng" type="range" min="0" value="0">'
            '<script>%s</script></body></html>') % (ven, R, css, ven, R, M['D'], BASHIN_M * 2, js)
    with open(os.path.join(out, '%dR_anim.html' % R), 'w', encoding='utf-8') as f:
        f.write(anim)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('res')
    ap.add_argument('R', type=int)
    ap.add_argument('--ven', default='船橋')
    ap.add_argument('--out', default='out/ichi_curve')
    ap.add_argument('--bashin', type=float, default=0.17, help='1馬身の秒数')
    ap.add_argument('--p', type=float, default=2.0,
                    help='最後の600mで秒差がつく形。1＝距離に比例、2＝後ろ寄せ（直線で差がつく・既定。12/11 船橋12鞍で 4角の食い違い 29頭→8頭）')
    ap.add_argument('--sepk', type=float, default=1.0, help='通過順の記号の馬身（, - =）に掛ける倍率')
    a = ap.parse_args()
    if a.ven not in COURSE:
        raise SystemExit('コースの形が入っていない場: %s（COURSE に足す）' % a.ven)
    d = json.load(open(a.res, encoding='utf-8'))
    race = d[str(a.R)]
    for k in SEP_BASHIN:
        SEP_BASHIN[k] *= a.sepk
    M = build(race, a.ven, a.bashin)
    M['p'] = a.p
    chk = check(M, race, a.bashin)
    write_outputs(M, race, a.R, a.ven, a.out, a.bashin, chk)
    print('\n'.join(chk))
    print('\n→ %s/%dR_{curve.csv,anchor.txt,snap.html,anim.html}' % (a.out, a.R))


if __name__ == '__main__':
    main()
