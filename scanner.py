"""
Professional Pair Trading Scanner V16 - WITH ACTION1/ACTION2 COLUMNS
====================================================================
- Auto-download latest F&O stocks from NSE (supports TckrSymb column)
- Fallback to static list if download fails
- Full pair analysis with 10+ filters
- Action1/Action2 columns for BUY/SELL
- GitHub Actions ready with Excel exports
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

# ==================== CONFIGURATION ====================
CORRELATION_THRESHOLD = 0.70
COINTEGRATION_THRESHOLD = 0.15
BETA_MIN = 0.50
BETA_MAX = 1.50
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000
ZSCORE_THRESHOLD = 1.2
ADF_THRESHOLD = 0.15
ROLLING_CORR_THRESHOLD = 0.50
ROLLING_WINDOW = 60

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

# ==================== SECTOR MAP ====================
def get_sector(ticker):
    """Stock sector mapping"""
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
    return sector_map.get(ticker_clean, "UNKNOWN")

# ==================== AUTO-DOWNLOAD F&O STOCKS FROM NSE ====================
def get_fno_stocks_from_nse():
    """NSE પાસેથી લેટેસ્ટ F&O સ્ટોક્સ ડાઉનલોડ કરો"""
    print("📥 Downloading latest F&O stock list from NSE...")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Encoding": "gzip, deflate, br",
    }
    
    # Try multiple URL formats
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
                    
                    # Find symbol column (NSE uses 'TckrSymb' in new format)
                    symbol_col = None
                    for col in df.columns:
                        col_clean = col.strip().upper()
                        if col_clean in ['SYMBOL', 'SYMB', 'TCKRSYMB', 'TCKRSYMBOL', 'TICKER', 'TCKRSYMB ']:
                            symbol_col = col
                            break
                    
                    if symbol_col is None:
                        for col in df.columns:
                            if 'symb' in col.lower():
                                symbol_col = col
                                break
                    
                    if symbol_col is None:
                        symbol_col = df.columns[0]
                    
                    print(f"✅ Using symbol column: {symbol_col}")
                    
                    # Get unique symbols
                    stocks = df[symbol_col].unique().tolist()
                    
                    # Filter for Equity if possible
                    if 'FinInstrmTp' in df.columns:
                        eq_stocks = df[df['FinInstrmTp'] == 'EQ'][symbol_col].unique().tolist()
                        if eq_stocks:
                            stocks = eq_stocks
                    elif 'INSTRUMENT' in df.columns:
                        eq_stocks = df[df['INSTRUMENT'] == 'EQ'][symbol_col].unique().tolist()
                        if eq_stocks:
                            stocks = eq_stocks
                    
                    # Clean and add .NS suffix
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
# Try auto-download first
FNO_STOCKS = get_fno_stocks_from_nse()

# Fallback to static list if download fails or returns too few stocks
if not FNO_STOCKS or len(FNO_STOCKS) < 50:
    print("⚠️ Using static F&O list (auto-download failed or returned too few stocks)")
    FNO_STOCKS = STATIC_FNO_STOCKS

# Remove bad tickers
BAD_TICKERS = ['LTIM.NS', 'GMRINFRA.NS', 'JSPL.NS', 'WHIRLPOOL.NS', 
               'GALAXYSURF.NS', 'BAYERCROP.NS', 'CSBBANK.NS', '2026-07-09.NS']
FNO_STOCKS = [s for s in FNO_STOCKS if s not in BAD_TICKERS]

# Remove duplicates and sort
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

def calculate_final_score(row):
    corr_score = abs(row['Correlation'])
    coint_score = 1 - min(row['Cointegration_PValue'] / 0.05, 1)
    z_score = min(abs(row['Z_Score']) / 5, 1)
    beta_score = 1 - min(abs(row['Beta'] - 1) / 0.2, 1)
    liquidity_score = min(row['Avg_Volume_1'] / 10000000, 1)
    half_life = row.get('Half_Life', 60)
    if half_life <= 30:
        hl_score = 1.0
    elif half_life <= 60:
        hl_score = 0.7
    elif half_life <= 90:
        hl_score = 0.4
    else:
        hl_score = 0.1
    hurst = row.get('Hurst', 0.5)
    if hurst < 0.45:
        hurst_score = 1.0
    elif hurst < 0.55:
        hurst_score = 0.7
    elif hurst < 0.60:
        hurst_score = 0.4
    else:
        hurst_score = 0.1
    vol_score = 1 - min(row['Volatility'] / 0.4, 1)
    score = (0.25 * corr_score + 0.20 * coint_score + 0.15 * z_score +
             0.10 * beta_score + 0.10 * liquidity_score + 0.10 * hl_score +
             0.05 * hurst_score + 0.05 * vol_score)
    return round(score * 100, 2)

def get_trade_quality(row):
    final_score = row.get('FinalScore', 50)
    mr_prob = row.get('MeanReversion_Prob', 50)
    combined = (0.6 * final_score + 0.4 * mr_prob)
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

def get_mean_reversion_probability(row):
    try:
        corr = abs(row.get('Correlation', 0.7))
        coint_p = row.get('Cointegration_PValue', 0.05)
        hurst = row.get('Hurst', 0.5)
        half_life = row.get('Half_Life', 60)
        adf_p = row.get('ADF_PValue', 0.05)
        z_score = abs(row.get('Z_Score', 0))
        corr_score = min(corr / 0.9, 1.0)
        coint_score = 1 - min(coint_p / 0.05, 1.0)
        if hurst < 0.45:
            hurst_score = 1.0
        elif hurst < 0.55:
            hurst_score = 0.7
        elif hurst < 0.60:
            hurst_score = 0.4
        else:
            hurst_score = 0.1
        if half_life <= 30:
            hl_score = 1.0
        elif half_life <= 60:
            hl_score = 0.7
        elif half_life <= 90:
            hl_score = 0.4
        else:
            hl_score = 0.1
        adf_score = 1 - min(adf_p / 0.05, 1.0)
        z_score_score = min(z_score / 3, 1.0)
        total_score = (0.25 * corr_score + 0.20 * coint_score + 0.15 * hurst_score +
                       0.15 * hl_score + 0.15 * adf_score + 0.10 * z_score_score)
        return min(round(total_score * 100, 2), 100.0)
    except:
        return 50.0

def get_mean_reversion_rating(row):
    half_life = row.get('Half_Life', 60)
    hurst = row.get('Hurst', 0.5)
    coint = row.get('Cointegration_PValue', 0.05)
    corr = abs(row.get('Correlation', 0.7))
    score = 0
    if half_life < 30:
        score += 4
    elif half_life < 60:
        score += 3
    elif half_life < 90:
        score += 2
    else:
        score += 1
    if hurst < 0.45:
        score += 4
    elif hurst < 0.55:
        score += 3
    elif hurst < 0.60:
        score += 2
    else:
        score += 1
    if coint <= 0.01:
        score += 4
    elif coint <= 0.03:
        score += 3
    elif coint <= 0.05:
        score += 2
    else:
        score += 1
    if corr >= 0.85:
        score += 4
    elif corr >= 0.75:
        score += 3
    elif corr >= 0.70:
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

# ==================== GET SIGNAL WITH ACTION1/ACTION2 ====================
def get_signal(zscore):
    if zscore > 1.2:
        return 'SELL', 'BUY'
    elif zscore < -1.2:
        return 'BUY', 'SELL'
    else:
        return 'NO TRADE', 'NO TRADE'

# ==================== PAIR ANALYSIS ====================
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
    rolling_corr = ret1.rolling(window=ROLLING_WINDOW).corr(ret2)
    if len(rolling_corr) > 0:
        rolling_corr_last = rolling_corr.iloc[-1]
        if pd.isna(rolling_corr_last) or abs(rolling_corr_last) < ROLLING_CORR_THRESHOLD:
            return None
    else:
        return None
    try:
        score, p_value, _ = coint(s1, s2)
    except:
        return None
    if p_value > COINTEGRATION_THRESHOLD:
        return None
    try:
        X = sm.add_constant(s1)
        model = sm.OLS(s2, X).fit()
        beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
    except:
        beta, alpha = np.polyfit(s1.values, s2.values, 1)
    if beta < BETA_MIN or beta > BETA_MAX:
        return None
    spread = s1 - beta * s2
    try:
        adf_result = adfuller(spread.dropna(), autolag='AIC')
        adf_stat = adf_result[0]
        adf_pvalue = adf_result[1]
        if adf_pvalue > ADF_THRESHOLD:
            return None
    except:
        adf_stat = -2.0
        adf_pvalue = 0.10
        if adf_pvalue > ADF_THRESHOLD:
            return None
    annualized_vol = ret1.std() * np.sqrt(252)
    if annualized_vol > VOLATILITY_THRESHOLD:
        return None
    try:
        vol1 = volume_data[ticker1].tail(20).mean()
        vol2 = volume_data[ticker2].tail(20).mean()
        if vol1 < LIQUIDITY_THRESHOLD or vol2 < LIQUIDITY_THRESHOLD:
            return None
    except:
        return None
    sector1 = get_sector(ticker1)
    sector2 = get_sector(ticker2)
    same_sector = sector1 == sector2 and sector1 != 'UNKNOWN'
    if not same_sector:
        return None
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
    if abs(zscore) < ZSCORE_THRESHOLD:
        return None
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
    half_life = calculate_half_life(spread)
    hurst = calculate_hurst_exponent(spread)
    entry_spread = last_spread
    target_spread = last_mean
    stop_spread = last_mean + 3 * last_std
    expected_move = abs(entry_spread - target_spread)
    expected_return_pct = (expected_move / abs(entry_spread)) * 100 if entry_spread != 0 else 0
    if last_std > 0:
        risk_reward = min(expected_move / (3 * last_std), 5.0)
    else:
        risk_reward = 0
    return {
        'Ticker1': ticker1, 'Ticker2': ticker2,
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
        'ADF_Statistic': round(adf_stat, 4),
        'ADF_PValue': round(adf_pvalue, 4),
        'Entry_Spread': round(entry_spread, 4),
        'Target_Spread': round(target_spread, 4),
        'Stop_Spread': round(stop_spread, 4),
        'Expected_Move': round(expected_move, 4),
        'Expected_Return_Pct': round(expected_return_pct, 2),
        'Risk_Reward': round(risk_reward, 2),
        'Sector1': sector1, 'Sector2': sector2,
        'Same_Sector': same_sector
    }

# ==================== MAIN ====================
def main():
    print("=" * 80)
    print("🚀 PROFESSIONAL PAIR TRADING SCANNER V16 - WITH ACTION COLUMNS")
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

    all_columns = [
        'Ticker1', 'Ticker2', 'Correlation', 'Rolling_Correlation',
        'Cointegration_PValue', 'Z_Score', 'ZScore_Percentile',
        'Beta', 'Volatility', 'Spread', 'Rolling_Mean', 'Rolling_Std',
        'Distance_Pct', 'Avg_Volume_1', 'Avg_Volume_2',
        'Half_Life', 'Hurst', 'ADF_Statistic', 'ADF_PValue',
        'Entry_Spread', 'Target_Spread', 'Stop_Spread',
        'Expected_Move', 'Expected_Return_Pct', 'Risk_Reward',
        'Sector1', 'Sector2', 'Same_Sector'
    ]

    df = pd.DataFrame(results)
    if not df.empty:
        df.to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
        print(f"    ✓ pair_signals.xlsx ({len(df):,} pairs)")
    else:
        pd.DataFrame(columns=all_columns).to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
        print(f"    ✓ pair_signals.xlsx (0 pairs - empty file created)")

    df_same = df[df['Same_Sector'] == True] if not df.empty else pd.DataFrame(columns=all_columns)
    df_same.to_excel(f"{output_dir}/pair_signals_same_sector.xlsx", index=False)
    print(f"    ✓ pair_signals_same_sector.xlsx ({len(df_same):,} pairs)")

    df_beta = df[(df['Beta'] >= BETA_MIN) & (df['Beta'] <= BETA_MAX)] if not df.empty else pd.DataFrame(columns=all_columns)
    df_beta.to_excel(f"{output_dir}/pair_signals_beta.xlsx", index=False)
    print(f"    ✓ pair_signals_beta.xlsx ({len(df_beta):,} pairs)")

    if not df.empty:
        df_final = df[(df['Same_Sector'] == True) & 
                      (df['Beta'] >= BETA_MIN) & (df['Beta'] <= BETA_MAX) & 
                      (abs(df['Z_Score']) > ZSCORE_THRESHOLD) &
                      (df['Volatility'] <= VOLATILITY_THRESHOLD) &
                      (df['Avg_Volume_1'] >= LIQUIDITY_THRESHOLD) &
                      (df['Avg_Volume_2'] >= LIQUIDITY_THRESHOLD) &
                      (df['ADF_PValue'] <= ADF_THRESHOLD) &
                      (abs(df['Rolling_Correlation']) >= ROLLING_CORR_THRESHOLD)]
    else:
        df_final = pd.DataFrame(columns=all_columns)

    if not df_final.empty:
        df_final['MeanReversion_Prob'] = df_final.apply(get_mean_reversion_probability, axis=1)
        df_final['MeanReversion_Rating'] = df_final.apply(get_mean_reversion_rating, axis=1)
        df_final['Position_Size'] = df_final.apply(get_position_size, axis=1)
        df_final['FinalScore'] = df_final.apply(calculate_final_score, axis=1)
        df_final['Trade_Quality'] = df_final.apply(get_trade_quality, axis=1)

        df_final[['Action1', 'Action2']] = df_final['Z_Score'].apply(
            lambda z: pd.Series(get_signal(z))
        )

        df_final = df_final.sort_values(by=['FinalScore', 'Z_Score', 'Cointegration_PValue'], ascending=[False, False, True])

        final_columns = [
            'Ticker1', 'Action1', 'Ticker2', 'Action2', 'Z_Score',
            'Trade_Quality', 'MeanReversion_Rating', 'MeanReversion_Prob',
            'FinalScore', 'ZScore_Percentile', 'Correlation',
            'Rolling_Correlation', 'Cointegration_PValue', 'ADF_Statistic',
            'ADF_PValue', 'Beta', 'Half_Life', 'Hurst',
            'Position_Size', 'Risk_Reward', 'Volatility',
            'Spread', 'Rolling_Mean', 'Rolling_Std', 'Distance_Pct',
            'Entry_Spread', 'Target_Spread', 'Stop_Spread',
            'Expected_Move', 'Expected_Return_Pct',
            'Avg_Volume_1', 'Avg_Volume_2',
            'Sector1', 'Sector2', 'Same_Sector'
        ]
        df_final = df_final[final_columns]

        df_final.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx ({len(df_final):,} pairs)")

        quality_rank = {'A+': 5, 'A': 4, 'B+': 3, 'B': 2, 'C': 1}
        df_final['Trade_Quality_Score'] = df_final['Trade_Quality'].map(quality_rank)
        df_top10 = df_final.nlargest(10, ['Trade_Quality_Score', 'FinalScore', 'MeanReversion_Prob'])
        df_top10 = df_top10.drop(columns=['Trade_Quality_Score'])
        df_top10.to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)
        print(f"    ✓ pair_signals_top10.xlsx ({len(df_top10)} best opportunities)")

    else:
        empty_final_columns = [
            'Ticker1', 'Action1', 'Ticker2', 'Action2', 'Z_Score',
            'Trade_Quality', 'MeanReversion_Rating', 'MeanReversion_Prob',
            'FinalScore', 'ZScore_Percentile', 'Correlation',
            'Rolling_Correlation', 'Cointegration_PValue', 'ADF_Statistic',
            'ADF_PValue', 'Beta', 'Half_Life', 'Hurst',
            'Position_Size', 'Risk_Reward', 'Volatility',
            'Spread', 'Rolling_Mean', 'Rolling_Std', 'Distance_Pct',
            'Entry_Spread', 'Target_Spread', 'Stop_Spread',
            'Expected_Move', 'Expected_Return_Pct',
            'Avg_Volume_1', 'Avg_Volume_2',
            'Sector1', 'Sector2', 'Same_Sector'
        ]
        empty_df = pd.DataFrame(columns=empty_final_columns)
        empty_df.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx (0 pairs - empty file created)")
        empty_df.to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)
        print(f"    ✓ pair_signals_top10.xlsx (0 pairs - empty file created)")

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
    print(f"    FINAL TRADING PAIRS: {len(df_final) if not df_final.empty else 0:,}")

    if not df_final.empty and len(df_final) > 0:
        print("\n📈 TOP 5 PAIRS BY FINAL SCORE:")
        top = df_final.nlargest(5, ['FinalScore', 'Z_Score'])[
            ['Ticker1', 'Action1', 'Ticker2', 'Action2', 
             'Trade_Quality', 'FinalScore', 'Z_Score']
        ]
        for _, row in top.iterrows():
            print(f"    {row['Ticker1']:15} {row['Action1']:4} {row['Ticker2']:15} {row['Action2']:4} | Quality={row['Trade_Quality']} | Score={row['FinalScore']:.1f}")
    else:
        print("\n💡 No final pairs found. Try lowering thresholds.")

    print("\n📁 Output Files Saved:")
    print("    - output/pair_signals.xlsx")
    print("    - output/pair_signals_same_sector.xlsx")
    print("    - output/pair_signals_beta.xlsx")
    print("    - output/pair_signals_final.xlsx (with Action1/Action2 columns)")
    print("    - output/pair_signals_top10.xlsx")
    print("    - pair_signals.zip")
    print("=" * 80)

if __name__ == "__main__":
    main()