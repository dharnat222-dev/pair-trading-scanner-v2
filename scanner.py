"""
Professional Pair Trading Scanner V17.2 - SCREENSHOT RULES (90% WIN RATE)
===========================================================================
- NO SECTOR FILTER (all stocks can pair)
- SCREENSHOT SCORING: 
  * Hurst (<0.5 = 1, >=0.5 = 0)
  * CADF (99% = 3, 95% = 2, 90% = 1, <90% = 0)
  * Correlation (>=80% = 2, >=70% = 1, <70% = 0)
- Net Score >= 3 for entry
- Z-Score > +2 or < -2 for entry
- 30-day Z-Score window
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from statsmodels.tsa.stattools import coint, adfuller
import statsmodels.api as sm
import os
import zipfile
import io
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
import warnings
warnings.filterwarnings('ignore')

# ==================== SCREENSHOT SCORING RULES ====================
# Hurst Scoring (સ્ક્રીનશોટ પ્રમાણે)
def get_hurst_score(hurst):
    """Hurst < 0.5 = 1, >= 0.5 = 0"""
    return 1 if hurst < 0.5 else 0

# CADF Confidence Scoring (સ્ક્રીનશોટ પ્રમાણે)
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

# Correlation Scoring (સ્ક્રીનશોટ પ્રમાણે)
def get_correlation_score(corr):
    """>=80%→2, >=70%→1, <70%→0"""
    if corr >= 0.80:
        return 2
    elif corr >= 0.70:
        return 1
    else:
        return 0

# Net Score = Hurst + CADF + Correlation
def calculate_net_score(hurst, cadf_confidence, corr):
    """Net Score >=3 માટે Entry"""
    return get_hurst_score(hurst) + get_cadf_score(cadf_confidence) + get_correlation_score(corr)

# ==================== HARD FILTERS (SCREENSHOT RULES) ====================
CORRELATION_THRESHOLD = 0.70          # Minimum correlation for scoring
COINTEGRATION_THRESHOLD = 0.10        # P-value threshold
ZSCORE_ENTRY = 2.0                    # > +2 or < -2 (સ્ક્રીનશોટ)
ZSCORE_THRESHOLD = 2.0                # Entry threshold
MIN_NET_SCORE = 3                     # Net Score >= 3 (સ્ક્રીનશોટ)
ROLLING_WINDOW = 30                   # 30 days Z-Score (સ્ક્રીનશોટ)
ADF_THRESHOLD = 0.10                  # ADF P-value
BETA_MIN = 0.50
BETA_MAX = 1.50
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000

# ==================== SMARTAPI MOCK MODE ====================
USE_MOCK_API = True

if USE_MOCK_API:
    print("🔧 USING MOCK MODE - No real orders will be placed")

    class SmartConnect:
        def __init__(self, api_key=None):
            self.api_key = api_key
            print("🔧 Mock SmartConnect initialized")

        def generateSession(self, clientCode, password, totp):
            return {'data': {'jwtToken': 'mock', 'refreshToken': 'mock'}}

        def getfeedToken(self):
            return 'mock'

        def getProfile(self, refresh):
            return {'data': {'name': 'Mock User'}}

        def ltpData(self, exchange, symbol, token):
            import random
            return {'data': {'ltp': round(random.uniform(100, 500), 2)}}

        def placeOrder(self, params):
            import time
            order_id = f"MOCK_ORDER_{int(time.time())}"
            print(f"🔧 MOCK ORDER: {params}")
            return order_id

        def searchScrip(self, exchange, symbol):
            return {'data': [{'symbol': symbol, 'token': 'mock'}]}
else:
    try:
        from smartapi import SmartConnect
        print("✅ Using smartapi-python")
    except ImportError:
        print("❌ smartapi-python not found, falling back to mock mode")
        class SmartConnect:
            def __init__(self, api_key=None):
                self.api_key = api_key
                print("🔧 Fallback Mock SmartConnect")

            def generateSession(self, clientCode, password, totp):
                return {'data': {'jwtToken': 'mock', 'refreshToken': 'mock'}}

            def getfeedToken(self):
                return 'mock'

            def getProfile(self, refresh):
                return {'data': {'name': 'Mock User'}}

            def ltpData(self, exchange, symbol, token):
                import random
                return {'data': {'ltp': round(random.uniform(100, 500), 2)}}

            def placeOrder(self, params):
                import time
                return f"MOCK_ORDER_{int(time.time())}"

            def searchScrip(self, exchange, symbol):
                return {'data': [{'symbol': symbol, 'token': 'mock'}]}

# ==================== AUTO-DOWNLOAD F&O STOCKS FROM NSE ====================
def get_fno_stocks_from_nse():
    """NSE પાસેથી લેટેસ્ટ F&O સ્ટોક્સ ડાઉનલોડ કરો"""
    print("📥 Downloading latest F&O stock list from NSE...")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Encoding": "gzip, deflate, br",
    }

    for days_back in range(0, 10):
        date = datetime.now() - timedelta(days=days_back)
        date_str = date.strftime("%Y%m%d")
        urls = [
            f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{date_str}_F_0000.csv.zip",
            f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{date_str}.csv.zip",
        ]

        for url in urls:
            try:
                response = requests.get(url, headers=headers, timeout=30)
                if response.status_code == 200:
                    print(f"✅ Downloaded from: {url}")
                    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                        csv_file = z.namelist()[0]
                        with z.open(csv_file) as f:
                            df = pd.read_csv(f)

                    symbol_col = None
                    for col in df.columns:
                        if 'symb' in col.lower():
                            symbol_col = col
                            break

                    if symbol_col is None:
                        symbol_col = df.columns[0]

                    stocks = df[symbol_col].unique().tolist()

                    if 'FinInstrmTp' in df.columns:
                        eq_stocks = df[df['FinInstrmTp'] == 'EQ'][symbol_col].unique().tolist()
                        if eq_stocks:
                            stocks = eq_stocks

                    stocks_with_ns = []
                    for s in stocks:
                        if pd.isna(s):
                            continue
                        s_str = str(s).strip()
                        if s_str and not s_str.isdigit() and not s_str.startswith(' '):
                            stocks_with_ns.append(s_str + ".NS")

                    if len(stocks_with_ns) > 10:
                        print(f"📊 Found {len(stocks_with_ns)} F&O stocks from NSE")
                        return stocks_with_ns

            except Exception as e:
                continue

    print("❌ Could not download from NSE, using fallback")
    return []

# ==================== STATIC F&O LIST (FALLBACK) ====================
STATIC_FNO_STOCKS = [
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

# ==================== LOAD STOCKS ====================
FNO_STOCKS = get_fno_stocks_from_nse()

if not FNO_STOCKS or len(FNO_STOCKS) < 50:
    print("⚠️ Using static F&O list")
    FNO_STOCKS = STATIC_FNO_STOCKS

BAD_TICKERS = ['LTIM.NS', 'GMRINFRA.NS', 'JSPL.NS', 'WHIRLPOOL.NS', 
               'GALAXYSURF.NS', 'BAYERCROP.NS', 'CSBBANK.NS', 'BANKNIFTY.NS',
               'NIFTYNXT50.NS', 'NIFTY.NS', 'FINNIFTY.NS', 'MIDCPNIFTY.NS']
FNO_STOCKS = [s for s in FNO_STOCKS if s not in BAD_TICKERS]

TICKERS = list(dict.fromkeys(FNO_STOCKS))
START_DATE = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE = datetime.now().strftime("%Y-%m-%d")

print(f"📊 Total stocks loaded: {len(TICKERS)}")

# ==================== DATA FETCHING ====================
def fetch_data_individual(tickers, start_date, end_date):
    print(f"    Downloading {len(tickers)} stocks...")
    close_data = {}
    volume_data = {}
    total = len(tickers)
    for i, ticker in enumerate(tickers, 1):
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 20:
                clean = ticker.replace('.NS', '')
                close_data[clean] = hist['Close']
                volume_data[clean] = hist['Volume']
            if i % 20 == 0:
                print(f"    Downloaded {i}/{total} stocks ({len(close_data)} successful)")
        except:
            continue
    print(f"    ✅ Loaded {len(close_data)}/{total} stocks")
    close_df = pd.DataFrame(close_data).dropna()
    volume_df = pd.DataFrame(volume_data).dropna()
    common_idx = close_df.index.intersection(volume_df.index)
    if len(common_idx) > 0:
        close_df = close_df.loc[common_idx]
        volume_df = volume_df.loc[common_idx]
    return close_df, volume_df

# ==================== STATISTICAL FUNCTIONS ====================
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

def calculate_hurst_exponent(price_series, max_lag=20):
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

# ==================== SCREENSHOT BASED MEAN REVERSION ====================
def get_mean_reversion_probability_screenshot(row):
    """સ્ક્રીનશોટ નિયમો પ્રમાણે Mean Reversion Probability"""
    try:
        corr = abs(row.get('Correlation', 0.7))
        coint_p = row.get('Cointegration_PValue', 0.05)
        hurst = row.get('Hurst', 0.5)
        half_life = row.get('Half_Life', 60)
        adf_p = row.get('ADF_PValue', 0.05)
        z_score = abs(row.get('Z_Score', 0))
        
        # Screenshot scoring
        hurst_score = 1 if hurst < 0.5 else 0
        cadf_score = get_cadf_score(row.get('CADF_Confidence', 0))
        corr_score = get_correlation_score(corr)
        net_score = hurst_score + cadf_score + corr_score
        
        # Z-Score score
        z_score_score = min(z_score / ZSCORE_ENTRY, 1.0)
        
        # Cointegration score
        coint_score = 1 - min(coint_p / 0.05, 1.0)
        
        # Half-life score
        if half_life <= 30:
            hl_score = 1.0
        elif half_life <= 60:
            hl_score = 0.7
        elif half_life <= 90:
            hl_score = 0.4
        else:
            hl_score = 0.1
        
        # Weighted score (screenshot weighted)
        total_score = (0.30 * net_score / 6 + 0.25 * coint_score + 
                       0.20 * hl_score + 0.15 * z_score_score + 0.10 * (1 - min(adf_p / 0.05, 1.0)))
        
        return min(round(total_score * 100, 2), 100.0)
    except:
        return 50.0

def get_mean_reversion_rating_screenshot(row):
    """સ્ક્રીનશોટ નિયમો પ્રમાણે Rating"""
    half_life = row.get('Half_Life', 60)
    hurst = row.get('Hurst', 0.5)
    coint = row.get('Cointegration_PValue', 0.05)
    corr = abs(row.get('Correlation', 0.7))
    net_score = row.get('Net_Score', 0)
    
    score = 0
    
    # Hurst (સ્ક્રીનશોટ)
    if hurst < 0.5:
        score += 4
    else:
        score += 1
    
    # CADF (સ્ક્રીનશોટ)
    cadf_conf = row.get('CADF_Confidence', 0)
    if cadf_conf >= 99:
        score += 4
    elif cadf_conf >= 95:
        score += 3
    elif cadf_conf >= 90:
        score += 2
    else:
        score += 1
    
    # Correlation (સ્ક્રીનશોટ)
    if corr >= 0.80:
        score += 4
    elif corr >= 0.70:
        score += 3
    else:
        score += 1
    
    # Net Score
    if net_score >= 5:
        score += 4
    elif net_score >= 4:
        score += 3
    elif net_score >= 3:
        score += 2
    else:
        score += 1
    
    if score >= 14:
        return "Excellent"
    elif score >= 11:
        return "Good"
    elif score >= 8:
        return "Average"
    else:
        return "Poor"

def get_trade_quality_screenshot(row):
    """સ્ક્રીનશોટ પ્રમાણે Trade Quality"""
    net_score = row.get('Net_Score', 0)
    mr_prob = row.get('MeanReversion_Prob', 50)
    z_score = abs(row.get('Z_Score', 0))
    
    # Net Score based quality
    if net_score >= 5:
        net_quality = 100
    elif net_score >= 4:
        net_quality = 80
    elif net_score >= 3:
        net_quality = 60
    else:
        net_quality = 30
    
    # Z-Score based quality
    z_quality = min(z_score / ZSCORE_ENTRY, 1.0) * 100
    
    combined = (0.5 * net_quality + 0.3 * mr_prob + 0.2 * z_quality)
    
    if combined >= 85:
        return "A+"
    elif combined >= 75:
        return "A"
    elif combined >= 65:
        return "B+"
    elif combined >= 55:
        return "B"
    else:
        return "C"

def get_position_size(row):
    vol_score = 1 - min(row['Volatility'] / 0.4, 1)
    liq_score = min(row['Avg_Volume_1'] / 10000000, 1)
    beta_score = 1 - min(abs(row['Beta'] - 1) / 0.2, 1)
    total_score = (0.4 * vol_score + 0.4 * liq_score + 0.2 * beta_score)
    if total_score >= 0.7:
        return "Large"
    elif total_score >= 0.4:
        return "Medium"
    else:
        return "Small"

# ==================== PAIR ANALYSIS (NO SECTOR FILTER) ====================
def analyze_pair(ticker1, ticker2, close_prices, volume_data):
    s1 = close_prices[ticker1]
    s2 = close_prices[ticker2]
    if len(s1) < 100 or len(s2) < 100:
        return None
    
    ret1 = s1.pct_change().dropna()
    ret2 = s2.pct_change().dropna()
    if len(ret1) < 100 or len(ret2) < 100:
        return None
    
    corr = ret1.corr(ret2)
    if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
        return None
    
    # Rolling correlation check with 30-day window (screenshot)
    rolling_corr = ret1.rolling(window=ROLLING_WINDOW).corr(ret2)
    if len(rolling_corr) > 0:
        rolling_corr_last = rolling_corr.iloc[-1]
        if pd.isna(rolling_corr_last) or abs(rolling_corr_last) < 0.5:
            return None
    else:
        return None
    
    # Cointegration test
    try:
        score, p_value, _ = coint(s1, s2)
    except:
        return None
    if p_value > COINTEGRATION_THRESHOLD:
        return None
    
    # Beta calculation
    try:
        X = sm.add_constant(s1)
        model = sm.OLS(s2, X).fit()
        beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
    except:
        beta, alpha = np.polyfit(s1.values, s2.values, 1)
    
    if beta < BETA_MIN or beta > BETA_MAX:
        return None
    
    # Spread and ADF
    spread = s1 - beta * s2
    try:
        adf_result = adfuller(spread.dropna(), autolag='AIC')
        adf_stat = adf_result[0]
        adf_pvalue = adf_result[1]
        critical_values = adf_result[4]
        cadf_confidence = get_cadf_confidence(adf_stat, critical_values)
    except:
        adf_stat = -2.0
        adf_pvalue = 0.10
        cadf_confidence = 0
    
    if adf_pvalue > ADF_THRESHOLD:
        return None
    
    # Volatility
    annualized_vol = ret1.std() * np.sqrt(252)
    if annualized_vol > VOLATILITY_THRESHOLD:
        return None
    
    # Liquidity
    try:
        vol1 = volume_data[ticker1].tail(20).mean()
        vol2 = volume_data[ticker2].tail(20).mean()
        if vol1 < LIQUIDITY_THRESHOLD or vol2 < LIQUIDITY_THRESHOLD:
            return None
    except:
        return None

    # ========== Z-SCORE (30-day window - SCREENSHOT) ==========
    if len(spread) < ROLLING_WINDOW:
        return None
    
    rolling_mean = spread.rolling(window=ROLLING_WINDOW).mean()
    rolling_std = spread.rolling(window=ROLLING_WINDOW).std()
    last_spread = spread.iloc[-1]
    last_mean = rolling_mean.iloc[-1]
    last_std = rolling_std.iloc[-1]
    
    if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
        return None
    
    zscore = (last_spread - last_mean) / last_std
    
    # ========== SCREENSHOT SCORING ==========
    hurst = calculate_hurst_exponent(spread)
    half_life = calculate_half_life(spread)
    
    # Screenshot Scores
    hurst_score = get_hurst_score(hurst)
    cadf_score = get_cadf_score(cadf_confidence)
    corr_score = get_correlation_score(abs(corr))
    net_score = hurst_score + cadf_score + corr_score
    
    # ========== ENTRY CHECK (Net Score >=3 AND |Z-Score| > 2) ==========
    if net_score >= MIN_NET_SCORE and abs(zscore) > ZSCORE_ENTRY:
        entry_status = "✅ ENTRY"
        action1, action2 = get_signal(zscore)
    else:
        entry_status = "⏳ WAIT"
        action1, action2 = 'NO TRADE', 'NO TRADE'
    
    # Additional metrics
    try:
        full_mean = spread.mean()
        full_std = spread.std()
        if full_std > 0:
            full_z_scores = (spread - full_mean) / full_std
            zscore_percentile = (full_z_scores < zscore).sum() / len(full_z_scores) * 100
            zscore_percentile = round(zscore_percentile, 2)
        else:
            zscore_percentile = 50.0
    except:
        zscore_percentile = 50.0
    
    distance_pct = ((last_spread - last_mean) / last_mean) * 100 if last_mean != 0 else 0
    entry_spread = last_spread
    target_spread = last_mean
    stop_spread = last_mean + 3 * last_std
    expected_move = abs(entry_spread - target_spread)
    expected_return_pct = (expected_move / abs(entry_spread)) * 100 if entry_spread != 0 else 0
    risk_reward = min(expected_move / (3 * last_std), 5.0) if last_std > 0 else 0
    
    return {
        'Ticker1': ticker1, 
        'Ticker2': ticker2,
        'Correlation': round(corr, 4),
        'Rolling_Correlation': round(rolling_corr_last, 4),
        'Cointegration_PValue': round(p_value, 4),
        'Z_Score': round(zscore, 4),
        'ZScore_Percentile': zscore_percentile,
        'Beta': round(beta, 4),
        'Volatility': round(annualized_vol, 4),
        'Spread': round(last_spread, 4),
        'Rolling_Mean': round(last_mean, 4),
        'Rolling_Std': round(last_std, 4),
        'Distance_Pct': round(distance_pct, 2),
        'Avg_Volume_1': round(vol1, 0),
        'Avg_Volume_2': round(vol2, 0),
        'Half_Life': round(half_life, 2) if half_life != float('inf') else 999.99,
        'Hurst': round(hurst, 4),
        'CADF_Confidence': cadf_confidence,
        'ADF_Statistic': round(adf_stat, 4),
        'ADF_PValue': round(adf_pvalue, 4),
        # Screenshot Scores
        'Hurst_Score': hurst_score,
        'CADF_Score': cadf_score,
        'Correlation_Score': corr_score,
        'Net_Score': net_score,
        # Entry Info
        'Entry_Status': entry_status,
        'Action1': action1,
        'Action2': action2,
        # Trade Levels
        'Entry_Spread': round(entry_spread, 4),
        'Target_Spread': round(target_spread, 4),
        'Stop_Spread': round(stop_spread, 4),
        'Expected_Move': round(expected_move, 4),
        'Expected_Return_Pct': round(expected_return_pct, 2),
        'Risk_Reward': round(risk_reward, 2),
        'Same_Sector': True,
        # Config
        'Min_Net_Score_Required': MIN_NET_SCORE,
        'ZScore_Entry_Threshold': ZSCORE_ENTRY,
        'ZScore_Window': ROLLING_WINDOW
    }

def get_signal(zscore):
    """Z-Score > +2 = SELL, < -2 = BUY (સ્ક્રીનશોટ પ્રમાણે)"""
    if zscore > ZSCORE_ENTRY:
        return 'SELL', 'BUY'
    elif zscore < -ZSCORE_ENTRY:
        return 'BUY', 'SELL'
    else:
        return 'NO TRADE', 'NO TRADE'

# ==================== MAIN ====================
def main():
    print("=" * 80)
    print("🚀 PROFESSIONAL PAIR TRADING SCANNER V17.2 - SCREENSHOT RULES")
    print("=" * 80)
    print("📋 SCREENSHOT RULES APPLIED:")
    print(f"   • Hurst (<0.5 = 1, >=0.5 = 0)")
    print(f"   • CADF (99%=3, 95%=2, 90%=1, <90%=0)")
    print(f"   • Correlation (>=80%=2, >=70%=1, <70%=0)")
    print(f"   • Net Score >= {MIN_NET_SCORE} for entry")
    print(f"   • Z-Score > +{ZSCORE_ENTRY} or < -{ZSCORE_ENTRY} for entry")
    print(f"   • Z-Score Window: {ROLLING_WINDOW} days")
    print("=" * 80)

    if USE_MOCK_API:
        print("⚠️  MOCK MODE ACTIVE - No real orders will be placed")
    print(f"\n📊 Total stocks loaded: {len(TICKERS)}")

    print(f"\n📥 Fetching data...")
    close_prices, volume_data = fetch_data_individual(TICKERS, START_DATE, END_DATE)

    if close_prices.empty:
        print("❌ No data available")
        return

    print(f"\n✅ Loaded {len(close_prices.columns)} stocks")

    if len(close_prices.columns) < 2:
        print("❌ Need at least 2 stocks")
        return

    tickers = list(close_prices.columns)
    total_pairs = len(tickers) * (len(tickers) - 1) // 2

    print(f"\n🔍 Testing {total_pairs:,} pairs...")
    print("    ⏳ This may take 5-10 minutes...")

    pairs = [(tickers[i], tickers[j]) for i in range(len(tickers)) for j in range(i+1, len(tickers))]
    results = []

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(analyze_pair, t1, t2, close_prices, volume_data): (t1, t2) for t1, t2 in pairs}
        processed = 0
        for future in as_completed(futures):
            result = future.result()
            if result:
                results.append(result)
            processed += 1
            if processed % 500 == 0 or processed == total_pairs:
                print(f"    Processed {processed:,}/{total_pairs:,} pairs ({len(results)} found)")

    print(f"\n✅ Found {len(results)} qualified pairs")

    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    df = pd.DataFrame(results)
    
    if not df.empty:
        # Screenshot metrics
        df['MeanReversion_Prob'] = df.apply(get_mean_reversion_probability_screenshot, axis=1)
        df['MeanReversion_Rating'] = df.apply(get_mean_reversion_rating_screenshot, axis=1)
        df['Position_Size'] = df.apply(get_position_size, axis=1)
        df['Trade_Quality'] = df.apply(get_trade_quality_screenshot, axis=1)
        
        # Sort by Net Score and Z-Score
        df = df.sort_values(by=['Net_Score', 'Z_Score'], ascending=[False, False])
        
        # Final columns (Screenshot format)
        final_columns = [
            'Ticker1', 'Action1', 'Ticker2', 'Action2',
            'Net_Score', 'Z_Score', 'Entry_Status',
            'Trade_Quality', 'MeanReversion_Rating', 'MeanReversion_Prob',
            'Hurst_Score', 'CADF_Score', 'Correlation_Score',
            'Hurst', 'CADF_Confidence', 'Correlation',
            'Rolling_Correlation', 'Cointegration_PValue', 
            'ADF_Statistic', 'ADF_PValue', 'Beta', 'Half_Life',
            'Position_Size', 'Risk_Reward', 'Volatility',
            'Spread', 'Rolling_Mean', 'Rolling_Std', 'Distance_Pct',
            'ZScore_Percentile',
            'Entry_Spread', 'Target_Spread', 'Stop_Spread',
            'Expected_Move', 'Expected_Return_Pct',
            'Avg_Volume_1', 'Avg_Volume_2',
            'ZScore_Window', 'Min_Net_Score_Required', 'ZScore_Entry_Threshold'
        ]
        
        # Filter only entry pairs
        df_entry = df[df['Entry_Status'] == '✅ ENTRY']
        df_wait = df[df['Entry_Status'] == '⏳ WAIT']
        
        # Save all final pairs
        df[final_columns].to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx ({len(df):,} pairs)")
        
        # Save only entry pairs
        if not df_entry.empty:
            df_entry[final_columns].to_excel(f"{output_dir}/pair_signals_entry.xlsx", index=False)
            print(f"    ✓ pair_signals_entry.xlsx ({len(df_entry):,} ENTRY pairs)")
        
        # Save waiting pairs
        if not df_wait.empty:
            df_wait[final_columns].to_excel(f"{output_dir}/pair_signals_wait.xlsx", index=False)
            print(f"    ✓ pair_signals_wait.xlsx ({len(df_wait):,} WAIT pairs)")
        
        # Top 10
        df_top10 = df_entry.nlargest(10, ['Net_Score', 'MeanReversion_Prob']) if not df_entry.empty else df.nlargest(10, ['Net_Score', 'MeanReversion_Prob'])
        df_top10[final_columns].to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)
        print(f"    ✓ pair_signals_top10.xlsx ({len(df_top10)} best opportunities)")

    else:
        print("    ⚠️ No pairs found")

    print(f"\n🗜️ Creating ZIP...")
    with zipfile.ZipFile("pair_signals.zip", 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in os.listdir(output_dir):
            if f.endswith('.xlsx'):
                z.write(os.path.join(output_dir, f), f)
    print(f"    ✅ pair_signals.zip created")

    print("\n" + "=" * 80)
    print("✅ SCAN COMPLETE!")
    print(f"    Stocks analyzed: {len(close_prices.columns)}")
    print(f"    Pairs tested: {total_pairs:,}")
    print(f"    Qualified pairs: {len(results):,}")
    
    if not df.empty:
        entry_count = len(df[df['Entry_Status'] == '✅ ENTRY'])
        print(f"    ENTRY PAIRS (Net Score >= {MIN_NET_SCORE} & |Z-Score| > {ZSCORE_ENTRY}): {entry_count:,}")
        
        if entry_count > 0:
            print("\n📈 TOP 5 ENTRY PAIRS:")
            top = df[df['Entry_Status'] == '✅ ENTRY'].nlargest(5, ['Net_Score', 'Z_Score'])[
                ['Ticker1', 'Action1', 'Ticker2', 'Action2', 
                 'Net_Score', 'Z_Score', 'Trade_Quality']
            ]
            for _, row in top.iterrows():
                print(f"    {row['Ticker1']:15} {row['Action1']:4} {row['Ticker2']:15} {row['Action2']:4} | Net={row['Net_Score']} | Z={row['Z_Score']:.2f} | Quality={row['Trade_Quality']}")
    else:
        print("\n💡 No final pairs found. Try lowering thresholds.")

    print("\n📁 Output Files Saved:")
    print("    - output/pair_signals_final.xlsx (All pairs with screenshot scores)")
    print("    - output/pair_signals_entry.xlsx (Only ENTRY pairs)")
    print("    - output/pair_signals_wait.xlsx (WAIT pairs)")
    print("    - output/pair_signals_top10.xlsx (Top 10)")
    print("    - pair_signals.zip")
    print("=" * 80)

if __name__ == "__main__":
    main()