"""開催前の準備を1コマンドで通す(中央)。ユーザーに頼まれる前に、出馬表・過去走・展開図・狙い・出す画像まで作っておく。

    python3 scripts/jra_junbi.py --date 2026-12-26                    # 全場の10〜12R(確定出馬が出たあと。前日の夕方)
    python3 scripts/jra_junbi.py --date 2026-12-26 --r 9,10,11,12     # R を選ぶ
    python3 scripts/jra_junbi.py --date 2026-12-26 --kura 中山11      # 鞍を選ぶ(先に確定する GI だけ、など)
    python3 scripts/jra_junbi.py --date 2026-12-26 --dry-run          # 何をするかだけ(ネットに出ない・何も書かない)
    python3 scripts/jra_junbi.py --date 2026-12-26 --tojitsu          # 当日: 終わった鞍の結果と今の馬場で作り直す

前日の流れ
  a. cookie の確認(馬ページを1本)   b. 日程と確定出馬の確認(2本)
  c. kb_jra_harvest.py --kura …     出馬表と、その鞍の出走馬の過去走(1頭1本・5.5秒間隔)
  c2. jra_agari_umeru.py --r-kara 10 10R以降の馬の過去走に上がり順位を埋める(約10分。--agari-umeru-nashi でやらない。止まっても図は作る)
  d. jra_day.py zenjitsu            展開図と狙い(ネットに出ない)。馬場は --baba、無ければ直近の開催日の馬場を仮に使う
  e. jra_dasu.py                    ユーザーに出す画像(無ければ飛ばす)
  f. 鞍ごとの1行まとめと所要時間
当日(--tojitsu)
  c'. 終わった全鞍(12Rまで・障害も)の結果を races.jsonl に足す。通過順やラップが空の速報は取り直す
  d'. 今日の結果のページにある馬場で作り直す(--baba があればそれ)
  g.  今日の場・芝ダごとの、勝ち馬と3着内の4角の 前/中/後ろ。馬場が替わった場は「馬場替わり」と出す
  印を付ける鞍は前日に作った鞍のまま(出馬表は変えない)。

途中で止まっても、同じコマンドで続きから動く(取ったページは data/kb/raw/ に残っていて取り直さない)。

終了コード: 0=できた / 2=止まった(403・429・503、ほかの取得が動いている、途中の失敗) / 3=cookie切れ / 4=開催なし
            5=確定出馬(馬番)が未発表 / 6=races.jsonl か shutuba の鞍が減ったので元に戻した

データの守り
  取る前に races.jsonl と shutuba を data/jra/backup/ に退避する(新しい3世代だけ残す。この道具の名前の形だけ消す)。
  当日の結果取りは kb_jra_harvest.py の --kekka が shutuba にある鞍しか見ないので、全鞍を書いた出馬表を
  一時フォルダに作ってそこで回す。本物の shutuba には触らないので、途中で落ちても戻す必要がない。
  races.jsonl は、鞍が1つも減っていないことを確かめてから差し替える。
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "scripts"
sys.path.insert(0, str(S))
import kb_jra_harvest as H  # noqa: E402

JRA = ROOT / "data" / "jra"
BACKUP = JRA / "backup"
RACES = JRA / "races.jsonl"
SEDAI = 3
KARI_NISSU = 14          # 馬場を仮に借りる直近の開催日は、何日前までか
BABA = {"良": "良", "稍": "稍重", "重": "重", "不": "不良"}
BABA_NORM = {"良": "良", "稍": "稍", "稍重": "稍", "重": "重", "不": "不", "不良": "不"}
MARU = "⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱"
OBI = ("前", "中", "後ろ")
SOKUHOU = "keibabook seiseki sokuhou"   # 一時フォルダの中だけで使う印(取り直させるため)


TOMARI = [""]   # 呼んだ道具が出した「止めました: …」の行(cookie切れかどうかを見る)


class Tomeru(Exception):
    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code = code


def log(s: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {s}", flush=True)


def tag_of(d: dict) -> str:
    return f"{d['place']}{int(d['race_id'][-2:])}"


def maru(us) -> str:
    return "".join(MARU[u] for u in us or []) or "—"


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()] if p.exists() else []


def write_jsonl(p: Path, rows: list[dict]) -> None:
    tmp = p.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in rows), encoding="utf-8")
    tmp.replace(p)


def ids(p: Path) -> set[str]:
    return {d["race_id"] for d in read_jsonl(p) if d.get("result")}


@contextlib.contextmanager
def torikomi_lock():
    """kb_jra_harvest.py と同じ鍵。5.5秒の間隔と races.jsonl の書き込みがぶつからないように。"""
    H.KB.mkdir(parents=True, exist_ok=True)
    with open(H.KB / ".harvest.lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Tomeru(2, "ほかの取得(kb_jra_harvest など)が動いている。終わってから同じコマンドで") from None
        yield


def kb_stop(e: Exception) -> Tomeru:
    if "ログアウト" in str(e) or "会員" in str(e):
        return Tomeru(3, "cookie切れ")
    return Tomeru(2, f"競馬ブックの取得で止まった: {e}")


# ---- 退避 ----------------------------------------------------------------------------------------
def taihi(ymd: str) -> dict[Path, Path]:
    """races.jsonl と shutuba を退避。{本物: 控え}。古い世代は、この関数が付ける名前の形のものだけ消す。"""
    BACKUP.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S")
    out = {}
    for p in (RACES, JRA / f"shutuba_{ymd}.jsonl"):
        if p.exists():
            out[p] = BACKUP / f"junbi_{ts}_{p.name}"
            shutil.copy2(p, out[p])
    rx = re.compile(r"junbi_(\d{14})_(?:races|shutuba_\d{8})\.jsonl")
    mine = {f: m.group(1) for f in BACKUP.iterdir() if (m := rx.fullmatch(f.name))}
    nokosu = sorted(set(mine.values()))[-SEDAI:]
    for f, t in mine.items():
        if t not in nokosu:
            f.unlink()
    log("退避: " + "、".join(str(b.relative_to(ROOT)) for b in out.values()))
    return out


def heri_check(hikae: dict[Path, Path]) -> None:
    """鞍が減っていたら控えに戻して止まる。"""
    for p, b in hikae.items():
        lost = ids(b) - (ids(p) if p.exists() else set())
        if lost:
            shutil.copy2(b, p.with_suffix(".jsonl.tmp"))
            p.with_suffix(".jsonl.tmp").replace(p)
            raise Tomeru(6, f"{p.name} の鞍が {len(lost)} 減ったので、{b.relative_to(ROOT)} に戻した({' '.join(sorted(lost)[:5])} …)")


# ---- 日程・出馬表 ---------------------------------------------------------------------------------
def cookie_check() -> None:
    """馬ページ(完全データ)を1本だけ取る。ログアウトも会員切れもこの1本で分かる。"""
    hid = next((x["horse_id"] for d in reversed(read_jsonl(RACES)) if d.get("source") == "keibabook seiseki"
                for x in d["result"] if re.fullmatch(r"\d{7}", x["horse_id"])), None)
    if not hid:
        raise Tomeru(2, "cookie の確認に使う馬が races.jsonl に無い")
    with tempfile.TemporaryDirectory() as td:
        H.fetch(f"/db/uma/{hid}/kanzen", Path(td) / "x.html", force=True)
    log("cookie は生きている(完全データが見えた)")


def nittei_rows(ymd: str, h: str) -> list[dict]:
    """日程ページ → 全鞍の仮の出馬表の行(馬はなし)。場・R・芝ダ・距離・発走時刻はここだけで分かる。"""
    from kb_jra import races_from_nittei
    t = H.flat(h)
    if not re.search(rf'class="active">\s*<a href="[^"]*{ymd}"', t):   # ほかの日のページが返ったときは開催なしと同じ
        return []
    out = []
    date = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
    for kid, place in races_from_nittei(h)[0]:
        if place not in H.JCODE:
            continue
        m = re.search(rf'<td class="left">\s*<a href="/cyuou/[a-z]+/{kid}">\s*<p>(.*?)</p>.*?class="sibadakyori">(.*?)</dt>(.*?)</tr>', t)
        jo = H.nfkc(H.txt(m.group(2))) if m else ""
        name = H.nfkc(H.txt(m.group(1))) if m else ""
        km = re.search(r"(\d{3,4})m", jo)
        hm = re.findall(r"\b(\d{1,2}:\d{2})\b", H.txt(m.group(3))) if m else []
        cls, typ = H.klass_of(name)
        out.append({"race_id": H.jra_rid(ymd[:4], place, kid[4:6], kid[8:10], kid[-2:]), "kb_id": kid, "date": date, "place": place,
                    "name": name, "distance": int(km.group(1)) if km else 0,
                    "surface": "障" if "障" in name + jo else H.surface_of(jo), "baba": None, "field_size": 0, "result": [],
                    "lap": [], "corners": {}, "payouts": {}, "race_class": cls, "race_type": typ, "grade": None,
                    "start": hm[-1] if hm else None, "course": "", "source": "keibabook nittei"})
    return sorted(out, key=lambda d: d["race_id"])


def nittei(ymd: str, offline: bool, atarashiku: bool) -> tuple[list[dict], str]:
    """日程(鞍の行, 取ったページ)。atarashiku なら取り直す。ここでは控えに残さない: 開催の週の前半は特別登録のある数鞍しか
    載っておらず、残すと kb_jra_harvest.py がその古い日程を使い続けるため、確定出馬を確かめたあとに nittei_nokosu で残す。"""
    cache = H.RAW / f"nittei_{ymd}.html"
    if cache.exists() and (offline or not atarashiku):
        return nittei_rows(ymd, cache.read_text(encoding="utf-8", errors="replace")), ""
    if offline:
        return [], ""
    with tempfile.TemporaryDirectory() as td:
        h = H.fetch(f"/cyuou/nittei/{ymd}", Path(td) / "n.html", force=True)
    return nittei_rows(ymd, h), h


def nittei_nokosu(ymd: str, h: str) -> None:
    if h:
        H.RAW.mkdir(parents=True, exist_ok=True)
        (H.RAW / f"nittei_{ymd}.html").write_text(h, encoding="utf-8")


def kakutei(d: dict) -> bool:
    """その鞍の確定出馬(馬番)が出ているか。取れたページは harvest がそのまま使う。"""
    cache = H.RAW / f"syutuba_{d['kb_id']}.html"
    h = H.fetch(f"/cyuou/syutuba/{d['kb_id']}", cache, redirect_ok=True)
    if h and H.parse_syutuba(h, d["kb_id"], d["place"], d["date"])["result"]:
        return True
    cache.unlink(missing_ok=True)
    return False


def shutuba_totonoe(ymd: str, want: set[str], hikae: dict[Path, Path], t0: float) -> list[dict]:
    """harvest のあとの shutuba を「頼んだ鞍＋前からあった鞍」にそろえる。
    ほかの鞍に確定前の控えが混ざると harvest は全鞍を _kakuteimae に書くので、馬番のある鞍だけ拾う。"""
    sp, mp = JRA / f"shutuba_{ymd}.jsonl", JRA / f"shutuba_{ymd}_kakuteimae.jsonl"
    old = {d["race_id"]: d for d in read_jsonl(hikae.get(sp, Path("/nonexistent")))}
    new = {}
    for p in (mp, sp):
        if p.exists() and p.stat().st_mtime >= t0:
            new.update({d["race_id"]: d for d in read_jsonl(p) if d["result"] and all(x["umaban"] for x in d["result"])})
    rows = dict(old)
    for k, d in new.items():
        if tag_of(d) not in want and k not in old:
            continue
        w = {x["umaban"]: x for x in old.get(k, {}).get("result", [])}   # 当日に入れた馬体重は消さない
        for x in d["result"]:
            o = w.get(x["umaban"], {})
            if not x.get("weight") and o.get("weight") and o["horse_id"] == x["horse_id"]:
                x["weight"], x["weight_diff"] = o["weight"], o.get("weight_diff")
        rows[k] = d
    out = sorted(rows.values(), key=lambda d: (d["place"], d["race_id"]))
    write_jsonl(sp, out)
    return out


# ---- 馬場 -----------------------------------------------------------------------------------------
def lap_ari(d: dict) -> bool:
    return bool(d.get("lap")) and d.get("surface") in ("芝", "ダ") and bool(d.get("baba"))


def saigo_baba(place: str, date: str, races: list[dict]) -> tuple[dict, str]:
    """その場の date より前で最後の開催日の、芝・ダそれぞれの最終鞍の馬場。({芝:, ダ:}, 日付)。"""
    lo = (dt.date.fromisoformat(date) - dt.timedelta(days=KARI_NISSU)).isoformat()
    rs = [d for d in races if d["place"] == place and lo <= d["date"] < date and lap_ari(d)]
    if not rs:
        return {}, ""
    day = max(d["date"] for d in rs)
    return {d["surface"]: d["baba"] for d in sorted(rs, key=lambda d: d["race_id"]) if d["date"] == day}, day


def parse_baba(s: str) -> dict[str, str]:
    out = {}
    for part in filter(None, (s or "").replace("、", ",").split(",")):
        k, _, v = part.partition("=")
        if v.strip() not in BABA_NORM or k.strip() not in H.JCODE:
            raise Tomeru(2, f"馬場が読めない: {part}(例 --baba 中山=良,阪神=稍)")
        out[k.strip()] = BABA_NORM[v.strip()]
    return out


KARI: dict[str, bool] = {}


def baba_kimeru(a, places: list[str], kyou: bool) -> tuple[dict, dict, list[str]]:
    """場ごとの芝・ダの馬場と、その根拠の行。kyou なら今日の終わった鞍の馬場を先に見る。"""
    races = read_jsonl(RACES)
    te, te_d = parse_baba(a.baba), parse_baba(a.baba_dirt)
    asa_p = JRA / f"morning_{a.ymd}.json"
    asa = json.loads(asa_p.read_text(encoding="utf-8")).get("places", {}) if asa_p.exists() and kyou else {}
    bt, bd, why = {}, {}, []
    KARI.clear()
    for p in places:
        ima = {d["surface"]: d for d in sorted(races, key=lambda d: d["race_id"])
               if kyou and d["date"] == a.date and d["place"] == p and lap_ari(d)}
        mae, day = saigo_baba(p, a.date, races)
        r = {}
        for sf, man in (("芝", te.get(p)), ("ダ", te_d.get(p) or te.get(p))):
            if man:
                r[sf] = (man, "指定")
            elif sf in ima:
                r[sf] = (ima[sf]["baba"], f"今日の{int(ima[sf]['race_id'][-2:])}R")
            elif p in asa:
                r[sf] = (asa[p]["turf" if sf == "芝" else "dirt"], "前に作ったときのまま")
            elif sf in mae:
                r[sf] = (mae[sf], f"仮: {day[5:]} の最終鞍")
            else:
                r[sf] = ("良", f"仮: {KARI_NISSU}日以内の開催なし")
        bt[p], bd[p] = r["芝"][0], r["ダ"][0]
        # どちらかでも前の開催日から借りた馬場なら、図の見出しに「仮」と出す(前に仮で作ったままのときも)
        KARI[p] = any(v[1].startswith("仮:") or (v[1] == "前に作ったときのまま" and asa.get(p, {}).get("kari")) for v in r.values())
        why.append(f"{p} 芝{BABA[bt[p]]}（{r['芝'][1]}）・ダ{BABA[bd[p]]}（{r['ダ'][1]}）")
    return bt, bd, why


# ---- 呼び出し --------------------------------------------------------------------------------------
def yobu(cmd: list[str], logp: Path | None = None) -> int:
    """既存の道具を呼ぶ。logp があれば細かい出力はファイルへ(失敗したときだけ末尾を出す)。"""
    log("$ python3 " + " ".join(["scripts/" + Path(cmd[0]).name] + cmd[1:]))
    full = [sys.executable, "-u"] + cmd
    if not logp:
        with subprocess.Popen(full, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1) as p:
            for line in p.stdout:
                print(line, end="", flush=True)
                if "止めました" in line:
                    TOMARI[0] = line
        return p.returncode
    logp.parent.mkdir(parents=True, exist_ok=True)
    with logp.open("w", encoding="utf-8") as f:
        rc = subprocess.run(full, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
    if rc:
        print("\n".join(logp.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]))
    return rc


def agari_umeru(a) -> str | None:
    """c2. 10R以降の馬の過去走に上がり順位を埋める。止まっても図は作るので、知らせることがあれば文で返す。"""
    TOMARI[0] = ""
    rc = yobu([str(S / "jra_agari_umeru.py"), "--date", a.date, "--r-kara", "10"]
              + (["--kura", *a.kura] if a.kura else []) + (["--offline"] if a.offline else []))
    if not rc:
        return None
    return f"上がり順位を埋めるのが途中で止まった(終了コード {rc})。図はその前までの材料で作った。{TOMARI[0].strip()}"


def zu_to_nerai(a, sh: list[dict], kyou: bool) -> list[str]:
    """d. 展開図と狙い。戻り値は馬場の根拠の行。"""
    places = sorted({d["place"] for d in sh})
    bt, bd, why = baba_kimeru(a, places, kyou)
    for w in why:
        log("馬場 " + w)
    # コース表記・グレードの控えに抜けがあると jra_nerai.py が JRA公式へ取りに行くので、出馬表の値で埋めておく
    for fn, key in (("course", "course"), ("grade", "grade")):
        p = JRA / f"{fn}_{a.ymd}.json"
        c = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        n0 = len(c)
        for d in sh:
            c.setdefault(d["race_id"], d.get(key) or "")
        if len(c) != n0:
            p.write_text(json.dumps(c, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    lp = ROOT / "data" / "kb" / f"junbi_{a.ymd}_zenjitsu.log"
    rc = yobu([str(S / "jra_day.py"), "zenjitsu", "--date", a.date, "--no-kb", "--shutuba-nokosu",
               "--baba", ",".join(f"{p}={v}" for p, v in bt.items()),
               "--baba-dirt", ",".join(f"{p}={v}" for p, v in bd.items())], lp)
    if rc:
        raise Tomeru(2, f"展開図・狙いで止まった(記録 {lp.relative_to(ROOT)})。同じコマンドで続きから")
    mp = JRA / f"morning_{a.ymd}.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    for p, k in KARI.items():
        if p in m["places"]:
            m["places"][p]["kari"] = k
    mp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return why


def dasu(a, sh: list[dict]) -> str | None:
    """e. 出す画像。知らせることがあれば文で返す(止めない)。"""
    if not (S / "jra_dasu.py").exists():
        return "出す画像(scripts/jra_dasu.py)がまだ無いので、その段は飛ばした"
    rc = yobu([str(S / "jra_dasu.py"), "--date", a.date]
              + (["--kura", *map(tag_of, sh)] if any(int(d["race_id"][-2:]) < 10 for d in sh) else []))   # 省くと10〜12Rだけなので
    return f"出す画像の段(jra_dasu.py)が失敗した(終了コード {rc})。展開図と狙いはできている" if rc else None


def matome(a, sh: list[dict]) -> None:
    """f. 鞍ごとの1行。"""
    mp = S / "daily" / f"marks_{a.ymd}.json"
    ne = json.loads(mp.read_text(encoding="utf-8")).get("nerai", {}) if mp.exists() else {}
    ko = {(k["place"], int(k["race"])): k for f in JRA.glob(f"kouho_{a.ymd}_*.json") for k in json.loads(f.read_text(encoding="utf-8"))}
    print("\n| 鞍 | レース | 条件 | 赤 | 白 | 逃げ | 荒れ方 |\n|---|---|---|---|---|---|---|")
    for d in sh:
        p, r = d["place"], int(d["race_id"][-2:])
        x = (ne.get(p, {}).get("races") or {}).get(str(r), {})
        k = ko.get((p, r), {})
        print(f"| {p}{r}R | {d['name']}{'(' + d['grade'] + ')' if d.get('grade') else ''} | {d['surface']}{d['distance']}・{len(d['result'])}頭 "
              f"| {maru(x.get('red'))} | {maru(x.get('white'))} | {maru((k.get('hana') or [])[:1])} | {'・'.join(k.get('arekata') or []) or '—'} |")


# ---- 当日の結果 ------------------------------------------------------------------------------------
def kekka(a, zen: list[dict], hikae: dict[Path, Path]) -> None:
    """終わった鞍の結果を races.jsonl に足す。本物の shutuba には触らず、一時フォルダの中で --kekka を回す。"""
    from jra_today import sokuhou
    with tempfile.TemporaryDirectory(prefix=".junbi_", dir=JRA) as td:   # 同じディスク(最後に置き換えるため)
        W = Path(td)
        rows = read_jsonl(RACES)
        yarinaoshi = []
        for d in rows:   # 速報(通過順・ラップが空)で入った鞍は取り直す
            if d["date"] == a.date and d.get("source") == "keibabook seiseki" and d.get("surface") != "障" \
                    and {"通過順", "ラップ"} & set(sokuhou(d)):
                d["source"] = SOKUHOU
                yarinaoshi.append(tag_of(d))
                if not a.offline:
                    (H.RAW / f"seiseki_{d['kb_id']}.html").unlink(missing_ok=True)
        if yarinaoshi:
            log("速報のまま入っている鞍を取り直す: " + " ".join(yarinaoshi))
        write_jsonl(W / "races.jsonl", rows)
        write_jsonl(W / f"shutuba_{a.ymd}.jsonl", zen)
        mp = JRA / f"morning_{a.ymd}.json"
        if mp.exists():
            shutil.copy2(mp, W / mp.name)
        moto, H.JRA = H.JRA, W
        tomari = None
        try:
            H.kekka_main(argparse.Namespace(kekka=[], kekka_ato=15), a.date, a.ymd, log, a.offline)
        except H.Stop as e:
            tomari = e   # 途中まで取れた分は入れてから止まる
        finally:
            H.JRA = moto
        out = read_jsonl(W / "races.jsonl")
        for d in out:
            if d.get("source") == SOKUHOU:
                d["source"] = "keibabook seiseki"
            elif d["date"] == a.date and d.get("source") == "keibabook seiseki" and not d.get("course"):
                # 日程ページには無いクラス・コース・正式名を、成績ページの見出しで埋める
                h = (H.RAW / f"seiseki_{d['kb_id']}.html").read_text(encoding="utf-8", errors="replace")
                try:
                    m = H.parse_syutuba(h, d["kb_id"], d["place"], d["date"])
                except H.Stop:
                    continue
                d.update({k: m[k] for k in ("name", "race_class", "race_type", "grade", "course", "surface", "distance") if m.get(k)})
        write_jsonl(W / "races.jsonl", out)
        lost = ids(RACES) - ids(W / "races.jsonl")
        if lost:
            raise Tomeru(6, f"結果を足したら {len(lost)}鞍 減った。本物の races.jsonl は変えていない({' '.join(sorted(lost)[:5])})")
        os.replace(W / "races.jsonl", RACES)
    heri_check(hikae)
    if tomari:
        raise kb_stop(tomari)


def obi4(x: dict, n: int) -> int | None:
    c = x.get("corner_pos") or []
    return None if not c or not n else 0 if c[-1] <= n / 3 else 1 if c[-1] <= 2 * n / 3 else 2


def keikou(a) -> None:
    """g. 今日の分だけ。場・芝ダごとの勝ち馬と3着内の4角、馬場替わり。"""
    day = sorted((d for d in read_jsonl(RACES) if d["date"] == a.date and d.get("surface") in ("芝", "ダ") and d.get("source") == "keibabook seiseki"),
                 key=lambda d: (d["place"], d["surface"], d["race_id"]))
    if not day:
        print("\n今日の結果はまだ無い")
        return
    print(f"\n## 今日の4角の位置（{a.date}・{len(day)}鞍まで。前・中・後ろ＝頭数の1/3ずつ）\n")
    print("| 場 | 鞍 | 勝ち馬 前・中・後ろ | 3着内 前・中・後ろ | 馬場 |\n|---|---|---|---|---|")
    kawari = []
    for key in dict.fromkeys((d["place"], d["surface"]) for d in day):
        ds = [d for d in day if (d["place"], d["surface"]) == key]
        kachi, san, fumei = [0] * 3, [0] * 3, []
        for d in ds:
            if not any(x.get("corner_pos") for x in d["result"]):
                fumei.append(int(d["race_id"][-2:]))
                continue
            for x in d["result"]:
                b = obi4(x, d["field_size"])
                if b is not None and x["finish_pos"] <= 3:
                    san[b] += 1
                    kachi[b] += x["finish_pos"] == 1
        nagare = []   # 馬場の流れ [(馬場, 最初のR)]。ラップの無い速報は馬場も朝の値なので見ない
        for d in filter(lap_ari, ds):
            if not nagare or nagare[-1][0] != d["baba"]:
                nagare.append((d["baba"], int(d["race_id"][-2:])))
        if len(nagare) > 1:
            kawari.append(key[0] + ("ダート" if key[1] == "ダ" else "芝") + "（" + "→".join(f"{BABA[b]}{r}R〜" for b, r in nagare) + "）")
        print(f"| {key[0]}{key[1]} | {len(ds)}{'(通過順なし ' + '・'.join(f'{r}R' for r in fumei) + ')' if fumei else ''} "
              f"| {'・'.join(map(str, kachi))} | {'・'.join(map(str, san))} | {'→'.join(BABA[b] for b, _ in nagare) or '—'} |")
    for k in kawari:
        print(f"\n**馬場替わり：昼の傾向を持ち込まない** {k}")


# ---- 本体 ------------------------------------------------------------------------------------------
def main_(a) -> None:
    rs = {int(x) for x in a.r.split(",") if x.strip()}
    kura = {re.sub(r"R$", "", k) for k in a.kura or []}
    sp = JRA / f"shutuba_{a.ymd}.jsonl"
    erabu = lambda zen: [d for d in zen if (tag_of(d) in kura if kura else int(d["race_id"][-2:]) in rs)]  # noqa: E731
    if a.dry_run:
        zen, _ = nittei(a.ymd, True, False)
        print(f"== {'当日' if a.tojitsu else '前日'}の準備 {a.date}（表示だけ。ネットに出ない・何も書かない） ==")
        if zen:
            print(f"手元の日程: {'・'.join(dict.fromkeys(d['place'] for d in zen))} {len(zen)}鞍。頼まれた鞍: "
                  + " ".join(f"{tag_of(d)}({d['surface']}{d['distance']}・{d['start']})" for d in erabu(zen)))
        else:
            print("手元に日程なし（本番では1本取る）")
        print("手元の出馬表: " + (" ".join(tag_of(d) for d in read_jsonl(sp)) or "なし"))
        if a.tojitsu:
            aru = {d["race_id"] for d in read_jsonl(RACES) if d["date"] == a.date and d.get("source") == "keibabook seiseki"}
            print(f"c'. 結果: 取り込み済み {len(aru)}鞍。残り {len([d for d in zen if d['race_id'] not in aru])}鞍のうち、発走から15分たった鞍を取る")
        else:
            print("a. cookie の確認 1本 / b. 日程 1本・確定出馬 1本\nc. scripts/kb_jra_harvest.py --date " + a.date + " --kura <確定した鞍>")
            print("c2. 上がり順位を埋める: " + ("やらない(--agari-umeru-nashi)" if a.agari_umeru_nashi else
                  f"scripts/jra_agari_umeru.py --date {a.date} --r-kara 10" + (" --kura " + " ".join(a.kura) if a.kura else "")))
        places = list(dict.fromkeys(d["place"] for d in (read_jsonl(sp) if a.tojitsu else erabu(zen))))
        for w in baba_kimeru(a, places, a.tojitsu)[2]:
            print("d. 馬場 " + w)
        print("d. scripts/jra_day.py zenjitsu --no-kb --shutuba-nokosu\ne. scripts/jra_dasu.py " + ("あり" if (S / "jra_dasu.py").exists() else "まだ無い(飛ばす)"))
        return

    if not a.offline and not H.CONF.exists():
        raise Tomeru(3, "cookie切れ(scripts/ana/kb.conf が無い)")
    shirase = []
    try:
        with torikomi_lock():
            if not a.offline and not a.tojitsu:
                cookie_check()
            zen, hp = nittei(a.ymd, a.offline, not a.tojitsu)
            if not zen:
                raise Tomeru(4, f"開催なし({a.date})")
            log(f"開催: {'・'.join(dict.fromkeys(d['place'] for d in zen))} {len(zen)}鞍")
            if a.tojitsu:
                if not sp.exists():
                    raise Tomeru(5, f"{sp.name} が無い。先に --tojitsu なしで前日の準備を回す")
                kekka(a, zen, taihi(a.ymd))
            else:
                hoshii = erabu(zen)
                if not hoshii:
                    raise Tomeru(4, f"頼まれた鞍が日程に無い({' '.join(sorted(kura)) or a.r})")
                if not a.offline and not kakutei(hoshii[0]):
                    raise Tomeru(5, f"確定出馬(馬番)が未発表({tag_of(hoshii[0])}R を確認)。出てから同じコマンドで")
            nittei_nokosu(a.ymd, hp)
    except H.Stop as e:
        raise kb_stop(e) from None

    if a.tojitsu:
        sh = read_jsonl(sp)
    else:
        want = {tag_of(d) for d in hoshii}
        hikae, t0 = taihi(a.ymd), time.time() - 1
        rc = yobu([str(S / "kb_jra_harvest.py"), "--date", a.date, "--kura", *sorted(want)] + (["--build-only"] if a.offline else []))
        try:
            sh = shutuba_totonoe(a.ymd, want, hikae, t0)
        finally:
            heri_check(hikae)
        if rc:
            if kb_stop(Exception(TOMARI[0])).code == 3:
                raise Tomeru(3, "cookie切れ(途中まで取れた分は残っている)")
            raise Tomeru(2, f"過去走の取得が止まった(終了コード {rc})。取れた分は残っているので、同じコマンドで続きから")
        nai = sorted(want - {tag_of(d) for d in sh})
        if not sh:
            raise Tomeru(5, "確定出馬(馬番)が1鞍も無い。出てから同じコマンドで")
        if nai:
            shirase.append("確定出馬がまだの鞍（出たら同じコマンドで足せる）: " + " ".join(nai))
        if not a.agari_umeru_nashi:
            x = agari_umeru(a)
            if x:
                shirase.append(x)
    why = zu_to_nerai(a, sh, a.tojitsu)
    d = dasu(a, sh)
    if d:
        shirase.append(d)
    print(f"\n== {a.date} の準備ができた ==")
    matome(a, sh)
    print("\n- 馬場: " + "、".join(why))
    if any("仮:" in w for w in why):
        print("- **馬場は仮**（直近の開催日のもの）。発表が出たら --baba 中山=稍 のように書いて回し直す")
    for x in shirase:
        print("- " + x)
    if a.tojitsu:
        keikou(a)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--r", default="10,11,12", help="全場のこの R(既定 10,11,12)")
    ap.add_argument("--kura", nargs="+", help="鞍で選ぶ(例: 中山11 阪神12)。書けば --r は見ない")
    ap.add_argument("--baba", default="", help='芝の馬場 "中山=良,阪神=稍"(ダを書かなければダも同じ)')
    ap.add_argument("--baba-dirt", default="", help="ダートの馬場")
    ap.add_argument("--tojitsu", action="store_true", help="当日: 終わった鞍の結果と今の馬場で作り直す")
    ap.add_argument("--dry-run", action="store_true", help="何をするかだけ表示(ネットに出ない・何も書かない)")
    ap.add_argument("--offline", action="store_true", help="手元の控え(data/kb/raw/)だけで通す(動作確認用)")
    ap.add_argument("--agari-umeru-nashi", action="store_true", help="過去走の上がり順位を埋めない(2026-12-31 までの形)")
    a = ap.parse_args()
    try:
        a.ymd = dt.date.fromisoformat(a.date).strftime("%Y%m%d")
    except ValueError:
        sys.exit("--date は YYYY-MM-DD")
    t0, code = time.time(), 0
    try:
        main_(a)
    except Tomeru as e:
        print(f"\n{e}" if e.code in (3, 4, 5) else f"\n止めた: {e}", flush=True)
        code = e.code
    print(f"- 所要 {(time.time() - t0) / 60:.1f}分・この道具からのリクエスト {H.NREQ[0]}本(harvest の分は別)")
    sys.exit(code)


if __name__ == "__main__":
    main()
