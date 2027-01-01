"""終わった日の楽天の出馬表から、**その日の時点の過去5走**（JRA・他地区を含む）を取る。

  python3 kako5.py [--ven 川崎] --day 20261014          # 1日だけ
  python3 kako5.py [--ven 川崎] --all [--kara 20250601] [--hours 2] [--max 30]
                                                       # cal.json の開催日を新しい順に。続きから・上限（時間／日数）つき
                                                       # --kara … この日より前は取らない（評価の鞍は 2025/06〜）
  python3 kako5.py [--ven 川崎] --stat                  # どこまで進んだか（通信しない）
  python3 kako5.py [--ven 川崎] --check [20261014]      # 取った分を harvest の過去走と突き合わせる（通信しない）

★ なぜ要るか … 3年分の評価の過去走は南関の結果を馬名でつないだもので、JRA・他地区の走が無い
  （notes/rules/mochikoshi.md の5番・ルール137）。終わった日の出馬表の頁は、過去5走が
  **その開催日の時点のまま**残っている（2025/06/18 と 2026/10/14 で確かめた）。
★ 頁の読み取りは syutuba.one をそのまま使う（ここには書かない）。保存の形も syutuba.py の card.json と同じで、
  馬ごとに kake ＝ 頁にはあるが読み取りが拾わない走の日付（取消・除外・中止など）だけ足す。
★ 過去走に開催日以後の日付が1つでもあったら、保存せずに止まる（リーク）。頁の日付・場が違っても止まる。
★ 過去走の waku は枠ではなく**そのときの馬番**（頁の「10番」。10/14 の537走で harvest の ub と全部一致）。
★ 過去走の c1（最初の角）は、川崎900m と角6段の鞍（川崎2000m など）では harvest の最初の角と**別の地点**。
  評価に混ぜるときは、どちらの地点にそろえるかを先に決める（--check が本数を出す）。
★ 頁の odds・nin は**確定後の値**。過去走のほかは当日の朝の材料として使わない。
★ 保存 … harvest_kako5/<場の頭><日>.json（例 kawa20261014.json）。1鞍ごとに書くので、途中で止めても続きから。
★ 取る鞍は harvest_<場>3y の結果にある鞍（結果が無い日は 1〜12R）。1件ずつ・間隔 SLEEP 秒。並列で回さない。
  絞られたら Blocked で止まる。粘らず時間を空けて続きから。
"""
import os, sys, re, json, time
if "--ven" not in sys.argv:
    sys.argv += ["--ven", "川崎"]           # ooi3y と ev_ven の既定の場が違うので、ここでそろえる
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import syutuba as S, ooi3y as O

OUT = os.path.join(HERE, "harvest_kako5")
NANKAN = ("大井", "船橋", "川崎", "浦和")
CELL = re.compile(r'class="race\b[^"]*"[^>]*>(.*?)</td>', re.S)
HI = re.compile(r"\b(\d\d)\.(\d\d)\.(\d\d)\b")


class Dame(Exception):
    """頁の中身がおかしい（未来の走・違う日・違う場・馬がいない）"""


def ymd(s):
    return "20" + s.replace(".", "")


def path(d):
    return os.path.join(OUT, "%s%s.json" % (O.PFX, d))


def jload(p):
    return json.load(open(p)) if os.path.exists(p) else {}


def res(d):
    return jload(os.path.join(O.OUT, "%s%s_res.json" % (O.PFX, d)))


def nokori(d):
    """まだ取っていない鞍"""
    return [R for R in sorted(map(int, res(d))) or range(1, 13) if str(R) not in jload(path(d))]


