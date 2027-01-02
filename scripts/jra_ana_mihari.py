"""穴の1頭の選び方(案1〜3)を、開催後に1日ぶんだけ数える。

    python3 scripts/jra_ana_mihari.py --date 2026-12-27

見張り用で、図には出していない(図・赤白・候補の判定には一切使わない)。
その日の結果が races.jsonl に入ったあとに回す。赤・白の印が付いた馬と『材料なし』の馬を除いた中から、1鞍に1頭ずつ選ぶ。
  案1 後ろで上がり: 予想4角が後ろ半分で、予想上がりが上位1/3。その中で上がり最上位
  案2 ぶれ        : 位置取りのぶれが大きく、予想上がりが上位半分。その中で上がり最上位
  案3 前で粘る    : 予想4角が前1/3で、予想上がりが下位半分。その中でいちばん前
出るもの: 3案の頭数・3着内の数(1行)と、案1で選ばれた馬(場R 馬番 馬名 人気 着順)。
読むだけで、何も書かない(一時ファイルは終わりに消す)。ネットにも出ない。
予想はその日の結果を外して作るが、過去走はいまの races.jsonl を使うので、あとから過去走を埋めると数字が変わることがある。

終了コード: 0=できた / 2=その日の前日準備のファイルか結果がまだ無い
"""
from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jra_nerai as N  # noqa: E402


def rel(h):
    return (h["o4"] - 1) / max(1, h["nk"] - 1)


def an1(H):
    c = [h for h in H if rel(h) >= .5 and h["ag"] and h["ag"] <= math.ceil(h["n_ag"] / 3)]
    return min(c, key=lambda h: h["ag"]) if c else None


def an2(H):
    c = [h for h in H if h["bure"] and h["ag"] and h["ag"] <= math.ceil(h["n_ag"] / 2)]
    return min(c, key=lambda h: h["ag"]) if c else None


def an3(H):
    c = [h for h in H if rel(h) < 1 / 3 and h["ag"] and h["ag"] > h["n_ag"] / 2]
    return min(c, key=lambda h: h["o4"]) if c else None


def mada(msg: str) -> None:
    print(msg, file=sys.stderr)
    sys.exit(2)


def yomu(d: str) -> tuple[list[dict], int, int]:
    """その日の全馬の予想(4角・上がり順位・赤白)と着順。返り値は (馬, 結果のある鞍数, 出馬表の鞍数)。"""
    ymd = d.replace("-", "")
    all_p, mo_p, rj = N.JRA / f"all_{ymd}.jsonl", N.JRA / f"morning_{ymd}.json", N.JRA / "races.jsonl"
    for p in (all_p, mo_p, rj):
        if not p.exists():
            mada(f"{d}: {p.name} がまだありません(前日準備・朝の準備のあとに回してください)。")
    with all_p.open(encoding="utf-8") as f:
        head = [l for l in f if ' shutuba"' in l and f'"{d}"' in l[:400]]
    if not head:
        mada(f"{d}: {all_p.name} に出馬表がありません。")
    res = {}
    with rj.open(encoding="utf-8") as f:
        for l in f:
            if f'"{d}"' in l[:400]:
                r = json.loads(l)
                if r["date"] == d and any(h.get("finish_pos") for h in r.get("result") or []):
                    res[r["place"], int(r["race_id"][-2:])] = {h["umaban"]: h for h in r["result"]}
    if not res:
        mada(f"{d}: 結果がまだ races.jsonl に入っていません。")
    places = json.loads(mo_p.read_text(encoding="utf-8"))["places"]
    gp = N.JRA / f"grade_{ymd}.json"
    gr = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else {}
    G = {(x["place"], int(x["race_id"][-2:])): gr.get(x["race_id"], x.get("grade") or "") for x in map(json.loads, head)}
    out = []
    moto = tempfile.tempdir
    with tempfile.TemporaryDirectory(prefix="ana_mihari_") as td:
        tempfile.tempdir = td   # prep_data の一時ファイルも、ここに作ってまとめて消す
        try:
            src = Path(td) / "all.jsonl"
            with src.open("w", encoding="utf-8") as fo, rj.open(encoding="utf-8") as fi:
                fo.writelines(head)
                fo.writelines(l for l in fi if ' shutuba"' not in l)
            data = N.prep_data(src, d, False)
            for p in places:
                for r in N.dump_place(d, p, data, places[p]["zu_args"]):
                    k = (p, int(r["rno"]))
                    if k not in res:
                        continue
                    x = N.pick(p, r, None, False, set(), G.get(k, "") or "", "")
                    ag = sorted([h for h in r["horses"] if h["ag"] and not h["nashi"] and not h["jnashi"]], key=lambda h: h["ag"])
                    rk = {h["ub"]: i + 1 for i, h in enumerate(ag)}
                    for h in r["horses"]:
                        q = res[k].get(h["ub"])
                        if not q or not q["finish_pos"]:
                            continue
                        out.append({"p": p, "n": k[1], "nk": r["n_known"], "ub": h["ub"], "name": h["name"], "o4": h["o4"],
                                    "ag": rk.get(h["ub"]), "n_ag": len(ag), "no": h["nashi"] or h["jnashi"], "bure": h["bure"],
                                    "red": h["ub"] in x["red"], "white": h["ub"] in x["white"],
                                    "fin": q["finish_pos"], "pop": q["popularity"]})
        finally:
            tempfile.tempdir = moto
    if not out:
        mada(f"{d}: 予想と結果のそろった鞍がまだありません。")
    return out, len(res), len(G)


def main() -> None:
    ap = argparse.ArgumentParser(description="穴の1頭の選び方(案1〜3)を1日ぶん数える。見張り用で、図には出していない")
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    d = ap.parse_args().date
    try:
        d = dt.datetime.strptime(d, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        ap.error("--date は 2026-12-27 の形で書いてください")
    X, n_res, n_all = yomu(d)
    X.sort(key=lambda h: (h["p"], h["n"]))
    t = {k: [0, 0, 0, 0] for k in ("1後ろで上がり", "2ぶれ", "3前で粘る", "比べる:印なし全馬")}
    erabi = []
    for _, g in itertools.groupby(X, key=lambda h: (h["p"], h["n"])):
        g = list(g)
        H = [h for h in g if h["o4"] and not h["red"] and not h["white"] and not h["no"]]
        if not any(h["red"] for h in g):
            continue
        a = an1(H)
        if a:
            erabi.append(a)
        for nm, xs in zip(t, ([a], [an2(H)], [an3(H)], H)):
            for h in xs:
                if h:
                    ana = (h["pop"] or 0) >= 6
                    q = t[nm]
                    q[0] += 1
                    q[1] += h["fin"] <= 3
                    q[2] += h["fin"] <= 3 and ana
                    q[3] += ana
    print(f"{d[5:7]}/{d[8:]}", " / ".join(f"{k} {a}頭 3内{b} うち6人気以下{c}(6人気以下は{e}頭)" for k, (a, b, c, e) in t.items()))
    for h in erabi:
        print(f"{h['p']}{h['n']}R {h['ub']} {h['name']} {h['pop'] or '?'}人気 {h['fin']}着")
    if n_res < n_all:
        print(f"※結果があるのは {n_all}鞍のうち {n_res}鞍だけです(途中の数字)。")
    if any(h["pop"] is None for h in X):
        print("※人気の入っていない馬がいます(6人気以下には数えていません)。")


if __name__ == "__main__":
    main()
