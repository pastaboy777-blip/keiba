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
  ほかの場(中山・阪神・中京など。今の開催の傾向ノートが無い場)は土台の選び方(2026-12-01〜):
    芝 : 4角中団(相対0.35〜0.75)で上がり3位内 → 終い候補 の順 → 赤2頭。白は残り＋逃げ馬
    ダ : 4角前1/3かつ上がり3位内を上がり順 → 赤2頭。白は残り＋逃げ馬
    重賞の芝(JRA公式の鞍ページのグレード表記): ペースを1段速めに見て、4角中団〜後ろ(相対0.35以上)で
         赤でない馬の上がり最上位を白の先頭に必ず入れる(CLAUDE.md 自己改善。2026-12-01〜 東京・京都も。--juushou-old で外す)
    内回り/外回り(中山・阪神・新潟)は理由の欄に書くだけで、選び方は変えない
    東京ダの決まり(4角1〜up番手)は東京だけ。上がりは東京・京都と同じく展開図の予想の上がり順位
  東京・京都以外は、赤でない馬の予想上がり最上位を白の先頭に入れる(2026-12-27〜。頭数は変えない。--agari-shiro-nashi で外す)
  白は3頭まで。材料なしの馬(過去走なし・条件の材料なし)は、白に空きがあれば白に入れ、入らなければ「切らず枠外」と理由に書く。
  新馬戦(全頭材料なし)は見送り。
  京都芝の内回り/外回りは、JRA公式の各鞍のページの「芝・右 外」表記で決める(3秒間隔。結果は data/jra/course_YYYYMMDD.json に残す)。
  取れないときは距離から既定(1200・2000=内、1800・2200・2400=外)。1400・1600 は取れないと止める。
  中山・阪神・新潟の芝も同じく公式の表記で決める。取れないときの既定
    中山: 1200・1600・2200・2600=外、1800・2000・2500・3600=内(止める距離なし)
    阪神: 1600・1800・2400・2600=外、1200・1400・2000・2200・3000=内、3200 は取れないと止める(外→内)
    新潟: 1600・1800=外、1200・1400・2200・2400=内、2000 は取れないと止める(内外とも使う)
  重賞かどうか(京都・東京以外の芝で、クラスがオープンか不明の鞍)も同じページから取り data/jra/grade_YYYYMMDD.json に残す。

