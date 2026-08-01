import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.stattools import coint, adfuller
import warnings
warnings.filterwarnings('ignore')

# ==================== IMPORT SECTOR MAP ====================
try:
    from sector_map import get_sector
except ImportError:
    # Fallback if sector_map not found
    def get_sector(ticker):
        return "UNKNOWN"

# ==================== CONFIGURATION ====================
MIN_DATA_POINTS = 40
CORRELATION_THRESHOLD = 0.55
COINTEGRATION_THRESHOLD = 0.15
BETA_MIN = 0.5
BETA_MAX = 1.5
ADF_THRESHOLD = 0.10
VOLATILITY_THRESHOLD = 0.60
LIQUIDITY_THRESHOLD = 50000
MIN_NET_SCORE = 3
ZSCORE_ENTRY = 2.0
ZSCORE_WINDOW = 30

# ==================== STATIC F&O STOCKS (208 UNIQUE) ====================
STATIC_FNO_STOCKS = [
    'RELIANCE', 'TCS', 'INFY', 'HDFC', 'HDFCBANK', 'ICICIBANK', 'SBIN',
    'BHARTIARTL', 'ITC', 'KOTAKBANK', 'LT', 'AXISBANK', 'WIPRO', 'M&M',
    'SUNPHARMA', 'TATAMOTORS', 'TATASTEEL', 'HCLTECH', 'MARUTI', 'TECHM',
    'NTPC', 'POWERGRID', 'ONGC', 'INDUSINDBK', 'ASIANPAINT', 'HINDUNILVR',
    'BAJFINANCE', 'ADANIPORTS', 'ULTRACEMCO', 'JSWSTEEL', 'NESTLEIND',
    'TITAN', 'ADANIENT', 'DIVISLAB', 'DRREDDY', 'CIPLA', 'APOLLOHOSP',
    'BRITANNIA', 'COALINDIA', 'EICHERMOT', 'GRASIM', 'HAL', 'HEROMOTOCO',
    'IOC', 'IRFC', 'LTTS', 'MOTHERSON', 'PIDILITIND', 'SBILIFE', 'SHREECEM',
    'SIEMENS', 'TATACONSUM', 'TORNTPHARM', 'TRENT', 'VEDL', 'ZOMATO',
    'ABCAPITAL', 'ADANIENSOL', 'ADANIPOWER', 'AMBUJACEM', 'APLAPOLLO',
    'AUROPHARMA', 'BANKBARODA', 'BANKINDIA', 'BEL', 'BERGEPAINT', 'BHEL',
    'BIOCON', 'BOSCHLTD', 'CANBK', 'CDSL', 'COCHINSHIP', 'COFORGE',
    'COLGATE', 'COROMANDEL', 'CROMPTON', 'CUB', 'CUMMINSIND', 'DABUR',
    'DALBHARAT', 'DEEPAKNTR', 'DELHIVERY', 'DIXON', 'DLF', 'ESCORTS',
    'EXIDEIND', 'FEDERALBNK', 'FORTIS', 'GMRINFRA', 'GODREJCP',
    'GODREJPROP', 'GOKEX', 'HINDALCO', 'HINDCOPPER', 'HINDPETRO',
    'HINDZINC', 'IDEA', 'IDFCFIRSTB', 'INDIANB', 'INDIGO', 'INDUSTOWER',
    'INTERGLOBE', 'IOCL', 'IRB', 'IREDA', 'ITI', 'JINDALSTEL',
    'JIOFIN', 'JSWENERGY', 'JUBLFOOD', 'KALYANKJIL', 'KAYNES', 'KEI',
    'KFINTECH', 'KPITTECH', 'LALPATHLAB', 'LAURUSLABS', 'LICI', 'LODHA',
    'LTF', 'LUPIN', 'MANAPPURAM', 'MCDOWELL', 'MCX', 'MGL',
    'MOTILALOFS', 'MPHASIS', 'MRF', 'MUTHOOTFIN', 'NAM-INDIA', 'NATIONALUM',
    'NAUKRI', 'NBCC', 'NMDC', 'NUVAMA', 'NYKAA', 'OBEROIRLTY', 'OFSS',
    'PAGEIND', 'PATANJALI', 'PAYTM', 'PEL', 'PERSISTENT', 'PGEL',
    'PHOENIXLTD', 'PIRAMAL', 'PNB', 'PNBHOUSING', 'POLICYBZR', 'POLYCAB',
    'POWERINDIA', 'PRESTIGE', 'PVRINOX', 'RADICO', 'RAMCOCEM', 'RBLBANK',
    'RECLTD', 'RVNL', 'SAIL', 'SBICARD', 'SHRIRAMFIN', 'SOLARINDS',
    'SONACOMS', 'SRF', 'STAR', 'SUPREMEIND', 'SUZLON', 'SWIGGY', 'TATAELXSI',
    'TATAPOWER', 'TIINDIA', 'TMB', 'TMPV', 'TRIDENT', 'TVSMOTOR',
    'UJJIVAN', 'UNIONBANK', 'UNITDSPR', 'UNOMINDA', 'UPL',
    'VBL', 'VMM', 'VOLTAS', 'WAAREEENER', 'WELCORP', 'YESBANK',
    'ZEEL', 'ZYDUSLIFE', '360ONE', 'AUBANK', 'BSE', 'CAMS', 'GODFRYPHLP',
    'INOXWIND', 'JINDALSAW', 'MAZDOCK', 'RENUKA', 'TORNTPOWER'
]
# Remove duplicates
STATIC_FNO_STOCKS = list(set(STATIC_FNO_STOCKS))

