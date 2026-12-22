"""当日の馬体重を取り、鞍ごとに 平均・±8kg以上・赤白の値・まだ出ていない鞍 を表で出す(中央。競馬ブックの出馬表)。

    python3 scripts/jra_taiju.py --date 2026-12-26 --kura 中山11 阪神11 中京12   # 1鞍1リクエスト(5.5秒間隔)
    python3 scripts/jra_taiju.py --date 2026-12-26                               # 印を打った鞍(marks)全部
    python3 scripts/jra_taiju.py --date 2026-12-26 --kura 中山11 --zen           # 全馬の表も出す
    python3 scripts/jra_taiju.py --date 2026-12-20 --kura 中山11 --hikae 1434    # 前に取った HTML(HHMM)で出し直す(ネットに出ない)

馬体重は発走の70分ほど前に出る。平均との差＝その馬−その鞍の平均(CLAUDE.md ルール4)。
取った HTML は data/kb/raw/syutuba_<kb_id>_<HHMM>.html に残す。shutuba・races.jsonl・marks は変えない。
終了コード: 0=出した(まだの鞍があっても0) / 2=止まった(403など・ほかの取得が動いている) / 3=cookie切れ / 4=その鞍が無い
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kb_jra_harvest as H  # noqa: E402

MARU = "⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱"
OOKII = 8   # 増減がこれ以上なら「±8kg以上」


def shirushi(ymd: str) -> dict[str, dict]:
    p = ROOT / "scripts" / "daily" / f"marks_{ymd}.json"
    ne = json.loads(p.read_text(encoding="utf-8")).get("nerai") or {} if p.exists() else {}
    return {f"{b}{int(r)}": x for b, v in ne.items() if isinstance(v, dict) for r, x in (v.get("races") or {}).items()}


def atai(x: dict, mean: float) -> str:
    """⑤456kg(+8・平均−12)"""
    if not x.get("weight"):
        return f"{MARU[x['umaban']]}—"
    d = x.get("weight_diff")
    return f"{MARU[x['umaban']]}{x['weight']}kg({'増減—' if d is None else f'{d:+d}'}・平均{x['weight'] - mean:+.0f})"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--kura", nargs="+", default=[], help="例: 中山11 阪神11。省くと印を打った鞍全部")
    ap.add_argument("--zen", action="store_true", help="全馬の表も出す")
    ap.add_argument("--hikae", metavar="HHMM", help="前に取った HTML を使う(ネットに出ない)")
    a = ap.parse_args()
    ymd = dt.date.fromisoformat(a.date).strftime("%Y%m%d")
    marks = shirushi(ymd)
    want = [re.sub(r"R$", "", k) for k in a.kura] or list(marks)
    if not want:
        sys.exit("--kura を書く(この日の印がまだ無い)")
    H.KB.mkdir(parents=True, exist_ok=True)
    lock = open(H.KB / ".harvest.lock", "w")
    if not a.hikae:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("止めた: ほかの取得(kb_jra_harvest / jra_junbi)が動いている。5.5秒の間隔を守るため、終わってから回す")
            sys.exit(2)
    hm = a.hikae or dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%H%M")
    rows, ookii, zen, mada, nai = [], [], [], [], []
    code = 0
    try:
        races, _ = H.nittei(ymd, offline=bool(a.hikae))
        kid = {f"{p}{int(k[-2:])}": (k, p) for k, p in races}
        for tag in want:
            if tag not in kid:
                nai.append(tag)
                continue
            k, p = kid[tag]
            h = H.fetch(f"/cyuou/syutuba/{k}", H.RAW / f"syutuba_{k}_{hm}.html", force=not a.hikae,
                        offline=bool(a.hikae), redirect_ok=True)
            d = H.parse_syutuba(h, k, p, a.date) if h else {"result": []}
            hs = d["result"]
            ws = [x["weight"] for x in hs if x.get("weight")]
            if not ws:
                mada.append(tag + (f"({d['start']}発走)" if d.get("start") else "" if h else "(控えの HTML が無い)" if a.hikae else "(確定出馬なし)"))
                continue
            mean = st.mean(ws)
            by = {x["umaban"]: x for x in hs}
            m = marks.get(tag, {})
            f = lambda c: "、".join(atai(by[u], mean) for u in m.get(c) or [] if u in by) or "—"  # noqa: E731
            ok = [x for x in hs if x.get("weight") and abs(x.get("weight_diff") or 0) >= OOKII]
            rows.append(f"| {tag}R | {d['surface']}{d['distance']}・{d.get('start') or '-'} | {len(ws)}/{len(hs)}頭 | {mean:.0f}kg | {f('red')} | {f('white')} |")
            ookii.append(f"| {tag}R | " + ("、".join(f"{MARU[x['umaban']]}{x['horse_name']} {x['weight']}kg({x['weight_diff']:+d})"
                                                    for x in sorted(ok, key=lambda x: -abs(x["weight_diff"]))) or "なし") + " |")
            if a.zen:
                zen += [f"\n### {tag}R {d['name']}（平均 {mean:.1f}kg）\n", "| 馬 | 馬体重 | 増減 | 平均との差 |", "|---|---:|---:|---:|"]
                zen += [f"| {MARU[x['umaban']]}{x['horse_name']} | {x.get('weight') or '—'} | "
                        f"{'—' if x.get('weight_diff') is None else format(x['weight_diff'], '+d')} | "
                        f"{format(x['weight'] - mean, '+.1f') if x.get('weight') else '—'} |" for x in hs]
    except H.Stop as e:   # 途中で止まっても、取れた分は出す
        code = 3 if "ログアウト" in str(e) or "会員" in str(e) else 2
        print("cookie切れ（scripts/ana/kb.conf を入れ直す）" if code == 3 else f"止めた: {e}")
    print(f"## 馬体重 {a.date} {hm[:2]}:{hm[2:]} 取得")
    if rows:
        print("\n| 鞍 | 条件・発走 | 発表 | 平均 | 赤 | 白 |\n|---|---|---|---|---|---|\n" + "\n".join(rows))
        print(f"\n| 鞍 | 増減 ±{OOKII}kg 以上 |\n|---|---|\n" + "\n".join(ookii))
    print("\n- まだ出ていない鞍: " + ("、".join(mada) or "なし"))
    if nai:
        print("- 日程に無い鞍: " + "、".join(nai))
    if zen:
        print("\n".join(zen))
    print(f"- リクエスト {H.NREQ[0]}本")
    sys.exit(code or (4 if nai and not rows and not mada else 0))


if __name__ == "__main__":
    main()
