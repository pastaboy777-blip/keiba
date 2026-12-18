"""1日ぶんずつ、ゆっくり集める ── 結果 → 馬名 → netkeibaのID → 5代 → 10代。

  python3 harvest.py check <base16>              # 1ページだけ試す（必ず最初にこれ）
  python3 harvest.py res   <base16> <ラベル>     # その日の結果（楽天）
  python3 harvest.py ids   <ラベル>              # 馬名→netkeibaのID
  python3 harvest.py ped5  <ラベル>              # 5代血統表
  python3 harvest.py deep  <ラベル> [--gen 10]   # 10代まで展開
  python3 harvest.py stat  <ラベル>              # どこまで進んだか

  --kado-kyu   コーナーの札「向正面」を捨てる**旧の形**に戻す（2026-12-18 より前）。
               環境変数 `KADO_KYU=1` でも同じ。くわしくは corners() の説明。

base16 は楽天の RACEID の頭16桁。その日の一覧から拾う。

  https://keiba.rakuten.co.jp/race_card/list/RACEID/<日付8桁>0000000000

  例  2026100420151001  = 2026/10/04 大井（場20・第10回・第1日）
      2026102620151101  = 2026/10/26 大井（第11回・第1日）
      2026102318130705  = 2026/10/23 浦和（場18・第7回・第5日）

── ★ 2026-10-24 に学んだこと（必ず読むこと）

短時間に叩きすぎて **楽天に絞られた**。

  楽天     … ページが約3,000文字のスタブ（「JavaScriptが無効の為…」）だけになり、
             1時間前に取れていたページまで同じ状態になった

同時に「netkeibaの馬名検索が0バイトを返す」とも書いたが、**これは誤診だった**
（2026-10-24 に判明）。完全一致が1頭だけのとき netkeiba は一覧を出さず
`/horse/<ID>/` へ **302で飛ばす**。`-L` なしで本文だけ見ると0バイトになる。
名前次第で通ったり落ちたりしていたのはそのため。`nk_search()` で直した。
**「0バイト＝絞られている」と決めつける前に HTTPコードを見ること。**

その日のうちに、楽天（浦和5日分の結果・ラップ・出馬表・日程走査）、競馬ブック
（調教・血統60鞍）、netkeiba（菊花賞253ページ＋浦和の途中まで）を重ねたのが原因。
**リトライを続けると悪化するだけ**なので、気づいたら止めて時間を空ける。

だからこのファイルの既定値はこうしてある。

  SLEEP = 4.0 秒    1本ずつ。同時に2本走らせない
  1日ぶんずつ        まとめて回さない
  必ず resumable     途中で止めても積み上がる
  check を先に       いきなり長いのを回さない

ページが短すぎたら（STUB_LEN 未満）**その場で止める**。粘らない。
"""
import re, os, sys, json, time, subprocess, html, urllib.parse, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "harvest")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")
SLEEP = 4.0
STUB_LEN = 20000          # 楽天の正常なページはこれより長い
NK = "https://db.netkeiba.com"
PERF = "https://keiba.rakuten.co.jp/race_performance/list/RACEID/"
GEN = {16: 1, 8: 2, 4: 3, 2: 4, 1: 5}


class Blocked(Exception):
    pass


MARK = "\n@@EFFECTIVE@@"


def _curl(url, enc="utf-8", follow=False):
    """follow=True のとき、本文のあとに最終URLを付けて返す（リダイレクト先を見るため）"""
    cmd = ["curl", "-sS", "--max-time", "45", "-A", UA]
    if follow:
        cmd += ["-L", "-w", MARK + "%{url_effective}"]
    r = subprocess.run(cmd + [url], capture_output=True, timeout=70)
    return r.stdout.decode(enc, "replace")


def rk(url):
    """楽天のページ。**0字と「短いページ」は別の症状**なので分けて扱う。

      0字              … 通信が落ちただけ（curl が何も持って帰らない）。リトライする
      3,000字前後       … 「JavaScriptが無効の為…」のスタブ。絞られている。止める

    同じ扱いにしていたため、1回のタイムアウトで1日ぶんの取得が止まっていた
    （2026-10-24、大井10/6の3Rで0字が返って10鞍落とした）。
    """
    for wait in (5, 15, None):
        h = _curl(url)
        if len(h) >= STUB_LEN:
            return h
        if len(h) > 0:                      # スタブが返っている → 粘らない
            break
        if wait is None:
            break
        time.sleep(wait)
    raise Blocked("楽天が %d字 を返しました。%s" % (
        len(h), "通信が3回続けて落ちました" if not h else
                "スタブです（絞られています）。時間を空けてください"))


