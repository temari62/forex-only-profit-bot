import unittest
import pandas as pd
import numpy as np
import sys
import os

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.trend_engine import TrendEngine
from src.risk_engine import RiskEngine

class MockConfig:
    ATR_LENGTH = 13
    EFFICIENCY_WINDOW = 20
    ADAPTATION_STRENGTH = 0.5
    ATR_BASELINE = 100
    QUALITY_INFLUENCE = 0.4
    QUALITY_CURVE_POWER = 1.5
    ASYMMETRIC_BANDS_STRENGTH = 0.5
    ASYMMETRIC_BANDS_ENABLED = True
    EFFICIENCY_WEIGHTED_ATR_ENABLED = True
    TQI_WEIGHTS = {
        "efficiency": 0.35,
        "volatility": 0.20,
        "structure": 0.25,
        "momentum_persistence": 0.20,
    }
    STRUCTURE_WINDOW = 20
    MOMENTUM_PERSISTENCE_BARS = 10
    
    SESSION_FILTER_ENABLED = True
    SESSION_START_HOUR = 7
    SESSION_END_HOUR = 16
    DAILY_MAX_LOSS_PERCENT = 0.02
    MAX_CONSECUTIVE_LOSSES = 5
    SYMBOL = "XAUUSD"
    MAX_SPREAD_PIPS = 3.0

class MockAccountInfo:
    balance = 10000.0
    equity = 10000.0

class MockMT5Connector:
    def __init__(self):
        self.connected = True
    def ensure_connected(self):
        return self.connected
    def get_account_info(self):
        return MockAccountInfo()
    def get_open_positions(self, symbol):
        return []

class TestPRDGaps(unittest.TestCase):
    def setUp(self):
        self.config = MockConfig()
        self.trend = TrendEngine(self.config)
        self.mt5 = MockMT5Connector()
        self.risk_engine = RiskEngine(self.config, self.mt5)

    def test_spread_filter(self):
        res = self.risk_engine.check_spread_filter(2.0)
        self.assertTrue(res)
        res = self.risk_engine.check_spread_filter(4.0)
        self.assertFalse(res)

    def test_trend_engine_output(self):
        closes = np.arange(100, 160, dtype=float)
        opens = closes - 0.5
        highs = closes + 0.5
        lows = closes - 0.5
        df = pd.DataFrame({'open': opens, 'high': highs, 'low': lows, 'close': closes, 'time': pd.date_range(start='2026-01-01', periods=60, freq='5min')})
        
        res = self.trend.analyze_trend(df)
        self.assertIn('direction', res)
        self.assertIn('strength', res)
        self.assertTrue(0.0 <= res['strength'] <= 100.0)

if __name__ == '__main__':
    unittest.main()
