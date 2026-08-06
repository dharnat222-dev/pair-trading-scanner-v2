"""
Login Module for Angel One - V22
=================================
- GitHub Secrets Support
- Real / Mock Mode
- Automatic TOTP
"""

import os
import time
import pyotp
import warnings

warnings.filterwarnings("ignore")

# ==================== IMPORT CONFIG ====================

from config import (
    ANGEL_CLIENT_ID,
    ANGEL_API_KEY,
    ANGEL_PASSWORD,
    ANGEL_TOTP_SECRET,
    CLIENT_ID,
    API_KEY,
    PASSWORD,
    PIN,
    TOTP_SECRET,
    USE_MOCK_API
)

# ==================== ENV FALLBACK ====================

if not API_KEY:
    API_KEY = os.getenv("ANGEL_API_KEY", "")

if not CLIENT_ID:
    CLIENT_ID = os.getenv("ANGEL_CLIENT_ID", "")

if not PASSWORD:
    PASSWORD = os.getenv("ANGEL_PASSWORD", "")

if not TOTP_SECRET:
    TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")

PIN = PASSWORD

print("=" * 60)
print("🔐 LOGIN MODULE INITIALIZED")
print("=" * 60)
print(f"Client ID : {CLIENT_ID}")
print(f"API Key   : {'✅ Loaded' if API_KEY else '❌ Missing'}")
print(f"Password  : {'✅ Loaded' if PASSWORD else '❌ Missing'}")
print(f"TOTP      : {'✅ Loaded' if TOTP_SECRET else '❌ Missing'}")
print(f"Mock Mode : {USE_MOCK_API}")
print("=" * 60)