import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import os
from datetime import datetime, timezone
from typing import Dict, Tuple

from src.trend_engine import TrendEngine
from src.structure_engine import StructureEngine
from src.breakout_engine import BreakoutEngine
from src.probability_engine import ProbabilityEngine
from src.risk_engine import RiskEngine
from src.trade_management_engine import TradeManagementEngine

class StrategyExecution:
    def __init__(self, config, mt5_connector, sats_logic=None, risk_management=None, data_logger=None):
        self.config = config
        self.mt5_connector = mt5_connector
        self.data_logger = data_logger

        # Instantiate SATS V4 Core Engines
        self.trend_engine = TrendEngine(config)
        self.structure_engine = StructureEngine(config)
        self.breakout_engine = BreakoutEngine(config)
        self.probability_engine = ProbabilityEngine(config)
        self.risk_engine = RiskEngine(config, mt5_connector)
        self.trade_management = TradeManagementEngine(config, mt5_connector, data_logger)

        self.last_processed_time = None

    def get_current_session(self) -> str:
        utc_hour = datetime.now(timezone.utc).hour
        # Overlap: 1 PM to 4 PM UTC
        if 13 <= utc_hour < 16:
            return 'OVERLAP'
        # London: 8 AM to 1 PM UTC
        elif 8 <= utc_hour < 13:
            return 'LONDON'
        # New York: 4 PM to 10 PM UTC
        elif 16 <= utc_hour < 22:
            return 'NEW_YORK'
        # Asia: 10 PM to 8 AM UTC
        else:
            return 'ASIA'


    def run_iteration(self):
        # Map timeframes to MT5 constants
        tf_map = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "M30": mt5.TIMEFRAME_M30,
            "H1": mt5.TIMEFRAME_H1
        }
        macro_tf_str = getattr(self.config, 'MACRO_TREND_TIMEFRAME', 'M15')
        entry_tf_str = getattr(self.config, 'ENTRY_TIMEFRAME', 'M5')
        
        macro_tf = tf_map.get(macro_tf_str, mt5.TIMEFRAME_M15)
        entry_tf = tf_map.get(entry_tf_str, mt5.TIMEFRAME_M5)

        # 1. Retrieve market data
        df_macro = self.mt5_connector.get_market_data(self.config.SYMBOL, macro_tf, 200)
        df_entry = self.mt5_connector.get_market_data(self.config.SYMBOL, entry_tf, 200)

        if df_macro is None or df_entry is None:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Error: Failed to retrieve market data")
            return

        # 2. Get current spreads
        tick = mt5.symbol_info_tick(self.config.SYMBOL)
        symbol_info = self.mt5_connector.get_symbol_info(self.config.SYMBOL)
        if tick and symbol_info:
            current_spread_pips = (tick.ask - tick.bid) / 0.10
        else:
            current_spread_pips = 999.0

        # Check completed candle timestamp to prevent entering multiple times on the same candle
        completed_candle_time = df_entry['time'].iloc[-2]

        # 3. POSITION MONITORING & SYNC (Must execute first to clean/reconcile state before new entries)
        self.trade_management.manage_trades(self.config.SYMBOL, df_entry)
        self.sync_closed_trades()

        # 4. Analyze Trend (M15 Macro and M5 Entry)
        macro_trend = self.trend_engine.analyze_trend(df_macro)
        entry_trend = self.trend_engine.analyze_trend(df_entry)

        # 5. Scan Market Structure on Entry Timeframe (M5)
        structure = self.structure_engine.get_structure(df_entry)
        support = structure["support"]
        resistance = structure["resistance"]
        struct_quality = structure["structure_quality"]

        # 6. Check Breakouts (Closed Candle Confirmation)
        breakout = self.breakout_engine.validate_breakout(df_entry, support, resistance, entry_trend["atr"])
        is_valid_breakout = breakout["is_valid"]
        breakout_type = breakout["breakout_type"]
        breakout_size = breakout["breakout_size"]

        # 7. Evaluation and Signal Verification
        session = self.get_current_session()
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # Print detailed iteration status
        print(f"\n[{now_str}] --- SATS V4 Iteration Start ---")
        print(f"[{now_str}] Price: {df_entry['close'].iloc[-1]:.2f} | Spread: {current_spread_pips:.1f} pips | Session: {session}")
        print(f"[{now_str}] Trend bias (M15 Macro): {macro_trend['direction']} (Strength: {macro_trend['strength']:.1f})")
        print(f"[{now_str}] Trend bias (M5 Entry): {entry_trend['direction']} (Strength: {entry_trend['strength']:.1f})")
        print(f"[{now_str}] Structure: Support: {support} | Resistance: {resistance} | Quality: {struct_quality:.2f}")
        print(f"[{now_str}] Breakout Check: Type: {breakout_type} | Size: {breakout_size:.2f} | Valid: {is_valid_breakout}")

        if is_valid_breakout and self.last_processed_time != completed_candle_time:
            # We have a valid breakout candle close
            direction = "BUY" if breakout_type == "BUY_BREAKOUT" else "SELL"
            
            # Generate Setup Score and Category (Passing M5 trend age for potential penalty)
            setup = self.probability_engine.generate_setup_score(df_entry, entry_trend["strength"], struct_quality, direction, entry_trend.get("age", 0))
            setup_score = setup["score"]
            setup_category = setup["category"]
            risk_pct = setup["risk_pct"]

            print(f"[{now_str}] Valid breakout detected! Setup Score: {setup_score:.1f} ({setup_category}) | Continuous Risk: {risk_pct * 100.0:.3f}%")

            if setup_category != "Reject":
                # Ensure alignment with Macro M15 Trend Direction
                # V4 Entry Workflow: M15 Trend direction must align with breakout direction
                macro_direction_aligns = (direction == "BUY" and macro_trend["direction"] == "BUY") or \
                                         (direction == "SELL" and macro_trend["direction"] == "SELL")
                
                # Intermediate/Entry M5 Trend direction must also align
                entry_direction_aligns = (direction == "BUY" and entry_trend["direction"] == "BUY") or \
                                         (direction == "SELL" and entry_trend["direction"] == "SELL")

                if not macro_direction_aligns:
                    print(f"[{now_str}] Entry rejected: Macro M15 trend direction '{macro_trend['direction']}' does not align with breakout direction '{direction}'")
                elif not entry_direction_aligns:
                    print(f"[{now_str}] Entry rejected: M5 entry trend direction '{entry_trend['direction']}' does not align with breakout direction '{direction}'")
                else:
                    # Session & drawdown & spread checks via RiskEngine (now conditional on active trend direction)
                    trading_allowed = self.risk_engine.is_trading_allowed(self.config.SYMBOL, current_spread_pips, entry_trend["direction"])
                    if trading_allowed:
                        print(f"[{now_str}] RISK PASSED: Executing {direction} order...")
                        order_type = mt5.ORDER_TYPE_BUY if direction == "BUY" else mt5.ORDER_TYPE_SELL
                        self.execute_trade(
                            order_type=order_type,
                            current_bar=df_entry.iloc[-2],  # Completed candle
                            atr=entry_trend["atr"],
                            macro_direction=macro_trend["direction"],
                            trend_strength=entry_trend["strength"],
                            structure_type=structure["latest_swing_type"] or "NONE",
                            breakout_size=breakout_size,
                            breakout_prob=setup["breakout_prob"],
                            setup_score=setup_score,
                            setup_category=setup_category,
                            risk_pct=risk_pct,
                            session=session,
                            support=support,
                            resistance=resistance,
                            current_spread=current_spread_pips
                        )
                        self.last_processed_time = completed_candle_time
                    else:
                        print(f"[{now_str}] Entry blocked by RiskEngine rules.")
            else:
                print(f"[{now_str}] Entry rejected: Setup Category is Reject (Score: {setup_score:.1f})")


    def get_key_levels(self, symbol: str) -> Tuple[float, float, float, float]:
        pdh, pdl, pwh, pwl = None, None, None, None
        try:
            if not self.mt5_connector.ensure_connected():
                return pdh, pdl, pwh, pwl
            
            rates_d1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 1, 1)
            if rates_d1 is not None and len(rates_d1) > 0:
                pdh = float(rates_d1[0]['high'])
                pdl = float(rates_d1[0]['low'])
                
            rates_w1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_W1, 1, 1)
            if rates_w1 is not None and len(rates_w1) > 0:
                pwh = float(rates_w1[0]['high'])
                pwl = float(rates_w1[0]['low'])
        except Exception as e:
            print(f"Error fetching key levels for {symbol}: {e}")
        return pdh, pdl, pwh, pwl

    def calculate_level_distances(self, entry_price: float, pdh: float, pdl: float, pwh: float, pwl: float, symbol: str) -> Tuple[float, float, float, float]:
        try:
            symbol_info = self.mt5_connector.get_symbol_info(symbol)
            point = symbol_info.point if symbol_info is not None else 0.01
            # 1 pip on XAUUSD is 0.10 price distance.
            pip_size = 10.0 * point
            
            dist_pdh = round(abs(entry_price - pdh) / pip_size, 2) if pdh is not None else None
            dist_pdl = round(abs(entry_price - pdl) / pip_size, 2) if pdl is not None else None
            dist_pwh = round(abs(entry_price - pwh) / pip_size, 2) if pwh is not None else None
            dist_pwl = round(abs(entry_price - pwl) / pip_size, 2) if pwl is not None else None
            
            return dist_pdh, dist_pdl, dist_pwh, dist_pwl
        except Exception as e:
            print(f"Error calculating level distances: {e}")
            return None, None, None, None

    def execute_trade(self, order_type: int, current_bar, atr: float, macro_direction: str, 
                      trend_strength: float, structure_type: str, breakout_size: float, 
                      breakout_prob: float, setup_score: float, setup_category: str, 
                      risk_pct: float, session: str, support: float, resistance: float,
                      current_spread: float):
        symbol = self.config.SYMBOL
        entry_price = current_bar['close']
        direction_val = 1 if order_type == mt5.ORDER_TYPE_BUY else -1

        # Calculate Stop Loss & Dynamic Take Profit (V4 target: nearest swing high/low or 2 ATR)
        sl, tp = self.risk_engine.calculate_sl_tp(symbol, direction_val, entry_price, atr, support, resistance)
        
        # Calculate dynamic lot sizing using effective risk percent (smooth continuous risk)
        account_info = self.mt5_connector.get_account_info()
        sl_pips = abs(entry_price - sl) / 0.10 # sl distance in pips
        lot = self.risk_engine.calculate_lot_size(symbol, account_info.balance, sl_pips, risk_pct)
        
        if lot:
            result = self.mt5_connector.place_order(symbol, order_type, lot, price=None, sl=sl, tp=tp, comment="SATS V4")
            if result:
                pdh, pdl, pwh, pwl = self.get_key_levels(symbol)
                dist_pdh, dist_pdl, dist_pwh, dist_pwl = self.calculate_level_distances(result.price, pdh, pdl, pwh, pwl, symbol)
                entry_hour_utc = datetime.now(timezone.utc).hour

                # Effective risk calculation
                effective_risk_pct = risk_pct
                risk_amount = account_info.balance * effective_risk_pct

                self.data_logger.log_trade({
                    "entry_time": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    "symbol": symbol,
                    "direction": "BUY" if order_type == mt5.ORDER_TYPE_BUY else "SELL",
                    "entry_price": result.price,
                    "sl": sl,
                    "stop_loss": sl,
                    "tp": tp,
                    "take_profit": tp,
                    "lot": lot,
                    "m15_trend": macro_direction,
                    "status": "OPEN",
                    "ticket": result.order,
                    "session": session,
                    "regime": setup_category, # Log category as regime for CSV compatibility
                    "regime_norm_vol": round(atr / 0.10, 2), # ATR in pips for convenience
                    "regime_norm_trend": round(trend_strength, 2),
                    "tqi": trend_strength,
                    "er": None,
                    "atr_ratio": None,
                    "volume_score": None,
                    "confidence_score": setup_score,
                    "box_size": None,
                    "exit_type": None,
                    "rr_achieved": None,
                    "intended_entry_price": entry_price,
                    "realized_slippage": round(result.price - entry_price if order_type == mt5.ORDER_TYPE_BUY else entry_price - result.price, 2),
                    "breakout_prob": breakout_prob,
                    "breakout_probability": breakout_prob,
                    "pdh": pdh,
                    "pdl": pdl,
                    "pwh": pwh,
                    "pwl": pwl,
                    "dist_to_pdh_pips": dist_pdh,
                    "dist_to_pdl_pips": dist_pdl,
                    "dist_to_pwh_pips": dist_pwh,
                    "dist_to_pwl_pips": dist_pwl,
                    "entry_hour_utc": entry_hour_utc,
                    # V4 statistical columns
                    "trend_strength": trend_strength,
                    "structure_type": structure_type,
                    "breakout_size": breakout_size,
                    "spread": current_spread,
                    "risk_pct": effective_risk_pct,
                    "risk_amount": risk_amount,
                    "r_multiple": None,
                    "mfe": 0.0,
                    "mae": 0.0,
                    "exit_reason": None,
                    "basket_stats": f"RiskMultiplier: {risk_mult}"
                })

    def sync_closed_trades(self):
        log_path = self.data_logger.log_path
        if not os.path.exists(log_path):
            return
            
        try:
            df = pd.read_csv(log_path)
            if df.empty or 'status' not in df.columns or not (df['status'] == 'OPEN').any():
                return
                
            if not self.mt5_connector.ensure_connected():
                return
                
            now = datetime.now()
            yesterday = now - timedelta(days=3)
            deals = mt5.history_deals_get(yesterday, now)
            if deals is None or len(deals) == 0:
                return
                
            closed_deals = [d for d in deals if getattr(d, 'magic', 0) == 123456]
            if not closed_deals:
                return
                
            # Cast empty/target columns to avoid dtype warnings
            for col in ['exit_time', 'status', 'exit_type', 'rr_achieved', 'realized_slippage', 'exit_reason', 'mfe', 'mae']:
                if col in df.columns:
                    df[col] = df[col].astype(object)
                
            deal_by_order = {d.order: d for d in closed_deals}
            deals_by_pos = {}
            for d in closed_deals:
                pos_id = d.position_id
                if pos_id not in deals_by_pos:
                    deals_by_pos[pos_id] = []
                deals_by_pos[pos_id].append(d)

            csv_tickets = set(df['ticket'].dropna().unique())
            updated = False

            for idx, row in df.iterrows():
                if row['status'] != 'OPEN':
                    continue
                ticket = row['ticket']
                if pd.isna(ticket):
                    continue
                ticket = int(ticket)
                
                if ticket in deal_by_order:
                    d = deal_by_order[ticket]
                    pos_id = d.position_id
                    pos_deals = deals_by_pos.get(pos_id, [])
                    
                    if d.entry in [1, 2]: # OUT deal
                        profit = d.profit + d.commission + d.swap
                        exit_time = datetime.fromtimestamp(d.time).strftime('%Y-%m-%d %H:%M:%S')
                        df.at[idx, 'exit_price'] = d.price
                        df.at[idx, 'exit_time'] = exit_time
                        df.at[idx, 'profit'] = profit
                        df.at[idx, 'status'] = 'CLOSED'
                        
                        # Determine exit type and reason
                        sl_val = float(row['sl']) if not pd.isna(row['sl']) else 0.0
                        tp_val = float(row['tp']) if not pd.isna(row['tp']) else 0.0
                        entry_p = float(row['entry_price'])
                        sl_dist = abs(entry_p - sl_val) if sl_val > 0 else 1.0

                        rr = round((d.price - entry_p) / sl_dist if row['direction'] == 'BUY' else (entry_p - d.price) / sl_dist, 2)
                        df.at[idx, 'rr_achieved'] = rr
                        df.at[idx, 'r_multiple'] = rr

                        # MFE / MAE mapping from engine memory
                        mfe, mae, engine_reason = self.trade_management.get_mfe_mae(ticket)
                        df.at[idx, 'mfe'] = mfe
                        df.at[idx, 'mae'] = mae

                        if engine_reason != "UNKNOWN":
                            exit_reason = engine_reason
                        else:
                            # Classify based on execution price proximity
                            if abs(d.price - sl_val) <= 0.05:
                                exit_reason = "SL"
                            elif abs(d.price - tp_val) <= 0.05:
                                exit_reason = "TP"
                            elif abs(d.price - entry_p) <= 0.05:
                                exit_reason = "BREAKEVEN"
                            else:
                                exit_reason = "TRAILING"

                        df.at[idx, 'exit_type'] = exit_reason
                        df.at[idx, 'exit_reason'] = exit_reason
                        updated = True
                        print(f"Synced closed OUT trade for ticket {ticket}. Reason: {exit_reason}, Profit: {profit:.2f}")
                    
                    elif d.entry == 0: # IN deal
                        out_deals = [od for od in pos_deals if od.entry in [1, 2]]
                        unmapped_out_deals = [od for od in out_deals if od.order not in csv_tickets]
                        
                        if unmapped_out_deals:
                            exit_deal = unmapped_out_deals[0]
                            direction_factor = 1 if row['direction'] == 'BUY' else -1
                            profit = (exit_deal.price - row['entry_price']) * row['lot'] * 100 * direction_factor
                            exit_time = datetime.fromtimestamp(exit_deal.time).strftime('%Y-%m-%d %H:%M:%S')
                            
                            df.at[idx, 'exit_price'] = exit_deal.price
                            df.at[idx, 'exit_time'] = exit_time
                            df.at[idx, 'profit'] = round(profit, 2)
                            df.at[idx, 'status'] = 'CLOSED'
                            
                            sl_val = float(row['sl']) if not pd.isna(row['sl']) else 0.0
                            tp_val = float(row['tp']) if not pd.isna(row['tp']) else 0.0
                            entry_p = float(row['entry_price'])
                            sl_dist = abs(entry_p - sl_val) if sl_val > 0 else 1.0

                            rr = round((exit_deal.price - entry_p) / sl_dist if row['direction'] == 'BUY' else (entry_p - exit_deal.price) / sl_dist, 2)
                            df.at[idx, 'rr_achieved'] = rr
                            df.at[idx, 'r_multiple'] = rr

                            mfe, mae, engine_reason = self.trade_management.get_mfe_mae(ticket)
                            df.at[idx, 'mfe'] = mfe
                            df.at[idx, 'mae'] = mae

                            if engine_reason != "UNKNOWN":
                                exit_reason = engine_reason
                            else:
                                if abs(exit_deal.price - sl_val) <= 0.05:
                                    exit_reason = "SL"
                                elif abs(exit_deal.price - tp_val) <= 0.05:
                                    exit_reason = "TP"
                                elif abs(exit_deal.price - entry_p) <= 0.05:
                                    exit_reason = "BREAKEVEN"
                                else:
                                    exit_reason = "TRAILING"

                            df.at[idx, 'exit_type'] = exit_reason
                            df.at[idx, 'exit_reason'] = exit_reason
                            updated = True
                            print(f"Synced closed IN trade for ticket {ticket} via matching. Reason: {exit_reason}, Profit: {profit:.2f}")
                        elif out_deals:
                            # Proportional exit mapped separately
                            df.at[idx, 'profit'] = 0.0
                            df.at[idx, 'status'] = 'CLOSED'
                            df.at[idx, 'exit_type'] = "TIMEOUT"
                            df.at[idx, 'exit_reason'] = "TIMEOUT"
                            df.at[idx, 'rr_achieved'] = 0.0
                            updated = True
                            print(f"Synced closed IN trade for ticket {ticket} with 0.0 profit.")
                            
            if updated:
                df.to_csv(log_path, index=False)
        except Exception as e:
            print(f"Error syncing closed trades: {e}")
