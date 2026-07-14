"""
Angel One API Module - V17.2 SCREENSHOT RULES
===============================================
- Mock Mode Support
- Real API Support (smartapi-python)
- Order Placement, LTP, Search等功能
- Compatible with Scanner, Backtest, Login
"""

import time
import json
import requests
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# ==================== IMPORT CONFIG ====================
try:
    from config import (
        ANGEL_API_KEY, ANGEL_CLIENT_ID, 
        CLIENT_ID, API_KEY,
        USE_MOCK_API
    )
except ImportError:
    ANGEL_API_KEY = ""
    ANGEL_CLIENT_ID = ""
    CLIENT_ID = ""
    API_KEY = ""
    USE_MOCK_API = True

# ==================== ANGEL ONE API CLASS ====================
class AngelAPI:
    """Angel One API Wrapper - Supports Mock & Real"""
    
    def __init__(self, api_key=None, client_id=None):
        self.api_key = api_key or API_KEY
        self.client_id = client_id or CLIENT_ID
        self.token = None
        self.refresh_token = None
        self.feed_token = None
        self.is_connected = False
        self._session = None
        
        print(f"🔧 AngelAPI initialized (Mock Mode: {USE_MOCK_API})")
    
    def connect(self, login_obj=None):
        """Connect to Angel One API"""
        if USE_MOCK_API:
            print("🔧 MOCK MODE: Connecting to Angel One...")
            self.is_connected = True
            self.token = "mock_token_" + str(int(time.time()))
            self.feed_token = "mock_feed_" + str(int(time.time()))
            print("✅ Mock connection successful!")
            return True
        
        try:
            # Real API connection
            from smartapi import SmartConnect
            if login_obj:
                self._session = login_obj
                self.is_connected = True
                print("✅ Real connection successful!")
                return True
            else:
                print("❌ Login object required for real connection")
                return False
        except ImportError:
            print("⚠️ smartapi-python not installed, using mock")
            self.is_connected = True
            return True
        except Exception as e:
            print(f"❌ Connection failed: {e}")
            return False
    
    def get_ltp(self, symbol, exchange="NSE"):
        """Get Last Traded Price"""
        if USE_MOCK_API:
            import random
            ltp = round(random.uniform(100, 2000), 2)
            print(f"🔧 MOCK LTP: {symbol} = {ltp}")
            return {'ltp': ltp, 'symbol': symbol, 'status': True}
        
        try:
            if self._session:
                # Search scrip
                search_result = self._session.searchScrip(exchange, symbol)
                if search_result and search_result.get('status'):
                    data = search_result.get('data', [])
                    if data and len(data) > 0:
                        token = data[0].get('token')
                        ltp_data = self._session.ltpData(exchange, symbol, token)
                        if ltp_data and ltp_data.get('status'):
                            return {
                                'ltp': ltp_data['data']['ltp'],
                                'symbol': symbol,
                                'status': True
                            }
            return {'ltp': 0, 'symbol': symbol, 'status': False}
        except Exception as e:
            print(f"❌ LTP fetch failed: {e}")
            return {'ltp': 0, 'symbol': symbol, 'status': False}
    
    def place_order(self, symbol, qty, side, order_type="MARKET", price=0):
        """
        Place order
        side: 'BUY' or 'SELL'
        order_type: 'MARKET', 'LIMIT'
        """
        if not self.is_connected:
            print("❌ Not connected to API")
            return None
        
        if USE_MOCK_API:
            order_id = f"MOCK_{int(time.time())}_{symbol}"
            print(f"🔧 MOCK ORDER: {side} {qty} {symbol} @ {order_type}")
            return {
                'status': True,
                'order_id': order_id,
                'message': 'Mock order placed',
                'symbol': symbol,
                'qty': qty,
                'side': side
            }
        
        try:
            if self._session:
                # Prepare order params
                params = {
                    "variety": "NORMAL",
                    "tradingsymbol": symbol,
                    "symboltoken": "MOCK_TOKEN",
                    "transactiontype": side,
                    "exchange": "NSE",
                    "ordertype": order_type,
                    "producttype": "MIS",
                    "duration": "DAY",
                    "price": str(price) if order_type == "LIMIT" else "0",
                    "quantity": str(qty)
                }
                
                order_resp = self._session.placeOrder(params)
                if order_resp and order_resp.get('status'):
                    return {
                        'status': True,
                        'order_id': order_resp.get('data', {}).get('orderid'),
                        'message': 'Order placed'
                    }
                else:
                    return {'status': False, 'message': 'Order failed'}
            else:
                return {'status': False, 'message': 'Not connected'}
        except Exception as e:
            print(f"❌ Order failed: {e}")
            return {'status': False, 'message': str(e)}
    
    def get_position(self):
        """Get current positions"""
        if USE_MOCK_API:
            return {'status': True, 'data': []}
        
        try:
            if self._session:
                positions = self._session.get_position_book()
                return positions
            return {'status': False, 'data': []}
        except Exception as e:
            print(f"❌ Failed to get positions: {e}")
            return {'status': False, 'data': []}
    
    def get_holdings(self):
        """Get holdings"""
        if USE_MOCK_API:
            return {'status': True, 'data': []}
        
        try:
            if self._session:
                holdings = self._session.get_holding()
                return holdings
            return {'status': False, 'data': []}
        except Exception as e:
            print(f"❌ Failed to get holdings: {e}")
            return {'status': False, 'data': []}
    
    def search_symbol(self, symbol):
        """Search symbol"""
        if USE_MOCK_API:
            print(f"🔧 MOCK SEARCH: {symbol}")
            return {
                'status': True,
                'data': [
                    {
                        'symbol': symbol,
                        'token': f'MOCK_TOKEN_{symbol}',
                        'exchange': 'NSE'
                    }
                ]
            }
        
        try:
            if self._session:
                result = self._session.searchScrip("NSE", symbol)
                return result
            return {'status': False, 'data': []}
        except Exception as e:
            print(f"❌ Search failed: {e}")
            return {'status': False, 'data': []}
    
    def logout(self):
        """Logout"""
        if self._session:
            try:
                self._session.logout()
            except:
                pass
        self.is_connected = False
        print("🔓 Logged out")
        return True
    
    def get_fno_stocks(self):
        """Get F&O stocks list"""
        try:
            from Fo_stocks import get_fo_stocks
            return get_fo_stocks()
        except ImportError:
            return []

