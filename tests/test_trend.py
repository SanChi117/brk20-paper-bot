import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import brk20v12 as B  # noqa: E402

H = 3600 * 1000
DAY = 24 * H


class TestDayTrend(unittest.TestCase):
    def test_sign(self):
        up = [100 + i for i in range(80)]
        dn = [200 - i for i in range(80)]
        self.assertEqual(B.day_trend_of(up), 1)
        self.assertEqual(B.day_trend_of(dn), -1)
        self.assertEqual(B.day_trend_of(up[:30]), 0)      # мало истории → не отсеиваем

    def test_uses_only_closed_days_before_bar(self):
        # 80 дней роста, затем «сегодняшний» день обвала — он не должен влиять на сигнал внутри этого дня
        js = [[i * DAY, 0, 0, 0, str(100 + i)] for i in range(80)] + [[80 * DAY, 0, 0, 0, '1']]
        old = B._get
        B._get = lambda path, params, timeout=15: js
        try:
            self.assertEqual(B.day_trend('XUSDT', 80 * DAY + 5 * H), 1)
        finally:
            B._get = old

    def test_slot9_module_separate_from_slot3(self):
        code = ('import brk20v12t as T, brk20v12 as B; '
                'assert B.TREND_FILTER and B.SLOT.tag == "slot9" and B.SLOT.STATE_F.endswith("state_slot9.json"); '
                'assert B.ENGINE == "v1.2-trend-1"; print("ok")')
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
        out = subprocess.run([sys.executable, '-c', code], cwd=root, capture_output=True, text=True)
        self.assertIn('ok', out.stdout, out.stderr)
        self.assertFalse(B.TREND_FILTER)                  # слот 3 по умолчанию без фильтра
        self.assertEqual(B.SLOT.tag, 'slot3')


if __name__ == '__main__':
    unittest.main()


class TestEase(unittest.TestCase):
    """Лёгкость пробоя (слот 10) — сверка с прямым расчётом по определению p2/mood.py (G2)."""

    def _series(self, n=1700, seed=3):
        import random
        rnd = random.Random(seed); c = [100.0]; qv = []; tb = []
        for _ in range(n):
            f = rnd.gauss(0, 0.1); q = rnd.uniform(1e6, 3e6)
            qv.append(q); tb.append(q * (0.5 + f / 2)); c.append(c[-1] * (1 + rnd.gauss(0, 0.01) + f * 0.004))
        S = type('S', (), {})(); S.c = c[1:]; S.qv = qv; S.tb = tb
        return S

    def test_sign_and_scale(self):
        S = self._series()
        a = B.ease_at(S, len(S.c) - 1, 1); b = B.ease_at(S, len(S.c) - 1, -1)
        self.assertTrue(a == a); self.assertAlmostEqual(a, -b)
        self.assertLess(abs(a), 10)

    def test_matches_definition(self):
        import math
        S = self._series(); i = len(S.c) - 1; win = 720
        def R6(j): return S.c[j] / S.c[j - 6] - 1
        def F6(j):
            past = S.qv[j - 168:j]; qm = sum(past) / len(past)
            return sum(2 * S.tb[k] - S.qv[k] for k in range(j - 5, j + 1)) / (qm * 6)
        def res(j):
            xs = [(F6(k), R6(k)) for k in range(j - win, j)]
            m = len(xs); ma = sum(x for x, _ in xs) / m; mb = sum(y for _, y in xs) / m
            beta = (sum(x * y for x, y in xs) / m - ma * mb) / (sum(x * x for x, _ in xs) / m - ma * ma)
            return R6(j) - (mb - beta * ma + beta * F6(j))
        r_i = res(i)
        full = [res(j) for j in range(i - win, i)]
        mu = sum(full) / len(full); sd = math.sqrt(sum((x - mu) ** 2 for x in full) / (len(full) - 1))
        self.assertAlmostEqual(B.ease_at(S, i, 1), r_i / sd, places=9)

    def test_slot10_module(self):
        code = ('import brk20v12s as T, brk20v12 as B; '
                'assert B.EASE_MAX == 1.07 and not B.TREND_FILTER and B.SLOT.tag == "slot10"; '
                'assert B.SLOT.STATE_F.endswith("state_slot10.json") and B.ENGINE == "v1.2-strength-1"; print("ok")')
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
        out = subprocess.run([sys.executable, '-c', code], cwd=root, capture_output=True, text=True)
        self.assertIn('ok', out.stdout, out.stderr)
        self.assertIsNone(B.EASE_MAX)
