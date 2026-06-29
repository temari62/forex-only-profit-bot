import os

# Simple .env parser to avoid external dependencies
def load_dotenv(path):
    if os.path.exists(path):
        with open(path, 'r') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if '=' in line:
                    key, val = line.split('=', 1)
                    os.environ[key.strip()] = val.strip()

# Load .env relative to config directory
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(project_root, '.env'))

MT5_LOGIN = int(os.environ.get("MT5_LOGIN", 123456))
MT5_PASSWORD = os.environ.get("MT5_PASSWORD", "your_password")
MT5_SERVER = os.environ.get("MT5_SERVER", "MetaQuotes-Demo")
MT5_PATH = os.environ.get("MT5_PATH", "C:\\Program Files\\MetaTrader 5\\terminal64.exe")

SYMBOL = "XAUUSD"
# Confluence Timeframes
MACRO_TREND_TIMEFRAME = "M15"  # Higher timeframe for trend filter (confluence bias)
CONF_TREND_TIMEFRAME = "M15"    # Intermediate trend filter (since we only use M15 and M5 now)
ENTRY_TIMEFRAME = "M5"         # Primary signal generator, entry trigger, and SL/TP timeframe



# Risk Management
RISK_PER_TRADE_PERCENT = 0.005  # 0.5% risk per trade
SL_ATR_MULTIPLIER = 1.2        # Default Stop Loss ATR multiplier for V2
MAX_SL_ATR_MULTIPLIER = 4  # Maximum Stop Loss of 4 ATR
MAX_SL_PIPS = 50  # Maximum Stop Loss in pips (e.g. 50 pips is $5.00 distance on XAUUSD)
MAX_SPREAD_PIPS = 3.0  # Maximum allowed spread in pips ($0.30 on XAUUSD)

# Take Profit
TP_MODE = "DYNAMIC"            # V4 dynamic TP target: nearest swing H/L or 2 ATR
TP_MULTIPLIER = 1.5           # Default TP multiplier (1.5R) for V2
TP1_MULTIPLIER = 0.5  # Target 0.5R for TP1 (reduced size for quicker take-profit execution)
TP1_PARTIAL_CLOSE_PERCENT = 0.5  # Close 50% of position at TP1
MAX_TP_PIPS = 30  # Maximum Take Profit in pips (e.g. 30 pips is $3.00 distance on XAUUSD)

# Trailing Stop V4
TRAIL_START_ATR = 0.70         # Start trailing when profit reaches 0.70 ATR
TRAIL_DISTANCE_ATR = 0.60      # Trailing stop distance is 0.60 ATR

# Breakout Engine V4
MIN_BREAKOUT_SIZE_ATR = 0.1    # Breakout candle close must exceed structure by 0.1 ATR

# Trade Timeout
TRADE_TIMEOUT_BARS = 100



# SATS Indicator Parameters (from PRD)
ATR_LENGTH = 13
EFFICIENCY_WINDOW = 20
ADAPTATION_STRENGTH = 0.5
QUALITY_INFLUENCE = 0.4
QUALITY_CURVE_POWER = 1.5
ASYMMETRIC_BANDS_STRENGTH = 0.5
ASYMMETRIC_BANDS_ENABLED = True
EFFICIENCY_WEIGHTED_ATR_ENABLED = True

TQI_WEIGHTS = {
    "efficiency": 0.35,
    "volatility": 0.20,
    "structure": 0.25,
    "momentum_persistence": 0.20,
}
STRUCTURE_WINDOW = 20
MOMENTUM_PERSISTENCE_BARS = 10

# Structure Engine & Trend Engine Settings
PIVOT_STRENGTH = 3
MIN_TREND_STRENGTH = 30.0

# SATS V4 Trade Management Settings
BASKET_LOCK_TARGET_R = 3.0      # Close all basket trades if profit reaches +3R
MFE_TRIGGER_R = 1.5             # Trigger MFE protect when price hits +1.5R
MFE_RETRACE_R = 0.5             # Exit MFE trade if price retraces by 0.5R from peak

# Risk Filters
SESSION_FILTER_ENABLED = True
SESSION_START_HOUR = 7  # 07:00 UTC (12:30 PM IST)
SESSION_END_HOUR = 16   # 16:00 UTC (09:30 PM IST)


DAILY_MAX_LOSS_PERCENT = 0.04  # 4% daily max loss ($200 on $5k account)
MAX_CONSECUTIVE_LOSSES = 5


# Breakout Probability Indicator
BREAKOUT_PROBABILITY_ENABLED = True
BREAKOUT_PERCENTAGE_STEP = 0.0005  # 0.05% step between levels for XAUUSD CFD
BREAKOUT_NUM_LINES = 4
BREAKOUT_MIN_PROBABILITY_THRESHOLD = 0.60  # Minimum probability threshold

# Data Storage
TRADE_LOG_FILE = "trade_log.csv"

# Logging
LOG_LEVEL = "INFO"
LOG_FILE = "bot.log"

SESSION_TEST_FILTER_ENABLED = False
DISABLED_SESSIONS = []


CONSECUTIVE_LOSS_COOLDOWN_3 = 30  # Minutes to pause after 3 losses
CONSECUTIVE_LOSS_COOLDOWN_5 = 60  # Minutes to pause after 5 losses

SESSION_HOURS = {
    'Asia': (22, 8),          # 10 PM to 8 AM UTC
    'London': (8, 13),        # 8 AM to 1 PM UTC
    'Overlap': (13, 16),      # 1 PM to 4 PM UTC
    'NewYork': (16, 22)       # 4 PM to 10 PM UTC
}
DISABLED_SESSIONS = []        # Disallowed trading sessions

MIN_CONFIDENCE_SCORE = 55.0   # Confidence threshold (0-100)

# SATS V4 Trend Exhaustion Protection
MAX_TREND_AGE_BARS = 25       # Do not enter breakouts if current trend is older than 25 bars (125 mins)

