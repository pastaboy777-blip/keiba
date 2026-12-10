#!/usr/bin/env bash
# data/ の控えをデータ専用ブランチ(作業ブランチとは別の orphan)に gzip して置き、push する。
#
#   bash scripts/data_backup.sh                 # data/jra/ を控える(既定)
#   bash scripts/data_backup.sh jra zu_png      # data/ の下の別のフォルダも
#   DATA_BRANCH=別名 bash scripts/data_backup.sh
#
# ふだんの手順: 新しい環境で scripts/data_restore.sh → 取り込み・図作り → このスクリプトで控えを更新。
# data/jra/races.jsonl → ブランチの jra/races.jsonl.gz。.png/.gz などは gzip せずそのまま。
# 作業ブランチの作業ツリーは汚さない(一時ディレクトリの git worktree で操作し、最後に消す)。
# data/kb/(競馬ブックの本文)と kb.conf は、引数に書いても控えない。
# リポジトリが public のときは、収集データが公開されるので止まる。分かったうえで置くときだけ DATA_BACKUP_PUBLIC_OK=1。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BR="${DATA_BRANCH:-claude/keiba-data-jra}"
cd "$ROOT"
DIRS=("$@"); [ ${#DIRS[@]} -gt 0 ] || DIRS=(jra)
if command -v gh >/dev/null 2>&1; then
  repo="$(git remote get-url origin | sed -E 's#.*github.com[:/]##; s#\.git$##; s#^git/##')"
  vis="$(gh api "repos/$repo" --jq .visibility 2>/dev/null || echo unknown)"
  if [ "$vis" = public ] && [ "${DATA_BACKUP_PUBLIC_OK:-}" != 1 ]; then
    echo "リポジトリ $repo は public。控えを push すると収集データが公開される。止めます(置くなら DATA_BACKUP_PUBLIC_OK=1)" >&2
    exit 3
  fi
fi
WT="$(mktemp -d)"; trap 'git -C "$ROOT" worktree remove --force "$WT" >/dev/null 2>&1 || true; rm -rf "$WT"' EXIT
if git fetch origin "$BR" 2>/dev/null; then
  git worktree add --detach "$WT" FETCH_HEAD >/dev/null
  git -C "$WT" checkout -B "$BR" >/dev/null 2>&1
else
  git worktree add --detach "$WT" HEAD >/dev/null
  git -C "$WT" checkout --orphan "$BR" >/dev/null 2>&1
  git -C "$WT" rm -rfq . >/dev/null 2>&1 || true
  git -C "$WT" clean -fdxq
fi
for d in "${DIRS[@]}"; do
  case "$d" in kb|kb/*) echo "data/$d は控えない(競馬ブック)" >&2; continue;; esac
  [ -d "data/$d" ] || { echo "data/$d が無い。飛ばす" >&2; continue; }
  while IFS= read -r -d '' f; do
    rel="${f#data/}"
    case "$f" in *kb.conf*) continue;; esac
    mkdir -p "$WT/$(dirname "$rel")"
    case "$f" in *.gz|*.png|*.jpg|*.zip) cp "$f" "$WT/$rel";; *) gzip -9nc "$f" > "$WT/$rel.gz";; esac
  done < <(find "data/$d" -type f -print0)
done
cat > "$WT/README.md" <<TXT
data/ の控え(作業ブランチとは別の orphan ブランチ)。戻すときは作業ブランチで \`bash scripts/data_restore.sh\`。
更新は \`bash scripts/data_backup.sh\`。.gz は data/ の同じ名前のファイルを gzip したもの。
TXT
git -C "$WT" add -A
if git -C "$WT" diff --cached --quiet; then echo "変わりなし。push しない"; exit 0; fi
git -C "$WT" -c user.email=noreply@anthropic.com -c user.name=Claude commit -q -m "data 控え $(date -u +%Y-%m-%dT%H:%MZ)

$(cd "$WT" && git diff --cached --stat HEAD 2>/dev/null | tail -1 || true)"
git -C "$WT" log -1 --stat --format='%h %s' | tail -15
for i in 1 2 3 4 5; do
  if git -C "$WT" push -u origin "$BR"; then echo "push 済み: $BR"; exit 0; fi
  [ $i -lt 5 ] || break
  echo "push 失敗。$((2**i))秒あけてやり直す($i/4)" >&2; sleep $((2**i))
done
echo "push できなかった($BR)" >&2; exit 1
