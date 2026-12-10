import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import brk20fill as F  # noqa: E402

H = F.H


class TestFill(unittest.TestCase):
    def series(self, n=800, seed=1):
        r = random.Random(seed); c = [1.0]
        for _ in range(n - 1):
            c.append(c[-1] * (1 + r.gauss(0, 0.01)))
        h = [x * 1.005 for x in c]; l = [x * 0.995 for x in c]; qv = [r.uniform(1e5, 2e5) for _ in c]
        oi = [1e6 * (1 + i / n) for i in range(n)]; tk = [1.0] * n; tp = [1.5] * n; fh = [0.0001] * n
        return c, h, l, qv, oi, tk, tp, fh

    def test_features_definitions(self):
        c, h, l, qv, oi, tk, tp, fh = self.series()
        f = F.features(c, h, l, qv, oi, tk, tp, fh)
        self.assertAlmostEqual(f['p7'], c[-1] / c[-169] - 1)
        self.assertAlmostEqual(f['oi3'], oi[-1] / oi[-73] - 1)
        self.assertAlmostEqual(f['taker3'], 1.0)
        self.assertAlmostEqual(f['top3'], 0.0)
        self.assertAlmostEqual(f['fund3'], 1.0)
        self.assertAlmostEqual(f['oi_flat'], f['oi3'] - abs(c[-1] / c[-73] - 1))
        self.assertIsNone(F.features(c[:500], h[:500], l[:500], qv[:500], oi[:500], tk[:500], tp[:500], fh[:500]))

    def test_score_and_missing(self):
        c, h, l, qv, oi, tk, tp, fh = self.series()
        f = F.features(c, h, l, qv, oi, tk, tp, fh)
        self.assertIsInstance(F.score(f), float)
        f2 = dict(f, oi3=float('nan'))
        self.assertIsNone(F.score(f2))
        # рост OI при стоящей цене поднимает счёт (вес oi3 > 0)
        self.assertGreater(F.score(dict(f, oi3=f['oi3'] + 0.5, oi_flat=f['oi_flat'])), F.score(f))

    def test_position_rules(self):
        pos = {'entry': 100.0, 'stop': 80.0, 'best': 100.0, 'entry_t': 0, 'notional': 100.0}
        self.assertEqual(F.step_position(pos, (0, 100, 110, 95, 108)), (False, None, None))
        self.assertEqual(pos['best'], 108)
        done, px, why = F.step_position(pos, (H, 108, 109, 90, 91))   # 91 < 108·0.85 = 91.8 → трейлинг
        self.assertTrue(done); self.assertEqual(why, 'trail'); self.assertEqual(px, 91)
        pos = {'entry': 100.0, 'stop': 80.0, 'best': 100.0, 'entry_t': 0}
        self.assertEqual(F.step_position(pos, (0, 100, 101, 79, 100))[2], 'stop')
        pos = {'entry': 100.0, 'stop': 80.0, 'best': 100.0, 'entry_t': 0}
        self.assertEqual(F.step_position(pos, (71 * H, 100, 101, 99, 100))[2], 'time')

    def test_tight_trail_after_30pct(self):
        pos = {'entry': 100.0, 'stop': 80.0, 'best': 100.0, 'entry_t': 0}
        self.assertFalse(F.step_position(pos, (0, 100, 135, 100, 132))[0])        # лучший +32% -> трейл 7%
        done, px, why = F.step_position(pos, (H, 132, 133, 120, 122))           # 122 < 132·0.93 = 122.76
        self.assertTrue(done); self.assertEqual(why, 'trail')
        pos = {'entry': 100.0, 'stop': 80.0, 'best': 100.0, 'entry_t': 0}
        self.assertFalse(F.step_position(pos, (0, 100, 126, 100, 125))[0])        # +25% -> ещё 15%
        self.assertFalse(F.step_position(pos, (H, 125, 126, 115, 116))[0])        # 116 > 125·0.85 = 106.25

    def test_size(self):
        self.assertAlmostEqual(F.size(500, 100, 75), 500 * 0.02 / 0.25)
        self.assertAlmostEqual(F.size(500, 100, 99.99), 500 * 20)
        self.assertEqual(F.size(500, 100, 101), 0.0)


if __name__ == '__main__':
    unittest.main()
