"""
Pair Trading Backtester V17.2 - SCREENSHOT RULES
==================================================
- NO SECTOR FILTER (all stocks can pair)
- SCREENSHOT SCORING: Hurst (<0.5=1), CADF (99%=3,95%=2,90%=1), Corr (>=80%=2,>=70%=1)
- Net Score >=3 for entry, Z-Score > +2 or < -2
- 30-day Z-Score window
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from statsmodels.tsa.stattools import coint, adfuller
import statsmodels.api as sm
import os
import warnings
warnings.filterwarnings('ignore')

# ==================== SCREENSHOT RULES - HARD FILTERS ====================
CORRELATION_THRESHOLD = 0.70          # Minimum correlation
COINTEGRATION_THRESHOLD = 0.10        # Cointegration P-value
BETA_MIN = 0.50                       
BETA_MAX = 1.50                       
VOLATILITY_THRESHOLD = 0.60           
LIQUIDITY_THRESHOLD = 50000           
ZSCORE_ENTRY = 2.0                    # > +2 or < -2 (Screenshot)
ROLLING_WINDOW = 30                   # 30-day Z-Score (Screenshot)
MIN_NET_SCORE = 3                     # Net Score >= 3 (Screenshot)
ADF_THRESHOLD = 0.10                  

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

# ==================== SCREENSHOT SCORING FUNCTIONS ====================
def get_hurst_score(hurst):
    """Hurst < 0.5 = 1, >= 0.5 = 0"""
    return 1 if hurst < 0.5 else 0

def get_cadf_score(confidence):
    """99%→3, 95%→2, 90%→1, <90%→0"""
    if confidence >= 99:
        return 3
    elif confidence >= 95:
        return 2
    elif confidence >= 90:
        return 1
    else:
        return 0

def get_correlation_score(corr):
    """>=80%→2, >=70%→1, <70%→0"""
    if corr >= 0.80:
        return 2
    elif corr >= 0.70:
        return 1
    else:
        return 0

def calculate_net_score(hurst, cadf_confidence, corr):
    """Net Score = Hurst + CADF + Correlation"""
    return get_hurst_score(hurst) + get_cadf_score(cadf_confidence) + get_correlation_score(corr)

def get_cadf_confidence(adf_stat, critical_values):
    """ADF સ્ટેટના આધારે CADF કોન્ફિડન્સ % મેળવો"""
    if adf_stat < critical_values['1%']:
        return 99
    elif adf_stat < critical_values['5%']:
        return 95
    elif adf_stat < critical_values['10%']:
        return 90
    else:
        return 0

def calculate_hurst_exponent(price_series, max_lag=20):
    """Hurst Exponent કેલ્ક્યુલેટ કરો"""
    try:
        series = price_series.dropna().values
        if len(series) < 100:
            return 0.5
        lags = range(2, min(max_lag, len(series) // 2))
        tau = []
        lag_values = []
        for lag in lags:
            if lag < 2:
                continue
            n_chunks = len(series) // lag
            if n_chunks < 2:
                continue
            chunks = np.array_split(series[:n_chunks * lag], n_chunks)
            rs_values = []
            for chunk in chunks:
                if len(chunk) < 2:
                    continue
                mean_chunk = np.mean(chunk)
                cumsum = np.cumsum(chunk - mean_chunk)
                R = np.max(cumsum) - np.min(cumsum)
                S = np.std(chunk)
                if S > 0:
                    rs_values.append(R / S)
            if rs_values:
                rs_mean = np.mean(rs_values)
                if rs_mean > 0:
                    tau.append(rs_mean)
                    lag_values.append(lag)
        if len(tau) > 2:
            log_lag = np.log(lag_values)
            log_tau = np.log(tau)
            hurst, _ = np.polyfit(log_lag, log_tau, 1)
            return max(0, min(1, hurst))
        return 0.5
    except:
        return 0.5

# ==================== BACKTEST FUNCTIONS ====================
def fetch_data(tickers, start_date, end_date):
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
    common_idx = close_df.index.intersection(volume_df.index)
    if len(common_idx) > 0:
        close_df = close_df.loc[common_idx]
        volume_df = volume_df.loc[common_idx]
    return close_df, volume_df

def find_pairs(close_prices, volume_data):
    """સ્ક્રીનશોટ નિયમો સાથે પેર્સ શોધો"""
    print("🔍 Finding pairs with Screenshot rules...")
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

            p1 = close_prices[s1]
            p2 = close_prices[s2]

            if len(p1) < 100 or len(p2) < 100:
                continue

            ret1 = p1.pct_change().dropna()
            ret2 = p2.pct_change().dropna()
            if len(ret1) < 50 or len(ret2) < 50:
                continue

            corr = ret1.corr(ret2)
            if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
                continue

            # Rolling correlation (30-day - Screenshot)
            rolling_corr = ret1.rolling(window=ROLLING_WINDOW).corr(ret2)
            if len(rolling_corr) > 0:
                rolling_corr_last = rolling_corr.iloc[-1]
                if pd.isna(rolling_corr_last) or abs(rolling_corr_last) < 0.50:
                    continue
            else:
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

            # Spread
            spread = p1 - beta * p2
            
            # ADF Test for CADF Confidence
            try:
                adf_result = adfuller(spread.dropna(), autolag='AIC')
                adf_stat = adf_result[0]
                adf_pvalue = adf_result[1]
                critical_values = adf_result[4]
                cadf_confidence = get_cadf_confidence(adf_stat, critical_values)
            except:
                adf_pvalue = 0.10
                cadf_confidence = 0

            if adf_pvalue > ADF_THRESHOLD:
                continue

            # Hurst Exponent
            hurst = calculate_hurst_exponent(spread)
            
            # Screenshot Scores
            hurst_score = get_hurst_score(hurst)
            cadf_score = get_cadf_score(cadf_confidence)
            corr_score = get_correlation_score(abs(corr))
            net_score = hurst_score + cadf_score + corr_score

            # Z-Score (30-day - Screenshot)
            rolling_mean = spread.rolling(ROLLING_WINDOW).mean()
            rolling_std = spread.rolling(ROLLING_WINDOW).std()

            if len(rolling_mean) < ROLLING_WINDOW:
                continue

            last_mean = rolling_mean.iloc[-1]
            last_std = rolling_std.iloc[-1]
            if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
                continue

            zscore = (spread.iloc[-1] - last_mean) / last_std

            # Entry Check: Net Score >= 3 AND |Z-Score| > 2
            if net_score < MIN_NET_SCORE or abs(zscore) < ZSCORE_ENTRY:
                continue

            # Volatility
            vol = ret1.std() * np.sqrt(252)
            if vol > VOLATILITY_THRESHOLD:
                continue

            # Liquidity
            try:
                vol1 = volume_data[s1].tail(20).mean()
                vol2 = volume_data[s2].tail(20).mean()
                if vol1 < LIQUIDITY_THRESHOLD or vol2 < LIQUIDITY_THRESHOLD:
                    continue
            except:
                continue

            results.append({
                'Stock1': s1, 'Stock2': s2,
                'Correlation': round(corr, 4),
                'PValue': round(p_value, 4),
                'Beta': round(beta, 4),
                'ZScore': round(zscore, 2),
                'Volatility': round(vol, 4),
                'Hurst': round(hurst, 4),
                'CADF_Confidence': cadf_confidence,
                'Hurst_Score': hurst_score,
                'CADF_Score': cadf_score,
                'Correlation_Score': corr_score,
                'Net_Score': net_score,
                'Action': 'SELL' if zscore > ZSCORE_ENTRY else 'BUY'
            })

    print(f"    ✅ Found {len(results)} pairs")
    return pd.DataFrame(results)

def backtest_pair(pair_row, close_prices, entry_z=ZSCORE_ENTRY, exit_z=0.5, stop_loss=3.0):
    """સ્ક્રીનશોટ નિયમો સાથે બેકટેસ્ટ"""
    s1 = pair_row['Stock1']
    s2 = pair_row['Stock2']
    beta = pair_row['Beta']

    p1 = close_prices[s1]
    p2 = close_prices[s2]

    spread = p1 - beta * p2
    rolling_mean = spread.rolling(ROLLING_WINDOW).mean()
    rolling_std = spread.rolling(ROLLING_WINDOW).std()
    zscore = (spread - rolling_mean) / rolling_std

    trades = []
    in_position = False
    entry_price = 0
    entry_spread = 0
    entry_idx = None
    position_type = None

    for i in range(ROLLING_WINDOW, len(spread) - 1):
        if not in_position:
            if zscore.iloc[i] > entry_z:
                in_position = True
                position_type = 'short'
                entry_price = spread.iloc[i]
                entry_spread = spread.iloc[i]
                entry_idx = spread.index[i]
                continue
            elif zscore.iloc[i] < -entry_z:
                in_position = True
                position_type = 'long'
                entry_price = spread.iloc[i]
                entry_spread = spread.iloc[i]
                entry_idx = spread.index[i]
                continue
        else:
            if abs(zscore.iloc[i]) < exit_z:
                exit_price = spread.iloc[i]
                exit_idx = spread.index[i]
                if position_type == 'short':
                    profit = entry_price - exit_price
                else:
                    profit = exit_price - entry_price
                trades.append({
                    'Entry_Date': entry_idx.strftime('%Y-%m-%d'),
                    'Exit_Date': exit_idx.strftime('%Y-%m-%d'),
                    'Entry_Spread': round(entry_spread, 4),
                    'Exit_Spread': round(exit_price, 4),
                    'Profit': round(profit, 4),
                    'Profit_Pct': round((profit / abs(entry_spread)) * 100, 2),
                    'Position': position_type,
                    'Exit_Reason': 'Mean Reversion'
                })
                in_position = False
                continue

            current_std = rolling_std.iloc[i]
            if position_type == 'short':
                if spread.iloc[i] > entry_price + (stop_loss * current_std):
                    exit_price = spread.iloc[i]
                    exit_idx = spread.index[i]
                    profit = entry_price - exit_price
                    trades.append({
                        'Entry_Date': entry_idx.strftime('%Y-%m-%d'),
                        'Exit_Date': exit_idx.strftime('%Y-%m-%d'),
                        'Entry_Spread': round(entry_spread, 4),
                        'Exit_Spread': round(exit_price, 4),
                        'Profit': round(profit, 4),
                        'Profit_Pct': round((profit / abs(entry_spread)) * 100, 2),
                        'Position': position_type,
                        'Exit_Reason': 'Stop Loss'
                    })
                    in_position = False
                    continue
            else:
                if spread.iloc[i] < entry_price - (stop_loss * current_std):
                    exit_price = spread.iloc[i]
                    exit_idx = spread.index[i]
                    profit = exit_price - entry_price
                    trades.append({
                        'Entry_Date': entry_idx.strftime('%Y-%m-%d'),
                        'Exit_Date': exit_idx.strftime('%Y-%m-%d'),
                        'Entry_Spread': round(entry_spread, 4),
                        'Exit_Spread': round(exit_price, 4),
                        'Profit': round(profit, 4),
                        'Profit_Pct': round((profit / abs(entry_spread)) * 100, 2),
                        'Position': position_type,
                        'Exit_Reason': 'Stop Loss'
                    })
                    in_position = False
                    continue

            if (spread.index[i] - entry_idx).days > 30:
                exit_price = spread.iloc[i]
                exit_idx = spread.index[i]
                if position_type == 'short':
                    profit = entry_price - exit_price
                else:
                    profit = exit_price - entry_price
                trades.append({
                    'Entry_Date': entry_idx.strftime('%Y-%m-%d'),
                    'Exit_Date': exit_idx.strftime('%Y-%m-%d'),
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
    print("=" * 80)
    print("📊 PAIR TRADING BACKTESTER V17.2 - SCREENSHOT RULES")
    print("=" * 80)
    print("📋 SCREENSHOT RULES APPLIED:")
    print(f"   • Net Score >= {MIN_NET_SCORE} for entry")
    print(f"   • Z-Score > +{ZSCORE_ENTRY} or < -{ZSCORE_ENTRY} for entry")
    print(f"   • Z-Score Window: {ROLLING_WINDOW} days")
    print("=" * 80)

    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=730)).strftime("%Y-%m-%d")

    close_prices, volume_data = fetch_data(TICKERS, start_date, end_date)

    if close_prices.empty:
        print("❌ No data available")
        return

    pairs = find_pairs(close_prices, volume_data)

    if pairs.empty:
        print("❌ No pairs found with Screenshot rules")
        return

    print(f"\n✅ Found {len(pairs)} pairs for backtesting")

    all_trades = []
    results = []

    print("\n💼 Running backtest...")
    for idx, row in pairs.iterrows():
        trades = backtest_pair(row, close_prices)
        if trades is not None and not trades.empty:
            trades['Pair'] = f"{row['Stock1']} - {row['Stock2']}"
            trades['Net_Score'] = row['Net_Score']
            trades['Action'] = row['Action']
            all_trades.append(trades)

            profits = trades['Profit']
            win_rate = (profits > 0).sum() / len(profits) * 100
            total_profit = profits.sum()
            avg_profit = profits.mean()
            max_profit = profits.max()
            max_loss = profits.min()

            results.append({
                'Pair': f"{row['Stock1']} - {row['Stock2']}",
                'Net_Score': row['Net_Score'],
                'Action': row['Action'],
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

    all_trades_df = pd.concat(all_trades, ignore_index=True)

    summary_df = pd.DataFrame(results)
    summary_df = summary_df.sort_values('Total_Profit', ascending=False)

    total_trades = len(all_trades_df)
    win_rate = (all_trades_df['Profit'] > 0).sum() / total_trades * 100
    total_pnl = all_trades_df['Profit'].sum()
    avg_pnl = all_trades_df['Profit'].mean()
    max_drawdown = all_trades_df['Profit'].min()
    winning_trades = all_trades_df[all_trades_df['Profit'] > 0]
    avg_win = winning_trades['Profit'].mean() if not winning_trades.empty else 0
    losing_trades = all_trades_df[all_trades_df['Profit'] < 0]
    avg_loss = losing_trades['Profit'].mean() if not losing_trades.empty else 0

    if all_trades_df['Profit'].std() > 0:
        sharpe = (all_trades_df['Profit'].mean() / all_trades_df['Profit'].std()) * np.sqrt(252)
    else:
        sharpe = 0

    print("\n" + "=" * 80)
    print("📊 BACKTEST RESULTS - SCREENSHOT RULES")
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

    print("🏆 TOP 5 PAIRS BY P&L:")
    print("=" * 80)
    print(summary_df[['Pair', 'Net_Score', 'Action', 'Trades', 'Win_Rate', 'Total_Profit']].head(5).to_string(index=False))

    print("\n" + "=" * 80)

    os.makedirs("output", exist_ok=True)

    summary_df.to_excel("output/backtest_summary_screenshot.xlsx", index=False)
    print("✅ Saved: output/backtest_summary_screenshot.xlsx")

    all_trades_df.to_excel("output/backtest_trades_screenshot.xlsx", index=False)
    print("✅ Saved: output/backtest_trades_screenshot.xlsx")

    pairs.to_excel("output/backtest_pairs_screenshot.xlsx", index=False)
    print("✅ Saved: output/backtest_pairs_screenshot.xlsx")

    print("\n✅ Backtest complete!")
    print("=" * 80)

if __name__ == "__main__":
    run_backtest()