"""出走馬の過去走だけを JRA公式から取り直して data/jra/races.jsonl に足す(data/ が消えた環境の立て直し用)。

    python3 scripts/jra_shusso_harvest.py --date 2026-12-12 --date 2026-12-13 \
        --kako "中日新聞杯" --kako "阪神ジュベナイルフィリーズ" --kako "カペラステークス"

流れ(日付ごと。前の日付の分を全部終えてから次の日付へ):
  1) 出馬表(accessD.html: pw01dli00 → 開催日 pw01drl → レース pw01dde)から出走馬の馬ページの cname(pw01dud…/XX)を集める
  2) 馬ページ(GET accessU.html?CNAME=…)の中央の走のリンク(pw01sde…/XX)を集める。
     取るのは「近10走」と「その日付から730日以内の全部」(コードの『古い材料』= 2年以内の同じ芝ダ・距離±400m を含む)。
     地方・海外の走はリンクが無いので取れない
  3) 各レースの結果ページ(POST accessS.html)を parse_race(src/nankeiba/scraping/jra_official.py)で
     races.jsonl と同じ形(jra_official_harvest.py と同じ)にして追記。既にある race_id は飛ばす
  4) --kako の名前の重賞を、12月の各開催日の11Rから探して直近3回(--kako-years)を取る

止めても同じコマンドで続きから(馬ページの結果は data/jra/shusso_links.jsonl に残す)。
守ること: 間隔は既定 3.5 秒・1本ずつ。403/429/503 とそれ以外の 200 以外は、やり直さずにその場で止める。
接続切れ(ステータスなし)だけは60秒あけて1回やり直す。進み具合は標準出力に1行ずつ出す。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date as Date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from nankeiba.scraping.jra_official import links, month_checksums, parse_race, race_id_of  # noqa: E402

JRA = ROOT / "data" / "jra"
BASE = "https://www.jra.go.jp/JRADB/"


class Stop(Exception):
    pass


class F:
    def __init__(self, sleep):
        import requests
        self.rq = requests
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "nankeiba-research/0.1 (personal use)"
        self.sleep, self.last, self.n = sleep, 0.0, 0

    def _go(self, method, page, cname):
        w = self.sleep - (time.time() - self.last)
        if w > 0:
            time.sleep(w)
        self.last = time.time()
        self.n += 1
        kw = {"data": {"cname": cname}} if method == "post" else {"params": {"CNAME": cname}}
        try:
            r = getattr(self.s, method)(BASE + page, timeout=30, **kw)
        except self.rq.exceptions.RequestException:
            time.sleep(60)
            self.last = time.time()
            r = getattr(self.s, method)(BASE + page, timeout=30, **kw)
        if r.status_code != 200:          # 403/429/503 を含め、やり直さずに止める
            raise Stop(f"HTTP {r.status_code}: {page} {cname}")
        return r.content.decode("shift_jis", errors="replace")

    def D(self, c):
        return self._go("post", "accessD.html", c)

    def S(self, c):
        return self._go("post", "accessS.html", c)

    def U(self, c):
        return self._go("get", "accessU.html", c)


def shusso_horses(f, ymd):
    """出馬表から {horse_id: 馬ページの cname}"""
    top = f.D("pw01dli00/F3")
    out = {}
    for d in sorted(set(c for c in re.findall(r"(pw01drl\d+/[0-9A-F]{2})", top) if ymd in c)):
        for c in sorted(set(re.findall(r"(pw01dde\d+/[0-9A-F]{2})", f.D(d)))):
            if c[-11:-3] != ymd:
                continue
            for cn, hid in re.findall(r"(pw01dud\d{2}(\d{10})/[0-9A-F]{2})", f.D(c)):
                out.setdefault(hid, cn)
    return out


def pick_runs(html, day, n_recent=10, days=730):
    """馬ページ → 取る走の cname(新しい順)。近 n_recent 走 + day から days 日以内。day 以降は除く。"""
    runs = []
    for c in links(html, "pw01sde"):
        if not race_id_of(c):
            continue
        ymd = re.search(r"(\d{8})/", c).group(1)
        dt = Date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:]))
        if dt < day:
            runs.append((dt, c))
    runs.sort(reverse=True)
    lim = day - timedelta(days=days)
    return [c for i, (dt, c) in enumerate(runs) if i < n_recent or dt >= lim]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", action="append", required=True, help="出走日(複数可。書いた順に終わらせる)")
    ap.add_argument("--kako", action="append", default=[], help="過去の回を取る重賞名(部分一致)")
    ap.add_argument("--kako-years", type=int, default=3)
    ap.add_argument("--kako-month", type=int, default=12)
    ap.add_argument("--recent", type=int, default=10)
    ap.add_argument("--days", type=int, default=730)
    ap.add_argument("--sleep", type=float, default=3.5)
    ap.add_argument("--out", default=str(JRA / "races.jsonl"))
    a = ap.parse_args()
    if a.sleep < 3.0:
        sys.exit("--sleep は3秒以上")
    JRA.mkdir(parents=True, exist_ok=True)
    out = Path(a.out)
    have = set()
    if out.exists():
        for line in out.open(encoding="utf-8"):
            try:
                d = json.loads(line)
                if d.get("distance"):
                    have.add(d["race_id"])
            except Exception:  # noqa: BLE001
                pass
    lp = JRA / "shusso_links.jsonl"
    hl = {}
    if lp.exists():
        for line in lp.open(encoding="utf-8"):
            d = json.loads(line)
            hl[(d["date"], d["horse_id"])] = d["runs"]
    f = F(a.sleep)
    t0 = time.time()
    log = lambda s: print(f"[{time.strftime('%H:%M:%S')} 経過{(time.time()-t0)/60:.0f}分 req{f.n}] {s}", flush=True)  # noqa: E731

    def fetch_races(cnames, tag):
        todo = [c for c in dict.fromkeys(cnames) if race_id_of(c) not in have]
        log(f"{tag}: レース {len(todo)}件を取る(既にある分を除く)")
        with out.open("a", encoding="utf-8") as fo:
            for i, c in enumerate(todo, 1):
                rid = race_id_of(c)
                d = parse_race(f.S(c), rid)
                if d:
                    fo.write(json.dumps(d, ensure_ascii=False) + "\n")
                    fo.flush()
                    have.add(rid)
                if i % 50 == 0 or i == len(todo):
                    log(f"{tag}: レース {i}/{len(todo)}")

    try:
        for ds in a.date:
            day = Date.fromisoformat(ds)
            ymd = ds.replace("-", "")
            hs = shusso_horses(f, ymd)
            log(f"{ds}: 出走馬 {len(hs)}頭")
            runs = []
            with lp.open("a", encoding="utf-8") as fl:
                for i, (hid, cn) in enumerate(sorted(hs.items()), 1):
                    if (ds, hid) not in hl:
                        hl[(ds, hid)] = pick_runs(f.U(cn), day, a.recent, a.days)
                        fl.write(json.dumps({"date": ds, "horse_id": hid, "runs": hl[(ds, hid)]}, ensure_ascii=False) + "\n")
                        fl.flush()
                    runs += hl[(ds, hid)]
                    if i % 50 == 0 or i == len(hs):
                        log(f"{ds}: 馬ページ {i}/{len(hs)}")
            fetch_races(runs, ds)
            log(f"{ds}: 済み")
        if a.kako:
            y0 = Date.fromisoformat(a.date[0]).year
            ck = month_checksums(f.S("pw01skl00999999/B3"))
            found = {k: 0 for k in a.kako}
            for y in range(y0 - 1, y0 - 1 - a.kako_years, -1):
                key = f"{y % 100:02d}{a.kako_month:02d}"
                if key not in ck:
                    continue
                for dayc in links(f.S(f"pw01skl10{y:04d}{a.kako_month:02d}/{ck[key]}"), "pw01srl"):
                    for c in links(f.S(dayc), "pw01sde"):
                        rid = race_id_of(c)
                        if not rid or rid[-2:] != "11":
                            continue
                        html = f.S(c)
                        d = parse_race(html, rid)
                        hit = [k for k in a.kako if d and k in (d.get("name") or "")]
                        if hit:
                            found[hit[0]] += 1
                            log(f"過去の回: {d['date']} {d['place']} {d['name']}")
                            if rid not in have:
                                with out.open("a", encoding="utf-8") as fo:
                                    fo.write(json.dumps(d, ensure_ascii=False) + "\n")
                                have.add(rid)
            log(f"過去の回: {found}")
        log("HARVEST_DONE")
    except Stop as e:
        log(f"止めました: {e}  (やり直していない。同じコマンドで続きから)")
        sys.exit(2)


if __name__ == "__main__":
    main()
