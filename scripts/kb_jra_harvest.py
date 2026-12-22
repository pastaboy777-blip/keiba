"""競馬ブック(中央)から、前日の出馬表と出走馬の過去走を取って data/jra/ に置く(JRA公式・netkeiba が使えない環境の立て直し用)。

    python3 scripts/kb_jra_harvest.py --date 2026-12-12                 # 出馬表 → 出走馬の過去走
    python3 scripts/kb_jra_harvest.py --date 2026-12-12 --shutuba-only  # 出馬表だけ
    python3 scripts/kb_jra_harvest.py --date 2026-12-19 --kura 阪神11 中山11  # 出馬表は全鞍、過去走はその鞍の出走馬だけ
    python3 scripts/kb_jra_harvest.py --date 2026-12-12 --seiseki 中京11  # その鞍の出走馬の過去走のレース成績(全頭)を補う
    python3 scripts/kb_jra_harvest.py --date 2026-12-12 --build-only    # ネットに出ず、raw の HTML だけで作り直す
    python3 scripts/kb_jra_harvest.py --date 2026-12-12 --kekka         # 当日: 発走から15分たった鞍の結果(成績ページ)を races.jsonl に足す(出馬表・馬ページは取らない)
    python3 scripts/kb_jra_harvest.py --date 2026-12-12 --kekka 中山5   # 当日: その鞍だけ

出力(下流 jra_morning.py / jra_tenkai_zu.py / jra_nerai.py がそのまま読む形)
  data/jra/shutuba_YYYYMMDD.jsonl   1行1鞍。jra_shutuba.py と同じキー(result は着順なし)
  data/jra/races.jsonl              過去走。1行1鞍。jra_official.parse_race と同じキー
  data/jra/course_YYYYMMDD.json     race_id → コース表記(「芝Ａ・右外」)。jra_nerai.py の内回り/外回りのキャッシュ
  data/jra/grade_YYYYMMDD.json      race_id → G1/G2/G3/L。jra_nerai.py のグレードのキャッシュ

ID の体系
  race_id は JRA と同じ 12桁(年4+場2+回2+日2+R2。場は 01札幌…10小倉)に直して入れる。
    競馬ブックの12桁は 年4+回2+場2+日2+R2 で、場コードは競馬ブック独自(例 2026-12-12: 05中山 01阪神 02中京)。
    出馬表は日程ページの「中山N日目」の見出しで場を決め(kb_jra.races_from_nittei)、過去走は行の「2回京都9日目6R」から作る。
    元の競馬ブックの ID は kb_id に残す。
  horse_id は競馬ブックの馬コード(7桁)。JRA公式の10桁とは別物なので、JRA公式から取った races.jsonl と混ぜない。
    下流は出馬表の horse_id と races.jsonl の horse_id を突き合わせるだけなので、両方を競馬ブックでそろえれば動く。

過去走(馬ページの『完全データ』/db/uma/<馬コード>/kanzen。cookie 必須。1頭1リクエスト)
  1走1ブロックで、日付・天候馬場・開催(回・場・日・R)・芝ダ・距離・クラス・頭数・ゲート(=馬番)・馬体重・
  単勝オッズと人気・その馬の前半3F/上がり3F・ペース・レースの上がり4F/3F・通過順(1〜4角)・通し位置(内/中/外)・
  着順・その馬のタイム・騎手・斤量・ラップ・1〜5着の馬(馬コード・タイム・騎手・斤量)が取れる。
  取るのは「近10走」と「その日付から730日以内の全部」。中央の走だけ(地方・海外は捨てる)。
  1つのレースに複数の出走馬がいれば1行にまとめる。1〜5着の馬は(通過順なしで)行に入れる
  ── result[0] を勝ち馬にして、時計の基準(jra_time_model.target の result[0].time)が狂わないようにするため。
  ★取れないもの: 上がり順位(agari_rank。その鞍の全頭の上がりが無いため None)、増減(前の走の馬体重との差で埋める)、
    調教師、corners(4角の全頭の並び)、払戻。field_size は馬ページの頭数。
  --seiseki で、その鞍の出走馬の過去走のレース成績ページ(全頭の着順・通過順・上がり)を取り、行を全頭に置き換える
  (上がり順位も入る)。

守ること
  リクエストは 5.5秒以上あける(プロセスをまたいでも data/kb/.last_req で守る)。
  200 以外(403/429/503 を含む)・ログアウト状態(ページに logout が無い)は、その場で止める(やり直さない)。
  生の HTML は data/kb/raw/ に置き、再実行で取り直さない(止めても同じコマンドで続きから)。
  data/ と scripts/ana/kb.conf はコミットしない。kb.conf の中身は表示しない。
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as _html
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONF = ROOT / "scripts" / "ana" / "kb.conf"
JRA = ROOT / "data" / "jra"
KB = ROOT / "data" / "kb"
RAW = KB / "raw"
LAST = KB / ".last_req"
BASE = "https://p.keibabook.co.jp"
WAIT = 5.5
PLACES = ["札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉"]
JCODE = {"札幌": "01", "函館": "02", "福島": "03", "新潟": "04", "東京": "05",
         "中山": "06", "中京": "07", "京都": "08", "阪神": "09", "小倉": "10"}
# 地方・海外の走の race_id 用の場コード(年4+場2+月日4+R2 の12桁。JRA の 01〜10 と重ならない)。--chihou-nashi で入れない
CHIHOU = ["門別", "帯広", "盛岡", "水沢", "浦和", "船橋", "大井", "川崎", "金沢", "笠松", "名古屋", "園田", "姫路", "高知", "佐賀"]
CHIHOU_CODE = {p: f"{30 + i}" for i, p in enumerate(CHIHOU)}
CHIHOU_NASHI = [False]
CIR = {c: i + 1 for i, c in enumerate("①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳")}
NREQ = [0]
KEKKA_BABA_ASA = [False]


class Stop(Exception):
    pass


# ────────────────────────── 取得 ──────────────────────────
def fetch(path: str, cache: Path, force: bool = False, offline: bool = False, login_mark: str = "logout",
          redirect_ok: bool = False) -> str:
    """BASE+path を1本取る。キャッシュがあればそれ。前のリクエストから WAIT 秒(プロセスをまたいで)あける。"""
    if cache.exists() and cache.stat().st_size > 2000 and not force:
        return cache.read_text(encoding="utf-8", errors="replace")
    if offline:
        return ""
    KB.mkdir(parents=True, exist_ok=True)
    try:
        last = float(LAST.read_text())
    except (OSError, ValueError):
        last = 0.0
    w = WAIT - (time.time() - last)
    if w > 0:
        time.sleep(w)
    for k in range(2):
        r = subprocess.run(["curl", "-sS", "--max-time", "40", "-K", str(CONF),
                            "-w", "\n__HTTP__%{http_code}", BASE + path], capture_output=True)
        LAST.write_text(str(time.time()))
        NREQ[0] += 1
        body = r.stdout.decode("utf-8", "replace")
        m = re.search(r"\n__HTTP__(\d+)$", body)
        code = m.group(1) if m else "000"
        body = body[:m.start()] if m else body
        if code != "000" or k:
            break
        print(f"  接続できず(ステータスなし) {path}。60秒あけて1回だけやり直す", flush=True)   # 403 等はやり直さない
        time.sleep(60)
    if code == "302" and redirect_ok:   # 確定出馬がまだ(枠順確定前出馬 /cyuou/thursday/ へ飛ばされる)
        return ""
    if code != "200":
        raise Stop(f"HTTP {code} {path}")
    if login_mark and login_mark not in body:
        raise Stop(f"ログアウト状態のページが返った({login_mark} が無い) {path}")
    if "/kanzen" in path and "完全データは競馬ブックweb" in body:   # ログインはしているが会員の権限がない(完全データが出ない)。正常なページにも「ﾚｰｽMyﾒﾓは…会員のみのサービス」が各行にあるので、この文で判定する。キャッシュに残さず止める
        raise Stop(f"完全データが会員向けの案内に置き換わった(会員の権限が切れている) {path}")
    if "指定されたページは存在しません" in body:
        return body
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(body, encoding="utf-8")
    return body


# ────────────────────────── 素の解釈 ──────────────────────────
def flat(h: str) -> str:
    return re.sub(r"\s+", " ", h)


def txt(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _html.unescape(s or ""))).strip()


def nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "")


def tsec(s: str):
    """'2.11.0' -> 131.0 / '59.8' -> 59.8"""
    m = re.match(r"\s*(\d+)\.(\d{2})\.(\d)", s or "")
    if m:
        return round(int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 10, 1)
    m = re.match(r"\s*(\d{2})\.(\d)\b", s or "")
    return float(m.group(0)) if m else None


def fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def klass_of(s: str):
    """'3歳以上1勝クラス' '2歳新馬' 'オープン' → (race_class, race_type)"""
    s = nfkc(s).replace("500万", "1勝クラス").replace("1000万", "2勝クラス").replace("1600万", "3勝クラス")
    c = re.search(r"(新馬|未勝利|\d勝クラス|オープン)", s)
    t = re.search(r"(\d歳以上|\d歳)", s)
    return (c.group(1) if c else None), (t.group(1) if t else None)


def grade_of(s: str):
    s = nfkc(s)
    m = re.search(r"G\s*(III|II|I|[123])(?![A-Za-z])", s)
    if m:
        return "G" + {"I": "1", "II": "2", "III": "3"}.get(m.group(1), m.group(1))
    if re.search(r"\(L\)|リステッド", s):
        return "L"
    return None


def clean_name(s: str) -> str:
    """'第６２回 中日新聞杯(ＧⅢ)' → '中日新聞杯'"""
    s = nfkc(txt(s))
    s = re.sub(r"^第\s*\d+\s*回\s*", "", s)
    s = re.sub(r"\s*\((?:G(?:III|II|I|[123])|Jpn[123]|L|リステッド)\)\s*$", "", s)
    return s.strip()


def surface_of(s: str):
    s = s or ""
    return "障" if "障" in s else "芝" if "芝" in s else "ダ" if ("ダ" in s) else None


# ────────────────────────── 日程・出馬表 ──────────────────────────
def nittei(ymd: str, offline=False):
    sys.path.insert(0, str(ROOT / "scripts"))
    from kb_jra import races_from_nittei
    h = fetch(f"/cyuou/nittei/{ymd}", RAW / f"nittei_{ymd}.html", offline=offline)
    races, c2p = races_from_nittei(h)
    return races, c2p


def jra_rid(year, place, kai, nichi, r) -> str:
    return f"{int(year):04d}{JCODE[place]}{int(kai):02d}{int(nichi):02d}{int(r):02d}"


def parse_syutuba(h: str, kb_id: str, place: str, date: str, maeday: bool = False) -> dict:
    t = flat(h)
    hd = re.search(r"<h2>\s*(\d+)回(\S+?)(\d+)日目", t)
    kai, nichi = (hd.group(1), hd.group(3)) if hd else (kb_id[4:6], kb_id[8:10])
    if hd and hd.group(2) != place:
        raise Stop(f"{kb_id}: 見出しの場 {hd.group(2)} と日程ページの場 {place} が合わない")
    rno = int(kb_id[-2:])
    h1 = re.search(r'class="h1block">\s*<h1>(.*?)</h1>\s*<p>(.*?)</p>', t)
    name = clean_name(h1.group(1)) if h1 else ""
    cond = nfkc(txt(h1.group(2))) if h1 else ""
    dist = re.search(r'class="racekyori"><button[^>]*>(\d+)m', t)
    shiba = re.search(r'class="raceshibada">\s*\(?([^<)]*)\)?', t)
    course = nfkc(txt(shiba.group(1))) if shiba else ""
    start = re.search(r'class="hassotime">\s*(\d+:\d+)', t)
    cls, typ = klass_of(cond)
    if not cls:
        cls, typ2 = klass_of(name)
        typ = typ or typ2
    grade = grade_of(txt(h1.group(1)) if h1 else "")
    sfc = surface_of(course)
    if "障害" in name or "障害" in cond or "ジャンプ" in name:
        sfc = "障"
    tb = re.search(r'<table class="default syutuba.*?</table>', t)
    tbs = tb.group(0) if tb else ""
    hm = re.search(r"<thead>(.*?)</thead>", tbs)
    head = [re.sub(r"\s+", "", txt(x)) for x in re.findall(r"<th[^>]*>(.*?)</th>", hm.group(1))] if hm else []
    hidx = lambda *ns: next((head.index(n) for n in ns if n in head), None)  # noqa: E731
    H = {k: hidx(*v) for k, v in dict(name=("馬名",), sex=("性齢",), jk=("騎手",), kin=("重量", "斤量"),
                                       stable=("厩舎",), w=("馬体重(kg)", "馬体重"), dw=("増減",)).items()}
    res = []
    for tr in re.findall(r"<tr>(.*?)</tr>", tbs):
        mu = re.search(r'<td class="umaban">\s*(\d+)\s*</td>', tr)
        mn = re.search(r'<a href="/db/uma/(\d+)"[^>]*>([^<]+)</a>', tr)
        if not mn or (not mu and not maeday):
            continue
        wk = re.search(r'class="waku(\d)"', tr)
        tds = [txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr)]
        nm = txt(mn.group(2)).replace("★", "").strip()
        ni = next((i for i, c in enumerate(tds) if nm and nm in c), None)
        nm = re.sub(r"^[(（\[［][外地父市抽招][)）\]］]", "", nm).strip()
        off = (ni - H["name"]) if (ni is not None and H["name"] is not None) else None

        def g(k):
            if off is None or H.get(k) is None:
                return ""
            j = H[k] + off
            return tds[j] if 0 <= j < len(tds) else ""
        sa = re.match(r"(牡|牝|セン|セ|騸)\s*(\d{1,2})", nfkc(g("sex")))
        jk = re.sub(r"[\s▲△☆◇★]", "", nfkc(g("jk")))
        st_ = re.sub(r"^[美栗地外]\s*", "", g("stable")).strip()
        w = re.match(r"(\d{3})", g("w"))
        dwm = re.match(r"([+\-]?\d+)", nfkc(g("dw")))
        res.append({"finish_pos": None, "umaban": int(mu.group(1)) if mu else None, "waku": int(wk.group(1)) if wk else None,
                    "horse_id": mn.group(1), "horse_name": nm,
                    "sex_age": ({"セン": "セ", "騸": "セ"}.get(sa.group(1), sa.group(1)) + sa.group(2)) if sa else None,
                    "kinryo": fnum(g("kin")), "jockey": jk or None, "trainer": st_ or None,
                    "weight": int(w.group(1)) if w else None,
                    "weight_diff": int(dwm.group(1)) if (w and dwm) else None,
                    "corner_pos": [], "time": None, "agari": None, "popularity": None})
    return {"race_id": jra_rid(date[:4], place, kai, nichi, rno), "kb_id": kb_id, "date": date, "place": place,
            "name": name, "distance": int(dist.group(1)) if dist else 0, "surface": sfc, "baba": None,
            "field_size": len(res), "result": sorted(res, key=lambda x: (x["umaban"] or 99)), "lap": [], "corners": {},
            "payouts": {}, "race_class": cls, "race_type": typ, "grade": grade,
            "start": start.group(1) if start else None, "course": course,
            "source": "keibabook thursday" if maeday else "keibabook shutuba"}


# ────────────────────────── 完全データ(馬ページ) ──────────────────────────
def parse_kanzen(h: str, umacd: str) -> list[dict]:
    """馬ページ(完全データ)→ 1走1つ(古い順)。中央の走でないものも place=None で返す(馬体重の増減用)。"""
    t = flat(h)
    starts = [m.start() for m in re.finditer(r'<tr class="time">', t)]
    out = []
    for i, s in enumerate(starts):
        blk = t[s:(starts[i + 1] if i + 1 < len(starts) else len(t))]
        mh = re.search(r'<td rowspan="2" class="racemei[^"]*">\s*<p>(\d{4})年(\d+)月(\d+)日\(([^)]*)\)</p>\s*<p>(.*?)</p>', blk)
        if not mh:
            continue
        y, mo, d = mh.group(1), int(mh.group(2)), int(mh.group(3))
        tenki = mh.group(4)
        head = nfkc(txt(mh.group(5)))
        r = {"date": f"{y}-{mo:02d}-{d:02d}", "umacd": umacd}
        mp = re.match(r"(\d+)回(\S+?)(\d+)日目(\d+)R\((.*?)\s*(\d{3,4})m\)", head)
        r["place"] = mp.group(2) if mp and mp.group(2) in JCODE else None
        r["head"] = head
        r["ext"] = None
        if not r["place"]:   # 地方「大井12R(ダート・右外 1400m)」/ 海外「韓国(ダート・左 1200m)」
            me_ = re.match(r"(\S+?)(\d+)R\(", head)
            mo_ = re.match(r"([^\d(]+)\(", head)
            if me_ and me_.group(1) in CHIHOU_CODE:
                r["ext"], r["ext_place"], r["ext_rno"] = "地方", me_.group(1), int(me_.group(2))
            elif mo_:
                r["ext"], r["ext_place"], r["ext_rno"] = "海外", mo_.group(1).strip(), 0
        if mp:
            r.update(kai=int(mp.group(1)), nichi=int(mp.group(3)), rno=int(mp.group(4)),
                     course=mp.group(5), distance=int(mp.group(6)), surface=surface_of(mp.group(5)))
        else:
            md = re.search(r"\((.*?)\s*(\d{3,4})m\)", head)
            r.update(course=md.group(1) if md else None, distance=int(md.group(2)) if md else None,
                     surface=surface_of(md.group(1)) if md else None)
        bb = re.search(r"(良|稍重|稍|重|不良|不)", tenki.split("・")[-1])
        r["baba"] = bb.group(1)[0] if bb else None
        mk = re.search(r'<a href="/(?:cyuou/seiseki/(\d{12})|chihou/seiseki/\d{16})"[^>]*>(.*?)</a>\s*<p>(.*?)</p>', blk)
        r["kb_id"] = mk.group(1) if mk else None
        rn = mk.group(2) if mk else ""
        icon = re.search(r'<span class="icon_grade[^"]*">(.*?)</span>', rn)
        r["name"] = nfkc(txt(re.sub(r"<span.*?</span>", "", rn)))
        r["joken"] = nfkc(txt(mk.group(3))) if mk else ""
        ic = nfkc(txt(icon.group(1))) if icon else ""
        if ic:
            r["grade"] = grade_of(ic) or ("L" if ic == "L" else None)
            r["race_class"] = "オープン" if (r["grade"] or ic == "オープン") else klass_of(ic)[0]
            r["race_type"] = None
        else:
            r["grade"] = None
            r["race_class"], r["race_type"] = klass_of(r["name"])
        if "障" in (r.get("course") or "") or "障害" in r["name"]:
            r["surface"] = "障"
        # 時計の列(1〜5着+自分)と、馬・騎手の列
        tr_time = blk[:blk.find('<tr class="kbamei">')] if '<tr class="kbamei">' in blk else blk
        tcells = re.findall(r'<td( class="active")?>\s*(?:<!--.*?-->)?\s*([^<]*?)\s*</td>', tr_time)
        mkb = re.search(r'<tr class="kbamei">(.*?)</tr>', blk)
        kcells = re.findall(r"<td( class=\"active\")?>(.*?)</td>", mkb.group(1)) if mkb else []
        others = []
        for j, (act, tv) in enumerate(tcells[:6]):
            kc = kcells[j][1] if j < len(kcells) else ""
            jk = re.search(r'/db/kisyu/[^"]*"[^>]*>([^<]+)</a>\s*([\d.]+)?', kc)
            if act:
                r["time"] = tsec(tv)
                mm = re.search(r"\((.*?)\)", tv)
                r["margin"] = mm.group(1) if mm else ""
                r["jockey"] = re.sub(r"[\s▲△☆◇★]", "", nfkc(jk.group(1))) if jk else None
                r["kinryo"] = fnum(jk.group(2)) if jk and jk.group(2) else None
                continue
            mu = re.search(r'/db/uma/(\d+)"[^>]*>([^<]+)</a>', kc)
            if not tv or not mu:
                continue
            mm = re.search(r"\((.*?)\)", tv)
            others.append({"pos": j + 1, "horse_id": mu.group(1), "horse_name": txt(mu.group(2)),
                           "time": tsec(tv), "margin": mm.group(1) if mm else "",
                           "jockey": re.sub(r"[\s▲△☆◇★]", "", nfkc(jk.group(1))) if jk else None,
                           "kinryo": fnum(jk.group(2)) if jk and jk.group(2) else None})
        r["others"] = others
        det = re.search(r'<td rowspan="2" class="detail">(.*?)</td>\s*</tr>', blk)
        dd = det.group(1) if det else ""
        dtx = nfkc(txt(dd))
        mn = re.search(r"(\d+)頭(\d+)ｹﾞｰﾄ|(\d+)頭(\d+)ゲート", txt(dd))
        r["n"] = int(mn.group(1) or mn.group(3)) if mn else None
        r["gate"] = int(mn.group(2) or mn.group(4)) if mn else None
        mw = re.search(r"\b(\d{3})K", dtx)
        r["weight"] = int(mw.group(1)) if mw else None
        mo_ = re.search(r"([\d.]+)\((\d+)人気\)", dtx)
        r["odds"] = fnum(mo_.group(1)) if mo_ else None
        r["popularity"] = int(mo_.group(2)) if mo_ else None
        mf = re.search(r"前\s*([\d.]+)\s*-\s*後\s*([\d.]+)", dtx)
        r["first3"] = fnum(mf.group(1)) if mf else None
        ma = re.search(r"後\s*(\d+\.\d)", dtx)
        r["agari"] = fnum(ma.group(1)) if ma else None
        r["agari_bold"] = bool(re.search(r"後\s*<strong>", dd))   # 競馬ブックの太字(上がり最速)
        mpc = re.search(r"([HMS])ペース", dtx)
        r["pace"] = mpc.group(1) if mpc else None
        mr = re.search(r"上り\s*([\d.]*\d)?\s*-\s*(\d+\.\d)", dtx)
        r["race_4f"] = fnum(mr.group(1)) if mr and mr.group(1) else None
        r["race_3f"] = fnum(mr.group(2)) if mr else None
        mt = re.search(r'<ul class="tuka">(.*?)</ul>', dd)
        cp = []
        for li in re.findall(r"<li[^>]*>(.*?)</li>", mt.group(1) if mt else ""):
            v = txt(li)
            if not v:
                continue
            v = CIR.get(v, v)
            try:
                cp.append(int(v))
            except ValueError:
                pass
        r["corner_pos"] = cp
        ml = re.search(r"</ul>\s*</dt>\s*<dt>\s*<p>\s*(最内|内|中|外|大外)?\s*</p>", dd)
        r["lane"] = ml.group(1) if ml and ml.group(1) else None
        mc = re.search(r'class="k_datacyaku[^"]*">\s*([^<]*)</span>', dd)
        ck = txt(mc.group(1)) if mc else ""
        r["chaku_raw"] = ck
        r["finish_pos"] = int(re.match(r"(\d+)", ck).group(1)) if re.match(r"(\d+)着", ck) else None
        mlp = re.search(r'<tr class="laptime">\s*<td[^>]*>\s*<p>\s*([\d.\-\s]+?)\s*</p>', blk)
        r["lap"] = [float(x) for x in re.findall(r"\d+\.\d", mlp.group(1))] if mlp else []
        out.append(r)
    out.sort(key=lambda z: z["date"])
    prev = None
    for r in out:
        r["weight_diff"] = (r["weight"] - prev) if (r.get("weight") and prev) else None
        if r.get("weight"):
            prev = r["weight"]
    return out


def pick_runs(runs: list[dict], day: dt.date, n_recent=10, days=730) -> list[dict]:
    """中央の走のうち、day より前の近 n_recent 走 + day から days 日以内。"""
    def use(r):
        if r.get("place"):
            return True
        if CHIHOU_NASHI[0] or not r.get("ext"):
            return False
        # 地方は入れる。海外は通過順があるときだけ
        return r["ext"] == "地方" or bool(r.get("corner_pos"))
    rs = [r for r in runs if use(r) and r.get("distance") and dt.date.fromisoformat(r["date"]) < day]
    rs.sort(key=lambda r: r["date"], reverse=True)
    lim = day - dt.timedelta(days=days)
    return [r for i, r in enumerate(rs) if i < n_recent or dt.date.fromisoformat(r["date"]) >= lim]


def run_to_entry(r: dict) -> dict:
    return {"finish_pos": r["finish_pos"], "waku": None, "umaban": r.get("gate"), "horse_id": r["umacd"],
            "horse_name": r.get("horse_name"), "sex_age": None, "kinryo": r.get("kinryo"),
            "jockey": r.get("jockey"), "trainer": None, "time": r.get("time"), "margin": r.get("margin", ""),
            "corner_pos": r.get("corner_pos") or [], "agari": r.get("agari"), "popularity": r.get("popularity"),
            "weight": r.get("weight"), "weight_diff": r.get("weight_diff"), "win_odds": r.get("odds"),
            "agari_rank": None, "agari_best": r.get("agari_bold"), "first3": r.get("first3"), "lane": r.get("lane"),
            "full": True}


def ext_rid(r: dict) -> str:
    code = CHIHOU_CODE.get(r["ext_place"], "90")
    return f"{r['date'][:4]}{code}{r['date'][5:7]}{r['date'][8:10]}{r['ext_rno']:02d}"


def rid_of(r: dict) -> str:
    if r.get("place"):
        return jra_rid(r["date"][:4], r["place"], r["kai"], r["nichi"], r["rno"])
    return ext_rid(r)


def race_row_of(r: dict) -> dict:
    ext = r.get("ext") if not r.get("place") else None
    d = {"race_id": rid_of(r), "kb_id": r.get("kb_id"),
            "date": r["date"], "place": r["place"] or r.get("ext_place"), "name": r.get("name") or "", "distance": r["distance"],
            "surface": r["surface"], "baba": r.get("baba"), "field_size": r.get("n") or 0, "result": [],
            "lap": r.get("lap") or [], "race_class": r.get("race_class"), "race_type": r.get("race_type"),
            "grade": r.get("grade"), "corners": {}, "payouts": {}, "trio_odds": {}, "trifecta_odds": {},
            "pace": r.get("pace"), "race_3f": r.get("race_3f"), "race_4f": r.get("race_4f"),
            "course": r.get("course"), "source": "keibabook kanzen"}
    if ext:   # 地方・海外の行(中央の場の集計には場名が合わないので混ざらない)
        d["chiiki"] = ext
        d["source"] = "keibabook kanzen " + ext
    return d


def merge_run(rows: dict, r: dict, name: str):
    """1走を races の行に入れる(その馬の行は完全な形、1〜5着の他馬は通過順なし)。"""
    d = race_row_of(r)
    row = rows.get(d["race_id"])
    if row is None:
        rows[d["race_id"]] = row = d
    if row.get("source") == "keibabook seiseki":   # 全頭そろった行には触らない
        return
    for k in ("lap", "pace", "race_3f", "race_4f"):
        if not row.get(k) and d.get(k):
            row[k] = d[k]
    by = {x["horse_id"]: x for x in row["result"]}
    e = run_to_entry(dict(r, horse_name=name))
    if e["finish_pos"] is not None:      # 中止・除外はその馬の行を入れない(1〜5着の他馬は入れる)
        by[e["horse_id"]] = e
    for o in r.get("others") or []:
        x = by.get(o["horse_id"])
        if x and x.get("full"):
            continue
        by[o["horse_id"]] = {"finish_pos": o["pos"], "waku": None, "umaban": None, "horse_id": o["horse_id"],
                             "horse_name": o["horse_name"], "sex_age": None, "kinryo": o.get("kinryo"),
                             "jockey": o.get("jockey"), "trainer": None, "time": o.get("time"),
                             "margin": o.get("margin", ""), "corner_pos": [], "agari": None, "popularity": None,
                             "weight": None, "weight_diff": None, "win_odds": None, "agari_rank": None, "full": False}
    row["result"] = sorted(by.values(), key=lambda x: (x["finish_pos"] or 99, x["horse_id"]))


# ────────────────────────── レース成績(全頭) ──────────────────────────
def parse_seiseki(h: str, base: dict) -> dict | None:
    """/cyuou/seiseki/<kb_id> → 全頭の行。base は同じ鞍の kanzen 由来の行(日付・場・距離など)。"""
    sys.path.insert(0, str(ROOT / "scripts" / "ana"))
    import kb as K
    t = h
    head, _ = K._header(t, "馬名")
    if not head:
        return None
    I = {k: K._idx(head, *v) for k, v in dict(
        chaku=("着順",), waku=("枠番",), ub=("馬番",), name=("馬名",), sex=("性齢",),
        kin=("重量",), jk=("騎手",), time=("タイム",), sa=("着差",), pas=("通過順位",),
        agari=("上り3F",), nin=("単人気", "人気"), odds=("単勝オッズ", "単勝"),
        w=("馬体重",), dw=("増減",), stable=("厩舎", "調教師")).items()}
    res = []
    for tr in K._TR.finditer(t):
        c = K.cells(tr.group(1))
        m = re.search(r'/db/uma/(\d+)', tr.group(1))
        if not m or I["name"] is None:
            continue
        real = None
        mn = re.search(r'/db/uma/\d+"[^>]*>(?:<[^>]+>)*([^<]+)', tr.group(1))
        real = txt(mn.group(1)) if mn else ""
        # 列ずれ(見出しに無いセルが入る)を、馬名の位置で合わせる
        off = next((dd for dd in (0, 1, -1, 2, -2) if 0 <= I["name"] + dd < len(c) and real and real in c[I["name"] + dd]), None)
        if off is None:
            continue

        kin = I["kin"] if I["kin"] is not None else 10 ** 6
        extra = 1 if len(c) == len(head) + 1 else 0   # 本文行には重量の直後に見出しに無いセル(減量印)が1つ入る(kb.seiseki と同じ)

        def g(k):
            j = I[k]
            if j is None:
                return ""
            j += off if j >= I["name"] else 0
            j += extra if j > kin + off else 0
            return c[j] if 0 <= j < len(c) else ""
        ck = g("chaku")
        pas = [int(CIR.get(x, x)) for x in g("pas").split() if (x.isdigit() or x in CIR)]
        w = re.match(r"(\d{3})", g("w") or "")
        dwm = re.search(r"([+\-]?\d+)", g("dw") or "")
        res.append({"finish_pos": int(ck) if ck.isdigit() else None, "waku": int(g("waku")) if g("waku").isdigit() else None,
                    "umaban": int(g("ub")) if g("ub").isdigit() else None, "horse_id": m.group(1),
                    "horse_name": real, "sex_age": g("sex") or None, "kinryo": fnum(g("kin")),
                    "jockey": re.sub(r"[\s▲△☆◇★]", "", nfkc(g("jk"))) or None,
                    "trainer": re.sub(r"^[美栗地外]\s+", "", g("stable")) or None,
                    "time": tsec(g("time")), "margin": g("sa"), "corner_pos": pas, "agari": fnum(g("agari")),
                    "popularity": int(g("nin")) if g("nin").isdigit() else None,
                    "weight": int(w.group(1)) if w else None,
                    "weight_diff": int(dwm.group(1)) if (dwm and w) else None,
                    "win_odds": fnum(g("odds")), "full": True})
    fin = [x for x in res if x["finish_pos"]]
    if not fin:
        return None
    have = sorted((x for x in fin if x["agari"]), key=lambda x: x["agari"])
    for i, x in enumerate(have):
        x["agari_rank"] = 1 + sum(1 for y in have if y["agari"] < x["agari"])
    for x in res:
        x.setdefault("agari_rank", None)
    lap = re.search(r"(\d+\.\d(?:\s*-\s*\d+\.\d){3,})", flat(txt(t)))
    d = dict(base)
    d["result"] = sorted(fin, key=lambda x: x["finish_pos"])
    d["field_size"] = len(res) if len(res) >= len(fin) else d.get("field_size")
    if lap and not d.get("lap"):
        d["lap"] = [float(x) for x in re.findall(r"\d+\.\d", lap.group(1))]
    d["source"] = "keibabook seiseki"
    return d


def kb_corner_to_jra(s: str) -> str:
    """競馬ブックの通過順 '3.10-(5.12)4.6(2.8)9' → JRA の表記 '3,10-(5,12),4,6,(2,8),9'
    (.=詰まっている → ,  区切りなしの隣接 → ,  -・= はそのまま。括弧の中の . は ,)。"""
    s = nfkc(s).replace(" ", "").replace("*", "")
    out, first = [], True
    for m in re.finditer(r"([.\-=]*)(\([^)]*\)|\d+)", s):
        sep, tok = m.group(1), m.group(2)
        if not first:
            out.append("=" if "=" in sep else ("-" if "-" in sep else ","))
        first = False
        out.append("(" + ",".join(re.findall(r"\d+", tok)) + ")" if tok.startswith("(") else tok)
    return "".join(out)


def parse_kekka_extra(h: str) -> dict:
    """当日の成績ページの本文から 通過順(1〜4角)・ラップ・馬場(芝/ダ)を拾う(--kekka 用)。"""
    t = nfkc(txt(h))
    corners = {}
    for m in re.finditer(r"([1-4])\s*角\s*([\d.\-=()*]+)", t):
        corners.setdefault(m.group(1), kb_corner_to_jra(m.group(2)))
    lap = []
    m = re.search(r"ラップタイム((?:\s*\d+m)+)((?:\s*\d+\.\d)+)", t)
    if m:
        lap = [float(x) for x in re.findall(r"\d+\.\d", m.group(2))]
    baba = None
    if KEKKA_BABA_ASA[0]:   # --kekka-baba-asa: 前のとおり(この正規表現はページの「(芝A・左) 晴・良」に合わず、朝の馬場になっていた)
        mb = re.search(r"(?:芝|ダート?)\s*[:：]?\s*(良|稍重|稍|重|不良|不)", t)
    else:   # 見出しの「1400m (ダート・左) 晴・稍重」
        mb = re.search(r"\)\s*(?:晴|曇|小雨|雨|小雪|雪)\s*[・･]\s*(良|稍重|重|不良)", t)
    if mb:
        baba = mb.group(1)[0]
    return {"corners": corners, "lap": lap, "baba": baba}


def kekka_main(a, D: str, ymd: str, log, off: bool):
    """--kekka: 当日の終わった鞍の結果(/cyuou/seiseki/<当日の kb_id>)を取り、races.jsonl に足す。
    対象は出馬表(data/jra/shutuba_YYYYMMDD.jsonl。ネットに出ない)の鞍のうち、発走から --kekka-ato 分たった鞍
    (タグ「中山5」や R「5」を書けばそれだけ。対象の日付が今日より前なら時刻で選ばず全鞍)。取り込み済み(source=keibabook seiseki)の鞍は飛ばす。
    まだ確定していないページ(着順が読めない)はキャッシュを消して飛ばす(次の実行で取り直せる)。"""
    spath = JRA / f"shutuba_{ymd}.jsonl"
    sh = [json.loads(l) for l in spath.open(encoding="utf-8") if l.strip()]
    morning = {}
    mp = JRA / f"morning_{ymd}.json"
    if mp.exists():
        morning = json.loads(mp.read_text(encoding="utf-8")).get("places", {})
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    want = set(a.kekka)
    kako = D < now.strftime("%Y-%m-%d")   # 対象の日付が今日(JST)より前: 確定済みの全鞍を対象にする
    rows = load_races()
    got = []
    for d in sorted(sh, key=lambda d: (d.get("start") or "", d["race_id"])):
        rno = int(d["race_id"][-2:])
        tag = f"{d['place']}{rno}"
        if want and tag not in want and str(rno) not in want:
            continue
        if not want and not kako:   # 日付が過ぎていれば(kako)時刻で選ばず全鞍
            hm = re.match(r"(\d+):(\d+)", d.get("start") or "")
            if not hm or now < now.replace(hour=int(hm.group(1)), minute=int(hm.group(2)), second=0) + dt.timedelta(minutes=a.kekka_ato):
                continue
        if rows.get(d["race_id"], {}).get("source") == "keibabook seiseki":
            continue
        kid = d.get("kb_id")
        cache = RAW / f"seiseki_{kid}.html"
        h = fetch(f"/cyuou/seiseki/{kid}", cache, offline=off)
        if not h:
            log(f"  {tag}R 成績ページなし")
            continue
        base = {k: v for k, v in d.items() if k != "result"}
        base.update({"result": [], "lap": [], "corners": {}, "payouts": {}})
        nd = parse_seiseki(h, base)
        if not nd:
            log(f"  {tag}R まだ着順が読めない(確定前?) → キャッシュを消して飛ばす")
            if cache.exists():
                cache.unlink()
            continue
        ex = parse_kekka_extra(h)
        nd["corners"] = ex["corners"]
        if ex["corners"] and not any(x["corner_pos"] for x in nd["result"]):
            # 速報の段階では各馬の通過順の欄が空(コーナー通過順の文字列はある)。文字列の並びの順で埋める
            ck = sorted(ex["corners"], key=int)
            seq = {c: [int(u) for u in re.findall(r"\d+", ex["corners"][c])] for c in ck}
            for x in nd["result"]:
                x["corner_pos"] = [seq[c].index(x["umaban"]) + 1 for c in ck if x["umaban"] in seq[c]]
            nd["corner_pos_from_str"] = True
        if ex["lap"]:
            nd["lap"] = ex["lap"]
        mo = morning.get(d["place"], {})
        nd["baba"] = ex["baba"] or (mo.get("turf") if d["surface"] == "芝" else mo.get("dirt")) or nd.get("baba")
        rows[d["race_id"]] = nd
        got.append(tag)
        top = " ".join(f"{x['finish_pos']}着{x['umaban']}" for x in nd["result"][:3])
        log(f"  {tag}R {d['surface']}{d['distance']} {len(nd['result'])}頭 {top} 4角 {nd['corners'].get('4', '-')} ラップ{len(nd['lap'])} 馬場{nd['baba']}")
        save_races(rows)
    save_races(rows)
    log(f"当日の結果 {len(got)}鞍 取り込み: {' '.join(got)}")


# ────────────────────────── 読み書き ──────────────────────────
def load_races() -> dict:
    p = JRA / "races.jsonl"
    rows = {}
    if p.exists():
        for line in p.open(encoding="utf-8"):
            if line.strip():
                d = json.loads(line)
                if CHIHOU_NASHI[0] and d.get("chiiki"):   # --chihou-nashi: 地方・海外の行を外す(前の形に戻す)
                    continue
                rows[d["race_id"]] = d
    return rows


def save_races(rows: dict):
    p = JRA / "races.jsonl"
    tmp = p.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fo:
        for d in sorted(rows.values(), key=lambda d: (d["date"], d["race_id"])):
            if not d.get("result"):
                continue
            fo.write(json.dumps(d, ensure_ascii=False) + "\n")
    tmp.replace(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True)
    ap.add_argument("--shutuba-only", action="store_true")
    ap.add_argument("--build-only", action="store_true", help="ネットに出ない(raw の HTML だけで作る)")
    ap.add_argument("--recent", type=int, default=10)
    ap.add_argument("--days", type=int, default=730)
    ap.add_argument("--chihou-nashi", action="store_true",
                    help="地方・海外の走を races.jsonl に入れない(2026-12-12 朝までの形。既に入っている地方・海外の行も外す)")
    ap.add_argument("--kura", nargs="*", default=None,
                    help="例: 阪神11 中山11。その鞍の出走馬だけ過去走(馬ページ)を取る。出馬表も指定の鞍だけネットに取りに行き、"
                         "ほかの鞍は手元に取ってある出馬表で済ませる。付けなければ前のとおり全頭")
    ap.add_argument("--kura-shutuba-zen", action="store_true",
                    help="--kura でも出馬表は全鞍をネットに取りに行く(2026-12-18 より前の形)")
    ap.add_argument("--seiseki", nargs="*", default=None, help="例: 中京11 阪神11。その鞍の出走馬の過去走のレース成績を全頭で補う")
    ap.add_argument("--seiseki-recent", type=int, default=5, help="--seiseki で補う走(各馬の近N走)")
    ap.add_argument("--kekka", nargs="*", default=None,
                    help="当日の終わった鞍の結果を成績ページから races.jsonl に足す(出馬表・馬ページは取らない)。"
                         "例: --kekka(発走から --kekka-ato 分たった全鞍) / --kekka 中山5 阪神5。付けなければ前のとおり")
    ap.add_argument("--kekka-ato", type=int, default=15, help="--kekka: 発走から何分たった鞍を取るか")
    ap.add_argument("--kekka-baba-asa", action="store_true",
                    help="--kekka: 馬場を前のとおり(成績ページの馬場が読めず朝の設定の馬場)にする。既定は成績ページの「晴・良」")
    a = ap.parse_args()
    KEKKA_BABA_ASA[0] = a.kekka_baba_asa
    CHIHOU_NASHI[0] = a.chihou_nashi
    if not CONF.exists() and not a.build_only:
        sys.exit("scripts/ana/kb.conf がない")
    D, ymd = a.date, a.date.replace("-", "")
    day = dt.date.fromisoformat(D)
    JRA.mkdir(parents=True, exist_ok=True)
    KB.mkdir(parents=True, exist_ok=True)
    import fcntl
    lockf = open(KB / ".harvest.lock", "w")
    try:   # 2本同時に回すと間隔が守れないので、同時実行は止める
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("別の kb_jra_harvest.py が動いている(data/kb/.harvest.lock)。終わってから回す")
    t0 = time.time()
    log = lambda s: print(f"[{time.strftime('%H:%M:%S')} 経過{(time.time() - t0) / 60:.1f}分 req{NREQ[0]}] {s}", flush=True)  # noqa: E731
    off = a.build_only
    if a.kekka is not None:
        try:
            kekka_main(a, D, ymd, log, off)
            log("KB_HARVEST_DONE")
        except Stop as e:
            log(f"止めました: {e}  (やり直していない。同じコマンドで続きから)")
            sys.exit(2)
        return
    try:
        races, c2p = nittei(ymd, offline=off)
        log(f"{D}: 場コード " + " ".join(f"{k}={v}" for k, v in sorted(c2p.items())) + f" / {len(races)}鞍")
        sh = []
        kura0 = set(a.kura or [])
        for kb_id, place in races:
            off = a.build_only   # --kura: 指定の外の鞍は手元の出馬表だけ(確定前出馬はいちばん新しいもの)
            if kura0 and not a.kura_shutuba_zen and f"{place}{int(kb_id[-2:])}" not in kura0:
                off = True
            h = fetch(f"/cyuou/syutuba/{kb_id}", RAW / f"syutuba_{kb_id}.html", offline=off, redirect_ok=True)
            mae = False
            if not h:   # 確定出馬がまだ → 枠順確定前出馬(馬番なし)で出走馬だけ拾う。キャッシュは取得日つき
                tp = RAW / f"thursday_{kb_id}_{time.strftime('%Y%m%d')}.html"
                if off and not tp.exists():   # ネットに出ないときは、前に取った確定前出馬のいちばん新しいもの
                    old = sorted(RAW.glob(f"thursday_{kb_id}_*.html"))
                    tp = old[-1] if old else tp
                h = fetch(f"/cyuou/thursday/{kb_id}", tp, offline=off)
                mae = True
            if not h:
                log(f"  {place}{int(kb_id[-2:])}R 出馬表なし")
                continue
            row = parse_syutuba(h, kb_id, place, D, maeday=mae)
            sh.append(row)
        off = a.build_only
        sh.sort(key=lambda d: (d["place"], d["race_id"]))
        bad = [f"{d['place']}{int(d['race_id'][-2:])}R" for d in sh if not d["result"] or any(x["umaban"] is None for x in d["result"])]
        spath = JRA / f"shutuba_{ymd}.jsonl"
        if bad:   # 馬番が入っていない鞍がある → 下流の出馬表は書かない(推測で振らない)。出走馬だけ別名で残す
            spath = JRA / f"shutuba_{ymd}_kakuteimae.jsonl"
        with spath.open("w", encoding="utf-8") as fo:
            for d in sh:
                fo.write(json.dumps(d, ensure_ascii=False) + "\n")
        log(f"出馬表 {len(sh)}鞍 {sum(len(d['result']) for d in sh)}頭 → {spath.relative_to(ROOT)}"
            + (f"  馬番なし: {' '.join(bad)}" if bad else ""))
        for d in sh:
            log(f"  {d['place']}{int(d['race_id'][-2:]):>2}R {d['surface']}{d['distance']} {d['field_size']}頭 "
                f"{d['race_class'] or '-'} {d['grade'] or ''} {d['name']} ({d['course']})")
        # jra_nerai.py のキャッシュ(コース表記・グレード)。既にあるキーは変えない
        for fn, key in ((f"course_{ymd}.json", "course"), (f"grade_{ymd}.json", "grade")):
            p = JRA / fn
            c = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            for d in sh:
                c.setdefault(d["race_id"], (d.get(key) or "") if key == "grade" else d.get("course") or "")
            p.write_text(json.dumps(c, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        if a.shutuba_only:
            log("出馬表だけ(--shutuba-only)")
            return
        horses = {}
        kura = set(a.kura or [])
        for d in sh:
            if kura and f"{d['place']}{int(d['race_id'][-2:])}" not in kura:   # --kura: 指定の鞍の出走馬だけ馬ページを取る
                continue
            for x in d["result"]:
                horses.setdefault(x["horse_id"], x["horse_name"])
        if kura:
            log(f"--kura {' '.join(sorted(kura))}: 馬ページを取るのは {len(horses)}頭")
        rows = load_races()
        got, miss, nruns = 0, [], 0
        picked = {}
        for i, (hid, nm) in enumerate(sorted(horses.items()), 1):
            h = fetch(f"/db/uma/{hid}/kanzen", RAW / f"umafull_{hid}.html", offline=off)
            if not h:
                miss.append(nm)
                continue
            runs = parse_kanzen(h, hid)
            sel = pick_runs(runs, day, a.recent, a.days)
            picked[hid] = sel
            got += 1
            nruns += len(sel)
            for r in sel:
                merge_run(rows, r, nm)
            if i % 25 == 0 or i == len(horses):
                log(f"馬ページ {i}/{len(horses)}")
                save_races(rows)
        save_races(rows)
        log(f"{D}: 馬 {got}/{len(horses)}頭 取れた(取れない {len(miss)}: {' '.join(miss)}) 過去走 {nruns}走 → races.jsonl {len(rows)}鞍")
        if a.seiseki is not None:
            # 対象: 指定の鞍(「中京11」、R だけの「10」も可。空なら全鞍)の出走馬の近N走。
            # 今日と同じ芝ダ・距離±400m の走(下流の上がり順位＝終い が使う走)を先に取る
            want = set(a.seiseki)
            cand = []
            for d in sh:
                rno = int(d["race_id"][-2:])
                tag = f"{d['place']}{rno}"
                if want and tag not in want and str(rno) not in want:
                    continue
                for x in d["result"]:
                    for k, r in enumerate((picked.get(x["horse_id"]) or [])[:a.seiseki_recent]):
                        if not r.get("kb_id") or not r.get("place"):   # 成績ページで補うのは中央の走だけ
                            continue
                        same = r.get("surface") == d["surface"] and abs((r.get("distance") or 0) - d["distance"]) <= 400
                        cand.append(((0 if same else 1, k), rid_of(r), r["kb_id"]))
            cand.sort(key=lambda z: z[0])
            todo = list(dict.fromkeys((rid, kid) for _, rid, kid in cand))
            n0 = len(dict.fromkeys((rid, kid) for pr, rid, kid in cand if pr[0] == 0))
            log(f"レース成績で補う: {len(todo)}鞍(うち同じ芝ダ・距離±400m {n0}鞍を先に)")
            for j, (rid, kid) in enumerate(todo, 1):
                if rows.get(rid, {}).get("source") == "keibabook seiseki":
                    continue
                h = fetch(f"/cyuou/seiseki/{kid}", RAW / f"seiseki_{kid}.html", offline=off)
                if not h:
                    continue
                nd = parse_seiseki(h, rows[rid])
                if nd and len(nd["result"]) >= len([x for x in rows[rid]["result"] if x.get("full")]):
                    rows[rid] = nd
                else:
                    log(f"  {rid} ({kid}) 成績が読めない/頭数が足りない")
                if j % 20 == 0 or j == len(todo):
                    log(f"  レース成績 {j}/{len(todo)}")
                    save_races(rows)
            save_races(rows)
        log("KB_HARVEST_DONE")
    except Stop as e:
        log(f"止めました: {e}  (やり直していない。同じコマンドで続きから)")
        sys.exit(2)


if __name__ == "__main__":
    main()