引数
  --date YYYY-MM-DD   (必須)
  --place             場(カンマで複数。既定は morning_YYYYMMDD.json の場すべて。東京・京都以外は土台の選び方)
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
  --no-oginai         補いをしない(前のとおり)。補い(2026-12-01〜)は、条件に合う馬が1頭もいなくて赤が空になる鞍だけ、
                      芝=4角前2/3(相対0.67以内、pos では 0.33以上)、ダ=4角前1/2 の中で予想の上がり最上位を赤1頭にして理由に「（補い）」
  --juushou-old       重賞の芝の白(中団〜後ろの上がり上位を白の先頭に必ず)を東京・京都には入れない(前のとおり。2026-12-01〜は全場)
  --zu-extra          図だけに足す jra_tenkai_zu.py の引数(例 "--circle2-one --legend-white 相手")
  --nashi-kishu-nashi 展開図の材料なしの馬を騎手の位置取りで前後に振らない(jra_tenkai_zu.py に渡す。前のとおり)
  --zure-hosei-nashi  展開図の予想の前後の端を真ん中へ寄せない(jra_tenkai_zu.py に渡す。前のとおり)
  --zure-hosei-k4-mae 展開図の4角の予想も1角と同じ 0.2 で寄せる(jra_tenkai_zu.py に渡す。2026-12-14 より前の形。既定は4角 0.3)
  --kankaku-nashi     理由の欄に赤白の馬の「前走からの日数・当日の増減・斤量」を書かず、図の「休み明け」の札も出さない(前のとおり)。
                      既定(2026-12-12〜)は書く。前走から180日を超える馬は「(休み明け)」。表示だけで、赤白の選び方は1頭も変えない
                      (南関ルール1: 間隔の浮いた馬を主観で切らない)。前走は data/jra/races.jsonl のその日より前でいちばん近い走
  --makekata-nashi    理由の欄に「／負け方 …」を書かず、図の札も出さない(前のとおり)。既定(2026-12-14〜)は、赤で予想4角が後ろ1/3か
                      外枠(馬番が頭数の2/3より外)なら「届かず注意」、白で予想4角が前1/3かつ予想上がり順位が下半分なら「止まり注意」。
                      表示だけで、赤白の選び方は1頭も変えない(12/12・12/13: 赤の負けは間に合わず・外回し、白の負けは止まった)
  --maenokori         前残りの日(同じ場・芝ダの終わった鞍が3鞍以上で、勝ち馬に4角後ろ1/3が0頭)に、予想4角が後ろ1/3の赤を1頭だけ
                      前2/3の予想上がり最上位と入れ替える(外した馬は白に回す)。重賞の芝では入れ替えない。既定はしない
                      (12/12・12/13・12/19 で試すと、12/12 は良く、12/13・12/19 は悪くなった。12/19 中京12R は勝ち馬⑭を赤から下げた)
  --mae-me-nashi      理由の欄に「／前へ行く目 …」を書かず、図の1角の「前へ行く目あり」の札も出さない(前のとおり)。既定(2026-12-18〜)は、
                      前走の1角が予想1角より0.2以上前で、予想1角が前半(相対0.5未満)の馬(印に関係なく)を並べる。
                      --mae-me-zen で後ろ半分の馬も並べる(2026-12-18 の最初の形)。表示だけで、赤白の選び方は1頭も変えない
                      (notes/live/20261218_jra_kaizen.md: 予想より前で運んだ馬にこの材料が多かった日が4日中3日)
  --bure-nashi        理由の欄に「／位置ぶれ大 …」を書かず、図の1角の「位置ぶれ大」の札も出さない(前のとおり)。既定(2026-12-20〜)は、
                      近5走のうち同じ芝ダの走(3走以上)の1角の相対位置の標準偏差が0.22以上の馬を並べる。表示だけで、赤白・予想の並びは変えない
                      (notes/live/20261220_jra_kensho.md: 12/12・12/13・12/19・12/20 の4日とも、この札の馬のほうが予想とのずれが大きかった)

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
# 場 → (距離 → 外回りか の既定, 公式が取れないと止める距離)。京都は SOTO_DEFAULT と同じで、表にない距離は止める
SOTO_TABLE = {
    "京都": (SOTO_DEFAULT, None),
    "中山": ({1200: True, 1600: True, 2200: True, 2600: True, 1800: False, 2000: False, 2500: False, 3600: False}, ()),
    "阪神": ({1600: True, 1800: True, 2400: True, 2600: True, 1200: False, 1400: False, 2000: False, 2200: False, 3000: False}, (3200,)),
    "新潟": ({1600: True, 1800: True, 1200: False, 1400: False, 2200: False, 2400: False}, (2000,)),
}
GRADE_RX = r'alt="(G(?:&#8544;|&#8545;|&#8546;|Ⅰ|Ⅱ|Ⅲ)|J・G[^"]*|L)"'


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
               "kouho": r.get("kouho") or [], "maeme": bool(r.get("maeme")), "bure": r.get("bure")} for r in sorted(rows, key=lambda r: r["ub"])]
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


# 2026-12-05 修正: ページ全体から最初のグレード画像を拾っていたため、出走馬の過去走欄の重賞(キーンランドC G3 など)を
# その鞍のグレードと取り違えていた(12/6 中山11R ラピスラズリS=リステッド、阪神11R りんくうS=グレードなし が G3 に)。
# レース名の欄(<span class="race_name">)の中だけを見る。リステッドの画像(alt="リステッド")は L。前の動きは --grade-zentai
GRADE_ZENTAI = False


