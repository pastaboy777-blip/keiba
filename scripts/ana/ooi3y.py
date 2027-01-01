"""大井だけ・過去3年ぶんの結果（展開隊列図の元データ）を集める。

  python3 ooi3y.py --scan 20231127 20261126   # 日付ごとに楽天の一覧を見て大井の base16 を拾う
  python3 ooi3y.py --harvest [--max N]        # 拾った日の結果を古い順に取る（1日ずつ）
  python3 ooi3y.py --stat                     # どこまで進んだか
  python3 ooi3y.py --update                   # 最後に見た日の翌日〜今日を見て、取って、集計し直す

★ 2026-11-26、ユーザーの指示 ──「過去3年分　大井競馬の展開隊列図　データ取って！」「大井競馬だけ！」

★ 置き場所は **harvest_ooi3y/**（harvest/ とは別）。
  - harvest/ のラベルは「場+MMDD」で、3年ぶん入れると年が違う同じ日付がぶつかる。
    ここでは **ooiYYYYMMDD** にする。
  - harvest/ に足すと toki.json / soto.json / jk_soto.json の --build の母数が変わり、
    いまの図の出力が変わる（ルール38）。**混ぜるかどうかはユーザーが決める。**
  - 取り方・中身の形は harvest.py の do_res と**まったく同じ**（DATA だけ差し替えて呼ぶ）。

★ 2026-12-04 に船橋も取れるようにした（`--ven 船橋`）。**--ven を付けなければ大井で、前とまったく同じ。**
  python3 ooi3y.py --ven 船橋 --scan 20231201 20261204   # harvest_funa3y/・ラベル funaYYYYMMDD・場コード19
  python3 ooi3y.py --ven 船橋 --seed     # 南関の cal.json（2026年）と harvest/fun*_res.json を写して取り直しを省く
  python3 ooi3y.py --ven 船橋 --harvest
  場コード 19＝船橋 は楽天の頁で確かめた（2026/11/05 の一覧の 2026110519140804 → 成績頁「第8回 船橋競馬 第4日」）。

★ 楽天に絞られたら harvest.py が Blocked で止まる。粘らない。数時間空けて続きから。
"""
import os, sys, re, json, time, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harvest as H

# 場 → （楽天の場コード, ラベルの頭, 置き場所）。既定は大井。
# ★ 2026-12-12 に川崎も足した（`--ven 川崎`・harvest_kawa3y/・ラベル kawaYYYYMMDD・場コード21）。
#   場コード 21＝川崎 は 12/14 の base16 2026121421351001 が成績頁「第10回 川崎競馬 第1日」であることで確かめた。
#   （--help に出る文は変えていない。--ven を付けなければ前とまったく同じ）
VENUES = {"大井": ("20", "ooi", "harvest_ooi3y"), "船橋": ("19", "funa", "harvest_funa3y"),
          "川崎": ("21", "kawa", "harvest_kawa3y"),
          # 2027-01-01 に浦和も足した。場コード18は 2027/1/6 の base16 2027010618131001 と harvest/ の浦和の日で確かめた。
          "浦和": ("18", "ura", "harvest_ura3y")}
VEN = sys.argv[sys.argv.index("--ven") + 1] if "--ven" in sys.argv else "大井"
JYO, PFX, DIR = VENUES[VEN]
OUT = os.path.join(HERE, DIR)
CAL = os.path.join(OUT, "cal.json")
SLEEP = 3.0
MIN_R = 8

os.makedirs(OUT, exist_ok=True)
H.DATA = OUT          # do_res の保存先だけ差し替える


def load_cal():
    return json.load(open(CAL)) if os.path.exists(CAL) else {}


def scan(d0, d1):
    C = load_cal()
    a = dt.date(int(d0[:4]), int(d0[4:6]), int(d0[6:]))
    b = dt.date(int(d1[:4]), int(d1[4:6]), int(d1[6:]))
    while a <= b:
        key = a.strftime("%Y%m%d")
        if key not in C:
            t = H.rk("https://keiba.rakuten.co.jp/race_card/list/RACEID/%s0000000000" % key)
            ids = {r[:16] for r in re.findall(r"(%s%s\d{8})" % (key, JYO), t)}
            C[key] = sorted(ids)[0] if ids else ""
            if C[key]:
                print(key, C[key], flush=True)
            json.dump(C, open(CAL, "w"), indent=0, sort_keys=True)
            time.sleep(SLEEP)
        a += dt.timedelta(days=1)
    print("走査ずみ %d日 ／ %sの開催日 %d" % (len(C), VEN, sum(1 for v in C.values() if v)))


