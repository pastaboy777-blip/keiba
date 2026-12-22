"""1レースの「位置の曲線 x(t)」を結果から起こす試作(予想ではなく、結果からの再構成)。

    python3 scripts/jra_ichi_kyokusen.py --date 2026-12-12 --place 中京 --race 11
    python3 scripts/jra_ichi_kyokusen.py --race-id 202607040311 --at 1200m --at 1500m --at-t 60s
    python3 scripts/jra_ichi_kyokusen.py --race-id 202607040311 --pair 12,8 --pair 12,6
    python3 scripts/jra_ichi_kyokusen.py --race-id 202607040311 --png --gif --out /tmp/ichi
    # その日の平地全鞍: 検算表・場芝ダごとの区間・鞍ごとの1行・外回しのロス・赤白の負け方
    python3 scripts/jra_ichi_kyokusen.py --day 2026-12-12 --png-r 10,11,12 --gif-r 中京11,阪神11,中山12 --out /tmp/ichi
    # 勾配なし/ありの検算を並べる・勾配を入れない(前とバイト一致)
    python3 scripts/jra_ichi_kyokusen.py --day 2026-12-12 --koubai-hikaku
    python3 scripts/jra_ichi_kyokusen.py --day 2026-12-12 --koubai-nashi
    # 映像の速度表示(手で読んだもの。CSV: race_id,秒,kmh,勾配,先頭馬番)と先頭の曲線を照合
    python3 scripts/jra_ichi_kyokusen.py --eizo eizo.csv
    ※ 勾配(KOUBAI): 直線の坂と3〜4角の下りの仮の表。先頭の曲線は200mの中で坂ほど遅く、
      各馬の遅れは実測点のあいだで坂ほど大きく増える形に寄せる(実測点の値は変えない)。
    ※ 実測は 600m・残り600m・ゴールの3点だけ。--day の判定はこの2区間(600→残り600・残り600→ゴール)で行い、
      直線の前半/後半(曲線のならし)は参考の数字にとどめる。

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
       コーナーの地点はコース寸法の表(COURSE_DIM: 1周・直線・ゴール→1角)から出す(course_points)。
       中京・中山・阪神の芝(内外)とダートに対応。障害は扱わない。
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

# コースの寸法(m)。(場, 芝ダ, 内外) → (1周, 直線=4角出口→ゴール, G=ゴール→1角入口)
#   1周・直線は JRA のコース紹介のおおよその値(芝はAコース。jra_tenkai_zu.COURSE_LAP と同じ値に、
#   中山芝外・阪神芝内を足した)。
#   G は「スタートから最初のコーナーまで」のよく知られた値から逆算した:
#     中京芝2000 1角まで約314m・スタートはゴールの 2000−1705.9=294m 手前 → G≒20
#     中京ダ1800 約291m・1800−1530=270 → G≒21 / 阪神ダ1800 約303m・282 → G≒21
#     中山芝2000 約405m・2000−1667=333 → G≒72 / 中山ダ1800 約375m・307 → G≒68
#   阪神芝は阪神ダと同じ 20、中山は 70 とした。
# 形はスタジアム型として、向正面の直線 B = 正面の直線(直線+G)、2つのカーブは同じ長さ
#   C = (1周 − 2×(直線+G)) / 2 とした(外回りは本当は3〜4角が長いが、材料が無いので同じ扱い。仮置き)。
COURSE_DIM = {
    ("中京", "芝", ""): (1705.9, 412.5, 20), ("中京", "ダ", ""): (1530.0, 410.7, 20),
    ("中山", "芝", "内"): (1667.1, 310.0, 70), ("中山", "芝", "外"): (1839.7, 310.0, 70),
    ("中山", "ダ", ""): (1493.0, 308.0, 70),
    ("阪神", "芝", "内"): (1689.0, 356.5, 20), ("阪神", "芝", "外"): (2089.0, 473.6, 20),
    ("阪神", "ダ", ""): (1517.6, 352.7, 20),
}
# コースの勾配(%)。(場, 芝ダ, 内外) → [(ゴールまでの距離 始, 終, 勾配%)]。+ が上り(ゴールへ向かって)。
#   一般に知られている「直線の坂」と「3〜4角の下り」だけを置いた仮の表。それ以外の区間は 0 とした
#   (1〜2角・向正面の上り下りは材料が無いので載せない。1周で高低差が0に戻るようにはしていない)。
#   根拠(JRA のコース紹介などでよく引かれる数字。区間の端は丸めた):
#     中山芝   … ゴール前約180m〜70m に高低差約2.2m の急坂(最大勾配2.24%)。3角〜4角〜直線入口は下り。
#     中山ダ   … ゴール前約180m〜60m に高低差約2.2m の坂(芝と同じ並び。ダは少し緩い扱い)。3〜4角は下り。
#     阪神芝   … ゴール前約200m〜80m に高低差約1.8m の坂。外回りは3角から4角にかけて長い下り
#                (12/12 リゲルS の映像の勾配表示「4角〜直線入口で −1%」とも合わせた)。内回りの下りは短め。
#     阪神ダ   … ゴール前約200m〜80m に高低差約1.6m の坂。3〜4角は緩い下り。
#     中京芝   … ゴール前約340m〜240m(直線入口付近)に高低差約2.0m の急坂。3〜4角はスパイラルで下り。
#     中京ダ   … ゴール前約380m〜220m に高低差約1.8m の坂。3〜4角は下り。
KOUBAI = {
    ("中山", "芝", "内"): [(70, 180, 2.0), (180, 520, -0.8)],
    ("中山", "芝", "外"): [(70, 180, 2.0), (180, 640, -0.8)],
    ("中山", "ダ", ""): [(60, 180, 1.6), (180, 480, -0.6)],
    ("阪神", "芝", "外"): [(80, 200, 1.5), (250, 700, -1.0), (700, 900, -0.4)],
    ("阪神", "芝", "内"): [(80, 200, 1.5), (250, 600, -0.6)],
    ("阪神", "ダ", ""): [(80, 200, 1.3), (250, 550, -0.5)],
    ("中京", "芝", ""): [(240, 340, 2.0), (340, 750, -0.7)],
    ("中京", "ダ", ""): [(220, 380, 1.1), (380, 700, -0.6)],
}
USE_KOUBAI = True     # --koubai-nashi で False(前と同じ曲線)
KOUBAI_LAG = 0.25     # 先頭からの遅れの増え方: 勾配1%あたり ×(1+0.25)。坂では差が開き、下りでは縮む(仮置き)
KOUBAI_TIME = 0.02    # 先頭の曲線: 200m の中で勾配1%あたり 2% だけ1mあたりの時間を増やす
#   (リゲルSの映像で坂 +2% が 57.5km/h、坂上 0% が 59.5km/h。約3.4%遅い → 1%あたり約2%)


def koubai_at(key, D, x, L):
    """スタートから x m の地点の勾配(%)。ゴールまでの距離を1周で折り返して表を引く。"""
    tbl = KOUBAI.get(key)
    if not tbl:
        return 0.0
    rem = (D - x) % L if D - x > L else D - x
    for a, b, g in tbl:
        if a <= rem < b:
            return g
    return 0.0


def redistribute(vals, xg, a, b, f):
    """[a,b] の両端の値を保ったまま、区間の中の増え方を重み f(各m) に比例させる。"""
    ia, ib = int(a), int(b)
    if ib - ia < 2:
        return vals
    seg_f = f[ia:ib]
    if np.allclose(seg_f, 1.0):
        return vals
    wf = np.concatenate([[0.0], np.cumsum(seg_f)])
    wf = wf / wf[-1]
    wl = np.linspace(0.0, 1.0, ib - ia + 1)
    out = vals.copy()
    out[ia:ib + 1] = vals[ia:ib + 1] + (vals[ib] - vals[ia]) * (wf - wl)
    return out


class TrefKoubai:
    """先頭の曲線に、200m の中の勾配の形を入れたもの(区間の端の時刻は変えない)。"""
    def __init__(self, base, xs, D, g):
        self.base = base
        self.xg = np.arange(0, D + 1, 1.0)
        v = base(self.xg)
        f = np.maximum(0.3, 1 + KOUBAI_TIME * g)
        for a, b in zip(xs[:-1], xs[1:]):
            v = redistribute(v, self.xg, a, b, f)
        self.v = v

    def __call__(self, x):
        return np.interp(x, self.xg, self.v)


# 通過順を取る地点(カーブの中の位置。0=入口・1=出口)。1角=1〜2角のカーブの 0.3、2角=0.75、
# 3角=3〜4角のカーブの 0.25、4角=0.7。中京芝2000 なら 1角440m・2角629m・3角1272m・4角1461m
CORNER_FRAC = {1: 0.30, 2: 0.75, 3: 0.25, 4: 0.70}
CORNER_MIN_X = 150.0   # スタート直後に来る角(中山芝1600の2角など)はここより前に置かない


def course_key(race):
    c = race.get("course") or ""
    io = "外" if "外" in c else ("内" if "内" in c else "")
    if race["surface"] == "芝" and (race["place"], "芝", io) not in COURSE_DIM:
        io = "内" if (race["place"], "芝", "内") in COURSE_DIM else ""
    if race["surface"] != "芝":
        io = ""
    return (race["place"], race["surface"], io)


def course_points(race):
    """コーナーの地点・3〜4角の区間・直線・図の地点をコース寸法から出す。"""
    key = course_key(race)
    if key not in COURSE_DIM:
        return None
    L, H, G = COURSE_DIM[key]
    D = race["distance"]
    Hf = H + G
    B = Hf
    C = (L - 2 * Hf) / 2
    rem = {4: H + (1 - CORNER_FRAC[4]) * C, 3: H + (1 - CORNER_FRAC[3]) * C,
           2: H + C + B + (1 - CORNER_FRAC[2]) * C, 1: H + C + B + (1 - CORNER_FRAC[1]) * C}
    have = sorted(int(k) for k in (race.get("corners") or {}))
    corner = {cn: max(CORNER_MIN_X, D - rem[cn]) for cn in have if cn in rem}
    k34 = (max(0.0, D - H - C), D - H)
    snap = []
    if not corner or min(corner.values()) - 400 > 60 or min(corner.values()) < 340:
        snap.append(("スタート後400m", 400.0))
    for cn in sorted(corner):
        snap.append(("%d角" % cn, corner[cn]))
        if cn == 2 and 3 in corner:
            snap.append(("向正面", (corner[2] + corner[3]) / 2))
    snap += [("残り200m", D - 200.0), ("ゴール", float(D))]
    snap = sorted(snap, key=lambda r: r[1])
    return {"key": key, "L": L, "H": H, "C": C, "corner": corner, "kyokusen34": k34, "snap": snap}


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
        self.pts = course_points(race)
        if self.pts is None:
            raise ValueError("このコースの寸法(COURSE_DIM)が未設定: %s" % (course_key(race),))
        self.D = race["distance"]
        lap = race["lap"]
        cum = np.concatenate([[0.0], np.cumsum(lap)])
        xs = np.arange(0, 200 * len(lap) + 1, 200, dtype=float)
        if self.D % 200:   # 端数のある距離は最初の区間が短い
            xs = np.concatenate([[0.0], xs[1:] - (200 - self.D % 200)])
        self.Tref = PchipInterpolator(xs, cum)
        self.koubai = None
        if USE_KOUBAI and course_key(race) in KOUBAI:
            key, L = course_key(race), COURSE_DIM[course_key(race)][0]
            self.koubai = np.array([koubai_at(key, self.D, x, L) for x in np.arange(0, self.D + 1, 1.0)])
            self.Tref = TrefKoubai(self.Tref, xs, self.D, self.koubai)
        self.res = sorted([r for r in race["result"] if r.get("finish_pos") and r.get("time")],
                          key=lambda r: r["finish_pos"])
        self.sei = sei
        self.horses = [r["umaban"] for r in self.res]
        self.name = {r["umaban"]: r["horse_name"] for r in self.res}
        self.pos = {r["umaban"]: r["finish_pos"] for r in self.res}
        cor = race.get("corners") or {}
        self.cg = {int(k): corner_gaps(v) for k, v in cor.items()}
        # 実際の通過順(通過順の文字列から。横並びは同じ順位)
        self.crank = {cn: rank_of({b: g[b] for b in self.horses if b in g}) for cn, g in self.cg.items()}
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
        cg = self.cg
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
        # 各角は近いほうの実測点(600m か 残り600m)に合わせる
        k = {}
        for cn, xc in self.pts["corner"].items():
            if cn in cg:
                k[cn] = coef(cn, 600.0 if abs(xc - 600) <= abs(xc - L3) else float(L3))
        self.k = k
        self.meas = meas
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
        if self.koubai is not None:
            # 実測点のあいだの遅れの増え方を、勾配に比例して寄せる(坂で差が開き、下りで縮む)
            f = np.maximum(0.3, 1 + KOUBAI_LAG * self.koubai)
            for b in self.horses:
                dg = self.tg[b] - tr
                xm = sorted(meas[b])
                for a0, b0 in zip(xm[:-1], xm[1:]):
                    dg = redistribute(dg, self.xg, a0, b0, f)
                self.tg[b] = tr + dg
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


def kensho_nums(K):
    """検算の数字: 各角の2頭組の一致率・ゴール順の一致・上り/前半3Fの最大誤差。"""
    corners = {}
    for cn, xc in sorted(K.pts["corner"].items()):
        if cn not in K.crank:
            continue
        act = K.crank[cn]
        tt = {b: K.t_at(b, xc) for b in K.horses}
        rk = rank_of(tt)
        ok = tot = 0
        for i, a in enumerate(K.horses):
            for c in K.horses[i + 1:]:
                if a in act and c in act and act[a] != act[c]:
                    tot += 1
                    ok += (act[a] < act[c]) == (tt[a] < tt[c])
        bad = [(b, act[b], rk[b]) for b in K.horses if b in act and abs(act[b] - rk[b]) >= 3]
        corners[cn] = {"x": xc, "ok": ok, "tot": tot, "rate": ok / tot if tot else None, "bad": bad, "rk": rk}
    tg = {b: K.t_at(b, K.D) for b in K.horses}
    grk = rank_of(tg)
    goal_ok = all(grk[b] == K.pos[b] or abs(tg[b] - K.goal[b]) < 0.02 for b in K.horses)
    ag_err = max((abs((K.t_at(b, K.D) - K.t_at(b, K.D - 600)) - K.sei[b]["agari"])
                  for b in K.horses if K.sei.get(b, {}).get("agari")), default=None)
    z3_err = max((abs(K.t_at(b, 600) - K.sei[b]["zen3f"]) for b in K.horses if K.sei.get(b, {}).get("zen3f")),
                 default=None)
    return {"corners": corners, "goal_ok": goal_ok, "grk": grk, "tg": tg, "ag_err": ag_err, "z3_err": z3_err}


def kensho(K):
    kn = kensho_nums(K)
    out = []
    out.append("■ 検算1: コーナーの並び順(曲線上でその地点を通った時刻の順 vs 実際の通過順)")
    out.append("  角  地点   一致した組(順序が逆でない2頭の組/比べられた組)  順位が3以上ずれた馬")
    for cn, c in kn["corners"].items():
        out.append("  %d角 %5dm  %3d/%3d = %5.1f%%   %s" % (
            cn, c["x"], c["ok"], c["tot"], 100 * (c["rate"] or 0),
            " ".join("%d(実%d→曲%d)" % t for t in c["bad"]) or "なし"))
    out.append("")
    out.append("■ 検算2: ゴール順・上り3F・前半3F(曲線から読み直した値 vs 実測)")
    cns = list(kn["corners"])
    out.append("  着 馬番 馬名              曲線ゴール  曲線着  上り実/曲線   前半3F実/曲線  "
               + " ".join("%d角" % c for c in cns) + "(実)  →曲線順")
    for b in K.horses:
        s = K.sei.get(b, {})
        ag = K.t_at(b, K.D) - K.t_at(b, K.D - 600)
        z3 = K.t_at(b, 600)
        out.append("  %2d %3d  %-14s %8.2f %6d   %4.1f/%5.2f   %4.1f/%5.2f    %s  → %s" % (
            K.pos[b], b, K.name[b][:7], kn["tg"][b], kn["grk"][b], s.get("agari") or 0, ag, s.get("zen3f") or 0, z3,
            " ".join("%3s" % K.crank[c].get(b, "-") for c in cns),
            " ".join("%3d" % kn["corners"][c]["rk"][b] for c in cns)))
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
    sg = segments(K)
    segs = [(0.0, sg["3角手前"][0])] + list(sg.values())
    names = ["発走〜"] + SEG_NAMES
    a, z = K.pts["kyokusen34"]
    lines = ["■ 区間の平均速度(m/s)。3〜4角の実走 = 4角位置の内外ロス(仮)を足した速度"]
    lines.append("  着 馬番 " + " ".join("%-10s" % ("%s%d-%d" % (nm[:4], s0, e0)) for nm, (s0, e0) in zip(names, segs))
                 + "  4角位置 ロスm  3-4角実走")
    for b in K.horses:
        vs = [(e - s) / (K.t_at(b, e) - K.t_at(b, s)) for s, e in segs]
        loss = K.jitsu_loss(b)
        dt = K.t_at(b, z) - K.t_at(b, a)
        vj = ((z - a) + (loss or 0)) / dt
        lines.append("  %2d %3d   " % (K.pos[b], b) + " ".join("%9.2f " % v for v in vs) +
                     "  %-4s %5s  %6.2f" % (K.sei.get(b, {}).get("ichi", ""), "%.1f" % loss if loss is not None else "-", vj))
    return "\n".join(lines)


# ---------------------------------------------------------------- 1日の分析(--day)
SEG_NAMES = ["3角手前", "3〜4角", "直線前半", "直線後半"]
MARU = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱"


def segments(K):
    """3角手前(3角入口の400m手前から)・3〜4角・直線前半・直線後半 の [始, 終]。"""
    a, b = K.pts["kyokusen34"]
    h = K.D - b
    return {"3角手前": (max(200.0, a - 400), a), "3〜4角": (a, b), "直線前半": (b, b + h / 2), "直線後半": (b + h / 2, K.D)}


def seg_v(K, b, se, loss=0.0):
    s, e = se
    return ((e - s) + loss) / (K.t_at(b, e) - K.t_at(b, s))


def analyze(K):
    """前の組の失速区間・勝ち馬が詰めた区間・外回しのロス込み速度など(向きを見るための数字)。"""
    n = len(K.horses)
    last = max(K.crank) if K.crank else None
    r4 = K.crank.get(last, {}) if last else {}
    f_n = math.ceil(n / 3)
    front = [b for b in K.horses if r4.get(b, 99) <= f_n]
    back = [b for b in K.horses if r4.get(b, 0) > n - f_n]
    segs = segments(K)
    v = {b: {nm: seg_v(K, b, se) for nm, se in segs.items()} for b in K.horses}
    rest = [b for b in K.horses if b not in front]
    mean = lambda bs, nm: sum(v[b][nm] for b in bs) / len(bs) if bs else float("nan")
    front_rel = {nm: mean(front, nm) - mean(rest, nm) for nm in segs}
    back_rel = {nm: mean(back, nm) - mean(front, nm) for nm in segs}
    w = K.horses[0]
    ref = [b for b in front if b != w] or [b for b in K.horses if b != w][:1]
    gain = {}
    for nm, (s0, e0) in segs.items():
        tw = K.t_at(w, e0) - K.t_at(w, s0)
        tf = sum(K.t_at(b, e0) - K.t_at(b, s0) for b in ref) / len(ref)
        gain[nm] = (tf - tw) * (e0 - s0) / tw   # 前の組(勝ち馬を除く)に対して詰めた m(前にいれば離した m)
    rate = {nm: gain[nm] / ((e0 - s0) / 100) for nm, (s0, e0) in segs.items()}   # 100m あたり
    # 外回し: 3角入口→ゴールの速度にロスを足す
    a34 = segs["3〜4角"][0]
    adj = {}
    for b in K.horses:
        loss = K.jitsu_loss(b) or 0.0
        adj[b] = seg_v(K, b, (a34, K.D), loss)
    # 実測だけの2区間(曲線を通さない): 600m→残り600m(道中〜3角) と 残り600m→ゴール
    #   600m = 前半3F、残り600m = 走破−上り3F、ゴール = 着差から。1200m 以下は前の区間が無い。
    ms = {}
    for b in K.horses:
        sd = K.sei.get(b, {})
        if sd.get("zen3f") and sd.get("agari"):
            ms[b] = (sd["zen3f"], K.goal[b] - sd["agari"], K.goal[b])
    L3 = K.D - 600
    meas2 = {}
    if w in ms and L3 > 600:
        refm = [b for b in ref if b in ms]
        for i, nm in ((0, "道中(600→残り600)"), (1, "残り600→ゴール")):
            ln = (L3 - 600) if i == 0 else 600
            tw = ms[w][i + 1] - ms[w][i]
            tf = sum(ms[b][i + 1] - ms[b][i] for b in refm) / len(refm) if refm else tw
            vf = {b: ln / (ms[b][i + 1] - ms[b][i]) for b in ms}
            frm = [b for b in front if b in vf]
            rsm = [b for b in K.horses if b in vf and b not in front]
            meas2[nm] = {"gain": (tf - tw) * ln / tw,
                         "front_rel": (sum(vf[b] for b in frm) / len(frm) - sum(vf[b] for b in rsm) / len(rsm))
                         if frm and rsm else float("nan")}
    elif w in ms:
        refm = [b for b in ref if b in ms]
        tw = ms[w][2] - ms[w][1]
        tf = sum(ms[b][2] - ms[b][1] for b in refm) / len(refm) if refm else tw
        vf = {b: 600 / (ms[b][2] - ms[b][1]) for b in ms}
        frm = [b for b in front if b in vf]
        rsm = [b for b in K.horses if b in vf and b not in front]
        meas2["残り600→ゴール"] = {"gain": (tf - tw) * 600 / tw,
                                 "front_rel": (sum(vf[b] for b in frm) / len(frm) - sum(vf[b] for b in rsm) / len(rsm))
                                 if frm and rsm else float("nan")}
    # 前の組・後ろの組の実測の速度(前半600m・道中・上がり600m)
    def mv(bs, i):
        xs = []
        for b in bs:
            if b not in ms:
                continue
            t0 = 0.0 if i == 0 else ms[b][i - 1]
            ln = 600 if i in (0, 2) else (L3 - 600)
            if ln > 0:
                xs.append(ln / (ms[b][i] - t0))
        return sum(xs) / len(xs) if xs else float("nan")
    fb = {g: [mv(bs, 0), mv(bs, 1) if L3 > 600 else float("nan"), mv(bs, 2)] for g, bs in (("前", front), ("後", back))}
    return {"n": n, "r4": r4, "front": front, "back": back, "v": v, "front_rel": front_rel, "meas2": meas2, "fb": fb,
            "back_rel": back_rel, "gain": gain, "adj": adj, "w": w, "segs": segs,
            "rate": rate,
            "fast": min(front_rel, key=front_rel.get), "gmax": max(rate, key=rate.get)}


def ichigyo(K, A):
    """どこで勝負が決まったか(1行、自動の下書き)。実測の2区間(600→残り600・残り600→ゴール)で判定する。"""
    w, r4, n = A["w"], A["r4"], A["n"]
    wr = r4.get(w, 0)
    m2 = A["meas2"]
    pos = "4角%d番手" % wr if wr else "4角?"
    mid = m2.get("道中(600→残り600)")
    last = m2.get("残り600→ゴール")
    stop = []
    if mid and mid["front_rel"] < -0.2:
        stop.append("残り600の手前")
    if last and last["front_rel"] == last["front_rel"] and last["front_rel"] < -0.2:
        stop.append("直線")
    fr = A["front_rel"]
    s1 = "前の組が%sで止まり" % "と".join(stop) if stop else "前の組は止まらず"
    if wr == 1:
        s2 = "4角先頭の勝ち馬がそのまま押し切った"
        return "%s、%s" % (s1, s2)
    gm = mid["gain"] if mid else 0.0
    gl = last["gain"] if last else 0.0
    head = ("前の組(%s)" if wr <= math.ceil(n / 3) else ("後ろの組(%s)" if wr > n - math.ceil(n / 3) else "中団(%s)")) % pos
    if gm > 1.0 and gm >= gl:
        s2 = "勝ち馬は%sから、残り600の手前(3角まわり)で前に詰めたのが決め手" % head
    elif gl > 1.0 and gm > 1.0:
        s2 = "勝ち馬は%sから、3角まわりで詰め、直線の速度差で差し切った" % head
    elif gl > 1.0:
        s2 = "勝ち馬は%sから、直線の速度差だけで決めた" % head
    else:
        s2 = "勝ち馬は%s。前との差はほとんど詰まらず、位置の差で決まった" % head
    return "%s、%s" % (s1, s2)


def maru_parse(s):
    return [MARU.index(c) + 1 for c in s if c in MARU]


def load_marks(note, date):
    """検証ノートの「赤・白(marks の nerai)」の行から {(場, R): {"赤": [馬番], "白": [馬番]}}。"""
    out = {}
    if not Path(note).exists():
        return out
    for line in open(note, encoding="utf-8"):
        m = re.match(r"- (\S+?)(\d+)R \S+: (.*)", line.strip())
        if not m:
            continue
        d = {}
        for part in m.group(3).split(" / "):
            part = part.strip()
            if part[:1] in "赤白":
                d[part[0]] = maru_parse(re.sub(r"\d+着", "", part[1:]))
        if d:
            out[(m.group(1), int(m.group(2)))] = d
    return out


def make_loss_kind(K, A, b):
    """負けた印の馬の負け方: 止まった / 間に合わず / 外を回した(重ねて付く)。"""
    n, r4 = A["n"], A["r4"]
    v = A["v"]
    st = ["直線前半", "直線後半"]
    med = lambda nm: sorted(v[x][nm] for x in K.horses)[n // 2]
    rel = sum(v[b][nm] - med(nm) for nm in st) / 2
    tags = []
    rr = r4.get(b, 0)
    if rel < -0.15 and rr > n / 2:
        tags.append("後ろから伸びず")
    elif rel < -0.15:
        tags.append("止まった")
    elif rr > n / 2:
        tags.append("間に合わず")
    else:
        tags.append("伸び負け")
    loss = K.jitsu_loss(b) or 0
    if loss >= 14 and A["adj"][b] >= A["adj"][K.horses[0]]:
        tags.append("外を回した(ロス込みなら勝ち馬以上)")
    elif loss >= 14:
        tags.append("外を回した")
    if K.sei.get(b, {}).get("deokure"):
        tags.append("発走で不利")
    return tags, rel, rr


def parse_byo(v):
    """映像の時刻 '1:09' / '1:32.4' / '69' → 秒。"""
    v = v.strip()
    if ":" in v:
        m, sec = v.split(":", 1)
        return int(m) * 60 + float(sec)
    return float(v)


def load_eizo(path):
    """CSV(race_id,秒,kmh,勾配,先頭馬番)。見出し行・空欄可。→ {race_id: [dict]}"""
    out = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        c = [x.strip() for x in line.split(",")]
        if c[0] in ("race_id", "レースID"):
            continue
        c += [""] * (5 - len(c))
        out.setdefault(c[0], []).append({
            "byo": parse_byo(c[1]), "byo_s": c[1], "kmh": float(c[2]) if c[2] else None,
            "koubai": float(c[3].replace("%", "")) if c[3] else None, "sento": int(c[4]) if c[4] else None})
    return out


def eizo_table(K, rows):
    """映像の速度表示(先頭馬の速度と推定)を、曲線上の先頭の速度と並べる。"""
    key, L = K.pts["key"], K.pts["L"]
    lines = ["■ 映像の速度表示との照合(映像の速度は先頭馬のものと推定。確かめられていない)",
             "  映像の時刻は発走からの秒とみなした(ゴールの時刻 ≒ 勝ち時計で確かめる)。",
             "  時刻   先頭の地点 残り  映像km/h(推定) 曲線先頭km/h  差   ラップ由来km/h  映像勾配 表の勾配  先頭(映像→曲線)"]
    for r in rows:
        t = r["byo"]
        sn = K.snap_t(t)
        lead, _, x = sn[0]
        xx = min(x, K.D)
        v = K.v_t(lead, t) * 3.6
        x1, x2 = max(0.0, xx - 10), min(float(K.D), xx + 10)
        vr = (x2 - x1) / (float(K.Tref(x2)) - float(K.Tref(x1))) * 3.6
        g = koubai_at(key, K.D, xx, L)
        if r["sento"]:
            # 曲線上の先頭との差(m)も出す
            gap = x - K.x_at(r["sento"], t)
            chk = "%d→%d %s" % (r["sento"], lead, "一致" if r["sento"] == lead else "ちがう(%dは先頭から%.1fm)" % (r["sento"], gap))
        else:
            chk = "—→%d" % lead
        lines.append("  %-6s %6.0fm %5.0fm   %5s        %5.1f    %+5.1f     %5.1f        %5s   %+5.1f%%   %s" % (
            r["byo_s"], xx, K.D - xx, "%.1f" % r["kmh"] if r["kmh"] is not None else "—", v,
            (r["kmh"] - v) if r["kmh"] is not None else float("nan"), vr,
            "%+.1f%%" % r["koubai"] if r["koubai"] is not None else "—", g, chk))
    return "\n".join(lines)


def koubai_hikaku(a):
    """--day と同じ鞍で、勾配なし/ありの検算(各角の一致率・上り/前半の誤差)を並べる。"""
    global USE_KOUBAI
    races = [json.loads(l) for l in open(a.data, encoding="utf-8")]
    races = sorted([d for d in races if d.get("date") == a.day and d.get("surface") in ("芝", "ダ") and d.get("lap")],
                   key=lambda d: (d["place"], d["race_id"]))
    print("■ 勾配なし → 勾配あり(各角の2頭組の一致率。* は勾配の表があるコース)")
    tot = {False: [0, 0, 0, 0], True: [0, 0, 0, 0]}
    for d in races:
        sp = Path(a.raw) / ("seiseki_%s.html" % d["kb_id"])
        sei = parse_seiseki(sp) if sp.exists() else {}
        row = {}
        for use in (False, True):
            USE_KOUBAI = use
            try:
                K = Kyokusen(d, sei)
            except ValueError:
                row = None
                break
            row[use] = kensho_nums(K)
            cs = row[use]["corners"]
            last = max(cs)
            tot[use][0] += cs[last]["ok"]
            tot[use][1] += cs[last]["tot"]
            tot[use][2] += sum(c["ok"] for c in cs.values())
            tot[use][3] += sum(c["tot"] for c in cs.values())
        USE_KOUBAI = True
        if not row:
            continue
        cs0, cs1 = row[False]["corners"], row[True]["corners"]
        print("  %s%2dR %s%-4d%s  %s   ゴール %s 上り誤差 %.2f 前半誤差 %.2f" % (
            d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"], "*" if course_key(d) in KOUBAI else " ",
            "  ".join("%d角 %5.1f→%5.1f" % (cn, 100 * cs0[cn]["rate"], 100 * cs1[cn]["rate"]) for cn in cs0),
            "一致" if row[True]["goal_ok"] else "ずれ", row[True]["ag_err"] or 0, row[True]["z3_err"] or 0))
    for use in (False, True):
        t = tot[use]
        print("  %s: 最後の角 %d/%d = %.1f%%  全部の角 %d/%d = %.1f%%" % (
            "勾配あり" if use else "勾配なし", t[0], t[1], 100 * t[0] / t[1], t[2], t[3], 100 * t[2] / t[3]))


def run_day(a):
    races = []
    for line in open(a.data, encoding="utf-8"):
        d = json.loads(line)
        if d.get("date") == a.day and d.get("surface") in ("芝", "ダ") and d.get("lap"):
            if a.place and d["place"] not in a.place.split(","):
                continue
            races.append(d)
    races.sort(key=lambda d: (d["place"], d["race_id"]))
    marks = load_marks(a.note or str(ROOT / ("notes/live/%s_jra_kensho.md" % a.day.replace("-", ""))), a.day)
    KS = []
    print("■ 検算(鞍ごと)  ゴール順 / 上り3F・前半3Fの最大誤差(秒) / 各角の2頭組の一致率")
    print("  場   R  芝ダ距離 頭数 ゴール 上り誤差 前半誤差  角ごとの一致率")
    for d in races:
        sp = Path(a.raw) / ("seiseki_%s.html" % d["kb_id"])
        sei = parse_seiseki(sp) if sp.exists() else {}
        try:
            K = Kyokusen(d, sei)
        except ValueError as e:
            print("  %s %2dR 飛ばす: %s" % (d["place"], int(d["race_id"][-2:]), e))
            continue
        kn = kensho_nums(K)
        A = analyze(K)
        KS.append((d, K, kn, A))
        cs = "  ".join("%d角%5.1f%%" % (cn, 100 * c["rate"]) for cn, c in kn["corners"].items() if c["rate"] is not None)
        print("  %s %2dR  %s%-4d %3d   %s   %5.2f    %5.2f   %s" % (
            d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"], len(K.horses),
            "一致" if kn["goal_ok"] else "ずれ", kn["ag_err"] or 0, kn["z3_err"] or 0, cs))
    print()
    print("■ 場・芝ダごと: 前の組(4角前1/3)の、ほかの馬との速度差(m/s、−=前が遅い) / 勝ち馬が前の組に詰めた m")
    groups = {}
    for d, K, kn, A in KS:
        groups.setdefault((d["place"], d["surface"]), []).append((d, K, A))
    for key, lst in groups.items():
        fr = {nm: sum(A["front_rel"][nm] for _, _, A in lst) / len(lst) for nm in SEG_NAMES}
        gn = {nm: sum(A["gain"][nm] for _, _, A in lst) / len(lst) for nm in SEG_NAMES}
        fast = {}
        for _, _, A in lst:
            fast[A["fast"]] = fast.get(A["fast"], 0) + 1
        gm = {}
        for _, _, A in lst:
            gm[A["gmax"]] = gm.get(A["gmax"], 0) + 1
        print("  %s%s %d鞍  前の組の速度差: %s" % (key[0], key[1], len(lst), "  ".join("%s %+.2f" % (nm, fr[nm]) for nm in SEG_NAMES)))
        print("            勝ち馬が前の組に詰めたm(100mあたり): %s" % "  ".join(
            "%s %+.2f" % (nm, sum(A["rate"][nm] for _, _, A in lst) / len(lst)) for nm in SEG_NAMES))
        for nm in ("道中(600→残り600)", "残り600→ゴール"):
            xs = [A["meas2"][nm] for _, _, A in lst if nm in A["meas2"]]
            fr2 = [x["front_rel"] for x in xs if x["front_rel"] == x["front_rel"]]
            if xs:
                print("            実測 %s: 前の組の速度差 %s / 勝ち馬が詰めた %+.1fm (%d鞍)" % (
                    nm, "%+.2f" % (sum(fr2) / len(fr2)) if fr2 else "  —", sum(x["gain"] for x in xs) / len(xs), len(xs)))
        print("            前が最も遅れた区間の鞍数: %s / 勝ち馬が最も詰めた区間の鞍数: %s" % (
            " ".join("%s%d" % kv for kv in fast.items()), " ".join("%s%d" % kv for kv in gm.items())))
    print()
    print("■ 鞍ごと: どこで勝負が決まったか(自動の下書き)  [前の組の速度差 3角手前/3〜4角/直線前/直線後 | 勝ち馬が詰めたm/100m]")
    for d, K, kn, A in KS:
        print("  %s%2dR %s%d  %s" % (d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"], ichigyo(K, A)))
        print("        [実測 %s | 曲線 %s | %s]" % (
            "  ".join("%s:前の組%+.2fm/s 勝ち馬が詰めた%+.1fm" % (nm, v["front_rel"], v["gain"]) for nm, v in A["meas2"].items()),
            " ".join("%+.2f" % A["front_rel"][nm] for nm in SEG_NAMES),
            " ".join("%+.2f" % A["rate"][nm] for nm in SEG_NAMES)))
    print()
    print("■ 差した鞍(勝ち馬が4角で前1/3より後ろ): 前の組(勝ち馬を除く)に対して詰めた m/100m")
    for d, K, kn, A in KS:
        if A["r4"].get(A["w"], 0) > math.ceil(A["n"] / 3):
            print("  %s%2dR %s%d  勝ち%d(4角%d/%d)  実測 %s  | 曲線 m/100m %s" % (
                d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"], A["w"], A["r4"][A["w"]], A["n"],
                "  ".join("%s %+.1fm" % (nm, v["gain"]) for nm, v in A["meas2"].items()),
                " ".join("%s%+.2f" % (nm, A["rate"][nm]) for nm in SEG_NAMES)))
    print()
    print("■ 実測の速度(m/s): 前の組・後ろの組の 前半600m / 道中(600→残り600) / 上がり600m、前の落ち=上がり−前半、後−前=上がりの差")
    for d, K, kn, A in KS:
        f, b = A["fb"]["前"], A["fb"]["後"]
        print("  %s%2dR %s%d  前 %s / 後 %s / 前の落ち %+.2f / 上がりで後−前 %+.2f" % (
            d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"],
            " ".join("%5.2f" % x if x == x else "  —  " for x in f), " ".join("%5.2f" % x if x == x else "  —  " for x in b),
            f[2] - f[0], b[2] - f[2]))
    print()
    print("■ 前の組と後ろの組の区間速度(m/s)  前=4角前1/3・後=4角後ろ1/3")
    for d, K, kn, A in KS:
        v = A["v"]
        f = lambda bs, nm: sum(v[b][nm] for b in bs) / len(bs)
        print("  %s%2dR %s%d  前 %s / 後 %s / 前の落ち(3〜4角→直線後半) %+.2f / 直線で後−前 %+.2f" % (
            d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"],
            " ".join("%.2f" % f(A["front"], nm) for nm in SEG_NAMES),
            " ".join("%.2f" % f(A["back"], nm) for nm in SEG_NAMES),
            f(A["front"], "直線後半") - f(A["front"], "3〜4角"),
            (f(A["back"], "直線前半") + f(A["back"], "直線後半") - f(A["front"], "直線前半") - f(A["front"], "直線後半")) / 2))
    print()
    print("■ 4角で外を回して4着以下: 3角入口→ゴールの速度にロスを足すと勝ち馬(のロス込み)以上")
    for d, K, kn, A in KS:
        t3 = A["adj"][K.horses[0]]
        for b in K.horses:
            if K.pos[b] <= 3:
                continue
            loss = K.jitsu_loss(b) or 0
            if loss >= 14 and A["adj"][b] >= t3:
                print("  %s%2dR %s%d  %2d %s(%d着・4角%s %s)  ロス込み %.2f / 勝ち馬 %.2f / ロスなし %.2f" % (
                    d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"], b, K.name[b], K.pos[b],
                    A["r4"].get(b, "?"), K.sei[b]["ichi"], A["adj"][b], t3, seg_v(K, b, (A["segs"]["3〜4角"][0], K.D))))
    print()
    print("■ 赤・白で4着以下: 負け方(止まった=直線の速度が全体の中央より遅い / 間に合わず=4角後ろ半分で直線は中央以上)")
    for d, K, kn, A in KS:
        mk = marks.get((d["place"], int(d["race_id"][-2:])))
        if not mk:
            continue
        for col in ("赤", "白"):
            for b in mk.get(col, []):
                if b not in K.pos or K.pos[b] <= 3:
                    continue
                tags, rel, rr = make_loss_kind(K, A, b)
                print("  %s%2dR %s%d  %s %2d %s %d着 4角%s/%d 直線(中央比)%+.2f  %s" % (
                    d["place"], int(d["race_id"][-2:]), d["surface"], d["distance"], col, b, K.name[b][:8], K.pos[b],
                    rr, A["n"], rel, "・".join(tags)))
    return KS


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
    # 横の幅: 途中で最も縦長になったときの差(+余白)。下限40m・上限100m
    maxm = min(100.0, max(40.0, max(K.snap_t(tt)[-1][1] for tt in np.arange(5, tmax, 2.0)) + 4))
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
    ap.add_argument("--koubai-nashi", action="store_true", help="勾配を入れない(前と同じ曲線)")
    ap.add_argument("--koubai-hikaku", action="store_true", help="--day で勾配なし/ありの検算を並べる")
    ap.add_argument("--eizo", help="映像の速度表示(CSV: race_id,秒,kmh,勾配,先頭馬番)と先頭の曲線を照合")
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--gif", action="store_true")
    ap.add_argument("--out", default="ichi")
    ap.add_argument("--day", help="その日の平地全鞍で回す(検算表と分析)。例 2026-12-12")
    ap.add_argument("--note", help="--day の赤・白を読む検証ノート(既定 notes/live/YYYYMMDD_jra_kensho.md)")
    ap.add_argument("--png-r", default="", help="--day で隊列の図を作る R(例 10,11,12)")
    ap.add_argument("--gif-r", default="", help="--day でアニメも作る 場R(例 中京11,阪神11,中山12)")
    a = ap.parse_args()
    global CORNER_NEAR, USE_KOUBAI
    if a.corner_all:
        CORNER_NEAR = 0.0
    if a.koubai_nashi:
        USE_KOUBAI = False
    if a.eizo:
        ez = load_eizo(a.eizo)
        for rid, rows in ez.items():
            if a.race_id and rid != a.race_id:
                continue
            race = load_race(a.data, rid)
            sp = Path(a.raw) / ("seiseki_%s.html" % race["kb_id"])
            K = Kyokusen(race, parse_seiseki(sp) if sp.exists() else {})
            print("%s %s%dR %s %s%d  勾配%s" % (race["date"], race["place"], int(rid[-2:]), race["name"], race["surface"],
                                             race["distance"], "あり" if K.koubai is not None else "なし"))
            print(eizo_table(K, rows))
            print()
        return
    if a.day and a.koubai_hikaku:
        koubai_hikaku(a)
        return
    if a.day:
        KS = run_day(a)
        pr = {int(x) for x in a.png_r.split(",") if x}
        gr = {x for x in a.gif_r.split(",") if x}
        od = Path(a.out)
        if pr or gr:
            od.mkdir(parents=True, exist_ok=True)
        for d, K, kn, A in KS:
            r = int(d["race_id"][-2:])
            tag = "%s_%s%02d" % (d["date"].replace("-", ""), d["place"], r)
            if r in pr:
                print("図:", draw_snaps(K, od / ("%s_snaps.png" % tag)))
            if "%s%d" % (d["place"], r) in gr:
                print("図:", draw_gif(K, od / ("%s_anime.gif" % tag)))
        return
    race = load_race(a.data, a.race_id, a.date, a.place, a.race)
    sei_path = Path(a.raw) / ("seiseki_%s.html" % race["kb_id"])
    sei = parse_seiseki(sei_path) if sei_path.exists() else {}
    if not sei:
        print("※ 成績HTMLが無い: 前半3F・上り3F・4角位置なし", file=sys.stderr)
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
            c0 = K.crank[min(K.crank)] if K.crank else {}
            picks = K.horses[:3] + [b for b in K.horses if c0.get(b) == 1 and b not in K.horses[:3]][:2]
            print("図:", draw_speed(K, od / ("%s_speed.png" % tag), picks))
        if a.gif:
            print("図:", draw_gif(K, od / ("%s_anime.gif" % tag)))


if __name__ == "__main__":
    main()
