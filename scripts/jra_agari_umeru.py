"""出走馬の過去走のうち、上がり順位(agari_rank)が無い鞍を、競馬ブックのレース成績(全頭)で埋める。

    python3 scripts/jra_agari_umeru.py --date 2026-12-27 --dry-run      # 要る鞍数・見込み分数・埋まる馬の数だけ(ネットに出ない・何も書かない)
    python3 scripts/jra_agari_umeru.py --date 2026-12-27 --r-kara 10    # 10R以降の馬の分だけ
    python3 scripts/jra_agari_umeru.py --date 2026-12-27                # 全鞍(10〜12R の馬に要る鞍が先、次に新しい走が先)
    python3 scripts/jra_agari_umeru.py --date 2026-12-27 --kura 中山11 京都11 --jougen 50
    python3 scripts/jra_agari_umeru.py --date 2026-12-27 --offline      # data/kb/raw/ に保存済みのHTMLだけ

なぜ要るか
  図の「予想の上がり順位」は races.jsonl の agari_rank から作る(jra_tenkai_zu.py の build: 同じ芝ダ・距離±400m で
  agari_rank のある新しい5走の中央値)。前日準備で入る過去走は馬ページ由来で、agari_rank が無い。
選び方(図と同じ)
  その日より前・同じ芝ダ・距離±400m の中央の走を新しい順に5走。障害は芝ダに「障」を当てて見る。
  地方・海外の走と、全頭の成績なのに上がりが無い走は、取っても順位が入らず図も飛ばすので、5走に数えない。
置き換えないとき(件数を出す)
  成績が読めない・頭数が足りない / もとの行にいた馬が消える / 着順か通過順が食い違う。
  ただし馬ページの「1〜5着のほかの馬」の着順は並び順で振ってあり、同着のある鞍では1つずれる。同着のある鞍のその馬だけは着順を見ない。
守り
  始める前に races.jsonl を退避し、20鞍ごとと最後に保存。終わりに行数・鞍が減っていないことと race_id の重複なしを確かめ、だめなら戻す。
  鍵(data/kb/.harvest.lock)は kb_jra_harvest.py と共通。間隔5.5秒。止められたら(403・429・503・ログアウト)やり直さず、取れた分を保存して終わる。
  取ったページは取り直さないので、同じコマンドで続きから動く。

終了コード: 0=できた / 2=止まった(取得が止められた・ほかの取得が動いている・出馬表が無い) / 6=行が減ったので元に戻した
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kb_jra_harvest as H  # noqa: E402
from jra_junbi import JRA, RACES, Tomeru, heri_check, log, read_jsonl, tag_of, taihi, torikomi_lock  # noqa: E402
from jra_tenkai_zu import _is_jump  # noqa: E402

KINSOU = 5
HABA = 400
BYOU = 6.0   # 1鞍の見込み秒(間隔5.5秒＋読み込み)


def shiba_da(d: dict) -> str | None:
    """図(load_rows)と同じく、障害は「障」にそろえて見る。行そのものは変えない。"""
    return "障" if _is_jump(d) else d.get("surface")


def html_of(kid: str) -> Path:
    return H.RAW / f"seiseki_{kid}.html"


def aru(kid: str) -> bool:   # fetch が取り直さずに使う条件と同じ
    p = html_of(kid)
    return p.exists() and p.stat().st_size > 2000


def umerareru(d: dict) -> bool:
    return bool(d.get("kb_id")) and not d.get("chiiki") and d.get("source") != "keibabook seiseki"


def hitsuyou(sh: list[dict], rows: dict, date: str) -> list[dict]:
    """出走馬ごとに {r: 今日のR, zumi: 順位のある走の数, rids: 埋めたい鞍}。同じ条件の過去走が無い馬は入れない。"""
    hist = collections.defaultdict(list)
    for d in sorted(rows.values(), key=lambda d: (d["date"], d["race_id"]), reverse=True):
        if d["date"] < date:
            for x in d["result"]:
                hist[x["horse_id"]].append((d, x.get("agari_rank")))
    out = []
    for me in sh:
        sf = shiba_da(me)
        for x in me["result"]:
            onaji = [(d, k) for d, k in hist[x["horse_id"]]
                     if shiba_da(d) == sf and abs(d["distance"] - me["distance"]) <= HABA]
            if onaji:
                sou = [(d, k) for d, k in onaji if k or umerareru(d)][:KINSOU]
                out.append({"r": int(me["race_id"][-2:]), "zumi": sum(1 for _, k in onaji if k),
                            "rids": [d["race_id"] for d, k in sou if not k]})
    return out


def kuichigai(old: dict, new: dict | None) -> str:
    """置き換えてはいけない理由。問題なければ空。"""
    if not new or len(new["result"]) < sum(1 for x in old["result"] if x.get("full")):
        return "成績が読めない・頭数が足りない"
    by = {x["horse_id"]: x for x in new["result"]}
    douchaku = len({x["finish_pos"] for x in new["result"]}) < len(new["result"])
    for x in old["result"]:
        y = by.get(x["horse_id"])
        if not y:
            return "もとの行の馬が消える"
        if x["finish_pos"] != y["finish_pos"] and (x.get("full") or not douchaku):
            return "着順が食い違う"
        if x.get("corner_pos") and x["corner_pos"] != y["corner_pos"]:
            return "通過順が食い違う"
    return ""


def umeru(todo: list[str], rows: dict, offline: bool) -> tuple[int, collections.Counter, H.Stop | None]:
    n, dame = 0, collections.Counter()
    t0 = time.time()
    try:
        for j, rid in enumerate(todo, 1):
            kid = rows[rid]["kb_id"]
            h = H.fetch(f"/cyuou/seiseki/{kid}", html_of(kid), offline=offline)
            nd = H.parse_seiseki(h, rows[rid]) if h else None
            wake = kuichigai(rows[rid], nd)
            if wake:
                dame[wake] += 1
                log(f"  {rid}({kid}) 置き換えない: {wake}")
            else:
                rows[rid] = nd
                n += 1
            if j % 20 == 0 and j < len(todo):
                H.save_races(rows)
                log(f"  レース成績 {j}/{len(todo)}(ネット {H.NREQ[0]}本・経過 {(time.time() - t0) / 60:.1f}分)")
    except H.Stop as e:
        return n, dame, e
    finally:   # 止められても、途中で落ちても、取れた分は残す
        if n:
            H.save_races(rows)
    return n, dame, None


def gyou_check(mae: int, hikae: dict[Path, Path]) -> None:
    """行数が減っていない・race_id の重複なし。だめなら控えに戻して止まる。"""
    heri_check(hikae)
    ato = [d["race_id"] for d in read_jsonl(RACES)]
    if len(ato) < mae or len(set(ato)) != len(ato):
        tmp = RACES.with_suffix(".jsonl.tmp")
        tmp.write_bytes(hikae[RACES].read_bytes())
        tmp.replace(RACES)
        raise Tomeru(6, f"races.jsonl が {mae}行→{len(ato)}行(重複 {len(ato) - len(set(ato))})になったので、控えに戻した")
    log(f"races.jsonl {mae}行 → {len(ato)}行・race_id の重複なし")


def main_(a) -> int:
    sp = JRA / f"shutuba_{a.ymd}.jsonl"
    kura = {re.sub(r"R$", "", k) for k in a.kura or []}
    sh = [d for d in read_jsonl(sp) if int(d["race_id"][-2:]) >= a.r_kara and (not kura or tag_of(d) in kura)]
    if not sp.exists():
        raise Tomeru(2, f"{sp.name} が無い。先に jra_junbi.py か kb_jra_harvest.py --shutuba-only で出馬表を取る")
    rows = H.load_races()
    uma = hitsuyou(sh, rows, a.date)
    saki = {rid for u in uma if u["r"] >= 10 for rid in u["rids"]}
    todo = sorted({rid for u in uma for rid in u["rids"]}, key=lambda rid: (rows[rid]["date"], rid), reverse=True)
    todo.sort(key=lambda rid: rid not in saki)
    zen = len(todo)
    temoto = {rid for rid in todo if aru(rows[rid]["kb_id"])}   # 取らずに済む分は上限に数えない
    net = [rid for rid in todo if rid not in temoto]
    if a.offline:
        net = []
    elif a.jougen is not None:
        net = net[:a.jougen]
    yaru = temoto | set(net)
    todo = [rid for rid in todo if rid in yaru]
    zero = [u for u in uma if not u["zumi"]]
    log(f"{a.date} {len(sh)}鞍: 同じ芝ダ・距離±{HABA}m の過去走がある馬 {len(uma)}頭のうち、上がり順位が1つも無い馬 {len(zero)}頭")
    log(f"埋めたい過去の鞍 {zen}。今回 {len(todo)}鞍(保存済み {len(temoto)}・ネットで取る {len(net)}、見込み {len(net) * BYOU / 60:.0f}分)")
    umaru = sum(1 for u in zero if yaru & set(u["rids"]))
    if a.dry_run:
        log(f"材料がゼロの馬 {len(zero)}頭 → {len(zero) - umaru}頭 の見込み(埋まる {umaru}頭)。表示だけで終わり")
        return 0
    if not todo:
        log("埋めるものなし")
        return 0
    if net and not H.CONF.exists():
        raise Tomeru(2, "scripts/ana/kb.conf が無い")
    hikae = taihi(a.ymd)
    mae = len(read_jsonl(RACES))
    n, dame, tomari = umeru(todo, rows, a.offline)
    gyou_check(mae, hikae)
    log(f"置き換えた {n}鞍 / 置き換えない {sum(dame.values())}鞍"
        + (f"({'、'.join(f'{k} {v}' for k, v in dame.items())})" if dame else "") + f" / ネット {H.NREQ[0]}本")
    ato = sum(1 for u in hitsuyou(sh, H.load_races(), a.date) if not u["zumi"])
    log(f"材料がゼロだった馬 {len(zero)}頭 → {ato}頭")
    if tomari:
        print(f"止めました: {tomari}  (やり直していない。取れた分は保存した。同じコマンドで続きから)", flush=True)
        return 2
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True, help="YYYY-MM-DD(出馬表 data/jra/shutuba_YYYYMMDD.jsonl の日)")
    ap.add_argument("--kura", nargs="+", help="この鞍の馬だけ(例: 中山11 京都11)")
    ap.add_argument("--r-kara", type=int, default=1, help="この R 以降の馬だけ(例: 10)")
    ap.add_argument("--jougen", type=int, help="ネットで取る本数の上限(保存済みのHTMLは数えない)")
    ap.add_argument("--dry-run", action="store_true", help="数だけ出す(ネットに出ない・何も書かない)")
    ap.add_argument("--offline", action="store_true", help="保存済みのHTMLだけで埋める")
    a = ap.parse_args()
    try:
        a.ymd = dt.date.fromisoformat(a.date).strftime("%Y%m%d")
    except ValueError:
        sys.exit("--date は YYYY-MM-DD")
    try:
        if a.dry_run:
            code = main_(a)
        else:
            with torikomi_lock():
                code = main_(a)
    except Tomeru as e:
        print(f"止めました: {e}", flush=True)
        code = e.code
    sys.exit(code)


if __name__ == "__main__":
    main()