def nk(url):
    h = _curl(url, "euc-jp")
    if len(h) < 3000:
        raise Blocked("netkeibaが %d字 しか返しません。絞られています。"
                      "時間を空けてください" % len(h))
    return h


HIT = re.compile(r'/horse/(\w{8,12})/?"[^>]*>\s*([^<]{1,24}?)\s*</a>')


def nk_search(name, maxpage=10):
    """馬名から netkeiba の馬IDを引く。

    ★ 完全一致が1頭だけのとき、netkeiba は一覧を出さずに
      /horse/<ID>/ へ **302で飛ばす**。-L を付けずに本文だけ見ると0バイトになり、
      「絞られている」と誤判定する（2026-10-24 に実際にそう読み違えた）。
      だからここはリダイレクト先のURLから拾う。

    ★ 検索は**部分一致**で、1ページ20頭ずつ。「ウズ」「ジュリ」のような短い馬名は
      「メイショウウズマサ」などに埋もれて1ページ目に出てこない（180件ヒットした）。
      完全一致が見つかるまでページを送る。
    """
    w = urllib.parse.quote(name, encoding="euc-jp")
    for page in range(1, maxpage + 1):
        u = NK + "/?pid=horse_list&word=" + w + ("&page=%d" % page if page > 1 else "")
        out = _curl(u, "euc-jp", follow=True)
        body, _, eff = out.rpartition(MARK)
        if not body:
            body, eff = out, ""
        m = re.search(r"/horse/(\w{8,12})", eff)
        if m:                               # 1頭に確定 → 飛ばされた先がその馬
            return m.group(1)
        if len(body) < 3000:
            raise Blocked("netkeibaが %d字 しか返しません（リダイレクトでもない）。"
                          "絞られています。時間を空けてください" % len(body))
        hits = HIT.findall(body)
        for i, nm in hits:
            if nm.strip() == name:
                return i
        if len(hits) < 20:                  # 最終ページまで見た
            return None
        time.sleep(SLEEP)
    return None


def path(label, kind):
    os.makedirs(DATA, exist_ok=True)
    return os.path.join(DATA, "%s_%s.json" % (label, kind))


def load(label, kind):
    p = path(label, kind)
    return json.load(open(p)) if os.path.exists(p) else {}


def save(label, kind, obj):
    json.dump(obj, open(path(label, kind), "w"), ensure_ascii=False)


def flat(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))


def secs(s):
    """走破タイム「1:14.8」「48.2」を秒に"""
    m, _, r = s.rpartition(":")
    try:
        return round(int(m) * 60 + float(r), 1) if m else float(r)
    except ValueError:
        return None


ROW = re.compile(r"(?=(?<!\d)\d{1,2}\s+\d\s+\d{1,2}\s+[ァ-ヶー]{2,}\s+[牡牝セ騸扇]\d)")
ZEN = str.maketrans("１２３４", "1234")          # 角の札「１周３角」の数字
MUKOU = "向正面"                                 # 角の付かない札（川崎900m）
# ★ --kado-kyu / KADO_KYU=1 で「向正面」を捨てる旧の形に戻す（2026-12-18 より前）
KADO_KYU = os.environ.get("KADO_KYU") == "1"


