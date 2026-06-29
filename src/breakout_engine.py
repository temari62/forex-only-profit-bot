import pandas as pd
import numpy as np
from typing import Dict

class BreakoutEngine:
    def __init__(self, config):
        self.config = config

    def validate_breakout(self, df: pd.DataFrame, support: float, resistance: float, atr: float) -> Dict:
        """
        Validates breakout on the last completed candle (iloc[-2]).
        Never enters during an unfinished candle (iloc[-1]).
        Enforces crossing conditions to avoid chasing stale signals.
        """
        if len(df) < 5 or support is None or resistance is None or atr <= 0:
            return {
                "is_valid": False,
                "breakout_type": "NONE",
                "breakout_size": 0.0,
                "is_fake": False,
                "level": None
            }

        # Check last completed candle (index -2) and previous candle (index -3)
        idx = -2 if len(df) >= 2 else -1
        prev_idx = idx - 1
        
        close_val = float(df['close'].iloc[idx])
        prev_close_val = float(df['close'].iloc[prev_idx])
        high_val = float(df['high'].iloc[idx])
        low_val = float(df['low'].iloc[idx])
        
        min_breakout_atr = getattr(self.config, 'MIN_BREAKOUT_SIZE_ATR', 0.1)
        min_size = min_breakout_atr * atr

        is_valid = False
        breakout_type = "NONE"
        breakout_size = 0.0
        is_fake = False
        level = None

        # 1. Bullish breakout checks (close crossed above resistance)
        if close_val > resistance and prev_close_val <= resistance:
            breakout_size = close_val - resistance
            level = resistance
            if breakout_size >= min_size:
                is_valid = True
                breakout_type = "BUY_BREAKOUT"
            else:
                is_fake = True
                breakout_type = "FAKE_BREAKOUT"
        # 2. Bearish breakout checks (close crossed below support)
        elif close_val < support and prev_close_val >= support:
            breakout_size = support - close_val
            level = support
            if breakout_size >= min_size:
                is_valid = True
                breakout_type = "SELL_BREAKOUT"
            else:
                is_fake = True
                breakout_type = "FAKE_BREAKOUT"
        # 3. Check for fake breakout wicks (wick broke structure but close failed to cross)
        else:
            # Only classify as fake breakout if it was the first wick crossing
            prev_high_val = float(df['high'].iloc[prev_idx])
            prev_low_val = float(df['low'].iloc[prev_idx])
            
            if high_val > resistance and prev_high_val <= resistance and close_val <= resistance:
                is_fake = True
                breakout_type = "FAKE_BREAKOUT"
                breakout_size = high_val - resistance
                level = resistance
            elif low_val < support and prev_low_val >= support and close_val >= support:
                is_fake = True
                breakout_type = "FAKE_BREAKOUT"
                breakout_size = support - low_val
                level = support

        return {
            "is_valid": is_valid,
            "breakout_type": breakout_type,
            "breakout_size": float(breakout_size),
            "is_fake": is_fake,
            "level": level
        }
