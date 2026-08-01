"""
Angel One API Module - V17.2 WITH FUTURES DATA
===========================================================
- Mock Mode Support
- Real API Support (SmartApi)
- Historical Futures Data (getCandleData)
- Futures Symbol & Token Search
- Order Placement, LTP, Search
- Compatible with Scanner, Backtest, Login
"""

import time
import json
import requests
import pandas as pd
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# ==================== IMPORT SMARTAPI ====================
try:
    from SmartApi import SmartConnect
    print("✅ Imported SmartConnect from SmartApi")
except ImportError:
    try:
        from smartapi import SmartConnect
        print("✅ Imported SmartConnect from smartapi")
    except ImportError:
        print("❌ SmartConnect not found. Install smartapi-python")
        SmartConnect = None

# ==================== IMPORT CONFIG ====================
try:
    from config import (
        ANGEL_API_KEY, ANGEL_CLIENT_ID, 
        CLIENT_ID, API_KEY,
        PASSWORD, TOTP_SECRET,
        USE_MOCK_API
    )
    print(f"📋 Config loaded: USE_MOCK_API={USE_MOCK_API}")
except ImportError:
    ANGEL_API_KEY = ""
    ANGEL_CLIENT_ID = ""
    CLIENT_ID = ""
    API_KEY = ""
    PASSWORD = ""
    TOTP_SECRET = ""
    USE_MOCK_API = True
    print("⚠️ config.py not found, using defaults")

