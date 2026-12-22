"""ルールの引き出し ── CLAUDE.md から移した全文（notes/rules/zenbun.md）を番号や言葉で引く。

  python3 scripts/ana/rule.py 85 60          その番号のルールを全文で出す
  python3 scripts/ana/rule.py -g 船橋 向き   全部の言葉を含むルールの番号と見出し
  python3 scripts/ana/rule.py --list         見出しの一覧
  python3 scripts/ana/rule.py --next         次に使う番号

新しいルールは zenbun.md の末尾に「番号. **見出し**」の形で足す。CLAUDE.md には足さない
（毎回の動きが変わるときだけ、CLAUDE.md の該当する1行を直す）。
"""
import sys, os, re
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../notes/rules/zenbun.md')


def rules():
    """「買う馬リストの組み方」の中の 1〜6 は別の番号なので、組1〜組6 として分ける"""
    out, cur, kumi = [], None, False
    for l in open(P, encoding='utf8').read().split('\n'):
        if re.match(r'#{2,3} ', l):
            if l.startswith('## '):
                kumi = '買う馬リスト' in l
            elif l.startswith('### 追加'):
                kumi = False
            cur = None; continue
        m = re.match(r'(\d+)\. (.*)', l)
        if m:
            cur = [('組' if kumi else '') + m.group(1), [l]]; out.append(cur)
        elif cur and l != '---':
            cur[1].append(l)
    return [(k, '\n'.join(v).rstrip()) for k, v in out]


def main():
    a = sys.argv[1:]; rs = rules(); head = lambda t: re.sub(r'\*\*', '', t.split('\n')[0])[:110]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__)
    elif a[0] == '--list':
        print('\n'.join(k + ' ' + head(t) for k, t in rs))
    elif a[0] == '--next':
        print(max(int(k) for k, _ in rs if k.isdigit()) + 1)
    elif a[0] == '-g':
        hit = [(k, t) for k, t in rs if all(w in t for w in a[1:])]
        print('\n'.join(k + ' ' + head(t) for k, t in hit) or 'なし')
    else:
        d = dict(rs)
        for k in a:
            print(d.get(k) or '★ %s は無い' % k, end='\n\n')
        sys.exit(any(k not in d for k in a))


if __name__ == '__main__':
    main()
