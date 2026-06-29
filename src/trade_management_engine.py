import MetaTrader5 as mt5
import os
import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict, Tuple

class TradeManagementEngine:
    def __init__(self, config, mt5_connector, data_logger):
        self.config = config
        self.mt5_connector = mt5_connector
        self.data_logger = data_logger
        # Track peak R (MFE), minimum R (MAE) and manual exit reason per ticket
        self.position_mfe: Dict[int, float] = {}
        self.position_mae: Dict[int, float] = {}
        self.exit_reasons: Dict[int, str] = {}

    def get_position_r(self, pos) -> float:
        """Calculates current R-multiple for a position."""
        sl_dist = abs(pos.price_open - pos.sl)
        if sl_dist <= 0:
            return 0.0
        
        if pos.type == mt5.ORDER_TYPE_BUY:
            return (pos.price_current - pos.price_open) / sl_dist
        else:
            return (pos.price_open - pos.price_current) / sl_dist

    def get_mfe_mae(self, ticket: int) -> Tuple[float, float, str]:
        """Returns (MFE, MAE, exit_reason) for a ticket, then clears from memory."""
        mfe = self.position_mfe.pop(ticket, 0.0)
        mae = self.position_mae.pop(ticket, 0.0)
        reason = self.exit_reasons.pop(ticket, "UNKNOWN")
        return round(mfe, 2), round(mae, 2), reason

    def close_all_positions(self, positions, reason: str):
        """Closes all specified positions immediately."""
        for pos in positions:
            print(f"[Exit] Closing position {pos.ticket} due to: {reason}")
            self.exit_reasons[pos.ticket] = reason
            self.mt5_connector.close_partial_position(pos.ticket, pos.volume)

    def manage_trades(self, symbol: str, df_entry: pd.DataFrame):
        """
        Main trade management cycle enforcing Exit Priority.
        Only one exit action may execute during each management cycle.
        Exit Priority:
        1. Hard Stop Loss / TP (Broker Server Side)
        2. Basket Lock (R-based Basket Management)
        3. MFE Exit
        4. ATR Trailing
        5. Break-even
        """
        positions = self.mt5_connector.get_open_positions(symbol)
        bot_positions = [pos for pos in positions if getattr(pos, 'magic', 0) == 123456]
        
        if not bot_positions:
            return

        # Fetch latest ATR value
        atr_length = getattr(self.config, 'ATR_LENGTH', 13)
        tr = np.maximum(df_entry['high'] - df_entry['low'], 
                        np.maximum(abs(df_entry['high'] - df_entry['close'].shift(1)), 
                                   abs(df_entry['low'] - df_entry['close'].shift(1))))
        atr_series = tr.rolling(window=atr_length).mean()
        current_atr = float(atr_series.iloc[-1]) if len(atr_series) > 0 else 0.5

        # Track MFE & MAE for all active positions
        for pos in bot_positions:
            pos_r = self.get_position_r(pos)
            
            # MFE (Maximum Favorable Excursion)
            self.position_mfe[pos.ticket] = max(self.position_mfe.get(pos.ticket, 0.0), pos_r)
            
            # MAE (Maximum Adverse Excursion)
            self.position_mae[pos.ticket] = min(self.position_mae.get(pos.ticket, 0.0), pos_r)

        # ----------------------------------------------------
        # PRIORITY 0: Unified Pyramiding / Orphan Protection
        # ----------------------------------------------------
        log_path = self.data_logger.log_path
        if os.path.exists(log_path) and len(bot_positions) > 0:
            try:
                trade_log = pd.read_csv(log_path)
                open_logged = trade_log[trade_log['status'] == 'OPEN']
                if not open_logged.empty:
                    open_logged_sorted = open_logged.sort_values(by='entry_time')
                    base_ticket = int(open_logged_sorted['ticket'].iloc[0])
                    
                    active_tickets = {p.ticket for p in bot_positions}
                    
                    # If base ticket is no longer active, but other logged open tickets are still active in MT5
                    if base_ticket not in active_tickets:
                        orphan_positions = [p for p in bot_positions if p.ticket != base_ticket]
                        if orphan_positions:
                            print(f"[Pyramiding] Base trade {base_ticket} exited. Closing child trades.")
                            self.close_all_positions(orphan_positions, "ORPHAN_CLOSE")
                            return  # Exit action executed
            except Exception as e:
                print(f"[Pyramiding] Error checking base trade exit: {e}")

        # ----------------------------------------------------
        # PRIORITY 2: Basket Profit Lock (R-based)
        # ----------------------------------------------------
        basket_r = 0.0
        for pos in bot_positions:
            basket_r += self.get_position_r(pos)

        basket_lock_target = getattr(self.config, 'BASKET_LOCK_TARGET_R', 3.0)
        if basket_r >= basket_lock_target:
            print(f"[Basket Lock] Total basket profit reached {basket_r:.2f}R (Target: {basket_lock_target:.2f}R). Locking profits.")
            self.close_all_positions(bot_positions, "BASKET_LOCK")
            return  # Exit action executed

        # ----------------------------------------------------
        # PRIORITY 3: MFE Protection (Per Position)
        # ----------------------------------------------------
        mfe_trigger = getattr(self.config, 'MFE_TRIGGER_R', 1.5)
        mfe_retrace = getattr(self.config, 'MFE_RETRACE_R', 0.5)

        for pos in bot_positions:
            pos_r = self.get_position_r(pos)
            peak_r = self.position_mfe.get(pos.ticket, 0.0)
            
            if peak_r >= mfe_trigger:
                if pos_r <= (peak_r - mfe_retrace):
                    print(f"[MFE Exit] Position {pos.ticket} hit peak {peak_r:.2f}R and retraced to {pos_r:.2f}R. Exiting.")
                    self.exit_reasons[pos.ticket] = "MFE_EXIT"
                    self.mt5_connector.close_partial_position(pos.ticket, pos.volume)
                    return  # Exit action executed

        # ----------------------------------------------------
        # PRIORITY 4: ATR Trailing Stop (Per Position)
        # ----------------------------------------------------
        trail_start_atr = getattr(self.config, 'TRAIL_START_ATR', 0.70)
        trail_dist_atr = getattr(self.config, 'TRAIL_DISTANCE_ATR', 0.60)

        for pos in bot_positions:
            if pos.type == mt5.ORDER_TYPE_BUY:
                is_trail_active = (pos.price_current - pos.price_open) >= (trail_start_atr * current_atr)
                if is_trail_active:
                    new_sl = round(pos.price_current - (trail_dist_atr * current_atr), 2)
                    if new_sl > pos.sl:
                        print(f"[Trailing] Modifying BUY SL for position {pos.ticket} to {new_sl:.2f} (ATR Trail).")
                        self.exit_reasons[pos.ticket] = "TRAILING"
                        self.mt5_connector.modify_position_sl(pos.ticket, new_sl)
                        return  # Exit action executed
            else:
                is_trail_active = (pos.price_open - pos.price_current) >= (trail_start_atr * current_atr)
                if is_trail_active:
                    new_sl = round(pos.price_current + (trail_dist_atr * current_atr), 2)
                    if pos.sl == 0 or new_sl < pos.sl:
                        print(f"[Trailing] Modifying SELL SL for position {pos.ticket} to {new_sl:.2f} (ATR Trail).")
                        self.exit_reasons[pos.ticket] = "TRAILING"
                        self.mt5_connector.modify_position_sl(pos.ticket, new_sl)
                        return  # Exit action executed


        # ----------------------------------------------------
        # PRIORITY 5: Break-even Stop (Per Position)
        # ----------------------------------------------------
        for pos in bot_positions:
            if pos.type == mt5.ORDER_TYPE_BUY:
                is_be_trigger = (pos.price_current - pos.price_open) >= current_atr
                if is_be_trigger:
                    sl_already_at_be = pos.sl >= pos.price_open - 0.01
                    if not sl_already_at_be:
                        print(f"[BE] Position {pos.ticket} reached 1.0 ATR. Moving SL to entry breakeven: {pos.price_open:.2f}")
                        self.exit_reasons[pos.ticket] = "BREAKEVEN"
                        self.mt5_connector.modify_position_sl(pos.ticket, pos.price_open)
                        return  # Exit action executed
            else:
                is_be_trigger = (pos.price_open - pos.price_current) >= current_atr
                if is_be_trigger:
                    sl_already_at_be = pos.sl <= pos.price_open + 0.01
                    if not sl_already_at_be:
                        print(f"[BE] Position {pos.ticket} reached 1.0 ATR. Moving SL to entry breakeven: {pos.price_open:.2f}")
                        self.exit_reasons[pos.ticket] = "BREAKEVEN"
                        self.mt5_connector.modify_position_sl(pos.ticket, pos.price_open)
                        return  # Exit action executed

