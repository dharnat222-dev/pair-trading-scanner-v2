# config.py
"""
Configuration file for Professional Pair Trading Scanner V5.
Centralized constants and settings for easy maintenance.
Compatible with both scanner.py and existing login.py.
"""

import os
from datetime import datetime, timedelta

# ====================== PATH CONFIGURATION ======================
# Base directory for the project
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Data and output directories
DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# Ensure directories are created when config is imported
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ====================== DATA DOWNLOAD SETTINGS ======================
# Date range for historical data (1 year default)
END_DATE = datetime.now().strftime("%Y-%m-%d")
START_DATE = (datetime.now() - timedelta(days=365*1 + 30)).strftime("%Y-%m-%d")  # \~13 months for safety

# Minimum number of data points required for analysis
MIN_DATA_POINTS = 200

# ====================== PAIR FILTERING THRESHOLDS ======================
# Correlation threshold
CORR_THRESHOLD = 0.70

# Cointegration p-value threshold
COINT_PVALUE_THRESHOLD = 0.05

# Maximum annualized spread volatility
VOL_THRESHOLD = 0.50

# Minimum average 20-day volume
AVG_VOL_THRESHOLD = 100000

# ====================== SCORING WEIGHTS ======================
# These can be tuned for different strategies
CORRELATION_WEIGHT = 30
COINT_WEIGHT = 25
BETA_WEIGHT = 15
LIQUIDITY_WEIGHT = 20
ZSCORE_WEIGHT = 12
VOLATILITY_WEIGHT = 8

# ====================== ANGEL ONE / BROKER SETTINGS ======================
# Primary variables (used by scanner.py)
ANGEL_CLIENT_ID = os.getenv("ANGEL_CLIENT_ID", "")
ANGEL_API_KEY = os.getenv("ANGEL_API_KEY", "")
ANGEL_PASSWORD = os.getenv("ANGEL_PASSWORD", "")
ANGEL_TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")

# Compatibility aliases for existing login.py
# These map to the new environment variable backed values
CLIENT_ID = ANGEL_CLIENT_ID
API_KEY = ANGEL_API_KEY
PIN = ANGEL_PASSWORD          # PIN is commonly used as password in Angel One login
TOTP_SECRET = ANGEL_TOTP_SECRET

# ====================== LOGGING & PERFORMANCE ======================
LOG_LEVEL = "INFO"
MAX_WORKERS = 8  # For potential future parallel downloads

# ====================== EXPORT SETTINGS ======================
EXCEL_TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

# ====================== UTILITY FUNCTIONS ======================
def get_current_timestamp():
    """Return current timestamp string for filenames."""
    return datetime.now().strftime(EXCEL_TIMESTAMP_FORMAT)


def print_config_summary():
    """Print current configuration summary."""
    print("=== Pair Trading Scanner V5 Configuration ===")
    print(f"Data Directory     : {DATA_DIR}")
    print(f"Output Directory   : {OUTPUT_DIR}")
    print(f"Date Range         : {START_DATE} to {END_DATE}")
    print(f"Corr Threshold     : {CORR_THRESHOLD}")
    print(f"Coint p-value      : {COINT_PVALUE_THRESHOLD}")
    print(f"Max Volatility     : {VOL_THRESHOLD}")
    print(f"Min Avg Volume     : {AVG_VOL_THRESHOLD}")
    print(f"Min Data Points    : {MIN_DATA_POINTS}")
    print("Angel One Client ID: {'*' * len(CLIENT_ID) if CLIENT_ID else 'Not Set'}")
    print("=============================================")


if __name__ == "__main__":
    print_config_summary()
