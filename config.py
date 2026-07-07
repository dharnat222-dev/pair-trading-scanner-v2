# config.py
"""
Configuration file for Professional Pair Trading Scanner V5.
"""

import os
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Date settings
END_DATE = datetime.now().strftime("%Y-%m-%d")
START_DATE = (datetime.now() - timedelta(days=395)).strftime("%Y-%m-%d")

MIN_DATA_POINTS = 180

# Relaxed thresholds for testing
CORR_THRESHOLD = 0.55
COINT_PVALUE_THRESHOLD = 0.20
VOL_THRESHOLD = 1.0
AVG_VOL_THRESHOLD = 30000

# Scoring
CORRELATION_WEIGHT = 30
COINT_WEIGHT = 25
BETA_WEIGHT = 15
LIQUIDITY_WEIGHT = 20
ZSCORE_WEIGHT = 12
VOLATILITY_WEIGHT = 8

# Angel One Credentials
ANGEL_CLIENT_ID = os.getenv("ANGEL_CLIENT_ID", "")
ANGEL_API_KEY = os.getenv("ANGEL_API_KEY", "")
ANGEL_PASSWORD = os.getenv("ANGEL_PASSWORD", "")
ANGEL_TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")

# Compatibility
CLIENT_ID = ANGEL_CLIENT_ID
API_KEY = ANGEL_API_KEY
PIN = ANGEL_PASSWORD
TOTP_SECRET = ANGEL_TOTP_SECRET

LOG_LEVEL = "INFO"
EXCEL_TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

def get_current_timestamp():
    return datetime.now().strftime(EXCEL_TIMESTAMP_FORMAT)

if __name__ == "__main__":
    print("=== Config Loaded Successfully ===")
    print(f"Corr Threshold: {CORR_THRESHOLD}")
    print(f"Min Volume: {AVG_VOL_THRESHOLD}")
