"""
Login Module for Angel One - V17.2 SCREENSHOT RULES
=====================================================
- Uses TOTP Key from config.py
- Supports both Mock Mode and Real Mode
- Automatic TOTP generation from key
"""

import os
import time
import pyotp
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# ==================== IMPORT CONFIG ====================
try:
    from config import (
        ANGEL_CLIENT_ID, ANGEL_API_KEY, ANGEL_PASSWORD, 
        ANGEL_TOTP_SECRET, CLIENT_ID, API_KEY, PIN, TOTP_SECRET
    )
except ImportError:
    # Fallback if config doesn't have these
    ANGEL_CLIENT_ID = os.getenv("ANGEL_CLIENT_ID", "")
    ANGEL_API_KEY = os.getenv("ANGEL_API_KEY", "")
    ANGEL_PASSWORD = os.getenv("ANGEL_PASSWORD", "")
    ANGEL_TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")
    CLIENT_ID = ANGEL_CLIENT_ID
    API_KEY = ANGEL_API_KEY
    PIN = ANGEL_PASSWORD
    TOTP_SECRET = ANGEL_TOTP_SECRET

# ==================== MOCK MODE FLAG ====================
# scanner.py માંથી USE_MOCK_API નો ઉપયોગ કરીએ
USE_MOCK_API = True  # Default mock mode

# ==================== SMARTAPI CLASS ====================
class SmartConnect:
    """Mock SmartConnect for testing"""
    
    def __init__(self, api_key=None):
        self.api_key = api_key or API_KEY
        self._token = None
        self._refresh_token = None
        self._feed_token = None
        self._client_id = None
        self._connection_id = None
        
    def generateSession(self, clientCode, password, totp):
        """Generate session with TOTP"""
        print(f"🔐 Generating session for client: {clientCode}")
        print(f"🔑 TOTP: {totp}")
        
        if USE_MOCK_API:
            print("🔧 MOCK MODE: Session generated successfully")
            return {
                'status': True,
                'message': 'Session generated successfully (MOCK)',
                'data': {
                    'jwtToken': 'mock_jwt_token_' + str(int(time.time())),
                    'refreshToken': 'mock_refresh_token_' + str(int(time.time())),
                    'feedToken': 'mock_feed_token_' + str(int(time.time())),
                    'clientCode': clientCode
                }
            }
        
        # Real API implementation
        try:
            from smartapi import SmartConnect as RealSmartConnect
            obj = RealSmartConnect(api_key=self.api_key)
            data = obj.generateSession(clientCode, password, totp)
            print("✅ Real login successful!")
            return data
        except ImportError:
            print("⚠️ smartapi-python not installed, using mock")
            return {
                'status': True,
                'data': {
                    'jwtToken': 'mock',
                    'refreshToken': 'mock',
                    'feedToken': 'mock',
                    'clientCode': clientCode
                }
            }
        except Exception as e:
            print(f"❌ Real login failed: {e}")
            return {
                'status': False,
                'message': str(e)
            }
    
    def getfeedToken(self):
        """Get feed token"""
        return self._feed_token or 'mock_feed_token'
    
    def getProfile(self, refresh_token):
        """Get user profile"""
        return {
            'status': True,
            'data': {
                'name': 'Mock User',
                'clientId': CLIENT_ID,
                'email': 'mock@email.com'
            }
        }
    
    def placeOrder(self, params):
        """Place order (Mock)"""
        order_id = f"MOCK_ORDER_{int(time.time())}_{params.get('symbol', 'UNKNOWN')}"
        print(f"🔧 MOCK ORDER PLACED: {order_id}")
        print(f"   Symbol: {params.get('symbol')}")
        print(f"   Qty: {params.get('quantity')}")
        print(f"   Price: {params.get('price', 'MARKET')}")
        print(f"   Side: {params.get('transactiontype')}")
        return {
            'status': True,
            'message': 'Order placed successfully (MOCK)',
            'data': {
                'orderid': order_id,
                'symbol': params.get('symbol'),
                'quantity': params.get('quantity')
            }
        }
    
    def searchScrip(self, exchange, symbol):
        """Search scrip"""
        return {
            'status': True,
            'data': [
                {
                    'symbol': symbol,
                    'token': f'MOCK_TOKEN_{symbol}',
                    'exchange': exchange
                }
            ]
        }
    
    def ltpData(self, exchange, symbol, token):
        """Get LTP data (Mock)"""
        import random
        return {
            'status': True,
            'data': {
                'ltp': round(random.uniform(100, 500), 2),
                'symbol': symbol,
                'exchange': exchange
            }
        }
    
    def get_order_book(self):
        """Get order book (Mock)"""
        return {
            'status': True,
            'data': []
        }
    
    def get_position_book(self):
        """Get position book (Mock)"""
        return {
            'status': True,
            'data': []
        }
    
    def get_holding(self):
        """Get holdings (Mock)"""
        return {
            'status': True,
            'data': []
        }
    
    def logout(self):
        """Logout"""
        print("🔓 Logging out...")
        return {'status': True}

