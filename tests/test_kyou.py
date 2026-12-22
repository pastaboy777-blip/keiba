"""kyou.py と guard.py の点検。通信しない。  python3 -m unittest tests.test_kyou"""
import glob, json, os, re, subprocess, sys, tempfile, unittest, warnings
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANA = ROOT + '/scripts/ana'
sys.path.insert(0, ANA)
import kyou

warnings.simplefilter('ignore', ResourceWarning)


def load_tests(loader, tests, pattern):
    warnings.simplefilter('ignore', ResourceWarning); return tests


class Kekka(unittest.TestCase):
    """2026-12-22 浦和。手で引き直して確かめた数字と同じになること。"""
    @classmethod
    def setUpClass(cls):
        cls.res = {int(p[-7:-5]): json.load(open(p)) for p in glob.glob(ROOT + '/tests/res1222/r*.json')}
        cls.M = kyou.matome(cls.res, {}, None)

    def test_suuji(self):
        M = self.M
        self.assertEqual((M['n'], M['in3']), (135, 36))
        self.assertEqual([x[1:] for x in M['c4']], [(24, 31), (9, 25), (2, 22), (0, 23), (1, 34)])
        self.assertEqual([x[1:] for x in M['c1']], [(15, 30), (8, 25), (5, 25), (5, 24), (3, 31)])
        self.assertEqual(M['michi'], {'上げた': [23, 53], '変わらず': [12, 30], '下げた': [1, 52]})
        self.assertEqual(M['cell']['前×上がり3位内'], [11, 11])
        self.assertEqual(M['cell']['前以外×4位以下'], [0, 65])
        self.assertEqual((M['fav']['勝'], M['fav']['3内']), (6, 7))

    def test_pace(self):
        self.assertEqual(sorted(p[3] for p in self.M['pace'].values()), list('HHHHHHHMMMMS'))
        self.assertEqual(kyou.pace({'lap': [12.5, 11.5, 12.1, 11.6, 12.8]})[2:], (0.4, 'M'))   # 大井1000m（ルール126）

    def test_doui(self):
        o = kyou.soui([[7, 9], [4]])
        self.assertEqual((o[7][0], o[9][0], o[4][0]), (1, 1, 3))

    def test_kake(self):
        d = json.loads(json.dumps(self.res[1])); d['corner'] = []
        self.assertIn('通過順', kyou.res_ok(d))


class Zu(unittest.TestCase):
    """4場の見本カードを描き、点検が通ること。向きを逆にしたら点検が落ちること。"""
    def one(self, ven):
        with tempfile.TemporaryDirectory() as D:
            r = subprocess.run([sys.executable, ANA + '/kyou.py', 'zu', '--card', '%s/tests/cards/%s.json' % (ROOT, ven),
                                '--date', '20260101', '--ven', ven, '--dir', D], capture_output=True, text=True)
            if r.returncode: return ven, 'rc%d' % r.returncode + r.stdout[-600:] + r.stderr[-600:], ''
            ck = json.load(open(D + '/check.json')); card = json.load(open(D + '/card.json'))
            R = next(R for R in ck['R'] if (ven, card[R]['dist']) in kyou.MUKI)
            p = '%s/zu/a%s.html' % (D, R); h = open(p).read()
            m = re.search(r'class="kd">.*?</div>', h).group(0)
            open(p, 'w').write(h.replace(m, m.translate(str.maketrans('左右', '右左'))))
            return ven, ck['ng'], kyou.tenken(D, card, [R], ven, None, {})[0]

    def test_4ba(self):
        with ThreadPoolExecutor(2) as ex:
            for ven, ng, kowa in ex.map(self.one, ('浦和', '船橋', '大井', '川崎')):
                with self.subTest(ven):
                    self.assertEqual(ng, [])
                    self.assertTrue(any('向き' in x for x in kowa), kowa)


class Guard(unittest.TestCase):
    def go(self, tool, **i):
        return subprocess.run([sys.executable, ANA + '/guard.py'], input=json.dumps({'tool_name': tool, 'tool_input': i}),
                              capture_output=True, text=True).returncode

    def test_tomeru(self):
        for c in ('git add scripts/ana/kb.conf', 'cd x && git add -f .', 'cp scripts/ana/kb.conf scripts/ana/kb.conf.bak', 'cat scripts/ana/kb.conf',
                  'cat "scripts/ana/kb.conf"', 'grep Cookie scripts/ana/kb.conf'):
            self.assertEqual(self.go('Bash', command=c), 2, c)
        self.assertEqual(self.go('Read', file_path=ANA + '/kb.conf'), 2)

    def test_toosu(self):
        for c in ('git add scripts/ana/kyou.py', 'git commit -m "kb.conf は git add しない と書いた"', 'ls scripts/ana/kb.conf', 'git status --short | grep kb.conf', 'python3 scripts/ana/kyou.py zu',
                  "cat > a.md <<'E'\ncat kb.conf\nE\necho ok"):
            self.assertEqual(self.go('Bash', command=c), 0, c)
        self.assertEqual(subprocess.run([sys.executable, ANA + '/guard.py'], input='x', capture_output=True, text=True).returncode, 0)

    def test_ng_zu(self):
        with tempfile.TemporaryDirectory() as D:
            json.dump({'ng': ['3R a 向き']}, open(D + '/check.json', 'w'))
            self.assertEqual(self.go('SendUserFile', files=[D + '/zu/r3.png']), 2)
            self.assertEqual(self.go('SendUserFile', files=[D + '/zu/r4.png']), 0)


if __name__ == '__main__':
    unittest.main()
