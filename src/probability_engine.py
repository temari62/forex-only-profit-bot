import numpy as np
import pandas as pd
from typing import Dict

class ProbabilityEngine:
    def __init__(self, config):
        self.config = config

    def calculate_raw_breakout_probabilities(self, df: pd.DataFrame) -> Dict[str, float]:
        """
        Preserves the statistical breakout probability logic from SATS V2.
        Given a historical DataFrame of OHLCV bars, returns new_high_prob and new_low_prob
        based on the preceding candle's close direction.
        """
        if df is None or len(df) < 50:
            return {"new_high_prob": 0.5, "new_low_prob": 0.5}

        # Determine candle directions
        direction = np.where(df['close'] > df['open'], 1, np.where(df['close'] < df['open'], -1, 0))
        prev_direction = pd.Series(direction).shift(1)

        high = df['high']
        low = df['low']
        prev_high = df['high'].shift(1)
        prev_low = df['low'].shift(1)

        new_high = (high > prev_high).astype(int)
        new_low = (low < prev_low).astype(int)

        calc_df = pd.DataFrame({
            'prev_dir': prev_direction,
            'new_high': new_high,
            'new_low': new_low
        }).dropna()

        # Find the direction of the last completed candle (index -2)
        last_completed_idx = -2 if len(df) >= 2 else -1
        # The direction of that completed candle is what decides the stats for the next one
        last_dir = direction[last_completed_idx]

        subset = calc_df[calc_df['prev_dir'] == last_dir]
        if len(subset) > 0:
            p_new_high = float(subset['new_high'].mean())
            p_new_low = float(subset['new_low'].mean())
        else:
            p_new_high = 0.5
            p_new_low = 0.5

        return {
            "new_high_prob": p_new_high,
            "new_low_prob": p_new_low
        }


    def generate_setup_score(self, df: pd.DataFrame, trend_strength: float, structure_quality: float, direction: str, trend_age: int = 0) -> Dict:
        """
        Generates Setup Score (0-100) and Category (AAA+, AAA, AA, A, Reject).
        Scales risk percentage smoothly for continuous scores >= 60.0.
        """
        if len(df) < 100:
            return {
                "score": 0.0,
                "category": "Reject",
                "risk_pct": 0.0,
                "risk_multiplier": 0.0,
                "breakout_prob": 0.5,
                "atr_score": 0.5
            }

        # 1. Statistical Breakout Probability
        probs = self.calculate_raw_breakout_probabilities(df)
        if direction == "BUY":
            breakout_prob = probs.get("new_high_prob", 0.5)
        elif direction == "SELL":
            breakout_prob = probs.get("new_low_prob", 0.5)
        else:
            breakout_prob = 0.5

        # 2. ATR Environment check
        atr13 = df['high'].rolling(window=13).mean() - df['low'].rolling(window=13).mean()
        atr100 = df['high'].rolling(window=100).mean() - df['low'].rolling(window=100).mean()
        
        last_atr13 = float(atr13.iloc[-2]) if len(atr13) >= 2 else 1.0
        last_atr100 = float(atr100.iloc[-2]) if len(atr100) >= 2 else 1.0
        atr_ratio = last_atr13 / last_atr100 if last_atr100 > 0 else 1.0

        # Optimal ATR ratio is between 0.8 and 1.8 (normal trending/ranging market).
        # Avoid dead markets (low vol < 0.5) or crazy news spikes (high vol > 2.2).
        if 0.8 <= atr_ratio <= 1.8:
            atr_score = 1.0
        elif atr_ratio < 0.5 or atr_ratio > 2.2:
            atr_score = 0.1
        else:
            if atr_ratio < 0.8:
                atr_score = 0.1 + (atr_ratio - 0.5) / 0.3 * 0.9
            else:
                atr_score = 1.0 - (atr_ratio - 1.8) / 0.4 * 0.9
            atr_score = float(np.clip(atr_score, 0.1, 1.0))

        # 3. Setup Score Formula
        # Weights: 30% Trend Strength, 30% Breakout Prob, 20% Structure Quality, 20% ATR score
        setup_score = (0.3 * trend_strength + 
                       0.3 * breakout_prob * 100.0 + 
                       0.2 * structure_quality * 100.0 + 
                       0.2 * atr_score * 100.0)
        
        # 4. Trend Age Penalty (instead of hard reject)
        max_age = getattr(self.config, 'MAX_TREND_AGE_BARS', 25)
        if trend_age > max_age:
            penalty = min(20.0, (trend_age - max_age) * 1.0)
            setup_score -= penalty

        setup_score = float(np.clip(setup_score, 0.0, 100.0))

        # Continuous Risk Scaling
        if setup_score >= 60.0:
            # 60 -> 0.25%, 90+ -> 0.50%
            risk_pct = 0.0025 + 0.0025 * (setup_score - 60.0) / 30.0
            risk_pct = float(np.clip(risk_pct, 0.0025, 0.0050))
            risk_multiplier = risk_pct / 0.0050  # normalized multiplier for logging
        else:
            risk_pct = 0.0
            risk_multiplier = 0.0

        # Category mapping for statistics / compatibility
        if setup_score >= 90.0:
            category = "AAA+"
        elif setup_score >= 80.0:
            category = "AAA"
        elif setup_score >= 70.0:
            category = "AA"
        elif setup_score >= 60.0:
            category = "A"
        else:
            category = "Reject"

        return {
            "score": setup_score,
            "category": category,
            "risk_pct": risk_pct,
            "risk_multiplier": risk_multiplier,
            "breakout_prob": breakout_prob,
            "atr_score": atr_score
        }

