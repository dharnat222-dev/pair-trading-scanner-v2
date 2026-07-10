"""
Pair Trading Backtester V1
==========================
Backtests your pair trading strategy on historical data.
Calculates:
- Win Rate
- Total P&L
- Average Return per Trade
- Maximum Drawdown
- Sharpe Ratio
- Trade Log
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from statsmodels.tsa.stattools import coint
import statsmodels.api as sm
import warnings
warnings.filterwarnings('ignore')

# ==================== CONFIGURATION ====================
CORRELATION_THRESHOLD = 0.50
COINTEGRATION_THRESHOLD = 0.40
BETA_MIN = 0.20
BETA_MAX = 2.50
VOLATILITY_THRESHOLD = 0.90
LIQUIDITY_THRESHOLD = 5000
ZSCORE_THRESHOLD = 0.30
ROLLING_WINDOW = 60

# ==================== SECTOR MAP ====================
def get_sector(ticker):
    sector_map = {
        "RELIANCE": "OIL_GAS", "TCS": "IT", "HDFCBANK": "BANK", 
        "INFY": "IT", "HINDUNILVR": "FMCG", "ICICIBANK": "BANK",
        "ITC": "FMCG", "SBIN": "BANK", "BHARTIARTL": "TELECOM",
        "KOTAKBANK": "BANK", "HCLTECH": "IT", "WIPRO": "IT",
        "AXISBANK": "BANK", "LT": "INFRA", "ASIANPAINT": "CHEMICALS",
        "MARUTI": "AUTO", "SUNPHARMA": "PHARMA", "TITAN": "CONSUMER",
        "ULTRACEMCO": "CEMENT", "BAJFINANCE": "FINANCE", "NTPC": "POWER",
        "ONGC": "OIL_GAS", "POWERGRID": "POWER", "M&M": "AUTO",
        "TATASTEEL": "METALS", "JSWSTEEL": "METALS", "HDFCLIFE": "FINANCE",
        "SBILIFE": "FINANCE", "TECHM": "IT", "NESTLEIND": "FMCG",
        "BRITANNIA": "FMCG", "HINDALCO": "METALS", "GRASIM": "CEMENT",
        "DIVISLAB": "PHARMA", "DRREDDY": "PHARMA", "CIPLA": "PHARMA",
        "APOLLOHOSP": "HEALTHCARE", "COALINDIA": "MINING", "EICHERMOT": "AUTO",
        "HEROMOTOCO": "AUTO", "BAJAJ-AUTO": "AUTO", "TATACONSUM": "FMCG",
        "TATAPOWER": "POWER", "VEDL": "METALS", "INDUSINDBK": "BANK",
        "BANKBARODA": "BANK", "PNB": "BANK", "CANBK": "BANK",
        "IOC": "OIL_GAS", "BPCL": "OIL_GAS", "GAIL": "OIL_GAS",
        "HAL": "DEFENCE", "BEL": "DEFENCE", "BHEL": "INFRA",
        "SAIL": "METALS", "ADANIPORTS": "INFRA", "ADANIENT": "INFRA",
        "ADANIGREEN": "POWER", "AMBUJACEM": "CEMENT", "ACC": "CEMENT",
        "DABUR": "FMCG", "MARICO": "FMCG", "GODREJCP": "FMCG",
        "GODREJPROP": "REALTY", "HAVELLS": "CONSUMER", "VOLTAS": "CONSUMER",
        "CROMPTON": "CONSUMER", "LAURUSLABS": "PHARMA", "BIOCON": "PHARMA",
        "LUPIN": "PHARMA", "AUROPHARMA": "PHARMA", "GLENMARK": "PHARMA",
        "TORNTPHARM": "PHARMA", "ABB": "INFRA", "SIEMENS": "INFRA",
        "BOSCHLTD": "AUTO", "KALYANKJIL": "INFRA", "MPHASIS": "IT",
        "COFORGE": "IT", "PERSISTENT": "IT", "MOTHERSON": "AUTO",
        "ESCORTS": "AUTO", "TVSMOTOR": "AUTO", "ASHOKLEY": "AUTO",
        "APOLLOTYRE": "AUTO", "PIDILITIND": "CHEMICALS",
        "CHOLAFIN": "FINANCE", "MUTHOOTFIN": "FINANCE", "LICHSGFIN": "FINANCE",
        "PFC": "FINANCE", "RECLTD": "FINANCE", "SUNTV": "MEDIA",
        "IDEA": "TELECOM", "JIOFIN": "FINANCE", "ASTRAL": "CONSUMER",
        "BERGEPAINT": "CHEMICALS", "INDIGO": "AVIATION",
        "RBLBANK": "BANK", "FEDERALBNK": "BANK", "IDFCFIRSTB": "BANK",
        "BANDHANBNK": "BANK", "AUBANK": "BANK", "JINDALSTEL": "METALS",
        "JSWENERGY": "POWER", "NMDC": "METALS", "HINDZINC": "METALS",
        "PETRONET": "OIL_GAS", "HINDPETRO": "OIL_GAS", "INDIAMART": "CONSUMER",
        "KEI": "POWER", "VBL": "FMCG", "IRCTC": "TOURISM", "IRFC": "FINANCE",
        "RVNL": "INFRA", "NBCC": "INFRA", "POWERINDIA": "POWER",
        "LTF": "FINANCE", "M&MFIN": "FINANCE", "DEEPAKNTR": "CHEMICALS",
        "ZYDUSLIFE": "PHARMA", "ALKEM": "PHARMA", "JUBLFOOD": "FMCG",
        "RADICO": "FMCG", "IGL": "OIL_GAS", "MGL": "OIL_GAS", "IRB": "INFRA",
        "TMPV": "AUTO"
    }
    ticker_clean = ticker.replace('.NS', '')
    return sector_map.get(ticker_clean, "OTHER")

# ==================== STATIC F&O LIST ====================
TICKERS = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "HINDUNILVR.NS",
    "ICICIBANK.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "HCLTECH.NS", "WIPRO.NS", "AXISBANK.NS", "LT.NS", "ASIANPAINT.NS",
    "MARUTI.NS", "SUNPHARMA.NS", "TITAN.NS", "ULTRACEMCO.NS", "BAJFINANCE.NS",
    "NTPC.NS", "ONGC.NS", "POWERGRID.NS", "M&M.NS", "TATASTEEL.NS",
    "JSWSTEEL.NS", "HDFCLIFE.NS", "SBILIFE.NS", "TECHM.NS", "NESTLEIND.NS",
    "BRITANNIA.NS", "HINDALCO.NS", "GRASIM.NS", "DIVISLAB.NS", "DRREDDY.NS",
    "CIPLA.NS", "APOLLOHOSP.NS", "COALINDIA.NS", "EICHERMOT.NS", "HEROMOTOCO.NS",
    "BAJAJ-AUTO.NS", "TMPV.NS", "TATACONSUM.NS", "TATAPOWER.NS", "VEDL.NS",
    "INDUSINDBK.NS", "BANKBARODA.NS", "PNB.NS", "CANBK.NS", "IOC.NS",
    "BPCL.NS", "GAIL.NS", "HAL.NS", "BEL.NS", "BHEL.NS",
    "SAIL.NS", "ADANIPORTS.NS", "ADANIENT.NS", "ADANIGREEN.NS",
    "AMBUJACEM.NS", "ACC.NS", "DABUR.NS", "MARICO.NS",
    "GODREJCP.NS", "GODREJPROP.NS", "HAVELLS.NS", "VOLTAS.NS",
    "CROMPTON.NS", "LAURUSLABS.NS", "BIOCON.NS", "LUPIN.NS",
    "AUROPHARMA.NS", "GLENMARK.NS", "TORNTPHARM.NS", "ABB.NS", "SIEMENS.NS",
    "BOSCHLTD.NS", "KALYANKJIL.NS", "MPHASIS.NS", "COFORGE.NS",
    "PERSISTENT.NS", "MOTHERSON.NS", "ESCORTS.NS", "TVSMOTOR.NS",
    "ASHOKLEY.NS", "APOLLOTYRE.NS", "PIDILITIND.NS",
    "CHOLAFIN.NS", "MUTHOOTFIN.NS", "LICHSGFIN.NS", "PFC.NS", "RECLTD.NS",
    "SUNTV.NS", "IDEA.NS", "JIOFIN.NS", "ASTRAL.NS",
    "BERGEPAINT.NS", "INDIGO.NS", "RBLBANK.NS", "FEDERALBNK.NS",
    "IDFCFIRSTB.NS", "BANDHANBNK.NS", "AUBANK.NS", "JINDALSTEL.NS",
    "JSWENERGY.NS", "NMDC.NS", "HINDZINC.NS", "PETRONET.NS",
    "HINDPETRO.NS", "KEI.NS", "VBL.NS", "IRCTC.NS", "IRFC.NS",
    "RVNL.NS", "NBCC.NS", "POWERINDIA.NS", "LTF.NS", "M&MFIN.NS",
    "DEEPAKNTR.NS", "ZYDUSLIFE.NS", "ALKEM.NS", "JUBLFOOD.NS",
    "RADICO.NS", "IGL.NS", "MGL.NS", "IRB.NS"
]

# ==================== BACKTEST FUNCTIONS ====================
def fetch_data(tickers, start_date, end_date):
    """Fetch historical data for all tickers"""
    print(f"📥 Downloading data from {start_date} to {end_date}...")
    close_data = {}
    total = len(tickers)
    for i, ticker in enumerate(tickers, 1):
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 50:
                clean = ticker.replace('.NS', '')
                close_data[clean] = hist['Close']
            if i % 20 == 0:
                print(f"    Downloaded {i}/{total} stocks ({len(close_data)} successful)")
        except:
            continue
    print(f"    ✅ Loaded {len(close_data)} stocks")
    return pd.DataFrame(close_data).dropna()

def find_pairs(close_prices):
    """Find all qualified pairs"""
    print("🔍 Finding pairs...")
    results = []
    tickers = list(close_prices.columns)
    total = len(tickers) * (len(tickers) - 1) // 2
    processed = 0

    for i in range(len(tickers)):
        for j in range(i+1, len(tickers)):
            s1 = tickers[i]
            s2 = tickers[j]
            processed += 1

            if processed % 1000 == 0:
                print(f"    Processed {processed}/{total} pairs ({len(results)} found)")

            # Get price series
            p1 = close_prices[s1]
            p2 = close_prices[s2]

            if len(p1) < 100 or len(p2) < 100:
                continue

            # Correlation
            ret1 = p1.pct_change().dropna()
            ret2 = p2.pct_change().dropna()
            if len(ret1) < 50 or len(ret2) < 50:
                continue

            corr = ret1.corr(ret2)
            if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
                continue

            # Sector filter
            sector1 = get_sector(s1 + ".NS")
            sector2 = get_sector(s2 + ".NS")
            if sector1 != sector2:
                continue

            # Cointegration
            try:
                _, p_value, _ = coint(p1, p2)
                if p_value > COINTEGRATION_THRESHOLD:
                    continue
            except:
                continue

            # Beta
            try:
                X = sm.add_constant(p1)
                model = sm.OLS(p2, X).fit()
                beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
            except:
                beta, alpha = np.polyfit(p1.values, p2.values, 1)

            if beta < BETA_MIN or beta > BETA_MAX:
                continue

            # Spread and Z-Score
            spread = p1 - beta * p2
            rolling_mean = spread.rolling(ROLLING_WINDOW).mean()
            rolling_std = spread.rolling(ROLLING_WINDOW).std()

            if len(rolling_mean) < ROLLING_WINDOW:
                continue

            last_mean = rolling_mean.iloc[-1]
            last_std = rolling_std.iloc[-1]
            if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
                continue

            zscore = (spread.iloc[-1] - last_mean) / last_std
            if abs(zscore) < ZSCORE_THRESHOLD:
                continue

            # Volatility
            vol = ret1.std() * np.sqrt(252)
            if vol > VOLATILITY_THRESHOLD:
                continue

            results.append({
                'Stock1': s1, 'Stock2': s2,
                'Sector': sector1,
                'Correlation': round(corr, 4),
                'PValue': round(p_value, 4),
                'Beta': round(beta, 4),
                'ZScore': round(zscore, 2),
                'Volatility': round(vol, 4)
            })

    print(f"    ✅ Found {len(results)} pairs")
    return pd.DataFrame(results)

def backtest_pair(pair_row, close_prices, entry_z=2.0, exit_z=0.5, stop_loss=3.0):
    """
    Backtest a single pair.
    Returns trade log with P&L.
    """
    s1 = pair_row['Stock1']
    s2 = pair_row['Stock2']
    beta = pair_row['Beta']

    p1 = close_prices[s1]
    p2 = close_prices[s2]

    # Spread
    spread = p1 - beta * p2

    # Z-Score over rolling window
    rolling_mean = spread.rolling(ROLLING_WINDOW).mean()
    rolling_std = spread.rolling(ROLLING_WINDOW).std()
    zscore = (spread - rolling_mean) / rolling_std

    # Entry signal: zscore > entry_z (short spread) or zscore < -entry_z (long spread)
    trades = []
    in_position = False
    entry_price = 0
    entry_spread = 0
    entry_idx = None
    position_type = None  # 'long' or 'short'

    for i in range(ROLLING_WINDOW, len(spread) - 1):
        if not in_position:
            if zscore.iloc[i] > entry_z:
                # Short spread: Sell Stock1, Buy Stock2
                in_position = True
                position_type = 'short'
                entry_price = spread.iloc[i]
                entry_spread = spread.iloc[i]
                entry_idx = spread.index[i]
                continue
            elif zscore.iloc[i] < -entry_z:
                # Long spread: Buy Stock1, Sell Stock2
                in_position = True
                position_type = 'long'
                entry_price = spread.iloc[i]
                entry_spread = spread.iloc[i]
                entry_idx = spread.index[i]
                continue
        else:
            # Check exit conditions
            if abs(zscore.iloc[i]) < exit_z:
                # Exit at mean reversion
                exit_price = spread.iloc[i]
                exit_idx = spread.index[i]
                if position_type == 'short':
                    profit = entry_price - exit_price  # Short: price down = profit
                else:  # long
                    profit = exit_price - entry_price

                trades.append({
                    'Entry_Date': entry_idx,
                    'Exit_Date': exit_idx,
                    'Entry_Spread': round(entry_spread, 4),
                    'Exit_Spread': round(exit_price, 4),
                    'Profit': round(profit, 4),
                    'Profit_Pct': round((profit / abs(entry_spread)) * 100, 2),
                    'Position': position_type
                })
                in_position = False
                continue

            # Stop Loss: if spread moves against us by 3*std
            current_std = rolling_std.iloc[i]
            if position_type == 'short':
                if spread.iloc[i] > entry_price + (stop_loss * current_std):
                    exit_price = spread.iloc[i]
                    exit_idx = spread.index[i]
                    profit = entry_price - exit_price
                    trades.append({
                        'Entry_Date': entry_idx,
                        'Exit_Date': exit_idx,
                        'Entry_Spread': round(entry_spread, 4),
                        'Exit_Spread': round(exit_price, 4),
                        'Profit': round(profit, 4),
                        'Profit_Pct': round((profit / abs(entry_spread)) * 100, 2),
                        'Position': position_type,
                        'Exit_Reason': 'Stop Loss'
                    })
                    in_position = False
                    continue
            else:  # long
                if spread.iloc[i] < entry_price - (stop_loss * current_std):
                    exit_price = spread.iloc[i]
                    exit_idx = spread.index[i]
                    profit = exit_price - entry_price
                    trades.append({
                        'Entry_Date': entry_idx,
                        'Exit_Date': exit_idx,
                        'Entry_Spread': round(entry_spread, 4),
                        'Exit_Spread': round(exit_price, 4),
                        'Profit': round(profit, 4),
                        'Profit_Pct': round((profit / abs(entry_spread)) * 100, 2),
                        'Position': position_type,
                        'Exit_Reason': 'Stop Loss'
                    })
                    in_position = False
                    continue

            # Time based exit: if held more than 60 days
            if (spread.index[i] - entry_idx).days > 60:
                exit_price = spread.iloc[i]
                exit_idx = spread.index[i]
                if position_type == 'short':
                    profit = entry_price - exit_price
                else:
                    profit = exit_price - entry_price
                trades.append({
                    'Entry_Date': entry_idx,
                    'Exit_Date': exit_idx,
                    'Entry_Spread': round(entry_spread, 4),
                    'Exit_Spread': round(exit_price, 4),
                    'Profit': round(profit, 4),
                    'Profit_Pct': round((profit / abs(entry_spread)) * 100, 2),
                    'Position': position_type,
                    'Exit_Reason': 'Time Limit'
                })
                in_position = False

    return pd.DataFrame(trades) if trades else None

def run_backtest():
    """Main backtest function"""
    print("=" * 80)
    print("📊 PAIR TRADING BACKTESTER V1")
    print("=" * 80)

    # Fetch 2 years of data
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=730)).strftime("%Y-%m-%d")  # 2 years

    close_prices = fetch_data(TICKERS, start_date, end_date)

    if close_prices.empty:
        print("❌ No data available")
        return

    # Find pairs
    pairs = find_pairs(close_prices)

    if pairs.empty:
        print("❌ No pairs found")
        return

    print(f"\n✅ Found {len(pairs)} pairs for backtesting")

    # Backtest each pair
    all_trades = []
    results = []

    print("\n💼 Running backtest...")
    for idx, row in pairs.iterrows():
        trades = backtest_pair(row, close_prices)
        if trades is not None and not trades.empty:
            trades['Pair'] = f"{row['Stock1']} - {row['Stock2']}"
            all_trades.append(trades)

            # Summary statistics
            profits = trades['Profit']
            win_rate = (profits > 0).sum() / len(profits) * 100
            total_profit = profits.sum()
            avg_profit = profits.mean()
            max_profit = profits.max()
            max_loss = profits.min()

            results.append({
                'Pair': f"{row['Stock1']} - {row['Stock2']}",
                'Sector': row['Sector'],
                'Correlation': row['Correlation'],
                'ZScore': row['ZScore'],
                'Trades': len(trades),
                'Win_Rate': round(win_rate, 2),
                'Total_Profit': round(total_profit, 4),
                'Avg_Profit': round(avg_profit, 4),
                'Max_Profit': round(max_profit, 4),
                'Max_Loss': round(max_loss, 4)
            })

    if not all_trades:
        print("❌ No trades generated")
        return

    # Combine all trades
    all_trades_df = pd.concat(all_trades, ignore_index=True)

    # Summary DataFrame
    summary_df = pd.DataFrame(results)
    summary_df = summary_df.sort_values('Total_Profit', ascending=False)

    # Overall metrics
    total_trades = len(all_trades_df)
    win_rate = (all_trades_df['Profit'] > 0).sum() / total_trades * 100
    total_pnl = all_trades_df['Profit'].sum()
    avg_pnl = all_trades_df['Profit'].mean()
    max_drawdown = all_trades_df['Profit'].min()
    winning_trades = all_trades_df[all_trades_df['Profit'] > 0]
    avg_win = winning_trades['Profit'].mean() if not winning_trades.empty else 0
    losing_trades = all_trades_df[all_trades_df['Profit'] < 0]
    avg_loss = losing_trades['Profit'].mean() if not losing_trades.empty else 0

    # Sharpe Ratio
    if all_trades_df['Profit'].std() > 0:
        sharpe = (all_trades_df['Profit'].mean() / all_trades_df['Profit'].std()) * np.sqrt(252)
    else:
        sharpe = 0

    # ==================== OUTPUT ====================
    print("\n" + "=" * 80)
    print("📊 BACKTEST RESULTS")
    print("=" * 80)

    print(f"""
