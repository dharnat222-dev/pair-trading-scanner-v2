
"""
Professional Angel One API V22
- Thread-Safe Singleton Initialization
- Shared Angel One Login
- Fresh Scrip Master Cache (12-hour validity)
- Accurate Futures Contract Mapping
- Automatic Futures Expiry Selection
- Thread-Safe Rate Limiter (0.50 sec)
- 5 Retry Attempts with Backoff
- Incremental Historical Data Cache
- Futures Token Change Detection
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


# ==========================================================
# CONFIGURATION
# ==========================================================

CACHE_DIR = "cache"
MASTER_CACHE_FILE = "token_cache.json"

MASTER_CACHE_MAX_AGE_HOURS = 12
RATE_LIMIT_INTERVAL = 0.50

pathlib.Path(CACHE_DIR).mkdir(exist_ok=True)


# ==========================================================
# THREAD-SAFE RATE LIMITER
# ==========================================================

_rate_lock = threading.Lock()
_last_request_time = 0


def _rate_limit(min_interval=RATE_LIMIT_INTERVAL):
    global _last_request_time

    with _rate_lock:
        now = time.time()
        elapsed = now - _last_request_time

        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)

        _last_request_time = time.time()


# ==========================================================
# DATE HELPERS
# ==========================================================

def parse_expiry(value):

    if not value:
        return None

    formats = [
        "%d%b%Y",
        "%d-%b-%Y",
        "%Y-%m-%d",
        "%d/%m/%Y"
    ]

    for fmt in formats:
        try:
            return datetime.strptime(str(value).strip(), fmt)
        except ValueError:
            continue

    try:
        return pd.to_datetime(value).to_pydatetime()
    except Exception:
        return None


def normalize_symbol(symbol):

    return (
        str(symbol)
        .replace(".NS", "")
        .replace("-EQ", "")
        .strip()
        .upper()
    )


# ==========================================================
# ANGEL API
# ==========================================================

class AngelAPI:

    _instance = None
    _initialized = False

    # Same lock protects object creation and initialization.
    _init_lock = threading.RLock()

    def __new__(cls):

        with cls._init_lock:

            if cls._instance is None:
                cls._instance = super(AngelAPI, cls).__new__(cls)

            return cls._instance

    def __init__(self):

        with self.__class__._init_lock:

            if self.__class__._initialized:
                return

            print("🔧 [angel_api] Initializing V22...")

            try:

                self.api_key = os.getenv("ANGEL_API_KEY")
                self.client_id = os.getenv("ANGEL_CLIENT_ID")
                self.password = os.getenv("ANGEL_PASSWORD")
                self.totp_secret = os.getenv("ANGEL_TOTP_SECRET")

                required = {
                    "ANGEL_API_KEY": self.api_key,
                    "ANGEL_CLIENT_ID": self.client_id,
                    "ANGEL_PASSWORD": self.password,
                    "ANGEL_TOTP_SECRET": self.totp_secret
                }

                missing = [
                    key for key, value in required.items()
                    if not value
                ]

                if missing:
                    raise ValueError(
                        "Missing environment variables: "
                        + ", ".join(missing)
                    )

                self.smart = SmartConnect(
                    api_key=self.api_key
                )

                self.jwt_token = None
                self.refresh_token = None
                self.feed_token = None

                self.token_map = {}
                self.cash_token_map = {}
                self.futures_token_map = {}

                self.is_login = False

                # Login and token-map construction happen
                # while the initialization lock is held.
                self.login()

                # Set True only after successful initialization.
                self.__class__._initialized = True

                print("✅ AngelAPI V22 Initialized Successfully")

            except Exception:

                self.__class__._initialized = False
                raise

    # ======================================================
    # LOGIN
    # ======================================================

    def login(self):

        if self.is_login:
            return True

        print("🔐 Logging in to Angel One (retry enabled)...")

        last_error = None
        for attempt in range(1, 4):
            try:
                # Refresh the TOTP and SDK session for every attempt.
                totp = pyotp.TOTP(self.totp_secret).now()
                self.smart = SmartConnect(api_key=self.api_key)

                data = self.smart.generateSession(
                    self.client_id,
                    self.password,
                    totp
                )

                if not data or not data.get("status"):
                    raise Exception(f"Angel One Login Failed: {data}")

                login_data = data.get("data", {})
                self.jwt_token = login_data.get("jwtToken")
                self.refresh_token = login_data.get("refreshToken")
                self.feed_token = self.smart.getfeedToken()

                if not self.jwt_token:
                    raise Exception("JWT Token not received")

                self.is_login = True
                print("✅ Angel One Login Successful")

                self.build_token_map()
                return True

            except Exception as exc:
                last_error = exc
                print(
                    f"⚠️ Angel One login attempt {attempt}/3 failed: "
                    f"{type(exc).__name__}: {str(exc)[:180]}",
                    flush=True
                )
                self.is_login = False
                if attempt < 3:
                    delay = attempt * 8
                    print(f"Retrying Angel One login in {delay} seconds...", flush=True)
                    time.sleep(delay)

        raise RuntimeError(
            f"Angel One login failed after 3 attempts: {last_error}"
        )

    # ======================================================
    # SCRIP MASTER CACHE
    # ======================================================

    def _load_master_cache(self):

        if not os.path.exists(MASTER_CACHE_FILE):
            return False

        try:

            with open(MASTER_CACHE_FILE, "r") as f:
                cache_data = json.load(f)

            saved_at = cache_data.get("saved_at")

            if not saved_at:
                print("⚠️ Old cache format. Refreshing Scrip Master.")
                return False

            saved_time = datetime.fromisoformat(saved_at)

            age = datetime.now() - saved_time

            if age > timedelta(
                hours=MASTER_CACHE_MAX_AGE_HOURS
            ):

                print("🔄 Scrip Master cache expired.")
                return False

            self.token_map = cache_data.get(
                "token_map", {}
            )

            self.cash_token_map = cache_data.get(
                "cash_token_map", {}
            )

            self.futures_token_map = cache_data.get(
                "futures_token_map", {}
            )

            if not self.futures_token_map:
                print("⚠️ Futures map empty. Refreshing.")
                return False

            print(
                "📂 Scrip Master loaded from cache:",
                len(self.futures_token_map),
                "Futures contracts"
            )

            return True

        except Exception as e:

            print(f"⚠️ Cache load failed: {e}")
            return False

    # ======================================================
    # BUILD TOKEN MAP
    # ======================================================

    def build_token_map(self):

        # Load cache only if it is recent.
        if self._load_master_cache():
            return True

        print("📥 Downloading fresh Angel Scrip Master...")

        url = (
            "https://margincalculator.angelbroking.com/"
            "OpenAPI_File/files/OpenAPIScripMaster.json"
        )

        response = requests.get(
            url,
            timeout=40
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, list):
            raise Exception("Invalid Scrip Master response")

        self.token_map = {}
        self.cash_token_map = {}
        self.futures_token_map = {}

        for row in data:

            exchange = str(
                row.get("exch_seg", "")
            ).upper()

            symbol = str(
                row.get("symbol", "")
            ).upper()

            token = row.get("token")

            if not symbol or not token:
                continue

            # NSE CASH
            if exchange == "NSE":

                cash_symbol = normalize_symbol(symbol)

                self.token_map[cash_symbol] = str(token)

                self.cash_token_map[cash_symbol] = str(token)

            # NSE STOCK FUTURES
            if (
                exchange == "NFO"
                and str(row.get("instrumenttype", "")).upper()
                == "FUTSTK"
            ):

                expiry_raw = row.get("expiry")

                expiry = parse_expiry(expiry_raw)

                if expiry is None:
                    continue

                underlying = normalize_symbol(
                    row.get("name", "")
                )

                # Fallback only if underlying name is missing.
                if not underlying:
                    underlying = normalize_symbol(symbol)

                self.futures_token_map[symbol] = {
                    "token": str(token),
                    "expiry": expiry.strftime("%d%b%Y").upper(),
                    "underlying": underlying
                }

        if not self.futures_token_map:

            raise Exception(
                "No FUTSTK contracts found in Scrip Master"
            )

        # Save fresh cache.
        try:

            cache_data = {
                "saved_at": datetime.now().isoformat(),
                "token_map": self.token_map,
                "cash_token_map": self.cash_token_map,
                "futures_token_map": self.futures_token_map
            }

            with open(MASTER_CACHE_FILE, "w") as f:
                json.dump(cache_data, f)

            print("💾 Fresh Scrip Master cache saved.")

        except Exception as e:

            print(f"⚠️ Cache save failed: {e}")

        print(
            f"✅ NSE Cash Tokens: {len(self.cash_token_map)}"
        )

        print(
            f"✅ Futures Tokens: {len(self.futures_token_map)}"
        )

        return True

    # ======================================================
    # CASH TOKEN
    # ======================================================

    def get_token(self, symbol):

        symbol = normalize_symbol(symbol)

        return self.token_map.get(symbol)

    # ======================================================
    # CURRENT FUTURES CONTRACT
    # ======================================================

    def get_current_futures(self, symbol):

        symbol = normalize_symbol(symbol)

        today = datetime.now().date()

        matches = []

        for future_symbol, data in self.futures_token_map.items():

            try:

                underlying = normalize_symbol(
                    data.get("underlying", "")
                )

                # Exact underlying match.
                if underlying != symbol:
                    continue

                expiry = parse_expiry(
                    data.get("expiry")
                )

                if expiry is None:
                    continue

                # Expiry date remains valid through that date.
                if expiry.date() >= today:

                    matches.append(
                        (
                            expiry,
                            future_symbol,
                            data.get("token")
                        )
                    )

            except Exception:
                continue

        if not matches:

            print(
                f"⚠️ {symbol}: No active Futures contract found."
            )

            return None

        # Nearest active expiry.
        matches.sort(
            key=lambda x: x[0]
        )

        expiry, future_symbol, token = matches[0]

        print(
            f"✅ Current Future: {future_symbol} "
            f"({expiry.date()})"
        )

        return {
            "symbol": future_symbol,
            "token": token,
            "expiry": expiry
        }

    # ======================================================
    # REQUEST HEADERS
    # ======================================================

    def get_headers(self):

        return {
            "Authorization": f"Bearer {self.jwt_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-PrivateKey": self.api_key,
            "X-UserType": "USER",
            "X-SourceID": "WEB"
        }

    # ======================================================
    # HISTORICAL CANDLE FETCH
    # ======================================================

    def _fetch_candle_data(self, params, symbol):

        result = None

        for attempt in range(5):

            try:

                _rate_limit()

                result = self.smart.getCandleData(
                    params
                )

                if not result:

                    print(
                        f"⚠️ {symbol}: Empty API response"
                    )

                    time.sleep(3)
                    continue

                error_code = str(
                    result.get("errorcode", "")
                )

                if error_code == "AB1021":

                    wait = 5 * (attempt + 1)

                    print(
                        f"⏳ Rate limit. Waiting {wait} sec."
                    )

                    time.sleep(wait)
                    continue

                if result.get("status"):

                    break

                print(
                    f"⚠️ API status false: {result}"
                )

                time.sleep(3)

            except Exception as e:

                error_msg = str(e)

                print(
                    f"⚠️ Retry {attempt + 1}/5 "
                    f"for {symbol}: {error_msg}"
                )

                if (
                    "Access denied because of exceeding access rate"
                    in error_msg
                    or "Too many requests" in error_msg
                    or "AB1021" in error_msg
                ):

                    wait = 5 * (attempt + 1)

                    print(
                        f"⏳ Waiting {wait} sec..."
                    )

                    time.sleep(wait)

                else:

                    time.sleep(3)

        if not result or not result.get("status"):

            print(
                f"❌ {symbol}: Failed after 5 attempts"
            )

            return None

        candles = result.get("data", [])

        if not candles:

            print(
                f"⚠️ {symbol}: No candle data returned"
            )

            return None

        try:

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

            df["datetime"] = pd.to_datetime(
                df["datetime"]
            )

            df.set_index(
                "datetime",
                inplace=True
            )

            for col in [
                "open",
                "high",
                "low",
                "close",
                "volume"
            ]:

                df[col] = pd.to_numeric(
                    df[col],
                    errors="coerce"
                )

            df.dropna(
                subset=["open", "high", "low", "close"],
                inplace=True
            )

            df = df[
                ~df.index.duplicated(keep="last")
            ]

            df.sort_index(inplace=True)

            return df

        except Exception as e:

            print(
                f"❌ {symbol}: Candle processing error: {e}"
            )

            return None

    # ======================================================
    # HISTORICAL DATA
    # ======================================================

    def get_historical_data(
        self,
        symbol,
        interval="ONE_DAY",
        days=365
    ):

        symbol = normalize_symbol(symbol)

        # Find current active futures contract.
        future = self.get_current_futures(symbol)

        if not future:

            print(
                f"❌ {symbol}: No active Futures contract. Skipping."
            )

            return None

        token = future["token"]
        future_symbol = future["symbol"]
        expiry = future["expiry"]

        if not token:

            print(
                f"❌ {symbol}: Futures token missing."
            )

            return None

        print(
            f"🚀 Using FUTURE: {future_symbol}"
        )

        cache_file = os.path.join(
            CACHE_DIR,
            f"{symbol}.csv"
        )

        metadata_file = os.path.join(
            CACHE_DIR,
            f"{symbol}.meta.json"
        )

        today = datetime.now().date()

        df_existing = None
        metadata = {}

        # --------------------------------------------------
        # READ EXISTING CACHE
        # --------------------------------------------------

        if os.path.exists(cache_file):

            try:

                df_existing = pd.read_csv(
                    cache_file,
                    index_col=0,
                    parse_dates=True
                )

                print(
                    f"📂 Cache found for {symbol}: "
                    f"{len(df_existing)} rows"
                )

            except Exception as e:

                print(
                    f"⚠️ Cache read failed: {e}"
                )

                df_existing = None

        if os.path.exists(metadata_file):

            try:

                with open(metadata_file, "r") as f:
                    metadata = json.load(f)

            except Exception:

                metadata = {}

        # --------------------------------------------------
        # CHECK CONTRACT TOKEN
        # --------------------------------------------------

        cached_token = metadata.get("token")

        cache_matches_contract = (
            cached_token == str(token)
        )

        # Old cache without metadata cannot safely be
        # assumed to belong to the current contract.
        if (
            df_existing is not None
            and not df_existing.empty
            and not cache_matches_contract
        ):

            print(
                f"🔄 {symbol}: Futures contract changed "
                f"or cache metadata missing."
            )

            print(
                "🔄 Old contract cache will not be reused."
            )

            df_existing = None

        # --------------------------------------------------
        # INCREMENTAL CACHE CHECK
        # --------------------------------------------------

        if (
            df_existing is not None
            and not df_existing.empty
            and cache_matches_contract
        ):

            last_date = pd.Timestamp(
                df_existing.index[-1]
            ).date()

            age_days = (today - last_date).days

            # Today or recent weekend/holiday gap.
            if 0 <= age_days <= 3:

                print(
                    f"📂 Cache is up-to-date for {symbol} "
                    f"(last: {last_date})"
                )

                return df_existing

            # Fetch only missing data.
            from_date = last_date - timedelta(days=1)

            print(
                f"🔄 Incremental fetch: {symbol} "
                f"{from_date} to {today}"
            )

            params = {
                "exchange": "NFO",
                "symboltoken": str(token),
                "interval": interval,
                "fromdate": from_date.strftime(
                    "%Y-%m-%d 09:15"
                ),
                "todate": datetime.now().strftime(
                    "%Y-%m-%d 15:30"
                )
            }

            df_new = self._fetch_candle_data(
                params,
                symbol
            )

            if df_new is not None and not df_new.empty:

                df_combined = pd.concat(
                    [df_existing, df_new]
                )

                df_combined = df_combined[
                    ~df_combined.index.duplicated(
                        keep="last"
                    )
                ]

                df_combined.sort_index(
                    inplace=True
                )

                df_combined.to_csv(
                    cache_file
                )

                self._save_cache_metadata(
                    metadata_file,
                    token,
                    future_symbol,
                    expiry
                )

                print(
                    f"💾 Cache updated: {symbol} "
                    f"(+{len(df_new)} rows)"
                )

                return df_combined

            print(
                f"⚠️ {symbol}: No new data. "
                "Returning existing cache."
            )

            return df_existing

        # --------------------------------------------------
        # FULL FETCH
        # --------------------------------------------------

        print(
            f"🚀 Full historical fetch: {symbol}"
        )

        to_date = datetime.now()

        from_date = (
            to_date - timedelta(days=days)
        )

        params = {
            "exchange": "NFO",
            "symboltoken": str(token),
            "interval": interval,
            "fromdate": from_date.strftime(
                "%Y-%m-%d 09:15"
            ),
            "todate": to_date.strftime(
                "%Y-%m-%d 15:30"
            )
        }

        df = self._fetch_candle_data(
            params,
            symbol
        )

        if df is not None and not df.empty:

            df.to_csv(
                cache_file
            )

            self._save_cache_metadata(
                metadata_file,
                token,
                future_symbol,
                expiry
            )

            print(
                f"💾 Historical cache saved: {symbol}"
            )

            return df

        print(
            f"❌ {symbol}: Historical data fetch failed."
        )

        return None

    # ======================================================
    # SAVE CACHE METADATA
    # ======================================================

    def _save_cache_metadata(
        self,
        metadata_file,
        token,
        future_symbol,
        expiry
    ):

        try:

            metadata = {
                "token": str(token),
                "future_symbol": future_symbol,
                "expiry": expiry.strftime("%Y-%m-%d"),
                "updated_at": datetime.now().isoformat()
            }

            with open(metadata_file, "w") as f:

                json.dump(
                    metadata,
                    f,
                    indent=2
                )

        except Exception as e:

            print(
                f"⚠️ Metadata save failed: {e}"
            )

    # ======================================================
    # LOGOUT
    # ======================================================

    def logout(self):

        try:

            self.smart.logout()

            self.is_login = False

            print(
                "✅ Angel One logged out"
            )

        except Exception as e:

            print(
                f"⚠️ Logout error: {e}"
            )


# ==========================================================
# DIRECT TEST
# ==========================================================

if __name__ == "__main__":

    api = AngelAPI()

    print("\n" + "=" * 70)
    print("ANGEL ONE API V22 TEST")
    print("=" * 70)

    print(
        "Cash Tokens:",
        len(api.cash_token_map)
    )

    print(
        "Futures Tokens:",
        len(api.futures_token_map)
    )

    test_symbol = "RELIANCE"

    future = api.get_current_futures(
        test_symbol
    )

    print(
        "Test Future:",
        future
    )

    print("=" * 70)
    print("✅ Test completed.")