def corners(t):
    """「１角 (3,6),(2,9),11,8…」を {角: [[同着グループ], …]} に。rakuten.py と同じ形。

    ★ 記号つきの生の文字列も返す（2026-11-01 に直した）。

      通過順の記号は**間隔**を表している。順位だけ見ていると全部捨ててしまう。

        ( )  ほぼ横並び（同じ位置）
        ,    1馬身以内
        -    1〜2馬身あいた
        =    大きくあいた

      例 … ４角 `(3,5),7=4-1,6,2=8`
           3と5は横並び、7は1馬身以内、そこから4まで**大きく開き**、
           4と1は1〜2馬身、1と6と2は1馬身以内、2と8は大きく開く。

      括弧（併走）は前から保存できていた（手元1,300鞍のうち1,268鞍に入っている）。
      落としていたのは **群と群のあいだの , - = だけ**。これを corner_raw に残す。

    ★ 札は繰り返す。頭に「１周」が付く鞍もある（2026-11-14 に直した）。

      向正面スタートの鞍は角が**6段**並ぶ。

        川崎 2000m・2100m … ３角 ４角 １角 ２角 ３角 ４角
        大井 2400m        … １周３角 １周４角 １角 ２角 ２周３角 ２周４角

      札ごとに `re.search`（最初の一致）で拾っていたので、

        川崎2000m … 「４角」に**1周目の4角**が入り、**最終4角が落ちていた**
        大井2400m … 札が `１周３角` 形式で終端が合わず **2角・3角が丸ごと欠落**し、
                     「４角」も1周目のものになっていた（＝ soto.json がずれる）

      だから **頁に出てきた順のリスト（order）も返す**。kekka.py と同じ形で、
      `order[0]` が最初に通った角、`order[-1]` が**最終4角**。
      dict（out / raw）は札で引く従来の形のままだが、**同じ札は後に出たほうで上書き**
      するので、6段の鞍でも `out[4]` は最終4角になる
      （soto.py / jk_soto.py が見ているのはここ）。
      4段以下の鞍は札が1回ずつしか出ないので、out / raw は**前とまったく同じ**。

    ★★ 札には「角」が付かないものがある ──「向正面」（2026-12-18 に直した。ルール169）。

      川崎900mは**2角から発走する**ので、頁には角が**3段**並ぶ。

        向正面 (3,8),7,(9,10),6-(2,5),1
        ３角   (3,8),(9,10)-7,(6,5)-2-1
        ４角   3,8,10,7,9-6,5-2-1

      札に「角」を要求する正規表現だったので、**「向正面」の段を丸ごと捨てていた**。
      出馬表側（`syutuba.py` の `tsuka`）は川崎900mで**3点**持っているので、
      図の `c1` は向正面・結果側の `c1` は3角 ── **別の地点どうしを突き合わせていた**。

      実データで数えた（2026-12-18・116鞍を取り直して札を調べた）──
      **「向正面」が出るのは川崎900mだけ**（7/7鞍。今日の1Rを入れて8/8）。
      他の向正面スタート（大井1000/1200/1400m・浦和800m・船橋1000/1200m・
      川崎2000/2100m・船橋2200/2400m）は**1鞍も出さない**。

      向正面は3角の**前**に来るので `out` / `raw` のキーは **0**。
      数字の札のキー（1〜4）は**1つも動かない**ので、`out[4]` を見ている
      soto.py / jk_soto.py には影響しない。

      ★ `c1` / `c4` の選び方（下の `do_res`）は**触っていない**。川崎900mの
        `rows[*].c1` は、1角の札が無い鞍として**前と同じく None のまま**。
        向正面を c1 に採るかどうかは既存データを書き換える話なので
        ユーザーが決める（CLAUDE.md ルール31★）。

      旧（向正面を捨てる）に戻す口 … `--kado-kyu` または環境変数 `KADO_KYU=1`。
    """
    out, raw, order = {}, {}, []
    i = t.find("コーナー通過順位")
    if i < 0:
        return out, raw, order
    seg = t[i:]
    j = seg.find("■")
    if j >= 0:
        seg = seg[:j]
    pat = (r"(\S*?[１２３４1234]角)\s+([0-9(),=\-]+)" if KADO_KYU else
           r"(\S*?[１２３４1234]角|向正面)\s+([0-9(),=\-]+)")
    for lab, s in re.findall(pat, seg):
        seq = []
        for g in re.findall(r"\(([\d,]+)\)|(\d+)", s):
            seq.append([int(x) for x in g[0].split(",")] if g[0] else [int(g[1])])
        if not seq:
            continue
        # 「１周３角」→ 3 ／「向正面」→ 0（3角の前）
        k = 0 if lab == MUKOU else int(lab[-2].translate(ZEN))
        order.append({"kaku": lab, "raw": s, "seq": seq})
        out[k] = seq
        raw[k] = s
    return out, raw, order


def pos_of(seq, ub):
    """括弧つきの並びから、その馬番の順位（括弧内は同位）"""
    p = 1
    for g in seq:
        if ub in g:
            return p
        p += len(g)
    return None


