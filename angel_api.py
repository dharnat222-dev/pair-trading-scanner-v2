import pandas as pd
import numpy as np
import os
import time
import requests
import json
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

try:
    from SmartApi import SmartConnect
    print("✅ Imported SmartConnect from SmartApi")
except ImportError:
    print("❌ SmartConnect not found. Please install: pip install SmartApi")
    SmartConnect = None

class AngelAPI:
    def __init__(self):
        if SmartConnect is None:
            raise ImportError("SmartConnect not available. Install SmartApi")
        
        self.api_key = os.getenv('ANGEL_API_KEY')
        self.client_id = os.getenv('ANGEL_CLIENT_ID')
        self.password = os.getenv('ANGEL_PASSWORD')
        self.totp_secret = os.getenv('ANGEL_TOTP_SECRET')
        
        # ======== DEBUG PRINTS ========
        print(f"🔑 API_KEY = {'OK' if self.api_key else 'MISSING'}", flush=True)
        print(f"🔑 CLIENT_ID = {'OK' if self.client_id else 'MISSING'}", flush=True)
        print(f"🔑 PASSWORD = {'OK' if self.password else 'MISSING'}", flush=True)
        print(f"🔑 TOTP = {'OK' if self.totp_secret else 'MISSING'}", flush=True)
        
        # Validate credentials individually
        if not self.api_key:
            raise ValueError("ANGEL_API_KEY missing")
        if not self.client_id:
            raise ValueError("ANGEL_CLIENT_ID missing")
        if not self.password:
            raise ValueError("ANGEL_PASSWORD missing")
        if not self.totp_secret:
            print("⚠️ ANGEL_TOTP_SECRET missing - 2FA may fail")
        
        self.obj = SmartConnect(api_key=self.api_key)
        self.is_login = False
        self.token_map = None
        self.expiry_map = None
        self.cache_file = "instrument_cache.pkl"
        print("🔧 AngelAPI initialized (V18 - Optimized)")

    def login(self):
        if self.is_login:
            return True
        
        try:
            print("🔐 Logging into Angel One...")
            
            # Generate TOTP
            totp_value = None
            if self.totp_secret:
                try:
                    import pyotp
                    totp_value = pyotp.TOTP(self.totp_secret).now()
                    print(f"🔑 TOTP generated: {totp_value}")
                except Exception as e:
                    print(f"⚠️ TOTP generation failed: {e}")
            
            # Login
            response = self.obj.generateSession(
                clientCode=self.client_id,
                password=self.password,
                totp=totp_value
            )
            
            if response.get('status'):
                self.is_login = True
                print("✅ Angel One login successful")
                self._build_token_dictionary()
                return True
            else:
                print(f"❌ Login failed: {response}")
                return False
                
        except Exception as e:
            print(f"❌ Login exception: {e}")
            return False

    def _build_token_dictionary(self):
        print("📥 Building token dictionary...")
        
        # Try cache
        if os.path.exists(self.cache_file):
            try:
                import pickle
                with open(self.cache_file, 'rb') as f:
                    data = pickle.load(f)
                    self.token_map = data['token_map']
                    self.expiry_map = data['expiry_map']
                print(f"✅ Token dictionary loaded from cache: {len(self.token_map)} symbols")
                return
            except Exception as e:
                print(f"⚠️ Cache load failed: {e}")
        
        # Build from API
        try:
            if hasattr(self.obj, 'get_instrument_list'):
                df = self.obj.get_instrument_list(exchange="NFO")
            else:
                url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
                resp = requests.get(url, timeout=30)
                data = resp.json()
                df = pd.DataFrame(data)
            
            if df is None or df.empty:
                print("❌ Failed to get instrument master")
                return
            
            futures_df = df[(df['exch_seg'] == 'NFO') & (df['instrumenttype'] == 'FUTSTK')].copy()
            print(f"📊 Futures stocks: {len(futures_df)}")
            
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
            
            import pickle
            with open(self.cache_file, 'wb') as f:
                pickle.dump({'token_map': token_map, 'expiry_map': expiry_map}, f)
            print(f"✅ Token dictionary built: {len(token_map)} symbols")
            
        except Exception as e:
            print(f"❌ Error building token dictionary: {e}")

    def get_historical_data(self, symbol, exchange="NFO", interval="ONE_DAY", 
                            from_date=None, to_date=None, max_retries=1):
        if not self.is_login:
            if not self.login():
                return pd.DataFrame()
        
        if self.token_map is None:
            self._build_token_dictionary()
            if self.token_map is None:
                return pd.DataFrame()
        
        token = self.token_map.get(symbol)
        if token is None:
            print(f"⚠️ {symbol}: Token not found")
            return pd.DataFrame()
        
        if from_date is None:
            from_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
        if to_date is None:
            to_date = datetime.now().strftime("%Y-%m-%d")
        
        for attempt in range(max_retries):
            try:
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
                    print(f"⚠️ getHistoricalData method not found")
                    return pd.DataFrame()
                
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
                        return df
                return pd.DataFrame()
            except Exception as e:
                if attempt < max_retries - 1:
                    continue
                print(f"⚠️ get_historical_data error for {symbol}: {e}")
                return pd.DataFrame()
        return pd.DataFrame()

    def logout(self):
        try:
            if self.obj:
                self.obj.logout()
            self.is_login = False
            print("✅ Logged out")
        except:
            pass