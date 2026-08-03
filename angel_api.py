"""
Professional Angel One API V21
JWT Authentication + Historical Data
- Global Rate Limiter (2 sec between requests)
- Incremental Cache Update (only fetch missing days)
- Robust Retry with exponential backoff
"""

import os
import json
import time
import pyotp
import requests
import pandas as pd
import pathlib
from datetime import datetime, timedelta
from SmartApi import SmartConnect

# ========== CACHE DIRECTORY ==========
CACHE_DIR = "cache"
pathlib.Path(CACHE_DIR).mkdir(exist_ok=True)
# =====================================

# ========== GLOBAL RATE LIMITER ==========
_last_request_time = 0  # shared across all instances

def _rate_limit(min_interval=2.0):
    """Ensure at least min_interval seconds between API calls."""
    global _last_request_time
    elapsed = time.time() - _last_request_time
    if elapsed < min_interval:
        time.sleep(min_interval - elapsed)
    _last_request_time = time.time()
# =========================================


class AngelAPI:

    def __init__(self):
        print("🔧 [angel_api] Initializing...")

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

        print("✅ Login Successful")
        print(f"🔑 JWT Token: {self.jwt_token[:20]}... (length {len(self.jwt_token)})")
        print(f"🔑 Feed Token: {self.feed_token[:20]}...")

        self.build_token_map()
        return True

    def build_token_map(self):
        print("📥 Downloading Angel Scrip Master...")

        url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

        response = requests.get(url, timeout=30)
        print(f"Status Code: {response.status_code}")

        if response.status_code != 200:
            print("❌ Failed to download Scrip Master. Response text (first 500 chars):")
            print(response.text[:500])
            raise Exception(f"Scrip Master download failed with status {response.status_code}")

        try:
            data = response.json()
        except Exception as e:
            print(f"❌ JSON parse error: {e}")
            print("Response text (first 500 chars):")
            print(response.text[:500])
            raise

        self.token_map = {}
        self.cash_token_map = {}
        self.futures_token_map = {}

        for row in data:
            # NSE Cash
            if (
                row.get("exch_seg") == "NSE"
                and row.get("symbol")
            ):
                symbol = row["symbol"].replace("-EQ", "").upper()
                self.token_map[symbol] = str(row["token"])
                self.cash_token_map[symbol] = str(row["token"])

            # NFO Futures
            if (
                row.get("exch_seg") == "NFO"
                and row.get("instrumenttype") == "FUTSTK"
            ):
                self.futures_token_map[row["symbol"].upper()] = {
                    "token": str(row["token"]),
                    "expiry": row["expiry"]
                }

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
        """
        Internal method to fetch candle data with retry and rate limiting.
        Returns DataFrame or None.
        """
        result = None
        for attempt in range(3):
            try:
                # ========== GLOBAL RATE LIMIT ==========
                _rate_limit(min_interval=2.0)  # 2 seconds between calls
                # ======================================

                result = self.smart.getCandleData(params)

                # Check for rate limit error in result
                if result and result.get("errorcode") == "AB1021":
                    wait = 5 * (attempt + 1)  # 5, 10, 15 seconds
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
                print(f"⚠️ Retry {attempt+1}/3 : {error_msg}")

                if (
                    "Access denied because of exceeding access rate" in error_msg
                    or "Too many requests" in error_msg
                    or "AB1021" in error_msg
                ):
                    wait = 5 * (attempt + 1)  # 5, 10, 15 seconds
                    print(f"⏳ Sleeping {wait} sec...")
                    time.sleep(wait)
                    continue

                time.sleep(3)  # other errors, short delay

        if not result or not result.get("status"):
            print(f"❌ {symbol}: Failed after retries")
            return None

        candles = result.get("data", [])
        if not candles:
            print(f"⚠️ {symbol}: Empty data")
            return None

        df = pd.DataFrame(
            candles,
            columns=[
                "datetime",
                "open",
                "high",
                "low",
                "close",
                "volume"
            ]
        )

        df["datetime"] = pd.to_datetime(df["datetime"])
        df.set_index("datetime", inplace=True)

        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = pd.to_numeric(df[col])

        return df

    def get_historical_data(
        self,
        symbol,
        interval="ONE_DAY",
        days=365
    ):
        # ========== INCREMENTAL CACHE LOGIC ==========
        cache_file = f"{CACHE_DIR}/{symbol}.csv"

        # Try to read existing cache
        if os.path.exists(cache_file):
            try:
                df_existing = pd.read_csv(cache_file, index_col=0, parse_dates=True)
                print(f"📂 Cache found for {symbol}, size: {len(df_existing)} rows")
            except Exception as e:
                print(f"⚠️ Cache read error for {symbol}: {e}")
                df_existing = None

            if df_existing is not None and not df_existing.empty:
                # Get last date and today
                last_date = df_existing.index[-1].date()
                today = datetime.now().date()

                if last_date >= today:
                    print(f"📂 Cache is up-to-date for {symbol}")
                    return df_existing
                else:
                    # Need to fetch missing days
                    from_date = last_date + timedelta(days=1)
                    print(f"🔄 Fetching missing data for {symbol} from {from_date} to {today}")

                    # Determine token and exchange
                    future = self.get_current_futures(symbol)
                    if future:
                        token = future["token"]
                        exchange = "NFO"
                    else:
                        token = self.get_token(symbol)
                        exchange = "NSE"

                    if not token:
                        print(f"⚠️ {symbol}: Token not found, returning cached data")
                        return df_existing

                    params = {
                        "exchange": exchange,
                        "symboltoken": token,
                        "interval": interval,
                        "fromdate": from_date.strftime("%Y-%m-%d 09:15"),
                        "todate": datetime.now().strftime("%Y-%m-%d 15:30")
                    }

                    df_new = self._fetch_candle_data(params, symbol)
                    if df_new is not None and not df_new.empty:
                        # Append and deduplicate
                        df_combined = pd.concat([df_existing, df_new])
                        df_combined = df_combined[~df_combined.index.duplicated(keep='last')]
                        df_combined = df_combined.sort_index()
                        # Save updated cache
                        df_combined.to_csv(cache_file)
                        print(f"💾 Cache updated for {symbol} (+{len(df_new)} new rows)")
                        return df_combined
                    else:
                        print(f"⚠️ No new data for {symbol}, returning existing cache")
                        return df_existing
        # ===============================================

        # ========== FULL FETCH (no cache or invalid) ==========
        print(f"🚀 Full fetch for {symbol} (no cache or old)")

        # Determine token and exchange
        future = self.get_current_futures(symbol)
        if future:
            token = future["token"]
            exchange = "NFO"
            print(f"🚀 Using FUTURE: {future['symbol']}")
        else:
            token = self.get_token(symbol)
            exchange = "NSE"

        if not token:
            print(f"⚠️ {symbol}: Token not found")
            return None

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
            print(f"📅 {symbol}: {df.index.min().date()} --> {df.index.max().date()}")
            print(f"✅ {symbol}: {len(df)} candles")
            return df
        else:
            print(f"❌ {symbol}: Failed to fetch data")
            return None
        # =====================================================

    def logout(self):
        try:
            self.smart.logout()
            self.is_login = False
            print("✅ Logged out")
        except:
            pass


# ============================================================
# ==================== DEBUG MODE =============================
# ============================================================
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

    print("✅ Done. Check the log for Status Code and Response text.")