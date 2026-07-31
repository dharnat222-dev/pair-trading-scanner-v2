"""
pair_engine.py - Fixed Production Engine with WAIT BUY/SELL
===============================================================================
Fixes applied:
1. Cache keys now include date index (NO LOOK-AHEAD)
2. Z-Score percentile uses only data available at current date
3. Beta recalculated when new data appears
4. Proper LRU cache eviction
5. WAIT pairs show BUY/SELL direction (not NO TRADE)
"""

import logging
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint, adfuller
import statsmodels.api as sm
from functools import lru_cache
from typing import Optional, Tuple, Dict, Any, Union
from dataclasses import dataclass, field
from enum import Enum
import hashlib
from collections import OrderedDict
import warnings
warnings.filterwarnings('ignore')

# ==================== LOGGING SETUP ====================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# ==================== CONFIGURATION CONSTANTS ====================
CORRELATION_THRESHOLD = 0.55
COINTEGRATION_THRESHOLD = 0.15
ZSCORE_ENTRY = 2.0
ZSCORE_THRESHOLD = 2.0
MIN_NET_SCORE = 3
ROLLING_WINDOW = 30
ADF_THRESHOLD = 0.10
BETA_MIN = 0.50
BETA_MAX = 1.50
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000
CORRELATION_DAYS = 120
MIN_DATA_POINTS = 100
CACHE_MAX_SIZE = 10000

# ==================== SECTOR MAP ====================
try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return None
    logger.warning("sector_map.py not found. Sector filter disabled.")

# ==================== SCORING FUNCTIONS (UNCHANGED) ====================
def get_hurst_score(hurst: float) -> Union[int, float]:
    if hurst < 0.60:
        return 1
    elif hurst < 0.70:
        return 0.5
    return 0

def get_cadf_score(confidence: int) -> int:
    if confidence >= 99:
        return 3
    elif confidence >= 95:
        return 2
    elif confidence >= 90:
        return 1
    return 0

def get_correlation_score(corr: float) -> int:
    if corr >= 0.80:
        return 2
    elif corr >= 0.70:
        return 1
    return 0

def calculate_net_score(hurst: float, cadf_confidence: int, corr: float, abs_z: float) -> int:
    z_extra = 0
    if abs_z >= 2.5:
        z_extra = 2
    elif abs_z >= 2.0:
        z_extra = 1
    return (get_hurst_score(hurst) +
            get_cadf_score(cadf_confidence) +
            get_correlation_score(corr) +
            z_extra)

def get_cadf_confidence(adf_stat: float, critical_values: dict) -> int:
    if adf_stat < critical_values['1%']:
        return 99
    elif adf_stat < critical_values['5%']:
        return 95
    elif adf_stat < critical_values['10%']:
        return 90
    return 0

# ==================== FIXED: get_signal() - ALWAYS RETURNS BUY/SELL FOR WAIT ====================
def get_signal(zscore: float) -> Tuple[str, str]:
    """
    Always return direction based on Z-Score sign.
    For WAIT pairs, this shows BUY/SELL direction even when |Z| < 2.0.
    """
    if zscore > 0:
        return 'SELL', 'BUY'
    elif zscore < 0:
        return 'BUY', 'SELL'
    return 'NO TRADE', 'NO TRADE'

# ==================== STATISTICAL FUNCTIONS (UNCHANGED) ====================
@lru_cache(maxsize=CACHE_MAX_SIZE)
def _calculate_hurst_cached(series_tuple: tuple, min_window: int = 10, max_window: Optional[int] = None) -> float:
    """Cached Hurst exponent calculation"""
    series = pd.Series(series_tuple)
    try:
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
                seg = series.iloc[i*w:(i+1)*w]
                if len(seg) < 2:
                    continue
                x = np.arange(len(seg))
                coeffs = np.polyfit(x, seg.values, 1)
                trend = np.polyval(coeffs, x)
                rms += np.std(seg - trend)
            rms /= n_seg
            flucts.append(rms)

        if len(flucts) < 3:
            return 0.5
        log_w = np.log(windows[:len(flucts)])
        log_f = np.log(flucts)
        coeffs = np.polyfit(log_w, log_f, 1)
        return max(0.0, min(1.0, coeffs[0]))
    except:
        return 0.5

