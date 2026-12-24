import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import brk20unlock as U  # noqa: E402

DAY = U.DAY


def detail(day0):
    # две категории: инвесторы (линейно до дня 10, потом скачок 100 в день 20) и комьюнити
    inv = [{'timestamp': day0 + i * DAY, 'unlocked': 1000 + (100 if i >= 20 else 0)} for i in range(30)]
    com = [{'timestamp': day0 + i * DAY, 'unlocked': 500.0} for i in range(30)]
    return {'name': 'X', 'documentedData': {'data': [{'label': 'Investors', 'data': inv}, {'label': 'Community', 'data': com}]},
            'metadata': {'events': [
                {'timestamp': day0 + 20 * DAY + 3600, 'noOfTokens': [100], 'category': 'privateSale', 'unlockType': 'cliff'},
                {'timestamp': day0 + 25 * DAY, 'noOfTokens': [10], 'category': 'farming', 'unlockType': 'linear'}]}}


class TestUnlock(unittest.TestCase):
    def test_circulating_before(self):
        d0 = 1_700_000_000 // DAY * DAY; d = detail(d0)
        self.assertEqual(U.circulating_before(d, d0 + 20 * DAY), 1500.0)       # день до скачка
        self.assertEqual(U.circulating_before(d, d0 + 22 * DAY), 1600.0)

    def test_upcoming_exactly_7_days(self):
        d0 = 1_700_000_000 // DAY * DAY; d = detail(d0); day = d0 + 20 * DAY
        r = U.upcoming(d, day - 7 * DAY)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0][0], day); self.assertAlmostEqual(r[0][1], 100 / 1500); self.assertTrue(r[0][3])
        self.assertEqual(U.upcoming(d, day - 6 * DAY), [])                    # не 7 дней — не берём
        self.assertEqual(U.upcoming(d, day - 7 * DAY, share_min=0.1), [])     # 6.7% < 10%

    def test_linear_events_ignored(self):
        d0 = 1_700_000_000 // DAY * DAY
        self.assertNotIn(d0 + 25 * DAY, U.cliff_days(detail(d0)))

    def test_short_stop_and_pnl(self):
        pos = {'entry': 100.0, 'stop': 125.0, 'notional': 80.0}
        self.assertEqual(U.step_short(pos, (0, 100, 120, 95, 110)), (False, None, None))
        self.assertEqual(U.step_short(pos, (0, 110, 126, 105, 120)), (True, 125.0, 'stop'))
        self.assertAlmostEqual(U.pnl_of(pos, 90.0), 80 * (0.10 - 0.002))
        self.assertAlmostEqual(U.size(1000), 80.0)


if __name__ == '__main__':
    unittest.main()
