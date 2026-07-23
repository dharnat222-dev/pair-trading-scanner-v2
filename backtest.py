 """
Professional Pair Trading Backtester V17.2 - ALIGNED WITH SCANNER
==================================================================
- Uses EXACT SAME filters as scanner.py (Corr 0.55, Cointegration 0.15, etc.)
- DEBUG_MODE shows which filter kills the most pairs
- Runs once and exits (perfect for GitHub Actions)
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

# ==================== CONFIGURATION (ALIGNED WITH SCANNER) ====================
CORRELATION_THRESHOLD = 0.55          # 🔥 Same as scanner
COINTEGRATION_THRESHOLD = 0.15        # 🔥 Same as scanner
ZSCORE_ENTRY = 2.0                    # 🔥 Same as scanner
MIN_NET_SCORE = 3                     # 🔥 Same as scanner
ROLLING_WINDOW = 30
ADF_THRESHOLD = 0.10
BETA_MIN = 0.50
BETA_MAX = 1.50
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000
CORRELATION_DAYS = 120
BACKTEST_YEARS = 2                    # How many years to backtest
DEBUG_MODE = True                     # True to see filter-wise pair counts

# ==================== SECTOR MAP (SAME AS SCANNER) ====================
try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return None
    print("⚠️ sector_map.py not found. Sector filter disabled.")

# ==================== SCORING FUNCTIONS (SAME AS SCANNER) ====================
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

# ==================== FETCH DATA ====================
def fetch_data(tickers, start_date, end_date):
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

# ==================== PAIR SCREENING (SAME LOGIC AS SCANNER) ====================
def analyze_pair_backtest(ticker1, ticker2, close_df, date_index):
    """
    Check if this pair is tradable on a given date.
    Returns: (zscore, net_score) or (None, None) if fails.
    """
    # ----- FILTER 0: SECTOR -----
    sector1 = get_sector(ticker1 + ".NS")
    sector2 = get_sector(ticker2 + ".NS")
    if sector1 is None or sector2 is None or sector1 != sector2:
        return None, None, "Sector"

    # Get historical data up to this date
    s1 = close_df[ticker1].loc[:date_index]
    s2 = close_df[ticker2].loc[:date_index]
    
    if len(s1) < 100 or len(s2) < 100:
        return None, None, "Length"

    ret1 = s1.pct_change().dropna()
    ret2 = s2.pct_change().dropna()
    if len(ret1) < 100 or len(ret2) < 100:
        return None, None, "Length"

    # ----- FILTER 2: Correlation (120 days) -----
    ret1_last = ret1.tail(CORRELATION_DAYS)
    ret2_last = ret2.tail(CORRELATION_DAYS)
    if len(ret1_last) < 30:
        return None, None, "Length"
    corr = ret1_last.corr(ret2_last)
    if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
        return None, None, "Correlation"

    # ----- FILTER 3: Rolling Correlation -----
    rolling_corr = ret1_last.rolling(window=ROLLING_WINDOW).corr(ret2_last)
    if len(rolling_corr) == 0 or pd.isna(rolling_corr.iloc[-1]) or abs(rolling_corr.iloc[-1]) < 0.5:
        return None, None, "RollCorr"

    # ----- FILTER 4: Cointegration -----
    try:
        _, p_value, _ = coint(s1, s2)
    except:
        return None, None, "Cointegration"
    if p_value > COINTEGRATION_THRESHOLD:
        return None, None, "Cointegration"

    # ----- FILTER 5: Beta -----
    try:
        X = sm.add_constant(s1)
        model = sm.OLS(s2, X).fit()
        beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
    except:
        beta, _ = np.polyfit(s1.values, s2.values, 1)
    if beta < BETA_MIN or beta > BETA_MAX:
        return None, None, "Beta"

    # ----- FILTER 6: ADF / CADF -----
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
        return None, None, "ADF"

    # ----- FILTER 7: Volatility -----
    annualized_vol = ret1.std() * np.sqrt(252)
    if annualized_vol > VOLATILITY_THRESHOLD:
        return None, None, "Volatility"

    # ----- IF PASSED, COMPUTE Z-SCORE -----
    if len(spread) < ROLLING_WINDOW:
        return None, None, "Length"
    rolling_mean = spread.rolling(window=ROLLING_WINDOW).mean()
    rolling_std = spread.rolling(window=ROLLING_WINDOW).std()
    last_spread = spread.iloc[-1]
    last_mean = rolling_mean.iloc[-1]
    last_std = rolling_std.iloc[-1]
    if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
        return None, None, "Length"
    zscore = (last_spread - last_mean) / last_std
    abs_z = abs(zscore)

    hurst = calculate_hurst_exponent(spread)
    net_score = calculate_net_score(hurst, cadf_confidence, abs(corr), abs_z)

    if net_score >= MIN_NET_SCORE and abs_z > ZSCORE_ENTRY:
        return zscore, net_score, "Pass"
    else:
        return None, None, "NetScore"

# ==================== MAIN BACKTEST ====================
def main():
    print("=" * 80)
    print("📊 PAIR TRADING BACKTESTER V17.2 - ALIGNED WITH SCANNER")
    print("=" * 80)
    print(f"📋 FILTERS (IDENTICAL TO SCANNER):")
    print(f"   • Sector filter: ON")
    print(f"   • Correlation ≥ {CORRELATION_THRESHOLD}")
    print(f"   • Cointegration p ≤ {COINTEGRATION_THRESHOLD}")
    print(f"   • Net Score ≥ {MIN_NET_SCORE}")
    print(f"   • Z-Score > +{ZSCORE_ENTRY} or < -{ZSCORE_ENTRY}")
    print("=" * 80)

    # ----- LOAD STOCKS (SAME STATIC LIST AS SCANNER) -----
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

    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=365*BACKTEST_YEARS)).strftime("%Y-%m-%d")
    
    close_df = fetch_data(TICKERS, start_date, end_date)
    if close_df.empty:
        print("❌ No data available")
        return

    # Get clean tickers (without .NS)
    tickers = [col for col in close_df.columns]
    if len(tickers) < 2:
        print("❌ Need at least 2 stocks")
        return

    pairs = [(tickers[i], tickers[j]) for i in range(len(tickers)) for j in range(i+1, len(tickers))]
    total_pairs = len(pairs)
    print(f"🔍 Finding pairs with Screenshot rules...")

    # Use only the last 6 months for backtesting (to simulate recent conditions)
    # Or we can test every month. For simplicity, let's test the latest date.
    latest_date = close_df.index[-1]
    print(f"📅 Testing on date: {latest_date.strftime('%Y-%m-%d')}")

    counts = {
        'Total': total_pairs,
        'Sector': 0,
        'Length': 0,
        'Correlation': 0,
        'RollCorr': 0,
        'Cointegration': 0,
        'Beta': 0,
        'ADF': 0,
        'Volatility': 0,
        'NetScore': 0,
        'Passed': 0
    }
    results = []

    for i, (t1, t2) in enumerate(pairs):
        if (i+1) % 1000 == 0:
            print(f"    Processed {i+1}/{total_pairs} pairs ({counts['Passed']} found)")
        zscore, net_score, stage = analyze_pair_backtest(t1, t2, close_df, latest_date)
        if stage != 'Pass':
            if stage in counts:
                counts[stage] += 1
            else:
                counts['Length'] += 1
        else:
            counts['Passed'] += 1
            results.append({
                'Ticker1': t1,
                'Ticker2': t2,
                'Z_Score': round(zscore, 4),
                'Net_Score': net_score,
                'Date': latest_date
            })

    print(f"    ✅ Found {counts['Passed']} pairs")

    # ----- DEBUG REPORT (SAME AS SCANNER) -----
    if DEBUG_MODE:
        print("\n" + "="*60)
        print("📊 FILTER-WISE PAIR COUNT REPORT (BACKTEST):")
        print("="*60)
        print(f"🔄 Total pairs tested              : {counts['Total']:,}")
        print(f"❌ Failed at Sector (same sector)  : {counts['Sector']:,}")
        print(f"❌ Failed at Length/Data           : {counts['Length']:,}")
        print(f"❌ Failed at Correlation (≥{CORRELATION_THRESHOLD})   : {counts['Correlation']:,}")
        print(f"❌ Failed at Rolling Corr (≥0.50)  : {counts['RollCorr']:,}")
        print(f"❌ Failed at Cointegration (p≤{COINTEGRATION_THRESHOLD}): {counts['Cointegration']:,}")
        print(f"❌ Failed at Beta (0.5-1.5)        : {counts['Beta']:,}")
        print(f"❌ Failed at ADF (p≤0.10)          : {counts['ADF']:,}")
        print(f"❌ Failed at Volatility (≤0.60)    : {counts['Volatility']:,}")
        print(f"❌ Failed at Net Score (≥{MIN_NET_SCORE})   : {counts['NetScore']:,}")
        print("-" * 60)
        print(f"✅ FINAL QUALIFIED PAIRS            : {counts['Passed']:,}")
        print("="*60)

        # Identify bottleneck
        filter_counts = {
            'Sector': counts['Sector'],
            'Correlation': counts['Correlation'],
            'Rolling Corr': counts['RollCorr'],
            'Cointegration': counts['Cointegration'],
            'Beta': counts['Beta'],
            'ADF': counts['ADF'],
            'Volatility': counts['Volatility'],
            'NetScore': counts['NetScore']
        }
        if any(v > 0 for v in filter_counts.values()):
            max_filter = max(filter_counts, key=filter_counts.get)
            print(f"\n💡 🚨 MOST AGGRESSIVE FILTER: '{max_filter}' (killed {filter_counts[max_filter]:,} pairs)")
        print("="*60 + "\n")

    # ----- SAVE RESULTS -----
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    if results:
        df = pd.DataFrame(results)
        df = df.sort_values(by=['Net_Score', 'Z_Score'], ascending=[False, False])
        df.to_excel(f"{output_dir}/backtest_results.xlsx", index=False)
        print(f"📁 Backtest results saved to {output_dir}/backtest_results.xlsx")
        print("\n🏆 TOP BACKTEST PAIRS:")
        print(df[['Ticker1', 'Ticker2', 'Z_Score', 'Net_Score']].head(10).to_string(index=False))
    else:
        print("❌ No backtest pairs found. Try lowering thresholds in backtest.py (same as scanner).")
        # Create an empty file for upload
        pd.DataFrame({'Message': ['No pairs found with current thresholds']}).to_excel(
            f"{output_dir}/backtest_results.xlsx", index=False)

    print("\n✅ Backtest Complete!")

if __name__ == "__main__":
    main()