def calculate_hurst_exponent(price_series: pd.Series) -> float:
    return _calculate_hurst_cached(tuple(price_series.values))

def calculate_half_life(spread: pd.Series) -> float:
    try:
        spread_lag = spread.shift(1).dropna()
        spread_diff = spread.diff().dropna()
        min_len = min(len(spread_lag), len(spread_diff))
        if min_len < 10:
            return float('inf')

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

# ==================== F&O STOCKS FETCH ====================
def get_fno_stocks_from_nse():
    """Fetch F&O stocks from NSE website"""
    import requests
    import zipfile
    import io
    from datetime import datetime, timedelta
    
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

def get_ticker_universe():
    """Returns the same ticker universe used by scanner.py"""
    fno_stocks = get_fno_stocks_from_nse()
    if not fno_stocks or len(fno_stocks) < 50:
        fno_stocks = STATIC_FNO_STOCKS
    return [s for s in fno_stocks if s not in BAD_TICKERS]

# ==================== FIXED: LRU CACHE WITH DATE-AWARE KEYS ====================
class LRUCache:
    """Fixed LRU cache with automatic eviction and date-aware keys"""

    def __init__(self, max_size: int = CACHE_MAX_SIZE):
        self.max_size = max_size
        self._cache: OrderedDict = OrderedDict()
        self._version_hash = self._compute_version_hash()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def _compute_version_hash() -> str:
        """Compute hash of configuration to invalidate cache on config changes"""
        config_str = f"{CORRELATION_THRESHOLD}_{COINTEGRATION_THRESHOLD}_{ZSCORE_ENTRY}_{MIN_NET_SCORE}"
        return hashlib.md5(config_str.encode()).hexdigest()[:8]

    def _get_key(self, ticker1: str, ticker2: str, date_idx: int) -> str:
        """FIXED: Cache key now includes date index to prevent look-ahead bias"""
        return f"{self._version_hash}_{ticker1}_{ticker2}_{date_idx}"

    def get(self, ticker1: str, ticker2: str, date_idx: int) -> Optional[Any]:
        """Get cached value for a specific date"""
        key = self._get_key(ticker1, ticker2, date_idx)
        if key in self._cache:
            self.hits += 1
            self._cache.move_to_end(key)
            return self._cache[key]
        self.misses += 1
        return None

    def set(self, ticker1: str, ticker2: str, date_idx: int, value: Any) -> None:
        """Set cached value for a specific date"""
        key = self._get_key(ticker1, ticker2, date_idx)
        self._cache[key] = value
        self._cache.move_to_end(key)

        # LRU eviction
        if len(self._cache) > self.max_size:
            self._cache.popitem(last=False)

    def clear(self) -> None:
        """Clear all caches"""
        self._cache.clear()
        self.hits = 0
        self.misses = 0

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {
            'hits': self.hits,
            'misses': self.misses,
            'hit_rate': (self.hits / total * 100) if total > 0 else 0,
            'size': len(self._cache)
        }

