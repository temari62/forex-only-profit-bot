import MetaTrader5 as mt5
from datetime import datetime, timedelta
import numpy as np
from typing import Dict, Tuple, Optional

class RiskEngine:
    def __init__(self, config, mt5_connector):
        self.config = config
        self.mt5_connector = mt5_connector
        self._cached_deals_7d = None


    def is_trading_allowed(self, symbol: str, current_spread_pips: float, m5_trend_direction: str) -> bool:
        """
        Runs all risk checks. Returns True if trading is permitted.
        """
        self._cached_deals_7d = None  # Clear cache for fresh query

        if not self.check_session_filter():
            print("[Risk Control] Blocked by Session Filter.")
            return False

        if not self.check_daily_loss_limit(symbol):
            print("[Risk Control] Blocked by Daily Loss Limit.")
            return False

        if not self.check_consecutive_losses():
            print("[Risk Control] Blocked by Max Consecutive Losses.")
            return False

        if not self.check_consecutive_loss_cooldown(m5_trend_direction):
            print("[Risk Control] Blocked by Consecutive Loss Cooldown.")
            return False

        if not self.check_spread_filter(current_spread_pips):
            print(f"[Risk Control] Blocked by Spread Filter (Current: {current_spread_pips:.2f} pips).")
            return False

        return True

    def check_session_filter(self) -> bool:
        if not getattr(self.config, 'SESSION_FILTER_ENABLED', True):
            return True
        from datetime import timezone
        utc_hour = datetime.now(timezone.utc).hour
        
        # Classify time into session names
        if 13 <= utc_hour < 16:
            session = 'OVERLAP'
        elif 8 <= utc_hour < 13:
            session = 'LONDON'
        elif 16 <= utc_hour < 22:
            session = 'NEW_YORK'
        else:
            session = 'ASIA'
            
        disabled_sessions = getattr(self.config, 'DISABLED_SESSIONS', [])
        disabled_upper = [s.upper() for s in disabled_sessions]
        
        # Block if session is disabled
        if session in disabled_upper:
            return False
            
        # Also check standard session hours for generic restrictions if set
        start_h = getattr(self.config, 'SESSION_START_HOUR', 7)
        end_h = getattr(self.config, 'SESSION_END_HOUR', 16)
        return start_h <= utc_hour < end_h

    def check_spread_filter(self, current_spread_pips: float) -> bool:
        max_spread = getattr(self.config, 'MAX_SPREAD_PIPS', 3.0)
        return current_spread_pips <= max_spread


    def check_daily_loss_limit(self, symbol: str) -> bool:
        if not hasattr(self.config, 'DAILY_MAX_LOSS_PERCENT'):
            return True
        
        account_info = self.mt5_connector.get_account_info()
        if account_info is None:
            return False
        
        # Calculate daily realized loss from today's closed deals
        now = datetime.now()
        start_of_day = datetime(now.year, now.month, now.day)
        
        if self._cached_deals_7d is None:
            from_date = datetime.now() - timedelta(days=7)
            self._cached_deals_7d = mt5.history_deals_get(from_date, datetime.now())
            
        deals = self._cached_deals_7d
        realized_loss = 0.0
        if deals is not None:
            start_ts = start_of_day.timestamp()
            for deal in deals:
                if getattr(deal, 'time', 0) >= start_ts and getattr(deal, 'magic', 0) == 123456:
                    realized_loss += (deal.profit + deal.commission + deal.swap)
                    
        # Floating loss from currently open positions
        positions = self.mt5_connector.get_open_positions(symbol)
        floating_loss = 0.0
        for pos in positions:
            if getattr(pos, 'magic', 0) == 123456:
                floating_loss += pos.profit
                
        total_loss = -(realized_loss + floating_loss)
        max_loss = account_info.balance * self.config.DAILY_MAX_LOSS_PERCENT
        
        if total_loss >= max_loss:
            print(f"[Risk Control] Daily loss limit breached: {total_loss:.2f} >= max {max_loss:.2f}")
            return False
        return True

    def check_consecutive_losses(self) -> bool:
        if self._cached_deals_7d is None:
            from_date = datetime.now() - timedelta(days=7)
            self._cached_deals_7d = mt5.history_deals_get(from_date, datetime.now())
            
        deals = self._cached_deals_7d
        if deals is None or len(deals) == 0:
            return True
            
        # Filter deals by magic number and closed entry type (1 = out, 2 = inout)
        bot_deals = [d for d in deals if getattr(d, 'magic', 0) == 123456 and getattr(d, 'entry', -1) in [1, 2]]
        bot_deals.sort(key=lambda x: x.time, reverse=True)
        
        consecutive_losses = 0
        max_losses = getattr(self.config, 'MAX_CONSECUTIVE_LOSSES', 5)
        
        for deal in bot_deals:
            net_profit = deal.profit + deal.commission + deal.swap
            if net_profit < 0:
                consecutive_losses += 1
                if consecutive_losses >= max_losses:
                    print(f"[Risk Control] Consecutive loss breaker: {consecutive_losses} losses.")
                    return False
            else:
                break
                
        return True

    def check_consecutive_loss_cooldown(self, m5_trend_direction: str) -> bool:
        import time
        if self._cached_deals_7d is None:
            from_date = datetime.now() - timedelta(days=7)
            self._cached_deals_7d = mt5.history_deals_get(from_date, datetime.now())
            
        deals = self._cached_deals_7d
        if deals is None or len(deals) == 0:
            return True
            
        # Filter deals by magic number and closed entry type (1 = out, 2 = inout)
        bot_deals = [d for d in deals if getattr(d, 'magic', 0) == 123456 and getattr(d, 'entry', -1) in [1, 2]]
        bot_deals.sort(key=lambda x: x.time, reverse=True)
        
        consecutive_losses = 0
        last_loss_time = None
        
        for deal in bot_deals:
            net_profit = deal.profit + deal.commission + deal.swap
            if net_profit < 0:
                if consecutive_losses == 0:
                    last_loss_time = deal.time
                consecutive_losses += 1
            else:
                break
                
        if consecutive_losses >= 3:
            # Check Trend Engine first - if actively trending, bypass the cooldown!
            if m5_trend_direction != "NO TREND":
                print(f"[Risk Control] Active M5 trend '{m5_trend_direction}' detected. Bypassing consecutive loss cooldown.")
                return True

            tick = mt5.symbol_info_tick(self.config.SYMBOL)
            current_server_time = tick.time if tick else int(time.time())
            
            if consecutive_losses >= 5:
                cooldown_min = getattr(self.config, 'CONSECUTIVE_LOSS_COOLDOWN_5', 60)
                elapsed_min = (current_server_time - last_loss_time) / 60.0
                if elapsed_min < cooldown_min:
                    print(f"[Risk Control] Paused due to {consecutive_losses} consecutive losses. Cooldown remaining: {cooldown_min - elapsed_min:.1f} mins.")
                    return False
            else:
                cooldown_min = getattr(self.config, 'CONSECUTIVE_LOSS_COOLDOWN_3', 30)
                elapsed_min = (current_server_time - last_loss_time) / 60.0
                if elapsed_min < cooldown_min:
                    print(f"[Risk Control] Paused due to {consecutive_losses} consecutive losses. Cooldown remaining: {cooldown_min - elapsed_min:.1f} mins.")
                    return False
                
        return True

    def calculate_sl_tp(self, symbol: str, direction: int, entry_price: float, atr: float, structure_support: Optional[float] = None, structure_resistance: Optional[float] = None) -> Tuple[float, float]:
        """
        Calculates Stop Loss (SL) based on volatility (ATR * SL_ATR_MULTIPLIER)
        and Dynamic Take Profit (nearest Swing High/Low or 2 ATR).
        """
        # --- Stop Loss Math ---
        sl_atr_mult = getattr(self.config, 'SL_ATR_MULTIPLIER', 1.2)
        sl_dist = atr * sl_atr_mult
        
        # Capping SL
        sl_dist = min(sl_dist, atr * self.config.MAX_SL_ATR_MULTIPLIER)
        max_sl_pips = getattr(self.config, 'MAX_SL_PIPS', 50)
        max_sl_dist = max_sl_pips * 0.10
        sl_dist = min(sl_dist, max_sl_dist)

        # --- Take Profit Math (V4 Dynamic TP) ---
        # "Nearest swing high or nearest swing low or 2 ATR, whichever is closer"
        tp_dist_atr = atr * 2.0
        
        if direction == 1: # Buy
            sl = entry_price - sl_dist
            
            tp_dist_structure = None
            if structure_resistance is not None and structure_resistance > entry_price:
                tp_dist_structure = structure_resistance - entry_price

            if tp_dist_structure is not None:
                tp_dist = min(tp_dist_atr, tp_dist_structure)
            else:
                tp_dist = tp_dist_atr

            # Cap TP to maximum pips
            max_tp_pips = getattr(self.config, 'MAX_TP_PIPS', 30)
            max_tp_dist = max_tp_pips * 0.10
            tp_dist = min(tp_dist, max_tp_dist)
            
            tp = entry_price + tp_dist
        else: # Sell
            sl = entry_price + sl_dist
            
            tp_dist_structure = None
            if structure_support is not None and structure_support < entry_price:
                tp_dist_structure = entry_price - structure_support

            if tp_dist_structure is not None:
                tp_dist = min(tp_dist_atr, tp_dist_structure)
            else:
                tp_dist = tp_dist_atr

            max_tp_pips = getattr(self.config, 'MAX_TP_PIPS', 30)
            max_tp_dist = max_tp_pips * 0.10
            tp_dist = min(tp_dist, max_tp_dist)
            
            tp = entry_price - tp_dist

        return round(sl, 2), round(tp, 2)

    def calculate_lot_size(self, symbol: str, balance: float, sl_pips: float, risk_pct: float) -> Optional[float]:
        """
        Calculates dynamic lot size based on balance, risk percentage, and SL distance.
        """
        symbol_info = self.mt5_connector.get_symbol_info(symbol)
        if symbol_info is None:
            return None
        
        point = symbol_info.point
        tick_size = symbol_info.trade_tick_size
        tick_value = symbol_info.trade_tick_value
        
        if sl_pips == 0:
            return symbol_info.volume_min
 
        # Base risk percentage passed in directly (smoothly scaled continuous risk)
        risk_amount = balance * risk_pct
 
        # Lot size = Risk Amount / (SL in points * Point Value per lot)
        # 1 pip = 10 * point
        # tick_value is usually for 1 lot per tick_size
        lot_size = risk_amount / (sl_pips * (tick_value / tick_size))
        
        # Align with MT5 volume steps
        lot_size = round(lot_size / symbol_info.volume_step) * symbol_info.volume_step
        
        # Constrain by min/max lot
        lot_size = max(min(lot_size, symbol_info.volume_max), symbol_info.volume_min)
        
        return round(lot_size, 2)
