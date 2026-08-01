import pandas as pd
import os
import time
import requests
import json
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

print("🔧 [angel_api] Importing SmartConnect...", flush=True)
try:
    from SmartApi import SmartConnect
    print("✅ [angel_api] SmartConnect imported successfully", flush=True)
except ImportError:
    print("❌ [angel_api] SmartConnect not found.", flush=True)
    SmartConnect = None

class AngelAPI:
    def __init__(self):
        print("🔧 [angel_api] __init__ START", flush=True)
        if SmartConnect is None:
            raise ImportError("SmartConnect not available")
        
        self.api_key = os.getenv('ANGEL_API_KEY')
        self.client_id = os.getenv('ANGEL_CLIENT_ID')
        self.password = os.getenv('ANGEL_PASSWORD')
        self.totp_secret = os.getenv('ANGEL_TOTP_SECRET')
        
        print(f"🔑 API_KEY = {'OK' if self.api_key else 'MISSING'}", flush=True)
        print(f"🔑 CLIENT_ID = {'OK' if self.client_id else 'MISSING'}", flush=True)
        print(f"🔑 PASSWORD = {'OK' if self.password else 'MISSING'}", flush=True)
        print(f"🔑 TOTP = {'OK' if self.totp_secret else 'MISSING'}", flush=True)
        
        if not self.api_key or not self.client_id or not self.password:
            raise ValueError("Missing credentials")
        
        self.obj = SmartConnect(api_key=self.api_key)
        self.is_login = False
        self.token_map = None
        self.expiry_map = None
        self.cache_file = "instrument_cache.pkl"
        self._historical_method = None
        self.auth_token = None
        self.feed_token = None
        self.refresh_token = None
        print("✅ [angel_api] __init__ COMPLETE", flush=True)

    def login(self):
        if self.is_login:
            return True
        try:
            totp_value = None
            if self.totp_secret:
                try:
                    import pyotp
                    totp_value = pyotp.TOTP(self.totp_secret).now()
                    print(f"🔑 TOTP: {totp_value}", flush=True)
                except Exception as e:
                    print(f"⚠️ TOTP error: {e}", flush=True)
            
            response = self.obj.generateSession(
                clientCode=self.client_id,
                password=self.password,
                totp=totp_value
            )
            if response.get('status'):
                self.is_login = True
                # Store tokens for REST fallback
                self.auth_token = response.get('data', {}).get('jwtToken')
                self.refresh_token = response.get('data', {}).get('refreshToken')
                self.feed_token = response.get('data', {}).get('feedToken')
                print("✅ Login successful", flush=True)
                # Build token map after login
                self._build_token_dictionary()
                return True
            else:
                print(f"❌ Login failed: {response}", flush=True)
                return False
        except Exception as e:
            print(f"❌ Login exception: {e}", flush=True)
            return False

    def _build_token_dictionary(self):
        if os.path.exists(self.cache_file):
            try:
                import pickle
                with open(self.cache_file, 'rb') as f:
                    data = pickle.load(f)
                    self.token_map = data['token_map']
                    self.expiry_map = data['expiry_map']
                print(f"✅ Loaded {len(self.token_map)} symbols from cache", flush=True)
                return
            except:
                pass
        
        try:
            if hasattr(self.obj, 'get_instrument_list'):
                df = self.obj.get_instrument_list(exchange="NFO")
            else:
                url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
                resp = requests.get(url, timeout=30)
                data = resp.json()
                df = pd.DataFrame(data)
            if df is None or df.empty:
                return
            futures = df[(df['exch_seg'] == 'NFO') & (df['instrumenttype'] == 'FUTSTK')].copy()
            token_map = {}
            expiry_map = {}
            for _, row in futures.iterrows():
                symbol = row.get('name', row.get('symbol'))
                token = row.get('token')
                expiry = row.get('expiry')
                if symbol and token:
                    token_map[symbol] = token
                    if expiry:
                        expiry_map[symbol] = expiry
            self.token_map = token_map
            self.expiry_map = expiry_map
            import pickle
            with open(self.cache_file, 'wb') as f:
                pickle.dump({'token_map': token_map, 'expiry_map': expiry_map}, f)
            print(f"✅ Built token map: {len(token_map)} symbols", flush=True)
        except Exception as e:
            print(f"❌ Instrument download error: {e}", flush=True)

    def _call_historical_sdk(self, params):
        """Try SDK methods with various argument orders."""
        if self._historical_method is None:
            if hasattr(self.obj, 'getCandleData'):
                self._historical_method = 'getCandleData'
            elif hasattr(self.obj, 'getHistoricalData'):
                self._historical_method = 'getHistoricalData'
            else:
                print("❌ No candle/historical method found!", flush=True)
                return None
        
        method = getattr(self.obj, self._historical_method)
        
        # For getCandleData, try multiple positional orders.
        if self._historical_method == 'getCandleData':
            # Attempt to get method signature if possible
            try:
                import inspect
                sig = inspect.signature(method)
                print(f"ℹ️ getCandleData signature: {sig}", flush=True)
            except:
                pass
            
            # Common orders to try
            orders = [
                (params['exchange'], params['symboltoken'], params['interval'], params['fromdate'], params['todate']),
                (params['exchange'], params['symboltoken'], params['fromdate'], params['todate'], params['interval']),
                (params['symboltoken'], params['exchange'], params['interval'], params['fromdate'], params['todate']),
                (params['symboltoken'], params['exchange'], params['fromdate'], params['todate'], params['interval']),
                (params['symboltoken'], params['interval'], params['fromdate'], params['todate']),  # without exchange
            ]
            for args in orders:
                try:
                    result = method(*args)
                    if result and 'data' in result:
                        return result
                except TypeError as e:
                    continue
                except Exception as e:
                    # If it fails with other error, break out and try REST fallback
                    print(f"⚠️ SDK call failed with: {e}", flush=True)
                    break
            # If all fail, fallback to REST
            print("⚠️ All SDK attempts failed, using REST fallback", flush=True)
            return self._call_historical_rest(params)
        
        elif self._historical_method == 'getHistoricalData':
            try:
                return method(**params)
            except Exception as e:
                print(f"⚠️ getHistoricalData failed: {e}", flush=True)
                return None
        return None

    def _call_historical_rest(self, params):
        """Fallback: use direct REST API endpoint."""
        if not self.auth_token:
            print("❌ No auth token for REST call", flush=True)
            return None
        url = "https://apiconnect.angelbroking.com/rest/secure/angelbroking/historical/v1/getCandleData"
        headers = {
            "Authorization": f"Bearer {self.auth_token}",
            "X-ClientCode": self.client_id,
            "X-FeedToken": self.feed_token or "",
            "X-Source": "WEB",
            "X-UserType": "USER",
            "Content-Type": "application/json"
        }
        payload = {
            "exchange": params['exchange'],
            "symboltoken": params['symboltoken'],
            "interval": params['interval'],
            "fromdate": params['fromdate'],
            "todate": params['todate']
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                if data.get('status'):
                    return data
                else:
                    print(f"⚠️ REST error: {data.get('message')}", flush=True)
            else:
                print(f"⚠️ REST HTTP {resp.status_code}", flush=True)
            return None
        except Exception as e:
            print(f"⚠️ REST exception: {e}", flush=True)
            return None

    def get_historical_data(self, symbol, exchange="NFO", interval="ONE_DAY", 
                            from_date=None, to_date=None, max_retries=2):
        if not self.is_login:
            if not self.login():
                return pd.DataFrame()
        if self.token_map is None:
            self._build_token_dictionary()
            if self.token_map is None:
                return pd.DataFrame()
        
        token = self.token_map.get(symbol)
        if token is None:
            print(f"⚠️ {symbol}: Token not found", flush=True)
            return pd.DataFrame()
        
        if from_date is None:
            from_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
        if to_date is None:
            to_date = datetime.now().strftime("%Y-%m-%d")
        
        params = {
            'exchange': exchange,
            'symboltoken': token,
            'interval': interval,
            'fromdate': from_date,
            'todate': to_date
        }
        
        for attempt in range(max_retries):
            try:
                print(f"📊 {symbol} (token={token})...", flush=True)
                data = self._call_historical_sdk(params)
                if data and 'data' in data:
                    df = pd.DataFrame(data['data'])
                    if not df.empty:
                        df['datetime'] = pd.to_datetime(df['datetime'])
                        df.set_index('datetime', inplace=True)
                        rename_map = {
                            'open': 'open', 'high': 'high', 
                            'low': 'low', 'close': 'close', 
                            'volume': 'volume'
                        }
                        rename_existing = {k: v for k, v in rename_map.items() if k in df.columns}
                        if rename_existing:
                            df.rename(columns=rename_existing, inplace=True)
                        print(f"✅ {symbol}: {len(df)} rows", flush=True)
                        return df
                print(f"⚠️ {symbol}: No data or empty", flush=True)
                return pd.DataFrame()
            except Exception as e:
                error_msg = str(e)
                if 'rate' in error_msg.lower() or 'access' in error_msg.lower():
                    print(f"⚠️ Rate limit for {symbol}, retry {attempt+1}/{max_retries}...", flush=True)
                    time.sleep(1 + attempt * 0.5)
                    continue
                else:
                    print(f"❌ {symbol}: {error_msg[:80]}", flush=True)
                    if attempt == max_retries - 1:
                        return pd.DataFrame()
                    time.sleep(0.5)
        return pd.DataFrame()

    def logout(self):
        try:
            self.obj.logout()
            self.is_login = False
            print("✅ Logged out", flush=True)
        except:
            pass