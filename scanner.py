"""
Professional Pair Trading Scanner V17.2 - SCREENSHOT RULES with TELEGRAM ALERT
===============================================================================
- Screenshot Scoring Rules
- Telegram Alerts for Entry Pairs (with CLEAR BUY/SELL ticker names)
- IMPROVED: Sector filter added (BEFORE correlation)
- DEBUG_MODE: Filter-wise pair count
- Z-Score Entry fixed at ±2.0 (as per user request)
- Correlation relaxed to 0.55, Cointegration to 0.15
- NEW: Auto-schedule (9:20, 11:20, 13:20, 15:20) on weekdays only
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
import time
import pytz
warnings.filterwarnings('ignore')

# ==================== IMPORT SECTOR MAP ====================
try:
    from sector_map import get_sector
except ImportError:
    # Fallback if sector_map.py is missing
    def get_sector(ticker):
        return None
    print("⚠️ sector_map.py not found. Sector filter will be disabled.")

# ==================== CONFIGURATION ====================
DEBUG_MODE = True  # <--- TRUE કરો એટલે દરેક ફિલ્ટર પછી Pairsની ગણતરી print થશે

# ==================== TELEGRAM ====================
try:
    from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_ENABLED
except ImportError:
    TELEGRAM_BOT_TOKEN = ""
    TELEGRAM_CHAT_ID = "953275457"
    TELEGRAM_ENABLED = True

# ==================== UPDATED TELEGRAM ALERT (CLEAR BUY/SELL) ====================
def send_telegram_alert(pairs_df):
    """
    Sends a Telegram message with clear BUY/SELL instructions.
    Example: "🟩 BUY ONGC  &  🟥 SELL OIL"
    """
    if not TELEGRAM_ENABLED or not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    if pairs_df.empty:
        return

    message = "🚨 *PAIRS TRADING ALERT* 🚨\n" + "=" * 30 + "\n\n"
    count = 0
    for _, row in pairs_df.iterrows():
        if count >= 10:
            break
        t1 = row['Ticker1']
        t2 = row['Ticker2']
        action1 = row['Action1']  # 'BUY' or 'SELL'
        action2 = row['Action2']

        # Build clear action line
        if action1 == 'BUY' and action2 == 'SELL':
            action_line = f"🟩 BUY *{t1}*  &  🟥 SELL *{t2}*"
        elif action1 == 'SELL' and action2 == 'BUY':
            action_line = f"🟥 SELL *{t1}*  &  🟩 BUY *{t2}*"
        else:
            action_line = f"{action1} {t1} / {action2} {t2}"

        message += f"📊 *{t1}* ↔ *{t2}*\n"
        message += f"   Net Score: {row['Net_Score']}\n"
        message += f"   Z-Score: {row['Z_Score']:.2f}\n"
        message += f"   Action: {action_line}\n"
        message += f"   Quality: {row['Trade_Quality']}\n"
        message += "-" * 20 + "\n"
        count += 1

    if count == 0:
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': message, 'parse_mode': 'Markdown'}
    try:
        response = requests.post(url, data=payload, timeout=10)
        if response.status_code == 200:
            print("✅ Telegram alert sent!")
    except Exception as e:
        print(f"⚠️ Telegram error: {e}")

# ==================== SCREENSHOT SCORING RULES ====================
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

# ==================== HARD FILTERS (UPDATED) ====================
CORRELATION_THRESHOLD = 0.55          # 🔥 0.70 થી ઘટાડીને 0.55 (વધુ પેર્સ આગળ વધે)
COINTEGRATION_THRESHOLD = 0.15        # 🔥 0.10 થી થોડો ઢીલો
ZSCORE_ENTRY = 2.0                    # 🔥 USER REQUEST: ±2.0 જ રાખ્યું
ZSCORE_THRESHOLD = 2.0                # 🔥 USER REQUEST: ±2.0 જ રાખ્યું
MIN_NET_SCORE = 3
ROLLING_WINDOW = 30
ADF_THRESHOLD = 0.10
BETA_MIN = 0.50
BETA_MAX = 1.50
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000
USE_MOCK_API = True
CORRELATION_DAYS = 120

# ==================== SMARTAPI MOCK ====================
if USE_MOCK_API:
    class SmartConnect:
        def __init__(self, api_key=None): pass
        def generateSession(self, clientCode, password, totp): return {'data': {'jwtToken': 'mock'}}
        def getfeedToken(self): return 'mock'
        def getProfile(self, refresh): return {'data': {'name': 'Mock User'}}
        def ltpData(self, exchange, symbol, token): return {'data': {'ltp': 100.0}}
        def placeOrder(self, params): return f"MOCK_ORDER_{int(datetime.now().timestamp())}"
        def searchScrip(self, exchange, symbol): return {'data': [{'symbol': symbol, 'token': 'mock'}]}
else:
    try:
        from smartapi import SmartConnect
    except ImportError:
        class SmartConnect:
            def __init__(self, api_key=None): pass
            def generateSession(self, clientCode, password, totp): return {'data': {'jwtToken': 'mock'}}
            def getfeedToken(self): return 'mock'
            def getProfile(self, refresh): return {'data': {'name': 'Mock User'}}
            def ltpData(self, exchange, symbol, token): return {'data': {'ltp': 100.0}}
            def placeOrder(self, params): return f"MOCK_ORDER_{int(datetime.now().timestamp())}"
            def searchScrip(self, exchange, symbol): return {'data': [{'symbol': symbol, 'token': 'mock'}]}

# ==================== F&O STOCKS ====================
def get_fno_stocks_from_nse():
    headers = {"User-Agent": "Mozilla/5.0"}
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
                        return stocks_with_ns
            except:
                continue
    return []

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

FNO_STOCKS = get_fno_stocks_from_nse()
if not FNO_STOCKS or len(FNO_STOCKS) < 50:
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

def get_cadf_confidence(adf_stat, critical_values):
    if adf_stat < critical_values['1%']:
        return 99
    elif adf_stat < critical_values['5%']:
        return 95
    elif adf_stat < critical_values['10%']:
        return 90
    else:
        return 0

def get_mean_reversion_probability_screenshot(row):
    try:
        corr = abs(row.get('Correlation', 0.7))
        coint_p = row.get('Cointegration_PValue', 0.05)
        hurst = row.get('Hurst', 0.5)
        half_life = row.get('Half_Life', 60)
        adf_p = row.get('ADF_PValue', 0.05)
        z_score = abs(row.get('Z_Score', 0))

        hurst_score = get_hurst_score(hurst)
        cadf_score = get_cadf_score(row.get('CADF_Confidence', 0))
        corr_score = get_correlation_score(corr)
        net_score = hurst_score + cadf_score + corr_score

        z_score_score = min(z_score / ZSCORE_ENTRY, 1.0)
        coint_score = 1 - min(coint_p / 0.05, 1.0)

        if half_life <= 30:
            hl_score = 1.0
        elif half_life <= 60:
            hl_score = 0.7
        elif half_life <= 90:
            hl_score = 0.4
        else:
            hl_score = 0.1

        total_score = (0.30 * net_score / 6 + 0.25 * coint_score + 
                       0.20 * hl_score + 0.15 * z_score_score + 0.10 * (1 - min(adf_p / 0.05, 1.0)))

        return min(round(total_score * 100, 2), 100.0)
    except:
        return 50.0

def get_mean_reversion_rating_screenshot(row):
    half_life = row.get('Half_Life', 60)
    hurst = row.get('Hurst', 0.5)
    corr = abs(row.get('Correlation', 0.7))
    net_score = row.get('Net_Score', 0)

    score = 0
    if hurst < 0.5:
        score += 4
    else:
        score += 1
    cadf_conf = row.get('CADF_Confidence', 0)
    if cadf_conf >= 99:
        score += 4
    elif cadf_conf >= 95:
        score += 3
    elif cadf_conf >= 90:
        score += 2
    else:
        score += 1
    if corr >= 0.80:
        score += 4
    elif corr >= 0.70:
        score += 3
    else:
        score += 1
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
    net_score = row.get('Net_Score', 0)
    mr_prob = row.get('MeanReversion_Prob', 50)
    z_score = abs(row.get('Z_Score', 0))

    if net_score >= 5:
        net_quality = 100
    elif net_score >= 4:
        net_quality = 80
    elif net_score >= 3:
        net_quality = 60
    else:
        net_quality = 30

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

def get_signal(zscore):
    if zscore > ZSCORE_ENTRY:
        return 'SELL', 'BUY'
    elif zscore < -ZSCORE_ENTRY:
        return 'BUY', 'SELL'
    else:
        return 'NO TRADE', 'NO TRADE'

# ==================== PAIR ANALYSIS (DEBUG VERSION WITH SECTOR) ====================
def analyze_pair_debug(ticker1, ticker2, close_prices, volume_data):
    """
    Returns: (result_dict, filter_stage) 
    filter_stage: 'Pass', 'Sector', 'Length', 'Correlation', 'RollCorr', 'Cointegration', 'Beta', 'ADF', 'Volatility', 'Liquidity'
    """
    # ----- FILTER 0: SECTOR (BEFORE CORRELATION) -----
    # ticker1, ticker2 are without '.NS', so add it for sector lookup
    sector1 = get_sector(ticker1 + ".NS")
    sector2 = get_sector(ticker2 + ".NS")
    if sector1 is None or sector2 is None or sector1 != sector2:
        return None, "Sector"

    s1 = close_prices[ticker1]
    s2 = close_prices[ticker2]

    # ----- FILTER 1: Length -----
    if len(s1) < 100 or len(s2) < 100:
        return None, 'Length'

    ret1 = s1.pct_change().dropna()
    ret2 = s2.pct_change().dropna()
    if len(ret1) < 100 or len(ret2) < 100:
        return None, 'Length'

    # ----- FILTER 2: Correlation (120 days) -----
    ret1_last = ret1.tail(CORRELATION_DAYS)
    ret2_last = ret2.tail(CORRELATION_DAYS)
    if len(ret1_last) < 30 or len(ret2_last) < 30:
        return None, 'Length'

    corr = ret1_last.corr(ret2_last)
    if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
        return None, 'Correlation'

    # ----- FILTER 3: Rolling Correlation -----
    rolling_corr = ret1_last.rolling(window=ROLLING_WINDOW).corr(ret2_last)
    if len(rolling_corr) == 0:
        return None, 'RollCorr'
    rolling_corr_last = rolling_corr.iloc[-1]
    if pd.isna(rolling_corr_last) or abs(rolling_corr_last) < 0.5:
        return None, 'RollCorr'

    # ----- FILTER 4: Cointegration -----
    try:
        score, p_value, _ = coint(s1, s2)
    except:
        return None, 'Cointegration'
    if p_value > COINTEGRATION_THRESHOLD:
        return None, 'Cointegration'

    # ----- FILTER 5: Beta -----
    try:
        X = sm.add_constant(s1)
        model = sm.OLS(s2, X).fit()
        beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
    except:
        beta, alpha = np.polyfit(s1.values, s2.values, 1)
    if beta < BETA_MIN or beta > BETA_MAX:
        return None, 'Beta'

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
        return None, 'ADF'

    # ----- FILTER 7: Volatility -----
    annualized_vol = ret1.std() * np.sqrt(252)
    if annualized_vol > VOLATILITY_THRESHOLD:
        return None, 'Volatility'

    # ----- FILTER 8: Liquidity -----
    try:
        vol1 = volume_data[ticker1].tail(20).mean()
        vol2 = volume_data[ticker2].tail(20).mean()
        if vol1 < LIQUIDITY_THRESHOLD or vol2 < LIQUIDITY_THRESHOLD:
            return None, 'Liquidity'
    except:
        return None, 'Liquidity'

    # ----- IF PASSED ALL FILTERS, COMPUTE FINAL STATS -----
    if len(spread) < ROLLING_WINDOW:
        return None, 'Length'

    rolling_mean = spread.rolling(window=ROLLING_WINDOW).mean()
    rolling_std = spread.rolling(window=ROLLING_WINDOW).std()
    last_spread = spread.iloc[-1]
    last_mean = rolling_mean.iloc[-1]
    last_std = rolling_std.iloc[-1]

    if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
        return None, 'Length'

    zscore = (last_spread - last_mean) / last_std
    abs_z = abs(zscore)

    hurst = calculate_hurst_exponent(spread)
    half_life = calculate_half_life(spread)

    net_score = calculate_net_score(hurst, cadf_confidence, abs(corr), abs_z)

    if net_score >= MIN_NET_SCORE and abs_z > ZSCORE_ENTRY:
        entry_status = "✅ ENTRY"
        action1, action2 = get_signal(zscore)
    else:
        entry_status = "⏳ WAIT"
        action1, action2 = 'NO TRADE', 'NO TRADE'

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

    result = {
        'Ticker1': ticker1, 'Ticker2': ticker2,
        'Correlation': round(corr, 4),
        'Rolling_Correlation': round(rolling_corr_last, 4),
        'Cointegration_PValue': round(p_value, 4),
        'Z_Score': round(zscore, 4),
        'Abs_Z': round(abs_z, 4),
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
        'Hurst_Score': get_hurst_score(hurst),
        'CADF_Score': get_cadf_score(cadf_confidence),
        'Correlation_Score': get_correlation_score(abs(corr)),
        'Net_Score': net_score,
        'Entry_Status': entry_status,
        'Action1': action1,
        'Action2': action2,
        'Entry_Spread': round(entry_spread, 4),
        'Target_Spread': round(target_spread, 4),
        'Stop_Spread': round(stop_spread, 4),
        'Expected_Move': round(expected_move, 4),
        'Expected_Return_Pct': round(expected_return_pct, 2),
        'Risk_Reward': round(risk_reward, 2),
        'Same_Sector': True,
        'Min_Net_Score_Required': MIN_NET_SCORE,
        'ZScore_Entry_Threshold': ZSCORE_ENTRY,
        'ZScore_Window': ROLLING_WINDOW
    }
    return result, 'Pass'

# ==================== MAIN ====================
def main():
    print("=" * 80)
    print("🚀 PROFESSIONAL PAIR TRADING SCANNER V17.2 - WITH SECTOR FILTER")
    print("=" * 80)
    print("📋 SCREENSHOT RULES APPLIED:")
    print(f"   • Sector filter (SAME sector required)")
    print(f"   • Hurst DFA: <0.6=1, 0.6-0.7=0.5, >=0.7=0")
    print(f"   • CADF (99%=3, 95%=2, 90%=1, <90%=0)")
    print(f"   • Correlation (>=80%=2, >=70%=1, <70%=0)")
    print(f"   • Z-Extra: |Z|≥2.5→+2, |Z|≥2.0→+1")
    print(f"   • Net Score >= {MIN_NET_SCORE} for entry")
    print(f"   • Z-Score > +{ZSCORE_ENTRY} or < -{ZSCORE_ENTRY} for entry (FIXED ±2.0)")
    print(f"   • Correlation using last {CORRELATION_DAYS} days")
    print("=" * 80)
    print(f"🔍 DEBUG MODE: {'✅ ENABLED' if DEBUG_MODE else '❌ DISABLED'}")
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
    tickers = list(close_prices.columns)

    if len(tickers) < 2:
        print("❌ Need at least 2 stocks")
        return

    pairs = [(tickers[i], tickers[j]) for i in range(len(tickers)) for j in range(i+1, len(tickers))]
    total_pairs = len(pairs)

    if DEBUG_MODE:
        print("\n" + "="*60)
        print("🔍 DEBUG: Running sequential scan to find filter bottlenecks...")
        print("="*60)

        # Initialize counters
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
            'Liquidity': 0,
            'Passed': 0
        }
        results = []

        for i, (t1, t2) in enumerate(pairs):
            if (i+1) % 1000 == 0:
                print(f"    Processing pair {i+1}/{total_pairs}...")
            result, stage = analyze_pair_debug(t1, t2, close_prices, volume_data)
            if stage != 'Pass':
                counts[stage] += 1
            else:
                counts['Passed'] += 1
                results.append(result)

        # Print DEBUG report
        print("\n" + "="*60)
        print("📊 FILTER-WISE PAIR COUNT REPORT:")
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
        print(f"❌ Failed at Liquidity (≥50k)      : {counts['Liquidity']:,}")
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
            'Liquidity': counts['Liquidity']
        }
        max_filter = max(filter_counts, key=filter_counts.get)
        print(f"\n💡 🚨 MOST AGGRESSIVE FILTER: '{max_filter}' (killed {filter_counts[max_filter]:,} pairs)")
        print("   👉 આ ફિલ્ટરને હળવું કરવાથી સૌથી વધુ નવા પેર્સ મળશે.")
        print("="*60 + "\n")

    else:
        # Normal parallel mode (if debug is off)
        print(f"\n🔍 Testing {total_pairs:,} pairs in parallel...")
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

    # ---------- EXPORT RESULTS ----------
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    df = pd.DataFrame(results)

    if not df.empty:
        df['MeanReversion_Prob'] = df.apply(get_mean_reversion_probability_screenshot, axis=1)
        df['MeanReversion_Rating'] = df.apply(get_mean_reversion_rating_screenshot, axis=1)
        df['Position_Size'] = df.apply(get_position_size, axis=1)
        df['Trade_Quality'] = df.apply(get_trade_quality_screenshot, axis=1)

        # Sort by Net_Score then Abs_Z
        df = df.sort_values(by=['Net_Score', 'Abs_Z'], ascending=[False, False])

        final_columns = [
            'Ticker1', 'Action1', 'Ticker2', 'Action2',
            'Net_Score', 'Z_Score', 'Abs_Z', 'Entry_Status',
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

        df_entry = df[df['Entry_Status'] == '✅ ENTRY']
        df_wait = df[df['Entry_Status'] == '⏳ WAIT']

        df[final_columns].to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx ({len(df):,} pairs)")

        if not df_entry.empty:
            df_entry[final_columns].to_excel(f"{output_dir}/pair_signals_entry.xlsx", index=False)
            print(f"    ✓ pair_signals_entry.xlsx ({len(df_entry):,} ENTRY pairs)")
            send_telegram_alert(df_entry)
            print("    📱 Telegram alert sent!")

        if not df_wait.empty:
            df_wait[final_columns].to_excel(f"{output_dir}/pair_signals_wait.xlsx", index=False)
            print(f"    ✓ pair_signals_wait.xlsx ({len(df_wait):,} WAIT pairs)")

        df_top10 = df_entry.nlargest(10, ['Net_Score', 'Abs_Z']) if not df_entry.empty else df.nlargest(10, ['Net_Score', 'Abs_Z'])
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
        print(f"    ENTRY PAIRS: {entry_count:,}")

        if entry_count > 0:
            print("\n📈 TOP ENTRY PAIRS:")
            top = df[df['Entry_Status'] == '✅ ENTRY'].nlargest(5, ['Net_Score', 'Abs_Z'])[
                ['Ticker1', 'Action1', 'Ticker2', 'Action2', 
                 'Net_Score', 'Z_Score', 'Abs_Z', 'Trade_Quality']
            ]
            for _, row in top.iterrows():
                print(f"    {row['Ticker1']:15} {row['Action1']:4} {row['Ticker2']:15} {row['Action2']:4} | Net={row['Net_Score']} | Z={row['Z_Score']:.2f} | AbsZ={row['Abs_Z']:.2f} | Quality={row['Trade_Quality']}")
    else:
        print("\n💡 No final pairs found. Try lowering thresholds.")

    print("\n📁 Output Files Saved:")
    print("    - output/pair_signals_final.xlsx")
    print("    - output/pair_signals_entry.xlsx")
    print("    - output/pair_signals_wait.xlsx")
    print("    - output/pair_signals_top10.xlsx")
    print("    - pair_signals.zip")
    print("=" * 80)

# ==================== NEW AUTO-SCHEDULER ====================
def run_scheduled_scans():
    """
    Runs the main scan at fixed times: 9:20, 11:20, 13:20, 15:20 (IST)
    Only on weekdays and when market is open.
    """
    IST = pytz.timezone('Asia/Kolkata')
    scan_times = [(9, 20), (11, 20), (13, 20), (15, 20)]

    while True:
        now = datetime.now(IST)
        weekday = now.weekday()  # Monday=0, Friday=4

        # 1. If weekend, sleep until Monday 9:15
        if weekday >= 5:  # Saturday or Sunday
            days_until_monday = (7 - weekday) % 7
            next_monday = (now + timedelta(days=days_until_monday)).replace(
                hour=9, minute=15, second=0, microsecond=0)
            sleep_secs = (next_monday - now).total_seconds()
            print(f"📅 Weekend. Sleeping until {next_monday.strftime('%Y-%m-%d %H:%M')}")
            time.sleep(sleep_secs)
            continue

        # 2. Market open window: 9:15 to 15:30
        market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
        market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)

        if now < market_open:
            sleep_secs = (market_open - now).total_seconds()
            print(f"⏳ Market not open yet. Sleeping until {market_open.strftime('%H:%M')}")
            time.sleep(sleep_secs)
            continue

        if now > market_close:
            tomorrow = (now + timedelta(days=1)).replace(hour=9, minute=15, second=0, microsecond=0)
            sleep_secs = (tomorrow - now).total_seconds()
            print(f"⏳ Market closed. Sleeping until {tomorrow.strftime('%Y-%m-%d %H:%M')}")
            time.sleep(sleep_secs)
            continue

        # 3. Find the next scan time today
        next_scan = None
        for h, m in scan_times:
            scan_time = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if scan_time > now:
                next_scan = scan_time
                break

        if next_scan is None:
            tomorrow = (now + timedelta(days=1)).replace(hour=9, minute=15, second=0, microsecond=0)
            sleep_secs = (tomorrow - now).total_seconds()
            print(f"⏳ All scans for today done. Sleeping until {tomorrow.strftime('%Y-%m-%d %H:%M')}")
            time.sleep(sleep_secs)
            continue

        # 4. Sleep until next scan time
        sleep_secs = (next_scan - now).total_seconds()
        if sleep_secs > 0:
            print(f"⏰ Next scan at {next_scan.strftime('%H:%M')} (in {sleep_secs/60:.1f} min)")
            time.sleep(sleep_secs)

        # 5. Run the main scan
        print(f"\n🔍 Running scan at {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S')} IST")
        main()   # <--- your existing main() function

# ==================== ENTRY POINT ====================
if __name__ == "__main__":
    # This will run the auto-scheduler (9:20, 11:20, 13:20, 15:20)
    run_scheduled_scans()
    
    # If you want to run a one-time manual scan instead, comment the line above
    # and uncomment the line below:
    # main()