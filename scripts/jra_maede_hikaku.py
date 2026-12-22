"""前走前(--zenso-mae)のオン/オフで、予想1角・4角のどちらが実際の位置に近いかを、その日1日・その場だけで比べる。

    python3 scripts/jra_maede_hikaku.py --date 2026-12-05 --place 中山
    python3 scripts/jra_maede_hikaku.py --date 2026-12-05 --place 中山,阪神 --detail   # 寄せた馬を1頭ずつ

予想は jra_kekka_zu.py --yoso と同じ切り方(その鞍の発走時刻以降の当日の結果と翌日以降の結果を外したデータ、
朝の data/jra/morning_YYYYMMDD.json の zu_args)で jra_tenkai_zu.py を回し、build() が返した直後の
pos1(1角)・pos(4角)を取る(盤面は描かない)。オフ＝今の既定、オン＝--zenso-mae を足したもの。
実際は通過順の最初の角(1角)と最後の角(4角)。相対位置 = (通過順−1)÷(通過順のある完走頭数−1)、0＝先頭。
予想の相対位置 = 1−pos1 / 1−pos。障害・新馬は除く。条件の材料なし・過去走なしの馬(pos1 なし)は数えない。

出すもの(その日1日分だけ。過去の開催とは比べない):
  寄せた馬だけ … 1角・4角の 平均誤差(|実−予|の平均) と 偏り(実−予 の平均。マイナス＝実際が前)
  全馬        … 同じ(寄せない馬はオン/オフで同じ値なので、差は寄せた馬の分だけ)
notes/live/jra_maede_kenkyu.md の 11/28〜11/30 の数字(寄せた馬の1角: 平均誤差 0.275→0.240、偏り −0.155→+0.015)と
同じ物差し。
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
import re
import statistics as stt
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "ana"))
import jra_tenkai_zu as Z  # noqa: E402

MARU = "⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


class _Got(Exception):
    pass


def races_lines():
    out = []
    for line in (ROOT / "data/jra/races.jsonl").open(encoding="utf-8"):
        if not line.strip():
            continue
        m = re.search(r'"race_id":\s*"(\d+)".*?"date":\s*"([\d-]*)"', line[:300])
        if m:
            out.append((m.group(2), m.group(1), line))
        else:
            d = json.loads(line)
            out.append((d.get("date") or "", d["race_id"], line))
    return out


def predict(rid, date, place, rno, data, zu_args, zenso):
    """jra_tenkai_zu.main() を回し、build() の返した rows の pos1・pos を取る(描く前に止める)"""
    Zm = importlib.reload(Z)
    got = {}
    ob = Zm.build

    def bd(*args, **kw):
        fc, rows, rk = ob(*args, **kw)
        got["rows"] = {r["ub"]: {"pos1": r.get("pos1"), "pos": r.get("pos"), "zmae": r.get("zmae")} for r in rows}
        raise _Got
    Zm.build = bd
    argv = sys.argv
    sys.argv = ["jra_tenkai_zu.py", "--race-id", rid, "--from-data", "--date", date, "--place", place,
                "--race-no", str(rno), "--pace-data", str(data), "--out", str(data.with_suffix(".html"))] \
        + [x for x in zu_args if x != "--zenso-mae"] + (["--zenso-mae"] if zenso else [])   # 朝に付けていてもオフはオフで回す
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            Zm.main()
    except _Got:
        pass
    finally:
        sys.argv = argv
    return got.get("rows")


def summ(pairs):
    """pairs: [(実, 予)] → (頭数, 平均誤差, 偏り)"""
    if not pairs:
        return 0, None, None
    return len(pairs), stt.mean(abs(a - p) for a, p in pairs), stt.mean(a - p for a, p in pairs)


def fmt(t):
    n, e, b = t
    return f"{n:>3}頭 平均誤差 {e:.3f} 偏り {b:+.3f}" if n else "  0頭"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True)
    ap.add_argument("--place", required=True, help="場(カンマで複数)")
    ap.add_argument("--detail", action="store_true", help="寄せた馬を1頭ずつ出す")
    a = ap.parse_args()
    ymd = a.date.replace("-", "")
    sb = [json.loads(x) for x in (ROOT / f"data/jra/shutuba_{ymd}.jsonl").open(encoding="utf-8") if x.strip()]
    mo = json.loads((ROOT / f"data/jra/morning_{ymd}.json").read_text(encoding="utf-8"))["places"]
    lines = races_lines()
    res_of = {r: line for d, r, line in lines if d == a.date}
    st = {x["race_id"]: x.get("start") or "99" for x in sb}
    tot = {k: [] for k in ("t1_off", "t1_on", "t4_off", "t4_on", "a1_off", "a1_on", "a4_off", "a4_on")}
    work = Path(tempfile.mkdtemp(prefix="maede_hikaku_"))
    for place in a.place.split(","):
        if place not in mo:
            print(f"{place}: morning_{ymd}.json に無い場")
            continue
        print(f"== {a.date} {place} ==")
        for me in sorted([x for x in sb if x["place"] == place], key=lambda x: x["race_id"]):
            rid, rno = me["race_id"], int(me["race_id"][-2:])
            if me.get("surface") == "障" or "新馬" in (me.get("name") or ""):
                continue
            if rid not in res_of:
                print(f"  {rno:>2}R 結果なし")
                continue
            res = json.loads(res_of[rid])
            fin = [x for x in res["result"] if x.get("finish_pos") and x.get("corner_pos")]
            n = len(fin)
            if n < 2:
                continue
            t0 = me.get("start") or "99"
            data = work / f"{place}_{rno}.jsonl"
            with data.open("w", encoding="utf-8") as fo:
                for d in sb:
                    d = dict(d)
                    d["baba"] = mo[place]["dirt"] if d["surface"] == "ダ" else mo[place]["turf"]
                    fo.write(json.dumps(d, ensure_ascii=False) + "\n")
                for d, r, line in lines:   # 発走より後の当日の結果・翌日以降の結果を外す
                    if d > a.date or (d == a.date and st.get(r, "99") >= t0):
                        continue
                    fo.write(line if line.endswith("\n") else line + "\n")
            off = predict(rid, a.date, place, rno, data, mo[place]["zu_args"], False)
            on = predict(rid, a.date, place, rno, data, mo[place]["zu_args"], True)
            Z._ROWS_CACHE.clear()
            if not off or not on:
                print(f"  {rno:>2}R 予想が取れない")
                continue
            r1, r4 = [], []
            for x in fin:
                u = x["umaban"]
                p0, p1 = off.get(u), on.get(u)
                if not p0 or p0["pos1"] is None or p0["pos"] is None:
                    continue
                c = x["corner_pos"]
                a1, a4 = (c[0] - 1) / (n - 1), (c[-1] - 1) / (n - 1)
                k = "t" if p1["zmae"] else "a"
                for kk in (k, "a") if k == "t" else ("a",):
                    tot[kk + "1_off"].append((a1, 1 - p0["pos1"]))
                    tot[kk + "1_on"].append((a1, 1 - p1["pos1"]))
                    tot[kk + "4_off"].append((a4, 1 - p0["pos"]))
                    tot[kk + "4_on"].append((a4, 1 - p1["pos"]))
                if p1["zmae"]:
                    r1.append(u)
                    if a.detail:
                        z = p1["zmae"]
                        r4.append(f"    {MARU[u] if u < len(MARU) else u} {x.get('horse_name', '')} 前走1角 {z['l1']:.2f}"
                                  f" 予1角 {1 - p0['pos1']:.2f}→{1 - p1['pos1']:.2f} 実1角 {a1:.2f}"
                                  f" / 予4角 {1 - p0['pos']:.2f}→{1 - p1['pos']:.2f} 実4角 {a4:.2f}")
            print(f"  {rno:>2}R {me.get('surface')}{me.get('distance')} 寄せた馬 "
                  + ("".join(MARU[u] if u < len(MARU) else str(u) for u in r1) or "なし"))
            for s in r4:
                print(s)
    print("\n== 寄せた馬だけ(相対位置、0＝先頭。偏りマイナス＝実際が予想より前) ==")
    print(f"  1角 オフ {fmt(summ(tot['t1_off']))}  オン {fmt(summ(tot['t1_on']))}")
    print(f"  4角 オフ {fmt(summ(tot['t4_off']))}  オン {fmt(summ(tot['t4_on']))}")
    print("== 全馬(位置モデルの値がある馬) ==")
    print(f"  1角 オフ {fmt(summ(tot['a1_off']))}  オン {fmt(summ(tot['a1_on']))}")
    print(f"  4角 オフ {fmt(summ(tot['a4_off']))}  オン {fmt(summ(tot['a4_on']))}")
    if tot["t1_off"]:
        e0, e1 = summ(tot["t1_off"])[1], summ(tot["t1_on"])[1]
        f0, f1 = summ(tot["t4_off"])[1], summ(tot["t4_on"])[1]
        print(f"\n→ 1角は{'オン' if e1 < e0 else 'オフ'}が近い({e0:.3f}→{e1:.3f})、"
              f"4角は{'オン' if f1 < f0 else 'オフ'}が近い({f0:.3f}→{f1:.3f})。この日1日分")


if __name__ == "__main__":
    main()
