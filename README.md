# 🔱 XAUUSD SATS V4 Trading Bot

[![Python Version](https://img.shields.io/badge/python-3.8%20%7C%203.9%20%7C%203.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![MetaTrader 5](https://img.shields.io/badge/MetaTrader-5-darkblue.svg)](https://www.mql5.com/)
[![Status](https://img.shields.io/badge/Status-Active-brightgreen.svg)]()
[![Platform](https://img.shields.io/badge/OS-Windows-lightgrey.svg)]()

An institutional-style, market-structure-driven automated scalping robot for **XAUUSD (Gold) CFD** operating on the MetaTrader 5 (MT5) platform. SATS V4 focuses on high-quality setups, low drawdowns, and strict risk controls optimized for prop firm evaluations.

---

## ⚡ Core Philosophy
Unlike indicator-heavy trading bots, SATS V4 is purely structure-driven and answers only six core questions:
1. **What is the trend?** (Analyzed by the Trend Engine)
2. **Where is structure?** (Detected by the Structure Engine)
3. **Is this breakout real?** (Validated by the Breakout Engine)
4. **What is the probability?** (Scored by the Probability Engine)
5. **Can I safely take the trade?** (Filtered by the Risk Engine)
6. **How should I manage the trade?** (Executed by the Trade Management Engine)

---

## 🔄 System Architecture & Workflow

```mermaid
graph TD
    A[main.py: Entry Loop] -->|Iterates every 60s| B[src/strategy_execution.py]
    B -->|Compute Indicators| C[src/trend_engine.py]
    B -->|Detect Key Pivots & Levels| D[src/structure_engine.py]
    B -->|Validate Candle Breakout| E[src/breakout_engine.py]
    B -->|If Valid Breakout: Generate Setup Score| F[src/probability_engine.py]
    B -->|Check Drawdowns, Sessions, & Spreads| G[src/risk_engine.py]
    B -->|If Risk Passed: Execute Trade| H[mt5_connector.py]
    B -->|Manage Active Exits & Pyramids| I[src/trade_management_engine.py]
    I -->|Modify Server-side Stops/Closes| H
    B -->|Log 40+ Stat Metrics| J[src/data_logger.py]
```

---

## 📂 SATS V4 Modules


### 1. Trend Engine (`src/trend_engine.py`)
Responsible for trend bias, quality, and age calculation using Kaufman Adaptive Bands.
*   **M15 Macro Trend & M5 Intermediate Trend**: SuperTrend bands flip on close.
*   **Kaufman Efficiency Ratio (ER)**: Evaluates trend directionality and congestion.
*   **Trend Quality Index (TQI)**: Composite quality score (0.0 - 1.0) based on Efficiency (35%), Volatility (20%), Structure (25%), and Momentum Persistence (20%).
*   **Trend Strength Score (0-100)**: Weighs TQI and ER to filter low-momentum markets.
*   **Trend Age Exhaustion Filter**: Tracks the age of the trend (in bars) since the last flip. Rejects entries if the trend is older than `MAX_TREND_AGE_BARS` (25 bars / 125 mins) to prevent buying tops/selling bottoms.

### 2. Structure Engine (`src/structure_engine.py`)
Scans price action to map market levels:
*   **Swing Highs & Lows**: Detects pivots using a configurable window (3 bars before/after).
*   **Structure Labels**: Classifies swing relations as Higher Highs (HH), Higher Lows (HL), Lower Highs (LH), and Lower Lows (LL).
*   **Support & Resistance**: Dynamically tracks the latest confirmed swing lows (Support) and swing highs (Resistance).

### 3. Breakout Engine (`src/breakout_engine.py`)
Ensures high-precision entries by validating breaks of structure:
*   **Breakout Size**: Validates if the candle close penetrates support/resistance by at least `MIN_BREAKOUT_SIZE_ATR` (default 0.1 ATR).
*   **Crossing Breakout Verification**: Requires the completed candle to have actually crossed the level (`close[-2] > resistance` and `close[-3] <= resistance` for BUY; `close[-2] < support` and `close[-3] >= support` for SELL). Prevents entering stale/late signals.
*   **Fake Breakout Filter**: Detects wicks that breach levels but fail to close beyond them or do not meet the minimum breakout size.
*   **No Repainting**: Evaluates entries strictly on closed candles (`df.iloc[-2]`).


### 4. Probability Engine (`src/probability_engine.py`)
Combines multiple edges to generate a Setup Score (0-100):
*   **Statistical Breakout Probability**: Analyzes historical outcomes grouped by previous bar color/direction.
*   **ATR Environment**: Checks if the ATR is within standard parameters (avoiding flat markets or volatile news spikes).
*   **Setup Categories**: Classifies entries and scales risk dynamically:
    *   `AAA` (Score >= 80): Full risk (100% of standard risk).
    *   `AA` (Score >= 70): Medium risk (75% of standard risk).
    *   `A` (Score >= 60): Low risk (50% of standard risk).
    *   `Reject` (Score < 60): Rejects execution.

### 5. Risk Engine (`src/risk_engine.py`)
Enforces institutional-grade risk limits:
*   **Spread Filter**: Blocks entries if the spread exceeds `MAX_SPREAD_PIPS` (default 3.0 pips / 30 points on XAUUSD).
*   **Daily Loss Protection**: Halts all activity if daily floating or realized loss exceeds `DAILY_MAX_LOSS_PERCENT` (2%).
*   **Consecutive Loss Breaker**: Cooldown of 30 minutes after 3 consecutive losses, and 60 minutes after 5 consecutive losses.
*   **Anti-Toxic Trading**: Hard protection; Martingale, Grid trading, and Hedging are strictly forbidden.

### 6. Trade Management Engine (`src/trade_management_engine.py`)
Monitors open positions in strict exit priority order (only one action executed per cycle):
1.  **Stop Loss / Target TP**: Server-side safety.
2.  **Basket Lock**: Closes the entire basket (pyramided trades) if total profit reaches target R (e.g. +3R).
3.  **MFE Protection**: If a trade reaches `MFE_TRIGGER_R` (+1.5R) and subsequently retraces by `MFE_RETRACE_R` (-0.5R), it is closed immediately to lock in gains.
4.  **ATR Trailing Stop**: Starts trailing at `TRAIL_START_ATR` (0.70 ATR) with a trailing distance of `TRAIL_DISTANCE_ATR` (0.60 ATR).
5.  **Break-even**: Moves SL to entry price once the price reaches +1R.
*   **Pyramiding Orphan Protection**: If the base trade exits, all child positions are immediately closed to prevent orphaned trades.

---

## 🚀 Setup and Installation

### 1. Prerequisites
*   Windows OS (MT5 requirement)
*   Python 3.8+
*   MetaTrader 5 Desktop Terminal installed

### 2. Installation
Clone the repository and install dependencies:
```bash
git clone https://github.com/techsavvymohan/new_scalper_fx_gold.git
cd new_scalper_fx_gold
pip install -r requirements.txt
```

### 3. Create Environment File
Create a `.env` file at the root of the project:
```env
MT5_LOGIN=your_login_id
MT5_PASSWORD=your_password
MT5_SERVER=your_broker_server_name
MT5_PATH=C:\Program Files\MetaTrader 5\terminal64.exe
```

---


## 📈 SATS V4 Risk and TP/SL Calculations

### A. Dynamic Lot Sizing
Risk is calculated as a fraction of the account balance:
$$\text{Risk Amount} = \text{Account Balance} \times \text{RISK\_PER\_TRADE\_PERCENT} \times \text{Risk Multiplier}$$
$$\text{Lot Size} = \frac{\text{Risk Amount}}{\text{SL in Points} \times \text{Point Value Per Lot}}$$
Aligned dynamically to broker step rules.

### B. Dynamic TP & SL Capping Settings (XAUUSD CFD)
1 pip on XAUUSD corresponds to $0.10 price difference (10 broker points).

| Parameter | Calculation Formula | Typical Value (M5 Volatility) | Hard Maximum Cap |
| :--- | :--- | :--- | :--- |
| **Take Profit (TP)** | `min(2 * ATR, nearest Swing High/Low)` | **15 - 30 pips** ($1.50 - $3.00) | **30 pips** ($3.00) |
| **Stop Loss (SL)** | `1.2 * ATR` | **12 - 25 pips** ($1.20 - $2.50) | **50 pips** ($5.00) |
| **Breakeven Trigger** | Hits +1R (equal to original SL distance) | **12 - 25 pips** ($1.20 - $2.50) | **50 pips** ($5.00) |

---

## 📊 Trade Frequency & Prop Firm Optimization

### Expected Trade Frequency
*   **Trending Sessions (London & NY Overlap)**: **2 to 5 trades per day**.
*   **Consolidation / Range Days**: **0 to 1 trade per day**.
*   **Overall Average**: **1 to 3 trades per day** (highly selective).

### Prop Firm Capital Protection

*   **4% Daily Loss Cutoff**: Daily max loss limit is set to `4%` (`DAILY_MAX_LOSS_PERCENT = 0.04`), which halts the bot at a **$200.00** daily loss on a $5,000 account, leaving a **$50.00** buffer to protect against slippage relative to Blue Guardian's hard 5% ($250) limit.

*   **Consecutive Loss Breaker**: Enforces a 30-minute cooling period after 3 consecutive losses and a 60-minute cooling period after 5 losses to prevent toxic market exposures.
*   **Secure BE / Trailing stops**: Secures positions early (BE at +1R, partial close at +1R) to maintain a smooth equity curve and prevent trailing wins from turning into losses.


## ⚙️ Running the Bot & Reference Commands

### 1. Run the Bot (Daemon)
To start the bot daemon loop (reconnects automatically and checks market every 60s):
```bash
python src/main.py
```

### 2. Verify Integration (Sanity Check)
To check imports, engines, and mock initialization:
```bash
python scratch/validate_integration.py
```

### 3. Run Post-Trade Analytics
To generate profit/loss stats, session heatmaps, and setup quality reports from your trade log CSV:
```bash
python phase1_analytics.py
```

### 4. Manually Reconcile Trade History
To fetch historical server deals from MT5 and sync them with your local logs:
```bash
python scratch/trigger_sync.py
```

---

## 🛠️ Key Customizable Parameters (`config/config.py`)

*   `RISK_PER_TRADE_PERCENT` (Default: `0.005` / 0.5%): Standard risk size per trade.
*   `MAX_TREND_AGE_BARS` (Default: `25` bars): Prevents chasing late breakouts.
*   `MAX_SPREAD_PIPS` (Default: `3.0` pips): Spread safety filter.
*   `DAILY_MAX_LOSS_PERCENT` (Default: `0.02` / 2.0%): Prop firm daily drawdown breaker.
*   `SESSION_START_HOUR` & `SESSION_END_HOUR` (Default: `7` & `16` UTC): Permitted trading session window.
*   `BASKET_LOCK_TARGET_R` (Default: `3.0` R): Target basket R-multiple profit lock.

---

## 🛡️ Disclaimer
Trading financial instruments involves high risk. This software is provided for educational and automation purposes only. Test thoroughly on a demo account before risking real capital.