def tori(base, d, R):
    """1鞍。syutuba.one に読ませ、同じ頁で日付を確かめる"""
    page, real = [], S.get
    S.get = lambda u: page.append(real(u)) or page[0]
    try:
        v = S.one(base, R)
    finally:
        S.get = real
    h = page[0]
    t = re.search(r"<title>(.*?)</title>", h, re.S); t = t.group(1) if t else ""
    if O.VEN not in t or "%s/%s/%s" % (d[:4], d[4:6], d[6:]) not in t or not re.search(r"\b%dR" % R, t):
        raise Dame("違う頁です: %s" % t.strip())
    if not v["horses"]:
        raise Dame("馬が読めません")
    pos = [m.start() for m in re.finditer(r'class="number"', h)] + [len(h)]
    for a, b in zip(pos, pos[1:]):
        m = re.match(r'class="number"[^>]*>\s*(\d+)', h[a:b])
        x = m and next((x for x in v["horses"] if x["ub"] == int(m.group(1))), None)
        if not x:
            continue
        ds = [".".join(y.groups()) for y in (HI.search(S.flat(c)) for c in CELL.findall(h[a:b])) if y]
        yomi = [p["date"] for p in x["past"]]
        x["kake"] = [y for y in ds if y not in yomi]
        ato = [y for y in ds + yomi if ymd(y) >= d]
        if ato:
            raise Dame("%dR %s の過去走に開催日以後の日付 %s" % (R, x["name"], ato))
    return v


def toru(days, hours=None):
    os.makedirs(OUT, exist_ok=True)
    C, t0, n = O.load_cal(), time.time(), 0
    for i, d in enumerate(days, 1):
        if not C.get(d):
            print("%s は %s の開催日ではありません（cal.json に無い）" % (d, O.VEN)); continue
        D = jload(path(d))
        for R in nokori(d):
            if hours and time.time() - t0 > hours * 3600:
                print("時間の上限（%s時間）で止めました。%d鞍。同じコマンドで続きから" % (hours, n)); return
            try:
                D[str(R)] = tori(C[d], d, R)
            except (S.Blocked, Dame) as e:
                print("★ 止めました %s %dR: %s" % (d, R, e), flush=True); sys.exit(1)
            tmp = path(d) + ".tmp"
            json.dump(D, open(tmp, "w"), ensure_ascii=False); os.replace(tmp, path(d))
            n += 1; time.sleep(S.SLEEP)
        H = [h for v in D.values() for h in v["horses"]]
        print("[%d/%d] %s %d鞍 %d頭 過去走%d本（南関の外 %d本）" % (
            i, len(days), d, len(D), len(H), sum(len(h["past"]) for h in H),
            sum(p["venue"] not in NANKAN for h in H for p in h["past"])), flush=True)
    s = time.time() - t0
    print("%d鞍 %.0f秒%s" % (n, s, "（1鞍 %.1f秒）" % (s / n) if n else ""))


def kaisai():
    return [d for d, b in sorted(O.load_cal().items(), reverse=True) if b and res(d)]


def stat():
    A = kaisai(); z = [len(nokori(d)) for d in A]
    print("%s 開催日 %d ／ 取り終わり %d日・途中 %d日 ／ 残り %d鞍（およそ%.1f時間）" % (
        O.VEN, len(A), z.count(0), sum(0 < k and os.path.exists(path(d)) for d, k in zip(A, z)), sum(z), sum(z) * 1.9 / 3600))


