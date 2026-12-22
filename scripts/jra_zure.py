"""開催1日ぶんの「予想の並び」と「実際の並び」のずれを測る(中央)。見るのは --date の1日だけ。

    python3 scripts/jra_zure.py --date 2026-12-12                       # その日の全場
    python3 scripts/jra_zure.py --date 2026-12-12 --place 中山          # 場を絞る(カンマで複数)
    python3 scripts/jra_zure.py --date 2026-12-12 --out notes/live/x.md # 標準出力に加えてファイルにも書く
    python3 scripts/jra_zure.py --date 2026-12-12 --data tests/fixtures/jra_zure/races.jsonl   # 架空データで動作確認

CLAUDE.md の最優先ルールどおり、過去の開催に遡って測らない。何日分もまとめる機能は持たない。

予想位置の出どころ
  scripts/jra_tenkai_zu.py の from_data() → build() をそのまま呼ぶ(図は作らない)。
    - 通常          : build() の r["pos1"](予想1角)・r["pos"](予想4角)。1=先頭 なので 1−値 で 0=先頭〜1=最後方 に直す。
    - 古い材料      : mark_furui() の r["furui"]["pos1"/"pos"](2年以内の同条件の古い走の実際の位置)
    - 条件の材料なし・材料なし : 盤面(kawa_board)と同じく、その鞍の他馬の予想値の中央値=中団に置いた位置。
      --nashi-ushiro のとき・過去走のある馬が2頭未満の鞍は、盤面と同じく横に散らした位置(1頭なら最後方)。
    - 予想の帯      : nk_ranks() と同じ。予想1角・4角の順位を頭数で3等分(両方そろう通常の馬だけ。ほかは「—」)。
  kawa_board の中団・散らしの置き方は描画の中にあるので、この中の yosou_ichi() に同じ計算を写した
  (jra_tenkai_zu.py は1バイトも変えていない)。

当日の結果を予想に混ぜない仕組み
  from_data() はもともと「その鞍の日付より前の走」だけを過去走にする(当日・翌日以降は使わない)。
  そのうえでここでは、jra_tenkai_zu に渡すデータそのものを
    ・--date より前の鞍はそのまま
    ・--date の鞍は出走馬の名簿だけ(馬番・枠・馬ID・馬名・騎手・斤量)。着順・通過順・上がり・時計・ラップは消す
    ・--date より後の鞍は渡さない
  に作り直してから呼ぶ。だから当日の結果は予想側に1つも届かない(届きようがない)。
  ※ 位置モデル(models/position_model.json)と騎手の集計(models/jockey_stats.json)は、作った時点のデータで
    学習済みの係数。その日を含むデータで作り直したあとなら、その分は混ざる。気になるときは --jockey-stats に
    その日より前で作った集計を渡す(jra_tenkai_zu.py の --jockey-stats と同じ)。

実際の位置
  data/jra/races.jsonl の result[].corner_pos(リスト、または "3-3-2-1" のような文字列)。
  1角＝最初の値、4角＝最後の値。相対位置＝(順位−1)÷(頭数−1)、頭数＝field_size。
  ずれ＝実際−予想。負＝予想より前で運んだ、正＝予想より後ろ。
"""

from __future__ import annotations

import argparse
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import jra_tenkai_zu as Z  # noqa: E402

MARU = "⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
BAND = {0: "前", 1: "中", 2: "後ろ"}
# 当日の鞍から予想側に残す鍵(出馬表で発走前に分かるものだけ)
MEIBO_KEYS = ("umaban", "waku", "horse_id", "horse_name", "jockey", "kinryo")
KUBUN_ORDER = ["通常", "古い材料", "条件の材料なし", "材料なし"]
# 馬ごとの表に「予想の上がり順位・前走の1角(相対)・近5走の1角の最前」の列を足す(2026-12-18 案2)。
# --kamoku-nashi で前の表(列なし)。
KAMOKU_NASHI = False


def maru(u) -> str:
    return MARU[u] if isinstance(u, int) and 0 < u < len(MARU) else str(u)


def corner_list(c) -> list[int]:
    """通過順 → [int]。リストでも "3-3-2-1" でも受ける。"""
    if not c:
        return []
    if isinstance(c, str):
        return [int(x) for x in re.findall(r"\d+", c)]
    return [int(x) for x in c if str(x).isdigit() or isinstance(x, int)]