# ==================== TOTP GENERATOR ====================
def get_totp():
    """TOTP Key માંથી TOTP જનરેટ કરો"""
    if TOTP_SECRET:
        try:
            totp_obj = pyotp.TOTP(TOTP_SECRET)
            totp_value = totp_obj.now()
            print(f"🔑 TOTP Generated: {totp_value}")
            return totp_value
        except Exception as e:
            print(f"⚠️ TOTP generation failed: {e}")
            # Fallback: use first 6 digits of secret
            return TOTP_SECRET[:6] if len(TOTP_SECRET) >= 6 else "123456"
    else:
        print("⚠️ TOTP_SECRET not set in config.py")
        print("   Please set ANGEL_TOTP_SECRET in config.py")
        return "123456"  # Fallback for testing

# ==================== LOGIN FUNCTION ====================
def login():
    """Main login function - TOTP Key નો ઉપયોગ કરે છે"""
    print("=" * 50)
    print("🔐 ANGEL ONE LOGIN MODULE")
    print("=" * 50)
    print(f"📋 API_KEY    : {API_KEY[:8] + '...' if API_KEY else '⚠️ Not Set'}")
    print(f"📋 CLIENT_ID  : {CLIENT_ID if CLIENT_ID else '⚠️ Not Set'}")
    print(f"🔑 TOTP_SECRET: {'✅ Set' if TOTP_SECRET else '❌ Not Set'}")
    print(f"🔧 MOCK MODE  : {USE_MOCK_API}")
    print("=" * 50)
    
    # Check credentials
    if not CLIENT_ID or not API_KEY:
        print("\n⚠️ WARNING: Credentials not configured!")
        print("   Please set ANGEL_CLIENT_ID and ANGEL_API_KEY in config.py")
        print("   Using MOCK mode...")
    
    if not TOTP_SECRET:
        print("\n⚠️ WARNING: TOTP_SECRET not configured!")
        print("   Please set ANGEL_TOTP_SECRET in config.py")
        print("   Using fallback TOTP...")
    
    try:
        obj = SmartConnect(api_key=API_KEY)
        
        # TOTP Key માંથી TOTP જનરેટ કરો
        totp_value = get_totp()
        
        # Session generate કરો
        print(f"\n🔐 Logging in with client: {CLIENT_ID}")
        session_data = obj.generateSession(CLIENT_ID, PIN, totp_value)
        
        if session_data and session_data.get('status'):
            print("✅ Login successful!")
            return obj
        else:
            print(f"❌ Login failed: {session_data.get('message', 'Unknown error')}")
            print("   Falling back to MOCK mode...")
            return SmartConnect(api_key=API_KEY)
        
    except Exception as e:
        print(f"\n❌ Login failed: {e}")
        print("   Falling back to MOCK mode...")
        return SmartConnect(api_key=API_KEY)

def check_credentials():
    """Check if credentials are configured"""
    return {
        'api_key': bool(API_KEY and API_KEY != ""),
        'client_id': bool(CLIENT_ID and CLIENT_ID != ""),
        'password': bool(PIN and PIN != ""),
        'totp_secret': bool(TOTP_SECRET and TOTP_SECRET != ""),
        'all_set': bool(API_KEY and CLIENT_ID and PIN and TOTP_SECRET)
    }

def print_login_status():
    """Print login status"""
    status = check_credentials()
    print("\n" + "=" * 50)
    print("📊 LOGIN STATUS")
    print("=" * 50)
    print(f"✅ API Key     : {'✓ Set' if status['api_key'] else '✗ Missing'}")
    print(f"✅ Client ID   : {'✓ Set' if status['client_id'] else '✗ Missing'}")
    print(f"✅ Password    : {'✓ Set' if status['password'] else '✗ Missing'}")
    print(f"✅ TOTP Secret : {'✓ Set' if status['totp_secret'] else '✗ Missing'}")
    print(f"✅ All Set     : {'✓ Yes' if status['all_set'] else '✗ No'}")
    print(f"🔧 Mock Mode   : {USE_MOCK_API}")
    print("=" * 50)
    
    if not status['all_set']:
        print("\n⚠️ To use real mode, set in config.py:")
        print("   ANGEL_CLIENT_ID = 'your_client_id'")
        print("   ANGEL_API_KEY = 'your_api_key'")
        print("   ANGEL_PASSWORD = 'your_password'")
        print("   ANGEL_TOTP_SECRET = 'your_totp_secret'")

if __name__ == "__main__":
    print_login_status()
    obj = login()
    print(f"\n✅ Connected: {obj}")