def check(days):
    """取った分と、評価の過去走（ev_zure.prep と同じ harvest を馬名でつなぐ）の突き合わせ。見出しに無い数は0"""
    import ev_zure as Z, ooi_keikou as K, collections
    K.load = Z._load_cr
    hist = collections.defaultdict(dict)
    for r in Z.E.load_all():
        for x in r["rows"]:
            q = [K.pos_of(K.groups(s), x["ub"]) for _, s in sorted((r["corner_raw"] or {}).items(), key=lambda z: int(z[0]))]
            hist[x["name"]][r["day"], r["ven"]] = (r["dist"], x["chaku"], q)
    c = collections.Counter(); ng = []; soto = collections.Counter(); te = collections.Counter()
    for d in days:
        for R, v in jload(path(d)).items():
            for h in v["horses"]:
                c["頭"] += 1; E = hist.get(h["name"], {})
                mae = sorted((k for k in E if k[0] < d), reverse=True)[:5]
                P = h["past"]; S_ = [p for p in P if p["venue"] not in NANKAN]
                c["頁の走"] += len(P); c["harvestの走"] += len(mae); c["外の走"] += len(S_); c["外の走がある馬"] += bool(S_)
                c["JRAの走がある馬"] += any(S.is_jra(p["venue"]) for p in P)
                c["本数が増える馬"] += len(P) > len(mae); c["本数が減る馬"] += len(P) < len(mae)
                c["harvestは0本・頁はある馬"] += bool(P) and not mae
                c["読めなかった走"] += len(h["kake"]); soto.update(p["venue"] for p in S_)
                c["開催日以後の走"] += sum(ymd(p["date"]) >= d for p in P)
                aru = {(ymd(p["date"]), p["venue"]) for p in P}
                if P:                     # 頁の5走の範囲にあるのに頁に無い harvest の走
                    lo = min(ymd(x) for x in [p["date"] for p in P] + h["kake"]) if len(P) + len(h["kake"]) >= 5 else "0"
                    for k in mae:
                        if k[0] >= lo and k not in aru: c["harvestにだけある走"] += 1; ng.append((d, R, h["name"], "harvestだけ", k, E[k]))
                for p in P:
                    if p["venue"] not in NANKAN: continue
                    c["南関の走"] += 1; e = E.get((ymd(p["date"]), p["venue"]))
                    if not e: c["harvestに無い南関の走"] += 1; ng.append((d, R, h["name"], "頁だけ", p["date"], p["venue"], p["dist"])); continue
                    c["照合"] += 1; q, t = e[2], p["tsuka"]
                    if e[0] == p["dist"]: c["距離が一致"] += 1
                    else: ng.append((d, R, h["name"], "距離", p["date"], p["venue"], p["dist"], e[0]))
                    if e[1] == p["chaku"]: c["着順が一致"] += 1
                    else: ng.append((d, R, h["name"], "着順", p["date"], p["venue"], p["chaku"], e[1]))
                    if not q or None in q or not t: c["harvestに通過順が無い"] += 1; continue
                    c["通過を照合"] += 1
                    # 角6段の鞍 … 頁は1周目の3・4角と最後の3・4角、harvest の corner_raw は1・2・3・4角（1周目を上書き）。
                    # 比べられるのは最後の2つだけで、**最初の角（c1）は別の地点**。
                    roku = Z.E.NCOR.get((p["venue"], p["dist"])) == 6
                    if roku and t[-2:] == q[-2:]: c["通過が一致（角6段・最後の2つ）"] += 1
                    elif t == q: c["通過が全部一致"] += 1
                    elif len(t) > len(q) and t[-len(q):] == q:
                        c["通過が一致（頁は手前に1地点多い）"] += 1; te[p["venue"], p["dist"]] += 1
                    else: ng.append((d, R, h["name"], "通過", p["date"], p["venue"], p["dist"], t, q))
    for k, n in c.items(): print("%s\t%d" % (k, n))
    print("南関の外", dict(soto.most_common()))
    print("頁が手前に1地点多い", {"%s%d" % k: n for k, n in te.most_common()})
    print("合わない %d" % len(ng)); [print(" ", *x) for x in ng[:40]]


def main():
    a = sys.argv[1:]
    val = lambda k, f: f(a[a.index(k) + 1]) if k in a else None
    if "--day" in a:
        toru([val("--day", str)], val("--hours", float))
    elif "--all" in a:
        toru([d for d in kaisai() if d >= (val("--kara", str) or "") and nokori(d)][:val("--max", int)], val("--hours", float))
    elif "--stat" in a:
        stat()
    elif "--check" in a:
        i = a.index("--check") + 1
        check([a[i]] if i < len(a) and a[i].isdigit() else [d for d in kaisai() if os.path.exists(path(d))])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
