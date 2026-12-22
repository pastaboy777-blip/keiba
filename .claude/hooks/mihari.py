#!/usr/bin/env python3
"""見張り（PreToolUse）。止めるときは終了コード2で理由を返す。自分が壊れたときは通す。

  git add/commit/push … cookie（kb.conf とその中身）が混じっていないか。CLAUDE.md が太っていないか
  SendUserFile        … 隊列図の画像なら okuru_mae.py の検査に通っているか
"""
import sys, os, re, json, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ANA = os.path.join(ROOT, 'scripts/ana')
MAX = 8000


def stop(msg):
    print(msg, file=sys.stderr); sys.exit(2)


def git(*a):
    return subprocess.run(['git', '-c', 'core.quotepath=off', *a], cwd=ROOT, capture_output=True, text=True, errors='replace').stdout


def on_git(cmd):
    conf = os.path.join(ANA, 'kb.conf')
    sec = [x for x in re.split(r'[;"\s=]+', open(conf).read()) if len(x) >= 24] if os.path.exists(conf) else []
    if any(s in cmd for s in sec):
        stop('止めました: コマンドの中に競馬ブックの cookie が入っています。値を外してください。')
    if 'scripts/ana/kb.conf' in git('ls-files', '--', 'scripts/ana/kb.conf') or re.search(r'\badd\b[^;&|]*kb\.conf', cmd):
        stop('止めました: scripts/ana/kb.conf（cookie）は絶対にコミットしない。git rm --cached で外してください。')
    fs = set(git('diff', '--name-only', 'HEAD').split('\n') + git('ls-files', '-o', '--exclude-standard').split('\n')) - {''}
    for f in fs:
        p = os.path.join(ROOT, f)
        if os.path.isfile(p) and os.path.getsize(p) < 3e6 and sec:
            t = open(p, encoding='utf8', errors='replace').read()
            if any(s in t for s in sec):
                stop('止めました: %s の中に競馬ブックの cookie が入っています。消してからコミットしてください。' % f)
    if re.search(r'\bcommit\b', cmd):
        n = len(open(os.path.join(ROOT, 'CLAUDE.md'), encoding='utf8').read())
        if n > MAX:
            stop('止めました: CLAUDE.md が %d字（上限 %d）。1日の検証は notes/live/、ルールは notes/rules/zenbun.md の末尾へ移してください。' % (n, MAX))


def on_send(files):
    sys.path.insert(0, ANA)
    import okuru_mae as OM
    SH = {'ura': '浦和', 'funa': '船橋', 'ooi': '大井', 'kawa': '川崎'}
    G = {}
    for f in files:
        m = re.search(r'^(.*/\d{8}_(ura|funa|ooi|kawa)/.*?)/(\d+)R_(?:1start|2choku)/zu(?:_\d)?\.png$', os.path.abspath(os.path.join(ROOT, f)))
        if m:
            G.setdefault((m.group(1), SH[m.group(2)]), set()).add(int(m.group(3)))
    for (d, ven), rr in G.items():
        a = OM.check(d, ven, sorted(rr))[0]
        ng = min((a, OM.check(d, ven, sorted(rr), True)[0]), key=len) if a else a
        if ng:
            stop('止めました: 隊列図が検査に通っていません。直してから送ってください。\n' + '\n'.join(ng[:8]))
        # 送った記録。検証（kensho.py）が「どの図を送ったか」をここから読む
        import datetime as dt
        now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime('%m-%d %H:%M')
        with open(os.path.join(re.search(r'^.*/\d{8}_[a-z]+', d).group(0), 'okutta.txt'), 'a') as f:
            f.writelines('%s\t%s\t%d\n' % (now, d, R) for R in sorted(rr))


def main():
    try:
        j = json.load(sys.stdin); t, i = j.get('tool_name'), j.get('tool_input') or {}
        if t == 'Bash' and re.search(r'\bgit\b[^;&|\n]*\b(add|commit|push)\b', i.get('command') or ''):
            on_git(i['command'])
        elif t == 'SendUserFile':
            on_send(i.get('files') or [])
    except SystemExit:
        raise
    except Exception as e:
        print('見張りが動きませんでした（通します）: %r' % e, file=sys.stderr)
    sys.exit(0)


main()