def n_res(label):
    p = os.path.join(OUT, "%s_res.json" % label)
    try:
        return len(json.load(open(p)))
    except Exception:
        return 0


def todo():
    C = load_cal()
    return [(d, b) for d, b in sorted(C.items()) if b and n_res(PFX + d) < MIN_R]


def harvest(mx=None):
    T = todo()[:mx] if mx else todo()
    print("%s … %d日ぶん" % (VEN, len(T)), flush=True)
    for i, (d, b) in enumerate(T, 1):
        print("\n[%d/%d] %s %s" % (i, len(T), d, b), flush=True)
        try:
            H.do_res(b, PFX + d)
        except H.Blocked as e:
            print("\n★ 止めました（絞られている可能性）:", e, flush=True)
            sys.exit(1)
    print("\n残り %d日" % len(todo()), flush=True)


def stat():
    C = load_cal()
    days = [d for d, b in C.items() if b]
    got = [d for d in days if n_res(PFX + d) >= MIN_R]
    print("走査 %d日（%s … %s）／ %sの開催日 %d ／ 取得ずみ %d日・%d鞍" % (
        len(C), min(C) if C else "-", max(C) if C else "-", VEN, len(days), len(got),
        sum(n_res(PFX + d) for d in days)))


def update():
    """★ 2026-11-28 に足した。cal.json の最後の日の翌日から今日までを走査して取り、
    集計（ooi3y_page/keikou.json）と騎手の人気比（jk_ninhi_ooi.json）を作り直す。
    図の `--keikou` / `--jk-ninhi` はこの2つを読むので、開催のあとに1回回せば新しくなる。
    harvest/ には触らない（3つの --build にも触らない。ルール38・79）。"""
    import subprocess
    C = load_cal()
    last = max(C) if C else "20231127"
    d0 = dt.date(int(last[:4]), int(last[4:6]), int(last[6:])) + dt.timedelta(days=1)
    d1 = dt.date.today()
    if d0 <= d1:
        scan(d0.strftime("%Y%m%d"), d1.strftime("%Y%m%d"))
    harvest()
    py = sys.executable
    if VEN == "大井":
        subprocess.run([py, os.path.join(HERE, "ooi_keikou.py"),
                        "--json", os.path.join(HERE, "ooi3y_page", "keikou.json"),
                        "--jkjson", os.path.join(HERE, "jk_ninhi_ooi.json")], check=True)
    else:   # 船橋・川崎 … <pfx>3y_page/keikou.json だけ（騎手の人気比の札は大井だけの口）
        os.makedirs(os.path.join(HERE, PFX + "3y_page"), exist_ok=True)
        subprocess.run([py, os.path.join(HERE, "ooi_keikou.py"), "--ven", VEN,
                        "--json", os.path.join(HERE, PFX + "3y_page", "keikou.json")], check=True)
    stat()


def seed():
    """南関の cal.json（scripts/ana/cal.json。日付→{場:base16}）で走査ずみの日を写し、
    harvest/ に同じ base16 で取ってある結果（<cal.pyの場名>MMDD_res.json）を写す。
    大井3年分も harvest/ のファイルをそのまま使っている（中身はバイト単位で同じ）。
    写すだけで楽天には1本も取りに行かない。"""
    import shutil
    ab = {"20": "ooi", "19": "fun", "18": "ura", "21": "kaw"}[JYO]
    G = json.load(open(os.path.join(HERE, "cal.json")))
    C = load_cal(); nc = nf = 0
    for d, v in sorted(G.items()):
        b = (v or {}).get(ab, "")
        if d not in C:
            C[d] = b; nc += 1
        if b and C[d] == b and n_res(PFX + d) < MIN_R:
            for kind in ("res", "names"):
                src = os.path.join(HERE, "harvest", "%s%s_%s.json" % (ab, d[4:], kind))
                if os.path.exists(src):
                    shutil.copyfile(src, os.path.join(OUT, "%s%s_%s.json" % (PFX, d, kind)))
                    nf += kind == "res"
    json.dump(C, open(CAL, "w"), indent=0, sort_keys=True)
    print("cal に %d日 足した ／ harvest/ から %d日ぶん写した" % (nc, nf))


def main():
    a = sys.argv[1:]
    if "--scan" in a:
        i = a.index("--scan"); scan(a[i + 1], a[i + 2])
    elif "--harvest" in a:
        harvest(int(a[a.index("--max") + 1]) if "--max" in a else None)
    elif "--update" in a:
        update()
    elif "--seed" in a:
        seed()
    elif "--stat" in a:
        stat()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
