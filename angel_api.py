"""
Professional Angel One API V21 Final
- Scrip Master Cache (token_cache.json)
- Shared Login (Singleton)
- Thread-Safe Rate Limiter (0.50 sec)
- 5 Retry attempts (5-25 sec backoff)
- Incremental Cache (3-day tolerance for weekends)
"""

import os
import json
import time
import threading
import pyotp
import requests
import pandas as pd
import pathlib
from datetime import datetime, timedelta
from SmartApi import SmartConnect

# ========== CACHE DIRECTORIES ==========
CACHE_DIR = "cache"
MASTER_CACHE_FILE = "token_cache.json"
pathlib.Path(CACHE_DIR).mkdir(exist_ok=True)
# ========================================

# ========== THREAD-SAFE RATE LIMITER (1️⃣) ==========
_rate_lock = threading.Lock()
_last_request_time = 0

def _rate_limit(min_interval=0.50):
    """Thread-safe rate limiter: 0.50 sec between calls."""
    global _last_request_time
    with _rate_lock:
        now = time.time()
        elapsed = now - _last_request_time
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        _last_request_time = time.time()
# =====================================================


class AngelAPI:
    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(AngelAPI, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if AngelAPI._initialized:
            return
        AngelAPI._initialized = True

        print("🔧 [angel_api] Initializing (Singleton)...")

        self.api_key = os.getenv("ANGEL_API_KEY")
        self.client_id = os.getenv("ANGEL_CLIENT_ID")
        self.password = os.getenv("ANGEL_PASSWORD")
        self.totp_secret = os.getenv("ANGEL_TOTP_SECRET")

        self.smart = SmartConnect(api_key=self.api_key)

        self.jwt_token = None
        self.refresh_token = None
        self.feed_token = None
        self.token_map = {}
        self.cash_token_map = {}
        self.futures_token_map = {}

        self.is_login = False

        self.login()

    def login(self):
        if self.is_login:
            return True

        totp = pyotp.TOTP(self.totp_secret).now()
        print(f"🔑 TOTP: {totp}")

        data = self.smart.generateSession(
            self.client_id,
            self.password,
            totp
        )

        if not data["status"]:
            raise Exception(f"Login Failed : {data}")

        self.jwt_token = data["data"]["jwtToken"]
        self.refresh_token = data["data"]["refreshToken"]
        self.feed_token = self.smart.getfeedToken()

        self.is_login = True

        print("✅ Login Successful (Shared)")
        print(f"🔑 JWT Token: {self.jwt_token[:20]}... (length {len(self.jwt_token)})")
        print(f"🔑 Feed Token: {self.feed_token[:20]}...")

        self.build_token_map()
        return True

    def build_token_map(self):
        if os.path.exists(MASTER_CACHE_FILE):
            try:
                with open(MASTER_CACHE_FILE, 'r') as f:
                    cache_data = json.load(f)
                    self.token_map = cache_data.get('token_map', {})
                    self.cash_token_map = cache_data.get('cash_token_map', {})
                    self.futures_token_map = cache_data.get('futures_token_map', {})
                print(f"📂 Loaded Scrip Master from cache: {len(self.token_map)} symbols")
                return
            except Exception as e:
                print(f"⚠️ Cache load failed: {e}, downloading fresh...")

        print("📥 Downloading Angel Scrip Master...")
        url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

        response = requests.get(url, timeout=30)
        print(f"Status Code: {response.status_code}")

        if response.status_code != 200:
            print("❌ Failed to download Scrip Master.")
            print(response.text[:500])
            raise Exception(f"Scrip Master download failed with status {response.status_code}")

        try:
            data = response.json()
        except Exception as e:
            print(f"❌ JSON parse error: {e}")
            print(response.text[:500])
            raise

        self.token_map = {}
        self.cash_token_map = {}
        self.futures_token_map = {}

        for row in data:
            if row.get("exch_seg") == "NSE" and row.get("symbol"):
                symbol = row["symbol"].replace("-EQ", "").upper()
                self.token_map[symbol] = str(row["token"])
                self.cash_token_map[symbol] = str(row["token"])

            if row.get("exch_seg") == "NFO" and row.get("instrumenttype") == "FUTSTK":
                self.futures_token_map[row["symbol"].upper()] = {
                    "token": str(row["token"]),
                    "expiry": row["expiry"]
                }

        try:
            with open(MASTER_CACHE_FILE, 'w') as f:
                json.dump({
                    'token_map': self.token_map,
                    'cash_token_map': self.cash_token_map,
                    'futures_token_map': self.futures_token_map
                }, f)
            print(f"💾 Scrip Master cached to {MASTER_CACHE_FILE}")
        except Exception as e:
            print(f"⚠️ Could not save master cache: {e}")

        print(f"✅ Built token map: {len(self.token_map)} symbols")
        print(f"✅ Cash Tokens: {len(self.cash_token_map)}")
        print(f"✅ Futures Tokens: {len(self.futures_token_map)}")

    def get_token(self, symbol):
        symbol = symbol.replace(".NS", "").upper()
        return self.token_map.get(symbol)

    def get_current_futures(self, symbol):
        symbol = symbol.replace(".NS", "").upper()

        matches = []

        for sym, data in self.futures_token_map.items():
            if sym.startswith(symbol):
                try:
                    expiry = datetime.strptime(data["expiry"], "%d%b%Y")
                    if expiry >= datetime.now():
                        matches.append((expiry, sym, data["token"]))
                except:
                    pass

        if not matches:
            return None

        matches.sort(key=lambda x: x[0])

        expiry, fut_symbol, token = matches[0]

        print(f"✅ Current Future: {fut_symbol} ({expiry.date()})")

        return {
            "symbol": fut_symbol,
            "token": token,
            "expiry": expiry
        }

    def get_headers(self):
        return {
            "Authorization": f"Bearer {self.jwt_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-PrivateKey": self.api_key,
            "X-UserType": "USER",
            "X-SourceID": "WEB"
        }

    def _fetch_candle_data(self, params, symbol):
        result = None

        # ========== 2️⃣ RETRY: 3 → 5 ==========
        for attempt in range(5):
            # ==================================
            try:
                _rate_limit(min_interval=0.50)

                result = self.smart.getCandleData(params)

                if result and result.get("errorcode") == "AB1021":
                    wait = 5 * (attempt + 1)  # 3️⃣ 5,10,15,20,25
                    print(f"⏳ Rate Limit -> wait {wait} sec")
                    time.sleep(wait)
                    continue

                if result and result.get("status"):
                    break
                else:
                    print(f"⚠️ API returned status false: {result}")
                    time.sleep(3)
                    continue

            except Exception as e:
                error_msg = str(e)
                print(f"⚠️ Retry {attempt+1}/5 : {error_msg}")

                if (
                    "Access denied because of exceeding access rate" in error_msg
                    or "Too many requests" in error_msg
                    or "AB1021" in error_msg
                ):
                    wait = 5 * (attempt + 1)
                    print(f"⏳ Sleeping {wait} sec...")
                    time.sleep(wait)
                    continue

                time.sleep(3)

        if not result or not result.get("status"):
            print(f"❌ {symbol}: Failed after retries")
            return None

        candles = result.get("data", [])
        if not candles:
            print(f"⚠️ {symbol}: Empty data")
            return None

        df = pd.DataFrame(
            candles,
            columns=["datetime", "open", "high", "low", "close", "volume"]
        )
        df["datetime"] = pd.to_datetime(df["datetime"])
        df.set_index("datetime", inplace=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = pd.to_numeric(df[col])
        return df

    # ==================== FINAL FIX: FUTURES ONLY + EXACT DATE CACHE CHECK ====================
    def get_historical_data(self, symbol, interval="ONE_DAY", days=365):
        # 1. ફ્યુચર્સ કોન્ટ્રાક્ટ શોધો
        future = self.get_current_futures(symbol)
        
        # 2. જો ફ્યુચર્સ ન મળે તો સ્કિપ કરો
        if not future:
            print(f"❌ {symbol}: No active Futures contract found. Skipping.")
            return None

        # 3. ફાઈલનું નામ ફક્ત શેરના નામથી રાખો
        cache_file = f"{CACHE_DIR}/{symbol}.csv"
        exchange = "NFO"
        token = future["token"]
        print(f"🚀 Using FUTURE: {future['symbol']}")

        if not token:
            print(f"⚠️ {symbol}: Token not found")
            return None

        # 4. કેશ ચેક કરો
        if os.path.exists(cache_file):
            try:
                df_existing = pd.read_csv(cache_file, index_col=0, parse_dates=True)
                print(f"📂 Cache found for {symbol}, size: {len(df_existing)} rows")
            except Exception as e:
                print(f"⚠️ Cache read error for {symbol}: {e}")
                df_existing = None

            if df_existing is not None and not df_existing.empty:
                last_date = df_existing.index[-1].date()
                today = datetime.now().date()

                # ========== ✅ Exact Date Cache Check ==========
                # If the file already has data for today, skip download
                if last_date == today:
                    print(f"📂 Cache is up-to-date for {symbol} (last: {last_date})")
                    return df_existing
                
                # Special case: Today is Monday, and the file has data from Friday (3 days gap)
                if today.weekday() == 0 and last_date == (today - timedelta(days=3)):
                    print(f"📂 Cache is up-to-date for {symbol} (Weekend gap, last: {last_date})")
                    return df_existing
                # ==============================================

                # 5. If not up-to-date, fetch only missing data
                from_date = last_date - timedelta(days=1)
                print(f"🔄 Fetching missing data for {symbol} from {from_date} to {today}")

                params = {
                    "exchange": exchange,
                    "symboltoken": token,
                    "interval": interval,
                    "fromdate": from_date.strftime("%Y-%m-%d 09:15"),
                    "todate": datetime.now().strftime("%Y-%m-%d 15:30")
                }

                df_new = self._fetch_candle_data(params, symbol)
                if df_new is not None and not df_new.empty:
                    df_combined = pd.concat([df_existing, df_new])
                    df_combined = df_combined[~df_combined.index.duplicated(keep='last')]
                    df_combined = df_combined.sort_index()
                    df_combined.to_csv(cache_file)
                    print(f"💾 Cache updated for {symbol} (+{len(df_new)} new rows)")
                    return df_combined
                else:
                    print(f"⚠️ No new data for {symbol}, returning existing cache")
                    return df_existing

        # 6. જો ફાઈલ જ ન હોય તો જ Full Fetch થાય
        print(f"🚀 Full fetch for {symbol}")

        to_date = datetime.now()
        from_date = to_date - timedelta(days=days)

        params = {
            "exchange": exchange,
            "symboltoken": token,
            "interval": interval,
            "fromdate": from_date.strftime("%Y-%m-%d 09:15"),
            "todate": to_date.strftime("%Y-%m-%d 15:30")
        }

        df = self._fetch_candle_data(params, symbol)
        if df is not None and not df.empty:
            df.to_csv(cache_file)
            print(f"💾 Cache saved for {symbol}")
            return df
        else:
            print(f"❌ {symbol}: Failed to fetch data")
            return None
    # ============================================================================

    def logout(self):
        try:
            self.smart.logout()
            self.is_login = False
            print("✅ Logged out")
        except:
            pass


if __name__ == "__main__":
    api = AngelAPI()
    print("\n" + "="*80)
    print("🔍 SMART CONNECT - AVAILABLE METHODS")
    print("="*80)
    methods = [m for m in dir(api.smart) if not m.startswith("_")]
    for i, method in enumerate(methods, 1):
        print(f"  {i:2d}. {method}")
    print("="*80)
    print(f"Total: {len(methods)} methods/attributes")
    print("="*80 + "\n")
    print("✅ Done.")