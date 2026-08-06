"""
Configuration File - Pair Trading Scanner
===============================================================================
- Telegram Settings
- Angel One API Credentials
- Mode Selection
"""

import os

# ==================== TELEGRAM ====================
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
TELEGRAM_ENABLED = True

# ==================== ANGEL ONE API ====================
ANGEL_API_KEY = os.getenv("ANGEL_API_KEY", "")
ANGEL_CLIENT_ID = os.getenv("ANGEL_CLIENT_ID", "")
ANGEL_PASSWORD = os.getenv("ANGEL_PASSWORD", "")
ANGEL_TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")

# ==================== COMPATIBILITY ====================
CLIENT_ID = ANGEL_CLIENT_ID
API_KEY = ANGEL_API_KEY
PASSWORD = ANGEL_PASSWORD
PIN = ANGEL_PASSWORD
TOTP_SECRET = ANGEL_TOTP_SECRET

# ==================== MODE ====================
USE_MOCK_API = False

# ==================== OTHER ====================
DEBUG_MODE = True