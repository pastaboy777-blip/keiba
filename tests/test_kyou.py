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

    def test_図と人気が割れた鞍だけ知らせる(self):
        self.assertEqual(kyou.wareru({1: 1, 2: 2}, [2, 3, 4, 5, 1]), ['図と人気が割れた（1番人気①は直線5番目）'])
        self.assertEqual(kyou.wareru({1: 1}, [2, 3, 4, 1, 5]), [])
        self.assertEqual(kyou.wareru({1: None}, [2, 3, 4, 5, 1]), [])

    def test_挙げた馬の答え合わせ(self):
        H = lambda *c: {'horses': {str(i + 1): {'chaku': x, 'nin': i + 1} for i, x in enumerate(c)}}
        Z = {R: (None, {'hs': [{'ub': 2}]}) for R in (1, 2, 3)}
        o = kyou.nerai_hyo({'1': {'ub': [3, 1]}, '2': {'ub': [4]}}, {1: H(4, 1, 3, 2), 2: H(1, 5, 2, None), 3: H(1, 2, 3)}, Z)
        self.assertIn('| 挙げた馬 | 1/2鞍 | 0 |', o); self.assertIn('| 直線の図の1番目 | 1/2鞍 | 1 |', o)
        self.assertIn('| 1番人気 | 1/2鞍 | 1 |', o); self.assertIn('1R③3着・①4着 2R④外', o); self.assertEqual(o[-1], '挙げていない鞍: 3R')
        self.assertEqual(kyou.nerai_hyo({}, {1: H(1)}, Z), [])

    def test_知らせの答え合わせ(self):
        h = lambda u, *c: {'ub': u, 'past': [{'chaku': x} for x in c]}
        card = {'1': {'horses': [h(1, 1, 9), h(2, 3, 9, 9), h(3), h(4), h(5, 1)]}, '2': {'horses': [h(1, 9), h(2, 9, 9)]}}
        self.assertEqual(kyou.kinso(card['1'], [1, 2, 3]), [(1, 1, 2), (2, 1, 3)])
        res = {1: {'horses': {'1': {'chaku': 2, 'nin': 2}, '2': {'chaku': 5, 'nin': 3}, '5': {'chaku': 1, 'nin': 1}}}, 2: {'horses': {'1': {'chaku': 1, 'nin': 2}, '2': {'chaku': 2, 'nin': 3}}}}
        o = kyou.shirase_hyo(card, res, {1: (None, {'hs': [{'ub': u, 'x': 900 - 50 * u, 'fuda': []} for u in (1, 2, 3, 4, 5)]}), 2: (None, {'hs': [{'ub': u, 'x': 900 - u, 'fuda': []} for u in (1, 2)]})})
        self.assertEqual([x.split('|')[2:4] for x in o[-3:]], [[' 100.0%(1中1) ', ' 0 '], [' 0.0%(1中0) ', ' 0 '], [' 100.0%(1中1) ', ' 1 ']])

    def test_前目の丸は馬群の切れ目で切る(self):
        z = lambda *t: {'hs': [{'ub': i + 1, 'x': x, 'fuda': []} for i, x in enumerate(t)]}
        self.assertEqual(kyou.mae_uma(z(900, 850, 800, 780, 760, 600, 590, 500, 400, 300)), [1, 2, 3, 4, 5])
        self.assertEqual(kyou.mae_uma(z(900, 850, 600, 590, 580, 570, 560, 550)), [1, 2, 3, 4])      # 3頭目までの空きでは切らない
        self.assertEqual(kyou.mae_uma(z(100, 120, 130, 140, 300, 310, 320, 330)), [1, 2, 3, 4])      # 左が前
        b = z(900, 850, 800, 780, 760, 600, 590, 500, 400, 300); b['hs'][1]['fuda'] = ['過去走なし']
        self.assertNotIn(2, kyou.mae_uma(b)); self.assertEqual(kyou.mae_uma(z()), [])

    def test_丸の中の1番手は近走の着差で決まる(self):
        P = lambda *t: {'past': [{'chaku': c, 'sa': x} for c, x in t]}
        v = {'horses': [dict(P((1, .5), (5, 1.0)), ub=1), dict(P((2, .2), (2, .2)), ub=2), dict(P(), ub=3), dict(P((9, 9.0)), ub=4), dict(P((1, None)), ub=5)]}
        self.assertEqual(kyou.naka(v, [4, 3, 2, 1]), [2, 1, 4]); self.assertEqual(kyou.naka(v, [5, 2])[0], 5)

    def test_年齢別は年齢の混ざった鞍だけ数える(self):
        H = lambda *x: {'horses': {str(i): {'sei': s, 'chaku': c, 'nin': n} for i, (s, c, n) in enumerate(x)}}
        o = kyou.toshi_hyo({1: H(('牡3/鹿毛', 1, 1), ('牝3', 2, 2)), 2: H(('牝6/鹿毛', 1, 12), ('セ5', 2, 1), ('牡6', 4, 2), ('牡5', None, 3))})
        self.assertIn('1鞍', o[1]); self.assertEqual(o[-1], '| 6歳 | %s | 1 | 2.0 | 1中1 |' % kyou.pct(1, 2)); self.assertEqual(kyou.toshi_hyo({1: H(('牡3', 1, 1))}), [])
        six = lambda: H(('牝6', 1, 5), ('牡4', 2, 1), ('牡4', 3, 2), ('牡5', 4, 3), ('牡4', 5, 4), ('牡5', 6, 6))
        C = lambda *g: {'horses': [{'ub': i + 1, 'name': 'ウマ', 'age': x} for i, x in enumerate(g)]}
        o = kyou.toshi_hyo({1: six(), 2: six(), 3: six()}, {'3': C(6, 4), '4': C(4, 6), '5': C(6, 6), '6': C(None, None)})
        self.assertIn('6歳がよく来ている', o[-2]); self.assertEqual(o[-1], '- 4R ②ウマ(6歳)')
        self.assertNotIn('よく来ている', ''.join(kyou.toshi_hyo({1: six(), 2: six()}, {})))

    def test_穴で丸をつけた馬の答え合わせ(self):
        res = {1: {'horses': {'6': {'chaku': 3, 'nin': 7}}}, 2: {'horses': {}}}
        self.assertEqual(kyou.ana_hyo({'2': [2], '1': [6], '3': [4]}, res)[1], '**AI1の穴馬（黄の丸）**: 1R⑥3着(7人気) 2R②−着(−人気)'); self.assertEqual(kyou.ana_hyo({}, res), [])

    def test_同じ馬の黄と青は二重丸になる(self):
        R = lambda c, x: '<div class="ring" style="border-color:%s;left:%dpx;top:2px;width:104px;height:88px"></div>' % (c, x)
        with tempfile.TemporaryDirectory() as d:
            p = d + '/x.html'; open(p, 'w', encoding='utf-8').write(R('#ffd60a', 50) + R('#2f9bff', 50) + R('#2f9bff', 300)); kyou.iro(p); h = open(p, encoding='utf-8').read()
        self.assertEqual(re.findall(r'left:(-?\d+)px;top:(-?\d+)px;width:(\d+)', h), [('50', '2', '104'), ('37', '-11', '130'), ('300', '2', '104')]); self.assertEqual(h.count('重なり'), 1)

    def test_図の上の理由は同じ馬を1行にまとめる(self):
        nm = {2: 'シガ', 4: 'ア<', 6: 'イ'}
        h = kyou.riyu_bar([2], [2], nm, {'黄': '逃げ切り', '青': 'すぐ後ろ'}); self.assertEqual(h.count('②シガ'), 1); self.assertIn('重なり', h); self.assertIn('逃げ切り／すぐ後ろ', h); self.assertIn('AI1', h); self.assertIn('AI2', h); self.assertIn('穴狙い', h)
        h = kyou.riyu_bar([6], [4], nm, {'黄': 'x'}); self.assertNotIn('重なり', h); self.assertIn('④ア&lt;', h); self.assertLess(h.index('⑥'), h.index('④'))

    def test_位置取りの表(self):
        import kyou_uchi as uc
        self.assertEqual([uc.narabi([3, 5, 10], u)[0] for u in (3, 5, 10)] + [uc.narabi([7], 7)[0]], ['内', '中', '外', '単独'])
        C = [('３角', [[1, 2]]), ('４角', [[2], [1]]), ('１角', [[1], [2]]), ('２角', [[2, 1]]), ('３角', [[2, 1]]), ('４角', [[1], [2]])]      # 2周する鞍は後の周
        self.assertEqual(uc.kado(C, 1), [('単独', 1), ('外', 2), ('外', 2), ('単独', 1)])
        h = {'name': 'ウマ', 'past': [{'date': '26.12.16', 'venue': '川崎', 'dist': 2000, 'chaku': 5, 'n': 9, 'tsuka': [9, 10, 6, 9]}]}
        V = {('ウマ', '26.12.16'): ({'corner': [{'kaku': '４角', 'seq': [[1, 2]]}]}, 2, {'tsuka': [9, 10, 10, 7, 6, 9]})}
        self.assertEqual(uc.zenso(h, V, None)[4:], ([9, 10, 10, 7, 6, 9], [None, None, None, ('外', 2)]))      # 出馬表の4つでなく結果の6つを使う
        self.assertEqual(uc.zenso(h, {}, None)[4], [6, 9])      # 結果が無ければ最後の2つだけ

    def test_位置取り表の外々の札(self):
        import kyou_uchi as uc
        S, U, N, O = ('単独', 1), ('内', 2), ('中', 3), ('外', 2)
        self.assertEqual([uc.soto([4, 5, 5, 6], x) for x in ([S, O, N, S], [O, O, S, N], [O, S, S, O], [N, U, N, O], [None] * 4)], ['外々', '外々', '', '', ''])
        self.assertEqual([uc.soto(t, [S, S, O, S]) for t in ([8, 9, 6, 9], [3, 3, 1, 1])], ['外から上昇', ''])

    def test_前走で外々を追走して負けた馬(self):
        import kyou_soto as so
        C = lambda *k: [{'kaku': n + '角', 'seq': g} for n, g in k]
        H = lambda **c: {u[1:]: {'name': 'ウマ' + u[1:], 'chaku': x, 'nin': 9, 'tsuka': [9, 5]} for u, x in c.items()}
        r = {'date': '2026-12-16', 'venue': '川崎', 'dist': 1400, 'baba': '重', 'corner': C(('２', [[1, 2], [3], [4], [5], [6]]), ('３', [[1, 2], [3, 6], [4, 5]])), 'horses': H(u1=4, u2=5, u3=6, u4=1, u5=7, u6=8)}
        o = so.hirou([r])
        self.assertEqual({k.split('|')[0]: ('ずっと外' in v, '外から進出' in v) for k, v in o.items()}, {'ウマ2': (True, False)})      # 6番は2番手しか上げていない
        r['corner'][0]['seq'] = [[1, 2], [3], [4], [5], [7, 8], [6]]; self.assertIn('外から進出', so.hirou([r])['ウマ6|26.12.16'])
        r['horses']['2']['chaku'] = 3; self.assertNotIn('ウマ2|26.12.16', so.hirou([r]))
        card = {'5': {'horses': [{'ub': 3, 'name': 'ウマ6', 'past': [{'date': '26.12.16', 'sa': 1.2}]}, {'ub': 4, 'name': 'ウマ6', 'past': [{'date': '26.12.20', 'sa': 1}]}, {'ub': 5, 'name': 'ウマ1', 'past': []}]}}
        self.assertEqual([x[:2] for x in so.gaitou(card, [5], so.hirou([r]))], [(5, 3)]); self.assertIn('★ 5R③ウマ6', '\n'.join(so.shirase(card, [5], so.hirou([r]))))
        self.assertEqual(so.shirase({}, [5], {}), [])
        card['5']['horses'][0]['past'][0]['sa'] = 2.1; self.assertIn('薄い', '\n'.join(so.shirase(card, [5], so.hirou([r]))))
        self.assertEqual([so.chikai(x) for x in (2.0, '2.0', 2.1, None)], [True, True, False, True])
        self.assertIn('1頭中 3着内1・1着1（うち2.0秒以内の負け 0頭中', so.kotae(card, {5: {'horses': {'3': {'chaku': 1, 'nin': 8}}}}, so.hirou([r]))[1])

    def test_狙う所は馬場と前に行く馬の数で決まる(self):
        self.assertEqual(kyou.nerau('川崎', '良', 3)[0], True); self.assertIn('前〜中', kyou.nerau('川崎', '良', 3)[1])
        self.assertEqual([kyou.nerau('川崎', b, n)[0] for b, n in (('良', 2), ('稍重', 5), ('不良', 5), (None, 5))], [False] * 4)
        self.assertIn('外の馬', kyou.nerau('川崎', '重', 1)[1]); self.assertEqual(kyou.nerau('大井', '良', 5), (False, '狙い：前'))
        P = lambda *c: {'past': [{'c1': x, 'n': 11} for x in c]}
        self.assertEqual(kyou.mae_n({'horses': [P(1, 2), P(1, 9), P(), P(2, 2, 3)]}), 2)
        z = {'hs': [{'ub': i + 1, 'x': x, 'fuda': []} for i, x in enumerate((900, 850, 800, 780, 600, 590, 580, 400, 390))]}
        self.assertEqual((kyou.mae_uma(z), kyou.mae_uma(z, True)), ([1, 2, 3, 4], [1, 2, 3, 4, 5]))

    def test_過去走の無い馬の経歴(self):
        import kyou_uma as KU
        L = [{'ven': '東京', 'sur': 'ダ', 'dist': 1600, 'chaku': c, 'n': 16, 'nin': '2'} for c in (1, 5)]
        card = {'1': {'horses': [{'ub': 1, 'name': 'ア', 'past': []}, {'ub': 2, 'name': 'イ', 'past': [1]}, {'ub': 3, 'name': 'ウ', 'past': []}]},
                '2': {'horses': [{'ub': 1, 'name': 'エ', 'past': []}]}}
        o = KU.nashi(card, {'1-ア': {'履歴': L}}, [1, 2])
        self.assertEqual(len(o), 4); self.assertIn('①ア: 東京ダ1600 1着/16頭(2人気) → 東京ダ1600 5着/16頭(2人気)　ダート2走で3着以内1回', o[2])
        self.assertIn('③ウ: 経歴が取れていない', o[3])

    def test_発走した鞍には残さない(self):
        with tempfile.TemporaryDirectory() as D:
            kyou.save(D + '/card.json', {'1': {'start': '11:00', 'horses': [{'ub': 1}]}, '2': {'start': '11:30', 'horses': [{'ub': 1}]}})
            old = kyou.now; kyou.now = lambda: kyou.start_at('20260101', '11:10')
            try: kyou.nerai(['1:1', '2:1', '--date', '20260101', '--ven', '川崎', '--dir', D])
            finally: kyou.now = old
            self.assertEqual(list(kyou.load(D + '/nerai.json')), ['2'])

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