# ==================== FIXED: PAIR ANALYSIS ENGINE ====================
class PairAnalyzer:
    """
    Fixed pair analysis engine with NO LOOK-AHEAD bias.
    """

    def __init__(self):
        self._coint_cache = LRUCache()
        self._adf_cache = LRUCache()
        self._beta_cache = LRUCache()
        self._hurst_cache = LRUCache()
        self._sector_cache = {}
        self._stats = {
            'filter_counts': {
                'Sector': 0, 'Length': 0, 'Correlation': 0, 'RollCorr': 0,
                'Cointegration': 0, 'Beta': 0, 'ADF': 0, 'Volatility': 0,
                'Liquidity': 0, 'NetScore': 0, 'Passed': 0
            }
        }
        # Pre-compute sectors
        self._build_sector_cache()

    def _build_sector_cache(self) -> None:
        """Pre-compute sector for all tickers once"""
        # This will be populated from the ticker universe
        pass

    def _get_sector(self, ticker: str) -> Optional[str]:
        """Get sector with caching"""
        if ticker not in self._sector_cache:
            self._sector_cache[ticker] = get_sector(ticker)
        return self._sector_cache[ticker]

    def _get_coint(self, s1: pd.Series, s2: pd.Series, ticker1: str, ticker2: str, date_idx: int) -> float:
        """FIXED: Cointegration with date-aware cache"""
        cached = self._coint_cache.get(ticker1, ticker2, date_idx)
        if cached is not None:
            return cached
        try:
            _, p_value, _ = coint(s1, s2)
            result = p_value
        except:
            result = 1.0
        self._coint_cache.set(ticker1, ticker2, date_idx, result)
        return result

    def _get_adf(self, spread: pd.Series, ticker1: str, ticker2: str, date_idx: int) -> tuple:
        """FIXED: ADF with date-aware cache"""
        cached = self._adf_cache.get(ticker1, ticker2, date_idx)
        if cached is not None:
            return cached
        try:
            adf_result = adfuller(spread.dropna(), autolag='AIC')
            result = (adf_result[0], adf_result[1], adf_result[4])
        except:
            result = (0, 0.10, {'1%': -3.43, '5%': -2.86, '10%': -2.57})
        self._adf_cache.set(ticker1, ticker2, date_idx, result)
        return result

    def _get_beta(self, s1: pd.Series, s2: pd.Series, ticker1: str, ticker2: str, date_idx: int) -> float:
        """FIXED: Beta with date-aware cache"""
        cached = self._beta_cache.get(ticker1, ticker2, date_idx)
        if cached is not None:
            return cached
        try:
            X = sm.add_constant(s1)
            model = sm.OLS(s2, X).fit()
            beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
        except:
            beta, _ = np.polyfit(s1.values, s2.values, 1)
        self._beta_cache.set(ticker1, ticker2, date_idx, beta)
        return beta

    def _get_hurst(self, spread: pd.Series, ticker1: str, ticker2: str, date_idx: int) -> float:
        """FIXED: Hurst with date-aware cache"""
        cached = self._hurst_cache.get(ticker1, ticker2, date_idx)
        if cached is not None:
            return cached
        hurst = calculate_hurst_exponent(spread)
        self._hurst_cache.set(ticker1, ticker2, date_idx, hurst)
        return hurst

    def analyze_pair(self, ticker1: str, ticker2: str, close_prices: pd.DataFrame, 
                     volume_data: pd.DataFrame, date_idx: Optional[int] = None) -> Tuple[Optional[dict], Optional[str]]:
        """
        Analyze a pair using identical scanner.py logic.
        FIXED: NO LOOK-AHEAD bias. Uses only data up to date_idx.
        Returns (result_dict, filter_stage) or (None, stage)
        """
        # Sector filter (pre-computed)
        sector1 = self._get_sector(ticker1 + ".NS")
        sector2 = self._get_sector(ticker2 + ".NS")
        if sector1 is None or sector2 is None or sector1 != sector2:
            self._stats['filter_counts']['Sector'] += 1
            return None, "Sector"

        # Get data up to current date (NO LOOK-AHEAD)
        if date_idx is not None:
            s1 = close_prices[ticker1].iloc[:date_idx+1]
            s2 = close_prices[ticker2].iloc[:date_idx+1]
            vol1 = volume_data[ticker1].iloc[:date_idx+1]
            vol2 = volume_data[ticker2].iloc[:date_idx+1]
        else:
            s1 = close_prices[ticker1]
            s2 = close_prices[ticker2]
            vol1 = volume_data[ticker1]
            vol2 = volume_data[ticker2]

        # Length check
        if len(s1) < MIN_DATA_POINTS or len(s2) < MIN_DATA_POINTS:
            self._stats['filter_counts']['Length'] += 1
            return None, 'Length'

        ret1 = s1.pct_change().dropna()
        ret2 = s2.pct_change().dropna()
        if len(ret1) < MIN_DATA_POINTS or len(ret2) < MIN_DATA_POINTS:
            self._stats['filter_counts']['Length'] += 1
            return None, 'Length'

        # Correlation
        ret1_last = ret1.tail(CORRELATION_DAYS)
        ret2_last = ret2.tail(CORRELATION_DAYS)
        if len(ret1_last) < 30 or len(ret2_last) < 30:
            self._stats['filter_counts']['Length'] += 1
            return None, 'Length'

        corr = ret1_last.corr(ret2_last)
        if pd.isna(corr) or abs(corr) < CORRELATION_THRESHOLD:
            self._stats['filter_counts']['Correlation'] += 1
            return None, 'Correlation'

        # Rolling Correlation
        rolling_corr = ret1_last.rolling(window=ROLLING_WINDOW).corr(ret2_last)
        if len(rolling_corr) == 0:
            self._stats['filter_counts']['RollCorr'] += 1
            return None, 'RollCorr'
        rolling_corr_last = rolling_corr.iloc[-1]
        if pd.isna(rolling_corr_last) or abs(rolling_corr_last) < 0.5:
            self._stats['filter_counts']['RollCorr'] += 1
            return None, 'RollCorr'

        # Cointegration (date-aware)
        coint_p = self._get_coint(s1, s2, ticker1, ticker2, date_idx or 0)
        if coint_p > COINTEGRATION_THRESHOLD:
            self._stats['filter_counts']['Cointegration'] += 1
            return None, 'Cointegration'

        # Beta (date-aware)
        beta = self._get_beta(s1, s2, ticker1, ticker2, date_idx or 0)
        if beta < BETA_MIN or beta > BETA_MAX:
            self._stats['filter_counts']['Beta'] += 1
            return None, 'Beta'

        # ADF / CADF (date-aware)
        spread = s1 - beta * s2
        adf_stat, adf_pvalue, critical_values = self._get_adf(spread, ticker1, ticker2, date_idx or 0)
        if adf_pvalue > ADF_THRESHOLD:
            self._stats['filter_counts']['ADF'] += 1
            return None, 'ADF'
        cadf_confidence = get_cadf_confidence(adf_stat, critical_values)

        # Volatility
        annualized_vol = ret1.std() * np.sqrt(252)
        if annualized_vol > VOLATILITY_THRESHOLD:
            self._stats['filter_counts']['Volatility'] += 1
            return None, 'Volatility'

        # Liquidity
        try:
            vol1_mean = vol1.tail(20).mean()
            vol2_mean = vol2.tail(20).mean()
            if vol1_mean < LIQUIDITY_THRESHOLD or vol2_mean < LIQUIDITY_THRESHOLD:
                self._stats['filter_counts']['Liquidity'] += 1
                return None, 'Liquidity'
        except:
            self._stats['filter_counts']['Liquidity'] += 1
            return None, 'Liquidity'

        # Final stats
        if len(spread) < ROLLING_WINDOW:
            self._stats['filter_counts']['Length'] += 1
            return None, 'Length'

        rolling_mean = spread.rolling(window=ROLLING_WINDOW).mean()
        rolling_std = spread.rolling(window=ROLLING_WINDOW).std()
        last_spread = spread.iloc[-1]
        last_mean = rolling_mean.iloc[-1]
        last_std = rolling_std.iloc[-1]

        if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
            self._stats['filter_counts']['Length'] += 1
            return None, 'Length'

        zscore = (last_spread - last_mean) / last_std
        abs_z = abs(zscore)

        hurst = self._get_hurst(spread, ticker1, ticker2, date_idx or 0)
        half_life = calculate_half_life(spread)
        net_score = calculate_net_score(hurst, cadf_confidence, abs(corr), abs_z)

        # FIXED: Always set action based on Z-Score sign (even for WAIT)
        action1, action2 = get_signal(zscore)

        if net_score >= MIN_NET_SCORE and abs_z > ZSCORE_ENTRY:
            entry_status = "✅ ENTRY"
        else:
            entry_status = "⏳ WAIT"

        # FIXED: Percentile calculated using ONLY data up to current date
        if date_idx is not None:
            # Use only data up to current date
            historical_spread = spread.iloc[:-1] if len(spread) > 1 else spread
        else:
            historical_spread = spread

        try:
            full_mean = historical_spread.mean()
            full_std = historical_spread.std()
            if full_std > 0:
                full_z_scores = (historical_spread - full_mean) / full_std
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
            'Cointegration_PValue': round(coint_p, 4),
            'Z_Score': round(zscore, 4),
            'Abs_Z': round(abs_z, 4),
            'ZScore_Percentile': zscore_percentile,
            'Beta': round(beta, 4),
            'Volatility': round(annualized_vol, 4),
            'Spread': round(last_spread, 4),
            'Rolling_Mean': round(last_mean, 4),
            'Rolling_Std': round(last_std, 4),
            'Distance_Pct': round(distance_pct, 2),
            'Avg_Volume_1': round(vol1_mean, 0),
            'Avg_Volume_2': round(vol2_mean, 0),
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

        self._stats['filter_counts']['Passed'] += 1
        return result, 'Pass'

    def get_stats(self) -> dict:
        """Return performance statistics with cache stats"""
        return {
            'filters': self._stats['filter_counts'],
            'cache': {
                'coint': self._coint_cache.stats(),
                'adf': self._adf_cache.stats(),
                'beta': self._beta_cache.stats(),
                'hurst': self._hurst_cache.stats()
            }
        }

    def clear_cache(self):
        """Clear all caches"""
        self._coint_cache.clear()
        self._adf_cache.clear()
        self._beta_cache.clear()
        self._hurst_cache.clear()
        logger.info("All caches cleared")

