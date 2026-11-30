"""結果の4コーナー隊列図(実際の通過順から起こす)。事前の展開図(jra_tenkai_zu.py)と並べて答え合わせする。

    python3 scripts/jra_kekka_zu.py --race-id 202508040411 --data data/jra/races.jsonl --out out.html

横 = 4角の通過順(右が前)、縦 = 横並びの組の中の位置(上が内)。括弧は横並び・中は内→外(netkeiba/JRA の表記)。
単独で通過した馬は横の位置が記録されないので、真ん中の段に置いて「横不明」の印を付ける。
前後の間隔は通過順の区切りどおり(,=詰まっている、-=離れている、==大きく離れている)。
1〜3着に着順の札、人気を添える。

--yoso: 予想の図(発走前のデータで作った展開図)に、実際の1〜3着を赤丸で付ける(答え合わせの図)
    python3 scripts/jra_kekka_zu.py --yoso --date 2026-11-29 --place 東京,京都            # その日の全鞍
    python3 scripts/jra_kekka_zu.py --yoso --date 2026-11-29 --place 東京 --race 11,12 --yon-only
    python3 scripts/jra_kekka_zu.py --yoso --date 2026-11-29 --place 東京,京都 --hyo-only   # 照合表だけ(図は作り直さない)
  データ = 出馬表(data/jra/shutuba_YYYYMMDD.jsonl。馬場は morning の芝ダの馬場) + races.jsonl から
           「その鞍の発走時刻以降に走った当日の鞍」と翌日以降の結果を外したもの。引数は morning の zu_args を使う。
  出力   = data/zu_png/YYYYMMDD/kekka/<場>_<R>R.png(凡例は「赤丸＝1〜3着」。芝ダとも)
           --yon-only は4コーナーの盤面だけを切り出した <場>_<R>R_4kaku.png
           途中の HTML・データ・予想の4角順位(pred_<場>_<R>.json)は kekka/work/ に残す
  照合表 = 鞍ごとに1行: 実際の前後3F(ハイ/ミドル/スロー)・予想のペース・1〜3着の人気・予想4角→実際の4角(前中後)・4角の内外・上がり順位・4角先頭の着順
           (--hyo で図のあとに出す。--hyo-only は図を作らず kekka/work/ に残っている分から出す)
  ※ 中央は人気を予想に使わない。照合表の人気は答え合わせのためだけ。
"""

from __future__ import annotations

import argparse
import html as H
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "ana"))

import jra_tenkai_zu as Z  # noqa: E402
from horse_svg import HORSE, CHEV  # noqa: E402
from nankeiba.scraping.db_race import pace_of  # noqa: E402


GAP_UNIT = {",": 1.0, "-": 2.0, "=": 3.5}   # 通過順の区切り: ,=詰まっている -=離れている =大きく離れている


