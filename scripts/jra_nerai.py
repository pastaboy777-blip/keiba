"""中央の狙い(赤・白)を機械的に選んで scripts/daily/marks_YYYYMMDD.json の nerai に書く。丸付きの図(PNG)も出せる。

    python3 scripts/jra_nerai.py --date 2026-11-29                      # 東京・京都(morning にある場のうち対応している場)
    python3 scripts/jra_nerai.py --date 2026-11-29 --place 京都 --dry-run # 書かずに表だけ
    python3 scripts/jra_nerai.py --date 2026-11-29 --png                 # 選んだうえで丸付きの図も出す
    python3 scripts/jra_nerai.py --date 2026-11-29 --png-only            # 選び直さず、今の marks の赤白で図だけ
    python3 scripts/jra_nerai.py --date 2026-11-29 --force "東京11:5,1/6,4,8" --drop "東京12:3"

前日の流れ: jra_shutuba.py → kb → jra_morning.py → このスクリプト → (--png)。人気・オッズは使わない。
(2026-11-29 までスクラッチパッドの pick.py・dump.py・nerai_png.py で回していた形をそのまま移した)

選び方(notes/live/jra_kaisai_202611_tokyo_kyoto.md の最終週の案。○番手は予想4角の順位、上がりは予想の上がり順位)
  東京ダ   : 4角1〜up番手(up=max(3, round(4×頭数/16)))を上がり順 → 上位2頭が赤。白は残り＋逃げ馬・予想4角先頭
  京都ダ   : 4角前1/3かつ上がり3位内を上がり順 → 赤2頭。逃げ馬は(赤でなければ)白の先頭
  東京芝   : 4角中団(相対0.35〜0.75)で上がり3位内 → 終い候補 の順 → 赤2頭。白は残り＋逃げ馬
  京都芝外回り: 4角前1/3(上がり順)。京都芝内回り: 4角中団より前(相対0.5以内、上がり順)
  白は3頭まで。材料なしの馬(過去走なし・条件の材料なし)は、白に空きがあれば白に入れ、入らなければ「切らず枠外」と理由に書く。
  新馬戦(全頭材料なし)は見送り。
  京都芝の内回り/外回りは、JRA公式の各鞍のページの「芝・右 外」表記で決める(3秒間隔。結果は data/jra/course_YYYYMMDD.json に残す)。
  取れないときは距離から既定(1200・2000=内、1800・2200・2400=外)。1400・1600 は取れないと止める。

引数
  --date YYYY-MM-DD   (必須)
  --place             場(カンマで複数。既定は morning_YYYYMMDD.json の場のうち東京・京都)
  --nige-shiro        11/28 より前の既定: 予想の逃げ馬・予想4角先頭を赤にしない(白止まり)。東京ダは4角2番手から。
                      marks には書かず表だけ出す(--write-nige-shiro で nerai[場]["nige_shiro"] に残す)
  --pace-data         展開図に渡すデータ(既定 data/jra/all_YYYYMMDD.jsonl)。
                      その日以降の結果の行は外して使う(前日の狙いを当日の結果で汚さない)。--keep-today で外さない
  --zu-args           jra_tenkai_zu.py へ渡す引数を morning の zu_args の代わりに使う(空白区切り)
  --force "場R:赤/白" 鞍ごとに手で決める(例 "東京11:5,1/6,4,8"。白を省くと赤だけ。複数は ; で区切るか何度も書く)
  --drop  "場R:馬番"  その馬を候補から消す(例 "東京12:3,10")
  --overwrite-minaoshi 手で見直した鞍(marks の races に "minaoshi" がある鞍)も上書きする(既定は赤白を残す)
  --dry-run           marks に書かない
  --marks PATH        読み書きする marks(既定 scripts/daily/marks_YYYYMMDD.json。確かめるときに写しへ書く)
  --png               書いたあとで丸付きの図を出す → data/zu_png/YYYYMMDD/nerai/<場>_<R>R.png(HTML も同じ所)
  --png-only          選ばずに、今の marks の赤白で図だけ出す
  --zu-extra          図だけに足す jra_tenkai_zu.py の引数(例 "--circle2-one --legend-white 相手")

marks に書く形(場ごと): {"circle": "R:赤;…", "circle2": "R:白;…", "circle_each": true,
  "races": {"R": {"k": "ダ1600", "red": [...], "white": [...], "why": "…"}}}。既にある鍵(red_mae など)は残す。
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
JRA = ROOT / "data" / "jra"
M = "⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱"
RULE_PLACES = ("東京", "京都")
JYO = {"東京": "05", "京都": "08"}
SOTO_DEFAULT = {1200: False, 2000: False, 1800: True, 2200: True, 2400: True}   # 京都芝: 1400・1600 は取得必須


# ---- 展開図から鞍ごとの材料を抜く(旧 dump.py) -----------------------------------------------------
def dump_place(date: str, place: str, data: str, zu_args: list[str]) -> list[dict]:
    """jra_tenkai_zu.py を同じプロセスで回し、build() の結果(予想の4角・上がり順位・候補の札・逃げ馬)を鞍ごとに返す。"""
    import jra_tenkai_zu as Z
    Z = importlib.reload(Z)   # 場ごとに大域変数をまっさらにする
    cap = []
    _b = Z.build

    def wb(*a, **k):
        fc, rows, rk = _b(*a, **k)
        cap.append((k.get("dist"), k.get("surface"), rows, rk, fc))
        return fc, rows, rk
    Z.build = wb
    with tempfile.TemporaryDirectory() as td:
        argv = sys.argv
        sys.argv = ["jra_tenkai_zu.py", "--day", date, "--place", place, "--pace-data", data,
                    "--out", str(Path(td) / "x.html")] + zu_args
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                Z.main()
        finally:
            sys.argv = argv
    res = []
    for dist, surf, rows, rk, fc in cap:
        r1, r4, _ = Z.nk_ranks(rows)
        hn = sorted([r for r in rows if r.get("hana") is not None], key=lambda r: -r["hana"])
        known = sorted([r for r in rows if r.get("pos") is not None], key=lambda r: (-r["pos"], r["ub"]))
        o4 = {r["ub"]: i + 1 for i, r in enumerate(known)}
        hs = [{"ub": r["ub"], "name": r["name"], "pos": r.get("pos"), "o4": o4.get(r["ub"]), "ag": rk.get(r["ub"]),
               "nashi": r.get("pos") is None and not r.get("jnashi"), "jnashi": bool(r.get("jnashi")),
               "kouho": r.get("kouho") or []} for r in sorted(rows, key=lambda r: r["ub"])]
        res.append({"rno": fc._rno, "surface": surf, "dist": dist, "n": len(rows), "n_known": len(known),
                    "nige": hn[0]["ub"] if hn else None, "horses": hs})
    return res


# ---- 京都芝の内回り/外回り(JRA公式の各鞍のページ) ----------------------------------------------------
class Fetch:
    def __init__(self):
        import requests
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "nankeiba-research/0.1 (personal use)"
        self.last = 0.0

    def post(self, url: str, cname: str) -> str:
        w = 3.0 - (time.time() - self.last)
        if w > 0:
            time.sleep(w)
        self.last = time.time()
        r = self.s.post(url, data={"cname": cname}, timeout=30)
        r.raise_for_status()
        return r.content.decode("shift_jis", errors="replace")


def _course_text(html: str) -> str | None:
    body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    m = re.search(r"コース：\s*[\d,]+\s*メートル\s*（([^）]*)）", body)
    return m.group(1).strip() if m else None


def fetch_courses(ymd: str, want: set[str]) -> dict[str, str]:
    """race_id → 「芝・右 外」などのコース表記。出馬表(accessD)を先に、無ければ結果(accessS)をたどる。"""
    f, got = Fetch(), {}
    rx = r"pw01%s\d{2}(\d{2})(\d{4})(\d{2})(\d{2})(\d{2})(\d{8})/"

    def rid(c, k):
        m = re.match(rx % k, c)
        return f"{m.group(2)}{m.group(1)}{m.group(3)}{m.group(4)}{m.group(5)}" if m else None
    try:   # 出馬表(当日・前日はここにある)
        U = "https://www.jra.go.jp/JRADB/accessD.html"
        for d in sorted(set(c for c in re.findall(r"(pw01drl\d+/[0-9A-F]{2})", f.post(U, "pw01dli00/F3")) if ymd in c)):
            for c in sorted(set(re.findall(r"(pw01dde\d+/[0-9A-F]{2})", f.post(U, d)))):
                r = rid(c, "dde")
                if r in want and r not in got:
                    t = _course_text(f.post(U, c))
                    if t:
                        got[r] = t
    except Exception as e:  # noqa: BLE001
        print("  出馬表から取れず:", e, file=sys.stderr)
    if want - set(got):   # 結果のページ(過去の日)
        try:
            sys.path.insert(0, str(ROOT / "src"))
            from nankeiba.scraping.jra_official import links, month_checksums
            U = "https://www.jra.go.jp/JRADB/accessS.html"
            ck = month_checksums(f.post(U, "pw01skl00999999/B3"))
            y, m = int(ymd[:4]), int(ymd[4:6])
            prefix = "pw01skl00" if (y, m) >= (2026, 11) else "pw01skl10"
            for d in [c for c in links(f.post(U, f"{prefix}{y:04d}{m:02d}/{ck[f'{y % 100:02d}{m:02d}']}"), "pw01srl") if ymd in c]:
                for c in links(f.post(U, d), "pw01sde"):
                    r = rid(c, "sde")
                    if r in want and r not in got:
                        t = _course_text(f.post(U, c))
                        if t:
                            got[r] = t
        except Exception as e:  # noqa: BLE001
            print("  結果のページから取れず:", e, file=sys.stderr)
    return got


def kyoto_soto(ymd: str, races: list[dict]) -> dict[int, bool]:
    """京都芝の鞍 → 外回りか。キャッシュ data/jra/course_YYYYMMDD.json。"""
    cache_p = JRA / f"course_{ymd}.json"
    cache = json.loads(cache_p.read_text(encoding="utf-8")) if cache_p.exists() else {}
    need = {r["race_id"]: r for r in races}
    miss = {k for k in need if k not in cache}
    if miss:
        got = fetch_courses(ymd, miss)
        if got:
            cache.update(got)
            cache_p.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    out = {}
    for k, r in need.items():
        rno = int(k[-2:])
        if k in cache:
            out[rno] = "外" in cache[k]
            print(f"  京都{rno}R 芝{r['distance']} 公式「{cache[k]}」→ {'外回り' if out[rno] else '内回り'}")
        elif r["distance"] in SOTO_DEFAULT:
            out[rno] = SOTO_DEFAULT[r["distance"]]
            print(f"  京都{rno}R 芝{r['distance']} 公式が取れず、距離から既定で {'外回り' if out[rno] else '内回り'}")
        else:
            sys.exit(f"京都{rno}R 芝{r['distance']}m の内回り/外回りが JRA 公式から取れません(1400・1600 は既定を置かない)。"
                     f" data/jra/course_{ymd}.json に \"{k}\": \"芝・右 外\" のように書けば続けられます")
    return out


# ---- 選び方(旧 pick.py) ----------------------------------------------------------------------
def pick(place: str, r: dict, soto: bool | None, old: bool, drop: set[int]) -> dict:
    rno, sf, n, nk = int(r["rno"]), r["surface"], r["n"], r["n_known"]
    hs = [h for h in r["horses"] if h["ub"] not in drop]
    kn = [h for h in hs if h["o4"]]
    nashi = [h["ub"] for h in hs if h["nashi"] or h["jnashi"]]
    if not kn:
        return dict(r=rno, k=f"{sf}{r['dist']}", red=[], white=[], why="新馬戦(全頭材料なし)→見送り")
    rel = lambda h: (h["o4"] - 1) / max(1, nk - 1)  # noqa: E731
    ag = lambda h: h["ag"] if h["ag"] else 99  # noqa: E731
    nige = r["nige"]
    sento = min(kn, key=lambda h: h["o4"])["ub"]
    front_ng = set()
    if place == "東京" and sf == "ダ":
        up = max(3, round(4 * n / 16))
        cand = sorted([h for h in kn if (2 if old else 1) <= h["o4"] <= up], key=lambda h: (ag(h), h["o4"]))
        front_ng = {nige, sento}
        rule = f"4角{2 if old else 1}〜{up}番手"
    elif place == "京都" and sf == "ダ":
        cand = sorted([h for h in kn if h["o4"] <= n / 3 and ag(h) <= 3], key=lambda h: (ag(h), h["o4"]))
        front_ng = {nige}
        rule = "4角前1/3かつ上がり3位内"
    elif place == "東京":
        c1 = sorted([h for h in kn if 0.35 <= rel(h) <= 0.75 and ag(h) <= 3], key=ag)
        c2 = sorted([h for h in kn if "終い候補" in h["kouho"] and h not in c1], key=ag)
        cand = c1 + c2
        front_ng = {nige}
        rule = "4角中団(0.35〜0.75)で上がり3位内／終い候補"
    elif soto:
        cand = sorted([h for h in kn if h["o4"] <= n / 3], key=lambda h: (ag(h), h["o4"]))
        rule = "外回り: 4角前1/3(上がり順)"
    else:
        cand = sorted([h for h in kn if rel(h) <= 0.5], key=lambda h: (ag(h), h["o4"]))
        rule = "内回り: 4角中団より前(上がり順)"
    front_ng -= drop
    cu = [h["ub"] for h in cand]
    red = [u for u in cu if not (old and u in front_ng)][:2]   # 11/28 以降: 逃げ馬も条件を満たせば赤。白の埋め(front_ng)は前のとおり
    white = []
    if place == "京都" and sf == "ダ" and nige and nige not in red and nige not in drop:
        white.append(nige)
    white += [u for u in cu if u not in red and u not in white]
    if front_ng:
        white += [u for u in sorted(front_ng, key=lambda u: u != nige) if u not in red and u not in white]
    white = white[:3]
    if nashi and len(nashi) <= 3 - len(white):
        white += nashi
    why = rule
    if nashi and not set(nashi) <= set(white):
        why += f"／材料なし{''.join(M[u] for u in nashi)}は切らず枠外"
    return dict(r=rno, k=f"{sf}{r['dist']}", red=red, white=white, why=why, nige=nige, sento=sento)


def circ_str(races: dict, key: str) -> str:
    return ";".join(f"{r}:{','.join(map(str, v[key]))}" for r, v in sorted(races.items(), key=lambda kv: int(kv[0])) if v.get(key))


def parse_hand(specs: list[str]) -> dict:
    out = {}
    for s in specs:
        for one in s.split(";"):
            m = re.match(r"\s*(\D+?)(\d+)R?:(.*)$", one)
            if m:
                out[(m.group(1), int(m.group(2)))] = m.group(3).strip()
    return out


def prep_data(src: Path, date: str, keep_today: bool) -> str:
    """その日以降の結果の行を外したデータ(出馬表の行=結果なしは残す)。"""
    if keep_today:
        return str(src)
    fd, tmp = tempfile.mkstemp(suffix=".jsonl", prefix="nerai_")
    with os.fdopen(fd, "w", encoding="utf-8") as fo, src.open(encoding="utf-8") as fi:
        for line in fi:
            m = re.search(r'"date":\s*"(\d{4}-\d{2}-\d{2})"', line[:400])
            if m and m.group(1) >= date and '"source": "jra.go.jp shutuba"' not in line:
                continue
            fo.write(line)
    return tmp


def make_png(date: str, place: str, nerai: dict, data: str, zu_args: list[str], extra: list[str]) -> None:
    from jra_morning import shoot
    ymd = date.replace("-", "")
    work = ROOT / "data" / "zu_png" / ymd / "nerai"
    work.mkdir(parents=True, exist_ok=True)
    args = zu_args + ["--circle", nerai["circle"], "--circle2", nerai["circle2"]] + \
        (["--circle-each"] if nerai.get("circle_each") else []) + ["--aite-label", "相手"] + extra
    (work / f"args_{place}.txt").write_text("\n".join(args) + "\n", encoding="utf-8")
    out = work / f"zu_{place}.html"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "jra_tenkai_zu.py"), "--day", date, "--place", place,
                        "--pace-data", data, "--out", str(out)] + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-3000:])
    shoot(out, work, place)
    for f in sorted(work.glob(f"{place}_*R.png")):
        print("  →", f.relative_to(ROOT))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--date", required=True)
    ap.add_argument("--place", default="")
    ap.add_argument("--nige-shiro", action="store_true")
    ap.add_argument("--write-nige-shiro", action="store_true")
    ap.add_argument("--pace-data")
    ap.add_argument("--keep-today", action="store_true")
    ap.add_argument("--zu-args")
    ap.add_argument("--force", action="append", default=[])
    ap.add_argument("--drop", action="append", default=[])
    ap.add_argument("--overwrite-minaoshi", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--marks", help="書く先の marks(既定 scripts/daily/marks_YYYYMMDD.json)")
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--png-only", action="store_true")
    ap.add_argument("--zu-extra", default="")
    a = ap.parse_args()
    ymd = a.date.replace("-", "")
    morning = json.loads((JRA / f"morning_{ymd}.json").read_text(encoding="utf-8"))["places"]
    places = [p for p in (a.place.split(",") if a.place else morning) if p]
    for p in places:
        if p not in RULE_PLACES:
            print(f"{p}: 選び方が決まっていない場なので飛ばす(東京・京都のみ)")
    places = [p for p in places if p in RULE_PLACES]
    marks_p = Path(a.marks) if a.marks else ROOT / "scripts" / "daily" / f"marks_{ymd}.json"
    marks = json.loads(marks_p.read_text(encoding="utf-8")) if marks_p.exists() else {}
    data = prep_data(Path(a.pace_data or JRA / f"all_{ymd}.jsonl"), a.date, a.keep_today)
    force, drop = parse_hand(a.force), {k: {int(x) for x in v.split(",") if x.strip().isdigit()} for k, v in parse_hand(a.drop).items()}
    try:
        for p in places:
            zu_args = a.zu_args.split() if a.zu_args is not None else morning[p]["zu_args"]
            if a.png_only:
                make_png(a.date, p, marks["nerai"][p], data, zu_args, a.zu_extra.split())
                continue
            rows = dump_place(a.date, p, data, zu_args)
            soto = {}
            if p == "京都" and any(r["surface"] == "芝" for r in rows):
                sb = [json.loads(line) for line in (JRA / f"shutuba_{ymd}.jsonl").open(encoding="utf-8") if line.strip()]
                soto = kyoto_soto(ymd, [x for x in sb if x["place"] == p and x["surface"] == "芝"])
            nerai = marks.setdefault("nerai", {}).setdefault(p, {})
            races = nerai.setdefault("races", {})
            shiro = {}
            for r in sorted(rows, key=lambda r: int(r["rno"])):
                rno = int(r["rno"])
                x = pick(p, r, soto.get(rno), a.nige_shiro, drop.get((p, rno), set()))
                key, cur = str(rno), races.get(str(rno), {})
                note = ""
                if (p, rno) in force:
                    rd, _, wh = force[(p, rno)].partition("/")
                    x["red"] = [int(u) for u in rd.split(",") if u.strip().isdigit()]
                    x["white"] = [int(u) for u in wh.split(",") if u.strip().isdigit()]
                    x["why"] += "／手で指定(--force)"
                    note = " (--force)"
                elif "minaoshi" in cur and not a.overwrite_minaoshi:
                    note = f"  ※手で見直し済みのため残す(自動は 赤{''.join(M[u] for u in x['red']) or '—'} 白{''.join(M[u] for u in x['white']) or '—'})"
                    x = dict(x, red=cur.get("red", []), white=cur.get("white", []), why=cur.get("why", x["why"]))
                print(p, f"{rno:>2}R", x["k"], "赤", "".join(M[u] for u in x["red"]) or "—",
                      "白", "".join(M[u] for u in x["white"]) or "—", x["why"] + note)
                if a.nige_shiro:
                    shiro[key] = {"red": x["red"], "white": x["white"], "why": x["why"]}
                else:
                    races[key] = dict(cur, k=x["k"], red=x["red"], white=x["white"], why=x["why"])
            if a.nige_shiro:
                if a.write_nige_shiro:
                    nerai["nige_shiro"] = shiro
                else:
                    continue
            nerai["circle"], nerai["circle2"] = circ_str(races, "red"), circ_str(races, "white")
            nerai.setdefault("circle_each", True)
        if not a.dry_run and not a.png_only and (not a.nige_shiro or a.write_nige_shiro):
            marks_p.write_text(json.dumps(marks, ensure_ascii=False, indent=1), encoding="utf-8")
            print("→", marks_p)
        if a.png and not a.png_only:
            for p in places:
                make_png(a.date, p, marks["nerai"][p], data, a.zu_args.split() if a.zu_args is not None else morning[p]["zu_args"],
                         a.zu_extra.split())
    finally:
        if data != str(a.pace_data or JRA / f"all_{ymd}.jsonl"):
            os.unlink(data)


if __name__ == "__main__":
    main()
