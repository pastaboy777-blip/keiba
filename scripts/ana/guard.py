#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""戻せない事故を止めるだけの見張り（.claude/settings.json の PreToolUse から呼ばれる）。

止めるもの
  1. kb.conf（cookie）を git に入れる／写しを作る／中身を画面に出す
  2. harvest/ が空のまま --build を走らせる（結果の json が空で上書きされる。ルール38）
  3. 点検に落ちた図を送る（kyou.py の check.json の ng）
止めるときは exit 2 と理由。それ以外は何も言わず通す。読めない入力も通す（仕事を止めない）。
"""
import sys, json, os, re, glob, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))


def stop(s):
    sys.stderr.write(s + '\n'); sys.exit(2)


def main():
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return
    t, i = d.get('tool_name'), d.get('tool_input') or {}
    if t == 'Bash':
        # 引用符の中（コミット文・文書の本文）は命令ではないので見ない
        c = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?^\1$", ' ', i.get('command') or '', flags=re.S | re.M)
        c = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: m.group(0)[1:-1] if len(m.group(0)) < 90 and ' ' not in m.group(0) else ' ', c)
        for s in re.split(r'&&|\|\||[;\n|]', c):
            s = s.strip()
            if 'kb.conf' in s:
                if re.search(r'\bgit\b.*\b(add|commit|stash)\b', s): stop('kb.conf（cookie）は git に入れない。')
                if re.match(r'(sudo\s+)?(cp|mv|tee|install|rsync|scp)\b', s): stop('kb.conf の写しを作らない。入れ替えは kyou.py cookie で。')
                w = [x for x in s.split()[1:] if not x.startswith('-')]
                if re.match(r'(grep|sed|awk)\b', s): w = w[1:]      # 1つ目は探す言葉。ファイル名ではない
                if re.match(r'(cat|head|tail|less|more|strings|xxd|base64|grep|sed|awk)\b', s) and any('kb.conf' in x for x in w): stop('kb.conf の中身を画面に出さない。読めるかどうかは kyou.py zu の「調教」の行で分かる。')
            if re.search(r'\bgit\b.*\badd\b.*(\s-f\b|--force)', s): stop('git add -f は .gitignore（cookie）を素通りするので使わない。')
            if re.search(r'(^|/|\s)(soto|jk_soto|tenkai)\.py\b.*--build', s):
                n = len(glob.glob(os.path.join(HERE, 'harvest', '*_res.json')))
                if n < 200: stop('harvest/ の結果が %d 日ぶんしかない（242日ぶんあるはず）。いま --build すると json が壊れる。' % n)
        if re.search(r'\bgit\b[^;&|\n]*\bcommit\b', c):
            r = subprocess.run(['git', '-C', HERE, 'diff', '--cached', '--name-only'], capture_output=True, text=True)
            if 'kb.conf' in r.stdout: stop('kb.conf がコミットに入っている。git restore --staged で外す。')
    elif t in ('Read', 'Grep'):
        if (i.get('file_path') or i.get('path') or '').endswith('kb.conf'): stop('kb.conf の中身を画面に出さない。')
    elif t == 'SendUserFile':
        for f in i.get('files') or []:
            m = re.search(r'/zu/[a-z](\d+)\.png$', f); p = os.path.join(os.path.dirname(os.path.dirname(f)), 'check.json')
            if m and os.path.exists(p):
                try:
                    ng = [x for x in json.load(open(p))['ng'] if x.startswith(m.group(1) + 'R')]
                except (ValueError, KeyError):
                    continue
                if ng: stop('点検に落ちた図は送らない: ' + '／'.join(ng[:3]))


main()
