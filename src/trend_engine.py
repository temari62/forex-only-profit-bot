import numpy as np
import pandas as pd
from typing import Dict, Tuple

class TrendEngine:
    def __init__(self, config):
        self.config = config

    def calculate_atr(self, df: pd.DataFrame, length: int) -> pd.Series:
        high = df['high']
        low = df['low']
        close_prev = df['close'].shift(1)
        tr = np.maximum(high - low, 
                        np.maximum(abs(high - close_prev), 
                                   abs(low - close_prev)))
        return tr.rolling(window=length).mean()

    def calculate_efficiency_ratio(self, df: pd.DataFrame, window: int) -> pd.Series:
        change = abs(df['close'] - df['close'].shift(window))
        volatility = abs(df['close'] - df['close'].shift(1)).rolling(window=window).sum()
        return (change / volatility.replace(0, np.nan)).fillna(0.5)

    def calculate_structure_score(self, df: pd.DataFrame, window: int) -> pd.Series:
        higher_highs = (df['high'] > df['high'].shift(1)).rolling(window=window).sum()
        lower_lows = (df['low'] < df['low'].shift(1)).rolling(window=window).sum()
        return (higher_highs + lower_lows) / (2 * window)

    def calculate_momentum_persistence(self, df: pd.DataFrame, bars: int) -> pd.Series:
        returns = df['close'].diff()
        positive_returns = (returns > 0).rolling(window=bars).sum()
        negative_returns = (returns < 0).rolling(window=bars).sum()
        return abs(positive_returns - negative_returns) / bars

    def calculate_tqi(self, df: pd.DataFrame) -> pd.Series:
        er = self.calculate_efficiency_ratio(df, self.config.EFFICIENCY_WINDOW)
        atr = self.calculate_atr(df, self.config.ATR_LENGTH)
        atr_avg = atr.rolling(window=100).mean().bfill()
        vol_score = np.clip((atr / atr_avg.replace(0, np.nan)).fillna(1.0), 0, 1)
        
        structure_score = self.calculate_structure_score(df, self.config.STRUCTURE_WINDOW)
        momentum_persistence = self.calculate_momentum_persistence(df, self.config.MOMENTUM_PERSISTENCE_BARS)

        tqi = (er * self.config.TQI_WEIGHTS['efficiency'] +
               vol_score * self.config.TQI_WEIGHTS['volatility'] +
               structure_score * self.config.TQI_WEIGHTS['structure'] +
               momentum_persistence * self.config.TQI_WEIGHTS['momentum_persistence'])
        return tqi.clip(0, 1)

    def calculate_supertrend_bands(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        atr = self.calculate_atr(df, self.config.ATR_LENGTH)
        tqi = self.calculate_tqi(df)
        er = self.calculate_efficiency_ratio(df, self.config.EFFICIENCY_WINDOW)
        atr_avg = atr.rolling(window=100).mean().bfill()
        
        regime_multiplier = np.where(er > 0.5, 
                                     1.0 - (er - 0.5) * self.config.ADAPTATION_STRENGTH, 
                                     1.0 + (0.5 - er) * self.config.ADAPTATION_STRENGTH)
        vol_ratio = (atr / atr_avg.replace(0, np.nan)).fillna(1.0)
        adaptation_factor = regime_multiplier * vol_ratio
        
        quality_factor = np.power(tqi, self.config.QUALITY_CURVE_POWER) * self.config.QUALITY_INFLUENCE
        weighted_atr = atr * er if self.config.EFFICIENCY_WEIGHTED_ATR_ENABLED else atr
        
        band_width = weighted_atr * 2 * adaptation_factor * (1 + quality_factor)
        
        upper_band = df['close'] + band_width
        lower_band = df['close'] - band_width
        
        if self.config.ASYMMETRIC_BANDS_ENABLED:
            upper_band = np.where(df['close'] > df['close'].shift(1), 
                                  upper_band * (1 - self.config.ASYMMETRIC_BANDS_STRENGTH * 0.1), 
                                  upper_band)
            lower_band = np.where(df['close'] < df['close'].shift(1), 
                                  lower_band * (1 + self.config.ASYMMETRIC_BANDS_STRENGTH * 0.1), 
                                  lower_band)
            
        return pd.Series(upper_band, index=df.index), pd.Series(lower_band, index=df.index)

    def analyze_trend(self, df: pd.DataFrame) -> Dict:
        """
        Processes the DataFrame and returns trend state for the last completed bar (iloc[-2]).
        Uses completed candles to avoid repainting/mid-candle entry.
        """
        if len(df) < 50:
            return {
                "direction": "NO TREND",
                "strength": 0.0,
                "tqi": 0.0,
                "er": 0.5,
                "atr": 0.0
            }

        upper_band, lower_band = self.calculate_supertrend_bands(df)
        tqi = self.calculate_tqi(df)
        er = self.calculate_efficiency_ratio(df, self.config.EFFICIENCY_WINDOW)
        atr = self.calculate_atr(df, self.config.ATR_LENGTH)

        # Loop to determine trend history so we have proper state continuity
        trend = np.zeros(len(df))
        for i in range(1, len(df)):
            prev_trend = trend[i-1]
            if df['close'].iloc[i] > upper_band.iloc[i-1]:
                trend[i] = 1  # Bullish
            elif df['close'].iloc[i] < lower_band.iloc[i-1]:
                trend[i] = -1  # Bearish
            else:
                trend[i] = prev_trend


        # We inspect the trend and indicators at the completed candle (index -2)
        idx = -2 if len(df) >= 2 else -1
        
        last_trend = trend[idx]
        last_tqi = float(tqi.iloc[idx])
        last_er = float(er.iloc[idx])
        last_atr = float(atr.iloc[idx])

        # Trend Strength Score (0-100)
        strength = float(np.clip((last_tqi * 0.6 + last_er * 0.4) * 100.0, 0, 100))

        # Check if trend is active and strength is above a threshold
        min_strength = getattr(self.config, 'MIN_TREND_STRENGTH', 30.0)
        if strength < min_strength or last_trend == 0:
            direction = "NO TREND"
        else:
            direction = "BUY" if last_trend == 1 else "SELL"

        # Calculate trend age (number of bars the current trend direction has been active)
        age = 0
        if last_trend != 0:
            for i in range(idx, -1, -1):
                if trend[i] == last_trend:
                    age += 1
                else:
                    break

        return {
            "direction": direction,
            "strength": strength,
            "tqi": last_tqi,
            "er": last_er,
            "atr": last_atr,
            "upper_band": float(upper_band.iloc[idx]),
            "lower_band": float(lower_band.iloc[idx]),
            "trend_array": trend,
            "age": age
        }

