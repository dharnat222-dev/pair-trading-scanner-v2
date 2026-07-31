"""
Professional Pair Trading Backtester V17.2 - WALK-FORWARD BACKTEST
===============================================================================
- Uses pair_engine.py as SINGLE SOURCE OF TRUTH (same as scanner.py)
- TRUE walk-forward: every day scans all pairs using ONLY historical data up to that day
- NO LOOK-AHEAD bias
- Entry only when Entry_Status == "✅ ENTRY"
- ACTUAL PRICE-BASED PnL (not Z-score based)
- Tracks exits, P&L, and performance metrics
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
import os
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
warnings.filterwarnings('ignore')

# ==================== IMPORT FROM PAIR ENGINE ====================
try:
    from pair_engine import (
        PairAnalyzer, STATIC_FNO_STOCKS, BAD_TICKERS,
        CORRELATION_THRESHOLD, COINTEGRATION_THRESHOLD,
        ZSCORE_ENTRY, MIN_NET_SCORE, ROLLING_WINDOW,
        ADF_THRESHOLD, BETA_MIN, BETA_MAX,
        VOLATILITY_THRESHOLD, LIQUIDITY_THRESHOLD,
        CORRELATION_DAYS
    )
    print(f"✅ Using pair_engine.py as source of truth")
except ImportError:
    print("❌ pair_engine.py not found. Please ensure pair_engine.py exists.")
    exit(1)

# ==================== CONFIGURATION ====================
BACKTEST_YEARS = 2
MAX_HOLDING_DAYS = 10
DEBUG_MODE = True
POSITION_SIZE = 1  # 1 lot (equal weight)

# ==================== TICKERS ====================
def get_ticker_universe():
    try:
        from pair_engine import get_ticker_universe
        return get_ticker_universe()
    except:
        return [s for s in STATIC_FNO_STOCKS if s not in BAD_TICKERS]

TICKERS = get_ticker_universe()
print(f"📊 Total stocks loaded: {len(TICKERS)}")

# ==================== DATA FETCHING ====================
def fetch_historical_data(tickers, start_date, end_date):
    print(f"📥 Downloading data from {start_date} to {end_date}...")
    close_data = {}
    volume_data = {}
    total = len(tickers)
    for i, ticker in enumerate(tickers, 1):
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 50:
                clean = ticker.replace('.NS', '')
                close_data[clean] = hist['Close']
                volume_data[clean] = hist['Volume']
            if i % 20 == 0:
                print(f"    Downloaded {i}/{total} stocks ({len(close_data)} successful)")
        except:
            continue
    print(f"    ✅ Loaded {len(close_data)} stocks")
    close_df = pd.DataFrame(close_data).dropna()
    volume_df = pd.DataFrame(volume_data).dropna()
    return close_df, volume_df

# ==================== BACKTEST ENGINE ====================
def run_backtest():
    print("=" * 80)
    print("📊 PAIR TRADING BACKTESTER V17.2 - WALK-FORWARD (PRICE PNL)")
    print("=" * 80)
    print("📋 FILTERS (FROM PAIR ENGINE):")
    print(f"   • Sector filter: ON")
    print(f"   • Correlation ≥ {CORRELATION_THRESHOLD}")
    print(f"   • Rolling Correlation ≥ 0.50")
    print(f"   • Cointegration p ≤ {COINTEGRATION_THRESHOLD}")
    print(f"   • Beta ({BETA_MIN}-{BETA_MAX})")
    print(f"   • ADF p ≤ {ADF_THRESHOLD}")
    print(f"   • Volatility ≤ {VOLATILITY_THRESHOLD}")
    print(f"   • Liquidity ≥ {LIQUIDITY_THRESHOLD}")
    print(f"   • Net Score ≥ {MIN_NET_SCORE}")
    print(f"   • Z-Score ≥ ±{ZSCORE_ENTRY} for entry")
    print(f"   • Max Holding: {MAX_HOLDING_DAYS} days")
    print("=" * 80)

    end_date = datetime.now()
    start_date = end_date - timedelta(days=365*BACKTEST_YEARS)

    close_df, volume_df = fetch_historical_data(TICKERS, start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d"))
    if close_df.empty:
        print("❌ No data available")
        return

    tickers = list(close_df.columns)
    print(f"\n✅ Loaded {len(tickers)} stocks")
    print(f"📅 Testing period: {close_df.index[0].strftime('%Y-%m-%d')} to {close_df.index[-1].strftime('%Y-%m-%d')} ({len(close_df)} days)")

    total_pairs = len(tickers) * (len(tickers) - 1) // 2
    print(f"🔍 Scanning {total_pairs:,} pairs daily...")

    analyzer = PairAnalyzer()
    trades = []
    active_trades = {}
    filter_counts = {
        'Sector': 0, 'Length': 0, 'Correlation': 0, 'RollCorr': 0,
        'Cointegration': 0, 'Beta': 0, 'ADF': 0, 'Volatility': 0,
        'Liquidity': 0, 'NetScore': 0, 'Passed': 0, 'Total': 0
    }

    start_backtest_idx = 365

    for date_idx in range(start_backtest_idx, len(close_df)):
        current_date = close_df.index[date_idx]
        if date_idx % 30 == 0:
            print(f"    Processing {current_date.strftime('%Y-%m-%d')} ({date_idx}/{len(close_df)})")

        # ----- EXIT CHECKS -----
        expired_trades = []
        for trade_id, trade in active_trades.items():
            trade['holding_days'] += 1
            try:
                t1 = trade['ticker1']
                t2 = trade['ticker2']
                s1 = close_df[t1].iloc[:date_idx+1]
                s2 = close_df[t2].iloc[:date_idx+1]
                beta = trade['beta']
                spread = s1.iloc[-1] - beta * s2.iloc[-1]
                rolling_mean = trade['entry_spread']
                rolling_std = trade['entry_std']
                current_z = (spread - rolling_mean) / rolling_std if rolling_std != 0 else 0

                entry_z = trade['entry_z']
                
                # Calculate actual price-based PnL
                price1_entry = trade['entry_price1']
                price2_entry = trade['entry_price2']
                price1_exit = s1.iloc[-1]
                price2_exit = s2.iloc[-1]

                if trade['action'] == 'BUY_SPREAD':
                    # LONG Ticker1, SHORT Ticker2
                    pnl = ((price1_exit - price1_entry) / price1_entry - 
                           (price2_exit - price2_entry) / price2_entry) * 100
                else:
                    # SHORT Ticker1, LONG Ticker2
                    pnl = ((price1_entry - price1_exit) / price1_entry + 
                           (price2_exit - price2_entry) / price2_entry) * 100

                exit_reason = None
                exit_z = current_z

                if (trade['entry_z'] > 0 and current_z <= 0) or (trade['entry_z'] < 0 and current_z >= 0):
                    exit_reason = "Z_TO_ZERO"
                    exit_z = 0
                elif trade['holding_days'] >= MAX_HOLDING_DAYS:
                    exit_reason = "MAX_HOLDING"
                elif abs(current_z - entry_z) >= 2.0:
                    exit_reason = "STOP_LOSS"

                if exit_reason:
                    trade['exit_date'] = current_date
                    trade['exit_z'] = exit_z
                    trade['pnl'] = pnl
                    trade['exit_price1'] = price1_exit
                    trade['exit_price2'] = price2_exit
                    trade['exit_reason'] = exit_reason
                    expired_trades.append(trade_id)
                    trades.append(trade)
            except:
                trade['exit_date'] = current_date
                trade['exit_z'] = trade['entry_z']
                trade['pnl'] = 0
                trade['exit_reason'] = "ERROR"
                expired_trades.append(trade_id)
                trades.append(trade)

        for trade_id in expired_trades:
            del active_trades[trade_id]

        # ----- ENTRY SCAN -----
        close_subset = close_df.iloc[:date_idx+1]
        volume_subset = volume_df.iloc[:date_idx+1]
        
        qualified_pairs = []
        for i in range(len(tickers)):
            for j in range(i+1, len(tickers)):
                t1 = tickers[i]
                t2 = tickers[j]
                pair_key = f"{t1}_{t2}"
                if pair_key in active_trades:
                    continue

                result, stage = analyzer.analyze_pair(t1, t2, close_subset, volume_subset)
                filter_counts['Total'] += 1
                
                if result is not None and result['Entry_Status'] == "✅ ENTRY":
                    filter_counts['Passed'] += 1
                    qualified_pairs.append(result)
                else:
                    if stage in filter_counts:
                        filter_counts[stage] += 1

        for pair in qualified_pairs:
            pair_key = f"{pair['Ticker1']}_{pair['Ticker2']}"
            if pair_key in active_trades:
                continue

            zscore = pair['Z_Score']
            action = 'SELL_SPREAD' if zscore > 0 else 'BUY_SPREAD'
            
            # Get entry prices
            price1 = close_df[pair['Ticker1']].iloc[date_idx]
            price2 = close_df[pair['Ticker2']].iloc[date_idx]
            
            trade = {
                'ticker1': pair['Ticker1'],
                'ticker2': pair['Ticker2'],
                'entry_date': current_date,
                'entry_z': zscore,
                'entry_spread': pair['Rolling_Mean'],
                'entry_std': pair['Rolling_Std'],
                'entry_price1': price1,
                'entry_price2': price2,
                'beta': pair['Beta'],
                'action': action,
                'correlation': pair['Correlation'],
                'net_score': pair['Net_Score'],
                'holding_days': 0,
                'exit_date': None,
                'exit_z': None,
                'pnl': None,
                'exit_price1': None,
                'exit_price2': None,
                'exit_reason': None
            }
            active_trades[pair_key] = trade

    # Close remaining
    for trade in active_trades.values():
        trade['exit_date'] = close_df.index[-1]
        trade['exit_z'] = trade['entry_z']
        trade['pnl'] = 0
        trade['exit_reason'] = "END_OF_BACKTEST"
        trades.append(trade)

    # ===== ANALYZE RESULTS =====
    print(f"\n📊 Analyzing {len(trades)} trades...")

    if not trades:
        print("❌ No trades executed.")
        return

    df_trades = pd.DataFrame(trades)

    # Remove timezone for Excel
    if 'entry_date' in df_trades.columns:
        df_trades['entry_date'] = df_trades['entry_date'].dt.tz_localize(None)
    if 'exit_date' in df_trades.columns:
        df_trades['exit_date'] = df_trades['exit_date'].dt.tz_localize(None)

    winning_trades = df_trades[df_trades['pnl'] > 0]
    losing_trades = df_trades[df_trades['pnl'] < 0]
    total_trades = len(df_trades)
    wins = len(winning_trades)
    losses = len(losing_trades)
    win_rate = wins / total_trades * 100 if total_trades > 0 else 0

    avg_return = df_trades['pnl'].mean()
    avg_win = winning_trades['pnl'].mean() if wins > 0 else 0
    avg_loss = losing_trades['pnl'].mean() if losses > 0 else 0
    largest_winner = winning_trades['pnl'].max() if wins > 0 else 0
    largest_loser = losing_trades['pnl'].min() if losses > 0 else 0
    avg_holding_days = df_trades['holding_days'].mean()

    gross_profit = winning_trades['pnl'].sum() if wins > 0 else 0
    gross_loss = abs(losing_trades['pnl'].sum()) if losses > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
    expectancy = avg_return

    # Equity curve and drawdown
    df_trades = df_trades.sort_values('exit_date')
    df_trades['cumulative_pnl'] = df_trades['pnl'].cumsum()
    df_trades['running_max'] = df_trades['cumulative_pnl'].expanding().max()
    df_trades['drawdown'] = df_trades['cumulative_pnl'] - df_trades['running_max']
    max_drawdown = df_trades['drawdown'].min()

    # Sharpe ratio
    daily_returns = df_trades['pnl'] / df_trades['holding_days']
    sharpe = daily_returns.mean() / daily_returns.std() * np.sqrt(252) if daily_returns.std() > 0 else 0

    avg_z_entry = df_trades['entry_z'].mean()
    avg_z_exit = df_trades['exit_z'].mean()

    # ===== DEBUG REPORT =====
    if DEBUG_MODE:
        print("\n" + "="*60)
        print("📊 FILTER-WISE PAIR COUNT REPORT (TOTAL SCANS):")
        print("="*60)
        total_scans = filter_counts['Total']
        print(f"🔄 Total scans                   : {total_scans:,}")
        print(f"❌ Failed at Sector              : {filter_counts['Sector']:,}")
        print(f"❌ Failed at Length/Data         : {filter_counts['Length']:,}")
        print(f"❌ Failed at Correlation (≥{CORRELATION_THRESHOLD})   : {filter_counts['Correlation']:,}")
        print(f"❌ Failed at Rolling Corr (≥0.50): {filter_counts['RollCorr']:,}")
        print(f"❌ Failed at Cointegration (p≤{COINTEGRATION_THRESHOLD}): {filter_counts['Cointegration']:,}")
        print(f"❌ Failed at Beta (0.5-1.5)      : {filter_counts['Beta']:,}")
        print(f"❌ Failed at ADF (p≤0.10)        : {filter_counts['ADF']:,}")
        print(f"❌ Failed at Volatility (≤0.60)  : {filter_counts['Volatility']:,}")
        print(f"❌ Failed at Liquidity (≥50k)    : {filter_counts['Liquidity']:,}")
        print(f"❌ Failed at Net Score (≥{MIN_NET_SCORE}): {filter_counts['NetScore']:,}")
        print("-" * 60)
        print(f"✅ QUALIFIED PAIRS                : {filter_counts['Passed']:,}")
        print("="*60)

        filter_counts_agg = {
            'Sector': filter_counts['Sector'],
            'Correlation': filter_counts['Correlation'],
            'Rolling Corr': filter_counts['RollCorr'],
            'Cointegration': filter_counts['Cointegration'],
            'Beta': filter_counts['Beta'],
            'ADF': filter_counts['ADF'],
            'Volatility': filter_counts['Volatility'],
            'Liquidity': filter_counts['Liquidity'],
            'NetScore': filter_counts['NetScore']
        }
        if any(v > 0 for v in filter_counts_agg.values()):
            max_filter = max(filter_counts_agg, key=filter_counts_agg.get)
            print(f"\n💡 🚨 MOST AGGRESSIVE FILTER: '{max_filter}' (killed {filter_counts_agg[max_filter]:,} scans)")
        print("="*60 + "\n")

    # ===== SAVE RESULTS =====
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    df_trades.to_excel(f"{output_dir}/trade_log.xlsx", index=False)
    print(f"    ✓ trade_log.xlsx ({total_trades} trades)")

    results_df = pd.DataFrame({
        'Metric': [
            'Total Trades', 'Winning Trades', 'Losing Trades', 'Win Rate (%)',
            'Average Return (%)', 'Average Win (%)', 'Average Loss (%)',
            'Average Holding Days', 'Maximum Drawdown (%)', 'Profit Factor',
            'Sharpe Ratio', 'Expectancy (%)', 'Average Z Entry', 'Average Z Exit',
            'Largest Winner (%)', 'Largest Loser (%)'
        ],
        'Value': [
            total_trades, wins, losses, round(win_rate, 2),
            round(avg_return, 2), round(avg_win, 2), round(avg_loss, 2),
            round(avg_holding_days, 2), round(max_drawdown, 2),
            round(profit_factor, 2), round(sharpe, 2), round(expectancy, 2),
            round(avg_z_entry, 2), round(avg_z_exit, 2),
            round(largest_winner, 2), round(largest_loser, 2)
        ]
    })
    results_df.to_excel(f"{output_dir}/backtest_results.xlsx", index=False)
    print(f"    ✓ backtest_results.xlsx")

    pair_performance = df_trades.groupby(['ticker1', 'ticker2']).agg({
        'pnl': ['count', 'sum', 'mean'],
        'holding_days': 'mean'
    }).round(2)
    pair_performance.columns = ['Trades', 'Total_PnL', 'Avg_PnL', 'Avg_Holding']
    pair_performance = pair_performance.sort_values('Total_PnL', ascending=False).head(10)
    pair_performance.to_excel(f"{output_dir}/backtest_summary.xlsx")
    print(f"    ✓ backtest_summary.xlsx")

    # ===== CONSOLE SUMMARY =====
    print("\n" + "=" * 80)
    print("📈 BACKTEST COMPLETE!")
    print("=" * 80)
    print(f"    Total Trades: {total_trades}")
    print(f"    Winning Trades: {wins}")
    print(f"    Losing Trades: {losses}")
    print(f"    Win Rate: {win_rate:.2f}%")
    print(f"    Average Return: {avg_return:.2f}%")
    print(f"    Profit Factor: {profit_factor:.2f}")
    print(f"    Sharpe Ratio: {sharpe:.2f}")
    print(f"    Max Drawdown: {max_drawdown:.2f}%")
    print(f"    Avg Holding Days: {avg_holding_days:.2f}")
    print("=" * 80)

    if not pair_performance.empty:
        print("\n📈 TOP 10 PERFORMING PAIRS:")
        print(pair_performance.to_string())
    print("=" * 80)

if __name__ == "__main__":
    run_backtest()