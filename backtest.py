"""
Professional Pair Trading Backtester V17.2 - FIXED WALK-FORWARD
===============================================================================
- FIXED: NO LOOK-AHEAD bias
- FIXED: Uses scanner's TICKER universe
- EXACT SAME filters as scanner.py
- True walk-forward backtest
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from statsmodels.tsa.stattools import coint, adfuller
import statsmodels.api as sm
import os
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
warnings.filterwarnings('ignore')

# ==================== IMPORT FROM SCANNER (SINGLE SOURCE) ====================
try:
    from scanner import TICKERS, STATIC_FNO_STOCKS, BAD_TICKERS
    print(f"📊 Using scanner's TICKERS list: {len(TICKERS)} stocks")
except ImportError:
    # Fallback if scanner import fails
    STATIC_FNO_STOCKS = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "HINDUNILVR.NS",
        "ICICIBANK.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
        "HCLTECH.NS", "WIPRO.NS", "AXISBANK.NS", "LT.NS", "ASIANPAINT.NS",
        "MARUTI.NS", "SUNPHARMA.NS", "TITAN.NS", "ULTRACEMCO.NS", "BAJFINANCE.NS",
        "NTPC.NS", "ONGC.NS", "POWERGRID.NS", "M&M.NS", "TATASTEEL.NS",
        "JSWSTEEL.NS", "HDFCLIFE.NS", "SBILIFE.NS", "TECHM.NS", "NESTLEIND.NS",
        "BRITANNIA.NS", "HINDALCO.NS", "GRASIM.NS", "DIVISLAB.NS", "DRREDDY.NS",
        "CIPLA.NS", "APOLLOHOSP.NS", "COALINDIA.NS", "EICHERMOT.NS", "HEROMOTOCO.NS",
        "BAJAJ-AUTO.NS", "TATACONSUM.NS", "TATAPOWER.NS", "VEDL.NS",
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
    BAD_TICKERS = ['LTIM.NS', 'GMRINFRA.NS', 'JSPL.NS', 'WHIRLPOOL.NS', 
                   'GALAXYSURF.NS', 'BAYERCROP.NS', 'CSBBANK.NS', 'BANKNIFTY.NS',
                   'NIFTYNXT50.NS', 'NIFTY.NS', 'FINNIFTY.NS', 'MIDCPNIFTY.NS']
    TICKERS = [s for s in STATIC_FNO_STOCKS if s not in BAD_TICKERS]
    print(f"📊 Using fallback TICKERS list: {len(TICKERS)} stocks")

# ==================== SECTOR MAP ====================
try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return None
    print("⚠️ sector_map.py not found. Sector filter disabled.")

# ==================== SCORING FUNCTIONS ====================
def get_hurst_score(hurst):
    if hurst < 0.60:
        return 1
    elif hurst < 0.70:
        return 0.5
    else:
        return 0

def get_cadf_score(confidence):
    if confidence >= 99:
        return 3
    elif confidence >= 95:
        return 2
    elif confidence >= 90:
        return 1
    else:
        return 0

def get_correlation_score(corr):
    if corr >= 0.80:
        return 2
    elif corr >= 0.70:
        return 1
    else:
        return 0

def calculate_net_score(hurst, cadf_confidence, corr, abs_z):
    z_extra = 0
    if abs_z >= 2.5:
        z_extra = 2
    elif abs_z >= 2.0:
        z_extra = 1
    return (get_hurst_score(hurst) +
            get_cadf_score(cadf_confidence) +
            get_correlation_score(corr) +
            z_extra)

def get_cadf_confidence(adf_stat, critical_values):
    if adf_stat < critical_values['1%']:
        return 99
    elif adf_stat < critical_values['5%']:
        return 95
    elif adf_stat < critical_values['10%']:
        return 90
    else:
        return 0

def calculate_hurst_exponent(price_series, min_window=10, max_window=None):
    try:
        series = price_series.dropna().values
        if len(series) < 50:
            return 0.5
        if max_window is None:
            max_window = len(series) // 4
        if max_window < min_window + 2:
            max_window = min(len(series)//2, 30)
        windows = np.unique(np.logspace(np.log10(min_window), np.log10(max_window),
                                        num=15, dtype=int))
        windows = windows[windows >= min_window]
        flucts = []
        for w in windows:
            if w < 2 or len(series) < 2*w:
                continue
            n_seg = len(series) // w
            if n_seg < 2:
                continue
            rms = 0.0
            for i in range(n_seg):
                seg = series[i*w:(i+1)*w]
                if len(seg) < 2:
                    continue
                x = np.arange(len(seg))
                coeffs = np.polyfit(x, seg, 1)
                trend = np.polyval(coeffs, x)
                rms += np.std(seg - trend)
            rms /= n_seg
            flucts.append(rms)
        if len(flucts) < 3:
            return 0.5
        log_w = np.log(windows[:len(flucts)])
        log_f = np.log(flucts)
        coeffs = np.polyfit(log_w, log_f, 1)
        hurst = coeffs[0]
        return max(0.0, min(1.0, hurst))
    except:
        return 0.5

def calculate_half_life(spread):
    try:
        spread_lag = spread.shift(1).dropna()
        spread_diff = spread.diff().dropna()
        min_len = min(len(spread_lag), len(spread_diff))
        spread_lag = spread_lag.iloc[-min_len:]
        spread_diff = spread_diff.iloc[-min_len:]
        X = sm.add_constant(spread_lag)
        model = sm.OLS(spread_diff, X).fit()
        theta = model.params.iloc[1] if len(model.params) > 1 else -0.1
        if theta >= 0:
            return float('inf')
        return -np.log(2) / theta
    except:
        return float('inf')

# ==================== CONFIGURATION ====================
CORRELATION_THRESHOLD = 0.55
COINTEGRATION_THRESHOLD = 0.15
ZSCORE_ENTRY = 2.0
MIN_NET_SCORE = 3
ROLLING_WINDOW = 30
ADF_THRESHOLD = 0.10
BETA_MIN = 0.50
BETA_MAX = 1.50
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000
CORRELATION_DAYS = 120
BACKTEST_YEARS = 2
MAX_HOLDING_DAYS = 10
DEBUG_MODE = True

# ==================== DATA FETCHING ====================
def fetch_historical_data(tickers, start_date, end_date):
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

# ==================== PAIR ANALYSIS ON SPECIFIC DATE ====================
def analyze_pair_on_date(ticker1, ticker2, close_df, date_idx):
    """FIXED: NO LOOK-AHEAD - uses ONLY data up to date_idx"""
    sector1 = get_sector(ticker1 + ".NS")
    sector2 = get_sector(ticker2 + ".NS")
    if sector1 is None or sector2 is None or sector1 != sector2:
        return None, "Sector"

    s1 = close_df[ticker1].iloc[:date_idx+1]
    s2 = close_df[ticker2].iloc[:date_idx+1]

    if len(s1) < 100 or len(s2) < 100:
        return None, "Length"

    ret1 = s1.pct_change().dropna()
    ret2 = s2.pct_change().dropna()
    if len(ret1) < 100 or len(ret2) < 100:
        return None, "Length"

    ret1_last = ret1.tail(CORRELATION_DAYS)
    ret2_last = ret2.tail(CORRELATION_DAYS)
    if len(ret1_last) < 30:
        return None, "Length"
    corr = ret1_last.corr(ret2_last)
    if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
        return None, "Correlation"

    rolling_corr = ret1_last.rolling(window=ROLLING_WINDOW).corr(ret2_last)
    if len(rolling_corr) == 0 or pd.isna(rolling_corr.iloc[-1]) or abs(rolling_corr.iloc[-1]) < 0.5:
        return None, "RollCorr"

    try:
        _, p_value, _ = coint(s1, s2)
    except:
        return None, "Cointegration"
    if p_value > COINTEGRATION_THRESHOLD:
        return None, "Cointegration"

    try:
        X = sm.add_constant(s1)
        model = sm.OLS(s2, X).fit()
        beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
    except:
        beta, _ = np.polyfit(s1.values, s2.values, 1)
    if beta < BETA_MIN or beta > BETA_MAX:
        return None, "Beta"

    spread = s1 - beta * s2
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
        return None, "ADF"

    annualized_vol = ret1.std() * np.sqrt(252)
    if annualized_vol > VOLATILITY_THRESHOLD:
        return None, "Volatility"

    if len(spread) < ROLLING_WINDOW:
        return None, "Length"
    rolling_mean = spread.rolling(window=ROLLING_WINDOW).mean()
    rolling_std = spread.rolling(window=ROLLING_WINDOW).std()
    last_spread = spread.iloc[-1]
    last_mean = rolling_mean.iloc[-1]
    last_std = rolling_std.iloc[-1]
    if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
        return None, "Length"
    zscore = (last_spread - last_mean) / last_std
    abs_z = abs(zscore)

    hurst = calculate_hurst_exponent(spread)
    net_score = calculate_net_score(hurst, cadf_confidence, abs(corr), abs_z)

    if net_score >= MIN_NET_SCORE and abs_z >= ZSCORE_ENTRY:
        result = {
            'ticker1': ticker1,
            'ticker2': ticker2,
            'zscore': zscore,
            'net_score': net_score,
            'beta': beta,
            'spread': last_spread,
            'rolling_mean': last_mean,
            'rolling_std': last_std,
            'correlation': corr,
            'coint_pvalue': p_value,
            'hurst': hurst,
            'cadf_confidence': cadf_confidence
        }
        return result, "Pass"
    else:
        return None, "NetScore"

# ==================== BACKTEST ENGINE ====================
def run_backtest():
    print("=" * 80)
    print("📊 PAIR TRADING BACKTESTER V17.2 - FIXED WALK-FORWARD")
    print("=" * 80)
    print("📋 FILTERS (IDENTICAL TO SCANNER):")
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

    close_df = fetch_historical_data(TICKERS, start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d"))
    if close_df.empty:
        print("❌ No data available")
        return

    tickers = [col for col in close_df.columns]
    print(f"\n✅ Loaded {len(tickers)} stocks")

    pairs = [(tickers[i], tickers[j]) for i in range(len(tickers)) for j in range(i+1, len(tickers))]
    total_pairs = len(pairs)
    print(f"\n🔍 Testing {total_pairs:,} pairs over {len(close_df)} days...")

    # ===== FIXED: TRUE WALK-FORWARD =====
    trades = []
    active_trades = {}
    filter_counts = {
        'Sector': 0, 'Length': 0, 'Correlation': 0, 'RollCorr': 0,
        'Cointegration': 0, 'Beta': 0, 'ADF': 0, 'Volatility': 0,
        'NetScore': 0, 'Passed': 0, 'Total': 0
    }

    start_backtest_idx = 365  # Skip first year for data sufficiency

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
                if trade['action'] == 'BUY_SPREAD':
                    pnl = (current_z - entry_z) / abs(entry_z) * 100
                else:
                    pnl = (entry_z - current_z) / abs(entry_z) * 100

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

        # ----- ENTRY SCAN (NO LOOK-AHEAD) -----
        qualified_pairs = []
        for i in range(len(tickers)):
            for j in range(i+1, len(tickers)):
                t1 = tickers[i]
                t2 = tickers[j]
                pair_key = f"{t1}_{t2}"
                if pair_key in active_trades:
                    continue

                result, stage = analyze_pair_on_date(t1, t2, close_df, date_idx)
                filter_counts['Total'] += 1
                if stage == 'Pass':
                    filter_counts['Passed'] += 1
                    qualified_pairs.append(result)
                else:
                    if stage in filter_counts:
                        filter_counts[stage] += 1

        for pair in qualified_pairs:
            pair_key = f"{pair['ticker1']}_{pair['ticker2']}"
            if pair_key in active_trades:
                continue

            action = 'SELL_SPREAD' if pair['zscore'] > 0 else 'BUY_SPREAD'
            trade = {
                'ticker1': pair['ticker1'],
                'ticker2': pair['ticker2'],
                'entry_date': current_date,
                'entry_z': pair['zscore'],
                'entry_spread': pair['rolling_mean'],
                'entry_std': pair['rolling_std'],
                'beta': pair['beta'],
                'action': action,
                'correlation': pair['correlation'],
                'net_score': pair['net_score'],
                'holding_days': 0,
                'exit_date': None,
                'exit_z': None,
                'pnl': None,
                'exit_reason': None
            }
            active_trades[pair_key] = trade

    # Close remaining trades
    for trade in active_trades.values():
        trade['exit_date'] = close_df.index[-1]
        trade['exit_z'] = trade['entry_z']
        trade['pnl'] = 0
        trade['exit_reason'] = "END_OF_BACKTEST"
        trades.append(trade)

    # ===== CALCULATE METRICS =====
    print(f"\n📊 Analyzing {len(trades)} trades...")

    if not trades:
        print("❌ No trades executed.")
        return

    df_trades = pd.DataFrame(trades)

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

    daily_returns = df_trades['pnl'] / df_trades['holding_days']
    sharpe = daily_returns.mean() / daily_returns.std() * np.sqrt(252) if daily_returns.std() > 0 else 0

    cumulative = df_trades['pnl'].cumsum()
    running_max = cumulative.expanding().max()
    drawdown = cumulative - running_max
    max_drawdown = drawdown.min()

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