def do_res(base, label):
    store = load(label, "res")
    for R in range(1, 17):
        key = str(R)
        # ★ corner_raw（記号つき）まで入っていれば飛ばす。
        #   古いファイルは corner しか無いので、その鞍だけ取り直しになる
        if key in store and store[key].get("corner_raw"):
            continue
        t = flat(rk(PERF + base + "%02d" % R))
        i = t.find("全着順")
        if i < 0 or "取止" in t[:i + 3000]:
            print("%2dR なし" % R, flush=True)
            if R > 12:
                break
            time.sleep(SLEEP); continue
        md = re.search(r"(ダ|芝)([\d,]+)m", t)
        mb = re.search(r"天候：\s*(\S+)\s+(?:ダ|芝)：\s*(\S+)", t)
        ml = re.search(r"ハロンタイム\s+([\d.\- ]+?)\s+上がり", t)
        cn, cnraw, cnord = corners(t)
        # ★ 札が繰り返す鞍（向正面スタートの6段）だけ、**頁に出てきた順**で c1/c4 を取る。
        #   c1 ＝ 最初に通った角（川崎2000mなら1周目の3角）、c4 ＝ 最終4角。
        #   4段以下の鞍は札で引く従来のまま ── 既にある harvest のデータと1件も変えない
        #   （1角の札が無い鞍＝大井1200/1400m・川崎900m の c1 は、前と同じく None）。
        rep = len(cnord) > len(cn)
        sq1 = cnord[0]["seq"] if rep else cn.get(1)
        sq4 = cnord[-1]["seq"] if rep else cn.get(4)
        rows = []
        for p in ROW.split(t[i:i + 5000])[1:]:
            m = re.match(r"(\d{1,2})\s+(\d)\s+(\d{1,2})\s+([ァ-ヶー]{2,})\s", p)
            if not m:
                continue
            nums = re.findall(r"(?<![\d.:])(\d{1,2})(?![\d.:])", p)
            mw = re.search(r"\s(\d{3})\s+([-+±]\d+)\s", p)
            mdw = re.search(r"\s\d{3}\s+([-+±]\d+)\s", p)
            # 騎手は「▲西優哉 (大井)」。そのうしろは タイム → 着差 → 上がり → 調教師 → 人気
            mj = re.search(r"([^\s(]{2,10})\s*\((?:大井|川崎|船橋|浦和|門別|高知|佐賀|"
                           r"金沢|笠松|園田|姫路|名古屋|盛岡|水沢|帯広|美浦|栗東)\)", p)
            # ★ 上がりを「行頭から最初の [34]x.x」で取ってはいけない（2026-11-01 に直した）。
            #   800m の走破タイムは 48.2 のような形で、[34]\d\.\d に当たってしまう。
            #   浦和800mの8鞍で、上がり3Fの欄に**走破タイムが入っていた**。
            #   騎手の（場）より後ろだけを見て、タイム・着差・上がりを順に取る。
            tail = p[mj.end():] if mj else ""
            mtm = re.match(r"\s*(\d:\d\d\.\d|\d{1,2}\.\d)\s", tail)
            rest = tail[mtm.end():] if mtm else tail
            mag = re.search(r"([34]\d\.\d)\s", rest)
            mt = re.search(r"[34]\d\.\d\s+([ァ-ヶー一-龥]{2,6})\s+\d{1,2}(?!\d)", rest)
            # 着差 … タイムと上がりのあいだ。「クビ」「アタマ」「１」「３／４」「大差」など
            sa = rest[:mag.start()].strip() if mag else ""
            ub = int(m.group(3))
            rows.append({"chaku": int(m.group(1)), "waku": int(m.group(2)), "ub": ub,
                         "name": m.group(4), "nk": int(nums[-1]) if nums else None,
                         "w": int(mw.group(1)) if mw else None,
                         "dw": mdw.group(1).replace("±", "+") if mdw else None,
                         "agari": float(mag.group(1)) if mag else None,
                         "t": secs(mtm.group(1)) if mtm else None,
                         "sa": sa or None,
                         # 1角と4角の通過順。gain = 1角 − 4角（プラスが押し上げた）
                         "c1": pos_of(sq1, ub) if sq1 else None,
                         "c4": pos_of(sq4, ub) if sq4 else None,
                         "jk": re.sub(r"^[▲△☆★◇◎]", "", mj.group(1)) if mj else None,
                         "tr": mt.group(1) if mt else None})
        store[key] = {"R": R, "dist": int(md.group(2).replace(",", "")) if md else None,
                      "tenko": mb.group(1) if mb else None,
                      "baba": mb.group(2) if mb else None,
                      "lap": [float(v) for v in ml.group(1).split("-")] if ml else [],
                      "corner": {str(k): v for k, v in cn.items()},
                      # ★ 記号つきの生の通過順。間隔（, - =）はここにしか残らない
                      "corner_raw": {str(k): v for k, v in cnraw.items()},
                      "rows": rows}
        w = [x for x in rows if x["chaku"] == 1]
        print("%2dR %4dm %-3s %2d頭  1着 %-12s %s人気  角%s ラップ%d" % (
            R, store[key]["dist"] or 0, store[key]["baba"] or "?", len(rows),
            w[0]["name"] if w else "?", w[0]["nk"] if w else "?",
            "".join(str(k) for k in sorted(cn)) or "なし", len(store[key]["lap"])), flush=True)
        save(label, "res", store)
        time.sleep(SLEEP)
    names = sorted({x["name"] for v in store.values() for x in v["rows"]})
    save(label, "names", names)
    print("\n%d鞍 / 実数 %d頭" % (len(store), len(names)))