def rel1(run: dict):
    """過去走1つの1角の相対位置(0=先頭〜1=最後方)。通過順か頭数が無ければ None。"""
    c = corner_list(run.get("corner"))
    n = run.get("n") or 0
    return (c[0] - 1) / (n - 1) if c and n > 1 else None


def zenso_kamoku(past: dict, u: int, dist: int) -> dict:
    """前走の1角(相対)・近5走の1角の最前(相対の最小)・前走からの距離の増減(m)。発走前に分かるものだけ。"""
    runs = (past.get(u) or {}).get("runs") or []
    v = [rel1(r) for r in runs]
    w = [x for x in v if x is not None]
    return {"zen1": v[0] if v else None, "sai1": min(w) if w else None,
            "dd": (dist - int(runs[0]["dist"])) if runs and runs[0].get("dist") else None}


def mae_no_data(rows: list[dict], date: str) -> list[dict]:
    """予想側に渡すデータ: date より前の鞍はそのまま、date の鞍は名簿だけ、date より後は渡さない。"""
    out = [d for d in rows if d["date"] < date]
    for d in rows:
        if d["date"] != date:
            continue
        e = {k: v for k, v in d.items() if k not in ("result", "lap", "corners", "pay", "payout", "time")}
        e["result"] = [{k: x.get(k) for k in MEIBO_KEYS} for x in d.get("result") or []]
        out.append(e)
    return out


