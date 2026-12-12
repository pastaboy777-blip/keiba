"""中央の毎日の流れをコマンド1つで回す(前日の準備・当日・翌日の検証)。中身は既存のスクリプトを順に呼ぶだけ。

    python3 scripts/jra_day.py zenjitsu --date 2026-12-05             # 前日: 出馬表→馬番の確認→kb→馬場→展開図→狙い→丸付きの図
    python3 scripts/jra_day.py tojitsu  --date 2026-12-05             # 当日: 馬場の取り直し→結果の取り込み→結果の赤丸図・照合表→赤白の集計
    python3 scripts/jra_day.py kensho   --date 2026-12-05             # 翌日: 12Rまで取り込み→照合表→検証ノートの下書き
    python3 scripts/jra_day.py zenjitsu --date 2026-12-05 --dry-run   # 何を呼ぶかだけ表示(ネットに出ない)
    python3 scripts/jra_day.py zenjitsu --date 2026-12-05 --zenso-mae # 展開図を --zenso-mae(前走前の寄せ。試し)で作る

zenjitsu(前日の準備)
  1. jra_shutuba.py --date D            出馬表(取る前の shutuba_YYYYMMDD.jsonl は退避し、止まるときは戻す)
  2. 馬番の確認                          全鞍に馬番が入っていなければ、入っている鞍/入っていない鞍を出して止まる(推測で振らない)
  3. kb_jra.py --date D                 厩舎の話。どの鞍も3頭以下(ログイン切れの形)なら、その旨を出し、
                                         取れた分(danwa_YYYYMMDD.jsonl と raw の該当ページ)を退避して kb なしで続ける。
                                         kb.conf が無い・403/429/503 で止まったときも kb なしで続ける。--no-kb で飛ばす
  4. 馬場                                JRA公式の馬場情報(/JRADB/accessJ.html CNAME=pw01iwtS3/CD の JSON)に D の分があればそれ。
                                         無ければ各場の直近の発表(同じ JSON の前の日付)、それも無ければ races.jsonl の
                                         その場の直近の開催日(7日以内)の最終鞍の馬場、それも無ければ良。決めた根拠を表示。
                                         --baba / --baba-dirt を書いた場はそれを使う(書式は jra_morning.py と同じ)
  5. jra_morning.py --date D --baba … --baba-dirt … --nankan --yon all
  6. jra_nerai.py --date D               狙い(赤・白)を marks に書く(東京・京都のみ対応。ほかの場は jra_nerai.py が飛ばす)
  7. jra_nerai.py --date D --png-only    丸付きの図
  8. 表示: 各場の11R・12Rの PNG のパス、狙い一覧(R・芝ダ距離・赤・白)
tojitsu(当日)
  1. 馬場情報を取り直し、朝の設定(data/jra/morning_YYYYMMDD.json)と比べる
  2. jra_today.py --date D --png [--baba 場=X --baba-dirt 場=Y]   違う場があれば --baba を付けて作り直す(結果の取り込みも同じ呼び出しでする)
  3. jra_kekka_zu.py --yoso --date D --place <朝の場> --hyo       終わった鞍の結果の赤丸図と照合表
  4. 照合の集計: ペースの当たり・4角先頭の1着・赤/白の3着内と1着(分子/分母)
kensho(翌日)
  1. jra_today.py --date D               12Rまでの結果の取り込み(図の作り直しもされる)。取れていない鞍を表示
  2. jra_kekka_zu.py --yoso --date D --place <場> --hyo
  3. 下書き → notes/live/YYYYMMDD_jra_kensho.md。既にあれば上書きせず notes/live/YYYYMMDD_jra_kensho_shita.md
     (--out で行き先を決める)。自動で書くのは 鞍ごとの1〜3着・集計・場芝ダのまとめ・赤白だけ。
     「外したところ・読み違い」「次に向けて」は人が書く欄として空けておく
  4. jra_zure.py --date D --place <場>   予想の並び(1角・4角)と実際の並びのずれの表を、下書きの「外したところ」の前に足す。
                                         見るのはこの日だけ。--zure-nashi で足さない(前の下書きとバイト一致)

共通
  --dry-run  何を呼ぶかだけ表示(ネットに出ない・ファイルを書かない)
  --no-fetch kensho: JRA公式に結果を取りに行かない(jra_today.py --no-fetch。結果は kb_jra_harvest.py --kekka で入れておく)
  --shutuba-nokosu  zenjitsu: JRA公式の出馬表を取らず、既にある shutuba_YYYYMMDD.jsonl(kb_jra_harvest.py の出力など)を使う。
             馬場も --baba で全場を書けば JRA公式に出ない(書かない場があると公式の馬場情報を取りに行く)
  --sokuhou-nokosu  jra_today.py に --sokuhou-nokosu を渡す(速報のまま入った鞍を取り直さない。前のとおり)
  --zenso-mae  jra_morning.py / jra_today.py に --zenso-mae を渡す(前走の1角が予想1角より0.2以上前の馬を前に寄せる。
             既定はオフ。オン/オフの比べは scripts/jra_maede_hikaku.py)
  JRA公式は3秒以上、競馬ブックは5秒以上あける(呼ぶスクリプトの中でもあけている)。
  403/429/503 が出たら止める(kb だけは kb なしで続ける)。kb.conf の中身は表示しない。
  人気・オッズは予想に使わない。照合の集計はその日だけ(過去の開催と比べない)。
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import date as Date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "scripts"
JRA = ROOT / "data" / "jra"
KB = ROOT / "data" / "kb"
NOTES = ROOT / "notes" / "live"
PY = sys.executable
UA = "nankeiba-research/0.1 (personal use)"
BABA_NORM = {"良": "良", "稍": "稍", "稍重": "稍", "重": "重", "不": "不", "不良": "不"}
PLACES = ["札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉"]
MARU = "⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
STOP_CODES = ("403", "429", "503")
_last_jra = [0.0]


class Stop(Exception):
    pass


def maru(u) -> str:
    return MARU[u] if isinstance(u, int) and 0 < u < len(MARU) else str(u)


def ymd_of(d: str) -> str:
    return d.replace("-", "")


# ---- 呼び出し -------------------------------------------------------------------------------------
def show(cmd: list[str]) -> str:
    return " ".join(shlex.quote(str(c)) if not str(c).startswith(str(S)) else "scripts/" + Path(c).name for c in cmd[1:]) \
        if cmd and cmd[0] == PY else " ".join(map(str, cmd))


def run(cmd: list[str], dry: bool, jra: bool = False, kb: bool = False, check: bool = True) -> tuple[int, str]:
    """1本呼ぶ。出力はそのまま流しつつ集める。jra/kb は前のアクセスから間をあける。"""
    print(f"\n$ python3 {show(cmd)}", flush=True)
    if dry:
        return 0, ""
    if jra or kb:
        w = (5.5 if kb else 3.0) - (time.time() - _last_jra[0])
        if w > 0:
            time.sleep(w)
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    buf = []
    for line in p.stdout:
        sys.stdout.write(line)
        sys.stdout.flush()
        buf.append(line)
    rc = p.wait()
    if jra or kb:
        _last_jra[0] = time.time()
    out = "".join(buf)
    if check and rc != 0:
        raise Stop(f"{Path(cmd[1]).name} が止まった(終了コード {rc})")
    if jra and re.search(r"HTTP (%s)" % "|".join(STOP_CODES), out):
        raise Stop(f"{Path(cmd[1]).name} で JRA から {'/'.join(STOP_CODES)} のどれかが返った。ここで止める")
    return rc, out


# ---- JRA公式の馬場情報 ---------------------------------------------------------------------------
def jra_get(url: str, data: dict | None = None) -> bytes:
    import requests
    w = 3.0 - (time.time() - _last_jra[0])
    if w > 0:
        time.sleep(w)
    try:
        r = (requests.post(url, data=data, headers={"User-Agent": UA}, timeout=30, allow_redirects=False) if data
             else requests.get(url, headers={"User-Agent": UA}, timeout=30, allow_redirects=False))
    finally:
        _last_jra[0] = time.time()
    if str(r.status_code) in STOP_CODES:
        raise Stop(f"JRA公式 HTTP {r.status_code} {url}。ここで止める")
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {url}")
    return r.content


def baba_happyo() -> list[dict]:
    """JRA公式の馬場情報。[{place, ymd, weather, turf, dirt}]。取れなければ []。
    JSON の kaisai_info の各要素は sort(A/B/C)・kaisai_ymd・weather・ba_s(芝)・ba_d(ダ)。
    sort は馬場情報のページ(/keiba/baba/)の場のタブの順(index.html=A, index2.html=B, …)なので、タブから場を引く。"""
    try:
        js = json.loads(jra_get("https://www.jra.go.jp/JRADB/accessJ.html", {"CNAME": "pw01iwtS3/CD"}).decode("shift_jis", "replace"))
    except Stop:
        raise
    except Exception as e:  # noqa: BLE001
        print(f"  馬場情報の JSON が取れない: {e!r}")
        return []
    info = js.get("kaisai_info") or []
    if not info:
        print("  JRA公式の馬場情報: kaisai_info が空(発表中の開催なし)")
        return []
    tabs = []
    try:
        h = jra_get("https://www.jra.go.jp/keiba/baba/").decode("shift_jis", "replace")
        m = re.search(r'class="kaisai_tab">(.*?)</div>\s*</div>', h, re.S)
        tabs = re.findall(r"([^<>\s]+)競馬場</a>", m.group(1) if m else "")
    except Stop:
        raise
    except Exception as e:  # noqa: BLE001
        print(f"  馬場情報のページ(場のタブ)が取れない: {e!r}")
    out = []
    for e in info:
        place = next((p for v in e.values() if isinstance(v, str) for p in PLACES if p in v), None)
        s = str(e.get("sort") or "")
        if not place and len(s) == 1 and s.isalpha() and ord(s.upper()) - 65 < len(tabs):
            place = tabs[ord(s.upper()) - 65]
        if not place:
            print(f"  場が決められない馬場情報: sort={s} ymd={e.get('kaisai_ymd')}")
            continue
        out.append({"place": place, "ymd": str(e.get("kaisai_ymd") or ""), "weather": e.get("weather") or "",
                    "turf": BABA_NORM.get(str(e.get("ba_s") or "").strip(), ""),
                    "dirt": BABA_NORM.get(str(e.get("ba_d") or "").strip(), ""),
                    "raw": f"天候{e.get('weather') or '-'}・芝{e.get('ba_s') or '-'}・ダ{e.get('ba_d') or '-'}"})
    return out


def last_result_baba(place: str, date: str) -> tuple[str, dict] | None:
    """races.jsonl のその場の、D より前7日以内の最後の開催日の最終鞍の芝・ダの馬場。"""
    d0 = Date.fromisoformat(date)
    lo = (d0 - timedelta(days=7)).isoformat()
    best: dict[str, tuple] = {}
    with (JRA / "races.jsonl").open(encoding="utf-8") as f:
        for line in f:
            m = re.search(r'"date":\s*"([\d-]+)"', line)
            if not m or not (lo <= m.group(1) < date) or f'"place": "{place}"' not in line:
                continue
            d = json.loads(line)
            if d.get("place") != place or d.get("surface") not in ("芝", "ダ") or not d.get("baba"):
                continue
            k = (d["date"], d["race_id"])
            if d["surface"] not in best or k > best[d["surface"]][0]:
                best[d["surface"]] = (k, BABA_NORM.get(d["baba"], d["baba"]))
    if not best:
        return None
    day = max(v[0][0] for v in best.values())
    return day, {sf: v[1] for sf, v in best.items() if v[0][0] == day}


# 2026-12-05 修正: JRA公式の JSON に D の枠だけあって中身が空(天候-・芝-・ダ-)のとき、前日の発表を飛ばして
# 「発表なし→良」に落ちていた(12/6 中京。12/5 の発表は芝良・ダ稍重)。空の枠は数えない。前の動きは --baba-kara-nokosu
BABA_KARA_NOKOSU = False


def decide_baba(date: str, places: list[str], man_t: dict, man_d: dict) -> dict[str, dict]:
    """場ごとに {turf, dirt, why}。"""
    ymd = ymd_of(date)
    hp = baba_happyo() if any(p not in man_t for p in places) else []
    out = {}
    for p in places:
        mine = sorted([h for h in hp if h["place"] == p and h["ymd"] <= ymd and (h["turf"] or BABA_KARA_NOKOSU)],
                      key=lambda h: h["ymd"])
        if p in man_t:
            t, d, why = man_t[p], man_d.get(p, man_t[p]), "手で指定(--baba)"
        elif mine and mine[-1]["ymd"] == ymd and mine[-1]["turf"]:
            h = mine[-1]
            t, d, why = h["turf"], h["dirt"] or h["turf"], f"JRA公式 {ymd} の発表({h['raw']})"
        elif mine and mine[-1]["turf"]:
            h = mine[-1]
            t, d, why = h["turf"], h["dirt"] or h["turf"], f"JRA公式の直近の発表 {h['ymd']}({h['raw']})。{ymd} の分はまだ無い"
        else:
            lr = last_result_baba(p, date)
            if lr:
                day, bb = lr
                t = bb.get("芝") or bb.get("ダ")
                d = bb.get("ダ") or t
                why = f"JRA公式に発表なし。races.jsonl の{p}の直近の開催 {day} の最終鞍の馬場(芝{bb.get('芝', '-')}・ダ{bb.get('ダ', '-')})"
            else:
                t, d, why = "良", "良", "JRA公式に発表なし・7日以内の同じ場の開催なし → 既定の良"
        if p in man_d and p not in man_t:
            d, why = man_d[p], why + "。ダは手で指定(--baba-dirt)"
        out[p] = {"turf": t, "dirt": d, "why": why}
    return out


def parse_baba_arg(s: str) -> dict[str, str]:
    out = {}
    for part in filter(None, (s or "").replace("、", ",").split(",")):
        k, _, v = part.partition("=")
        if v.strip() not in BABA_NORM:
            sys.exit(f"馬場が読めません: {part}(良/稍/重/不)")
        out[k.strip()] = BABA_NORM[v.strip()]
    return out


# ---- 出馬表・kb ----------------------------------------------------------------------------------
def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()] if p.exists() else []


def check_umaban(rows: list[dict]) -> tuple[list[str], list[str]]:
    ok, ng = [], []
    for d in sorted(rows, key=lambda d: (d["place"], int(d["race_id"][-2:]))):
        tag = f"{d['place']}{int(d['race_id'][-2:])}R"
        nums = [h.get("umaban") for h in d.get("result") or []]
        good = bool(nums) and all(isinstance(u, int) and u > 0 for u in nums) and len(set(nums)) == len(nums)
        (ok if good else ng).append(f"{tag}({len(nums)}頭)" if good else tag)
    return ok, ng


def kb_step(date: str, dry: bool) -> None:
    ymd = ymd_of(date)
    path = KB / f"danwa_{ymd}.jsonl"
    try:
        rc, out = run([PY, str(S / "kb_jra.py"), "--date", date], dry, kb=True, check=False)
    except Exception as e:  # noqa: BLE001
        print(f"  kb: 呼び出しに失敗({e!r})。kb なしで続ける")
        return
    if dry:
        print("  (kb: どの鞍も3頭以下ならログイン切れとみて退避し、kb なしで続ける)")
        return
    if rc != 0:
        print(f"  kb: kb_jra.py が止まった(終了コード {rc}。kb.conf が無いなど)。kb なしで続ける")
        return
    if re.search(r"中止:\s*HTTP", out):
        print("  kb: 競馬ブックが 403/429/503 などを返したので kb_jra.py が中止した。kb なしで続ける")
    recs = read_jsonl(path)
    if recs and max(len(r.get("horses") or []) for r in recs) <= 3:
        ts = datetime.now().strftime("%H%M%S")
        dst = KB / f"danwa_{ymd}_part3_{ts}.jsonl"
        path.replace(dst)
        rawdst = KB / "raw" / f"taihi_{ymd}_{ts}"
        rawdst.mkdir(parents=True, exist_ok=True)
        n = 0
        for r in recs:
            f = KB / "raw" / f"danwa_{r.get('kb_id')}.html"
            if f.exists():
                f.replace(rawdst / f.name)
                n += 1
        print(f"  kb: 取れた頭数がどの鞍も3頭以下({len(recs)}鞍)。ログイン切れの形。cookie(scripts/ana/kb.conf)を入れ直してから kb_jra.py を回し直すこと")
        print(f"      途中データを退避: {dst.relative_to(ROOT)}、raw {n}本 → {rawdst.relative_to(ROOT)}。kb なしで続ける")
    elif recs:
        print(f"  kb: {len(recs)}鞍 取れた(1鞍の頭数 最大{max(len(r.get('horses') or []) for r in recs)})")
    else:
        print("  kb: 取れた鞍なし。kb なしで続ける")


# ---- 照合 ---------------------------------------------------------------------------------------
HYO_RE = re.compile(r"^(\S+?)\|(芝|ダ)\|(\d+)R\|(\d+)\|(\d+)頭\|([\d.]+)/([\d.]+)\(([+\-][\d.]+)\)(スロー|ミドル|ハイ)\|予想(.*?)\|(.*)\|4角先頭(.*?)→(.*?)着$")
TOP_RE = re.compile(r"(\d+)着(\S)(\S*?)人(穴?) 予(\S*?)→実(\S*?)/(\d+)(\S) (\S+) 上(\S+)")


def parse_hyo(out: str) -> list[dict]:
    rows = []
    for line in out.splitlines():
        m = HYO_RE.match(line.strip())
        if not m:
            continue
        P, sf, R, dist, n, F, L, df, pc, yp, tops, lead, leadfin = m.groups()
        yp = (re.search(r"スロー|ミドル|ハイ", yp) or [None])[0]
        top = []
        for t in tops.split(" ; "):
            mm = TOP_RE.match(t.strip())
            if mm:
                fin, u, pop, ana, pk, p4, nn, band, lt, ag = mm.groups()
                top.append({"fin": int(fin), "u": u, "pop": pop, "ana": bool(ana), "pk": pk, "p4": p4, "band": band, "lane": lt, "agari": ag})
        rows.append({"P": P, "sf": sf, "R": int(R), "dist": int(dist), "n": int(n), "F": F, "L": L, "pc": pc, "yp": yp,
                     "top": top, "lead": lead, "leadfin": [int(x) for x in leadfin.split(",") if x.strip().isdigit()]})
    return sorted(rows, key=lambda r: (r["P"], r["sf"], r["R"]))


def day_results(date: str) -> dict[tuple, dict]:
    out = {}
    with (JRA / "races.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if f'"{date}"' not in line[:400] and f'"{date}"' not in line:
                continue
            d = json.loads(line)
            if d.get("date") != date:
                continue
            if any(r.get("finish_pos") for r in d.get("result") or []):
                out[(d["place"], int(d["race_id"][-2:]))] = d
    return out


def akashiro(date: str) -> tuple[list[str], list[str]]:
    """marks の nerai の赤・白の着順。(集計の行, 鞍ごとの行)。"""
    mp = S / "daily" / f"marks_{ymd_of(date)}.json"
    if not mp.exists():
        return [f"赤・白: {mp.relative_to(ROOT)} が無い(狙いを付けていない日)"], []
    ne = json.loads(mp.read_text(encoding="utf-8")).get("nerai") or {}
    res = day_results(date)
    agg = {c: {"n": 0, "in3": 0, "win": 0, "kura": 0, "kura_win": 0, "kura_in3": 0} for c in ("red", "white")}
    lines = []
    for P, v in ne.items():
        if P.startswith("_") or not isinstance(v, dict):
            continue
        for R, x in sorted((v.get("races") or {}).items(), key=lambda kv: int(kv[0])):
            d = res.get((P, int(R)))
            if not d:
                continue
            fin = {r["umaban"]: r.get("finish_pos") for r in d["result"]}
            parts = []
            for c, nm in (("red", "赤"), ("white", "白")):
                us = [u for u in x.get(c) or [] if u in fin]
                if not us:
                    continue
                a = agg[c]
                fs = [fin[u] for u in us]
                a["n"] += len(us)
                a["in3"] += sum(1 for f in fs if f and f <= 3)
                a["win"] += sum(1 for f in fs if f == 1)
                a["kura"] += 1
                a["kura_win"] += int(1 in fs)
                a["kura_in3"] += int(any(f and f <= 3 for f in fs))
                parts.append(nm + " " + "・".join(f"{maru(u)}{fin[u] or '-'}着" for u in us))
            if parts:
                lines.append(f"- {P}{R}R {x.get('k', '')}: " + " / ".join(parts))
    if not lines:
        return ["赤・白: marks に狙いはあるが、結果の入った鞍がまだ無い" if ne else "赤・白: marks に nerai が無い"], []
    summ = []
    for c, nm in (("red", "赤"), ("white", "白")):
        a = agg[c]
        if a["n"]:
            summ.append(f"{nm}: 3着内 {a['in3']}/{a['n']}頭・1着 {a['win']}/{a['n']}頭"
                        f"(鞍で見ると 3着内が出た {a['kura_in3']}/{a['kura']}鞍・勝った {a['kura_win']}/{a['kura']}鞍)")
    return summ, lines


def shukei(rows: list[dict]) -> list[str]:
    """照合表の行から、全体と場×芝ダのまとめ。"""
    if not rows:
        return ["照合表の行が無い(結果の入った鞍がまだ無い)"]
    out = []
    hit = [r for r in rows if r["yp"]]
    ok = sum(1 for r in hit if r["yp"] == r["pc"])
    miss = {}
    for r in hit:
        if r["yp"] != r["pc"]:
            miss.setdefault(f"{r['yp']}→{r['pc']}", []).append(f"{r['P']}{r['sf']}{r['R']}R")
    out.append(f"全体 {len(rows)}鞍: ペース3区分の当たり {ok}/{len(hit)}"
               + ("。外れ " + "、".join(f"{k} {len(v)}鞍({'・'.join(v)})" for k, v in miss.items()) if miss else ""))
    lw = sum(1 for r in rows if 1 in r["leadfin"])
    out.append(f"4角先頭の1着 {lw}/{len(rows)}")
    for (P, sf) in sorted({(r["P"], r["sf"]) for r in rows}):
        rs = [r for r in rows if r["P"] == P and r["sf"] == sf]
        bands = [t["band"] for r in rs for t in r["top"]]
        c = {b: bands.count(b) for b in ("前", "中", "後")}
        ok2 = sum(1 for r in rs if r["yp"] and r["yp"] == r["pc"])
        out.append(f"{P}{'ダート' if sf == 'ダ' else '芝'} {len(rs)}鞍: 3着内{len(bands)}頭の4角 前{c['前']}・中{c['中']}・後ろ{c['後']}"
                   + (f"・不明{bands.count('?')}" if "?" in bands else "")
                   + f" / ペース当たり {ok2}/{sum(1 for r in rs if r['yp'])}"
                   + f" / 4角先頭の着順 " + "・".join(",".join(map(str, r["leadfin"])) or "-" for r in rs))
    return out


def hyo_table(rows: list[dict]) -> list[str]:
    out = []
    for (P, sf) in sorted({(r["P"], r["sf"]) for r in rows}):
        out += ["", f"### {P}{'ダート' if sf == 'ダ' else '芝'}",
                "| R | 距離・頭数 | 前3F/後3F（予想→実際） | 1着 | 2着 | 3着 | 4角先頭 |", "|---|---|---|---|---|---|---|"]
        for r in [r for r in rows if r["P"] == P and r["sf"] == sf]:
            cells = []
            for t in r["top"][:3]:
                pk = "—" if t["pk"] in ("None", "") else t["pk"]
                cells.append(f"{t['u']}{t['pop']}人{'穴' if t['ana'] else ''} 予{pk}→{t['p4']}{t['band']} {t['lane']} 上{t['agari']}")
            cells += [""] * (3 - len(cells))
            mark = "✓" if r["yp"] == r["pc"] else "✗"
            out.append(f"| {r['R']}R | {r['dist']}・{r['n']}頭 | {r['F']}/{r['L']}（{r['yp'] or '?'}→{r['pc']}{mark}） | "
                       + " | ".join(cells) + f" | {r['lead'] or '-'}→{','.join(map(str, r['leadfin'])) or '-'}着 |")
    return out


def morning_places(date: str) -> dict:
    p = JRA / f"morning_{ymd_of(date)}.json"
    return json.loads(p.read_text(encoding="utf-8"))["places"] if p.exists() else {}


# ---- 3つのコマンド -------------------------------------------------------------------------------
def zenjitsu(a) -> None:
    D, ymd = a.date, ymd_of(a.date)
    sp = JRA / f"shutuba_{ymd}.jsonl"
    bak = sp.with_suffix(".jsonl.bak")
    print(f"== 前日の準備 {D} ==")
    if a.shutuba_nokosu:   # JRA公式の出馬表を取らず、既にある shutuba(例 kb_jra_harvest.py が書いたもの)を使う
        print(f"\n-- 出馬表は取らない(--shutuba-nokosu): {sp.relative_to(ROOT)} をそのまま使う --")
        if not a.dry_run and not sp.exists():
            raise Stop(f"{sp.relative_to(ROOT)} が無い(--shutuba-nokosu)。先に scripts/kb_jra_harvest.py --date {D} を回す")
    else:
        if not a.dry_run and sp.exists():
            shutil.copy2(sp, bak)
        try:
            run([PY, str(S / "jra_shutuba.py"), "--date", D], a.dry_run, jra=True)
        except Stop:
            if bak.exists():
                bak.replace(sp)
            raise
    print("\n-- 馬番の確認 --")
    if a.dry_run:
        print("  (全鞍に馬番が入っていなければ、入っている鞍/入っていない鞍を出して止まる)")
    else:
        rows = read_jsonl(sp)
        ok, ng = check_umaban(rows)
        if not rows or ng:
            if bak.exists():
                bak.replace(sp)
                print(f"  (取る前の {sp.relative_to(ROOT)} を戻した)")
            elif sp.exists() and not rows:
                sp.unlink()
            if not rows:
                raise Stop(f"馬番なし: JRA公式の出馬表に {D} の鞍がまだ無い。出馬表(枠順)が出てから回し直す")
            print("  入っている鞍: " + (" ".join(ok) or "なし"))
            print("  入っていない鞍: " + " ".join(ng))
            raise Stop("馬番なし: 馬番が入っていない鞍がある。推測では振らないので、枠順が出てから回し直す")
        bak.unlink(missing_ok=True)
        print(f"  全{len(ok)}鞍に馬番あり: " + " ".join(ok))
    places = sorted({d["place"] for d in read_jsonl(sp)}) if not a.dry_run else ["<出馬表の場>"]
    if a.no_kb:
        print("\n-- kb は飛ばす(--no-kb) --")
    else:
        kb_step(D, a.dry_run)
    print("\n-- 馬場 --")
    man_t, man_d = parse_baba_arg(a.baba), parse_baba_arg(a.baba_dirt)
    if a.dry_run:
        print("  (JRA公式の馬場情報 /JRADB/accessJ.html CNAME=pw01iwtS3/CD → D の分 / 直近の発表 / races.jsonl の直近の開催 / 良 の順で決める)")
        bt, bd = "<場=芝の馬場,…>", "<場=ダの馬場,…>"
    else:
        bb = decide_baba(D, places, man_t, man_d)
        for p, v in bb.items():
            print(f"  {p}: 芝{v['turf']}・ダ{v['dirt']}  根拠: {v['why']}")
        bt = ",".join(f"{p}={v['turf']}" for p, v in bb.items())
        bd = ",".join(f"{p}={v['dirt']}" for p, v in bb.items())
    run([PY, str(S / "jra_morning.py"), "--date", D, "--baba", bt, "--baba-dirt", bd, "--nankan", "--yon", "all"]
        + (["--zenso-mae"] if a.zenso_mae else []), a.dry_run)
    run([PY, str(S / "jra_nerai.py"), "--date", D], a.dry_run, jra=True)
    run([PY, str(S / "jra_nerai.py"), "--date", D, "--png-only"], a.dry_run)
    if a.dry_run:
        print("\n(最後に各場の11R・12Rの PNG のパスと、狙い一覧を表示)")
        return
    print("\n== 11R・12R の図 ==")
    zu = ROOT / "data" / "zu_png" / ymd
    for p in places:
        for r in (11, 12):
            f = zu / "nerai" / f"{p}_{r}R.png"
            f = f if f.exists() else zu / f"{p}_{r}R.png"
            print(f"  {p}{r}R  " + (str(f.relative_to(ROOT)) if f.exists() else "(図なし)"))
    print("\n== 狙い一覧 ==")
    mp = S / "daily" / f"marks_{ymd}.json"
    ne = json.loads(mp.read_text(encoding="utf-8")).get("nerai", {}) if mp.exists() else {}
    any_ = False
    for p in places:
        v = ne.get(p)
        if not isinstance(v, dict):
            print(f"  {p}: 狙いなし(marks に nerai が無い)")
            continue
        for R, x in sorted((v.get("races") or {}).items(), key=lambda kv: int(kv[0])):
            any_ = True
            print(f"  {p}{int(R):>2}R {x.get('k', ''):<7} 赤 {''.join(maru(u) for u in x.get('red') or []) or '-':<6}"
                  f" 白 {''.join(maru(u) for u in x.get('white') or []) or '-'}")
    if not any_ and not ne:
        print("  (marks に nerai が無い)")


def tojitsu(a) -> None:
    D = a.date
    print(f"== 当日 {D} ==")
    mo = morning_places(D)
    if not mo and not a.dry_run:
        raise Stop(f"data/jra/morning_{ymd_of(D)}.json が無い。先に zenjitsu を回す")
    places = list(mo) or ["<朝の場>"]
    print("\n-- 馬場の取り直し --")
    extra = []
    if a.dry_run:
        print("  (JRA公式の馬場情報の D の分と朝の設定を比べ、違う場だけ jra_today.py に --baba/--baba-dirt を付ける)")
    else:
        hp = [h for h in baba_happyo() if h["ymd"] == ymd_of(D)]
        ct, cd = {}, {}
        for p in places:
            h = next((h for h in hp if h["place"] == p), None)
            m = mo[p]
            if not h or not h["turf"]:
                print(f"  {p}: JRA公式に {D} の発表なし。朝のまま(芝{m['turf']}・ダ{m['dirt']})")
                continue
            dd = h["dirt"] or h["turf"]
            same = h["turf"] == m["turf"] and dd == m["dirt"]
            print(f"  {p}: 発表 {h['raw']} / 朝 芝{m['turf']}・ダ{m['dirt']} → {'同じ' if same else '違う。作り直す'}")
            if h["turf"] != m["turf"]:
                ct[p] = h["turf"]
            if dd != m["dirt"]:
                cd[p] = dd
        if ct:
            extra += ["--baba", ",".join(f"{p}={v}" for p, v in ct.items())]
        if cd:
            extra += ["--baba-dirt", ",".join(f"{p}={v}" for p, v in cd.items())]
    rc, out = run([PY, str(S / "jra_today.py"), "--date", D, "--png"] + extra
                  + (["--zenso-mae"] if a.zenso_mae else []) + (["--sokuhou-nokosu"] if a.sokuhou_nokosu else []), a.dry_run, jra=True)
    if "結果の取り込みに失敗" in out:
        print("  (結果の取り込みに失敗した。上のメッセージを見ること。取り込み済みの分で続ける)")
    _, out = run([PY, str(S / "jra_kekka_zu.py"), "--yoso", "--date", D, "--place", ",".join(places), "--hyo"], a.dry_run)
    print("\n== 照合の集計(その日だけ) ==")
    if a.dry_run:
        print("  (ペースの当たり・4角先頭の1着・場芝ダの3着内の4角・赤/白の3着内と1着)")
        return
    for x in shukei(parse_hyo(out)):
        print("  " + x)
    summ, lines = akashiro(D)
    for x in summ:
        print("  " + x)
    for x in lines:
        print("    " + x[2:])


def kensho(a) -> None:
    D, ymd = a.date, ymd_of(a.date)
    print(f"== 翌日の検証 {D} ==")
    run([PY, str(S / "jra_today.py"), "--date", D] + (["--zenso-mae"] if a.zenso_mae else [])
        + (["--sokuhou-nokosu"] if a.sokuhou_nokosu else []) + (["--no-fetch"] if a.no_fetch else []),
        a.dry_run, jra=not a.no_fetch)
    sb = read_jsonl(JRA / f"shutuba_{ymd}.jsonl")
    mo = morning_places(D)
    places = list(mo) or sorted({d["place"] for d in sb}) or ["<朝の場>"]
    if not a.dry_run:
        res = day_results(D)
        want = [(d["place"], int(d["race_id"][-2:])) for d in sb if d.get("surface") != "障"]
        miss = [f"{p}{r}R" for p, r in sorted(want) if (p, r) not in res]
        print(f"\n取り込み: 結果あり {len(res)}鞍" + (f"。結果が無い鞍 {' '.join(miss)}" if miss else "。障害以外は全鞍あり"))
    _, out = run([PY, str(S / "jra_kekka_zu.py"), "--yoso", "--date", D, "--place", ",".join(places), "--hyo"], a.dry_run)
    dst = Path(a.out) if a.out else NOTES / f"{ymd}_jra_kensho.md"
    if not a.out and dst.exists():
        dst = NOTES / f"{ymd}_jra_kensho_shita.md"
    zure_cmd = None
    if not a.zure_nashi:   # 予想の並びと実際の並びのずれ(scripts/jra_zure.py)。--zure-nashi で前のとおり足さない
        zure_cmd = [PY, str(S / "jra_zure.py"), "--date", D, "--data", str(JRA / "races.jsonl")] \
            + (["--place", ",".join(places)] if places and places != ["<朝の場>"] else []) \
            + (["--zenso-mae"] if a.zenso_mae else [])
    if a.dry_run:
        if zure_cmd:
            run(zure_cmd + ["--out", "<一時ファイル>"], True)
        print(f"\n(下書き → {dst}。既にある notes/live/{ymd}_jra_kensho.md は上書きしない)")
        return
    rows = parse_hyo(out)
    summ, lines = akashiro(D)
    mo_txt = "、".join(f"{p} 芝{v['turf']}・ダ{v['dirt']}" for p, v in mo.items()) or "(morning なし)"
    wd = "月火水木金土日"[Date.fromisoformat(D).weekday()]
    md = [f"# {D}({wd}) 中央 {'・'.join(places)} 結果と読み違い（下書き）", "",
          "この日1日分だけ。`scripts/jra_day.py kensho` が自動で書いたのは「鞍ごとの1〜3着」「集計」「場芝ダのまとめ」「赤・白」まで。",
          "「外したところと読み違い」「次に向けて」は人が書く。", "",
          f"- 朝の馬場: {mo_txt}",
          f"- 予想: 展開図を、その鞍の発走より前のデータ＋出馬表 `data/jra/shutuba_{ymd}.jsonl` だけで作ったもの（`jra_kekka_zu.py --yoso`）",
          "- 書き方: 予＝予想4角の順位→実際の4角、前中後は頭数の1/3ずつ、内外は4角通過の同じ括弧内での並び、上＝上がり順位、穴＝6人気以下",
          "", "## 鞍ごとの1〜3着"] + hyo_table(rows) + \
        ["", "## 集計（自動）", ""] + [f"- {x}" for x in shukei(rows)[:2]] + \
        ["", "## 場芝ダのまとめ（自動）", ""] + [f"- {x}" for x in shukei(rows)[2:]] + \
        ["", "## 赤・白（marks の nerai）", ""] + [f"- {x}" for x in summ] + ([""] + lines if lines else []) + \
        ["", "## 外したところと読み違い（人が書く）", "", "1. ", "", "## 次に向けて（1日分の気づき。仕組みにはまだ入れない）", "", "- ", ""]
    if zure_cmd:
        md = add_zure(md, zure_cmd)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(md), encoding="utf-8")
    print("\n== 集計 ==")
    for x in shukei(rows) + summ:
        print("  " + x)
    print(f"\n下書き → {dst.relative_to(ROOT) if dst.is_relative_to(ROOT) else dst}")


def add_zure(md: list[str], zure_cmd: list[str]) -> list[str]:
    """jra_zure.py の表を「外したところと読み違い」の前に差し込む。止まったら1行だけ書いて続ける(下書きは止めない)。"""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "zure.md"
        rc, _ = run(zure_cmd + ["--out", str(tmp)], False, check=False)
        body = tmp.read_text(encoding="utf-8").rstrip("\n").split("\n") if rc == 0 and tmp.exists() else \
            ["## 予想の並びと実際の並びのずれ", "", f"- jra_zure.py が止まった(終了コード {rc})。表は入れていない"]
    md = list(md)
    md[2] = md[2].replace("「赤・白」まで。", "「赤・白」「予想の並びと実際の並びのずれ」まで。")
    i = md.index("## 外したところと読み違い（人が書く）")
    return md[:i] + body + [""] + md[i:]


def main() -> None:
    ap = argparse.ArgumentParser(description="中央の毎日の流れ(zenjitsu / tojitsu / kensho)", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    ap.add_argument("cmd", choices=["zenjitsu", "tojitsu", "kensho"])
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--dry-run", action="store_true", help="何を呼ぶかだけ表示")
    ap.add_argument("--baba", default="", help='zenjitsu: 芝の馬場を手で決める "中山=稍,阪神=良"(書いた場は公式の発表より優先)')
    ap.add_argument("--baba-dirt", default="", help="zenjitsu: ダートの馬場を手で決める")
    ap.add_argument("--baba-kara-nokosu", action="store_true",
                    help="zenjitsu: 公式の馬場情報の中身が空の枠も数える(2026-12-05 より前の動き。空の枠があると直近の発表を使わず良に落ちる)")
    ap.add_argument("--no-kb", action="store_true", help="zenjitsu: 競馬ブックを取らない")
    ap.add_argument("--shutuba-nokosu", action="store_true",
                    help="zenjitsu: JRA公式の出馬表(jra_shutuba.py)を取らず、既にある data/jra/shutuba_YYYYMMDD.jsonl を使う"
                         "(JRA公式が使えないとき。scripts/kb_jra_harvest.py で作ったもの)")
    ap.add_argument("--no-fetch", action="store_true",
                    help="kensho: JRA公式に結果を取りに行かない(jra_today.py --no-fetch)。結果は kb_jra_harvest.py --kekka などで races.jsonl に入れておく")
    ap.add_argument("--zenso-mae", action="store_true", help="展開図を --zenso-mae で作る(前走前の寄せ。既定はオフ)")
    ap.add_argument("--sokuhou-nokosu", action="store_true", help="jra_today.py に --sokuhou-nokosu を渡す(速報のまま入った鞍を取り直さない。前のとおり)")
    ap.add_argument("--zure-nashi", action="store_true",
                    help="kensho: 予想の並びと実際の並びのずれの表(jra_zure.py)を下書きに足さない(前の下書きとバイト一致)")
    ap.add_argument("--out", help="kensho: 下書きの行き先(既定 notes/live/YYYYMMDD_jra_kensho.md、既にあれば _shita.md)")
    a = ap.parse_args()
    try:
        Date.fromisoformat(a.date)
    except ValueError:
        sys.exit("--date は YYYY-MM-DD")
    global BABA_KARA_NOKOSU
    BABA_KARA_NOKOSU = a.baba_kara_nokosu
    try:
        {"zenjitsu": zenjitsu, "tojitsu": tojitsu, "kensho": kensho}[a.cmd](a)
    except Stop as e:
        print(f"\n止めた: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
