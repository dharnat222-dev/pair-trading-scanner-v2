import pandas as pd
import os
import time
import requests
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

print("🔧 [angel_api] Importing SmartConnect...")
try:
    from SmartApi import SmartConnect
    print("✅ [angel_api] SmartConnect imported successfully")
except ImportError:
    print("❌ [angel_api] SmartConnect not found. Please install: pip install SmartApi")
    SmartConnect = None

class AngelAPI:
    def __init__(self):
        print("🔧 [angel_api] __init__ START")
        
        if SmartConnect is None:
            raise ImportError("SmartConnect not available")
        
        print("🔧 [angel_api] Reading environment variables...")
        self.api_key = os.getenv('ANGEL_API_KEY')
        self.client_id = os.getenv('ANGEL_CLIENT_ID')
        self.password = os.getenv('ANGEL_PASSWORD')
        self.totp_secret = os.getenv('ANGEL_TOTP_SECRET')
        
        print(f"🔑 [angel_api] API_KEY = {'OK' if self.api_key else 'MISSING'}")
        print(f"🔑 [angel_api] CLIENT_ID = {'OK' if self.client_id else 'MISSING'}")
        print(f"🔑 [angel_api] PASSWORD = {'OK' if self.password else 'MISSING'}")
        print(f"🔑 [angel_api] TOTP = {'OK' if self.totp_secret else 'MISSING'}")
        
        if not self.api_key:
            raise ValueError("ANGEL_API_KEY missing")
        if not self.client_id:
            raise ValueError("ANGEL_CLIENT_ID missing")
        if not self.password:
            raise ValueError("ANGEL_PASSWORD missing")
        if not self.totp_secret:
            print("⚠️ [angel_api] ANGEL_TOTP_SECRET missing - 2FA may fail")
        
        print("🔧 [angel_api] Creating SmartConnect instance...")
        self.obj = SmartConnect(api_key=self.api_key)
        self.is_login = False
        self.token_map = None
        self.expiry_map = None
        self.cache_file = "instrument_cache.pkl"
        
        print("✅ [angel_api] __init__ COMPLETE")

    def login(self):
        print("🔐 [angel_api] login() START")
        if self.is_login:
            print("✅ [angel_api] Already logged in")
            return True
        
        try:
            print("🔐 [angel_api] Generating TOTP...")
            totp_value = None
            if self.totp_secret:
                try:
                    import pyotp
                    totp_value = pyotp.TOTP(self.totp_secret).now()
                    print(f"🔑 [angel_api] TOTP generated: {totp_value}")
                except Exception as e:
                    print(f"⚠️ [angel_api] TOTP generation failed: {e}")
            else:
                print("⚠️ [angel_api] No TOTP secret, trying without 2FA")
            
            print("🔐 [angel_api] Calling generateSession...")
            response = self.obj.generateSession(
                clientCode=self.client_id,
                password=self.password,
                totp=totp_value
            )
            print(f"🔐 [angel_api] generateSession response status: {response.get('status')}")
            
            if response.get('status'):
                self.is_login = True
                print("✅ [angel_api] Login successful")
                # Do NOT load instrument master here; it will be loaded lazily.
                return True
            else:
                print(f"❌ [angel_api] Login failed: {response}")
                return False
                
        except Exception as e:
            print(f"❌ [angel_api] Login exception: {e}")
            return False

    def _build_token_dictionary(self):
        """Build token dictionary lazily (only when needed)"""
        print("📥 [angel_api] _build_token_dictionary() START")
        
        # Try cache first
        if os.path.exists(self.cache_file):
            try:
                import pickle
                with open(self.cache_file, 'rb') as f:
                    data = pickle.load(f)
                    self.token_map = data['token_map']
                    self.expiry_map = data['expiry_map']
                print(f"✅ [angel_api] Token dictionary loaded from cache: {len(self.token_map)} symbols")
                return
            except Exception as e:
                print(f"⚠️ [angel_api] Cache load failed: {e}")
        
        # Build from API (this may take time)
        print("📥 [angel_api] Downloading instrument master from Angel One...")
        try:
            if hasattr(self.obj, 'get_instrument_list'):
                df = self.obj.get_instrument_list(exchange="NFO")
            else:
                url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
                resp = requests.get(url, timeout=30)
                data = resp.json()
                df = pd.DataFrame(data)
            
            if df is None or df.empty:
                print("❌ [angel_api] Failed to get instrument master")
                return
            
            # Filter for NFO Futures
            futures_df = df[(df['exch_seg'] == 'NFO') & (df['instrumenttype'] == 'FUTSTK')].copy()
            print(f"📊 [angel_api] Found {len(futures_df)} futures stocks")
            
            token_map = {}
            expiry_map = {}
            for _, row in futures_df.iterrows():
                symbol = row.get('name', row.get('symbol'))
                token = row.get('token')
                expiry = row.get('expiry')
                if symbol and token:
                    token_map[symbol] = token
                    if expiry:
                        expiry_map[symbol] = expiry
            
            self.token_map = token_map
            self.expiry_map = expiry_map
            
            # Save cache
            try:
                import pickle
                with open(self.cache_file, 'wb') as f:
                    pickle.dump({'token_map': token_map, 'expiry_map': expiry_map}, f)
                print(f"✅ [angel_api] Token dictionary built and cached: {len(token_map)} symbols")
            except Exception as e:
                print(f"⚠️ [angel_api] Could not save cache: {e}")
            
        except Exception as e:
            print(f"❌ [angel_api] Error building token dictionary: {e}")

    def get_historical_data(self, symbol, exchange="NFO", interval="ONE_DAY", 
                            from_date=None, to_date=None, max_retries=1):
        print(f"📊 [angel_api] get_historical_data() for {symbol} START")
        
        if not self.is_login:
            print("🔐 [angel_api] Not logged in, logging in now...")
            if not self.login():
                print("❌ [angel_api] Login failed")
                return pd.DataFrame()
        
        if self.token_map is None:
            print("📥 [angel_api] Token map not loaded, building now...")
            self._build_token_dictionary()
            if self.token_map is None:
                print("❌ [angel_api] Token map still None")
                return pd.DataFrame()
        
        token = self.token_map.get(symbol)
        if token is None:
            print(f"⚠️ [angel_api] {symbol}: Token not found")
            return pd.DataFrame()
        
        if from_date is None:
            from_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
        if to_date is None:
            to_date = datetime.now().strftime("%Y-%m-%d")
        
        for attempt in range(max_retries):
            try:
                print(f"📊 [angel_api] Fetching {symbol} (token={token})...")
                params = {
                    'exchange': exchange,
                    'symboltoken': token,
                    'fromdate': from_date,
                    'todate': to_date,
                    'interval': interval
                }
                if hasattr(self.obj, 'getHistoricalData'):
                    data = self.obj.getHistoricalData(**params)
                else:
                    print(f"⚠️ [angel_api] getHistoricalData method not found")
                    return pd.DataFrame()
                
                if data and 'data' in data:
                    df = pd.DataFrame(data['data'])
                    if not df.empty:
                        df['datetime'] = pd.to_datetime(df['datetime'])
                        df.set_index('datetime', inplace=True)
                        # Standardize columns
                        rename_map = {
                            'open': 'open', 'high': 'high', 
                            'low': 'low', 'close': 'close', 
                            'volume': 'volume'
                        }
                        rename_existing = {k: v for k, v in rename_map.items() if k in df.columns}
                        if rename_existing:
                            df.rename(columns=rename_existing, inplace=True)
                        print(f"✅ [angel_api] {symbol}: {len(df)} rows fetched")
                        return df
                print(f"⚠️ [angel_api] {symbol}: No data returned")
                return pd.DataFrame()
            except Exception as e:
                print(f"⚠️ [angel_api] Attempt {attempt+1} error for {symbol}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(0.5)
                    continue
                return pd.DataFrame()
        return pd.DataFrame()

    def logout(self):
        try:
            if self.obj:
                self.obj.logout()
            self.is_login = False
            print("✅ [angel_api] Logged out")
        except:
            pass