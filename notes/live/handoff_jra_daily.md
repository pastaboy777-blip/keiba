# ★ 新しい環境では最初に `bash scripts/data_restore.sh` を回す（2026-12-11）

`data/`（races.jsonl・出馬表・図）は git の作業ブランチに入れていない。控えはデータ専用ブランチ `claude/keiba-data-jra`（orphan）に gzip で置く。
- 戻す: `bash scripts/data_restore.sh`（`jra/races.jsonl.gz` → `data/jra/races.jsonl`）
- 取り込み・図作りのあと控えを更新: `bash scripts/data_backup.sh`（既定は data/jra/ だけ。data/kb/ は控えない）。
  リポジトリが public のあいだは止まる（収集データが公開されるため。置くと決めたときだけ `DATA_BACKUP_PUBLIC_OK=1`）
- 控えが無い・古いときに出走馬の分だけ取り直す: `python3 scripts/jra_shusso_harvest.py --date D [--date D2] --kako 重賞名`
  （近10走＋730日以内の中央の走。地方・海外は取れない。止めても続きから）

# 中央 毎日の流れ（2026-11-30 本体に取り込み）

スクラッチパッドで回していた手順（pick.py・dump.py・nerai_png.py・yoso.py・tab.py・shot4.js・zu_maru.py）を本体の道具に移した。
使い方の詳細は各スクリプトの冒頭。見るのはその日だけ（CLAUDE.md 最優先ルール）。人気・オッズは予想に使わない。

## コマンド1つで回す（2026-12-01〜 `scripts/jra_day.py`）

既定はこの3つ。中身は下の「旧来の手順」のスクリプトを順に呼ぶだけ。`--dry-run` で何を呼ぶかだけ出る。

- **前日** `python3 scripts/jra_day.py zenjitsu --date D`
  出馬表 → 馬番が全鞍に入っているか確認（入っていなければ、入っている鞍・入っていない鞍を出して止まる。推測で振らない）
  → kb（どの鞍も3頭以下＝ログイン切れの形なら、その旨を出し途中データを退避して kb なしで続ける）
  → 馬場（JRA公式の馬場情報 JSON に D の分があればそれ、無ければ直近の発表、無ければ races.jsonl のその場の直近7日の開催の最終鞍、無ければ良。根拠を表示。`--baba` で手で決めた場はそれ）
  → `jra_morning.py --nankan --yon all` → `jra_nerai.py` → `jra_nerai.py --png-only`
  → 各場の11R・12Rの PNG のパスと狙い一覧（R・芝ダ距離・赤・白）
- **当日** `python3 scripts/jra_day.py tojitsu --date D`
  馬場情報を取り直し、朝（morning_YYYYMMDD.json）と違う場だけ `jra_today.py --baba …` を付けて作り直す（結果の取り込み `--png` も同じ呼び出し）
  → `jra_kekka_zu.py --yoso --hyo` → 照合の集計（ペースの当たり・4角先頭の1着・場芝ダの3着内の4角・赤/白の3着内と1着の分子/分母）
- **翌日** `python3 scripts/jra_day.py kensho --date D`
  `jra_today.py` で12Rまで取り込み（取れていない鞍を表示）→ `jra_kekka_zu.py --yoso --hyo`
  → `notes/live/YYYYMMDD_jra_kensho.md` に下書き（既にあれば上書きせず `_shita.md`。`--out` で行き先指定）。
  自動で書くのは鞍ごとの1〜3着・集計・場芝ダのまとめ・赤白だけ。「外したところと読み違い」「次に向けて」は人が書く（CLAUDE.md 自己改善）
