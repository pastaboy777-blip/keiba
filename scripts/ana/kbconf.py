"""競馬ブックの cookie を入れ替える。値は画面に出さない。

  python3 scripts/ana/kbconf.py <<'X'
  （ユーザーが貼った文字をそのまま）
  X

「Cookie: 」「cookie = "…"」が付いていても、改行が混じっていてもよい。
入れたあと調教の頁を1つ開いて使えるかを見る。使えなければ**元の cookie に戻す**。
"""
import sys, os, re, subprocess
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kb.conf')
URL = 'https://p.keibabook.co.jp/chihou/cyokyo/1/0/2026121302011222'   # 掲載ずみと分かっている頁


def clean(s):
    s = re.sub(r'\s*\n\s*', ' ', s.strip())
    s = re.sub(r'^(cookie)\s*[:=]\s*', '', s, flags=re.I).strip().strip('"\'')
    return s


def main():
    v = clean(sys.stdin.read())
    if v.count('=') < 1 or len(v) < 40 or '"' in v or '\\' in v:
        sys.exit('★ cookie に見えません（%d文字）。入れ替えていません' % len(v))
    old = open(P).read() if os.path.exists(P) else None
    with open(os.open(P, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        f.write('cookie = "%s"\n' % v)
    r = subprocess.run(['curl', '-sS', '--max-time', '40', '-K', P, URL], capture_output=True)
    if b'default cyokyo' in r.stdout:
        print('使えます（調教の頁が開けました）'); return
    if old is not None:
        open(P, 'w').write(old)
    sys.exit('★ この cookie では調教の頁が開けません。元に戻しました')


if __name__ == '__main__':
    main()
