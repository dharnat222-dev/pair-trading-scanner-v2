"""
Configuration file for Professional Pair Trading Scanner V17.2 - SCREENSHOT RULES
=================================================================================
- Screenshot Scoring Rules Applied
- Hurst (<0.5 = 1, >=0.5 = 0)
- CADF (99%=3, 95%=2, 90%=1, <90%=0)
- Correlation (>=80%=2, >=70%=1, <70%=0)
- Net Score >= 3 for entry
- Z-Score > +2 or < -2 for entry
- 30-day Z-Score window
"""

import os
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ==================== DATE SETTINGS ====================
END_DATE = datetime.now().strftime("%Y-%m-%d")
START_DATE = (datetime.now() - timedelta(days=395)).strftime("%Y-%m-%d")
MIN_DATA_POINTS = 180

# ==================== SCREENSHOT RULES - HARD FILTERS ====================
# Screenshot Scoring
HURST_THRESHOLD = 0.5              # <0.5 = 1, >=0.5 = 0
CADF_CONFIDENCE_99 = 99            # 99% = 3 score
CADF_CONFIDENCE_95 = 95            # 95% = 2 score
CADF_CONFIDENCE_90 = 90            # 90% = 1 score
CORRELATION_SCORE_80 = 80          # >=80% = 2 score
CORRELATION_SCORE_70 = 70          # >=70% = 1 score

# Entry Thresholds (Screenshot Rules)
MIN_NET_SCORE = 3                  # Net Score >= 3 for entry
ZSCORE_ENTRY = 2.0                 # > +2 or < -2 for entry
ZSCORE_WINDOW = 30                 # 30-day Z-Score window

# Hard Filters
CORRELATION_THRESHOLD = 0.70       # Minimum correlation (0.70)
COINTEGRATION_THRESHOLD = 0.10     # Cointegration P-value (0.10)
ADF_THRESHOLD = 0.10               # ADF P-value (0.10)
BETA_MIN = 0.50                    # Beta minimum (0.50)
BETA_MAX = 1.50                    # Beta maximum (1.50)
VOLATILITY_THRESHOLD = 0.60        # Volatility threshold (0.60)
LIQUIDITY_THRESHOLD = 50000        # Min volume (50,000)
ROLLING_CORR_THRESHOLD = 0.50      # Rolling correlation (0.50)

# ==================== SCORING WEIGHTS (Screenshot Based) ====================
# Screenshot Scores (Fixed weights)
HURST_SCORE_WEIGHT = 1             # Hurst (<0.5 = 1)
CADF_SCORE_WEIGHT = 3              # CADF (99% = 3, 95% = 2, 90% = 1)
CORRELATION_SCORE_WEIGHT = 2       # Correlation (>=80% = 2, >=70% = 1)

# Additional metrics for ranking
MEAN_REVERSION_WEIGHT = 0.30
COINT_WEIGHT = 0.25
HALF_LIFE_WEIGHT = 0.20
ZSCORE_WEIGHT = 0.15
ADF_WEIGHT = 0.10

# ==================== ANGEL ONE CREDENTIALS ====================
ANGEL_CLIENT_ID = os.getenv("ANGEL_CLIENT_ID", "")
ANGEL_API_KEY = os.getenv("ANGEL_API_KEY", "")
ANGEL_PASSWORD = os.getenv("ANGEL_PASSWORD", "")
ANGEL_TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")

# Compatibility
CLIENT_ID = ANGEL_CLIENT_ID
API_KEY = ANGEL_API_KEY
PIN = ANGEL_PASSWORD
TOTP_SECRET = ANGEL_TOTP_SECRET

# ==================== LOGGING ====================
LOG_LEVEL = "INFO"
EXCEL_TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

# ==================== POSITION SIZING ====================
POSITION_SIZE_LARGE_THRESHOLD = 0.7
POSITION_SIZE_MEDIUM_THRESHOLD = 0.4
DEFAULT_LOT_SIZE = 1000

