import pandas as pd
import numpy as np
from src.trend_engine import TrendEngine

class Backtester:
    def __init__(self, config):
        self.config = config
        self.trend_engine = TrendEngine(config)

    def run_backtest(self, data):
        """
        Simple vectorized backtest for SATS V4 Trend Engine.
        """
        upper_band, lower_band = self.trend_engine.calculate_supertrend_bands(data)
        
        trend = np.zeros(len(data))
        for i in range(1, len(data)):
            prev_trend = trend[i-1]
            if data['close'].iloc[i] > upper_band.iloc[i-1]:
                trend[i] = 1  # Bullish
            elif data['close'].iloc[i] < lower_band.iloc[i-1]:
                trend[i] = -1  # Bearish
            else:
                trend[i] = prev_trend
                
        df = data.copy()
        df['trend'] = trend
        
        # Calculate returns
        df['returns'] = df['close'].pct_change()
        df['strategy_returns'] = df['trend'].shift(1) * df['returns']
        
        # Calculate performance metrics
        total_return = (1 + df['strategy_returns'].fillna(0.0)).prod() - 1
        std_ret = df['strategy_returns'].std()
        if std_ret > 0:
            sharpe_ratio = df['strategy_returns'].mean() / std_ret * (252**0.5)
        else:
            sharpe_ratio = 0.0
        
        print(f"Backtest Results:")
        print(f"Total Return: {total_return:.2%}")
        print(f"Sharpe Ratio: {sharpe_ratio:.2f}")
        
        return df

    def perform_ablation_test(self, data):
        """
        FR-VAL-001: Ablation test for SATS V4 sub-modules.
        """
        print("Starting SATS V4 ablation tests...")
        results = {}
        
        # Base/Control Run
        print("Running Control backtest...")
        df_control = self.run_backtest(data.copy())
        control_ret = (1 + df_control['strategy_returns'].fillna(0.0)).prod() - 1
        results['Control'] = control_ret
        
        # Disable Asymmetric Bands
        print("Running Ablation: Asymmetric Bands disabled...")
        orig_asym = self.config.ASYMMETRIC_BANDS_ENABLED
        self.config.ASYMMETRIC_BANDS_ENABLED = False
        df_no_asym = self.run_backtest(data.copy())
        results['No_Asymmetric_Bands'] = (1 + df_no_asym['strategy_returns'].fillna(0.0)).prod() - 1
        self.config.ASYMMETRIC_BANDS_ENABLED = orig_asym
        
        # Disable Efficiency Weighted ATR
        print("Running Ablation: Efficiency Weighted ATR disabled...")
        orig_weighted = self.config.EFFICIENCY_WEIGHTED_ATR_ENABLED
        self.config.EFFICIENCY_WEIGHTED_ATR_ENABLED = False
        df_no_weighted = self.run_backtest(data.copy())
        results['No_Efficiency_Weighted_ATR'] = (1 + df_no_weighted['strategy_returns'].fillna(0.0)).prod() - 1
        self.config.EFFICIENCY_WEIGHTED_ATR_ENABLED = orig_weighted
        
        print("\nAblation Test Results (Total Returns):")
        for k, v in results.items():
            print(f"  - {k}: {v:.2%}")
        return results

    def perform_stress_test(self, data):
        """
        FR-VAL-002: Stress test for core parameter stability.
        """
        print("Starting stress tests...")
        results = {}
        
        # Control Run
        df_control = self.run_backtest(data.copy())
        control_ret = (1 + df_control['strategy_returns'].fillna(0.0)).prod() - 1
        results['Control'] = control_ret
        
        stress_params = [
            ('ATR_LENGTH', [10, 16]),
            ('EFFICIENCY_WINDOW', [16, 24]),
            ('ADAPTATION_STRENGTH', [0.4, 0.6])
        ]
        
        for param, values in stress_params:
            orig_val = getattr(self.config, param)
            for val in values:
                setattr(self.config, param, val)
                print(f"Stress testing parameter {param} set to {val}...")
                df_stress = self.run_backtest(data.copy())
                stress_ret = (1 + df_stress['strategy_returns'].fillna(0.0)).prod() - 1
                results[f"{param}_{val}"] = stress_ret
            setattr(self.config, param, orig_val)
            
        print("\nStress Test Results (Total Returns):")
        for k, v in results.items():
            print(f"  - {k}: {v:.2%}")
        return results