class Ato(unittest.TestCase):
    def test_発走後に作った図だけを挙げる(self):
        t = lambda hm: kyou.start_at('20261225', hm)
        self.assertEqual(kyou.ato([6, 9, 10], {6: t('14:43'), 9: t('16:25'), 10: t('17:00')}, {6: t('16:51'), 9: t('04:00'), 10: t('16:51')}), [6])
        M = {'ato': [6], 'zu': [{'R': 6, 'hit': 1, 'ana': []}, {'R': 9, 'hit': 0, 'ana': [(1, 7, 5)]}]}
        self.assertIn('1鞍中0鞍', kyou.ato_bun(M)); self.assertIn('1頭中1頭が着外', kyou.ato_bun(M))
        self.assertEqual(kyou.ato_bun({'ato': [], 'zu': []}), '')


class Kyusha(unittest.TestCase):
    def test_頼まれた厩舎だけを期限まで挙げる(self):
        w = {'場': '大井', 'まで': '20261231', '厩舎': ['松浦裕之', '朝倉実']}
        c = {'1': {'horses': [{'ub': 7, 'name': 'ア', 'tr': '松浦裕'}, {'ub': 8, 'name': 'イ', 'tr': '松浦聡'}]}}
        o = kyou.kyusha(c, '20261228', '大井', w)
        self.assertEqual(o[-2:], ['- 松浦裕之: 1R⑦ア', '- 朝倉実: なし'])
        self.assertEqual(kyou.kyusha(c, '20270101', '大井', w), []); self.assertEqual(kyou.kyusha(c, '20261228', '浦和', w), [])