📈 OVERALL METRICS:
    Total Trades      : {total_trades}
    Win Rate          : {win_rate:.2f}%
    Total P&L         : ₹{total_pnl:.2f}
    Average P&L       : ₹{avg_pnl:.2f}
    Max Profit        : ₹{all_trades_df['Profit'].max():.2f}
    Max Loss          : ₹{all_trades_df['Profit'].min():.2f}
    Average Win       : ₹{avg_win:.2f}
    Average Loss      : ₹{avg_loss:.2f}
    Sharpe Ratio      : {sharpe:.2f}
    Max Drawdown      : ₹{max_drawdown:.2f}
""")

    # Top 5 pairs
    print("🏆 TOP 5 PAIRS BY P&L:")
    print("=" * 80)
    print(summary_df[['Pair', 'Sector', 'Trades', 'Win_Rate', 'Total_Profit', 'Avg_Profit']].head(5).to_string(index=False))

    print("\n" + "=" * 80)

    # ==================== SAVE RESULTS ====================
    os.makedirs("output", exist_ok=True)

    # Save summary
    summary_df.to_excel("output/backtest_summary.xlsx", index=False)
    print("✅ Saved: output/backtest_summary.xlsx")

    # Save all trades
    all_trades_df.to_excel("output/backtest_trades.xlsx", index=False)
    print("✅ Saved: output/backtest_trades.xlsx")

    print("\n✅ Backtest complete!")
    print("=" * 80)

if __name__ == "__main__":
    run_backtest()