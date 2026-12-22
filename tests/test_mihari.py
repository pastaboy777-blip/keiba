"""見張り（.claude/hooks/mihari.py）・検査・cookie入れ替えの試験。本物の kb.conf とリポジトリは使わない。

  python3 -m unittest tests.test_mihari
"""
import json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE = 'session=' + 'Ab9' * 12
sys.path.insert(0, os.path.join(ROOT, 'scripts/ana'))
import okuru_mae as OM


def fig(d, R, k, muki='→ 右が前', rachi='<div class="rachi">', extra=''):
    q = os.path.join(d, '%dR_%s' % (R, k)); os.makedirs(q)
    row = '逃げ馬' if k == '1start' else '上がり'
    open(q + '/zu.html', 'w').write('</style>%s 前の帯<div class="kd">%s</div>%sラチ沿い</div>'
                                    '<span class="n" style="">1</span><span class="nm">アア</span>%s' % (row, muki, rachi, extra))
    open(q + '/zu.png', 'wb').write(b'0' * 40000)


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        for f in ('.claude/hooks/mihari.py', 'scripts/ana/okuru_mae.py'):
            os.makedirs(os.path.dirname(os.path.join(self.t, f)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, f), os.path.join(self.t, f))
        self.w('scripts/ana/kb.conf', 'cookie = "%s"\n' % FAKE)
        self.w('.gitignore', 'scripts/ana/kb.conf\n__pycache__/\n'); self.w('CLAUDE.md', 'x')
        self.g('init', '-q'); self.g('add', '-A')
        self.g('-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qm', '0')
        self.d = os.path.join(self.t, 'out/20261223_ura/j1'); os.makedirs(self.d + '/_card')
        json.dump({'1': {'R': 1, 'dist': 1400, 'cls': 'C3', 'horses': [{'ub': 1, 'name': 'アア', 'past': [1]}]},
                   '2': {'R': 2, 'dist': 1600, 'cls': 'C3', 'horses': [{'ub': 1, 'name': 'アア', 'past': [1]}]},
                   '3': {'R': 3, 'dist': 1400, 'cls': '２歳新馬', 'horses': [{'ub': 1, 'name': 'アア', 'past': []}]}},
                  open(self.d + '/_card/card.json', 'w'))

    def tearDown(self):
        shutil.rmtree(self.t)

    def w(self, f, s):
        p = os.path.join(self.t, f); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(s)

    def g(self, *a):
        subprocess.run(['git', *a], cwd=self.t, check=True, capture_output=True)

    def hook(self, tool, **i):
        r = subprocess.run([sys.executable, self.t + '/.claude/hooks/mihari.py'], text=True, capture_output=True,
                           input=json.dumps(dict(tool_name=tool, tool_input=i)))
        self.assertNotIn(FAKE[8:], r.stdout + r.stderr)
        return r.returncode, r.stderr

    def test_git(self):
        ok = lambda c: self.hook('Bash', command=c)[0]
        self.assertEqual(ok('git add -A && git commit -m x'), 0)
        self.assertEqual(ok('cat scripts/ana/kb.conf | wc -c'), 0)
        self.assertEqual(ok('git add -f scripts/ana/kb.conf'), 2)
        self.assertEqual(ok('git commit -m "%s"' % FAKE), 2)
        self.w('notes/a.md', 'メモ ' + FAKE)
        self.assertEqual(ok('git add notes'), 2)
        self.w('notes/a.md', 'メモ'); self.w('CLAUDE.md', 'あ' * 9000)
        self.assertEqual(ok('git commit -am x'), 2)

    def test_forced_in(self):
        self.g('add', '-f', 'scripts/ana/kb.conf')
        self.assertEqual(self.hook('Bash', command='git commit -m x')[0], 2)

    def send(self, R, k='1start'):
        return self.hook('SendUserFile', files=['%s/%dR_%s/zu.png' % (self.d, R, k)])

    def test_send(self):
        fig(self.d, 1, '1start')
        self.assertIn('2枚で1組', self.send(1)[1])
        fig(self.d, 1, '2choku')
        self.assertEqual(self.send(1), (0, ''))
        self.assertTrue(open(self.t + '/out/20261223_ura/okutta.txt').read().endswith('\t%s\t1\n' % self.d))
        self.assertEqual(self.hook('SendUserFile', files=['/tmp/x.png'])[0], 0)
        for k in ('1start', '2choku'):
            fig(self.d, 2, k); fig(self.d, 3, k)
        self.assertIn('ユーザーに聞く', self.send(2)[1])
        self.assertIn('新馬', self.send(3)[1])

    def test_check(self):
        fig(self.d, 1, '1start', '← 左が前', '<div class="rachi d">', ' 40%'); fig(self.d, 1, '2choku')
        ng = ' '.join(OM.check(self.d, '浦和', [1])[0])
        self.assertIn('向きが違う', ng); self.assertIn('％', ng)

    def test_kura_day(self):
        import junbi as J, datetime as D
        self.assertEqual([list(OM.kura(x)) for x in ('6', '11-', '6-8')], [[6], [11, 12], [6, 7, 8]])
        t = lambda s, h: J.day(s, D.datetime(2026, 12, 23, h, tzinfo=J.JST)).day
        self.assertEqual((t('asu', 0), t('asu', 15), t('kyo', 0), t(None, 16), t(None, 17)), (23, 24, 23, 23, 24))

    def test_kbconf(self):
        import kbconf
        self.assertEqual(kbconf.clean('Cookie: a=b;\n c=d\n'), 'a=b; c=d')
        self.assertEqual(kbconf.clean('cookie = "a=b"'), 'a=b')


if __name__ == '__main__':
    unittest.main()
