import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.stattools import coint, adfuller
import warnings
warnings.filterwarnings('ignore')

# ==================== IMPORT SECTOR MAP ====================
from sector_map import get_sector

# ==================== CONFIGURATION (UPDATED) ====================
MIN_DATA_POINTS = 40           # 🔥 100 થી 40 કર્યું (46 દિવસ માટે)
CORRELATION_THRESHOLD = 0.55
COINTEGRATION_THRESHOLD = 0.15
BETA_MIN = 0.5
BETA_MAX = 1.5
ADF_THRESHOLD = 0.10
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000
MIN_NET_SCORE = 3
ZSCORE_ENTRY = 2.0
ZSCORE_WINDOW = 30             # 🔥 CORRELATION_DAYS ને બદલે ZSCORE_WINDOW વપરાય છે (30 દિવસ)

# ==================== PAIR ANALYZER CLASS ====================
class PairAnalyzer:
    def __init__(self):
        self.min_data_points = MIN_DATA_POINTS
        self.correlation_threshold = CORRELATION_THRESHOLD
        self.cointegration_threshold = COINTEGRATION_THRESHOLD
        self.beta_min = BETA_MIN
        self.beta_max = BETA_MAX
        self.adf_threshold = ADF_THRESHOLD
        self.volatility_threshold = VOLATILITY_THRESHOLD
        self.liquidity_threshold = LIQUIDITY_THRESHOLD
        self.min_net_score = MIN_NET_SCORE
        self.zscore_entry = ZSCORE_ENTRY
        self.zscore_window = ZSCORE_WINDOW  # 30 દિવસ

    def _get_sector(self, ticker):
        """Helper to get sector from sector_map"""
        try:
            return get_sector(ticker)
        except:
            return "UNKNOWN"

    def analyze_pair(self, ticker1, ticker2, close_prices, volume_data):
        """
        Full pair analysis with all filters
        Returns: (result_dict, stage_name)
        """
        try:
            # ========== FILTER 0: SECTOR ==========
            sector1 = self._get_sector(ticker1 + ".NS")
            sector2 = self._get_sector(ticker2 + ".NS")
            if sector1 == "UNKNOWN" or sector2 == "UNKNOWN" or sector1 != sector2:
                return None, "Sector"

            # ========== GET PRICE SERIES ==========
            s1 = close_prices[ticker1].dropna()
            s2 = close_prices[ticker2].dropna()

            # Align dates
            df = pd.DataFrame({'s1': s1, 's2': s2}).dropna()
            
            # ========== FILTER 1: LENGTH ==========
            if len(df) < self.min_data_points:
                # Debug print (only if fails)
                # print(f"LENGTH FAIL: {ticker1}={len(s1)}, {ticker2}={len(s2)}")
                return None, "Length"
            
            s1_clean = df['s1'].values
            s2_clean = df['s2'].values
            length = len(df)

            # ========== FILTER 2: CORRELATION ==========
            corr = np.corrcoef(s1_clean, s2_clean)[0, 1]
            if abs(corr) < self.correlation_threshold:
                return None, "Correlation"

            # ========== FILTER 3: ROLLING CORRELATION (30 DAYS) ==========
            # Use self.zscore_window (which is 30) for rolling window
            if len(df) > self.zscore_window:
                roll_corr = df['s1'].rolling(self.zscore_window).corr(df['s2'])
                if roll_corr.mean() < 0.50:
                    return None, "RollCorr"
            else:
                # If less than 30 days, skip rolling correlation or use fallback
                pass

            # ========== FILTER 4: COINTEGRATION ==========
            try:
                coint_t, p_value, _ = coint(s1_clean, s2_clean)
                if p_value > self.cointegration_threshold:
                    return None, "Cointegration"
            except:
                return None, "Cointegration"

            # ========== FILTER 5: BETA ==========
            beta = np.polyfit(s1_clean, s2_clean, 1)[0]
            if beta < self.beta_min or beta > self.beta_max:
                return None, "Beta"

            # ========== FILTER 6: ADF TEST ==========
            try:
                spread = s2_clean - beta * s1_clean
                adf_result = adfuller(spread, autolag='AIC')
                adf_p = adf_result[1]
                if adf_p > self.adf_threshold:
                    return None, "ADF"
            except:
                return None, "ADF"

            # ========== FILTER 7: VOLATILITY ==========
            spread_vol = np.std(spread) / (np.mean(np.abs(spread)) + 1e-6)
            if spread_vol > self.volatility_threshold:
                return None, "Volatility"

            # ========== FILTER 8: LIQUIDITY ==========
            if ticker1 in volume_data.columns and ticker2 in volume_data.columns:
                vol1 = volume_data[ticker1].mean()
                vol2 = volume_data[ticker2].mean()
                avg_volume = (vol1 + vol2) / 2
                if avg_volume < self.liquidity_threshold:
                    return None, "Liquidity"
            else:
                # If volume data missing, assume sufficient liquidity
                pass

            # ========== CALCULATE Z-SCORE ==========
            spread_mean = np.mean(spread)
            spread_std = np.std(spread)
            current_spread = spread[-1]
            z_score = (current_spread - spread_mean) / spread_std if spread_std > 0 else 0

            # ========== ENTRY STATUS ==========
            if abs(z_score) >= self.zscore_entry:
                entry_status = "✅ ENTRY"
            else:
                entry_status = "⏳ WAIT"

            # ========== ACTIONS ==========
            if z_score >= self.zscore_entry:
                action1 = "SELL"
                action2 = "BUY"
            elif z_score <= -self.zscore_entry:
                action1 = "BUY"
                action2 = "SELL"
            else:
                if z_score > 0:
                    action1 = "SELL"
                    action2 = "BUY"
                else:
                    action1 = "BUY"
                    action2 = "SELL"

            # ========== NET SCORE ==========
            net_score = self.calculate_net_score(
                corr, p_value, adf_p, beta, 
                spread_vol, len(df), z_score
            )
            
            if net_score < self.min_net_score:
                return None, "NetScore"

            # ========== HURST ==========
            hurst = self.calculate_hurst(spread)
            hurst_score = self.hurst_score(hurst)

            # ========== CADF ==========
            cadf_confidence = 1 - adf_p
            cadf_score = min(100, cadf_confidence * 100)

            # ========== HALF LIFE ==========
            half_life = self.calculate_half_life(spread)

            # ========== RESULT ==========
            result = {
                'Ticker1': ticker1,
                'Ticker2': ticker2,
                'Action1': action1,
                'Action2': action2,
                'Entry_Status': entry_status,
                'Z_Score': z_score,
                'Abs_Z': abs(z_score),
                'Correlation': corr,
                'Rolling_Correlation': roll_corr.mean() if 'roll_corr' in locals() else corr,
                'Cointegration_PValue': p_value,
                'Cointegration_TStat': coint_t,
                'ADF_Statistic': adf_result[0],
                'ADF_PValue': adf_p,
                'Beta': beta,
                'Half_Life': half_life,
                'Volatility': spread_vol,
                'Spread': current_spread,
                'Rolling_Mean': spread_mean,
                'Rolling_Std': spread_std,
                'ZScore_Percentile': stats.percentileofscore(spread, current_spread) / 100,
                'Net_Score': net_score,
                'Hurst': hurst,
                'Hurst_Score': hurst_score,
                'CADF_Confidence': cadf_confidence,
                'CADF_Score': cadf_score,
                'Avg_Volume_1': vol1 if 'vol1' in locals() else 1000000,
                'Avg_Volume_2': vol2 if 'vol2' in locals() else 1000000,
                'Data_Points': length,
                'ZScore_Window': self.zscore_window,
                'ZScore_Entry_Threshold': self.zscore_entry,
                'Min_Net_Score_Required': self.min_net_score
            }
            
            return result, "Pass"

        except Exception as e:
            # If any unexpected error occurs
            # print(f"ERROR: {ticker1}-{ticker2} - {e}")
            return None, "Error"

    def calculate_net_score(self, corr, coint_p, adf_p, beta, vol, length, z_score):
        """Calculate Net Score (0-100)"""
        score = 0
        
        # Correlation (0-25 points)
        if abs(corr) >= 0.8:
            score += 25
        elif abs(corr) >= 0.7:
            score += 20
        elif abs(corr) >= 0.6:
            score += 15
        else:
            score += 10
        
        # Cointegration (0-20 points)
        if coint_p <= 0.01:
            score += 20
        elif coint_p <= 0.03:
            score += 15
        elif coint_p <= 0.05:
            score += 10
        elif coint_p <= 0.15:
            score += 5
        
        # ADF (0-20 points)
        if adf_p <= 0.01:
            score += 20
        elif adf_p <= 0.05:
            score += 15
        elif adf_p <= 0.10:
            score += 10
        
        # Beta (0-15 points)
        if 0.8 <= beta <= 1.2:
            score += 15
        elif 0.6 <= beta <= 1.4:
            score += 10
        else:
            score += 5
        
        # Volatility (0-10 points)
        if vol <= 0.30:
            score += 10
        elif vol <= 0.45:
            score += 7
        else:
            score += 3
        
        # Z-Score (0-10 points)
        if abs(z_score) >= 2.5:
            score += 10
        elif abs(z_score) >= 2.0:
            score += 7
        elif abs(z_score) >= 1.5:
            score += 4
        
        return score

    def calculate_hurst(self, series):
        """Calculate Hurst exponent"""
        if len(series) < 100:
            return 0.5
        
        lags = range(2, min(100, len(series) // 2))
        tau = [np.sqrt(np.std(np.subtract(series[lag:], series[:-lag]))) for lag in lags]
        try:
            poly = np.polyfit(np.log(lags), np.log(tau), 1)
            return poly[0]
        except:
            return 0.5

    def hurst_score(self, hurst):
        """Convert Hurst to score (0-100)"""
        if hurst < 0.4:
            return 90
        elif hurst < 0.5:
            return 80
        elif hurst < 0.6:
            return 60
        elif hurst < 0.7:
            return 40
        else:
            return 20

    def calculate_half_life(self, spread):
        """Calculate half-life of mean reversion"""
        if len(spread) < 10:
            return 999
        
        spread_lag = np.roll(spread, 1)
        spread_lag[0] = spread_lag[1]
        spread_diff = spread - spread_lag
        
        try:
            slope = np.polyfit(spread_lag, spread_diff, 1)[0]
            if slope < 0:
                half_life = -np.log(2) / slope
                return min(999, max(1, half_life))
            else:
                return 999
        except:
            return 999

# ==================== HELPER FUNCTIONS (Used by scanner) ====================
def get_mean_reversion_probability(row):
    """Calculate mean reversion probability"""
    hurst = row.get('Hurst', 0.5)
    cadf = row.get('CADF_Confidence', 0.5)
    z_percentile = row.get('ZScore_Percentile', 0.5)
    
    prob = (1 - hurst) * 0.4 + cadf * 0.4 + (1 - abs(z_percentile - 0.5) * 2) * 0.2
    return max(0, min(100, prob * 100))

def get_mean_reversion_rating(row):
    prob = row.get('MeanReversion_Prob', 0)
    if prob >= 80:
        return "EXCELLENT"
    elif prob >= 60:
        return "GOOD"
    elif prob >= 40:
        return "AVERAGE"
    else:
        return "POOR"

def get_position_size(row):
    net_score = row.get('Net_Score', 0)
    if net_score >= 80:
        return 5
    elif net_score >= 70:
        return 4
    elif net_score >= 60:
        return 3
    elif net_score >= 50:
        return 2
    else:
        return 1

def get_trade_quality(row):
    net_score = row.get('Net_Score', 0)
    if net_score >= 80:
        return "⭐⭐⭐⭐⭐ PREMIUM"
    elif net_score >= 70:
        return "⭐⭐⭐⭐ EXCELLENT"
    elif net_score >= 60:
        return "⭐⭐⭐ GOOD"
    elif net_score >= 50:
        return "⭐⭐ AVERAGE"
    else:
        return "⭐ POOR"

# ==================== STATIC DATA ====================
STATIC_FNO_STOCKS = [
    'RELIANCE', 'TCS', 'INFY', 'HDFC', 'HDFCBANK', 'ICICIBANK', 'SBIN',
    'BHARTIARTL', 'ITC', 'KOTAKBANK', 'LT', 'AXISBANK', 'WIPRO', 'M&M',
    'SUNPHARMA', 'TATAMOTORS', 'TATASTEEL', 'HCLTECH', 'MARUTI', 'TECHM',
    'NTPC', 'POWERGRID', 'ONGC', 'INDUSINDBK', 'ASIANPAINT', 'HINDUNILVR',
    'BAJFINANCE', 'ADANIPORTS', 'ULTRACEMCO', 'JSWSTEEL', 'NESTLEIND',
    'TITAN', 'ADANIENT', 'DIVISLAB', 'DRREDDY', 'CIPLA', 'APOLLOHOSP',
    'BRITANNIA', 'COALINDIA', 'EICHERMOT', 'GRASIM', 'HAL', 'HEROMOTOCO',
    'IOC', 'IRFC', 'LTTS', 'MOTHERSON', 'PIDILITIND', 'SBILIFE', 'SHREECEM',
    'SIEMENS', 'TATACONSUM', 'TORNTPHARM', 'TRENT', 'VEDL', 'ZOMATO'
]

BAD_TICKERS = ['ADANIGREEN', 'ADANITRANS', 'BANKINDIA', 'CANBK', 'IDEA']

def get_fno_stocks_from_nse():
    try:
        import requests
        url = "https://archives.nseindia.com/content/fo/fo_mktlots.csv"
        df = pd.read_csv(url)
        return df['SYMBOL'].tolist()
    except:
        return STATIC_FNO_STOCKS