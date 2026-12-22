#!/usr/bin/env python3
"""送る前のチェック(PreToolUse: SendUserFile)。out/note/ の図は、yomi と批評の記録が無ければ止める。
記録は out/note/YYYYMMDD/hihyo.md に1鞍1行「阪神11 済 …」または「阪神11 急ぎ」。ほかのファイルには何もしない。"""
import json
import re
import sys
from pathlib import Path


def check(files, cwd="."):
    ng = []
    for f in files:
        p = Path(f) if Path(f).is_absolute() else Path(cwd) / f
        m = re.search(r"out/note/\d{8}/[^/]*\.png$", str(p))
        k = re.search(r"(札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉)_?(\d{1,2})(?!\d)", p.name)
        if not (m and k):
            continue
        kura = f"{k[1]}{int(k[2])}"
        if not (p.parent / f"yomi_{kura}.md").exists():
            ng.append(f"{kura}: yomi_{kura}.md が無い。scripts/jra_dasu.py で作り直す")
            continue
        h = p.parent / "hihyo.md"
        t = h.read_text(encoding="utf-8") if h.exists() else ""
        if not re.search(rf"^\s*[-*]?\s*{kura}(?!\d)\s*(済|急ぎ)", t, re.M):
            ng.append(f"{kura}: 批評の記録が無い。minaoshi の「図を送る前」を通し、{h} に「{kura} 済 …」(発走が近ければ「{kura} 急ぎ」)と書く")
    return ng


def main():
    try:
        d = json.load(sys.stdin)
        ng = check(d.get("tool_input", {}).get("files") or [], d.get("cwd", "."))
    except Exception as e:  # チェックの不具合で送れなくなるのは避ける
        print(f"okuru_mae: チェックできず({e})", file=sys.stderr)
        return 0
    if ng:
        print("送る前のチェックで止めました:\n" + "\n".join(ng), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