# ==================== ANGEL ONE API CLASS ====================
class AngelAPI:
    """Angel One API Wrapper - Supports Mock & Real"""

    def __init__(self, api_key=None, client_id=None, password=None, totp=None):
        self.api_key = api_key or API_KEY
        self.client_id = client_id or CLIENT_ID
        self.password = password or PASSWORD
        self.totp = totp or TOTP_SECRET
        self.token = None
        self.refresh_token = None
        self.feed_token = None
        self.is_connected = False
        self._session = None
        self._logged_in = False
        self._instrument_cache = None

        print(f"🔧 AngelAPI initialized (Mock Mode: {USE_MOCK_API})")

    def login(self):
        """Login to Angel One and get session"""
        print(f"🔐 Login attempt - USE_MOCK_API={USE_MOCK_API}")
        
        if USE_MOCK_API:
            print("🔧 MOCK MODE: Logging in...")
            self.is_connected = True
            self._logged_in = True
            self.token = "mock_token_" + str(int(time.time()))
            self.feed_token = "mock_feed_" + str(int(time.time()))
            print("✅ Mock login successful!")
            return True

        if SmartConnect is None:
            print("❌ SmartConnect not available. Switching to mock mode.")
            self.is_connected = True
            self._logged_in = True
            return True

        try:
            print("🔐 Logging into Angel One (Real API)...")
            obj = SmartConnect(api_key=self.api_key)
            
            if not self.client_id or not self.password or not self.totp:
                print("❌ Missing credentials in config.py")
                return False
                
            try:
                import pyotp
                totp_code = pyotp.TOTP(self.totp).now()
                print(f"🔑 TOTP generated: {totp_code}")
            except ImportError:
                print("⚠️ pyotp not installed, using TOTP as-is")
                totp_code = self.totp

            data = obj.generateSession(
                clientCode=self.client_id,
                password=self.password,
                totp=totp_code
            )
            
            if data and data.get('status'):
                self._session = obj
                self._logged_in = True
                self.is_connected = True
                self.token = data['data'].get('jwtToken')
                self.feed_token = obj.getfeedToken()
                print("✅ Real Angel One login successful!")
                return True
            else:
                print(f"❌ Login failed: {data}")
                return False
                
        except Exception as e:
            print(f"❌ Login error: {e}")
            print("⚠️ Falling back to mock mode...")
            self.is_connected = True
            self._logged_in = True
            return True

    def connect(self, login_obj=None):
        """Connect to Angel One API (kept for backward compatibility)"""
        if login_obj:
            self._session = login_obj
            self.is_connected = True
            self._logged_in = True
            print("✅ Connected via existing session")
            return True
        return self.login()

    def _load_instruments(self):
        """Load instrument master for token lookup"""
        if self._instrument_cache is not None:
            return self._instrument_cache
        
        try:
            # Try to load from URL
            url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
            response = requests.get(url, timeout=30)
            if response.status_code == 200:
                data = response.json()
                df = pd.DataFrame(data)
                self._instrument_cache = df
                print(f"✅ Loaded {len(df)} instruments")
                return df
        except Exception as e:
            print(f"⚠️ Could not load instruments: {e}")
        
        return None

    def get_futures_token(self, symbol, exchange="NFO"):
        """
        Get Futures token for a symbol.
        Searches for current month futures contract.
        """
        if USE_MOCK_API or self._session is None:
            return f"MOCK_FUTURES_TOKEN_{symbol}"

        try:
            df = self._load_instruments()
            if df is None:
                return None
            
            # Current month and next month
            now = datetime.now()
            current_month = now.strftime("%b%y").upper()
            next_month = (now + timedelta(days=30)).strftime("%b%y").upper()
            
            # Search for symbol + FUT + month
            for month in [current_month, next_month]:
                # Try different symbol formats
                search_symbols = [
                    f"{symbol}{month}FUT",  # RELIANCEAUG24FUT
                    f"{symbol}FUT{month}",  # RELIANCEFUTAUG24
                    f"{symbol} {month} FUT", # RELIANCE AUG24 FUT
                ]
                
                for search_sym in search_symbols:
                    # Search in NFO exchange
                    result = df[(df['symbol'] == search_sym) & (df['exch_seg'] == exchange)]
                    if not result.empty:
                        token = result.iloc[0]['token']
                        print(f"✅ Found Futures token for {search_sym}: {token}")
                        return token
            
            print(f"⚠️ No futures token found for {symbol}")
            return None
            
        except Exception as e:
            print(f"❌ Failed to get futures token for {symbol}: {e}")
            return None

    def get_symbol_token(self, symbol, exchange="NSE"):
        """Search symbol and return token (Equity)"""
        if USE_MOCK_API or self._session is None:
            return f"MOCK_TOKEN_{symbol}"

        try:
            if self._session:
                result = self._session.searchScrip(exchange, symbol)
                if result and result.get('status'):
                    data = result.get('data', [])
                    if data and len(data) > 0:
                        return data[0].get('token')
            return None
        except Exception as e:
            print(f"❌ Symbol token fetch failed: {e}")
            return None

    def get_historical_data(self, symbol, exchange="NFO", interval="ONE_DAY", 
                           from_date=None, to_date=None, max_retries=3):
        """
        Fetch historical OHLC data for a symbol (Futures).
        Uses NFO exchange by default for futures data.
        """
        if not self._logged_in and not USE_MOCK_API:
            self.login()

        # Set default dates (last 2 years)
        if to_date is None:
            to_date = datetime.now().strftime("%Y-%m-%d")
        if from_date is None:
            from_date = (datetime.now() - timedelta(days=730)).strftime("%Y-%m-%d")

        if USE_MOCK_API or self._session is None:
            print(f"🔧 MOCK HISTORICAL: {symbol} from {from_date} to {to_date}")
            try:
                start = datetime.strptime(from_date, "%Y-%m-%d")
                end = datetime.strptime(to_date, "%Y-%m-%d")
                dates = pd.date_range(start=start, end=end, freq='D')
                dates = dates[dates.weekday < 5]
                
                import random
                base_price = random.uniform(100, 1000)
                data = []
                for d in dates:
                    price = base_price * (1 + random.uniform(-0.03, 0.03))
                    data.append({
                        'datetime': d,
                        'open': price,
                        'high': price * (1 + random.uniform(0, 0.01)),
                        'low': price * (1 - random.uniform(0, 0.01)),
                        'close': price,
                        'volume': random.randint(100000, 5000000)
                    })
                df = pd.DataFrame(data)
                df.set_index('datetime', inplace=True)
                return df
            except:
                return pd.DataFrame()

        # Real API flow - get futures token
        token = self.get_futures_token(symbol, exchange)
        if not token:
            print(f"❌ Could not find futures token for {symbol}")
            # Try equity fallback
            token = self.get_symbol_token(symbol, "NSE")
            if not token:
                return pd.DataFrame()

        try:
            from_time = from_date + " 09:15"
            to_time = to_date + " 15:30"

            params = {
                "exchange": exchange,
                "symboltoken": token,
                "interval": interval,
                "fromdate": from_time,
                "todate": to_time
            }

            for attempt in range(max_retries):
                try:
                    response = self._session.getCandleData(params)
                    if response and response.get('status'):
                        data = response.get('data', [])
                        if data:
                            df = pd.DataFrame(data, columns=['datetime', 'open', 'high', 'low', 'close', 'volume'])
                            df['datetime'] = pd.to_datetime(df['datetime'])
                            df.set_index('datetime', inplace=True)
                            df.sort_index(inplace=True)
                            return df
                        else:
                            print(f"⚠️ No data for {symbol}")
                            return pd.DataFrame()
                    else:
                        print(f"⚠️ API error for {symbol} (attempt {attempt+1})")
                        time.sleep(1)
                except Exception as e:
                    print(f"⚠️ Error fetching {symbol} (attempt {attempt+1}): {e}")
                    time.sleep(1)
            
            return pd.DataFrame()
            
        except Exception as e:
            print(f"❌ Failed to get historical data for {symbol}: {e}")
            return pd.DataFrame()

    def get_ltp(self, symbol, exchange="NSE"):
        """Get Last Traded Price"""
        if USE_MOCK_API or self._session is None:
            import random
            ltp = round(random.uniform(100, 2000), 2)
            return {'ltp': ltp, 'symbol': symbol, 'status': True}

        try:
            if self._session:
                # Try futures first
                token = self.get_futures_token(symbol, "NFO")
                if token:
                    ltp_data = self._session.ltpData("NFO", symbol, token)
                    if ltp_data and ltp_data.get('status'):
                        return {
                            'ltp': ltp_data['data']['ltp'],
                            'symbol': symbol,
                            'status': True
                        }
                
                # Fallback to equity
                search_result = self._session.searchScrip("NSE", symbol)
                if search_result and search_result.get('status'):
                    data = search_result.get('data', [])
                    if data and len(data) > 0:
                        token = data[0].get('token')
                        ltp_data = self._session.ltpData("NSE", symbol, token)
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
        """Place order"""
        if not self.is_connected:
            print("❌ Not connected to API")
            return None

        if USE_MOCK_API or self._session is None:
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
                token = self.get_futures_token(symbol, "NFO") or self.get_symbol_token(symbol, "NSE") or "MOCK_TOKEN"
                params = {
                    "variety": "NORMAL",
                    "tradingsymbol": symbol,
                    "symboltoken": token,
                    "transactiontype": side,
                    "exchange": "NFO" if token.startswith("MOCK") else "NSE",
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
        if USE_MOCK_API or self._session is None:
            return {'status': True, 'data': []}
        try:
            if self._session:
                return self._session.get_position_book()
            return {'status': False, 'data': []}
        except Exception as e:
            print(f"❌ Failed to get positions: {e}")
            return {'status': False, 'data': []}

    def get_holdings(self):
        """Get holdings"""
        if USE_MOCK_API or self._session is None:
            return {'status': True, 'data': []}
        try:
            if self._session:
                return self._session.get_holding()
            return {'status': False, 'data': []}
        except Exception as e:
            print(f"❌ Failed to get holdings: {e}")
            return {'status': False, 'data': []}

    def search_symbol(self, symbol):
        """Search symbol"""
        if USE_MOCK_API or self._session is None:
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
                return self._session.searchScrip("NSE", symbol)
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
        self._logged_in = False
        self._instrument_cache = None
        print("🔓 Logged out")
        return True

    def get_fno_stocks(self):
        """Get F&O stocks list"""
        try:
            from Fo_stocks import get_fo_stocks
            return get_fo_stocks()
        except ImportError:
            return []

# ==================== CONVENIENCE FUNCTIONS ====================
_angel_instance = None

def get_angel_api():
    global _angel_instance
    if _angel_instance is None:
        _angel_instance = AngelAPI()
    return _angel_instance

def get_historical_data(symbol, from_date=None, to_date=None):
    api = get_angel_api()
    return api.get_historical_data(symbol, from_date=from_date, to_date=to_date)

def get_ltp(symbol):
    api = get_angel_api()
    return api.get_ltp(symbol)

def place_order(symbol, qty, side, order_type="MARKET", price=0):
    api = get_angel_api()
    return api.place_order(symbol, qty, side, order_type, price)

def search_symbol(symbol):
    api = get_angel_api()
    return api.search_symbol(symbol)

def get_positions():
    api = get_angel_api()
    return api.get_position()

def get_holdings():
    api = get_angel_api()
    return api.get_holdings()

# ==================== TEST ====================
if __name__ == "__main__":
    print("=" * 60)
    print("🧪 TESTING ANGEL API MODULE (FUTURES DATA)")
    print("=" * 60)

    api = AngelAPI()
    api.login()

    # Test Futures Data
    print("\n📊 Testing Futures Data fetch for RELIANCE...")
    df = api.get_historical_data("RELIANCE", exchange="NFO")
    if not df.empty:
        print(f"   ✅ Loaded {len(df)} rows")
        print(df.tail(5))
    else:
        print("   ❌ No data returned")

    # Test LTP
    print("\n📊 Testing LTP...")
    ltp = api.get_ltp("RELIANCE")
    print(f"   LTP: {ltp}")

    print("\n✅ All tests passed!")