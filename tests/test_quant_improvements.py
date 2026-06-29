import unittest
import pandas as pd
import numpy as np
import sys
import os
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.probability_engine import ProbabilityEngine
from src.risk_engine import RiskEngine

class MockConfig:
    ATR_LENGTH = 13
    EFFICIENCY_WINDOW = 20
    SYMBOL = "XAUUSD"
    DISABLED_SESSIONS = []
    MIN_CONFIDENCE_SCORE = 55.0
    CONSECUTIVE_LOSS_COOLDOWN_3 = 30
    CONSECUTIVE_LOSS_COOLDOWN_5 = 60
    SL_ATR_MULTIPLIER = 1.2
    MAX_SL_ATR_MULTIPLIER = 4
    MAX_SL_PIPS = 50
    MAX_TP_PIPS = 30
    RISK_PER_TRADE_PERCENT = 0.005
    SESSION_FILTER_ENABLED = True
    SESSION_START_HOUR = 7
    SESSION_END_HOUR = 16

class TestQuantImprovements(unittest.TestCase):
    def setUp(self):
        self.config = MockConfig()
        self.pe = ProbabilityEngine(self.config)
        self.re = RiskEngine(self.config, None)

    def test_setup_score_AAA(self):
        np.random.seed(42)
        closes = np.cumsum(np.abs(np.random.normal(1.0, 0.1, 150))) + 100.0
        highs = closes + 0.2
        lows = closes - 0.2
        df = pd.DataFrame({'high': highs, 'low': lows, 'close': closes, 'open': closes - 0.1})
        
        # Test baseline setup score without age penalty
        res_baseline = self.pe.generate_setup_score(df, 90.0, 0.9, "BUY", trend_age=10)
        self.assertIn("score", res_baseline)
        self.assertIn("category", res_baseline)
        self.assertIn("risk_pct", res_baseline)

        # Test setup score with trend age penalty (age=35, so 10 bars over 25 max = 10 points penalty)
        res_penalty = self.pe.generate_setup_score(df, 90.0, 0.9, "BUY", trend_age=35)
        self.assertAlmostEqual(res_baseline["score"] - res_penalty["score"], 10.0)

    def test_continuous_risk_sizing(self):
        np.random.seed(42)
        closes = np.cumsum(np.abs(np.random.normal(1.0, 0.1, 150))) + 100.0
        highs = closes + 0.2
        lows = closes - 0.2
        df = pd.DataFrame({'high': highs, 'low': lows, 'close': closes, 'open': closes - 0.1})

        # Score >= 90 should cap risk_pct at 0.50% (0.0050)
        res_high = self.pe.generate_setup_score(df, 95.0, 0.95, "BUY")
        self.assertAlmostEqual(res_high["risk_pct"], 0.0050)

    def test_take_profit_capping_V4(self):
        # Stop loss & take profit capping tests
        sl, tp = self.re.calculate_sl_tp("XAUUSD", 1, 2000.0, 5.0)
        # sl_dist = min(5.0 * 1.2, 5.0 * 4) = 6.0
        # capped by max_sl_pips = 50 -> 5.0
        # sl = 2000.0 - 5.0 = 1995.0
        self.assertEqual(sl, 1995.0)
        # tp_dist = 2 * 5.0 = 10.0
        # capped by max_tp_pips = 30 -> 3.0
        # tp = 2000.0 + 3.0 = 2003.0
        self.assertEqual(tp, 2003.0)

    @patch('src.risk_engine.datetime')
    def test_session_splits(self, mock_datetime):
        # Mock datetime to return 9:00 UTC (LONDON session)
        mock_datetime.now.return_value = datetime(2026, 6, 28, 9, 0, tzinfo=timezone.utc)
        
        # Test default is allowed
        self.config.DISABLED_SESSIONS = []
        self.assertTrue(self.re.check_session_filter())
        
        # Test disabled LONDON blocks it
        self.config.DISABLED_SESSIONS = ['LONDON']
        self.assertFalse(self.re.check_session_filter())

    def test_cooldown_trend_confluence(self):
        # Mock active trend to bypass cooldown
        # Create dummy deals with consecutive losses
        mock_deal = MagicMock()
        mock_deal.magic = 123456
        mock_deal.entry = 1
        mock_deal.profit = -10.0
        mock_deal.commission = 0.0
        mock_deal.swap = 0.0
        mock_deal.time = 100000
        
        self.re._cached_deals_7d = [mock_deal, mock_deal, mock_deal]
        
        # Active trend should bypass cooldown
        self.assertTrue(self.re.check_consecutive_loss_cooldown("BUY"))
        self.assertTrue(self.re.check_consecutive_loss_cooldown("SELL"))
        
        # NO TREND should block trading (returns False)
        with patch('MetaTrader5.symbol_info_tick') as mock_tick:
            mock_tick.return_value = MagicMock(time=100000 + 10)  # Only 10s elapsed
            self.assertFalse(self.re.check_consecutive_loss_cooldown("NO TREND"))

if __name__ == '__main__':
    unittest.main()
