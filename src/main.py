import time
import sys
import os

# Add the project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import config
from src.mt5_connector import MT5Connector
from src.strategy_execution import StrategyExecution
from src.data_logger import DataLogger

def main():
    print("=" * 60)
    print("  XAUUSD SATS V4 Scalping Bot — Starting Up")
    print("=" * 60)

    # Initialize MT5 connector
    mt5_conn = MT5Connector(
        login=config.MT5_LOGIN,
        password=config.MT5_PASSWORD,
        server=config.MT5_SERVER,
        path=config.MT5_PATH
    )

    # Keep retrying until connected
    while not mt5_conn.connect(auto_launch=True, max_retries=5, retry_delay=5):
        print("[BOT] Connection failed. Will retry in 30 seconds... (Press Ctrl+C to quit)")
        try:
            time.sleep(30)
        except KeyboardInterrupt:
            print("[BOT] Interrupted by user. Exiting.")
            return

    # Once connected, initialize strategy execution
    data_logger = DataLogger(config)

    strategy = StrategyExecution(
        config=config,
        mt5_connector=mt5_conn,
        data_logger=data_logger
    )

    print("\n[BOT] SATS V4 is running. Press Ctrl+C to stop.\n")

    try:
        while True:
            # Run strategy iteration (manages exits first, then checks entries)
            strategy.run_iteration()
            # Wait for next check (every 60 seconds)
            time.sleep(60)

    except KeyboardInterrupt:
        print("\n[BOT] Stopping bot...")
    finally:
        mt5_conn.disconnect()
        print("[BOT] Shutdown complete.")

if __name__ == "__main__":
    main()
