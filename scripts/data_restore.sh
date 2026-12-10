#!/usr/bin/env bash
# 控え(データ専用ブランチ)から data/ に戻す。新しい環境では最初にこれを回す。
#
#   bash scripts/data_restore.sh            # origin の claude/keiba-data-jra から戻す
#   DATA_BRANCH=別名 bash scripts/data_restore.sh
#
# ブランチの jra/races.jsonl.gz → data/jra/races.jsonl のように、.gz は解いて、それ以外はそのまま置く。
# 作業ブランチの作業ツリー・インデックスには触らない(git show で中身だけ取り出す)。既にある data/ のファイルは上書きする。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BR="${DATA_BRANCH:-claude/keiba-data-jra}"
cd "$ROOT"
ok=0
for i in 1 2 3 4; do
  if git fetch origin "$BR"; then ok=1; break; fi
  echo "fetch 失敗。$((2**i))秒あけてやり直す($i/4)" >&2; sleep $((2**i))
done
[ "$ok" = 1 ] || { echo "origin/$BR を取れなかった" >&2; exit 1; }
REF=FETCH_HEAD
n=0
while IFS= read -r p; do
  case "$p" in README*|.gitattributes) continue;; esac
  dst="data/${p%.gz}"
  mkdir -p "$(dirname "$dst")"
  if [ "${p%.gz}" != "$p" ]; then git show "$REF:$p" | gunzip -c > "$dst"; else git show "$REF:$p" > "$dst"; fi
  echo "  $p → $dst ($(wc -c < "$dst") bytes)"; n=$((n+1))
done < <(git ls-tree -r --name-only "$REF")
echo "戻した: ${n}ファイル (控え $(git rev-parse --short "$REF") $(git log -1 --format=%ci "$REF"))"