def yosou_ichi(rows: list[dict]) -> dict[int, dict]:
    """build() の rows → 馬番 → {"1": 予想1角, "4": 予想4角(0=先頭〜1=最後方), "kubun", "obi1", "obi4"}。
    置き方は jra_tenkai_zu.kawa_board と同じ(1角の盤面は key=pos1、4角の盤面(--yon)は key=pos)。"""
    out = {r["ub"]: {} for r in rows}
    for corner, key in (("1", "pos1"), ("4", "pos")):
        k = key if any(r.get(key) is not None for r in rows) else "pos"
        known = [r[k] for r in rows if r.get(k) is not None]
        nod = [r for r in rows if r.get(k) is None]
        to_mid = lambda r: bool(r.get("jnashi")) or not Z.NASHI_USHIRO  # noqa: E731
        naka = len(known) >= 2 and any(to_mid(r) for r in nod)
        spread = [r for r in nod if not (naka and to_mid(r))]
        fv = st.median(known) if known else None
        for r in rows:
            if r.get(k) is not None:
                f = r[k]
            elif naka and to_mid(r):
                f = Z.nashi_mid(r, fv, k)
            else:
                j = spread.index(r)
                f = (0.9 - 0.8 * j / max(1, len(spread) - 1)) if len(spread) > 1 else 0.0
            out[r["ub"]][corner] = 1 - f
    r1, r4, band = Z.nk_ranks(rows)
    for r in rows:
        o = out[r["ub"]]
        o["kubun"] = ("通常" if r.get("pos") is not None else "古い材料" if r.get("furui")
                      else "条件の材料なし" if r.get("jnashi") else "材料なし")
        o["obi1"] = BAND[band[r["ub"]]] if r["ub"] in band else "—"
        o["obi4"] = BAND[(r4[r["ub"]] - 1) * 3 // max(1, len(r4))] if r["ub"] in r4 else "—"
        o["name"] = r.get("name") or ""
    return out


def day_races(data_path: str, date: str, places: list[str] | None) -> list[dict]:
    rows = Z.load_rows(data_path)
    seen, out = set(), []
    for d in sorted(rows, key=lambda d: (d["place"], int(d["race_id"][-2:]), d["race_id"])):
        if d["date"] != date or d.get("surface") not in ("芝", "ダ") or (places and d["place"] not in places):
            continue
        if d["race_id"] in seen:
            continue
        seen.add(d["race_id"])
        out.append(d)
    return out


def measure(data_path: str, date: str, places: list[str] | None) -> list[dict]:
    """鞍ごと・馬ごとの予想と実際。返り値は鞍のリスト。"""
    races = day_races(data_path, date, places)
    key = "<jra_zure:%s:%s>" % (data_path, date)
    Z._ROWS_CACHE[key] = mae_no_data(Z.load_rows(data_path), date)
    Z._JK_DATA = key
    out = []
    for d in races:
        past, waku, name, info, klass, _, place, jockeys = Z.from_data(key, d["race_id"])
        me = Z.ME_RACE
        surface, dist = me["surface"], int(me["distance"])
        fc, rows, rk = Z.build(past, waku, place=place, dist=dist, surface=surface,
                               baba=me.get("baba"), jockeys=jockeys)
        yo = yosou_ichi(rows)
        n = int(d.get("field_size") or 0)
        res = {x["umaban"]: x for x in d.get("result") or []}
        horses = []
        for u in sorted(yo):
            x = res.get(u, {})
            c = corner_list(x.get("corner_pos"))
            a1 = (c[0] - 1) / (n - 1) if c and n > 1 else None
            a4 = (c[-1] - 1) / (n - 1) if c and n > 1 else None
            y = yo[u]
            km = zenso_kamoku(past, u, dist)
            horses.append({"ag": rk.get(u), "zen1": km["zen1"], "sai1": km["sai1"], "dd": km["dd"], "waku": waku.get(u),
                           "ub": u, "name": y["name"], "kubun": y["kubun"], "obi1": y["obi1"], "obi4": y["obi4"],
                           "y1": y["1"], "y4": y["4"], "a1": a1, "a4": a4,
                           "z1": None if a1 is None else a1 - y["1"], "z4": None if a4 is None else a4 - y["4"],
                           "fin": x.get("finish_pos")})
        out.append({"race_id": d["race_id"], "place": d["place"], "R": int(d["race_id"][-2:]), "surface": surface,
                    "dist": dist, "n": n, "name": d.get("name") or "", "horses": horses})
    return out


def kyori_tai(dist: int) -> str:
    return "〜1400m" if dist <= 1400 else ("1401〜1800m" if dist <= 1800 else "1801m〜")


def tousu_tai(n: int) -> str:
    return "〜11頭" if n <= 11 else ("12〜15頭" if n <= 15 else "16頭〜")


def conditions(race: dict, h: dict) -> list[tuple[str, str]]:
    """(条件の種類, 値)。この組ごとに集計する。"""
    fin = h["fin"]
    return [("芝ダ", "芝" if race["surface"] == "芝" else "ダート"),
            ("距離帯", kyori_tai(race["dist"])),
            ("頭数", tousu_tai(race["n"])),
            ("予想の帯(1角)", h["obi1"]),
            ("予想の帯(4角)", h["obi4"]),
            ("材料区分", h["kubun"]),
            ("着順", "3着内" if isinstance(fin, int) and 1 <= fin <= 3 else "4着以下")]


ORDER = {"芝ダ": ["芝", "ダート"], "距離帯": ["〜1400m", "1401〜1800m", "1801m〜"], "頭数": ["〜11頭", "12〜15頭", "16頭〜"],
         "予想の帯(1角)": ["前", "中", "後ろ"], "予想の帯(4角)": ["前", "中", "後ろ"],
         "材料区分": KUBUN_ORDER, "着順": ["3着内", "4着以下"]}


def aggregate(races: list[dict]) -> dict:
    """{(種類, 値): {"1": [ずれ…], "4": [ずれ…]}}。全体は ("全体", "")。"""
    agg: dict = {}
    for race in races:
        for h in race["horses"]:
            for c in [("全体", "")] + conditions(race, h):
                g = agg.setdefault(c, {"1": [], "4": []})
                if h["z1"] is not None:
                    g["1"].append(h["z1"])
                if h["z4"] is not None:
                    g["4"].append(h["z4"])
    return agg


def f2(v) -> str:
    return "—" if v is None else "%.2f" % v


def s2(v) -> str:
    return "—" if v is None else "%+.2f" % v


def stat(vals: list[float]):
    if not vals:
        return None, None
    return st.mean(vals), st.mean(abs(v) for v in vals)


def sankou(n: int) -> str:
    return "（参考）" if n < 3 else ""


def render(races: list[dict], date: str, places: list[str] | None, data_path: str, top: int = 8,
           heading: str = "##") -> list[str]:
    h2, h3, h4 = heading, heading + "#", heading + "##"
    ps = "・".join(places) if places else "・".join(sorted({r["place"] for r in races})) or "全場"
    L = [f"{h2} 予想の並びと実際の並びのずれ（{date} {ps}・この日だけ）", ""]
    if not races:
        return L + [f"- {date} の芝・ダートの鞍が `{data_path}` に無い（結果がまだ入っていない日）", ""]
    nh = sum(len(r["horses"]) for r in races)
    n1 = sum(1 for r in races for h in r["horses"] if h["z1"] is not None)
    n4 = sum(1 for r in races for h in r["horses"] if h["z4"] is not None)
    L += ["- 位置は相対位置（0＝先頭〜1＝最後方）。**ずれ＝実際−予想。負＝予想より前で運んだ、正＝予想より後ろ。**",
          "- 予想は `jra_tenkai_zu.py` の from_data→build と同じ計算を、この日より前の走だけで作ったもの"
          "（当日の鞍は出走馬の名簿だけを渡し、当日・翌日以降の結果は予想側に渡していない）。"
          "材料なし・条件の材料なしは盤面と同じく中団、古い材料はその走の位置に置いた値。",
          "- 実際＝通過順の最初の値（1角）と最後の値（4角）。（順位−1）÷（頭数−1）。",
          "- 予想の帯＝予想1角・4角の順位を頭数で3等分（通常の馬だけ。ほかは「—」で、帯の集計には入れない）。件数3未満は（参考）。",
          f"- 対象 {len(races)}鞍・{nh}頭（実際の通過順あり 1角 {n1}頭・4角 {n4}頭）", ""]

    agg = aggregate(races)
    a1, a1a = stat(agg[("全体", "")]["1"])
    a4, a4a = stat(agg[("全体", "")]["4"])
    L += [f"{h3} 全体", "",
          f"- 1角: 平均 {s2(a1)}・絶対値平均 {f2(a1a)}（{len(agg[('全体', '')]['1'])}頭）",
          f"- 4角: 平均 {s2(a4)}・絶対値平均 {f2(a4a)}（{len(agg[('全体', '')]['4'])}頭）", ""]

    # ずれが大きい条件
    cand = []
    for (kind, val), g in agg.items():
        if kind == "全体" or val == "—":   # 帯の「—」(通常でない馬)は材料区分と同じ顔ぶれなので並べない
            continue
        for cn in ("1", "4"):
            m, ma = stat(g[cn])
            if ma is not None:
                cand.append((ma, m, len(g[cn]), cn, kind, val))
    cand.sort(key=lambda t: (-t[0], -t[2], t[4], t[5], t[3]))
    L += [f"{h3} ずれが大きい条件（絶対値平均の大きい順・上位{top}）", ""]
    for i, (ma, m, n, cn, kind, val) in enumerate(cand[:top], 1):
        L.append(f"{i}. {cn}角・{kind} {val}: 絶対値平均 {f2(ma)}（平均 {s2(m)}・{n}頭）{sankou(n)}")
    L.append("")

    # 条件別
    L += [f"{h3} 条件別（この日の中だけ）", "",
          "| 条件 | 値 | 1角 件数 | 1角 平均 | 1角 絶対値平均 | 4角 件数 | 4角 平均 | 4角 絶対値平均 |",
          "|---|---|---|---|---|---|---|---|"]
    for kind, vals in ORDER.items():
        for val in vals:
            g = agg.get((kind, val))
            if not g or not (g["1"] or g["4"]):
                continue
            m1, ma1 = stat(g["1"])
            m4, ma4 = stat(g["4"])
            L.append(f"| {kind} | {val} | {len(g['1'])}{sankou(len(g['1']))} | {s2(m1)} | {f2(ma1)} | "
                     f"{len(g['4'])}{sankou(len(g['4']))} | {s2(m4)} | {f2(ma4)} |")
    L.append("")

    # 鞍ごと
    L += [f"{h3} 鞍ごと・馬ごと", ""]
    for r in races:
        L += [f"{h4} {r['place']}{r['R']}R {'芝' if r['surface'] == '芝' else 'ダ'}{r['dist']}m {r['n']}頭", "",
              "| 馬 | 区分 | 帯(1角/4角) | 予1角 | 実1角 | ずれ1角 | 予4角 | 実4角 | ずれ4角 | 着 |"
              + ("" if KAMOKU_NASHI else " 予上がり | 前走1角 | 近5走1角最前 |"),
              "|---|---|---|---|---|---|---|---|---|---|" + ("" if KAMOKU_NASHI else "---|---|---|")]
        for h in r["horses"]:
            fin = h["fin"] if isinstance(h["fin"], int) else "—"
            L.append(f"| {maru(h['ub'])}{h['name']} | {h['kubun']} | {h['obi1']}/{h['obi4']} | {f2(h['y1'])} | {f2(h['a1'])} | "
                     f"{s2(h['z1'])} | {f2(h['y4'])} | {f2(h['a4'])} | {s2(h['z4'])} | {fin} |"
                     + ("" if KAMOKU_NASHI else f" {h['ag'] if h.get('ag') is not None else '—'} | {f2(h.get('zen1'))} | {f2(h.get('sai1'))} |"))
        L.append("")
    return L


def main() -> None:
    ap = argparse.ArgumentParser(description="開催1日ぶんの予想の並びと実際の並びのずれ(中央)")
    ap.add_argument("--date", required=True, help="YYYY-MM-DD(この1日だけを見る)")
    ap.add_argument("--place", default="", help="場(カンマで複数。省略でその日の全場)")
    ap.add_argument("--data", default=str(ROOT / "data" / "jra" / "races.jsonl"), help="結果のJSONL(既定 data/jra/races.jsonl)")
    ap.add_argument("--out", help="Markdown をこのファイルにも書く")
    ap.add_argument("--top", type=int, default=8, help="「ずれが大きい条件」に並べる数(既定8)")
    ap.add_argument("--heading", default="##", help="いちばん上の見出しの # (既定 ##。検証ノートの節として貼る形)")
    ap.add_argument("--jockey-stats", help="騎手の集計(jra_tenkai_zu.py の --jockey-stats と同じ)。その日より前で作ったものを渡す")
    # 図と同じ設定で予想を作るためのフラグ(jra_tenkai_zu.py と同じ名前・同じ意味)
    ap.add_argument("--zenso-mae", action="store_true", help="jra_tenkai_zu.py の --zenso-mae と同じ")
    ap.add_argument("--nashi-kishu-nashi", action="store_true", help="jra_tenkai_zu.py の --nashi-kishu-nashi と同じ")
    ap.add_argument("--zure-hosei-nashi", action="store_true", help="jra_tenkai_zu.py の --zure-hosei-nashi と同じ(端を縮めない予想で測る)")
    ap.add_argument("--zure-hosei-k4-mae", action="store_true", help="jra_tenkai_zu.py の --zure-hosei-k4-mae と同じ(4角も 0.2 で寄せる)")
    ap.add_argument("--nashi-ushiro", action="store_true", help="jra_tenkai_zu.py の --nashi-ushiro と同じ")
    ap.add_argument("--jouken-ushiro", action="store_true", help="jra_tenkai_zu.py の --jouken-ushiro と同じ")
    ap.add_argument("--furui-nashi", action="store_true", help="jra_tenkai_zu.py の --furui-nashi と同じ")
    ap.add_argument("--kamoku-nashi", action="store_true",
                    help="馬ごとの表に予想の上がり順位・前走の1角・近5走の1角の最前の列を足さない(2026-12-18 より前の表)")
    a = ap.parse_args()
    global KAMOKU_NASHI
    KAMOKU_NASHI = a.kamoku_nashi
    Z.ZENSO_MAE, Z.NASHI_USHIRO, Z.JOUKEN_USHIRO, Z.FURUI_NASHI = a.zenso_mae, a.nashi_ushiro, a.jouken_ushiro, a.furui_nashi
    Z.ZURE_HOSEI_NASHI = a.zure_hosei_nashi
    Z.ZURE_HOSEI_K4_MAE = a.zure_hosei_k4_mae
    Z.NASHI_KISHU_NASHI = a.nashi_kishu_nashi
    if a.jockey_stats:
        Z.JOCKEY_STATS, Z._JK = Path(a.jockey_stats), None
    places = [p for p in a.place.split(",") if p] or None
    if not Path(a.data).exists():
        races = []
    else:
        races = measure(a.data, a.date, places)
    md = "\n".join(render(races, a.date, places, a.data, top=a.top, heading=a.heading)) + "\n"
    sys.stdout.write(md)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