def _grade(html: str) -> str:
    import html as _h
    if not GRADE_ZENTAI:
        rn = re.search(r'<span class="race_name">(.*?)</h2>', html, re.S)
        if not rn:
            return ""
        html = rn.group(1).replace('alt="リステッド"', 'alt="L"')
    m = re.search(GRADE_RX, html)
    return _h.unescape(m.group(1)).replace("Ⅰ", "1").replace("Ⅱ", "2").replace("Ⅲ", "3") if m else ""


def fetch_courses(ymd: str, want: set[str], grades: dict | None = None) -> dict[str, str]:
    """race_id → 「芝・右 外」などのコース表記。出馬表(accessD)を先に、無ければ結果(accessS)をたどる。
    grades を渡すと、同じページのグレード表記(G1/G2/G3/L、無ければ "")も race_id → で入れる。"""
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
                    h = f.post(U, c)
                    t = _course_text(h)
                    if t:
                        got[r] = t
                        if grades is not None:
                            grades[r] = _grade(h)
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
                        h = f.post(U, c)
                        t = _course_text(h)
                        if t:
                            got[r] = t
                            if grades is not None:
                                grades[r] = _grade(h)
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


def course_grade(place: str, ymd: str, races: list[dict], grade_only: bool = False) -> tuple[dict[int, str], dict[int, str]]:
    """京都・東京以外の場の芝の鞍 → (R → 「外回り」「内回り」など, R → グレード)。
    キャッシュ data/jra/course_YYYYMMDD.json(コース表記)・data/jra/grade_YYYYMMDD.json(グレード)。"""
    cp, gp = JRA / f"course_{ymd}.json", JRA / f"grade_{ymd}.json"
    cache = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    gcache = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else {}
    table, stop = (None, ()) if grade_only else SOTO_TABLE.get(place, (None, ()))
    need = {r["race_id"]: r for r in races}
    want_c = {k for k in need if table is not None and k not in cache}
    want_g = {k for k, r in need.items() if r.get("race_class") in (None, "", "オープン") and k not in gcache}
    if want_c | want_g:
        gr: dict = {}
        got = fetch_courses(ymd, want_c | want_g, gr)
        if got:
            cache.update(got)
            cp.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        for k in want_g:
            if k in got:
                gcache[k] = gr.get(k, "")
        if gr or want_g:
            gp.write_text(json.dumps(gcache, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    lab, grade = {}, {}
    for k, r in need.items():
        rno, d = int(k[-2:]), r["distance"]
        if k in gcache and gcache[k]:
            grade[rno] = gcache[k]
        elif k in want_g and k not in gcache:
            print(f"  {place}{rno}R 芝{d} グレードが公式から取れず(重賞の扱いはしない)")
        if table is None:
            continue
        if k in cache:
            lab[rno] = ("外回り" if "外" in cache[k] else "内回り")
            print(f"  {place}{rno}R 芝{d} 公式「{cache[k]}」→ {lab[rno]}")
        elif d in table and d not in stop:
            lab[rno] = "外回り" if table[d] else "内回り"
            print(f"  {place}{rno}R 芝{d} 公式が取れず、距離から既定で {lab[rno]}")
        elif d in stop:
            sys.exit(f"{place}{rno}R 芝{d}m の内回り/外回りが JRA 公式から取れません({'・'.join(map(str, stop))} は既定を置かない)。"
                     f" data/jra/course_{ymd}.json に \"{k}\": \"芝・右 外\" のように書けば続けられます")
        else:
            print(f"  {place}{rno}R 芝{d} 公式が取れず、既定の表にない距離(内外は書かない)")
    return lab, grade


# ---- 選び方(旧 pick.py) ----------------------------------------------------------------------
def pick(place: str, r: dict, soto: bool | None, old: bool, drop: set[int], grade: str = "", lab: str = "",
         oginai: bool = True, juushou_tk: bool = True, agari_shiro: bool = True) -> dict:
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
    elif place not in RULE_PLACES and sf == "ダ":   # 土台(傾向ノートの無い場)
        cand = sorted([h for h in kn if h["o4"] <= n / 3 and ag(h) <= 3], key=lambda h: (ag(h), h["o4"]))
        front_ng = {nige}
        rule = "土台 ダ: 4角前1/3かつ上がり3位内"
    elif place not in RULE_PLACES:   # 土台 芝
        c1 = sorted([h for h in kn if 0.35 <= rel(h) <= 0.75 and ag(h) <= 3], key=ag)
        c2 = sorted([h for h in kn if "終い候補" in h["kouho"] and h not in c1], key=ag)
        cand = c1 + c2
        front_ng = {nige}
        rule = "土台 芝: 4角中団(0.35〜0.75)で上がり3位内／終い候補" + (f"({lab})" if lab else "")
    elif soto:
        cand = sorted([h for h in kn if h["o4"] <= n / 3], key=lambda h: (ag(h), h["o4"]))
        rule = "外回り: 4角前1/3(上がり順)"
    else:
        cand = sorted([h for h in kn if rel(h) <= 0.5], key=lambda h: (ag(h), h["o4"]))
        rule = "内回り: 4角中団より前(上がり順)"
    front_ng -= drop
    cu = [h["ub"] for h in cand]
    red = [u for u in cu if not (old and u in front_ng)][:2]   # 11/28 以降: 逃げ馬も条件を満たせば赤。白の埋め(front_ng)は前のとおり
    oginai_why = ""
    if oginai and not red:   # 補い(2026-12-01〜): 条件に合う馬が1頭もいない鞍だけ。芝=4角前2/3、ダ=4角前1/2 の上がり最上位
        lim = 2 / 3 if sf == "芝" else 0.5
        og = sorted([h for h in kn if rel(h) <= lim and h["ag"]], key=lambda h: (h["ag"], h["o4"]))
        if og:
            red = [og[0]["ub"]]
            cu = [u for u in cu if u != red[0]]
            oginai_why = f"／（補い）条件に合う馬なし→4角前{'2/3' if sf == '芝' else '1/2'}の上がり最上位{M[red[0]]}を赤"
    white = []
    if place == "京都" and sf == "ダ" and nige and nige not in red and nige not in drop:
        white.append(nige)
    white += [u for u in cu if u not in red and u not in white]
    if front_ng:
        white += [u for u in sorted(front_ng, key=lambda u: u != nige) if u not in red and u not in white]
    white = white[:3]
    why = rule + oginai_why
    if (place not in RULE_PLACES or juushou_tk) and sf == "芝" and grade and grade[0] == "G":   # 重賞の芝: 中団〜後ろの上がり上位を白に必ず
        ush = sorted([h for h in kn if rel(h) >= 0.35 and h["ub"] not in red], key=lambda h: (ag(h), -h["o4"]))
        if ush:
            u = ush[0]["ub"]
            white = ([u] + [x for x in white if x != u])[:3]
            why += f"／{grade}の芝: ペースを1段速めに見て中団〜後ろの上がり上位{M[u]}を白に"
    if nashi and len(nashi) <= 3 - len(white):
        white += nashi
    if nashi and not set(nashi) <= set(white):
        why += f"／材料なし{''.join(M[u] for u in nashi)}は切らず枠外"
    if agari_shiro and place not in RULE_PLACES and (red or white):   # 2026-12-27〜: 赤でない馬の予想上がり最上位を白の先頭に。頭数は変えず、入る分だけ白の最後の馬が抜ける
        us = sorted([h for h in kn if h["ag"] and h["ub"] not in red and h["ub"] not in nashi], key=ag)
        if us and us[0]["ub"] not in white[:1]:
            u, mae = us[0]["ub"], white
            white = ([u] + [x for x in white if x != u])[:max(1, len(white))]
            if u not in mae:
                nuke = [x for x in mae if x not in white]
                why += f"／上がり最上位{M[u]}を白に" + (f"({''.join(M[x] for x in nuke)}と入れ替え)" if nuke else "")
    return dict(r=rno, k=f"{sf}{r['dist']}", red=red, white=white, why=why, nige=nige, sento=sento)


# ---- 前残りの日の赤の入れ替え(2026-12-19〜。notes/live/20261219_jra_kensho.md) ----
# 12/12・12/13・12/19 の3日、前が残る日に「後ろ・上がり上位」の赤が届かなかった。
# その日の同じ場・同じ芝ダで、この鞍より前の番号の鞍の結果が3鞍以上あり、その勝ち馬に4角後ろ1/3(相対2/3以上)が0頭なら
# 「前残りの日」とみて、赤のうち予想4角が後ろ1/3の馬を1頭だけ、予想4角が前2/3で予想上がり順位が最上位の馬と入れ替える。
# 外した馬は白の先頭に回す(消さない)。重賞の芝(中団〜後ろの上がり上位を必ず白に入れる作法)ではしない。
# 既定はしない(--maenokori で使う)。12/12・12/13・12/19 の3日で試すと2日悪くなった(notes/live/20261219_jra_kensho.md)。
_DAY_RES: dict = {}


def maenokori_day(date: str, place: str, sf: str, rno: int):
    """(終わった鞍の数, 勝ち馬のうち4角後ろ1/3の数)。結果は data/jra/races.jsonl の、その日のこの鞍より前の番号の鞍。"""
    if date not in _DAY_RES:
        rows = []
        p = JRA / "races.jsonl"
        if p.exists():
            for line in p.open(encoding="utf-8"):
                if f'"{date}"' not in line:
                    continue
                d = json.loads(line)
                if d.get("date") == date:
                    rows.append(d)
        _DAY_RES[date] = rows
    n_r, ushiro = 0, 0
    for d in _DAY_RES[date]:
        if d.get("place") != place or d.get("surface") != sf or int(d["race_id"][-2:]) >= rno:
            continue
        w = [x for x in d.get("result") or [] if x.get("finish_pos") == 1 and x.get("corner_pos")]
        n = d.get("field_size") or len(d.get("result") or [])
        if not w or n < 2:
            continue
        c = w[0]["corner_pos"]
        c4 = int(c[-1]) if not isinstance(c, str) else int(re.findall(r"\d+", c)[-1])
        n_r += 1
        ushiro += (c4 - 1) / (n - 1) >= 2 / 3
    return n_r, ushiro


def maenokori(date: str, place: str, r: dict, x: dict, grade: str) -> dict:
    """前残りの日なら、後ろ1/3の赤を1頭だけ前2/3の上がり最上位と入れ替える。当たらなければ x をそのまま返す。"""
    rno, sf, nk = int(r["rno"]), r["surface"], r["n_known"]
    if not x.get("red") or (sf == "芝" and grade and grade[0] == "G"):
        return x
    n_r, ushiro = maenokori_day(date, place, sf, rno)
    if n_r < 3 or ushiro:
        return x
    hs = {h["ub"]: h for h in r["horses"]}
    back = [u for u in x["red"] if hs.get(u, {}).get("o4") and hs[u]["o4"] > nk * 2 / 3]
    if not back:
        return x
    down = max(back, key=lambda u: hs[u]["o4"])
    cand = sorted([h for h in r["horses"] if h.get("o4") and h["o4"] <= nk * 2 / 3 and h.get("ag") and h["ub"] not in x["red"]],
                  key=lambda h: (h["ag"], h["o4"]))
    if not cand:
        return x
    up = cand[0]["ub"]
    red = [up if u == down else u for u in x["red"]]
    white = [down] + [u for u in x["white"] if u not in (down, up)]
    why = x["why"] + f"／前残りの日(この場の{'芝' if sf == '芝' else 'ダ'}{n_r}鞍で勝ち馬の4角後ろ1/3が0頭)で後ろの赤{M[down]}を白に下げ、前2/3の上がり最上位{M[up]}を赤に"
    return dict(x, red=red, white=white, why=why)


YASUMI_DAYS = 180   # 前走からこの日数を超えると「休み明け」の札(表示だけ。赤白の選び方は変えない)


def kankaku_info(date: str, place: str) -> dict:
    """出馬表の馬番 → {"days": 前走からの日数, "dw": 当日の増減(出馬表に入っていれば), "kin": 斤量}。
    前走は data/jra/races.jsonl の、その日付より前でいちばん近い走(地方・海外の行も含む)。"""
    ymd = date.replace("-", "")
    sb = [json.loads(line) for line in (JRA / f"shutuba_{ymd}.jsonl").open(encoding="utf-8") if line.strip()]
    want = {x["horse_id"] for d in sb if d["place"] == place for x in d["result"]}
    last = {}
    for line in (JRA / "races.jsonl").open(encoding="utf-8"):
        if not line.strip():
            continue
        d = json.loads(line)
        if d["date"] >= date:
            continue
        for x in d.get("result") or []:
            h = x.get("horse_id")
            if h in want and d["date"] > last.get(h, ""):
                last[h] = d["date"]
    import datetime as _dt
    out = {}
    for d in sb:
        if d["place"] != place:
            continue
        rno = int(d["race_id"][-2:])
        for x in d["result"]:
            lp = last.get(x["horse_id"])
            out[(rno, x["umaban"])] = {
                "days": (_dt.date.fromisoformat(date) - _dt.date.fromisoformat(lp)).days if lp else None,
                "dw": x.get("weight_diff"), "kin": x.get("kinryo")}
    return out


def kankaku_text(rno: int, red: list, white: list, info: dict) -> str:
    """理由の欄の後ろに足す「／間隔 ⑰90日・56kg、⑮216日(休み明け)・+10kg・56kg」。印がなければ空。"""
    parts = []
    for u in list(red) + [u for u in white if u not in red]:
        k = info.get((rno, u)) or {}
        t = [f"{k['days']}日" + ("(休み明け)" if k["days"] > YASUMI_DAYS else "") if k.get("days") is not None else "前走なし"]
        if k.get("dw") is not None:
            t.append(f"{k['dw']:+d}kg")
        if k.get("kin") is not None:
            t.append(f"{k['kin']:g}kg")
        parts.append(M[u] + "・".join(t))
    return ("／間隔 " + "、".join(parts)) if parts else ""


def makekata_text(r: dict, red: list, white: list) -> str:
    """理由の欄の後ろに足す「／負け方 ⑰届かず注意(後ろ)、⑥止まり注意」(表示だけ。赤白の選び方は変えない)。
    決まりは jra_tenkai_zu.makekata と同じ(o4=予想4角の順位・上がり順位は build の rk)。当たる馬がいなければ空。"""
    import jra_tenkai_zu as Z
    hs = {h["ub"]: h for h in r["horses"]}
    nag = sum(1 for h in r["horses"] if h.get("ag") is not None)
    parts = []
    for col, us in (("赤", red), ("白", [u for u in white if u not in red])):
        for u in us:
            h = hs.get(u) or {}
            t = Z.makekata(col, u, h.get("o4"), r["n_known"], r["n"], h.get("ag"), nag)
            if t:
                parts.append(M[u] + t)
    return ("／負け方 " + "、".join(parts)) if parts else ""


def maeme_text(r: dict) -> str:
    """理由の欄の後ろに足す「／前へ行く目 ⑤⑫」(前走の1角が予想1角より0.2以上前の馬。表示だけ)。いなければ空。"""
    us = [h["ub"] for h in r["horses"] if h.get("maeme")]
    return ("／前へ行く目 " + "".join(M[u] for u in us)) if us else ""


def bure_text(r: dict) -> str:
    """理由の欄の後ろに足す「／位置ぶれ大 ④⑩」(近5走・同じ芝ダの1角のばらつきが大きい馬。表示だけ)。いなければ空。"""
    us = [h["ub"] for h in r["horses"] if h.get("bure")]
    return ("／位置ぶれ大 " + "".join(M[u] for u in us)) if us else ""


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
            # 出馬表の行(JRA公式の jra_shutuba.py / 競馬ブックの kb_jra_harvest.py)は残す
            if m and m.group(1) >= date and '"source": "jra.go.jp shutuba"' not in line \
                    and '"source": "keibabook shutuba"' not in line:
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
    ap.add_argument("--no-oginai", action="store_true")
    ap.add_argument("--juushou-old", action="store_true")
    ap.add_argument("--nashi-kishu-nashi", action="store_true",
                    help="展開図の材料なしの馬を騎手の位置取りで振らない(jra_tenkai_zu.py --nashi-kishu-nashi)")
    ap.add_argument("--zure-hosei-k4-mae", action="store_true",
                    help="展開図の4角の予想も1角と同じ 0.2 だけ寄せる(jra_tenkai_zu.py に渡す。前のとおり)")
    ap.add_argument("--zure-hosei-nashi", action="store_true",
                    help="展開図の予想の前後の端を縮めない(jra_tenkai_zu.py --zure-hosei-nashi。2026-12-12 より前の形)")
    ap.add_argument("--mae-me-nashi", action="store_true",
                    help="理由の欄に「／前へ行く目 …」を書かず、図の「前へ行く目あり」の札も出さない(2026-12-18 より前の形)")
    ap.add_argument("--bure-nashi", action="store_true",
                    help="理由の欄に「／位置ぶれ大 …」を書かず、図の1角の「位置ぶれ大」の札も出さない(2026-12-20 より前の形)")
    ap.add_argument("--maenokori", action="store_true",
                    help="前残りの日に後ろの赤を1頭だけ前2/3の上がり最上位と入れ替える(既定はしない。12/12・12/13・12/19 で3日中2日悪くなったため)")
    ap.add_argument("--mae-me-zen", action="store_true",
                    help="「前へ行く目」を予想1角の後ろ半分の馬にも付ける(2026-12-18 の最初の形。jra_tenkai_zu.py に渡す)")
    ap.add_argument("--makekata-nashi", action="store_true",
                    help="理由の欄に赤「届かず注意」・白「止まり注意」を書かず、図の札も出さない(2026-12-14 より前の形)")
    ap.add_argument("--kankaku-nashi", action="store_true",
                    help="理由の欄に赤白の馬の間隔・増減・斤量(180日超は「休み明け」)を書かない(2026-12-12 より前の形)。"
                         "図の「休み明け」の札も出さない(jra_tenkai_zu.py --kankaku-nashi)")
    ap.add_argument("--agari-shiro-nashi", action="store_true",
                    help="赤でない馬の予想上がり最上位を白の先頭に入れない(2026-12-27 より前の選び方)")
    ap.add_argument("--grade-zentai", action="store_true",
                    help="グレードをページ全体の最初のグレード画像から取る(2026-12-05 より前の動き。過去走欄の重賞を拾う)。"
                         "キャッシュ data/jra/grade_YYYYMMDD.json があるとそちらが使われる")
    a = ap.parse_args()
    global GRADE_ZENTAI
    GRADE_ZENTAI = a.grade_zentai
    ymd = a.date.replace("-", "")
    morning = json.loads((JRA / f"morning_{ymd}.json").read_text(encoding="utf-8"))["places"]
    places = [p for p in (a.place.split(",") if a.place else morning) if p]
    for p in places:
        if p not in RULE_PLACES:
            print(f"{p}: 今の開催の傾向ノートが無い場なので土台の選び方(芝=4角中団で上がり3位内／終い候補、ダ=4角前1/3で上がり3位内)")
    marks_p = Path(a.marks) if a.marks else ROOT / "scripts" / "daily" / f"marks_{ymd}.json"
    marks = json.loads(marks_p.read_text(encoding="utf-8")) if marks_p.exists() else {}
    data = prep_data(Path(a.pace_data or JRA / f"all_{ymd}.jsonl"), a.date, a.keep_today)
    force, drop = parse_hand(a.force), {k: {int(x) for x in v.split(",") if x.strip().isdigit()} for k, v in parse_hand(a.drop).items()}
    try:
        for p in places:
            zu_args = (a.zu_args.split() if a.zu_args is not None else morning[p]["zu_args"]) \
                + (["--zure-hosei-nashi"] if a.zure_hosei_nashi else []) + (["--zure-hosei-k4-mae"] if a.zure_hosei_k4_mae else []) + (["--nashi-kishu-nashi"] if a.nashi_kishu_nashi else []) \
                + (["--mae-me-zen"] if a.mae_me_zen else [])
            if a.png_only:
                make_png(a.date, p, marks["nerai"][p], data, zu_args, a.zu_extra.split() + (["--kankaku-nashi"] if a.kankaku_nashi else []) + (["--makekata-nashi"] if a.makekata_nashi else []) + (["--mae-me-nashi"] if a.mae_me_nashi else []) + (["--bure-nashi"] if a.bure_nashi else []))
                continue
            rows = dump_place(a.date, p, data, zu_args)
            soto, lab, grade = {}, {}, {}
            if p == "京都" and any(r["surface"] == "芝" for r in rows):
                sb = [json.loads(line) for line in (JRA / f"shutuba_{ymd}.jsonl").open(encoding="utf-8") if line.strip()]
                soto = kyoto_soto(ymd, [x for x in sb if x["place"] == p and x["surface"] == "芝"])
            if (p not in RULE_PLACES or not a.juushou_old) and any(r["surface"] == "芝" for r in rows):
                sb = [json.loads(line) for line in (JRA / f"shutuba_{ymd}.jsonl").open(encoding="utf-8") if line.strip()]
                lab, grade = course_grade(p, ymd, [x for x in sb if x["place"] == p and x["surface"] == "芝"],
                                          grade_only=p in RULE_PLACES)
            kk = {} if a.kankaku_nashi else kankaku_info(a.date, p)
            nerai = marks.setdefault("nerai", {}).setdefault(p, {})
            races = nerai.setdefault("races", {})
            shiro = {}
            for r in sorted(rows, key=lambda r: int(r["rno"])):
                rno = int(r["rno"])
                x = pick(p, r, soto.get(rno), a.nige_shiro, drop.get((p, rno), set()), grade.get(rno, ""), lab.get(rno, ""),
                         oginai=not a.no_oginai, juushou_tk=not a.juushou_old, agari_shiro=not a.agari_shiro_nashi)
                if a.maenokori:
                    x = maenokori(a.date, p, r, x, grade.get(rno, ""))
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
                if not a.kankaku_nashi:   # 表示だけ(赤白は変えない)。手で見直した鞍の理由に前の間隔の欄があれば差し替える
                    x["why"] = re.sub(r"／間隔 .*$", "", x["why"]) + kankaku_text(rno, x["red"], x["white"], kk)
                if not a.makekata_nashi:   # 表示だけ(赤白は変えない)。理由に前の負け方の欄があれば差し替える
                    x["why"] = re.sub(r"／負け方 .*$", "", x["why"]) + makekata_text(r, x["red"], x["white"])
                if not a.mae_me_nashi:   # 表示だけ(赤白は変えない)。理由に前の欄があれば差し替える
                    x["why"] = re.sub(r"／前へ行く目 .*$", "", x["why"]) + maeme_text(r)
                if not a.bure_nashi:   # 表示だけ(赤白は変えない)。理由に前の欄があれば差し替える
                    x["why"] = re.sub(r"／位置ぶれ大 .*$", "", x["why"]) + bure_text(r)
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
                make_png(a.date, p, marks["nerai"][p], data, (a.zu_args.split() if a.zu_args is not None else morning[p]["zu_args"])
                         + (["--zure-hosei-nashi"] if a.zure_hosei_nashi else []) + (["--zure-hosei-k4-mae"] if a.zure_hosei_k4_mae else []) + (["--nashi-kishu-nashi"] if a.nashi_kishu_nashi else []) + (["--mae-me-zen"] if a.mae_me_zen else []),
                         a.zu_extra.split() + (["--kankaku-nashi"] if a.kankaku_nashi else []) + (["--makekata-nashi"] if a.makekata_nashi else []) + (["--mae-me-nashi"] if a.mae_me_nashi else []) + (["--bure-nashi"] if a.bure_nashi else []))
    finally:
        if data != str(a.pace_data or JRA / f"all_{ymd}.jsonl"):
            os.unlink(data)


if __name__ == "__main__":
    main()