- **当日の検証で（翌日の kensho のあとでよい）** `python3 scripts/jra_maede_hikaku.py --date D --place 中山,阪神`（場は朝の場）を回し、
  前走前の寄せ（`--zenso-mae`。前走の1角が予想1角より相対0.2以上前の馬は、予想1角を前走1角との中間まで、4角も同じ量だけ前へ。
  `notes/live/jra_maede_kenkyu.md`）の**オン／オフどちらが実際の1角・4角に近いか**（寄せた馬の平均誤差・偏り）を検証ノートに書く。
  見るのはその日1日分だけ。**2日続けてオンが近ければ既定にする**（そのときは `--zenso-mae-nashi` で元に戻せるようにし、バイト一致を確かめる）。
  いまは既定オフ。図をオンで作るときは `jra_day.py zenjitsu/tojitsu/kensho --zenso-mae`（jra_morning / jra_today も `--zenso-mae`、config は "zenso_mae"）。
  11/28〜11/30 の当てはめ: 寄せた馬の1角の平均誤差 11/28 0.311→0.262・11/29 0.273→0.235 はオンが近く、11/30 0.191→0.196 はオフが近い。

JRA公式は3秒以上・競馬ブックは5秒以上あけ、403/429/503 で止める（kb だけは kb なしで続ける）。kb.conf の中身は出さない。
狙い（jra_nerai.py）は東京・京都は開催の傾向ノートの選び方、ほかの場（中山・阪神・中京など）は土台の選び方（2026-12-01〜。芝＝4角中団で上がり3位内／終い候補、ダ＝4角前1/3で上がり3位内、重賞の芝は中団〜後ろの上がり上位を白に必ず。詳細は jra_nerai.py の冒頭）。

# 旧来の手順（1本ずつ回すとき）

## 前日

1. `python3 scripts/jra_shutuba.py --date D` … 出馬表 → data/jra/shutuba_YYYYMMDD.jsonl
2. `python3 scripts/kb_jra.py --date D` … 厩舎の話（kb.conf が要る。コミットしない）
3. `python3 scripts/jra_morning.py --date D --baba 東京=良,京都=良` … 展開図・PNG・data/jra/morning_YYYYMMDD.json
4. `python3 scripts/jra_nerai.py --date D` … 狙い（赤・白・理由）を scripts/daily/marks_YYYYMMDD.json の nerai に書く
   - 京都芝の内回り/外回りは JRA 公式の各鞍のページで決める（data/jra/course_YYYYMMDD.json に残る）
   - 手で見直した鞍（races に `minaoshi` がある鞍）は上書きしない。手で決めるときは `--force "東京11:5,1/6,4,8"`、消すときは `--drop "東京12:3"`
   - 11/28 より前の逃げ馬の扱いは `--nige-shiro`（表だけ出す）
5. `python3 scripts/jra_nerai.py --date D --png-only` … 丸付きの図 → data/zu_png/YYYYMMDD/nerai/<場>_<R>R.png
   - 白丸を大きな丸1つでまとめるときは `--zu-extra "--circle2-one"`（凡例の言葉は `--legend-red` / `--legend-white`）

## 当日

1. `python3 scripts/jra_today.py --date D --png` … 終わった鞍の結果を取り込み、後半の図を作り直す
2. `python3 scripts/jra_kekka_zu.py --yoso --date D --place 東京,京都 --hyo` … 予想の図（発走より後の結果を外したデータ）に実際の1〜3着の赤丸
   → data/zu_png/YYYYMMDD/kekka/<場>_<R>R.png と照合表。4コーナーの盤面だけは `--yon-only`（<場>_<R>R_4kaku.png）
3. 照合表と図を見て `notes/live/YYYYMMDD_jra_kensho.md` に「外したところ・どこで読み違えたか」を書く（CLAUDE.md 自己改善）
   - 日付が変わったあとの前日分も `jra_today.py --date D` で取れる（2026-12-01 修正。今週の結果一覧 pw01sli00 から開催日のページをたどる。月の一覧 pw01skl00 は月が変わるとパラメータエラー、pw01skl10 には前日がまだ載らない）。前の取り方は `--kekka-tsuki`
   - 推定時計（同じ開催・同じ距離が3鞍以上で実際の時計の中央値を使うとき）は、今日と同じクラスの基準日の鞍があればそれだけで取る（2026-12-01。クラス名が無い鞍は分けない）。同じクラスが1鞍だけのときは分けない中央値と半々。前のとおりクラスを見ないのは `--base-noclass`、1鞍でもそのまま使うのは `--base-class1`（jra_today/jra_morning も同名、config は "base_noclass" / "base_class1"）
