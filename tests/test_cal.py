import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import brk20cal as C

DAY = 86400


class TestCal(unittest.TestCase):
    def test_unlock_events_window_and_share(self):
        today = 100 * DAY
        detail = {'documentedData': {'data': [{'data': [{'timestamp': today - 5 * DAY, 'unlocked': 1000}]}]},
                  'metadata': {'events': [
                      {'unlockType': 'cliff', 'timestamp': today + 3 * DAY, 'noOfTokens': [50], 'category': 'insiders'},
                      {'unlockType': 'cliff', 'timestamp': today + 5 * DAY, 'noOfTokens': [5]},
                      {'unlockType': 'cliff', 'timestamp': today + 40 * DAY, 'noOfTokens': [500]},
                      {'unlockType': 'linear', 'timestamp': today + 2 * DAY, 'noOfTokens': [500]}]}}
        ev = C.unlock_events(detail, today)
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0][0], today + 3 * DAY)
        self.assertAlmostEqual(ev[0][1], 0.05)
        self.assertTrue(ev[0][3])

    def test_binance_futures_events(self):
        now = 1_800_000_000_000
        info = {'symbols': [
            {'symbol': 'NEWUSDT', 'quoteAsset': 'USDT', 'contractType': 'PERPETUAL', 'status': 'PENDING_TRADING', 'onboardDate': now + 3600e3, 'deliveryDate': 4133404800000},
            {'symbol': 'OLDUSDT', 'quoteAsset': 'USDT', 'contractType': 'PERPETUAL', 'status': 'TRADING', 'onboardDate': now - 1e10, 'deliveryDate': now + 86400e3},
            {'symbol': 'BTCUSDT', 'quoteAsset': 'USDT', 'contractType': 'PERPETUAL', 'status': 'TRADING', 'onboardDate': now - 1e10, 'deliveryDate': 4133404800000},
            {'symbol': 'NVDAUSDT', 'quoteAsset': 'USDT', 'contractType': 'PERPETUAL', 'underlyingType': 'EQUITY', 'status': 'PENDING_TRADING', 'onboardDate': now + 1}]}
        ev = C.binance_futures_events(info, now)
        self.assertEqual(sorted((e['type'], e['sym']) for e in ev), [('delisting', 'OLDUSDT'), ('listing', 'NEWUSDT')])

    def test_macro_and_rss(self):
        rows = [{'title': 'CPI m/m', 'country': 'USD', 'date': '2026-12-30T08:30:00-05:00', 'impact': 'High', 'forecast': '0.3%', 'previous': '0.2%'},
                {'title': 'Holiday', 'country': 'USD', 'date': '2026-12-31T08:30:00-05:00', 'impact': 'Holiday'},
                {'title': 'GDP', 'country': 'EUR', 'date': '2026-12-30T08:30:00-05:00', 'impact': 'High'}]
        m = C.macro_events(rows)
        self.assertEqual(len(m), 1); self.assertEqual(m[0]['impact'], 'high')
        xml = b'<rss><channel><title>X</title><item><title>Bitcoin rises</title><link>https://a.b/1</link><pubDate>Tue, 29 Dec 2026 10:00:00 GMT</pubDate><description>long text</description></item></channel></rss>'
        r = C.parse_rss('Src', xml)
        self.assertEqual(r[0]['title'], 'Bitcoin rises'); self.assertNotIn('description', r[0])


if __name__ == '__main__':
    unittest.main()
