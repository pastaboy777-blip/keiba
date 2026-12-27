"""中央の展開図を1コマンドで出す(note 用の幅800px PNG と、文章を書くための読み下し)。ネットには出ない。

    python3 scripts/jra_dasu.py --date 2026-12-20                                # 全場の10〜12R(出馬表 shutuba_ にある鞍)
    python3 scripts/jra_dasu.py --date 2026-12-20 --kura 中山11 阪神11 --katachi zen,1kaku,4kaku,namae
    python3 scripts/jra_dasu.py --date 2026-12-20 --maru                          # marks_YYYYMMDD.json の赤白で丸
    python3 scripts/jra_dasu.py --date 2026-12-20 --kura 阪神11 --aka 1,5 --shiro 3   # 手で丸(marks は書き換えない)

--katachi  zen=1角・4角を上下に積んだ全体(既定) / 1kaku・4kaku=その盤面だけに見出し帯 / namae=馬の絵なしの4角
--sagenai-nashi  「穴 下げない」の札を盤面から見えなくする(配置は動かない)
出力は out/note/YYYYMMDD/(--out で変更)。図と一緒に必ず yomi_中山11.md(読み下し)を作る。
★ 図についての文章は読み下しからだけ書く。盤面は場ごとに左右・上下の向きが変わるので、図を目で読まない。
前もって jra_morning.py を回しておく(data/jra/ の morning_・all_・shutuba_ を読む)。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "jra"
MEN = ("zen", "1kaku", "4kaku", "namae")
HABA = 800
OBI = ("前1/3", "中", "後ろ1/3")


def maru(u) -> str:
    return chr(9311 + u) if 1 <= u <= 20 else str(u)


def run(cmd):
    p = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError("失敗: %s\n%s" % (" ".join(map(str, cmd[:2])), (p.stderr or p.stdout)[-2000:]))


def obi(jun, n) -> str:
    return OBI[(jun - 1) * 3 // max(1, n)]


def ugoki(j1, j4) -> str:
    d = j1 - j4
    return "%d→%d番手(%s)" % (j1, j4, "%dつ前へ" % d if d > 0 else "%dつ後ろへ" % -d if d < 0 else "変わらず")


def yomi(e, date, place, title, *, nomi=None, marks_note, sagenai_nashi, koushin) -> str:
    """読み下し。e は jra_tenkai_zu.py --dump-ichi の1鞍ぶん(図に描いた値そのもの)。順位は計算し直さない。"""
    rn, n = e["race"], e["n"]
    b1, b4 = e["1kaku"], e["4kaku"]
    nm = {u["ub"]: u["name"] for u in b1["uma"]}
    j1, j4 = ({u["ub"]: u["jun"] for u in b["uma"]} for b in (b1, b4))
    iro = {**{u: "赤" for u in e["aka"]}, **{u: "白" for u in e["shiro"]}}
    na = lambda us: "、".join("%s%s" % (maru(u), nm[u]) for u in us) or "なし"  # noqa: E731
    o = ["**文章はこの表からだけ書く。図の左右を目で読まない。**", "",
         "# %s（%s %s%dm・%d頭）" % (title, date, e["surface"], e["dist"], n), "",
         "- %s（馬場 %s。元データの更新 %s）" % (e["jiten"], (e["baba"] or "-") + ("（仮・前開催日のもの）" if e.get("kari") else ""), koushin)]
    pace = "%s想定" % e["pace"] + ("・確度 %s" % e["conf"] if e.get("conf") else "")
    if e.get("est"):
        t = e["est"]
        pace += "・推定 %d:%04.1f（前3F %.1f・上がり %.1f）" % (*divmod(round(t["time"], 1), 60), t["front3"], t["last3"])
    if e.get("pace_hide"):
        pace += "（図ではペースの札を消してある）"
    o += ["- ペース: " + pace,
          "- 荒れ方: " + ("、".join("%s（%s）" % (a, b) for a, b in e["arekata"]) or "札なし"),
          "- 赤: %s ／ 白: %s（%s）" % (na(e["aka"]), na(e["shiro"]), marks_note),
          "- 逃げ馬（図の見出し）: %s%s ／ ハナ候補の上位: %s" % (na([e["nige"]] if e["nige"] else []),
                                                "（%sも並ぶ）" % maru(e["narabu"]) if e.get("narabu") else "", na(e["hana"])),
          "- 上がり: " + ("、".join("%d位 %s%s" % (r, maru(u), nm[u]) for u, r in e["agari"]) or "なし"),
          "- 図の見出し「道中で順位が上がる」: " + ("、".join("%s%s +%d" % (maru(u), nm[u], d) for u, d in e["agaru"]) or "なし"),
          "- 図の見出し「穴 道中で下げない」: " + na(e["ana"]), "",
          "## 順位の動き（1枚目→4コーナー。盤面に描いた全馬の並び）", ""]
    us = sorted(j4, key=lambda u: (j4[u], u))
    for lab, sel in (("前へ", sorted((u for u in us if j1[u] > j4[u]), key=lambda u: j4[u] - j1[u])),
                     ("後ろへ", sorted((u for u in us if j1[u] < j4[u]), key=lambda u: j1[u] - j4[u])),
                     ("変わらず", [u for u in us if j1[u] == j4[u]])):
        o.append("- %s: %s" % (lab, "、".join("%s%s %d→%d" % (maru(u), nm[u], j1[u], j4[u]) for u in sel) or "なし"))
    last = max(j1.values()), max(j4.values())
    o += ["- 先頭: 1枚目 %s ／ 4コーナー %s" % (na([u for u in j1 if j1[u] == 1]), na([u for u in j4 if j4[u] == 1])),
          "- 最後方: 1枚目 %s ／ 4コーナー %s" % (na([u for u in j1 if j1[u] == last[0]]), na([u for u in j4 if j4[u] == last[1]]))]
    if any(u["zairyo_nashi"] for u in b1["uma"] + b4["uma"]):
        o.append("- 材料なし・条件の材料なし・古い材料の馬は仮の位置。図の見出しの「＋いくつ」はこの馬を抜いて数えるので、上の数字とずれることがある")
    nd = {u["ub"]: u["uchi_dan"] for u in nomi["4kaku"]["uma"]} if nomi else {}
    for b, lab in ((b1, "1枚目の盤面＝%s" % b1["kado"]), (b4, "2枚目の盤面＝4コーナー")):
        yon = b is b4
        zure = yon and any(nd.get(u["ub"], u["uchi_dan"]) != u["uchi_dan"] for u in b["uma"])
        o += ["", "## " + lab, "",
              "向き: **%sが前・%sが内**（スタンドから見た向き）。段は全部で%d段。" % (b["mae"], b["uchi"], b["dan"]), "",
              "| 前から | 帯 | 内から | 馬 | 1枚目→4コーナー | 位置 | 丸 | 札 |" + (" 馬名だけの図の段 |" if zure else ""),
              "|--:|---|---|---|---|--:|---|---|" + ("---|" if zure else "")]
        dou = [u["jun"] for u in b["uma"]]
        for u in b["uma"]:
            fuda = [t for t in u["fuda"] if not (sagenai_nashi and t == "穴 下げない")]
            if u["ao"]:
                fuda.append("青矢印(押し上げ)")
            o.append("| %d%s | %s | %d段目 | %s%s | %s | %.2f | %s | %s |"
                     % (u["jun"], "(並び)" if dou.count(u["jun"]) > 1 else "", obi(u["jun"], n), u["uchi_dan"], maru(u["ub"]),
                        u["name"], ugoki(j1[u["ub"]], j4[u["ub"]]), 1 - u["f"], iro.get(u["ub"], ""), "・".join(fuda))
                     + (" %d段目 |" % nd[u["ub"]] if zure else ""))
    o += ["", "読み方: 位置は 0.00=盤面の先頭の端、1.00=後ろの端。帯は頭数で3等分。文章は細かい順位でなく帯で書く。",
          "段は名前が重ならないようにずらした盤面の段。段が外寄りでも「外を回る」とは限らないので、段の細かい差は書かない。"]
    return "\n".join(o) + "\n"


def one_place(p, races, a, st, names, marks, work, out) -> list:
    ymd = a.date.replace("-", "")
    allp = DATA / f"all_{ymd}.jsonl"
    circ, note = [], "marks なし"
    if a.aka or a.shiro:
        circ = ["--circle", "%d:%s" % (races[0], a.aka), "--circle2", "%d:%s" % (races[0], a.shiro), "--circle-each"]
        note = "手で指定。図に丸あり"
    elif marks:
        circ = ["--circle", marks.get("circle", ""), "--circle2", marks.get("circle2", "")]
        circ += ["--circle-each"] if marks.get("circle_each") else []
        note = "marks_%s.json。" % ymd + ("図に丸あり" if a.maru else "図に丸は描いていない")
    base = [sys.executable, ROOT / "scripts/jra_tenkai_zu.py", "--day", a.date, "--place", p, "--pace-data", allp] + st["zu_args"]
    base += ["--baba-kari"] if st.get("kari") else []
    base += [] if "--yon" in base else ["--yon", "all"]
    base += [] if "--nankan" in base else ["--nankan"]
    base += ["--tate"] + ((circ + ["--aite-label", "相手"]) if a.kaku_maru else [])

    def draw(tag, extra):
        html, js = work / f"{p}_{tag}.html", work / f"{p}_{tag}.json"
        run(base + extra + ["--out", html, "--dump-ichi", js])
        return html, json.loads(js.read_text(encoding="utf-8"))["races"]
    kata = [k for k in MEN if k in a.kata]
    got = {}
    with ThreadPoolExecutor(2) as ex:
        fs = {}
        if set(kata) - {"namae"}:
            fs["zen"] = ex.submit(draw, "zen", [])
        if "namae" in kata:
            fs["namae"] = ex.submit(draw, "namae", ["--namae-nomi"])
        got = {k: f.result() for k, f in fs.items()}
    main, nomi = got.get("zen") or got["namae"], got.get("namae") if "zen" in got else None
    for r in races:
        e = main[1].get(str(r))
        if not e:
            raise RuntimeError(f"{p}{r}R が展開図にありません(all_{ymd}.jsonl に出馬表が無い)")
        bad = {int(x) for x in f"{a.aka},{a.shiro}".split(",") if x} - {u["ub"] for u in e["1kaku"]["uma"]}
        if bad:
            raise RuntimeError(f"{p}{r}R に馬番 {sorted(bad)} はいません")
    sfx = ("_maru" if a.kaku_maru else "") + ("_sagenainashi" if a.sagenai_nashi else "")
    jobs, made = {}, {r: [] for r in races}
    for r in races:
        e = main[1][str(r)]
        title = f"{p}{r}R {names.get((p, r)) or e['name']}"
        for k in kata:
            dst = out / f"{ymd}_{p}{r}_{k}{sfx}.png"
            men = "4kaku" if k == "namae" else k
            kado = "" if k == "zen" else e[men]["kado"]
            html = got["namae" if k == "namae" else "zen"][0]
            raw = work / dst.name
            jobs.setdefault(str(html), []).append({"race": r, "men": men, "title": f"{title}　{kado}", "path": str(raw)})
            made[r].append(dst)
    jf = work / f"{p}_jobs.json"
    jf.write_text(json.dumps([{"html": h, "sagenaiNashi": a.sagenai_nashi, "shots": s} for h, s in jobs.items()],
                             ensure_ascii=False), encoding="utf-8")
    run(["node", ROOT / "scripts/shot_dasu.js", jf])
    from PIL import Image
    koushin = dt.datetime.fromtimestamp(allp.stat().st_mtime, dt.timezone(dt.timedelta(hours=9))).strftime("%m/%d %H:%M")
    files = []
    for r in races:
        for dst in made[r]:
            im = Image.open(work / dst.name).convert("RGB")
            im.resize((HABA, round(im.height * HABA / im.width)), Image.LANCZOS).save(dst, optimize=True)
        e = dict(main[1][str(r)], kari=bool(st.get("kari")))
        if not a.kaku_maru and marks:   # 丸を描かない図でも、読み下しには marks の赤白を書く
            for key, src in (("aka", "circle"), ("shiro", "circle2")):
                e[key] = next((sorted(int(x) for x in q.split(":")[1].split(",") if x)
                               for q in marks.get(src, "").split(";") if q and int(q.split(":")[0]) == r), [])
        y = out / f"yomi_{p}{r}.md"
        y.write_text(yomi(e, a.date, p, f"{p}{r}R {names.get((p, r)) or e['name']}", nomi=nomi[1][str(r)] if nomi else None,
                          marks_note=note, sagenai_nashi=a.sagenai_nashi, koushin=koushin), encoding="utf-8")
        files += made[r] + [y]
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--kura", nargs="+", help="中山11 阪神11 のように。省略時は全場の10〜12Rのうち出馬表にある鞍")
    ap.add_argument("--katachi", default="zen", help="zen,1kaku,4kaku,namae をカンマで(既定 zen)")
    ap.add_argument("--maru", action="store_true", help="marks_YYYYMMDD.json の赤白で丸を付ける")
    ap.add_argument("--aka", default="", help="赤丸の馬番(1鞍だけのとき。marks は書き換えない)")
    ap.add_argument("--shiro", default="", help="白丸の馬番(同上)")
    ap.add_argument("--sagenai-nashi", action="store_true", help="「穴 下げない」の札を盤面から見えなくする")
    ap.add_argument("--out", help="出力先(既定 out/note/YYYYMMDD/)")
    a = ap.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
        ap.error("--date は YYYY-MM-DD")
    ymd = a.date.replace("-", "")
    a.kata = [k for k in a.katachi.split(",") if k]
    if not a.kata or set(a.kata) - set(MEN):
        ap.error("--katachi は %s から" % ",".join(MEN))
    for x in (a.aka, a.shiro):
        if x and not re.fullmatch(r"\d+(,\d+)*", x):
            ap.error("--aka / --shiro は 1,5 のように")
    if set(filter(None, a.aka.split(","))) & set(filter(None, a.shiro.split(","))):
        ap.error("赤と白に同じ馬がいます")
    for f in ("morning", "all", "shutuba"):
        p = DATA / (f"{f}_{ymd}" + (".json" if f == "morning" else ".jsonl"))
        if not p.exists():
            ap.error(f"{p} がありません。先に jra_morning.py --date {a.date} を回してください")
    places = json.loads((DATA / f"morning_{ymd}.json").read_text(encoding="utf-8"))["places"]
    names, shougai = {}, set()   # 障害は展開図を作らない
    for ln in (DATA / f"shutuba_{ymd}.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            d = json.loads(ln)
            names[(d["place"], int(d["race_id"][-2:]))] = d["name"]
            if d.get("surface") not in ("芝", "ダ"):
                shougai.add((d["place"], int(d["race_id"][-2:])))
    want: dict[str, list[int]] = {}
    if a.kura:
        for k in a.kura:
            m = re.fullmatch(r"(\D+?)(\d{1,2})R?", k)
            if not m or m.group(1) not in places:
                ap.error(f"{k} が読めません。場は {'・'.join(places)}、形は 中山11")
            rs = want.setdefault(m.group(1), [])
            if int(m.group(2)) not in rs:
                rs.append(int(m.group(2)))
    else:
        for p in places:
            rs = [r for r in (10, 11, 12) if (p, r) in names]
            if rs:
                want[p] = rs
    for p in list(want):
        for r in [r for r in want[p] if (p, r) in shougai]:
            print(f"{p}{r}R は障害戦なので展開図なし（飛ばした）")
            want[p].remove(r)
        if not want[p]:
            del want[p]
    if not want:
        ap.error("出す鞍がありません(出馬表に10〜12Rが無い)")
    if (a.aka or a.shiro) and sum(map(len, want.values())) != 1:
        ap.error("--aka / --shiro は --kura で1鞍だけ指定したときに使います")
    mp = ROOT / "scripts" / "daily" / f"marks_{ymd}.json"
    nerai = json.loads(mp.read_text(encoding="utf-8")).get("nerai", {}) if mp.exists() else {}
    a.kaku_maru = bool(a.maru or a.aka or a.shiro)
    if a.maru and not (a.aka or a.shiro):
        for p in want:
            if not nerai.get(p):
                ap.error(f"--maru: {mp.name} に {p} の赤白がありません")
    out = Path(a.out).resolve() if a.out else ROOT / "out" / "note" / ymd
    out.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="jra_dasu_") as td, ThreadPoolExecutor(3) as ex:
            fs = [ex.submit(one_place, p, rs, a, places[p], names, nerai.get(p), Path(td), out) for p, rs in want.items()]
            files = [f for x in fs for f in x.result()]
    except RuntimeError as e:
        sys.exit(str(e))
    for f in files:
        print(f)


if __name__ == "__main__":
    main()