def parse_corner(s: str):
    """通過順 → [(馬番, 先頭からの距離(単位), 組の中の内からの順, 組の頭数)]。括弧は横並び(内→外)。"""
    s = s.replace("*", "")
    out, dist, first = [], 0.0, True
    for m in re.finditer(r"([,\-=]*)\s*(?:\(([^)]*)\)|(\d+))", s):
        sep = m.group(1)
        if not first:
            dist += max([GAP_UNIT.get(c, 1.0) for c in sep] or [1.0])
        first = False
        g = [int(x) for x in re.findall(r"\d+", m.group(2))] if m.group(2) is not None else [int(m.group(3))]
        for i, u in enumerate(g):
            out.append((u, dist, i, len(g)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--race-id", required=True)
    ap.add_argument("--data", default="data/jra/races.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--inner", default="", help="レース映像などで内だったと分かっている馬番(例 12,15)。横並びの組の最内に置き直す")
    a = ap.parse_args()
    d = next(json.loads(l) for l in open(a.data, encoding="utf-8") if json.loads(l)["race_id"] == a.race_id)
    res = {x["umaban"]: x for x in d["result"]}
    cells = parse_corner(d["corners"].get("4") or d["corners"].get("3") or "")
    force_in = {int(x) for x in a.inner.split(",") if x.strip().isdigit()}
    if force_in:   # 指定の馬を組の最内へ、ほかは1段ずつ外へ
        fixed = []
        for dist_ in sorted({c[1] for c in cells}):
            g = [c for c in cells if c[1] == dist_]
            g.sort(key=lambda c: (c[0] not in force_in, c[2]))
            fixed += [(u, dd, i, gs) for i, (u, dd, _, gs) in enumerate(g)]
        cells = fixed
    span = max(c[1] for c in cells) or 1
    PAD = Z.PAD
    # 重ならない幅: 先頭からの距離1単位あたり 130px 以上(盤面を頭数に合わせて広げる)
    WID = max(Z.WID, int(span * 130) + 2 * PAD + 120)
    nl = max(c[3] for c in cells)              # いちばん広い横並びの頭数 = 段の数
    mid = (nl - 1) // 2
    hh = []
    for u, dist, li, gs in cells:
        x = WID - PAD - 110 - dist * (WID - 2 * PAD - 110) / span
        if gs == 1:
            li = mid              # 単独で通過した馬は横が分からない → 真ん中の段に置く
        r = res.get(u, {})
        fin = r.get("finish_pos")
        wc = Z.WAKU.get(r.get("waku") or Z.waku_of(u, d["field_size"]), ("#15110d", "#f2f2f4"))
        col = "#ffcf5a" if fin and fin <= 3 else "#d8c7ae"
        tag = ('<span class="hit">%d着 %s人気</span>' % (fin, r.get("popularity") or "-")) if fin and fin <= 3 else ""
        side = "" if gs >= 2 else '<span class="sin">横不明</span>'
        hh.append('<div class="horse" style="left:%dpx;top:%dpx"><div class="fig">%s%s</div>'
                  '<div class="lab"><span class="n" style="background:%s;color:%s;border-color:%s">%d</span>'
                  '<span class="nm">%s</span></div>%s%s</div>'
                  % (int(x), 14 + li * Z.LANE, Z.uma_fig(r.get("waku") or Z.waku_of(u, d["field_size"]), u, col), CHEV.format(c=col), wc[0], wc[1],
                     "#00000055" if (r.get("waku") or Z.waku_of(u, d["field_size"])) == 1 else "rgba(255,255,255,.45)", u, H.escape((r.get("horse_name") or "")[:4]), tag, side))
    p = pace_of(d["lap"], d["distance"])
    body = ('<div class="race"><div class="rh"><span class="rn">結果</span><span class="rd">%s %s　<b>%s%dm</b> ／ %d頭 ／ %s</span>'
            '<span class="pace p-%s"><b>実際</b> 前%.1f 後%.1f</span></div>'
            '<div class="stg">4コーナー(実際)</div><div class="board"><div class="ylab"><span>内（組の中）</span><span>外</span></div>'
            '<div class="track" style="height:%dpx"><div class="goal"></div>%s</div></div>'
            '<div class="xlab"><span>後方</span><span>中団</span><span>前　→　ゴール</span></div>'
            '<div class="kenkai"><div class="kt">通過順</div><p>4角 %s</p><p>ラップ %s</p>%s</div></div>'
            % (d["date"], H.escape(d.get("name") or ""), d["surface"], d["distance"], d["field_size"], d.get("baba") or "",
               "slow" if p["diff"] > 0.2 else ("high" if p["diff"] < -1.5 else "mid"), p["front3"], p["last3"],
               nl * Z.LANE + 24, "\n".join(hh), H.escape(d["corners"].get("4") or ""), "-".join(map(str, d["lap"])),
               ("<p>※ %s は映像などから内に置き直した(通過順の表記では外側)。</p>" % "・".join(map(str, sorted(force_in))))
               if force_in else ""))
    if d.get("surface") == "芝":
        body = body.replace('class="track"', 'class="track turf"')
    css = (Z.ROOT / "scripts" / "ana" / "zu.css").read_text(encoding="utf-8")
    css += "body{width:%dpx}.goal{right:%dpx}" % (WID + 200, 24)
    Path(a.out).write_text('<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>結果の隊列</title>'
                           '<style>%s%s</style></head><body>%s</body></html>' % (css, Z.CSS_EXTRA, body), encoding="utf-8")
    print("→", a.out)


# ---- --yoso: 予想の図に実際の1〜3着の赤丸(2026-11-29〜 スクラッチパッドの yoso.py・tab.py・shot4.js から移した) ----
ROOT = Path(__file__).resolve().parents[1]


def _ymd(date: str) -> str:
    return date.replace("-", "")


def yoso_one(date: str, place: str, rno: int, sb: list[dict], races_lines: list[tuple], morning: dict,
             outdir: Path, yon_only: bool, extra: list[str]) -> dict:
    import subprocess
    work = outdir / "work"
    work.mkdir(parents=True, exist_ok=True)
    st = {x["race_id"]: x.get("start") or "99" for x in sb}
    me = next(x for x in sb if x["place"] == place and int(x["race_id"][-2:]) == rno)
    rid, t0 = me["race_id"], me.get("start") or "99"
    res = next((json.loads(line) for d, r, line in races_lines if r == rid), None)
    if not res or not any(x.get("finish_pos") for x in res["result"]):
        print(f"  {place}{rno}R: 結果がまだ無いので飛ばす")
        return {}
    data = work / f"all_{place}_{rno}.jsonl"
    with data.open("w", encoding="utf-8") as fo:
        for d in sb:
            d = dict(d)
            d["baba"] = morning["dirt"] if d["surface"] == "ダ" else morning["turf"]
            fo.write(json.dumps(d, ensure_ascii=False) + "\n")
        for d, r, line in races_lines:   # 発走より後の当日の結果・翌日以降の結果を外す
            if d > date or (d == date and st.get(r, "99") >= t0):
                continue
            fo.write(line if line.endswith("\n") else line + "\n")
    fin = sorted([r for r in res["result"] if r.get("finish_pos")], key=lambda r: r["finish_pos"])
    top = [r["umaban"] for r in fin[:3]]
    zu_args = list(morning["zu_args"])
    if yon_only and "--yon" not in zu_args:
        zu_args += ["--yon", str(rno)]
    import importlib
    Zm = importlib.reload(Z)
    pred = {}
    ok = Zm.kawa_board

    def kb(rows, fc, n, rk, key="pos1", yon=False):
        if yon:
            pred["pos"] = {r["ub"]: r.get("pos") for r in rows}
        return ok(rows, fc, n, rk, key=key, yon=yon)
    Zm.kawa_board = kb
    out = work / f"{place}_{rno}.html"
    argv = sys.argv
    sys.argv = ["jra_tenkai_zu.py", "--race-id", rid, "--from-data", "--date", date, "--place", place, "--race-no", str(rno),
                "--pace-data", str(data), "--out", str(out)] + zu_args + \
        ["--circle", "%d:%s" % (rno, ",".join(map(str, top))), "--circle-each", "--legend-red", "1〜3着"] + extra
    try:
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            Zm.main()
    finally:
        sys.argv = argv
    data.unlink()
    pos = {u: p for u, p in pred.get("pos", {}).items() if p is not None}
    order = sorted(pos, key=lambda u: -pos[u])
    prk = {u: i + 1 for i, u in enumerate(order)}
    pd = work / f"png_{place}_{rno}"
    pd.mkdir(exist_ok=True)
    for f in pd.iterdir():
        f.unlink()
    if yon_only:
        subprocess.run(["node", str(ROOT / "scripts" / "shot_yon.js"), str(out.resolve()), str(pd.resolve()), "x"], check=True)
        dst = outdir / f"{place}_{rno}R_4kaku.png"
    else:
        subprocess.run(["node", str(ROOT / "scripts" / "shot_races.js"), str(out.resolve()), str(pd.resolve()), "x"], check=True)
        dst = outdir / f"{place}_{rno}R.png"
    pngs = sorted(f.name for f in pd.iterdir())
    if pngs:
        (pd / pngs[0]).replace(dst)
    info = {"P": place, "R": rno, "top": top, "prk": prk, "npred": len(pos), "png": str(dst.relative_to(ROOT)) if pngs else None}
    (work / f"pred_{place}_{rno}.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    print("  %s%dR 1〜3着 %s → %s" % (place, rno, ",".join(map(str, top)), info["png"]))
    return info


def _f3(lap, dist):
    m0 = dist % 200 or 200
    t, m = 0.0, 0
    for i, v in enumerate(lap):
        L = m0 if i == 0 else 200
        if m + L >= 600:
            return t + v * (600 - m) / L
        t += v
        m += L
    return t


def hyo(date: str, places: list[str], races_lines: list[tuple], outdir: Path, rnos: set[int] | None) -> None:
    """照合表(旧 tab.py)。予想の4角順位は kekka/work/pred_<場>_<R>.json、予想のペースは同じ所の HTML から。"""
    work = outdir / "work"
    circ = lambda u: chr(9311 + u)  # noqa: E731
    ds = [json.loads(line) for d, r, line in races_lines if d == date]
    for d in sorted(ds, key=lambda d: (d["place"], d["surface"], int(d["race_id"][-2:]))):
        P, R = d["place"], int(d["race_id"][-2:])
        if P not in places or (rnos and R not in rnos) or not d.get("lap") or not d.get("corners"):
            continue
        pp = work / f"pred_{P}_{R}.json"
        pr = json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {"prk": {}}
        hp = work / f"{P}_{R}.html"
        html = hp.read_text(encoding="utf-8") if hp.exists() else ""
        m = re.search(r"([SMH])\s*</b>?\s*(スロー|ミドル|ハイ)想定", html) or re.search(r"(スロー|ミドル|ハイ)想定", html)
        yp = m.group(0)[-5:] if m else "?"
        F, L = round(_f3(d["lap"], d["distance"]), 1), round(sum(d["lap"][-3:]), 1)
        df = round(F - L, 1)
        pc = "ハイ" if df <= -1 else ("スロー" if df >= 1 else "ミドル")
        ck = sorted(d["corners"], key=int)
        lane = {u: (gi, gn) for u, _, gi, gn in parse_corner(d["corners"][ck[-1]])}
        res = [r for r in d["result"] if r.get("finish_pos")]
        n = len(res)
        fin = {r["umaban"]: r["finish_pos"] for r in res}
        lead = [r["umaban"] for r in res if r["corner_pos"] and r["corner_pos"][-1] == 1]
        out = []
        for r in sorted(res, key=lambda r: r["finish_pos"])[:3]:
            p4 = r["corner_pos"][-1] if r["corner_pos"] else None
            band = "?" if p4 is None else ("前" if p4 <= n / 3 else ("中" if p4 <= 2 * n / 3 else "後"))
            gi, gn = lane.get(r["umaban"], (0, 1))
            lt = "単独" if gn == 1 else ("最内" if gi == 0 else ("大外" if gi == gn - 1 else "中")) + f"{gi + 1}/{gn}"
            pk = pr["prk"].get(str(r["umaban"]))
            ana = "穴" if (r.get("popularity") or 0) >= 6 else ""
            out.append(f"{r['finish_pos']}着{circ(r['umaban'])}{r.get('popularity')}人{ana} 予{pk}→実{p4}/{n}{band} {lt} 上{r.get('agari_rank')}")
        print(f"{P}|{d['surface']}|{R}R|{d['distance']}|{n}頭|{F}/{L}({df:+.1f}){pc}|予想{yp}|" + " ; ".join(out)
              + f"|4角先頭{''.join(circ(u) for u in lead)}→{','.join(str(fin[u]) for u in lead)}着")
        print("   C1", d["corners"][ck[0]], " C4", d["corners"][ck[-1]])


def main_yoso() -> None:
    ap = argparse.ArgumentParser(description="予想の図に実際の1〜3着の赤丸")
    ap.add_argument("--yoso", action="store_true")
    ap.add_argument("--date", required=True)
    ap.add_argument("--place", required=True, help="場(カンマで複数)")
    ap.add_argument("--race", default="", help="R(カンマで複数。省略で全鞍)")
    ap.add_argument("--yon-only", action="store_true", help="4コーナーの盤面だけを切り出した PNG(<場>_<R>R_4kaku.png)")
    ap.add_argument("--hyo", action="store_true", help="図のあとに照合表を出す")
    ap.add_argument("--hyo-only", action="store_true", help="図を作らず照合表だけ")
    ap.add_argument("--zu-extra", default="", help="jra_tenkai_zu.py に足す引数(空白区切り)")
    a = ap.parse_args()
    ymd = _ymd(a.date)
    places = [p for p in a.place.split(",") if p]
    rnos = {int(x) for x in a.race.split(",") if x.strip().isdigit()} or None
    outdir = ROOT / "data" / "zu_png" / ymd / "kekka"
    outdir.mkdir(parents=True, exist_ok=True)
    lines = []
    with (ROOT / "data" / "jra" / "races.jsonl").open(encoding="utf-8") as fi:
        for line in fi:
            if not line.strip():
                continue
            m = re.search(r'"race_id":\s*"(\d+)".*?"date":\s*"([\d-]*)"', line[:300])
            if not m:
                d = json.loads(line)
                lines.append((d.get("date") or "", d["race_id"], line))
            else:
                lines.append((m.group(2), m.group(1), line))
    if not a.hyo_only:
        sb = [json.loads(x) for x in (ROOT / "data" / "jra" / f"shutuba_{ymd}.jsonl").open(encoding="utf-8") if x.strip()]
        mo = json.loads((ROOT / "data" / "jra" / f"morning_{ymd}.json").read_text(encoding="utf-8"))["places"]
        for p in places:
            for x in sorted([x for x in sb if x["place"] == p], key=lambda x: int(x["race_id"][-2:])):
                r = int(x["race_id"][-2:])
                if rnos and r not in rnos or x.get("surface") == "障":
                    continue
                yoso_one(a.date, p, r, sb, lines, mo[p], outdir, a.yon_only, a.zu_extra.split())
    if a.hyo or a.hyo_only:
        hyo(a.date, places, lines, outdir, rnos)


if __name__ == "__main__":
    if "--yoso" in sys.argv[1:]:
        main_yoso()
    else:
        main()
