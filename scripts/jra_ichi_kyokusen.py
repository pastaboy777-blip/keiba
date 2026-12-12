"""1レースの「位置の曲線 x(t)」を結果から起こす試作(予想ではなく、結果からの再構成)。

    python3 scripts/jra_ichi_kyokusen.py --date 2026-12-12 --place 中京 --race 11
    python3 scripts/jra_ichi_kyokusen.py --race-id 202607040311 --at 1200m --at 1500m --at-t 60s
    python3 scripts/jra_ichi_kyokusen.py --race-id 202607040311 --pair 12,8 --pair 12,6
    python3 scripts/jra_ichi_kyokusen.py --race-id 202607040311 --png --gif --out /tmp/ichi

材料(keibabook へは新たにリクエストしない。保存済みのものだけ)
  - data/jra/races.jsonl … ラップ(200mごと)・コーナー通過順の文字列(1〜4角)・着順・走破タイム・着差
  - data/kb/raw/seiseki_<kb_id>.html … 各馬の 前半3F・上り3F・4角位置(最内/内/中/外/大外)・
    通過順の丸数字(発走の不利。「発走状況他」の欄と一致)

作り方
  1) 先頭の曲線 T_ref(x): ラップの累計(0,200,…,2000m の通過時刻)を単調3次(PCHIP)でつなぐ。
     ラップは各200mを最初に通った馬の時刻なので、これは「その地点の先頭」の時刻。
  2) 各馬は「先頭からの遅れ(秒)」d_i(x) を距離の関数として作り、t_i(x) = T_ref(x) + d_i(x)。
     固定点(実測):
       x=0     d=0(同時に発走)
       x=600   d = 前半3F − T_ref(600)            (成績ページの各馬の前半3F)
       x=残り600 d = (走破 − 上り3F) − T_ref(残り600)
       x=ゴール  d = ゴール時刻 − T_ref(ゴール)
     ゴール時刻: 走破タイムは0.1秒単位で同タイムが多い(118.5 が5頭)ので、着差を秒に直して1着から積み上げ、
       公式タイムの丸め幅(±0.05秒)に収まるよう切る。1馬身≒0.17秒(1馬身=約2.4m、ゴール前の
       ラップ12.1秒/200m=16.5m/s なら 0.145秒。着差の判定は鼻先で、JRA の慣例表(1馬身≒0.2秒)との
       間を取って 0.17)。ハナ=0.05・アタマ=0.15・クビ=0.25 馬身とした。
     仮置き(順位しか無いところ):
       コーナー通過順の文字列から「先頭から何馬身後ろか」を仮に作る。( )内=横並びで差0、
       「,」=1馬身、「-」=2.5馬身、「=」=6馬身(区切りの意味の一般的な目安。仮置き)。
       それを秒にする係数(秒/馬身)は、2角の馬身を x=600 の実測の遅れに、4角の馬身を残り600 の実測の遅れに
       原点を通る最小二乗で合わせて決める(1角は2角の係数、3角は2つの平均)。
       コーナーの地点は中京芝2000の形から置いた(1周1705m・直線413m。スタートはゴール前の直線、
       1角入口≒314m・2角出口≒744m・3角入口≒1157m・4角出口≒1587m。通過順を取る地点は
       カーブの中ほど〜出口寄りとして 1角420m・2角640m・3角1265m・4角1500m)。COURSE_PTS を見よ。
     実測点を重く(重み100)、コーナーの仮置き点を軽く(重み1)して、2階差分の罰則つき最小二乗
     (25mごとの節点)でなめらかな d_i(x) を作る。実測点はほぼ通り、コーナーは順位の形だけ借りる。
     実測点から150m以内のコーナー(この鞍では2角・4角)は曲線には使わず、検算にだけ使う(CORNER_NEAR)。
  3) x_i(t) は t_i(x) の逆関数(1m刻みの表を線形補間)。速度 v_i = dx/dt = 1/(dt_i/dx)。
     2頭の相対速度は同じ時刻の v_i − v_j(+なら i が詰めている/離している)。
  4) 内外のロス: 4角位置の文字だけ使う(3〜4角だけ。それ以外の地点の内外は材料が無いので入れない)。
     最内0・内1・中2・外3・大外4 段 × 1.5m(1段の横幅、仮)を半径の増分とし、3〜4角(約180°)で
     π×増分 m 余分に走ったとして「実走速度」(内を回った馬との比較用)だけに足す。x(t) 自体は
     コース上の進み(内ラチ沿いの距離)で、ロスは入れない。
  --at 1200m … 先頭がその地点に着いた瞬間の並び(先頭からの差を m と馬身=2.4m で)。
  --at-t 60s … 発走から60秒の瞬間の並び。

※ 中央競馬の結果の再構成だけ。本番の展開図・marks には何も書かない。
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

ROOT = Path(__file__).resolve().parents[1]
BASHIN_M = 2.4          # 1馬身(m)
SEC_PER_BASHIN = 0.17   # 着差→秒(冒頭の説明)
MARGIN_WORD = {"ハナ": 0.05, "アタマ": 0.15, "クビ": 0.25, "同着": 0.0, "大差": 12.0}
SEP_BASHIN = {",": 1.0, "-": 2.5, "=": 6.0}   # 通過順の区切り(仮置き)
LANE = {"最内": 0, "内": 1, "中": 2, "外": 3, "大外": 4}
LANE_M = 1.5            # 1段の横幅(仮)
# 実測点(600m・残り600m)からこの距離以内のコーナーは、曲線を作る点に使わない(検算にだけ使う)。
# 2角640m・4角1500m は実測点のすぐ近くで、両方を入れると全馬の速度がそこで同じに揃う作り物が出たため。
# --corner-all で全部使う(0 にする)
CORNER_NEAR = 150.0

# コースの地点(m、スタートから)。今は中京芝2000だけ。名前 → 距離
COURSE_PTS = {
    ("中京", "芝", 2000): {
        "corner": {1: 420, 2: 640, 3: 1265, 4: 1500},
        "kyokusen34": (1157, 1587),    # 3角入口〜4角出口
        "snap": [("スタート後400m", 400), ("1角", 420), ("2角", 640), ("向正面", 950),
                 ("3角", 1265), ("4角", 1500), ("残り200m", 1800), ("ゴール", 2000)],
    },
}


# ---------------------------------------------------------------- 材料
def load_race(data, race_id=None, date=None, place=None, rno=None):
    for line in open(data, encoding="utf-8"):
        d = json.loads(line)
        if race_id and d["race_id"] == race_id:
            return d
        if not race_id and d.get("date") == date and d.get("place") == place and int(d["race_id"][-2:]) == rno:
            return d
    sys.exit("レースが見つからない")


def parse_seiseki(path):
    """成績HTML(保存済み)から 馬番→{zen3f, agari, ichi, deokure}。"""
    h = open(path, encoding="utf-8", errors="ignore").read()
    out = {}
    for tr in re.findall(r"<tr[^>]*>\s*<td>\d+</td>.*?</tr>", h, flags=re.S):
        m = re.search(r'class="umaban">(\d+)<', tr)
        if not m:
            continue
        ban = int(m.group(1))
        tuka = re.search(r'<ul class="tuka">(.*?)</ul>', tr, flags=re.S)
        rest = tr[tuka.end():] if tuka else tr
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", rest, flags=re.S)]
        ichi = cells[0] if cells else ""
        nums = [c for c in cells[1:3]]
        maru = bool(tuka and re.search(r"[①-⑳]", tuka.group(1)))
        out[ban] = {"ichi": ichi, "zen3f": float(nums[0]) if nums[0] else None,
                    "agari": float(nums[1]) if nums[1] else None, "deokure": maru}
    return out


def margin_bashin(s):
    s = (s or "").strip()
    if not s:
        return 0.0
    if s in MARGIN_WORD:
        return MARGIN_WORD[s]
    tot = 0.0
    for p in s.split():
        if "/" in p:
            a, b = p.split("/")
            tot += float(a) / float(b)
        else:
            tot += float(p)
    return tot


def corner_gaps(s):
    """通過順の文字列 → {馬番: 先頭からの馬身(仮置き)}。( )内は同じ。"""
    gaps, cur, first = {}, 0.0, True
    i, sep = 0, None
    while i < len(s):
        c = s[i]
        if c in ",-=":
            sep = c if (sep is None or SEP_BASHIN[c] > SEP_BASHIN.get(sep, 0)) else sep
            i += 1
            continue
        if c == "(":
            j = s.index(")", i)
            grp = [int(x) for x in re.split(r"[,\s]+", s[i + 1:j]) if x]
            i = j + 1
        elif c.isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            grp = [int(s[i:j])]
            i = j
        else:
            i += 1
            continue
        if not first:
            cur += SEP_BASHIN.get(sep or ",", 1.0)
        first, sep = False, None
        for b in grp:
            gaps[b] = cur
    return gaps


# ---------------------------------------------------------------- 曲線
class Kyokusen:
    def __init__(self, race, sei):
        self.race = race
        key = (race["place"], race["surface"], race["distance"])
        if key not in COURSE_PTS:
            sys.exit("このコースの地点(COURSE_PTS)が未設定: %s" % (key,))
        self.pts = COURSE_PTS[key]
        self.D = race["distance"]
        lap = race["lap"]
        cum = np.concatenate([[0.0], np.cumsum(lap)])
        xs = np.arange(0, 200 * len(lap) + 1, 200, dtype=float)
        if self.D % 200:   # 端数のある距離は最初の区間が短い
            xs = np.concatenate([[0.0], xs[1:] - (200 - self.D % 200)])
        self.Tref = PchipInterpolator(xs, cum)
        self.res = sorted(race["result"], key=lambda r: r["finish_pos"] or 99)
        self.sei = sei
        self.horses = [r["umaban"] for r in self.res]
        self.name = {r["umaban"]: r["horse_name"] for r in self.res}
        self.pos = {r["umaban"]: r["finish_pos"] for r in self.res}
        self.cpos = {r["umaban"]: r.get("corner_pos") or [] for r in self.res}
        self._goal_times()
        self._fit()

    def _goal_times(self):
        """着差を積み上げ、公式タイムの丸め幅に収める。"""
        g, prev = {}, None
        for r in self.res:
            T = r["time"]
            if prev is None:
                t = T
            else:
                t = prev + margin_bashin(r["margin"]) * SEC_PER_BASHIN
                t = min(max(t, T - 0.05), T + 0.049)
                t = max(t, prev + 0.005)
            g[r["umaban"]] = t
            prev = t
        self.goal = g

    def _fit(self):
        D = self.D
        L3 = D - 600
        cor = self.race.get("corners") or {}
        cg = {int(k): corner_gaps(v) for k, v in cor.items()}
        meas = {}
        for b in self.horses:
            s = self.sei.get(b, {})
            m = {0.0: 0.0, float(D): self.goal[b] - float(self.Tref(D))}
            if s.get("zen3f"):
                m[600.0] = s["zen3f"] - float(self.Tref(600))
            if s.get("agari"):
                m[float(L3)] = (self.goal[b] - s["agari"]) - float(self.Tref(L3))
            meas[b] = m
        # 秒/馬身の係数(原点を通る最小二乗)
        def coef(cn, x):
            a = [(cg[cn][b], meas[b][x]) for b in self.horses if b in cg.get(cn, {}) and x in meas[b]]
            num = sum(g * y for g, y in a)
            den = sum(g * g for g, y in a)
            return num / den if den else 0.15
        k = {}
        if 2 in cg:
            k[2] = coef(2, 600.0)
        if 4 in cg:
            k[4] = coef(4, float(L3))
        k[1] = k.get(2, 0.15)
        k[3] = (k.get(2, 0.15) + k.get(4, 0.15)) / 2
        self.k = k
        self.cg = cg
        # 罰則つき最小二乗
        step = 25.0
        X = np.arange(0, D + step, step)
        n = len(X)
        D2 = np.zeros((n - 2, n))
        for i in range(n - 2):
            D2[i, i:i + 3] = [1, -2, 1]
        lam = 4.0
        self.X = X
        self.d = {}
        self.anchor = {}
        for b in self.horses:
            rows, ys, ws = [], [], []
            pts = [(x, y, 100.0, "実測") for x, y in meas[b].items()]
            for cn, xc in self.pts["corner"].items():
                if cn in cg and b in cg[cn] and not any(abs(xc - xm) < CORNER_NEAR for xm in meas[b] if xm > 0):
                    pts.append((float(xc), k[cn] * cg[cn][b], 1.0, "%d角" % cn))
            for x, y, w, _ in pts:
                row = np.zeros(n)
                j = min(int(x // step), n - 2)
                f = (x - X[j]) / step
                row[j], row[j + 1] = 1 - f, f
                rows.append(row)
                ys.append(y)
                ws.append(w)
            A = np.array(rows)
            W = np.diag(ws)
            M = A.T @ W @ A + lam * D2.T @ D2
            sol = np.linalg.solve(M, A.T @ W @ np.array(ys))
            self.d[b] = sol
            self.anchor[b] = pts
        # 1m刻みの表
        self.xg = np.arange(0, D + 1, 1.0)
        tr = self.Tref(self.xg)
        self.tg = {b: tr + np.interp(self.xg, X, self.d[b]) for b in self.horses}
        for b in self.horses:   # 単調性の保険
            self.tg[b] = np.maximum.accumulate(self.tg[b] + 1e-9 * self.xg)

    # -------- 問い合わせ
    def t_at(self, b, x):
        return float(np.interp(x, self.xg, self.tg[b]))

    def x_at(self, b, t):
        tg = self.tg[b]
        if t >= tg[-1]:   # ゴール後は最後の速度で流す
            return self.D + (t - tg[-1]) * self.v_x(b, self.D)
        return float(np.interp(t, tg, self.xg))

    def v_x(self, b, x):
        """地点 x での速度(m/s)。"""
        x = min(max(x, 10), self.D - 10)
        return 20.0 / (self.t_at(b, x + 10) - self.t_at(b, x - 10))

    def v_t(self, b, t):
        return self.v_x(b, min(self.x_at(b, t), self.D))

    def snap_t(self, t):
        xs = {b: self.x_at(b, t) for b in self.horses}
        lead = max(xs.values())
        return sorted(((b, lead - xs[b], xs[b]) for b in self.horses), key=lambda r: r[1])

    def snap_x(self, x):
        t = min(self.t_at(b, x) for b in self.horses)
        return t, self.snap_t(t)

    def jitsu_loss(self, b):
        """3〜4角の内外ロス(m)。4角位置の文字からの仮置き。"""
        lane = LANE.get(self.sei.get(b, {}).get("ichi", ""), None)
        return None if lane is None else math.pi * lane * LANE_M


# ---------------------------------------------------------------- 表
def rank_of(vals):
    """値の小さい順の順位(同値は同順位)。"""
    order = sorted(vals.items(), key=lambda kv: kv[1])
    return {b: 1 + sum(1 for _, v2 in order if v2 < v - 1e-9) for b, v in vals.items()}


def kensho(K):
    out = []
    out.append("■ 検算1: コーナーの並び順(曲線上でその地点を通った時刻の順 vs 実際の通過順)")
    out.append("  角  地点   一致した組(順序が逆でない2頭の組/比べられた組)  順位が3以上ずれた馬")
    for cn, xc in K.pts["corner"].items():
        if cn not in K.cg:
            continue
        tt = {b: K.t_at(b, xc) for b in K.horses}
        rk = rank_of(tt)
        act = {b: K.cpos[b][cn - 1] for b in K.horses if len(K.cpos[b]) >= cn}
        ok = tot = 0
        for i, a in enumerate(K.horses):
            for c in K.horses[i + 1:]:
                if a in act and c in act and act[a] != act[c]:
                    tot += 1
                    ok += (act[a] < act[c]) == (tt[a] < tt[c])
        bad = ["%d(実%d→曲%d)" % (b, act[b], rk[b]) for b in K.horses if b in act and abs(act[b] - rk[b]) >= 3]
        out.append("  %d角 %5dm  %3d/%3d = %5.1f%%   %s" % (cn, xc, ok, tot, 100 * ok / max(tot, 1), " ".join(bad) or "なし"))
    out.append("")
    out.append("■ 検算2: ゴール順・上り3F・前半3F(曲線から読み直した値 vs 実測)")
    out.append("  着 馬番 馬名              曲線ゴール  曲線着  上り実/曲線   前半3F実/曲線  1角 2角 3角 4角(実)  →曲線順")
    tg = {b: K.t_at(b, K.D) for b in K.horses}
    rk = rank_of(tg)
    crk = {cn: rank_of({b: K.t_at(b, xc) for b in K.horses}) for cn, xc in K.pts["corner"].items()}
    for b in K.horses:
        s = K.sei.get(b, {})
        ag = K.t_at(b, K.D) - K.t_at(b, K.D - 600)
        z3 = K.t_at(b, 600)
        out.append("  %2d %3d  %-14s %8.2f %6d   %4.1f/%5.2f   %4.1f/%5.2f    %s  → %s" % (
            K.pos[b], b, K.name[b][:7], tg[b], rk[b], s.get("agari") or 0, ag, s.get("zen3f") or 0, z3,
            " ".join("%2d" % p for p in K.cpos[b]), " ".join("%2d" % crk[c][b] for c in sorted(crk))))
    out.append("  係数(秒/馬身): " + "  ".join("%d角=%.3f" % (c, v) for c, v in sorted(K.k.items())))
    return "\n".join(out)


def fmt_snap(K, title, t, rows, sei):
    lines = ["■ %s  (発走から %.1f 秒、先頭 %.0fm 地点)" % (title, t, rows[0][2])]
    for b, gm, x in rows:
        lines.append("  %2d %-10s  -%5.1fm  %5.1f馬身  %5.2fm/s  %s" % (
            b, K.name[b][:8], gm, gm / BASHIN_M, K.v_t(b, t), "(%d着)" % K.pos[b]))
    return "\n".join(lines)


def pair_table(K, a, b):
    lines = ["■ 相対速度 %d %s − %d %s(+なら %d が詰める/離す)" % (a, K.name[a], b, K.name[b], a)]
    lines.append("  地点(%d)  時刻   v%-3d   v%-3d  相対(m/s)  差(m,+は%dが後ろ)" % (a, a, b, a))
    for x in range(100, K.D + 1, 100):
        t = K.t_at(a, x)
        va, vb = K.v_t(a, t), K.v_t(b, t)
        gap = K.x_at(b, t) - x
        lines.append("  %5dm  %6.2f  %5.2f  %5.2f  %+6.2f    %+6.1f" % (x, t, va, vb, va - vb, gap))
    return "\n".join(lines)


def speed_table(K):
    """区間ごとの平均速度(m/s)と 3〜4角の内外ロス込みの実走速度。"""
    segs = [(0, 600), (600, 1000), (1000, 1265), (1265, 1400), (1400, 1600), (1600, 1800), (1800, 2000)]
    a, z = K.pts["kyokusen34"]
    lines = ["■ 区間の平均速度(m/s)。3〜4角の実走 = 4角位置の内外ロス(仮)を足した速度"]
    lines.append("  着 馬番 " + " ".join("%5d-%-4d" % s for s in segs) + "  4角位置 ロスm  3-4角実走")
    for b in K.horses:
        vs = [(e - s) / (K.t_at(b, e) - K.t_at(b, s)) for s, e in segs]
        loss = K.jitsu_loss(b)
        dt = K.t_at(b, z) - K.t_at(b, a)
        vj = ((z - a) + (loss or 0)) / dt
        lines.append("  %2d %3d   " % (K.pos[b], b) + " ".join("%9.2f " % v for v in vs) +
                     "  %-4s %5s  %6.2f" % (K.sei.get(b, {}).get("ichi", ""), "%.1f" % loss if loss is not None else "-", vj))
    return "\n".join(lines)


# ---------------------------------------------------------------- 図(PIL)
FONT = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
BG, FG, GRID, MUTED = (250, 250, 248), (30, 30, 34), (220, 220, 216), (120, 120, 126)
TOP3 = {1: (200, 40, 50), 2: (40, 90, 190), 3: (30, 140, 80)}


def _font(sz):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(FONT, sz)
    except Exception:
        return ImageFont.load_default()


def layout(rows, px, r=9):
    """重なりよけ: 横で 2r 以内に重なる馬は下の段へ。[(cx, 段)]"""
    lanes = []
    for b, gm, x in rows:
        cx = px(gm)
        k = 0
        while any(abs(cx - c) < 2 * r + 1 and k == kk for c, kk in lanes):
            k += 1
        lanes.append((cx, k))
    return lanes


def draw_row(dr, K, rows, y0, h, x0, x1, maxm, label, sub):
    f, fs = _font(14), _font(11)
    dr.text((x0, y0 + 2), label, fill=FG, font=f)
    dr.text((x0 + 150, y0 + 4), sub, fill=MUTED, font=fs)
    base = y0 + 26
    # 目盛(5馬身ごと)。右が先頭
    px = lambda gm: x1 - (x1 - x0) * min(gm, maxm) / maxm
    for bs in range(0, int(maxm / BASHIN_M) + 1, 5):
        xx = px(bs * BASHIN_M)
        dr.line([(xx, base), (xx, y0 + h - 14)], fill=GRID)
        dr.text((xx - 8, y0 + h - 13), "%d" % bs, fill=MUTED, font=fs)
    r = 9
    for (b, gm, x), (cx, k) in zip(rows, layout(rows, px, r)):
        cy = base + r + 2 + k * (2 * r + 2)
        col = TOP3.get(K.pos[b], (90, 90, 96))
        dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
        tx = "%d" % b
        w = dr.textlength(tx, font=fs)
        dr.text((cx - w / 2, cy - 6), tx, fill=(255, 255, 255), font=fs)


def draw_snaps(K, path, width=800):
    from PIL import Image, ImageDraw
    snaps = K.pts["snap"]
    res = []
    for lab, x in snaps:
        t, rows = K.snap_x(x)
        res.append((lab, x, t, rows))
    maxm = max(r[3][-1][1] for r in res) + 4
    pxx = lambda gm: (width - 40) * (1 - min(gm, maxm) / maxm)
    lev = max(max(k for _, k in layout(r[3], pxx)) for r in res) + 1
    rh = 26 + lev * 20 + 22
    H = 70 + rh * len(res) + 40
    im = Image.new("RGB", (width, H), BG)
    dr = ImageDraw.Draw(im)
    r0 = K.race
    dr.text((16, 12), "%s %s%dR %s %s%d 位置の曲線から起こした隊列(結果からの再構成)" % (
        r0["date"], r0["place"], int(r0["race_id"][-2:]), r0["name"], r0["surface"], r0["distance"]), fill=FG, font=_font(16))
    dr.text((16, 38), "右が先頭。横 = 先頭からの差(目盛は馬身、1馬身=2.4m)。縦は重なりよけだけ(内外ではない)。"
            "赤=1着 青=2着 緑=3着", fill=MUTED, font=_font(11))
    y = 70
    for lab, x, t, rows in res:
        sub = "先頭 %dm / 発走から %.1f秒 / 先頭 %s" % (x, t, rows[0][0])
        draw_row(dr, K, rows, y, rh, 16, width - 24, maxm, "%s" % lab, sub)
        y += rh
    dr.text((16, H - 30), "材料: ラップ・各馬の前半3F/上り3F/走破タイム/着差(実測) + コーナー通過順(順位だけ。差は仮置き)",
            fill=MUTED, font=_font(11))
    im.save(path)
    return path


def draw_gif(K, path, width=800, dt=0.5):
    from PIL import Image, ImageDraw
    tmax = max(K.t_at(b, K.D) for b in K.horses) + 0.5
    frames = []
    maxm = 40.0
    for i in range(int(tmax / dt) + 1):
        t = i * dt
        rows = K.snap_t(t)
        im = Image.new("RGB", (width, 220), BG)
        dr = ImageDraw.Draw(im)
        lead = rows[0][2]
        dr.text((16, 8), "%s %s%dR  発走から %5.1f秒  先頭 %4.0fm(%s)" % (
            K.race["name"], K.race["place"], int(K.race["race_id"][-2:]), t, min(lead, K.D), rows[0][0]), fill=FG, font=_font(14))
        # 進み具合の帯とコーナー
        bx0, bx1 = 16, width - 24
        dr.rectangle([bx0, 30, bx1, 36], fill=GRID)
        dr.rectangle([bx0, 30, bx0 + (bx1 - bx0) * min(lead, K.D) / K.D, 36], fill=(120, 120, 126))
        for lab, xc in K.pts["snap"]:
            if "角" in lab:
                xx = bx0 + (bx1 - bx0) * xc / K.D
                dr.line([(xx, 27), (xx, 39)], fill=FG)
                dr.text((xx - 8, 39), lab, fill=MUTED, font=_font(10))
        draw_row(dr, K, rows, 52, 160, 16, width - 24, maxm, "", "")
        frames.append(im.convert("P", palette=Image.ADAPTIVE, colors=32))
    frames += [frames[-1]] * 10
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=int(dt * 1000 / 4), loop=0, optimize=True)
    return path


def draw_speed(K, path, picks, width=800):
    """選んだ馬の v(x)(m/s)。"""
    from PIL import Image, ImageDraw
    H = 420
    im = Image.new("RGB", (width, H), BG)
    dr = ImageDraw.Draw(im)
    x0, x1, y0, y1 = 50, width - 20, 40, H - 40
    vmin, vmax = 14.0, 19.5
    px = lambda x: x0 + (x1 - x0) * x / K.D
    py = lambda v: y1 - (y1 - y0) * (v - vmin) / (vmax - vmin)
    dr.text((16, 10), "速度 v = dx/dt (m/s)。横 = 地点(m)。縦線 = 1〜4角(仮置きの地点)", fill=FG, font=_font(13))
    for v in np.arange(vmin, vmax + 0.01, 1.0):
        dr.line([(x0, py(v)), (x1, py(v))], fill=GRID)
        dr.text((10, py(v) - 6), "%.0f" % v, fill=MUTED, font=_font(10))
    for cn, xc in K.pts["corner"].items():
        dr.line([(px(xc), y0), (px(xc), y1)], fill=(200, 200, 190))
        dr.text((px(xc) - 8, y1 + 4), "%d角" % cn, fill=MUTED, font=_font(10))
    cols = [(200, 40, 50), (40, 90, 190), (30, 140, 80), (210, 140, 20), (120, 60, 160), (90, 90, 96)]
    for i, b in enumerate(picks):
        pts = [(px(x), py(K.v_x(b, x))) for x in range(20, K.D - 9, 10)]
        dr.line(pts, fill=cols[i % len(cols)], width=2)
        dr.text((x0 + 10 + i * 120, y0 + 4), "%d %s(%d着)" % (b, K.name[b][:5], K.pos[b]), fill=cols[i % len(cols)], font=_font(11))
    im.save(path)
    return path


# ---------------------------------------------------------------- main
def parse_len(s, unit):
    return float(re.sub(unit + "$", "", s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--race-id")
    ap.add_argument("--date")
    ap.add_argument("--place")
    ap.add_argument("--race", type=int)
    ap.add_argument("--data", default=str(ROOT / "data/jra/races.jsonl"))
    ap.add_argument("--raw", default=str(ROOT / "data/kb/raw"))
    ap.add_argument("--at", action="append", default=[], help="先頭がこの地点に着いた瞬間の並び(例 1200m)")
    ap.add_argument("--at-t", action="append", default=[], help="発走からこの秒数の並び(例 60s)")
    ap.add_argument("--pair", action="append", default=[], help="2頭の相対速度(例 12,8)")
    ap.add_argument("--speed", action="store_true", help="区間の平均速度表")
    ap.add_argument("--no-kensho", action="store_true")
    ap.add_argument("--corner-all", action="store_true", help="実測点の近くのコーナーも曲線を作る点に使う")
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--gif", action="store_true")
    ap.add_argument("--out", default="ichi")
    a = ap.parse_args()
    race = load_race(a.data, a.race_id, a.date, a.place, a.race)
    sei_path = Path(a.raw) / ("seiseki_%s.html" % race["kb_id"])
    sei = parse_seiseki(sei_path) if sei_path.exists() else {}
    if not sei:
        print("※ 成績HTMLが無い: 前半3F・上り3F・4角位置なし", file=sys.stderr)
    global CORNER_NEAR
    if a.corner_all:
        CORNER_NEAR = 0.0
    K = Kyokusen(race, sei)
    print("%s %s%dR %s %s%d  ラップ %s" % (race["date"], race["place"], int(race["race_id"][-2:]), race["name"],
                                        race["surface"], race["distance"], " ".join(map(str, race["lap"]))))
    if not a.no_kensho:
        print(kensho(K))
        print()
    for s in a.at:
        t, rows = K.snap_x(parse_len(s, "m"))
        print(fmt_snap(K, "先頭 %s" % s, t, rows, sei))
        print()
    for s in a.at_t:
        t = parse_len(s, "s")
        print(fmt_snap(K, "発走から %s" % s, t, K.snap_t(t), sei))
        print()
    for p in a.pair:
        x, y = (int(v) for v in p.split(","))
        print(pair_table(K, x, y))
        print()
    if a.speed:
        print(speed_table(K))
        print()
    if a.png or a.gif:
        od = Path(a.out)
        od.mkdir(parents=True, exist_ok=True)
        tag = "%s_%s%02d" % (race["date"].replace("-", ""), race["place"], int(race["race_id"][-2:]))
        if a.png:
            print("図:", draw_snaps(K, od / ("%s_snaps.png" % tag)))
            picks = [K.horses[0], K.horses[1], K.horses[2]] + [b for b in K.horses if K.cpos[b][:1] == [1]][:1] + \
                    [b for b in K.horses if K.cpos[b][:1] == [2]][:1]
            print("図:", draw_speed(K, od / ("%s_speed.png" % tag), picks))
        if a.gif:
            print("図:", draw_gif(K, od / ("%s_anime.gif" % tag)))


if __name__ == "__main__":
    main()
