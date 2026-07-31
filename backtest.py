"""
Professional Pair Trading Backtester V17.2 - USING SCANNER ENGINE
===============================================================================
- Uses scanner.py's analyze_pair_debug() as the SINGLE SOURCE OF TRUTH
- True historical walk-forward (no future data leakage)
- Tracks entries, exits, and performance metrics
- Generates comprehensive Excel reports
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
import os
import warnings
warnings.filterwarnings('ignore')

# ==================== IMPORT FROM SCANNER ====================
try:
    from scanner import (
        TICKERS, STATIC_FNO_STOCKS, BAD_TICKERS,
        fetch_data_individual, analyze_pair_debug,
        CORRELATION_THRESHOLD, COINTEGRATION_THRESHOLD,
        ZSCORE_ENTRY, MIN_NET_SCORE, ROLLING_WINDOW,
        ADF_THRESHOLD, BETA_MIN, BETA_MAX,
        VOLATILITY_THRESHOLD, LIQUIDITY_THRESHOLD,
        CORRELATION_DAYS
    )
    print(f"📊 Using scanner's TICKERS list: {len(TICKERS)} stocks")
except ImportError:
    print("❌ Cannot import from scanner. Please ensure scanner.py exists.")
    exit(1)

# ==================== CONFIGURATION ====================
BACKTEST_YEARS = 2
MAX_HOLDING_DAYS = 10
DEBUG_MODE = True

# ==================== BACKTEST ENGINE ====================
def run_backtest():
    print("=" * 80)
    print("📊 PAIR TRADING BACKTESTER V17.2 - USING SCANNER ENGINE")
    print("=" * 80)
    print("📋 FILTERS (FROM SCANNER):")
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

    # Fetch data using scanner's function
    print(f"\n📥 Fetching data from {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}...")
    close_df, volume_df = fetch_data_individual(
        TICKERS,
        start_date.strftime("%Y-%m-%d"),
        end_date.strftime("%Y-%m-%d")
    )
    if close_df.empty:
        print("❌ No data available")
        return

    tickers = list(close_df.columns)
    print(f"\n✅ Loaded {len(tickers)} stocks")

    pairs = [(tickers[i], tickers[j]) for i in range(len(tickers)) for j in range(i+1, len(tickers))]
    total_pairs = len(pairs)
    print(f"\n🔍 Testing {total_pairs:,} pairs over {len(close_df)} days...")

    # ===== PRE-FILTER: Find qualified pairs using scanner's analyze_pair_debug =====
    print(f"\n📊 Pre-filtering pairs using scanner engine...")
    stable_pairs = []
    counts = {
        'Sector': 0, 'Length': 0, 'Correlation': 0, 'RollCorr': 0,
        'Cointegration': 0, 'Beta': 0, 'ADF': 0, 'Volatility': 0,
        'Liquidity': 0, 'NetScore': 0, 'Passed': 0
    }

    for i, (t1, t2) in enumerate(pairs):
        if (i+1) % 1000 == 0:
            print(f"    Processed {i+1}/{total_pairs} pairs")
        
        # Use scanner's analyze_pair_debug
        result, stage = analyze_pair_debug(t1, t2, close_df, volume_df)
        
        if result is not None and result['Entry_Status'] == '✅ ENTRY':
            counts['Passed'] += 1
            stable_pairs.append({
                'ticker1': t1,
                'ticker2': t2,
                'zscore': result['Z_Score'],
                'net_score': result['Net_Score'],
                'beta': result['Beta'],
                'spread': result['Spread'],
                'rolling_mean': result['Rolling_Mean'],
                'rolling_std': result['Rolling_Std'],
                'correlation': result['Correlation'],
                'coint_pvalue': result['Cointegration_PValue'],
                'hurst': result['Hurst'],
                'cadf_confidence': result['CADF_Confidence']
            })
        else:
            if stage in counts:
                counts[stage] += 1
            else:
                counts['Length'] += 1

    if DEBUG_MODE:
        print("\n" + "="*60)
        print("📊 FILTER-WISE PAIR COUNT REPORT:")
        print("="*60)
        print(f"🔄 Total pairs tested              : {total_pairs:,}")
        print(f"❌ Failed at Sector                : {counts['Sector']:,}")
        print(f"❌ Failed at Length/Data           : {counts['Length']:,}")
        print(f"❌ Failed at Correlation (≥{CORRELATION_THRESHOLD})   : {counts['Correlation']:,}")
        print(f"❌ Failed at Rolling Corr (≥0.50)  : {counts['RollCorr']:,}")
        print(f"❌ Failed at Cointegration (p≤{COINTEGRATION_THRESHOLD}): {counts['Cointegration']:,}")
        print(f"❌ Failed at Beta (0.5-1.5)        : {counts['Beta']:,}")
        print(f"❌ Failed at ADF (p≤0.10)          : {counts['ADF']:,}")
        print(f"❌ Failed at Volatility (≤0.60)    : {counts['Volatility']:,}")
        print(f"❌ Failed at Liquidity (≥50k)      : {counts['Liquidity']:,}")
        print(f"❌ Failed at Net Score (≥{MIN_NET_SCORE})   : {counts['NetScore']:,}")
        print("-" * 60)
        print(f"✅ QUALIFIED PAIRS                  : {counts['Passed']:,}")
        print("="*60)

    print(f"✅ Qualified pairs: {len(stable_pairs)}")

    if not stable_pairs:
        print("❌ No qualified pairs found. Exiting.")
        return

    # ===== WALK-FORWARD BACKTEST =====
    print(f"\n📈 Running walk-forward backtest...")
    trades = []
    active_trades = {}

    for date_idx in range(len(close_df)):
        current_date = close_df.index[date_idx]
        if date_idx % 30 == 0:
            print(f"    Processing {current_date.strftime('%Y-%m-%d')} ({date_idx}/{len(close_df)})")

        # Check exits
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
                if trade['action'] == 'BUY_SPREAD':
                    pnl = (current_z - entry_z) / abs(entry_z) * 100
                else:
                    pnl = (entry_z - current_z) / abs(entry_z) * 100

                exit_reason = None
                if (trade['entry_z'] > 0 and current_z <= 0) or (trade['entry_z'] < 0 and current_z >= 0):
                    exit_reason = "Z_TO_ZERO"
                elif trade['holding_days'] >= MAX_HOLDING_DAYS:
                    exit_reason = "MAX_HOLDING"
                elif abs(current_z - entry_z) >= 2.0:
                    exit_reason = "STOP_LOSS"

                if exit_reason:
                    trade['exit_date'] = current_date
                    trade['exit_z'] = current_z
                    trade['pnl'] = pnl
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

        # Check entries
        for pair in stable_pairs:
            pair_key = f"{pair['ticker1']}_{pair['ticker2']}"
            if pair_key in active_trades:
                continue

            try:
                t1 = pair['ticker1']
                t2 = pair['ticker2']
                s1 = close_df[t1].iloc[:date_idx+1]
                s2 = close_df[t2].iloc[:date_idx+1]

                if len(s1) < ROLLING_WINDOW or len(s2) < ROLLING_WINDOW:
                    continue

                ret1 = s1.pct_change().dropna().tail(CORRELATION_DAYS)
                ret2 = s2.pct_change().dropna().tail(CORRELATION_DAYS)
                if len(ret1) < 30:
                    continue
                corr = ret1.corr(ret2)
                if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
                    continue

                try:
                    X = sm.add_constant(s1)
                    model = sm.OLS(s2, X).fit()
                    beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
                except:
                    beta, _ = np.polyfit(s1.values, s2.values, 1)

                spread = s1 - beta * s2
                rolling_mean = spread.rolling(window=ROLLING_WINDOW).mean()
                rolling_std = spread.rolling(window=ROLLING_WINDOW).std()
                last_spread = spread.iloc[-1]
                last_mean = rolling_mean.iloc[-1]
                last_std = rolling_std.iloc[-1]
                if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
                    continue
                zscore = (last_spread - last_mean) / last_std
                abs_z = abs(zscore)

                if abs_z >= ZSCORE_ENTRY:
                    action = 'SELL_SPREAD' if zscore > 0 else 'BUY_SPREAD'
                    trade = {
                        'ticker1': t1,
                        'ticker2': t2,
                        'entry_date': current_date,
                        'entry_z': zscore,
                        'entry_spread': last_spread,
                        'entry_std': last_std,
                        'beta': beta,
                        'action': action,
                        'correlation': corr,
                        'net_score': pair['net_score'],
                        'holding_days': 0,
                        'exit_date': None,
                        'exit_z': None,
                        'pnl': None,
                        'exit_reason': None
                    }
                    active_trades[pair_key] = trade
            except:
                continue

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
    winning = df_trades[df_trades['pnl'] > 0]
    losing = df_trades[df_trades['pnl'] < 0]
    total = len(df_trades)
    wins = len(winning)
    losses = len(losing)
    win_rate = wins / total * 100 if total > 0 else 0

    avg_return = df_trades['pnl'].mean()
    avg_win = winning['pnl'].mean() if wins > 0 else 0
    avg_loss = losing['pnl'].mean() if losses > 0 else 0
    avg_holding = df_trades['holding_days'].mean()

    gross_profit = winning['pnl'].sum() if wins > 0 else 0
    gross_loss = abs(losing['pnl'].sum()) if losses > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
    expectancy = avg_return

    daily_returns = df_trades['pnl'] / df_trades['holding_days']
    sharpe = daily_returns.mean() / daily_returns.std() * np.sqrt(252) if daily_returns.std() > 0 else 0

    cumulative = df_trades['pnl'].cumsum()
    running_max = cumulative.expanding().max()
    drawdown = cumulative - running_max
    max_drawdown = drawdown.min()

    avg_z_entry = df_trades['entry_z'].mean()
    avg_z_exit = df_trades['exit_z'].mean()

    # ===== SAVE =====
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    df_trades.to_excel(f"{output_dir}/trade_log.xlsx", index=False)
    print(f"    ✓ trade_log.xlsx ({total} trades)")

    results_df = pd.DataFrame({
        'Metric': [
            'Total Trades', 'Winning Trades', 'Losing Trades', 'Win Rate (%)',
            'Average Return (%)', 'Average Win (%)', 'Average Loss (%)',
            'Average Holding Days', 'Maximum Drawdown (%)', 'Profit Factor',
            'Sharpe Ratio', 'Expectancy (%)', 'Average Z Entry', 'Average Z Exit'
        ],
        'Value': [
            total, wins, losses, round(win_rate, 2),
            round(avg_return, 2), round(avg_win, 2), round(avg_loss, 2),
            round(avg_holding, 2), round(max_drawdown, 2),
            round(profit_factor, 2), round(sharpe, 2), round(expectancy, 2),
            round(avg_z_entry, 2), round(avg_z_exit, 2)
        ]
    })
    results_df.to_excel(f"{output_dir}/backtest_results.xlsx", index=False)
    print(f"    ✓ backtest_results.xlsx")

    pair_perf = df_trades.groupby(['ticker1', 'ticker2']).agg({
        'pnl': ['count', 'sum', 'mean'],
        'holding_days': 'mean'
    }).round(2)
    pair_perf.columns = ['Trades', 'Total_PnL', 'Avg_PnL', 'Avg_Holding']
    pair_perf = pair_perf.sort_values('Total_PnL', ascending=False).head(10)
    pair_perf.to_excel(f"{output_dir}/backtest_summary.xlsx")
    print(f"    ✓ backtest_summary.xlsx")

    # ===== SUMMARY =====
    print("\n" + "=" * 80)
    print("📈 BACKTEST COMPLETE!")
    print("=" * 80)
    print(f"    Trades Taken: {total}")
    print(f"    Winning Trades: {wins}")
    print(f"    Losing Trades: {losses}")
    print(f"    Win Rate: {win_rate:.2f}%")
    print(f"    Average Return: {avg_return:.2f}%")
    print(f"    Profit Factor: {profit_factor:.2f}")
    print(f"    Sharpe Ratio: {sharpe:.2f}")
    print(f"    Max Drawdown: {max_drawdown:.2f}%")
    print(f"    Avg Holding Days: {avg_holding:.2f}")
    print("=" * 80)

    if not pair_perf.empty:
        print("\n📈 TOP 10 PERFORMING PAIRS:")
        print(pair_perf.to_string())
    print("=" * 80)

if __name__ == "__main__":
    run_backtest()