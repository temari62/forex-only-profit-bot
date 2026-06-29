import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional

class StructureEngine:
    def __init__(self, config):
        self.config = config
        self.pivot_strength = getattr(config, 'PIVOT_STRENGTH', 3)

    def detect_swings(self, df: pd.DataFrame) -> Tuple[List[Dict], List[Dict]]:
        """
        Scans DataFrame to detect confirmed Swing Highs and Swing Lows.
        Each swing is a dict: {index, price, type, time, swing_label}
        """
        swing_highs = []
        swing_lows = []
        n = len(df)
        p = self.pivot_strength

        # Scan up to the completed candle (excluding the last active bar at index n-1)
        for i in range(p, n - p):
            high_val = float(df['high'].iloc[i])
            low_val = float(df['low'].iloc[i])

            # Check for Swing High
            is_sh = True
            for j in range(1, p + 1):
                if df['high'].iloc[i - j] >= high_val or df['high'].iloc[i + j] > high_val:
                    is_sh = False
                    break
            if is_sh:
                swing_highs.append({
                    "index": i,
                    "price": high_val,
                    "type": "high",
                    "time": df['time'].iloc[i]
                })

            # Check for Swing Low
            is_sl = True
            for j in range(1, p + 1):
                if df['low'].iloc[i - j] <= low_val or df['low'].iloc[i + j] < low_val:
                    is_sl = False
                    break
            if is_sl:
                swing_lows.append({
                    "index": i,
                    "price": low_val,
                    "type": "low",
                    "time": df['time'].iloc[i]
                })

        # Classify swing highs: HH vs LH
        for idx, sh in enumerate(swing_highs):
            if idx == 0:
                sh["swing_label"] = "HH"  # First high default
            else:
                prev_price = swing_highs[idx - 1]["price"]
                sh["swing_label"] = "HH" if sh["price"] > prev_price else "LH"

        # Classify swing lows: HL vs LL
        for idx, sl in enumerate(swing_lows):
            if idx == 0:
                sl["swing_label"] = "LL"  # First low default
            else:
                prev_price = swing_lows[idx - 1]["price"]
                sl["swing_label"] = "HL" if sl["price"] > prev_price else "LL"

        return swing_highs, swing_lows

    def get_structure(self, df: pd.DataFrame) -> Dict:
        """
        Retrieves structure information for the latest state of the market.
        """
        if len(df) < 20:
            return {
                "support": None,
                "resistance": None,
                "latest_swing_type": None,
                "latest_swing_price": None,
                "structure_quality": 0.5,
                "all_highs": [],
                "all_lows": []
            }

        shs, sls = self.detect_swings(df)

        support = float(sls[-1]["price"]) if sls else None
        resistance = float(shs[-1]["price"]) if shs else None

        # Determine structural directionality (quality score)
        # Ratio of matching trend structure labels (e.g. HH/HL in bullish, LH/LL in bearish)
        structure_quality = 0.5
        all_swings = sorted(shs + sls, key=lambda x: x["index"])

        if len(all_swings) >= 4:
            recent_swings = all_swings[-6:]
            matching = 0
            # Check how consistent the structure labels are
            labels = [s["swing_label"] for s in recent_swings]
            # If we see mostly HH/HL or mostly LH/LL, structure is high quality
            bullish_count = labels.count("HH") + labels.count("HL")
            bearish_count = labels.count("LH") + labels.count("LL")
            structure_quality = max(bullish_count, bearish_count) / len(recent_swings)
        
        latest_swing_type = None
        latest_swing_price = None
        if all_swings:
            latest_swing_type = all_swings[-1]["swing_label"]
            latest_swing_price = all_swings[-1]["price"]

        return {
            "support": support,
            "resistance": resistance,
            "latest_swing_type": latest_swing_type,
            "latest_swing_price": latest_swing_price,
            "structure_quality": float(np.clip(structure_quality, 0.0, 1.0)),
            "all_highs": shs,
            "all_lows": sls
        }