class Maru(unittest.TestCase):
    def test_oi(self):
        h = lambda u, *f: {'ub': u, 'fuda': list(f)}
        a = {'hs': [h(1, '終い1位'), h(2), h(3, '終い3位'), h(4, '終い2位')]}
        self.assertEqual(kyou.oi_uma(a, {'hs': []}), ([4], [1]))


class Uma(unittest.TestCase):
    H = ('<h2>アウストロ</h2><td>2025/01/30</td><td>名古屋</td><td>11</td><td>梅見月杯 オープン</td><td>[</td><a>過去映像</a><td>]</td><td>ダ1500</td><td>良</td><td>小雪</td>'
         '<td>10</td><td>1</td><td>1/12</td><td>1:33.7</td><td>0.4</td><td>37.8</td><td>528</td><td>秋元耕</td><td>57.0</td><td>小澤宏</td>'
         '<td>2024/06/18</td><td>Ｊ中山</td><td>5</td><td>３歳未勝利</td><td>芝1600</td><td>良</td><td>曇</td><td>1</td><td>2</td><td>3/16</td><td>1:35.0</td>'
         '<i>■</i><td>戦績</td><td>生涯</td><td>合計</td><td>1</td><td>0</td><td>1</td><td>0</td><td>2</td>'
         '<i>■</i><td>競馬場別戦績</td><td>着別回数</td><td>1着</td><td>中山</td><td>0</td><td>0</td><td>1</td><td>0</td><td>1</td><td>名古屋</td><td>1</td><td>0</td><td>0</td><td>0</td><td>1</td>'
         '<i>■</i><td>回り別戦績</td><td>右回り</td><td>1</td><td>0</td><td>1</td><td>0</td><td>2</td><td>左回り</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><i>■</i>')

    def test_yomu(self):
        import kyou_uma as U
        z = U.yomu(self.H)
        self.assertEqual(z['回り別'], {'右回り': [1, 0, 1, 0, 2], '左回り': [0] * 5})
        self.assertEqual(z['競馬場別'], {'中山': [0, 0, 1, 0, 1], '名古屋': [1, 0, 0, 0, 1]})
        self.assertEqual(z['合計'], [1, 0, 1, 0, 2])
        self.assertEqual([(x['ven'], x['sur'], x['dist'], x['chaku'], x['n']) for x in z['履歴']], [('名古屋', 'ダ', 1500, 1, 12), ('中山', '芝', 1600, 3, 16)])
        self.assertEqual([U.mawari(*x) for x in (('浦和', 1400), ('大井', 1200), ('大井', 1650), ('川崎', 900))], list('左右左左'))

    def test_futatsu(self):
        old = kyou.kaisai; kyou.kaisai = lambda d: {'浦和': 'A', '大井': 'B'}
        try:
            with self.assertRaises(kyou.Futatsu): kyou.pick(['--date', '20261224'], False)
            self.assertEqual(kyou.pick(['--date', '20261224', '--ven', '大井'], False), ('20261224', '大井', 'B'))
        finally:
            kyou.kaisai = old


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
