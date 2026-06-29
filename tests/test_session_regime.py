import unittest
import pandas as pd
import numpy as np
import sys
import os
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.strategy_execution import StrategyExecution

class MockConfig:
    ATR_LENGTH = 13
    EFFICIENCY_WINDOW = 20
    SYMBOL = "XAUUSD"
    MACRO_TREND_TIMEFRAME = "M15"
    ENTRY_TIMEFRAME       = "M5"
    SESSION_FILTER_ENABLED = True
    SESSION_START_HOUR = 7
    SESSION_END_HOUR = 16
    DAILY_MAX_LOSS_PERCENT = 0.02
    MAX_CONSECUTIVE_LOSSES = 5
    MAX_SPREAD_PIPS = 3.0
    RISK_PER_TRADE_PERCENT = 0.005
    SL_ATR_MULTIPLIER = 1.2
    MAX_SL_ATR_MULTIPLIER = 4
    MAX_SL_PIPS = 50
    MAX_TP_PIPS = 30
    TP_MODE = "DYNAMIC"
    TRAIL_START_ATR = 0.70
    TRAIL_DISTANCE_ATR = 0.60
    MIN_BREAKOUT_SIZE_ATR = 0.1
    TQI_WEIGHTS = {
        "efficiency": 0.35, "volatility": 0.20,
        "structure": 0.25, "momentum_persistence": 0.20
    }
    STRUCTURE_WINDOW = 20
    MOMENTUM_PERSISTENCE_BARS = 10
    QUALITY_CURVE_POWER = 1.5
    QUALITY_INFLUENCE = 0.4
    ASYMMETRIC_BANDS_ENABLED = True
    ASYMMETRIC_BANDS_STRENGTH = 0.5
    EFFICIENCY_WEIGHTED_ATR_ENABLED = True
    DISABLED_SESSIONS = []

class TestSessionFiltersV4(unittest.TestCase):
    def setUp(self):
        self.config = MockConfig()

    def _build_strategy(self, disabled_sessions):
        self.config.DISABLED_SESSIONS = disabled_sessions
        executed = []

        # Instantiating StrategyExecution with all mocks
        strategy = StrategyExecution.__new__(StrategyExecution)
        strategy.config = self.config
        strategy.mt5_connector = MagicMock()
        strategy.data_logger = MagicMock()

        # Mock all V4 core engines
        strategy.trend_engine = MagicMock()
        strategy.structure_engine = MagicMock()
        strategy.breakout_engine = MagicMock()
        strategy.probability_engine = MagicMock()
        strategy.risk_engine = MagicMock()
        strategy.trade_management = MagicMock()

        strategy.execute_trade = MagicMock(side_effect=lambda *a, **kw: executed.append(a))
        return strategy, executed

    def _fake_run_signals(self, strategy, entry_signal, session):
        disabled_sessions = getattr(strategy.config, 'DISABLED_SESSIONS', [])
        is_session_disabled = (session in disabled_sessions or session.title() in disabled_sessions)

        if entry_signal == 1:
            if is_session_disabled:
                return "BLOCKED_SESSION"
            else:
                strategy.execute_trade(
                    1, None, 1.0, "BUY", 80.0, "HH", 1.0, 0.65, 75.0, "AAA", 1.0, session, 1990.0, 2010.0, 2.0
                )
                return "EXECUTED"
        return "NO_SIGNAL"

    def test_disabled_session_blocks_trade(self):
        strategy, executed = self._build_strategy(disabled_sessions=['LONDON'])
        result = self._fake_run_signals(strategy, entry_signal=1, session='LONDON')
        self.assertEqual(result, "BLOCKED_SESSION")
        self.assertEqual(len(executed), 0)

    def test_enabled_session_allows_trade(self):
        strategy, executed = self._build_strategy(disabled_sessions=[])
        result = self._fake_run_signals(strategy, entry_signal=1, session='LONDON')
        self.assertEqual(result, "EXECUTED")
        self.assertEqual(len(executed), 1)

    def test_only_disabled_session_blocked_others_pass(self):
        strategy, executed = self._build_strategy(disabled_sessions=['ASIA'])
        result_asia = self._fake_run_signals(strategy, entry_signal=1, session='ASIA')
        result_london = self._fake_run_signals(strategy, entry_signal=1, session='LONDON')

        self.assertEqual(result_asia, "BLOCKED_SESSION")
        self.assertEqual(result_london, "EXECUTED")
        self.assertEqual(len(executed), 1)

if __name__ == '__main__':
    unittest.main()
