import os
import sys
import argparse
import pandas as pd
import numpy as np

def calculate_win_rate(group):
    """Calculate the percentage of trades with profit > 0."""
    series = group['profit'] if isinstance(group, pd.DataFrame) else group
    total_trades = len(series.dropna())
    if total_trades == 0:
        return 0.0
    winning_trades = (series > 0).sum()
    return winning_trades / total_trades

def calculate_profit_factor(group):
    """Calculate profit factor (gross profits / gross losses)."""
    series = group['profit'] if isinstance(group, pd.DataFrame) else group
    gross_profits = series[series > 0].sum()
    gross_losses = abs(series[series < 0].sum())
    if gross_losses == 0:
        if gross_profits > 0:
            return float('inf')
        return 0.0
    return gross_profits / gross_losses

def format_currency(val):
    """Format profit/expectancy as currency."""
    if pd.isna(val) or (isinstance(val, float) and np.isnan(val)):
        return "$0.00"
    if val < 0:
        return f"-${abs(val):,.2f}"
    return f"${val:,.2f}"

def format_pf(val):
    """Format profit factor to a clean string."""
    if val == float('inf') or (isinstance(val, float) and np.isinf(val)):
        return "inf"
    return f"{val:,.2f}"


def format_percentage(val):
    """Format win rate to percentage."""
    return f"{val * 100.0:.1f}%"

def calculate_expectancy_details(group):
    series = group['profit'].dropna()
    total_trades = len(series)
    if total_trades == 0:
        return {
            "trades": 0,
            "win_rate": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "expectancy": 0.0
        }
    winners = series[series > 0]
    losers = series[series < 0]
    
    win_rate = len(winners) / total_trades
    avg_win = winners.mean() if len(winners) > 0 else 0.0
    avg_loss = abs(losers.mean()) if len(losers) > 0 else 0.0
    
    # Expected Value = Win Rate * Avg Win - Loss Rate * Avg Loss
    expected_value = win_rate * avg_win - (1 - win_rate) * avg_loss
    return {
        "trades": total_trades,
        "win_rate": win_rate,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "expectancy": expected_value
    }

def print_expectancy_table(df, groupby_key, label):
    print(f"\n* Expectancy by {label}:")
    results = []
    if isinstance(groupby_key, str):
        if groupby_key not in df.columns:
            print(f"  (Column '{groupby_key}' not found in log)")
            return
        grouped = df.groupby(groupby_key, observed=False)
    else:
        grouped = df.groupby(groupby_key, observed=False)

    for name, group in grouped:
        metrics = calculate_expectancy_details(group)
        if metrics["trades"] == 0:
            continue
        results.append({
            label: name,
            "Trades": metrics["trades"],
            "Win Rate": format_percentage(metrics["win_rate"]),
            "Avg Win": format_currency(metrics["avg_win"]),
            "Avg Loss": format_currency(-metrics["avg_loss"]),
            "Expectancy": format_currency(metrics["expectancy"])
        })
    if results:
        df_res = pd.DataFrame(results).set_index(label)
        print(df_res.to_string())
    else:
        print("  No data available.")


