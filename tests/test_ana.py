import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import brk20ana as A

H = 3600
TK = {'BTC', 'ETH', 'SOL', 'PEPE', 'TAO', 'OP'}


class TestAna(unittest.TestCase):
    def test_parse_idea(self):
        self.assertEqual(A.parse_idea('Solana breakout incoming, going long', TK), ('SOL', 1))
        self.assertEqual(A.parse_idea('$TAO looks bearish, shorting here', TK), ('TAO', -1))
        self.assertIsNone(A.parse_idea('BTC and ETH both pumping', TK))        # две монеты
        self.assertIsNone(A.parse_idea('SOL: bull or bear?', TK))              # направление неоднозначно
        self.assertIsNone(A.parse_idea('OP ed: markets pump', TK))             # неоднозначный тикер
        self.assertIsNone(A.parse_idea('Weekly discussion thread', TK))

    def test_hl_sym_and_traders(self):
        pp = {'BTCUSDT', '1000PEPEUSDT'}
        self.assertEqual(A.hl_sym('BTC', pp), 'BTCUSDT'); self.assertEqual(A.hl_sym('kPEPE', pp), '1000PEPEUSDT')
        self.assertIsNone(A.hl_sym('XYZ', pp))
        rows = [{'ethAddress': 'a', 'accountValue': '200000', 'windowPerformances': [['week', {'roi': '0.01'}], ['month', {'pnl': '10', 'roi': '0.2'}], ['allTime', {'pnl': '5'}]]},
                {'ethAddress': 'b', 'accountValue': '50000', 'windowPerformances': [['week', {'roi': '0.01'}], ['month', {'pnl': '10', 'roi': '0.9'}], ['allTime', {'pnl': '5'}]]},
                {'ethAddress': 'c', 'accountValue': '900000', 'windowPerformances': [['week', {'roi': '0.0'}], ['month', {'pnl': '-1', 'roi': '-0.1'}], ['allTime', {'pnl': '5'}]]}]
        self.assertEqual(A.pick_traders(rows), ['a'])

    def test_evaluate(self):
        t0 = 1000 * H + 120
        h0 = 1001 * H
        kl = {h0 + i * H: (100.0, 100.0 + i) for i in range(80)}
        btc = {h0 + i * H: (50.0, 50.0) for i in range(80)}
        r = A.evaluate(kl, btc, t0, 1)
        self.assertAlmostEqual(r[4][0], 0.03); self.assertAlmostEqual(r[24][1], 0.23)
        r2 = A.evaluate(kl, btc, t0, -1); self.assertAlmostEqual(r2[72][0], -0.71)
        self.assertEqual(A.evaluate({}, btc, t0, 1), {})

    def test_analyse_verdict(self):
        ideas = [{'src': 'X', 'side': 1, 't': i * H, 'btc_trend': 1, 'res': {'24': (0.02 + (i % 3) * 0.001, 0.01 + (i % 3) * 0.001)}} for i in range(40)]
        a = A.analyse(ideas, 24)
        src = a['sources'][0]
        self.assertEqual(src['key'], 'X'); self.assertEqual(src['level'], 'ok'); self.assertEqual(src['n'], 40)
        self.assertEqual(A.verdict({'n': 10}, {}, {})[1], 'wait')


if __name__ == '__main__':
    unittest.main()
