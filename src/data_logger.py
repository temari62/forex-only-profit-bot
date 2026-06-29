import pandas as pd
import os
from datetime import datetime

class DataLogger:
    def __init__(self, config):
        self.config = config
        # Use data subdirectory
        os.makedirs("data", exist_ok=True)
        self.log_path = os.path.join("data", self.config.TRADE_LOG_FILE)
        self._initialize_log()

    def _initialize_log(self):
        # All columns from V2 + new V4 statistical logging columns
        columns = [
            "entry_time", "exit_time", "symbol", "direction", "entry_price", 
            "exit_price", "sl", "tp", "lot", "m15_trend", "profit", "status", "ticket",
            "session", "regime", "regime_norm_vol", "regime_norm_trend", "tqi", "atr_ratio", 
            "volume_score", "confidence_score", "box_size", "exit_type", "rr_achieved", 
            "intended_entry_price", "realized_slippage", "breakout_prob",
            "dist_to_pdh_pips", "dist_to_pdl_pips", "dist_to_pwh_pips", "dist_to_pwl_pips", "entry_hour_utc",
            "timestamp", "stop_loss", "take_profit", "breakout_probability", "er", "pdh", "pdl", "pwh", "pwl",
            # V4 specific columns
            "trend_strength", "structure_type", "breakout_size", "spread", "risk_pct", "risk_amount", 
            "r_multiple", "mfe", "mae", "exit_reason", "basket_stats"
        ]
        if not os.path.exists(self.log_path):
            df = pd.DataFrame(columns=columns)
            df.to_csv(self.log_path, index=False)
        else:
            try:
                df = pd.read_csv(self.log_path)
                modified = False
                for col in columns:
                    if col not in df.columns:
                        df[col] = None
                        modified = True
                if modified:
                    # preserve columns order
                    # filter columns that actually are in our list (to prevent losing custom ones)
                    existing_cols = [c for c in columns if c in df.columns]
                    df = df[existing_cols]
                    df.to_csv(self.log_path, index=False)
            except Exception as e:
                print(f"Error checking/upgrading trade log columns: {e}")

    def log_trade(self, trade_data: dict):
        df = pd.read_csv(self.log_path)
        new_row = pd.DataFrame([trade_data])
        # Ensure all columns exist
        for col in df.columns:
            if col not in new_row.columns:
                new_row[col] = None
        new_row = new_row[df.columns]
        df = pd.concat([df, new_row], ignore_index=True)
        df.to_csv(self.log_path, index=False)

    def update_trade_exit(self, ticket: int, exit_price: float, exit_time: str, profit: float, 
                          exit_type: str = None, rr_achieved: float = None, realized_slippage: float = None,
                          mfe: float = None, mae: float = None, exit_reason: str = None):
        df = pd.read_csv(self.log_path)
        if ticket in df['ticket'].values:
            mask = df['ticket'] == ticket
            df.loc[mask, 'exit_price'] = exit_price
            df.loc[mask, 'exit_time'] = exit_time
            df.loc[mask, 'profit'] = profit
            df.loc[mask, 'status'] = "CLOSED"
            if exit_type is not None:
                df.loc[mask, 'exit_type'] = exit_type
            if rr_achieved is not None:
                df.loc[mask, 'rr_achieved'] = rr_achieved
                df.loc[mask, 'r_multiple'] = rr_achieved
            if realized_slippage is not None:
                df.loc[mask, 'realized_slippage'] = realized_slippage
            if mfe is not None:
                df.loc[mask, 'mfe'] = mfe
            if mae is not None:
                df.loc[mask, 'mae'] = mae
            if exit_reason is not None:
                df.loc[mask, 'exit_reason'] = exit_reason
            df.to_csv(self.log_path, index=False)
