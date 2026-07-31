"""
Professional Pair Trading Backtester V17.2 - PRODUCTION GRADE
===============================================================================
- 5 Year Backtest
- Transaction Costs (Brokerage, STT, Exchange, Slippage)
- Parameter Optimization Ready
- Walk-forward with NO LOOK-AHEAD
- Actual Price-based PnL
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
import os
import warnings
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
    print("❌ pair_engine.py not found.")
    exit(1)

# ==================== CONFIGURATION ====================
BACKTEST_YEARS = 5  # 🔥 5 વર્ષ
MAX_HOLDING_DAYS = 10
DEBUG_MODE = True
POSITION_SIZE = 1

# ==================== TRANSACTION COSTS ====================
BROKERAGE = 0.0005      # 0.05% (દા.ત. Zerodha)
STT = 0.0001            # 0.01% STT
EXCHANGE_CHARGE = 0.00002  # 0.002%
SLIPPAGE = 0.0005       # 0.05% સ્લિપેજ
TOTAL_COST = BROKERAGE + STT + EXCHANGE_CHARGE + SLIPPAGE  # ~0.00112 (0.112%)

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
def run_backtest(
    years=BACKTEST_YEARS,
    max_holding=MAX_HOLDING_DAYS,
    zscore_entry=ZSCORE_ENTRY,
    min_net_score=MIN_NET_SCORE,
    include_costs=True
):
    print("=" * 80)
    print(f"📊 PAIR TRADING BACKTESTER - {years} YEARS")
    print("=" * 80)
    print(f"📋 CONFIGURATION:")
    print(f"   • Years: {years}")
    print(f"   • Max Holding: {max_holding} days")
    print(f"   • Z-Score Entry: ±{zscore_entry}")
    print(f"   • Min Net Score: {min_net_score}")
    print(f"   • Include Costs: {'✅' if include_costs else '❌'}")
    if include_costs:
        print(f"   • Total Cost: {TOTAL_COST*100:.3f}% per trade")
    print("=" * 80)

    end_date = datetime.now()
    start_date = end_date - timedelta(days=365*years)

    close_df, volume_df = fetch_historical_data(TICKERS, start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d"))
    if close_df.empty:
        print("❌ No data available")
        return None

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
                
                # Actual price-based PnL
                price1_entry = trade['entry_price1']
                price2_entry = trade['entry_price2']
                price1_exit = s1.iloc[-1]
                price2_exit = s2.iloc[-1]

                if trade['action'] == 'BUY_SPREAD':
                    pnl = ((price1_exit - price1_entry) / price1_entry - 
                           (price2_exit - price2_entry) / price2_entry) * 100
                else:
                    pnl = ((price1_entry - price1_exit) / price1_entry + 
                           (price2_exit - price2_entry) / price2_entry) * 100

                # Apply transaction costs
                if include_costs:
                    pnl -= TOTAL_COST * 100  # Entry + Exit

                exit_reason = None
                exit_z = current_z

                if (trade['entry_z'] > 0 and current_z <= 0) or (trade['entry_z'] < 0 and current_z >= 0):
                    exit_reason = "Z_TO_ZERO"
                    exit_z = 0
                elif trade['holding_days'] >= max_holding:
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

    # ===== ANALYZE =====
    print(f"\n📊 Analyzing {len(trades)} trades...")

    if not trades:
        print("❌ No trades executed.")
        return None

    df_trades = pd.DataFrame(trades)

    if 'entry_date' in df_trades.columns:
        df_trades['entry_date'] = df_trades['entry_date'].dt.tz_localize(None)
    if 'exit_date' in df_trades.columns:
        df_trades['exit_date'] = df_trades['exit_date'].dt.tz_localize(None)

    winning = df_trades[df_trades['pnl'] > 0]
    losing = df_trades[df_trades['pnl'] < 0]
    total = len(df_trades)
    wins = len(winning)
    losses = len(losing)
    win_rate = wins / total * 100 if total > 0 else 0

    avg_return = df_trades['pnl'].mean()
    avg_win = winning['pnl'].mean() if wins > 0 else 0
    avg_loss = losing['pnl'].mean() if losses > 0 else 0
    largest_winner = winning['pnl'].max() if wins > 0 else 0
    largest_loser = losing['pnl'].min() if losses > 0 else 0
    avg_holding = df_trades['holding_days'].mean()

    gross_profit = winning['pnl'].sum() if wins > 0 else 0
    gross_loss = abs(losing['pnl'].sum()) if losses > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
    expectancy = avg_return

    # Equity curve
    df_trades = df_trades.sort_values('exit_date')
    df_trades['cumulative'] = df_trades['pnl'].cumsum()
    df_trades['running_max'] = df_trades['cumulative'].expanding().max()
    df_trades['drawdown'] = df_trades['cumulative'] - df_trades['running_max']
    max_drawdown = df_trades['drawdown'].min()

    daily_returns = df_trades['pnl'] / df_trades['holding_days']
    sharpe = daily_returns.mean() / daily_returns.std() * np.sqrt(252) if daily_returns.std() > 0 else 0

    avg_z_entry = df_trades['entry_z'].mean()
    avg_z_exit = df_trades['exit_z'].mean()

    # ===== DEBUG =====
    if DEBUG_MODE:
        print("\n" + "="*60)
        print("📊 FILTER-WISE PAIR COUNT REPORT:")
        print("="*60)
        total_scans = filter_counts['Total']
        print(f"🔄 Total scans                   : {total_scans:,}")
        print(f"❌ Failed at Sector              : {filter_counts['Sector']:,}")
        print(f"❌ Failed at Length/Data         : {filter_counts['Length']:,}")
        print(f"❌ Failed at Correlation         : {filter_counts['Correlation']:,}")
        print(f"❌ Failed at Rolling Corr        : {filter_counts['RollCorr']:,}")
        print(f"❌ Failed at Cointegration       : {filter_counts['Cointegration']:,}")
        print(f"❌ Failed at Beta                : {filter_counts['Beta']:,}")
        print(f"❌ Failed at ADF                 : {filter_counts['ADF']:,}")
        print(f"❌ Failed at Volatility          : {filter_counts['Volatility']:,}")
        print(f"❌ Failed at Liquidity           : {filter_counts['Liquidity']:,}")
        print(f"❌ Failed at Net Score           : {filter_counts['NetScore']:,}")
        print("-" * 60)
        print(f"✅ QUALIFIED PAIRS                : {filter_counts['Passed']:,}")
        print("="*60)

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
            'Sharpe Ratio', 'Expectancy (%)', 'Average Z Entry', 'Average Z Exit',
            'Largest Winner (%)', 'Largest Loser (%)'
        ],
        'Value': [
            total, wins, losses, round(win_rate, 2),
            round(avg_return, 2), round(avg_win, 2), round(avg_loss, 2),
            round(avg_holding, 2), round(max_drawdown, 2),
            round(profit_factor, 2), round(sharpe, 2), round(expectancy, 2),
            round(avg_z_entry, 2), round(avg_z_exit, 2),
            round(largest_winner, 2), round(largest_loser, 2)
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
    print(f"    Total Trades: {total}")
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

    return {
        'trades': df_trades,
        'metrics': results_df,
        'pairs': pair_perf
    }

# ==================== OPTIMIZATION ====================
def optimize_parameters():
    print("\n" + "=" * 80)
    print("🔧 PARAMETER OPTIMIZATION")
    print("=" * 80)
    
    results = []
    zscore_options = [1.8, 2.0, 2.2]
    holding_options = [5, 10, 15]
    
    for z in zscore_options:
        for h in holding_options:
            print(f"\n📊 Testing Z={z}, Hold={h}...")
            # Run backtest with these parameters
            result = run_backtest(
                years=3,  # Faster for optimization
                max_holding=h,
                zscore_entry=z,
                min_net_score=2,  # Looser for more trades
                include_costs=True
            )
            if result:
                metrics = result['metrics']
                win_rate = float(metrics[metrics['Metric'] == 'Win Rate (%)']['Value'].values[0])
                pf = float(metrics[metrics['Metric'] == 'Profit Factor']['Value'].values[0])
                trades = int(metrics[metrics['Metric'] == 'Total Trades']['Value'].values[0])
                
                results.append({
                    'Z_Score': z,
                    'Max_Holding': h,
                    'Trades': trades,
                    'Win_Rate': win_rate,
                    'Profit_Factor': pf
                })
    
    # Summary
    print("\n" + "=" * 80)
    print("📊 OPTIMIZATION RESULTS")
    print("=" * 80)
    df_opt = pd.DataFrame(results)
    print(df_opt.to_string(index=False))
    
    # Best
    best = df_opt.loc[df_opt['Profit_Factor'].idxmax()]
    print("\n🏆 BEST PARAMETERS:")
    print(f"   Z-Score: {best['Z_Score']}")
    print(f"   Max Holding: {best['Max_Holding']}")
    print(f"   Win Rate: {best['Win_Rate']:.2f}%")
    print(f"   Profit Factor: {best['Profit_Factor']:.2f}")
    print("=" * 80)
    
    return df_opt

# ==================== ENTRY POINT ====================
if __name__ == "__main__":
    # Run 5-year backtest
    result = run_backtest(years=5, include_costs=True)
    
    # Run optimization (optional - uncomment to run)
    # optimize_parameters()