BAD_TICKERS = ['ADANIGREEN', 'ADANITRANS']

# ==================== PAIR ANALYZER ====================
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
        self.zscore_window = ZSCORE_WINDOW

    def _get_sector(self, ticker):
        try:
            return get_sector(ticker)
        except:
            return "UNKNOWN"

    def analyze_pair(self, ticker1, ticker2, close_prices, volume_data):
        """
        Optimized pair analysis for 46-day futures data
        - Removed Hurst (useless for 46 days)
        - Removed Half-life (useless for 46 days)
        - Using NumPy masking (faster than DataFrame)
        - Using iloc[-1] for rolling correlation
        """
        try:
            # ========== SECTOR CHECK ==========
            sector1 = self._get_sector(ticker1 + ".NS")
            sector2 = self._get_sector(ticker2 + ".NS")
            if sector1 == "UNKNOWN" or sector2 == "UNKNOWN" or sector1 != sector2:
                return None, "Sector"

            # ========== GET PRICES ==========
            s1 = close_prices[ticker1].values
            s2 = close_prices[ticker2].values

            # NumPy masking (FASTER than DataFrame dropna)
            mask = (~np.isnan(s1)) & (~np.isnan(s2))
            s1_clean = s1[mask]
            s2_clean = s2[mask]

            # ========== LENGTH CHECK ==========
            if len(s1_clean) < self.min_data_points:
                return None, "Length"

            length = len(s1_clean)

            # ========== CORRELATION ==========
            corr = np.corrcoef(s1_clean, s2_clean)[0, 1]
            if abs(corr) < self.correlation_threshold:
                return None, "Correlation"

            # ========== ROLLING CORRELATION (last 30 days only) ==========
            if length > self.zscore_window:
                s1_series = close_prices[ticker1]
                s2_series = close_prices[ticker2]
                roll_corr = s1_series.rolling(self.zscore_window).corr(s2_series)
                # Use last value (most recent) - MORE USEFUL THAN MEAN
                last_roll_corr = roll_corr.iloc[-1] if not pd.isna(roll_corr.iloc[-1]) else 0.5
                if last_roll_corr < 0.50:
                    return None, "RollCorr"
                rolling_corr = last_roll_corr
            else:
                rolling_corr = corr

            # ========== COINTEGRATION ==========
            try:
                coint_t, p_value, _ = coint(s1_clean, s2_clean)
                if p_value > self.cointegration_threshold:
                    return None, "Cointegration"
            except:
                return None, "Cointegration"

            # ========== BETA ==========
            beta = np.polyfit(s1_clean, s2_clean, 1)[0]
            if beta < self.beta_min or beta > self.beta_max:
                return None, "Beta"

            # ========== ADF TEST ==========
            try:
                spread = s2_clean - beta * s1_clean
                adf_result = adfuller(spread, autolag='AIC')
                adf_p = adf_result[1]
                if adf_p > self.adf_threshold:
                    return None, "ADF"
            except:
                return None, "ADF"

            # ========== VOLATILITY ==========
            spread_vol = np.std(spread) / (np.mean(np.abs(spread)) + 1e-6)
            if spread_vol > self.volatility_threshold:
                return None, "Volatility"

            # ========== LIQUIDITY ==========
            if ticker1 in volume_data.columns and ticker2 in volume_data.columns:
                vol1 = volume_data[ticker1].mean()
                vol2 = volume_data[ticker2].mean()
                avg_volume = (vol1 + vol2) / 2
                if avg_volume < self.liquidity_threshold:
                    return None, "Liquidity"

            # ========== Z-SCORE ==========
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
                action1, action2 = "SELL", "BUY"
            elif z_score <= -self.zscore_entry:
                action1, action2 = "BUY", "SELL"
            else:
                action1, action2 = ("SELL", "BUY") if z_score > 0 else ("BUY", "SELL")

            # ========== NET SCORE ==========
            net_score = self.calculate_net_score(
                corr, p_value, adf_p, beta, spread_vol, length, z_score
            )

            if net_score < self.min_net_score:
                return None, "NetScore"

            # ========== RESULT (No Hurst, No Half-life) ==========
            result = {
                'Ticker1': ticker1,
                'Ticker2': ticker2,
                'Action1': action1,
                'Action2': action2,
                'Entry_Status': entry_status,
                'Z_Score': z_score,
                'Abs_Z': abs(z_score),
                'Correlation': corr,
                'Rolling_Correlation': rolling_corr,
                'Cointegration_PValue': p_value,
                'Cointegration_TStat': coint_t,
                'ADF_Statistic': adf_result[0],
                'ADF_PValue': adf_p,
                'Beta': beta,
                'Half_Life': 999,  # Not calculated for speed
                'Volatility': spread_vol,
                'Spread': current_spread,
                'Rolling_Mean': spread_mean,
                'Rolling_Std': spread_std,
                'ZScore_Percentile': stats.percentileofscore(spread, current_spread) / 100,
                'Net_Score': net_score,
                'Hurst': 0.5,  # Not calculated for speed
                'Hurst_Score': 60,  # Default
                'CADF_Confidence': 1 - adf_p,
                'CADF_Score': min(100, (1 - adf_p) * 100),
                'Avg_Volume_1': vol1 if 'vol1' in locals() else 1000000,
                'Avg_Volume_2': vol2 if 'vol2' in locals() else 1000000,
                'Data_Points': length,
                'ZScore_Window': self.zscore_window,
                'ZScore_Entry_Threshold': self.zscore_entry,
                'Min_Net_Score_Required': self.min_net_score
            }

            return result, "Pass"

        except Exception as e:
            return None, "Error"

    def calculate_net_score(self, corr, coint_p, adf_p, beta, vol, length, z_score):
        """Net Score (0-100) - Fast version"""
        score = 0

        if abs(corr) >= 0.8:
            score += 25
        elif abs(corr) >= 0.7:
            score += 20
        elif abs(corr) >= 0.6:
            score += 15
        else:
            score += 10

        if coint_p <= 0.01:
            score += 20
        elif coint_p <= 0.03:
            score += 15
        elif coint_p <= 0.05:
            score += 10
        elif coint_p <= 0.15:
            score += 5

        if adf_p <= 0.01:
            score += 20
        elif adf_p <= 0.05:
            score += 15
        elif adf_p <= 0.10:
            score += 10

        if 0.8 <= beta <= 1.2:
            score += 15
        elif 0.6 <= beta <= 1.4:
            score += 10
        else:
            score += 5

        if vol <= 0.30:
            score += 10
        elif vol <= 0.45:
            score += 7
        else:
            score += 3

        if abs(z_score) >= 2.5:
            score += 10
        elif abs(z_score) >= 2.0:
            score += 7
        elif abs(z_score) >= 1.5:
            score += 4

        return score

# ==================== HELPER FUNCTIONS ====================
def get_mean_reversion_probability(row):
    """Simplified version without Hurst"""
    cadf = row.get('CADF_Confidence', 0.5)
    z_percentile = row.get('ZScore_Percentile', 0.5)
    prob = cadf * 0.6 + (1 - abs(z_percentile - 0.5) * 2) * 0.4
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

def get_fno_stocks_from_nse():
    try:
        import requests
        url = "https://archives.nseindia.com/content/fo/fo_mktlots.csv"
        df = pd.read_csv(url)
        return df['SYMBOL'].tolist()
    except:
        return STATIC_FNO_STOCKS