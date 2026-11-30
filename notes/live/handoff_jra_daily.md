# 中央 毎日の流れ（2026-11-30 本体に取り込み）

スクラッチパッドで回していた手順（pick.py・dump.py・nerai_png.py・yoso.py・tab.py・shot4.js・zu_maru.py）を本体の道具に移した。
使い方の詳細は各スクリプトの冒頭。見るのはその日だけ（CLAUDE.md 最優先ルール）。人気・オッズは予想に使わない。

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