def do_ids(label):
    names = load(label, "names") or []
    store = load(label, "ids")
    todo = [n for n in names if n not in store]
    print("未取得 %d頭" % len(todo), flush=True)
    for k, n in enumerate(todo, 1):
        store[n] = nk_search(n)
        if k % 10 == 0 or k == len(todo):
            save(label, "ids", store)
            print("  %4d/%d  取れた %d" % (k, len(todo),
                  sum(1 for v in store.values() if v)), flush=True)
        time.sleep(SLEEP)
    save(label, "ids", store)


def five(hid):
    h = nk("%s/horse/ped/%s/" % (NK, hid))
    i = h.find("blood_table")
    if i < 0:
        return None
    seg = h[i:h.find("</table>", i)]
    out = {}
    for m in re.finditer(r"<td([^>]*)>(.*?)</td>", seg, re.S):
        mr = re.search(r'rowspan="(\d+)"', m.group(1))
        rs = int(mr.group(1)) if mr else 1
        nm = re.search(r'/horse/\w+/?"[^>]*>(.*?)</a>', m.group(2), re.S)
        if not nm:
            continue
        name = re.sub(r"<[^>]+>", "", nm.group(1))
        name = html.unescape(name).replace(" ", " ").strip()
        name = re.sub(r"\s*\(.+?\)\s*$", "", name)
        if name:
            out.setdefault(GEN.get(rs, 5), []).append(name)
    return out


def do_ped5(label):
    ids = load(label, "ids")
    store = load(label, "ped5")
    todo = [(n, i) for n, i in ids.items() if i and n not in store]
    print("未取得 %d頭" % len(todo), flush=True)
    for k, (n, i) in enumerate(todo, 1):
        g = five(i)
        store[n] = {str(a): b for a, b in g.items()} if g else None
        if k % 10 == 0 or k == len(todo):
            save(label, "ped5", store)
            print("  %4d/%d" % (k, len(todo)), flush=True)
        time.sleep(SLEEP)
    save(label, "ped5", store)


def do_deep(label, maxgen=10):
    spec = importlib.util.spec_from_file_location("pd", os.path.join(HERE, "pedeep.py"))
    pd = importlib.util.module_from_spec(spec); spec.loader.exec_module(pd)
    ids = load(label, "ids")
    store = load(label, "deep")
    todo = [(n, i) for n, i in ids.items() if i and n not in store]
    print("未取得 %d頭（祖先のキャッシュ %d頭）" % (len(todo), len(pd._cache)), flush=True)
    for k, (n, i) in enumerate(todo, 1):
        f = pd.expand(i, maxgen, log=False)
        store[n] = {a: sorted(b) for a, b in f.items() if len(b) >= 2}
        save(label, "deep", store)
        print("  %4d/%d %-16s クロス%3d件 キャッシュ%4d頭"
              % (k, len(todo), n[:16], len(store[n]), len(pd._cache)), flush=True)


def main():
    global KADO_KYU
    a = sys.argv[1:]
    if "--kado-kyu" in a:
        KADO_KYU = True
        a = [x for x in a if x != "--kado-kyu"]
    if not a:
        print(__doc__); return
    cmd = a[0]
    try:
        if cmd == "check":
            t = flat(rk(PERF + a[1] + "01"))
            print("楽天 OK  %d字  全着順=%s" % (len(t), "全着順" in t))
            h = nk(NK + "/horse/ped/2017100720/")
            print("netkeiba OK  %d字  血統表=%s" % (len(h), "blood_table" in h))
            print("\n両方通りました。res から始めてください。")
        elif cmd == "res":
            do_res(a[1], a[2])
        elif cmd == "ids":
            do_ids(a[1])
        elif cmd == "ped5":
            do_ped5(a[1])
        elif cmd == "deep":
            g = int(a[a.index("--gen") + 1]) if "--gen" in a else 10
            do_deep(a[1], g)
        elif cmd == "stat":
            for k in ("res", "names", "ids", "ped5", "deep"):
                v = load(a[1], k)
                print("  %-6s %d" % (k, len(v)))
        else:
            print(__doc__)
    except Blocked as e:
        print("\n★ 止めました:", e)
        print("  粘らないこと。数時間空けてから check でやり直す。")
        sys.exit(1)


if __name__ == "__main__":
    main()
