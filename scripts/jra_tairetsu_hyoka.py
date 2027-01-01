"""隊列(予想1角・4角)とペースの想定が、実際とどれだけ合ったかを日ごとに出す物差し(中央)。ネットに出ない。

    python3 scripts/jra_tairetsu_hyoka.py --day 2026-12-19 2026-12-20            # 今の版
    python3 scripts/jra_tairetsu_hyoka.py --day 2026-12-19 2026-12-20 --han ima kinsou03   # 版を並べて比べる
    python3 scripts/jra_tairetsu_hyoka.py --day 2026-12-20 --uma 阪神12          # 1鞍の全馬の 予想/実際/ずれ
    python3 scripts/jra_tairetsu_hyoka.py --han-ichiran                          # 選べる版

出すもの(印を打った鞍＝scripts/daily/marks_YYYYMMDD.json の nerai にある鞍だけ。日をまたぐ合算はしない)
  ① 1角・4角の絶対ずれ平均   相対位置(0=先頭〜1=最後方)の |実際−予想| の平均。小さいほど良い(jra_zure.py と同じ計算)
  ② 前/中/後ろの帯の一致率   頭数を3等分した帯が合った馬の数。予想の帯が付く通常の馬だけ(材料なしの馬は入れない)
  ③ ペース帯の当たり         スロー/ミドル/ハイ が合った鞍の数
  数えられない鞍(通過順なし・ラップが壊れている・予想が組めない)は外し、件数と鞍名を書く。

受け付ける日付は、検証ノート notes/live/YYYYMMDD_jra_kensho.md がある日だけ(CLAUDE.md: 過去の開催に遡って測らない)。

版の足し方: 下の「版」の所に関数を1つ書いて @han("名前", "説明") を付ける。関数は jra_tenkai_zu のモジュール Z を受け取り、
Z の大域変数や関数を差し替える。予想の前後(rows の pos1・pos)を後から直すだけなら ato_shori(Z, 関数) を使う。
日・版・場ごとに別のプロセスで動くので、差し替えはほかの版に混ざらない。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics as st
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date as Date
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
DATA = ROOT / "data" / "jra" / "races.jsonl"
MARU = "⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱"
OBI = ("前", "中", "後ろ")
HAN: dict = {}


def han(name: str, setsumei: str):
    def f(fn):
        HAN[name] = (setsumei, fn)
        return fn
    return f


def ato_shori(Z, f) -> None:
    """位置モデルのあとに f(rows, past, dist, surface) を足す。rows[i]["pos1"]・["pos"] は 1=先頭〜0=最後方。"""
    orig_build, orig_model, ima_past = Z.build, Z.apply_position_model, {}

    def build(past, waku, **kw):
        ima_past["p"] = past
        return orig_build(past, waku, **kw)

    def model(rows, field, fc, *, dist, surface):
        orig_model(rows, field, fc, dist=dist, surface=surface)
        f(rows, ima_past["p"], dist, surface)
        for r in rows:
            if r.get("pos1") is not None and r.get("pos") is not None:
                r["pos3"] = (r["pos1"] + r["pos"]) / 2
    Z.build, Z.apply_position_model = build, model


# ---- 版 ------------------------------------------------------------------------------------------
@han("ima", "今の版(図と同じ)")
def _ima(Z):
    pass


@han("kinsou03", "近走ほど重く(1,.8,.6,.4,.2)した近5走の位置を3割混ぜる(12/20 ノートの w0.3)")
def _kinsou03(Z):
    def f(rows, past, dist, surface, w=0.3):
        for key, i in (("pos1", 0), ("pos", -1)):
            a = {}
            for r in rows:
                rs = [x for x in past[r["ub"]]["runs"] if x["corner"] and (x.get("n") or 0) > 1][:5]
                if r.get(key) is None or not rs:
                    continue
                om = [1, .8, .6, .4, .2][:len(rs)]
                a[r["ub"]] = 1 - sum(o * (corner(x["corner"])[i] - 1) / (x["n"] - 1) for o, x in zip(om, rs)) / sum(om)
            if len(a) < 2:
                continue
            lo, hi = min(a.values()), max(a.values())
            for r in rows:
                if r["ub"] in a:
                    r[key] = (1 - w) * r[key] + w * (a[r["ub"]] - lo) / max(1e-9, hi - lo)
    ato_shori(Z, f)


@han("hosei-nashi", "前後の端を真ん中へ寄せない(jra_tenkai_zu.py --zure-hosei-nashi)")
def _hosei_nashi(Z):
    Z.ZURE_HOSEI_NASHI = True


@han("yose-tsuyo", "真ん中へ寄せる割合を 1角0.3・4角0.4 に強める(今は0.2・0.3)")
def _yose_tsuyo(Z):
    Z.ZURE_HOSEI_K, Z.ZURE_HOSEI_K4 = 0.3, 0.4


@han("kyori-sa", "近5走の平均より距離が延びる馬を前へ、縮む馬を後ろへ(400mで0.06、上限0.09)")
def _kyori_sa(Z):
    def f(rows, past, dist, surface):
        for r in rows:
            ds = [x["dist"] for x in past[r["ub"]]["runs"][:5] if x.get("dist")]
            if ds and r.get("pos1") is not None and r.get("pos") is not None:
                d = max(-.09, min(.09, (dist - sum(ds) / len(ds)) / 400 * .06))
                for k in ("pos1", "pos"):
                    r[k] = max(0., min(1., r[k] + d))
    ato_shori(Z, f)


@han("banme", "相対位置でなく、近5走の番手そのもの(何番目か)の平均で並べた位置を3割混ぜる")
def _banme(Z):
    def f(rows, past, dist, surface, w=0.3):
        for key, i in (("pos1", 0), ("pos", -1)):
            a = {}
            for r in rows:
                rs = [corner(x["corner"])[i] for x in past[r["ub"]]["runs"] if x["corner"] and (x.get("n") or 0) > 1][:5]
                if r.get(key) is not None and rs:
                    a[r["ub"]] = -sum(rs) / len(rs)
            if len(a) < 2:
                continue
            lo, hi = min(a.values()), max(a.values())
            for r in rows:
                if r["ub"] in a:
                    r[key] = (1 - w) * r[key] + w * (a[r["ub"]] - lo) / max(1e-9, hi - lo)
    ato_shori(Z, f)


# ---- 測る ----------------------------------------------------------------------------------------
@han("dirt-pace-nashi", "ダートのペース想定を0.3秒遅くしない(jra_tenkai_zu.py --dirt-pace-nashi)")
def _dirt_pace_nashi(Z):
    Z.DIRT_PACE = 0.0


def corner(c) -> list[int]:
    return [int(x) for x in (re.findall(r"\d+", c) if isinstance(c, str) else c or [])]


def lap_ok(d: dict) -> bool:
    """ラップの本数が距離に合い、200mごとの時計が 9.5〜17.0秒に収まっているか。"""
    lap, dist = d.get("lap") or [], d["distance"]
    return len(lap) == -(-dist // 200) and all(9.5 <= x <= 17.0 for x in lap[1 if dist % 200 else 0:])


def shirushi(ymd: str) -> set[tuple[str, int]]:
    p = ROOT / "scripts" / "daily" / f"marks_{ymd}.json"
    ne = json.loads(p.read_text(encoding="utf-8")).get("nerai") or {} if p.exists() else {}
    return {(b, int(r)) for b, v in ne.items() if isinstance(v, dict) for r in v.get("races") or {}}


def hakaru(date: str, name: str, ba: str, uma: str | None = None) -> dict:
    """1日×1版×1場。別プロセスで呼ばれる。"""
    import jra_zure as J
    Z = J.Z
    HAN[name][1](Z)
    from nankeiba.scraping.db_race import pace_of
    want = {(p, r) for p, r in shirushi(date.replace("-", "")) if p == ba}
    data = str(DATA)
    all_day = [d for d in J.day_races(data, date, None) if (d["place"], int(d["race_id"][-2:])) in want]
    if uma:
        all_day = [d for d in all_day if f"{d['place']}{int(d['race_id'][-2:])}" == uma]
    tag = lambda d: f"{d['place']}{int(d['race_id'][-2:])}R"  # noqa: E731
    o = {"date": date, "han": name, "n": len(want) if not uma else 1, "z1": [], "z4": [], "o1": [], "o4": [], "pace": [],
         "kura": 0, "nashi": [], "horses": [], "kekka_nashi": len(want) - len(all_day) if not uma else 0}
    orig_days = J.day_races
    for d in all_day:
        J.day_races = lambda *_a, d=d: [d]
        try:
            r = J.measure(data, date, None)[0]
        except Exception as e:  # noqa: BLE001
            o["nashi"].append(f"{tag(d)}(予想が組めない {type(e).__name__})")
            continue
        n = r["n"]
        if not any(h["z1"] is not None for h in r["horses"]):
            o["nashi"].append(f"{tag(d)}(隊列: 通過順なし)")
        else:
            o["kura"] += 1
            for h in r["horses"]:
                for c in "14":
                    if h["z" + c] is None:
                        continue
                    o["z" + c].append(abs(h["z" + c]))
                    jitsu = OBI[min(2, round(h["a" + c] * (n - 1)) * 3 // n)]
                    h["j" + c] = jitsu
                    if h["obi" + c] in OBI:
                        o["o" + c].append(h["obi" + c] == jitsu)
        if uma:
            o["horses"] = r["horses"]
        # ペース: 図と同じく、当日の前の鞍のずれ(2割)まで入れた想定
        pc = pace_of(d.get("lap") or [], d["distance"]) if lap_ok(d) else None
        if not pc:
            o["nashi"].append(f"{tag(d)}(ペース: ラップが無いか壊れている)")
            continue
        try:
            past, waku, _, _, klass, _, place, jk = Z.from_data(data, d["race_id"])
            me = Z.ME_RACE
            dist, sf = int(me["distance"]), me["surface"]
            fc, rows, _ = Z.build(past, waku, place=place, dist=dist, surface=sf, baba=me.get("baba"), jockeys=jk)
            diff, _, _, q, _ = Z.learned_pace(data, date, place=place, dist=dist, surface=sf, n=len(rows),
                                              baba=me.get("baba"), race_id=d["race_id"], klass=klass)
            dl = Z.pace_lgbm_diff(data, date, fc, diff)
        except Exception as e:  # noqa: BLE001
            o["nashi"].append(f"{tag(d)}(ペースの想定が組めない {type(e).__name__})")
            continue
        diff = diff if dl is None else dl
        obi = lambda v: "ハイ" if v <= q[0] else "スロー" if v >= q[1] else "ミドル"  # noqa: E731
        o["pace"].append((tag(d), obi(diff), obi(pc["diff"]), diff, pc["diff"]))
    J.day_races = orig_days
    return o


def matomeru(ps: list[dict]) -> dict:
    """同じ日・同じ版の場ごとの結果を1つに(日はまたがない)。"""
    o = dict(ps[0])
    for p in ps[1:]:
        for k, v in p.items():
            if k not in ("date", "han"):
                o[k] = o[k] + v
    return o


def ritsu(v: list) -> str:
    return f"{sum(v)}/{len(v)}頭 {100 * sum(v) / len(v):.0f}%" if v else "—"


def hyou(rs: list[dict]) -> None:
    for date in dict.fromkeys(r["date"] for r in rs):
        day = [r for r in rs if r["date"] == date]
        print(f"\n## {date}（印を打った {day[0]['n']}鞍）\n")
        print("| 版 | 測れた鞍 | ①1角のずれ | ①4角のずれ | ②1角の帯 | ②4角の帯 | ③ペース帯 |\n|---|---|---|---|---|---|---|")
        for r in day:
            m = lambda v: f"{st.mean(v):.3f}" if v else "—"  # noqa: E731
            hit = sum(p[1] == p[2] for p in r["pace"])
            print(f"| {r['han']} | {r['kura']} | {m(r['z1'])} | {m(r['z4'])} | {ritsu(r['o1'])} | {ritsu(r['o4'])} "
                  f"| {hit}/{len(r['pace'])}鞍 |")
        a = day[0]
        if a["kekka_nashi"]:
            print(f"\n- 結果がまだ無い鞍: {a['kekka_nashi']}鞍")
        print(f"- 数えていない: {len(a['nashi'])}件" + (" " + "、".join(a["nashi"]) if a["nashi"] else ""))
        for r in day:
            hz = [f"{t} {y}→{j}" for t, y, j, *_ in r["pace"] if y != j]
            if hz and len(hz) <= 12:
                print(f"- ペースの外れ（{r['han']}・想定→実際）: " + "、".join(hz))


def uma_hyou(r: dict, uma: str) -> None:
    f = lambda v, s="": "—" if v is None else format(v, s + ".2f")  # noqa: E731
    print(f"\n## {r['date']} {uma}R（版 {r['han']}）　0=先頭〜1=最後方。ずれ＝実際−予想（負＝予想より前）\n")
    if not r["horses"]:
        print("- 印を打った鞍に無いか、結果がまだ無い" + (": " + "、".join(r["nashi"]) if r["nashi"] else ""))
        return
    print("| 馬 | 着 | 予想1角 | 実際1角 | ずれ | 帯 | 予想4角 | 実際4角 | ずれ | 帯 | 区分 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for h in sorted(r["horses"], key=lambda h: h["y1"]):
        print(f"| {MARU[h['ub']]}{h['name']} | {h['fin'] or '—'} | {f(h['y1'])} | {f(h['a1'])} | {f(h['z1'], '+')} | {h['obi1']}→{h.get('j1', '—')} "
              f"| {f(h['y4'])} | {f(h['a4'])} | {f(h['z4'], '+')} | {h['obi4']}→{h.get('j4', '—')} | {h['kubun']} |")
    if r["z1"]:
        print(f"\n- ずれ平均 1角 {st.mean(r['z1']):.3f}・4角 {st.mean(r['z4']):.3f}。帯 1角 {ritsu(r['o1'])}・4角 {ritsu(r['o4'])}")
    for t, y, j, a, b in r["pace"]:
        print(f"- ペース 想定 {y}（前3F−後3F {a:+.1f}秒）→ 実際 {j}（{b:+.1f}秒）")
    if r["nashi"]:
        print("- 数えていない: " + "、".join(r["nashi"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", nargs="+", default=[], help="YYYY-MM-DD(複数可。検証ノートがある日だけ)")
    ap.add_argument("--han", nargs="+", default=["ima"], help="測る版(既定 ima)")
    ap.add_argument("--uma", help="例: 阪神12。その鞍の全馬の予想/実際/ずれ")
    ap.add_argument("--han-ichiran", action="store_true", help="選べる版を出す")
    a = ap.parse_args()
    if a.han_ichiran:
        for k, (s, _) in HAN.items():
            print(f"{k:<12} {s}")
        return
    if not a.day:
        sys.exit("--day を書く(例 --day 2026-12-20)")
    for h in a.han:
        if h not in HAN:
            sys.exit(f"版 {h} は無い。選べる版: {' '.join(HAN)}")
    for d in a.day:
        try:
            ymd = Date.fromisoformat(d).strftime("%Y%m%d")
        except ValueError:
            sys.exit(f"日付が読めない: {d}(YYYY-MM-DD)")
        if not (ROOT / "notes" / "live" / f"{ymd}_jra_kensho.md").exists():
            sys.exit(f"{d} は検証ノート(notes/live/{ymd}_jra_kensho.md)が無いので測らない(過去の開催に遡って測らない決まり)")
        if not shirushi(ymd):
            sys.exit(f"{d} は印を打った鞍(scripts/daily/marks_{ymd}.json の nerai)が無い")
    uma = re.sub(r"R$", "", a.uma) if a.uma else None
    t0 = time.time()
    os.environ["OMP_NUM_THREADS"] = "1"   # 子の LightGBM が全コアを取り合うと数倍遅くなる
    days = [Date.fromisoformat(d).isoformat() for d in dict.fromkeys(a.day)]
    with ProcessPoolExecutor(max_workers=4, mp_context=get_context("spawn"), max_tasks_per_child=1) as ex:
        jobs = [[ex.submit(hakaru, d, h, ba, uma) for ba in sorted({p for p, _ in shirushi(d.replace("-", ""))})
                 if not uma or uma.startswith(ba)] for d in days for h in a.han]
        rs = [matomeru([f.result() for f in js]) for js in jobs if js]
    if uma:
        for r in rs:
            uma_hyou(r, uma)
        if not rs:
            print(f"{uma} は印を打った鞍に無い")
    else:
        hyou(rs)
    print(f"\n所要 {time.time() - t0:.0f}秒")


if __name__ == "__main__":
    main()