# ==================== F&O STOCKS UNIVERSE (UNCHANGED) ====================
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

# ==================== QUALITY METRICS ====================
def get_mean_reversion_probability(row):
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
                       0.20 * hl_score + 0.15 * z_score_score + 
                       0.10 * (1 - min(adf_p / 0.05, 1.0)))

        return min(round(total_score * 100, 2), 100.0)
    except:
        return 50.0

def get_mean_reversion_rating(row):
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
    return "Poor"

def get_trade_quality(row):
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
    return "Small"

# ==================== VALIDATION FUNCTIONS ====================
def validate_against_scanner(original_results: list, new_results: list) -> bool:
    """
    Validate that new analysis produces IDENTICAL results to original scanner.
    Returns True if identical, False otherwise.
    """
    if len(original_results) != len(new_results):
        logger.error(f"Result count mismatch: {len(original_results)} vs {len(new_results)}")
        return False

    for orig, new in zip(original_results, new_results):
        # Check critical fields
        critical_fields = [
            'Z_Score', 'Net_Score', 'Correlation', 'Rolling_Correlation',
            'Cointegration_PValue', 'Beta', 'Volatility', 'Hurst',
            'CADF_Confidence', 'ADF_Statistic', 'ADF_PValue',
            'Entry_Status', 'Action1', 'Action2', 'Entry_Spread',
            'Target_Spread', 'Stop_Spread', 'Expected_Move',
            'Expected_Return_Pct', 'Risk_Reward', 'Half_Life',
            'Spread', 'Rolling_Mean', 'Rolling_Std', 'Distance_Pct'
        ]

        for field in critical_fields:
            orig_val = orig.get(field)
            new_val = new.get(field)

            if isinstance(orig_val, float) and isinstance(new_val, (float, int)):
                if abs(orig_val - float(new_val)) > 0.0001:
                    logger.error(f"Field mismatch: {field} = {orig_val} vs {new_val}")
                    return False
            else:
                if orig_val != new_val:
                    logger.error(f"Field mismatch: {field} = {orig_val} vs {new_val}")
                    return False

    return True