# ==================== LOT SIZES FOR BACKTESTING ====================
LOT_SIZES = {
    "COALINDIA": 2100,
    "GAIL": 4575,
    "RELIANCE": 250,
    "TCS": 125,
    "HDFCBANK": 550,
    "INFY": 300,
    "ICICIBANK": 1100,
    "SBIN": 900,
    "HINDUNILVR": 400,
    "ITC": 6400,
    "BHARTIARTL": 700,
    "KOTAKBANK": 325,
    "HCLTECH": 150,
    "WIPRO": 600,
    "AXISBANK": 500,
    "LT": 150,
    "SUNPHARMA": 450,
    "TITAN": 125,
    "BAJFINANCE": 125,
    "M&M": 350,
    "TATASTEEL": 550,
    "JSWSTEEL": 350,
    "NTPC": 2250,
    "ONGC": 1700,
    "POWERGRID": 2800,
    "HDFCLIFE": 200,
    "SBILIFE": 125,
    "DIVISLAB": 50,
    "DRREDDY": 125,
    "CIPLA": 400,
    "COALINDIA": 2100,
    "GAIL": 4575,
    "HAL": 200,
    "BEL": 500,
    "ABB": 125,
    "SIEMENS": 125,
    "AUROPHARMA": 600,
    "BIOCON": 1000,
    "NAVINFLUOR": 175,
    "UPL": 500,
    "CANFINHOME": 500,
    "M&MFIN": 400,
    "ABBOTINDIA": 50,
    "METROPOLIS": 100,
}

def get_lot_size(symbol):
    """સ્ટોક માટે Lot Size મેળવો"""
    return LOT_SIZES.get(symbol, DEFAULT_LOT_SIZE)

# ==================== UTILITY FUNCTIONS ====================
def get_current_timestamp():
    return datetime.now().strftime(EXCEL_TIMESTAMP_FORMAT)

def get_screenshot_rules():
    """સ્ક્રીનશોટ નિયમોનો સારાંશ આપો"""
    return {
        'Hurst': f"< {HURST_THRESHOLD} = 1, >= {HURST_THRESHOLD} = 0",
        'CADF': f"99%={CADF_SCORE_WEIGHT}, 95%={CADF_CONFIDENCE_95//10}, 90%={CADF_CONFIDENCE_90//10}",
        'Correlation': f">=80%={CORRELATION_SCORE_WEIGHT}, >=70%=1",
        'Min_Net_Score': MIN_NET_SCORE,
        'ZScore_Entry': f"> +{ZSCORE_ENTRY} or < -{ZSCORE_ENTRY}",
        'ZScore_Window': f"{ZSCORE_WINDOW} days"
    }

if __name__ == "__main__":
    print("=" * 60)
    print("📋 CONFIG LOADED - SCREENSHOT RULES")
    print("=" * 60)
    print(f"📅 Date Range: {START_DATE} to {END_DATE}")
    print(f"\n📊 SCREENSHOT SCORING RULES:")
    print(f"   • Hurst: < {HURST_THRESHOLD} = 1, >= {HURST_THRESHOLD} = 0")
    print(f"   • CADF: 99%={CADF_SCORE_WEIGHT}, 95%=2, 90%=1, <90%=0")
    print(f"   • Correlation: >=80%={CORRELATION_SCORE_WEIGHT}, >=70%=1, <70%=0")
    print(f"   • Min Net Score: {MIN_NET_SCORE}")
    print(f"   • Z-Score Entry: > +{ZSCORE_ENTRY} or < -{ZSCORE_ENTRY}")
    print(f"   • Z-Score Window: {ZSCORE_WINDOW} days")
    print(f"\n🔧 HARD FILTERS:")
    print(f"   • Correlation: {CORRELATION_THRESHOLD}")
    print(f"   • Cointegration P-value: {COINTEGRATION_THRESHOLD}")
    print(f"   • ADF P-value: {ADF_THRESHOLD}")
    print(f"   • Beta: {BETA_MIN} - {BETA_MAX}")
    print(f"   • Volatility: {VOLATILITY_THRESHOLD}")
    print(f"   • Liquidity: {LIQUIDITY_THRESHOLD}")
    print("=" * 60)

# ==================== TELEGRAM SETTINGS ====================
TELEGRAM_BOT_TOKEN = "8930837157:AAHx7YCF0SCcqvs2eFIlRancd3V8Sj54g6g"
TELEGRAM_CHAT_ID = "953275457"
TELEGRAM_ENABLED = True