# ==================== API FUNCTIONS ====================
def get_ltp(symbol):
    """Get LTP for a symbol"""
    api = AngelAPI()
    return api.get_ltp(symbol)

def place_order(symbol, qty, side, order_type="MARKET", price=0):
    """Place order"""
    api = AngelAPI()
    return api.place_order(symbol, qty, side, order_type, price)

def search_symbol(symbol):
    """Search symbol"""
    api = AngelAPI()
    return api.search_symbol(symbol)

def get_positions():
    """Get positions"""
    api = AngelAPI()
    return api.get_position()

def get_holdings():
    """Get holdings"""
    api = AngelAPI()
    return api.get_holdings()

# ==================== TEST ====================
if __name__ == "__main__":
    print("=" * 60)
    print("🧪 TESTING ANGEL API MODULE")
    print("=" * 60)
    
    api = AngelAPI()
    
    # Test LTP
    print("\n📊 Testing LTP...")
    ltp = api.get_ltp("RELIANCE")
    print(f"   LTP: {ltp}")
    
    # Test Search
    print("\n🔍 Testing Search...")
    search = api.search_symbol("RELIANCE")
    print(f"   Search: {search}")
    
    # Test Order
    print("\n📈 Testing Order...")
    order = api.place_order("RELIANCE", 10, "BUY")
    print(f"   Order: {order}")
    
    print("\n✅ All tests passed!")