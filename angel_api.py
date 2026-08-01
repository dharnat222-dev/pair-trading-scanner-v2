import pandas as pd
import os
import time
import requests
import json
import pickle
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
        self.auth_token = None
        self.refresh_token = None
        self.feed_token = None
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
                data = response.get('data', {})
                self.auth_token = data.get('jwtToken')
                self.refresh_token = data.get('refreshToken')
                self.feed_token = data.get('feedToken')
                print(f"🔑 Auth Token: {self.auth_token[:20]}... (truncated)", flush=True)
                print("✅ Login successful", flush=True)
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
            with open(self.cache_file, 'wb') as f:
                pickle.dump({'token_map': token_map, 'expiry_map': expiry_map}, f)
            print(f"✅ Built token map: {len(token_map)} symbols", flush=True)
        except Exception as e:
            print(f"❌ Instrument download error: {e}", flush=True)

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
        
        # ========== 1) Try SDK getCandleData (pass a single dict) ==========
        if hasattr(self.obj, 'getCandleData'):
            historic_params = {
                "exchange": exchange,
                "symboltoken": token,
                "interval": interval,
                "fromdate": from_date,
                "todate": to_date
            }
            for attempt in range(max_retries):
                try:
                    print(f"📊 {symbol} (token={token}) via SDK...", flush=True)
                    data = self.obj.getCandleData(historic_params)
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
                            print(f"✅ {symbol}: {len(df)} rows (SDK)", flush=True)
                            return df
                        else:
                            print(f"⚠️ {symbol}: Empty data (SDK)", flush=True)
                            return pd.DataFrame()
                    else:
                        print(f"⚠️ {symbol}: SDK returned no data", flush=True)
                        return pd.DataFrame()
                except Exception as e:
                    error_msg = str(e).lower()
                    if 'rate' in error_msg or 'access' in error_msg:
                        print(f"⚠️ Rate limit, retry {attempt+1}/{max_retries}...", flush=True)
                        time.sleep(1 + attempt * 0.5)
                        continue
                    else:
                        print(f"❌ SDK error for {symbol}: {e}", flush=True)
                        # If SDK fails, try REST fallback
                        break
            # If SDK fails, fallback to REST
            print(f"⚠️ SDK failed, using REST fallback for {symbol}", flush=True)
        # ========== 2) REST fallback ==========
        url = "https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getCandleData"
        headers = {
            "Authorization": f"Bearer {self.auth_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-PrivateKey": self.api_key,
            "X-SourceID": "WEB",
            "X-ClientLocalIP": "127.0.0.1",
            "X-ClientPublicIP": "127.0.0.1",
            "X-MACAddress": "00:00:00:00:00:00",
            "X-UserType": "USER",
            "X-ClientCode": self.client_id,   # <-- IMPORTANT!
            "X-FeedToken": self.feed_token or ""
        }
        payload = {
            "exchange": exchange,
            "symboltoken": token,
            "interval": interval,
            "fromdate": from_date,
            "todate": to_date
        }
        for attempt in range(max_retries):
            try:
                print(f"📊 {symbol} (token={token}) via REST...", flush=True)
                resp = requests.post(url, headers=headers, json=payload, timeout=15)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get('status') and 'data' in data:
                        df = pd.DataFrame(data['data'])
                        if not df.empty:
                            if 'datetime' in df.columns:
                                df['datetime'] = pd.to_datetime(df['datetime'])
                                df.set_index('datetime', inplace=True)
                            elif 'time' in df.columns:
                                df['time'] = pd.to_datetime(df['time'])
                                df.set_index('time', inplace=True)
                            rename_map = {
                                'open': 'open', 'high': 'high', 
                                'low': 'low', 'close': 'close', 
                                'volume': 'volume'
                            }
                            rename_existing = {k: v for k, v in rename_map.items() if k in df.columns}
                            if rename_existing:
                                df.rename(columns=rename_existing, inplace=True)
                            print(f"✅ {symbol}: {len(df)} rows (REST)", flush=True)
                            return df
                        else:
                            print(f"⚠️ {symbol}: Empty data (REST)", flush=True)
                            return pd.DataFrame()
                    else:
                        print(f"⚠️ {symbol}: API error - {data.get('message', 'Unknown')}", flush=True)
                        return pd.DataFrame()
                elif resp.status_code == 429 or 'rate' in resp.text.lower():
                    print(f"⚠️ Rate limit, retry {attempt+1}/{max_retries}...", flush=True)
                    time.sleep(1 + attempt * 0.5)
                    continue
                elif resp.status_code == 401:
                    print("⚠️ Token expired, re-logging...", flush=True)
                    self.is_login = False
                    self.login()
                    headers["Authorization"] = f"Bearer {self.auth_token}"
                    continue
                else:
                    print(f"⚠️ {symbol}: HTTP {resp.status_code}", flush=True)
                    print(f"    Response: {resp.text[:200]}", flush=True)
                    return pd.DataFrame()
            except Exception as e:
                print(f"❌ {symbol}: {str(e)[:80]}", flush=True)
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