def run_analytics(file_path, near_level_pips=10):
    print("=" * 80)
    print("                SATS V2 POST-TRADE ANALYTICS SUMMARY")
    print(f"Target File: {file_path}")
    print(f"NEAR_LEVEL_PIPS Threshold: {near_level_pips} pips")
    print("=" * 80)

    if not os.path.exists(file_path):
        print(f"Error: File '{file_path}' does not exist.")
        return

    try:
        df = pd.read_csv(file_path)
    except Exception as e:
        print(f"Error reading file: {e}")
        return

    if df.empty:
        print("Warning: The trade log file is empty. No trades to analyze.")
        return

    # Filter out active/open trades or rows without profit/exit information
    df_closed = df[df['profit'].notna() & (df['status'] != 'OPEN')].copy()

    total_all = len(df)
    total_closed = len(df_closed)
    print(f"Total Logged Trades: {total_all} (Closed: {total_closed}, Open/Unsynced: {total_all - total_closed})")
    
    if total_closed == 0:
        print("Warning: No closed trades available for analysis.")
        return

    # Normalize session and regime
    if 'session' in df_closed.columns:
        df_closed['session'] = df_closed['session'].fillna('UNKNOWN').astype(str).str.upper()
    else:
        df_closed['session'] = 'UNKNOWN'
        
    if 'regime' in df_closed.columns:
        df_closed['regime'] = df_closed['regime'].fillna('UNKNOWN').astype(str).str.upper()
    else:
        df_closed['regime'] = 'UNKNOWN'

    # 1. SESSION REPORT
    print("\n" + "-" * 80)
    print("1. SESSION REPORT")
    print("-" * 80)
    
    sessions_order = ['ASIA', 'LONDON', 'OVERLAP', 'NEW_YORK']
    session_metrics = []
    
    for session_name in sessions_order:
        group = df_closed[df_closed['session'] == session_name]
        count = len(group)
        if count == 0:
            session_metrics.append({
                'Session': session_name, 'Trades': 0, 'Win Rate': "0.0%",
                'Profit Factor': "0.00", 'Expectancy': "$0.00",
                'Avg Winner': "$0.00", 'Avg Loser': "$0.00"
            })
            continue
            
        win_rate = calculate_win_rate(group)
        pf = calculate_profit_factor(group)
        expectancy = group['profit'].mean()
        
        winners = group[group['profit'] > 0]['profit']
        losers = group[group['profit'] < 0]['profit']
        
        avg_winner = winners.mean() if len(winners) > 0 else 0.0
        avg_loser = losers.mean() if len(losers) > 0 else 0.0
        
        session_metrics.append({
            'Session': session_name,
            'Trades': count,
            'Win Rate': format_percentage(win_rate),
            'Profit Factor': format_pf(pf),
            'Expectancy': format_currency(expectancy),
            'Avg Winner': format_currency(avg_winner),
            'Avg Loser': format_currency(avg_loser)
        })
        
    # Also handle other/unmapped sessions if any exist
    other_sessions = [s for s in df_closed['session'].unique() if s not in sessions_order]
    for session_name in other_sessions:
        group = df_closed[df_closed['session'] == session_name]
        count = len(group)
        if count == 0:
            continue
        win_rate = calculate_win_rate(group)
        pf = calculate_profit_factor(group)
        expectancy = group['profit'].mean()
        
        winners = group[group['profit'] > 0]['profit']
        losers = group[group['profit'] < 0]['profit']
        
        avg_winner = winners.mean() if len(winners) > 0 else 0.0
        avg_loser = losers.mean() if len(losers) > 0 else 0.0
        
        session_metrics.append({
            'Session': session_name,
            'Trades': count,
            'Win Rate': format_percentage(win_rate),
            'Profit Factor': format_pf(pf),
            'Expectancy': format_currency(expectancy),
            'Avg Winner': format_currency(avg_winner),
            'Avg Loser': format_currency(avg_loser)
        })
        
    df_session_report = pd.DataFrame(session_metrics).set_index('Session')
    print(df_session_report.to_string())

    # 2. REGIME REPORT
    print("\n" + "-" * 80)
    print("2. REGIME REPORT")
    print("-" * 80)
    
    regimes_order = ['TRENDING', 'RANGING', 'DEAD', 'EXPLOSIVE']
    regime_metrics = []
    
    for regime_name in regimes_order:
        group = df_closed[df_closed['regime'] == regime_name]
        count = len(group)
        if count == 0:
            regime_metrics.append({
                'Regime': regime_name, 'Trades': 0, 'Win Rate': "0.0%",
                'Profit Factor': "0.00", 'Expectancy': "$0.00"
            })
            continue
            
        win_rate = calculate_win_rate(group)
        pf = calculate_profit_factor(group)
        expectancy = group['profit'].mean()
        
        regime_metrics.append({
            'Regime': regime_name,
            'Trades': count,
            'Win Rate': format_percentage(win_rate),
            'Profit Factor': format_pf(pf),
            'Expectancy': format_currency(expectancy)
        })
        
    # Other/unmapped regimes
    other_regimes = [r for r in df_closed['regime'].unique() if r not in regimes_order]
    for regime_name in other_regimes:
        group = df_closed[df_closed['regime'] == regime_name]
        count = len(group)
        if count == 0:
            continue
        win_rate = calculate_win_rate(group)
        pf = calculate_profit_factor(group)
        expectancy = group['profit'].mean()
        
        regime_metrics.append({
            'Regime': regime_name,
            'Trades': count,
            'Win Rate': format_percentage(win_rate),
            'Profit Factor': format_pf(pf),
            'Expectancy': format_currency(expectancy)
        })
        
    df_regime_report = pd.DataFrame(regime_metrics).set_index('Regime')
    print(df_regime_report.to_string())

    # 3. SESSION x REGIME HEATMAP
    print("\n" + "-" * 80)
    print("3a. SESSION x REGIME WIN RATE HEATMAP")
    print("-" * 80)
    
    def wr_heatmap_func(x):
        return format_percentage(calculate_win_rate(x))
        
    def pf_heatmap_func(x):
        return format_pf(calculate_profit_factor(x))

    try:
        heatmap_wr = df_closed.pivot_table(
            index='session',
            columns='regime',
            values='profit',
            aggfunc=wr_heatmap_func,
            fill_value="0.0%"
        ).reindex(index=sessions_order, columns=regimes_order, fill_value="0.0%")
        print(heatmap_wr.to_string())
    except Exception as e:
        print(f"Could not build Win Rate Heatmap: {e}")

    print("\n" + "-" * 80)
    print("3b. SESSION x REGIME PROFIT FACTOR HEATMAP")
    print("-" * 80)
    try:
        heatmap_pf = df_closed.pivot_table(
            index='session',
            columns='regime',
            values='profit',
            aggfunc=pf_heatmap_func,
            fill_value="0.00"
        ).reindex(index=sessions_order, columns=regimes_order, fill_value="0.00")
        print(heatmap_pf.to_string())
    except Exception as e:
        print(f"Could not build Profit Factor Heatmap: {e}")

    # 4. CONFIDENCE ANALYSIS
    print("\n" + "-" * 80)
    print("4. CONFIDENCE ANALYSIS")
    print("-" * 80)
    
    if 'confidence_score' in df_closed.columns:
        bins = [-float('inf'), 55.0, 60.0, 65.0, 70.0, float('inf')]
        labels = ['<55', '55-60', '60-65', '65-70', '70+']
        df_closed['confidence_bucket'] = pd.cut(df_closed['confidence_score'], bins=bins, labels=labels, right=False)
        
        conf_metrics = []
        for bucket, group in df_closed.groupby('confidence_bucket', observed=False):
            count = len(group)
            win_rate = calculate_win_rate(group)
            pf = calculate_profit_factor(group)
            
            conf_metrics.append({
                'Confidence Bucket': bucket,
                'Trades': count,
                'Win Rate': format_percentage(win_rate),
                'Profit Factor': format_pf(pf)
            })
        df_conf = pd.DataFrame(conf_metrics).set_index('Confidence Bucket')
        print(df_conf.to_string())
    else:
        print("confidence_score column not found in log.")

    # 5. LOCATION ANALYSIS
    print("\n" + "-" * 80)
    print(f"5. LOCATION ANALYSIS (NEAR PDH/PDL LEVEL THRESHOLD: {near_level_pips} PIPS)")
    print("-" * 80)
    
    if 'dist_to_pdh_pips' in df_closed.columns and 'dist_to_pdl_pips' in df_closed.columns:
        d_pdh = df_closed['dist_to_pdh_pips'].fillna(9999.0)
        d_pdl = df_closed['dist_to_pdl_pips'].fillna(9999.0)
        
        df_closed['near_level'] = (d_pdh < near_level_pips) | (d_pdl < near_level_pips)
        
        loc_metrics = []
        for near, group in df_closed.groupby('near_level'):
            count = len(group)
            win_rate = calculate_win_rate(group)
            pf = calculate_profit_factor(group)
            expectancy = group['profit'].mean()
            
            loc_metrics.append({
                'Location Context': "Near PDH/PDL (<10 pips)" if near else "Far From PDH/PDL",
                'Trades': count,
                'Win Rate': format_percentage(win_rate),
                'Profit Factor': format_pf(pf),
                'Expectancy': format_currency(expectancy)
            })
        df_loc = pd.DataFrame(loc_metrics).set_index('Location Context')
        print(df_loc.to_string())
    else:
        print("dist_to_pdh_pips or dist_to_pdl_pips columns not found in log.")

    # TASK 4: TRADE QUALITY REPORT
    print("\n" + "-" * 80)
    print("6. TRADE QUALITY REPORT (TOP 10 CONTEXTS, MIN 10 TRADES)")
    print("-" * 80)
    
    # We group by session and regime
    context_groups = df_closed.groupby(['session', 'regime'])
    context_list = []
    
    for (session_val, regime_val), group in context_groups:
        count = len(group)
        if count < 10:
            continue
        win_rate = calculate_win_rate(group)
        pf = calculate_profit_factor(group)
        expectancy = group['profit'].mean()
        
        context_list.append({
            'Context': f"{session_val} + {regime_val}",
            'Trades': count,
            'Win Rate': win_rate,
            'Profit Factor': pf,
            'Expectancy': expectancy
        })
        
    df_contexts = pd.DataFrame(context_list)
    if not df_contexts.empty:
        # Treat inf as a very high float for sorting, otherwise it sorts alphabetically/poorly
        df_contexts['sort_pf'] = df_contexts['Profit Factor'].apply(lambda x: 999999.0 if x == float('inf') else x)
        df_contexts = df_contexts.sort_values(by=['sort_pf', 'Expectancy'], ascending=[False, False])
        df_contexts = df_contexts.drop(columns=['sort_pf'])
        df_contexts = df_contexts.head(10)
        
        # Format columns for printing
        df_contexts['Win Rate'] = df_contexts['Win Rate'].apply(format_percentage)
        df_contexts['Profit Factor'] = df_contexts['Profit Factor'].apply(format_pf)
        df_contexts['Expectancy'] = df_contexts['Expectancy'].apply(format_currency)
        
        # Display index as 1..10
        df_contexts.index = np.arange(1, len(df_contexts) + 1)
        df_contexts.index.name = 'Rank'
        print(df_contexts.to_string())

    else:
        print("No contexts have at least 10 trades to evaluate for trade quality.")
        
    # 7. EXPECTANCY ANALYTICS DASHBOARD
    print("\n" + "=" * 80)
    print("                SATS V4 POST-TRADE EXPECTANCY ANALYTICS")
    print("=" * 80)

    # A. Expectancy by Session
    print_expectancy_table(df_closed, 'session', 'Session')

    # B. Expectancy by Setup Score (confidence_score)
    if 'confidence_score' in df_closed.columns:
        score_bins = [0.0, 60.0, 70.0, 80.0, 90.0, 100.1]
        score_labels = ['<60 (Reject)', '60-70 (A)', '70-80 (AA)', '80-90 (AAA)', '90+ (AAA+)']
        score_buckets = pd.cut(df_closed['confidence_score'], bins=score_bins, labels=score_labels, right=False)
        print_expectancy_table(df_closed, score_buckets, 'Setup Score Bucket')
    else:
        print("\n* Expectancy by Setup Score:\n  (confidence_score column not found)")

    # C. Expectancy by Trend Strength
    if 'trend_strength' in df_closed.columns:
        strength_bins = [0.0, 30.0, 50.0, 70.0, 90.0, 100.1]
        strength_labels = ['<30 (Weak)', '30-50 (Moderate)', '50-70 (Strong)', '70-90 (Very Strong)', '90+ (Extreme)']
        strength_buckets = pd.cut(df_closed['trend_strength'], bins=strength_bins, labels=strength_labels, right=False)
        print_expectancy_table(df_closed, strength_buckets, 'Trend Strength Bucket')
    else:
        print("\n* Expectancy by Trend Strength:\n  (trend_strength column not found)")

    # D. Expectancy by Breakout Size
    if 'breakout_size' in df_closed.columns:
        bo_bins = [0.0, 0.5, 1.0, 2.0, 999.0]
        bo_labels = ['<0.50 (Small)', '0.50-1.00 (Medium)', '1.00-2.00 (Large)', '2.00+ (Extreme)']
        bo_buckets = pd.cut(df_closed['breakout_size'], bins=bo_bins, labels=bo_labels, right=False)
        print_expectancy_table(df_closed, bo_buckets, 'Breakout Size Bucket')
    else:
        print("\n* Expectancy by Breakout Size:\n  (breakout_size column not found)")

    # E. Expectancy by Structure Type
    print_expectancy_table(df_closed, 'structure_type', 'Structure Type')

    print("=" * 80 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SATS V2 Post-Trade Analytics")
    parser.add_argument(
        "--file", 
        type=str, 
        default=os.path.join("data", "trade_log.csv"), 
        help="Path to the trade log CSV file"
    )
    parser.add_argument(
        "--near-threshold",
        type=float,
        default=10.0,
        help="Pip threshold to define proximity to PDH/PDL levels (default: 10.0)"
    )
    args = parser.parse_args()
    run_analytics(args.file, near_level_pips=args.near_threshold)
