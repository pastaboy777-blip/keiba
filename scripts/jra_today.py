"""当日の終わった鞍の結果を JRA公式から取り込み、展開図を作り直す(後半の鞍に「今日ここまでの傾向」が入る)。

    python3 scripts/jra_today.py --date 2026-11-15 --png
    python3 scripts/jra_today.py --date 2026-11-15 --png --baba 京都=重 --baba-dirt 京都=不   # 昼に馬場が変わった
    python3 scripts/jra_today.py --date 2026-11-15 --place 福島 --extra '--circle 7:11 --circle2 7:15,10'
    python3 scripts/jra_today.py --date 2026-11-15 --place 東京 --yon 12 --png   # 12R に4コーナーの盤面も付ける
    python3 scripts/jra_today.py --date 2026-11-15 --uchi-ue --no-fetch   # 盤面を常に内が上に(朝の config の uchi_ue も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-15 --place 東京 --yon 12 --nankan --png   # 南関の図の見せ方(朝の config の nankan も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-23 --no-fetch --nashi-ushiro   # 過去走のない馬を前のとおり最後方に(朝の config の nashi_ushiro も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-23 --no-fetch --jouken-ushiro  # 条件の材料なしの馬を特別扱いしない(config の jouken_ushiro も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-28 --no-fetch --furui-nashi    # 古い材料(近5走より前・2年以内の同条件の走)を使わない(config の furui_nashi も持ち越す)
    python3 scripts/jra_today.py --date 2026-12-05 --no-fetch --zenso-mae      # 前走の1角が予想よりはっきり前の馬を前に寄せる(試し。config の zenso_mae も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-30 --no-fetch --yon-note       # 4コーナーの盤面の下の「前後＝…内外＝…」の注記を前のとおり出す(config の yon_note も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-29 --no-fetch --base-noclass   # 時計の基準をクラスで分けない(config の base_noclass も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-29 --no-fetch --base-class1    # 同じクラスの基準が1鞍でもそのまま使う(config の base_class1 も持ち越す)
    python3 scripts/jra_today.py --date 2026-11-30 --kekka-tsuki               # 結果を前のとおり月の一覧だけからたどる(日付が変わると前日分が取れない)
    python3 scripts/jra_today.py --date 2026-12-05 --sokuhou-nokosu            # 速報のまま入った鞍を取り直さない(前のとおり)
    python3 scripts/jra_today.py --date 2026-11-29 --no-fetch --kako-old       # 「過去の回」を前のとおり名前の部分一致だけで拾う(config の kako_old も持ち越す)

1) 結果ページ(今週の一覧＋月の一覧 → 開催日 → レース)から、その日の終わった鞍を data/jra/races.jsonl に足す(3秒間隔、済みは飛ばす)
   取り込み済みでも、走った馬の上がり3F・通過順、または鞍のラップが空の「速報」の鞍は取り直し、同じ行を差し替える
   (2026-12-05 中山11R が速報段階で入り、上がりが空のまま残った)。確定済みの鞍は触らない。
   --sokuhou-nokosu で前のとおり取り込み済みは飛ばす。--no-fetch では取り直しの対象の鞍を表示するだけ
   2周する鞍(中山の芝3600)の通過順の文字列は見出しが「1コーナー(2周目)」なので、それも拾う(--nishume-nashi で前のとおり拾わない)
   日付が変わったあとの前日分も今週の一覧から取れる。--kekka-tsuki で前のとおり月の一覧(pw01skl00)だけ
2) data/jra/all_YYYYMMDD.jsonl = 出馬表(data/jra/shutuba_YYYYMMDD.jsonl。先頭) + 取り込み後の races.jsonl
   - 出馬表の行を先に置く: jra_tenkai_zu.py は同じ race_id の最初の行をその鞍として使うので、
     終わった鞍も予想は出馬表の行で組まれ、結果(実際の頭数・馬場・着順)は混ざらない。
     結果の行は後ろにあり、後半の鞍の「今日ここまでの傾向」・ペースの当日のずれに使われる
   - 出馬表の行の馬場は朝の値(data/jra/morning_YYYYMMDD.json)で埋める。--baba/--baba-dirt があればそれで上書き
3) scripts/daily/zu_jra_YYYYMMDD_<場>.html を作り直す
   - data/jra/morning_YYYYMMDD.json(scripts/jra_morning.py が残す)があれば、場ごとに朝と同じ
     時計の基準・丸などで作る。--baba/--baba-dirt で馬場を変えた場は、時計の基準をその馬場で選び直し、
     その馬場と基準を morning_YYYYMMDD.json に書き戻す(丸などは残す。次の作り直しでは指定不要)
   - 無ければ今までどおり(--extra だけ)
   - --extra は朝の引数の後ろに足す
4) 丸の候補の一覧(jra_morning.py と同じ)を画面に出し、data/jra/kouho_YYYYMMDD.txt に保存
5) --png で 1鞍ずつのPNG(data/zu_png/YYYYMMDD/<場>_<R>R.png)も作り直す。2分割(split)は作り直さない
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import jra_official_harvest as H  # noqa: E402
from jra_morning import BABA_LONG, base_args, kouho_path, kouho_report, parse_baba, shoot  # noqa: E402
from nankeiba.scraping.jra_official import links, month_checksums, parse_race, race_id_of  # noqa: E402


def day_pages(f, ymd: str, month_only: bool = False) -> list[str]:
    """指定日の開催日ページ(pw01srl…YYYYMMDD/XX)の cname を返す。

    既定: 今週の結果一覧(pw01sli00。直近数週の開催日が並ぶ)と月の一覧の両方から集める。
    月の一覧は pw01skl00(今月)/pw01skl10(過ぎた月)の両方を試す。
    日付が12/1に変わると 11月の pw01skl00 は「パラメータエラー」になり、pw01skl10 にはまだ
    前日(11/30)の開催日が載っていなかった(2026-12-01 確認)。今週の一覧には載っている。
    month_only=True(--kekka-tsuki)は前のとおり pw01skl00 の月の一覧だけ。"""
    search = f.post(H.SEARCH)
    ck = month_checksums(search)
    yymm = ymd[2:6]
    if month_only:
        return [d for d in links(f.post(f"pw01skl00{ymd[:6]}/{ck[yymm]}"), "pw01srl") if ymd in d]
    days = set()
    for sli in sorted(set(re.findall(r"(pw01sli00/[0-9A-F]{2})", search))):
        days |= {d for d in links(f.post(sli), "pw01srl") if d[-11:-3] == ymd}
    if yymm in ck:
        for pre in ("pw01skl00", "pw01skl10"):
            h = f.post(f"{pre}{ymd[:6]}/{ck[yymm]}")
            if "パラメータエラー" in h:
                continue
            days |= {d for d in links(h, "pw01srl") if d[-11:-3] == ymd}
            break
    # 同じ開催日が別のチェックサムで重なっても、開催(場・回・日)ごとに1つにする
    by_kai = {}
    for d in sorted(days):
        by_kai.setdefault(d.split("/")[0][9:], d)
    return sorted(by_kai.values())


def sokuhou(d: dict) -> list[str]:
    """取り込み済みの鞍が JRA の速報段階のまま入っているか。欠けているものを返す(空なら確定)。

    走った馬(タイムのある馬)のうち、上がり3F(agari)・通過順(corner_pos)が空の馬がいるか、ラップが空なら速報。
    もともと入らないものは見ない: 障害はラップが無い。新潟の芝1000(直線)は通過順が無い。
    鞍の通過順の文字列(corners)は見ない。中山の芝3600(2周)は確定後も空のまま(2023〜2025年も空)で、
    見ると毎回取り直しになるため。"""
    fin = [r for r in d.get("result") or [] if r.get("time")]
    miss = []
    if not d.get("lap") and d.get("surface") != "障":
        miss.append("ラップ")
    if any(r.get("agari") is None for r in fin):
        miss.append("上がり")
    chokusen = d.get("place") == "新潟" and d.get("surface") == "芝" and d.get("distance") == 1000
    if not chokusen and any(not r.get("corner_pos") for r in fin):
        miss.append("通過順")
    return miss


def sokuhou_of_day(data: Path, ymd: str) -> dict[str, list[str]]:
    """races.jsonl のうち、その日の速報の鞍 {race_id: 欠けているもの}"""
    out = {}
    for l in open(data, encoding="utf-8"):
        if not l.strip():
            continue
        d = json.loads(l)
        if str(d.get("date", "")).replace("-", "") == ymd and sokuhou(d):
            out[d["race_id"]] = sokuhou(d)
    return out


def replace_rows(data: Path, new: dict[str, dict]) -> None:
    """races.jsonl の race_id が new にある行を、同じ位置のまま差し替える(一時ファイル→置き換え)"""
    lines = data.read_text(encoding="utf-8").splitlines(keepends=True)
    tmp = data.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fo:
        for l in lines:
            if l.strip():
                rid = json.loads(l)["race_id"]
                if rid in new:
                    l = json.dumps(new.pop(rid), ensure_ascii=False) + "\n"
            fo.write(l)
    tmp.replace(data)


def fetch_results(ymd: str, data: Path, month_only: bool = False, sokuhou_nokosu: bool = False,
                  nishume: bool = True) -> int:
    """sokuhou_nokosu=True(--sokuhou-nokosu)は前のとおり、取り込み済みの鞍は速報のままでも取り直さない。
    nishume=False(--nishume-nashi)は前のとおり、2周する鞍の「Nコーナー(2周目)」の通過順を拾わない。"""
    soku = {} if sokuhou_nokosu else sokuhou_of_day(data, ymd)
    have = {json.loads(l)["race_id"] for l in open(data) if l.strip()} - set(soku)
    for rid, miss in sorted(soku.items()):
        print(f"速報のまま入っている鞍 {rid}(空: {'・'.join(miss)}) → 取り直す", flush=True)
    f = H.Fetcher(3.0)
    new = 0
    redo = {}
    days = day_pages(f, ymd, month_only)
    if not days:
        print(f"{ymd} の開催日ページが見つかりません(今週の一覧・月の一覧とも)", file=sys.stderr)
    with data.open("a", encoding="utf-8") as fo:
        for day in days:
            for c in links(f.post(day), "pw01sde"):
                rid = race_id_of(c)
                if not rid or c[-11:-3] != ymd or rid in have:
                    continue
                d = parse_race(f.post(c), rid, nishume)
                if d and d["result"] and all(r.get("time") for r in d["result"][:3]) and d.get("lap"):
                    if rid in soku:   # 速報の鞍: 欠けが減ったときだけ同じ行を差し替える(ファイルの末尾には足さない)
                        miss = sokuhou(d)
                        if len(miss) < len(soku[rid]):
                            redo[rid] = d
                            print("取り直し", d["place"], int(rid[-2:]), "R",
                                  f"(まだ空: {'・'.join(miss)})" if miss else "(確定)", flush=True)
                        else:
                            print("取り直し", d["place"], int(rid[-2:]), "R",
                                  f"まだ速報(空: {'・'.join(miss)})。次に回したときにまた取りに行く", flush=True)
                        have.add(rid)
                        continue
                    fo.write(json.dumps(d, ensure_ascii=False) + "\n")
                    have.add(rid)
                    new += 1
                    print("結果", d["place"], int(rid[-2:]), "R", flush=True)
    if redo:
        n = len(redo)
        replace_rows(data, redo)
        print(f"速報から取り直して差し替えた鞍 {n}")
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--place", help="作り直す場(省略で出馬表にある全場。カンマで複数)")
    ap.add_argument("--extra", default="", help="jra_tenkai_zu.py に渡す追加の引数(朝の設定の後ろに足す)")
    ap.add_argument("--baba", default="", help='芝の馬場を上書き "京都=重"(昼に馬場が変わったとき)')
    ap.add_argument("--baba-dirt", default="", help="ダートの馬場を上書き(書かない場は朝の値)")
    ap.add_argument("--png", action="store_true", help="1鞍ずつのPNGも作り直す")
    ap.add_argument("--yon", default="", help='4コーナーの盤面も出す R(jra_tenkai_zu.py --yon。"12"・"3,12"・"all")')
    ap.add_argument("--uchi-ue", action="store_true", help="盤面を常に内(ラチ側)が上にする(jra_tenkai_zu.py --uchi-ue)")
    ap.add_argument("--nankan", action="store_true", help="南関の図と同じ見せ方(jra_tenkai_zu.py --nankan)。朝の config の \"nankan\" は mark_args で持ち越す")
    ap.add_argument("--obi", action="store_true", help="--nankan の盤面に前・中・後ろの帯を塗る(jra_tenkai_zu.py --obi)。朝の config の \"obi\" は mark_args で持ち越す")
    ap.add_argument("--nashi-ushiro", action="store_true", help="過去走のない馬を前のとおり最後方に置く(jra_tenkai_zu.py --nashi-ushiro)。朝の config の \"nashi_ushiro\" は mark_args で持ち越す")
    ap.add_argument("--jouken-ushiro", action="store_true", help="条件の材料なしの馬を特別扱いしない(jra_tenkai_zu.py --jouken-ushiro)。朝の config の \"jouken_ushiro\" は mark_args で持ち越す")
    ap.add_argument("--furui-nashi", action="store_true", help="古い材料を使わない(jra_tenkai_zu.py --furui-nashi)。朝の config の \"furui_nashi\" は mark_args で持ち越す")
    ap.add_argument("--zenso-mae", action="store_true", help="前走の1角が予想よりはっきり前の馬を前に寄せる(jra_tenkai_zu.py --zenso-mae。既定はオフ)。朝の config の \"zenso_mae\" は mark_args で持ち越す")
    ap.add_argument("--kako-old", action="store_true", help="「過去の回」を前のとおりレース名の部分一致だけで拾う(jra_tenkai_zu.py --kako-old)。朝の config の \"kako_old\" は mark_args で持ち越す")
    ap.add_argument("--yon-note", action="store_true", help="4コーナーの盤面の下の「前後＝…内外＝…」の注記を出す(jra_tenkai_zu.py --yon-note)。朝の config の \"yon_note\" は mark_args で持ち越す")
    ap.add_argument("--base-noclass", action="store_true", help="時計の基準をクラスで分けない(jra_tenkai_zu.py --base-noclass)。朝の config の \"base_noclass\" は mark_args で持ち越す")
    ap.add_argument("--base-class1", action="store_true", help="同じクラスの基準の鞍が1鞍でもそのまま使う(jra_tenkai_zu.py --base-class1)。朝の config の \"base_class1\" は mark_args で持ち越す")
    ap.add_argument("--kekka-tsuki", action="store_true", help="結果を前のとおり月の一覧(pw01skl00)だけからたどる。日付が変わると前日分が取れないことがある")
    ap.add_argument("--sokuhou-nokosu", action="store_true", help="前のとおり、取り込み済みの鞍は速報(上がり・通過順・ラップが空の馬がいる)のままでも取り直さない")
    ap.add_argument("--nishume-nashi", action="store_true", help="前のとおり、2周する鞍(中山の芝3600など)の「Nコーナー(2周目)」の通過順の文字列を拾わない")
    ap.add_argument("--no-fetch", action="store_true", help="結果を取りに行かず、作り直しだけ(取り直しの対象になる速報の鞍は表示する)")
    a = ap.parse_args()
    ymd = a.date.replace("-", "")
    jra = ROOT / "data" / "jra"
    data = jra / "races.jsonl"
    over_t, over_d = parse_baba(a.baba), parse_baba(a.baba_dirt)
    if a.no_fetch and not a.sokuhou_nokosu:   # 乾式: 次に取りに行ったときに取り直す鞍を見せるだけ
        for rid, miss in sorted(sokuhou_of_day(data, ymd).items()):
            print(f"速報のまま入っている鞍 {rid}(空: {'・'.join(miss)}) → 次の取り込みで取り直す")
    if not a.no_fetch:
        try:
            print(f"新しく取り込んだ鞍 {fetch_results(ymd, data, a.kekka_tsuki, a.sokuhou_nokosu, not a.nishume_nashi)}")
        except Exception as e:   # 取れなくても図の作り直しはする
            print(f"結果の取り込みに失敗: {e!r}", file=sys.stderr)

    sb = jra / f"shutuba_{ymd}.jsonl"
    shutuba = [json.loads(l) for l in open(sb, encoding="utf-8") if l.strip()]
    races_text = data.read_text(encoding="utf-8")
    races = [json.loads(l) for l in races_text.splitlines() if l.strip()]
    done = {d["race_id"] for d in races}

    mp = jra / f"morning_{ymd}.json"
    mdoc = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {"date": a.date, "places": {}}
    morning = mdoc.setdefault("places", {})
    if morning:
        print("朝の設定:", mp.relative_to(ROOT))
    else:
        print("朝の設定なし(--extra だけで作ります)")
    turf = {p: m["turf"] for p, m in morning.items()} | over_t
    dirt = {p: m["dirt"] for p, m in morning.items()} | over_d
    fill = bool(morning or over_t or over_d)

    # --baba/--baba-dirt で変えた場は、時計の基準を選び直して morning_YYYYMMDD.json に書き戻す
    # (丸などの mark_args は残す)。次の作り直しで指定し直さなくてよいように。
    desc_by_place = {}
    for p in sorted(set(over_t) | set(over_d)):
        t = turf.get(p, "良")
        dd = dirt.get(p, t)
        bb, desc_by_place[p] = base_args(races, p, {"芝": t, "ダ": dd}, a.date)
        m = morning.setdefault(p, {"mark_args": []})
        mark = m.get("mark_args", [])
        m.update({"turf": t, "dirt": dd, "base_args": bb, "mark_args": mark, "zu_args": bb + mark})
    if desc_by_place:
        mp.write_text(json.dumps(mdoc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{mp.relative_to(ROOT)} に書き戻し: " + " / ".join(
            f"{p} 芝{BABA_LONG[morning[p]['turf']]}・ダ{BABA_LONG[morning[p]['dirt']]}"
            f"({' '.join(morning[p]['base_args'])})" for p in desc_by_place))

    allp = jra / f"all_{ymd}.jsonl"
    with allp.open("w", encoding="utf-8") as fo:
        for d in shutuba:
            if fill:
                d = dict(d)
                p = d["place"]
                t = turf.get(p, "良")
                d["baba"] = dirt.get(p, t) if d.get("surface") == "ダ" else t
            fo.write(json.dumps(d, ensure_ascii=False) + "\n")
        fo.write(races_text)
        if races_text and not races_text.endswith("\n"):
            fo.write("\n")
    print(f"今日の結果あり {sum(1 for d in shutuba if d['race_id'] in done)}/{len(shutuba)} 鞍")

    places = sorted({d["place"] for d in shutuba})
    if a.place:
        places = [p for p in places if p in a.place.split(",")]
    pngdir = ROOT / "data" / "zu_png" / ymd
    if a.png:
        pngdir.mkdir(parents=True, exist_ok=True)
    for p in places:
        m = morning.get(p)
        args = []
        if m or p in over_t or p in over_d:
            t = turf.get(p, "良")
            dd = dirt.get(p, t)
            args += m["base_args"]
            if p in desc_by_place:
                note = f"芝{BABA_LONG[t]}・ダ{BABA_LONG[dd]}で選び直し: {desc_by_place[p]}"
            else:
                note = f"朝の基準(芝{BABA_LONG[t]}・ダ{BABA_LONG[dd]})"
            args += (m or {}).get("mark_args", [])
            print(f"[{p}] {note}  丸など {' '.join((m or {}).get('mark_args', [])) or 'なし'}", flush=True)
        out = ROOT / "scripts" / "daily" / f"zu_jra_{ymd}_{p}.html"
        cmd = [sys.executable, str(ROOT / "scripts" / "jra_tenkai_zu.py"), "--day", a.date, "--place", p,
               "--pace-data", str(allp), "--out", str(out), "--dump-kouho", str(kouho_path(ymd, p))] + args + shlex.split(a.extra)
        if a.yon:
            cmd += ["--yon", a.yon]
        if a.uchi_ue and "--uchi-ue" not in cmd:   # 朝の mark_args に入っていれば二重に付けない
            cmd.append("--uchi-ue")
        if a.nankan and "--nankan" not in cmd:   # 朝の mark_args に入っていれば二重に付けない
            cmd.append("--nankan")
        if a.obi and "--obi" not in cmd:
            cmd.append("--obi")
        if a.nashi_ushiro and "--nashi-ushiro" not in cmd:
            cmd.append("--nashi-ushiro")
        if a.jouken_ushiro and "--jouken-ushiro" not in cmd:
            cmd.append("--jouken-ushiro")
        if a.furui_nashi and "--furui-nashi" not in cmd:
            cmd.append("--furui-nashi")
        if a.zenso_mae and "--zenso-mae" not in cmd:
            cmd.append("--zenso-mae")
        if a.kako_old and "--kako-old" not in cmd:
            cmd.append("--kako-old")
        if a.yon_note and "--yon-note" not in cmd:
            cmd.append("--yon-note")
        if a.base_noclass and "--base-noclass" not in cmd:
            cmd.append("--base-noclass")
        if a.base_class1 and "--base-class1" not in cmd:
            cmd.append("--base-class1")
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-3000:])
            print(f"[{p}] 失敗", file=sys.stderr)
            continue
        print("→", out.relative_to(ROOT))
        if a.png:
            shoot(out, pngdir, p)
            print("→", (pngdir / f"{p}_*R.png").relative_to(ROOT))
    kp = kouho_report(a.date)   # 丸の候補(場ごとの JSON をまとめて data/jra/kouho_YYYYMMDD.txt)
    if kp:
        print("→", kp.relative_to(ROOT))


if __name__ == "__main__":
    main()
