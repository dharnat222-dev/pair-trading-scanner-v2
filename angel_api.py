
"""
Professional Angel One API V23
- Thread-Safe Singleton Initialization
- Shared Angel One Login
- Fresh Scrip Master Cache (12-hour validity)
- Accurate Futures Contract Mapping
- Automatic Futures Expiry Selection
- Thread-Safe Rate Limiter (0.80 sec)
- 5 Retry Attempts with Exponential Backoff
- Incremental Historical Data Cache
- Futures Token Change Detection
"""

import os
import json
import time
import threading
import pyotp
import requests
import numpy as np
import pandas as pd
import pathlib

from datetime import datetime, timedelta
from SmartApi import SmartConnect

from futures_validation import (
    IncompleteFuturesDataError,
    normalize_underlying,
    retry_incomplete_chunk,
    validate_contract_identity,
    validate_coverage,
    validate_rollover_overlap,
)


# ==========================================================
# CONFIGURATION
# ==========================================================

CACHE_DIR = "cache"
MASTER_CACHE_FILE = "token_cache.json"

MASTER_CACHE_MAX_AGE_HOURS = 12
RATE_LIMIT_INTERVAL = 0.80
MAX_RETRIES = 5
RETRY_BASE_SECONDS = 5
RETRY_MAX_SECONDS = 60
RATE_LIMIT_ERROR_CODES = {"AB1021"}
HISTORY_CHUNK_DAYS = 90
INCOMPLETE_CHUNK_RETRIES = 2
FUTURES_CONTRACT_ARCHIVE = os.path.join(CACHE_DIR, "futures_contract_history.json")

pathlib.Path(CACHE_DIR).mkdir(exist_ok=True)


# ==========================================================
# THREAD-SAFE RATE LIMITER
# ==========================================================

_rate_lock = threading.Lock()
_last_request_time = 0.0


def _rate_limit(min_interval=RATE_LIMIT_INTERVAL):
    """Serialize request start times across all scanner threads."""
    global _last_request_time

    with _rate_lock:
        now = time.monotonic()
        elapsed = now - _last_request_time

        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)

        _last_request_time = time.monotonic()


def _retry_delay(attempt):
    """Exponential backoff: 5, 10, 20, 40, then capped at 60 sec."""
    return min(RETRY_MAX_SECONDS, RETRY_BASE_SECONDS * (2 ** attempt))


def _is_rate_limit_error(result=None, exception=None):
    if result:
        code = str(result.get("errorcode", "")).upper()
        message = str(result.get("message", "")).lower()
        if code in RATE_LIMIT_ERROR_CODES:
            return True
        if "rate limit" in message or "too many requests" in message:
            return True

    if exception:
        message = str(exception).lower()
        return (
            "access denied because of exceeding access rate" in message
            or "too many requests" in message
            or "ab1021" in message
            or "rate limit" in message
        )

    return False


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
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return None
        return parsed.to_pydatetime()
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

            print("🔧 [angel_api] Initializing V23...")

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

                self.smart = SmartConnect(api_key=self.api_key)

                self.jwt_token = None
                self.refresh_token = None
                self.feed_token = None

                self.token_map = {}
                self.cash_token_map = {}
                self.futures_token_map = {}
                self.futures_contract_history = {}

                self.is_login = False
                self.login()

                self.__class__._initialized = True
                print("✅ AngelAPI V23 Initialized Successfully")

            except Exception:
                self.__class__._initialized = False
                raise

    # ======================================================
    # LOGIN
    # ======================================================

    def login(self):
        if self.is_login:
            return True

        print("🔐 Logging in to Angel One...")

        totp = pyotp.TOTP(self.totp_secret).now()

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

    # ======================================================
    # SCRIP MASTER CACHE
    # ======================================================

    def _load_futures_contract_history(self):
        try:
            with open(FUTURES_CONTRACT_ARCHIVE, "r") as file:
                records = json.load(file)
            if not isinstance(records, list):
                raise ValueError("Futures contract archive must be a list")
            if any(
                not isinstance(item, dict)
                or not item.get("symbol")
                or not item.get("token")
                or not validate_contract_identity(item, item.get("underlying"))
                for item in records
            ):
                raise ValueError("Futures contract archive contains invalid contracts")
            self.futures_contract_history = {
                (item["symbol"], item["token"]): item
                for item in records
            }
        except FileNotFoundError:
            self.futures_contract_history = {}
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Invalid futures contract archive: {exc}") from exc

    def _save_futures_contract_history(self):
        os.makedirs(CACHE_DIR, exist_ok=True)
        records = sorted(
            self.futures_contract_history.values(),
            key=lambda item: (item["underlying"], item["expiry"], item["symbol"])
        )
        temp_file = FUTURES_CONTRACT_ARCHIVE + ".tmp"
        with open(temp_file, "w") as file:
            json.dump(records, file, indent=2)
        os.replace(temp_file, FUTURES_CONTRACT_ARCHIVE)

    def _remember_contract(self, contract):
        key = (contract["symbol"], contract["token"])
        self.futures_contract_history[key] = contract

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

            if age < timedelta(0) or age > timedelta(
                hours=MASTER_CACHE_MAX_AGE_HOURS
            ):
                print("🔄 Scrip Master cache expired or timestamp invalid.")
                return False

            token_map = cache_data.get("token_map", {})
            cash_map = cache_data.get("cash_token_map", {})
            futures_map = cache_data.get("futures_token_map", {})

            if not isinstance(token_map, dict):
                return False
            if not isinstance(cash_map, dict):
                return False
            if not isinstance(futures_map, dict) or not futures_map:
                print("⚠️ Futures map empty or invalid. Refreshing.")
                return False
            for symbol, contract in futures_map.items():
                if not isinstance(contract, dict) or not validate_contract_identity(
                    {**contract, "symbol": symbol},
                    contract.get("underlying"),
                ):
                    print("⚠️ Cached futures contract identity is incomplete. Refreshing.")
                    return False

            self.token_map = token_map
            self.cash_token_map = cash_map
            self.futures_token_map = futures_map
            self._load_futures_contract_history()
            for symbol, contract in futures_map.items():
                self._remember_contract({**contract, "symbol": symbol})
            self._save_futures_contract_history()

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
        if self._load_master_cache():
            return True

        self._load_futures_contract_history()
        print("📥 Downloading fresh Angel Scrip Master...")

        url = (
            "https://margincalculator.angelbroking.com/"
            "OpenAPI_File/files/OpenAPIScripMaster.json"
        )

        response = requests.get(url, timeout=40)
        response.raise_for_status()
        data = response.json()

        if not isinstance(data, list):
            raise Exception("Invalid Scrip Master response")

        self.token_map = {}
        self.cash_token_map = {}
        self.futures_token_map = {}

        for row in data:
            exchange = str(row.get("exch_seg", "")).upper()
            symbol = str(row.get("symbol", "")).upper()
            token = row.get("token")

            if not symbol or not token:
                continue

            if exchange == "NSE":
                cash_symbol = normalize_symbol(symbol)
                self.token_map[cash_symbol] = str(token)
                self.cash_token_map[cash_symbol] = str(token)

            if (
                exchange == "NFO"
                and str(row.get("instrumenttype", "")).upper() == "FUTSTK"
            ):
                expiry = parse_expiry(row.get("expiry"))
                if expiry is None:
                    continue

                underlying = normalize_symbol(row.get("name", ""))
                contract = {
                    "token": str(token),
                    "symbol": symbol,
                    "expiry": expiry.strftime("%Y-%m-%d"),
                    "underlying": underlying,
                    "exchange": exchange,
                    "instrumenttype": "FUTSTK",
                }
                if not validate_contract_identity(contract, underlying):
                    continue
                self.futures_token_map[symbol] = contract
                self._remember_contract(contract)

        if not self.futures_token_map:
            raise Exception("No FUTSTK contracts found in Scrip Master")

        self._save_futures_contract_history()

        try:
            cache_data = {
                "saved_at": datetime.now().isoformat(),
                "token_map": self.token_map,
                "cash_token_map": self.cash_token_map,
                "futures_token_map": self.futures_token_map
            }

            temp_file = MASTER_CACHE_FILE + ".tmp"
            with open(temp_file, "w") as f:
                json.dump(cache_data, f)
            os.replace(temp_file, MASTER_CACHE_FILE)
            print("💾 Fresh Scrip Master cache saved.")

        except Exception as e:
            print(f"⚠️ Cache save failed: {e}")

        print(f"✅ NSE Cash Tokens: {len(self.cash_token_map)}")
        print(f"✅ Futures Tokens: {len(self.futures_token_map)}")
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
                if not validate_contract_identity(data, symbol):
                    continue

                expiry = parse_expiry(data.get("expiry"))
                if expiry is None:
                    continue

                if expiry.date() >= today:
                    matches.append((expiry, future_symbol, data.get("token")))
            except Exception:
                continue

        if not matches:
            print(f"⚠️ {symbol}: No active Futures contract found.")
            return None

        matches.sort(key=lambda x: x[0])
        expiry, future_symbol, token = matches[0]

        print(f"✅ Current Future: {future_symbol} ({expiry.date()})")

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

        for attempt in range(MAX_RETRIES):
            try:
                _rate_limit()
                result = self.smart.getCandleData(params)

                if not result:
                    print(f"⚠️ {symbol}: Empty API response")
                    if attempt < MAX_RETRIES - 1:
                        delay = _retry_delay(attempt)
                        print(f"⏳ Empty response. Retry in {delay}s.")
                        time.sleep(delay)
                    continue

                if _is_rate_limit_error(result=result):
                    delay = _retry_delay(attempt)
                    print(f"⏳ {symbol}: API rate limit. Cooldown {delay}s.")
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(delay)
                    continue

                if result.get("status"):
                    break

                print(f"⚠️ {symbol}: API status false: {result}")
                if attempt < MAX_RETRIES - 1:
                    delay = _retry_delay(attempt)
                    time.sleep(delay)

            except Exception as e:
                print(
                    f"⚠️ Retry {attempt + 1}/{MAX_RETRIES} "
                    f"for {symbol}: {str(e)[:220]}"
                )

                if attempt < MAX_RETRIES - 1:
                    delay = (
                        _retry_delay(attempt)
                        if _is_rate_limit_error(exception=e)
                        else min(15, 3 * (attempt + 1))
                    )
                    print(f"⏳ {symbol}: Waiting {delay}s before retry.")
                    time.sleep(delay)

        if not result or not result.get("status"):
            print(f"❌ {symbol}: Failed after {MAX_RETRIES} attempts")
            return None

        candles = result.get("data", [])
        if not candles:
            print(f"⚠️ {symbol}: No candle data returned")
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

            df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
            df.dropna(subset=["datetime"], inplace=True)
            df.set_index("datetime", inplace=True)

            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = pd.to_numeric(df[col], errors="coerce")

            df.dropna(
                subset=["open", "high", "low", "close"],
                inplace=True
            )
            df = df[~df.index.duplicated(keep="last")]
            df.sort_index(inplace=True)

            return df

        except Exception as e:
            print(f"❌ {symbol}: Candle processing error: {e}")
            return None

    # ======================================================
    # HISTORICAL DATA
    # ======================================================

    def get_historical_data(
        self,
        symbol,
        interval="ONE_DAY",
        days=365,
        start_date=None,
        end_date=None,
    ):
        symbol = normalize_symbol(symbol)
        if interval != "ONE_DAY":
            raise ValueError("Verified futures history currently supports ONE_DAY only")

        end = pd.Timestamp(end_date).date() if end_date else (
            datetime.now().date() - timedelta(days=1)
        )
        start = pd.Timestamp(start_date).date() if start_date else (
            end - timedelta(days=days)
        )
        if end < start:
            raise ValueError("end_date must not be earlier than start_date")

        holidays_file = os.path.join(CACHE_DIR, "nfo_trading_holidays.json")
        holidays = []
        if os.path.exists(holidays_file):
            with open(holidays_file, "r") as file:
                holidays = json.load(file)
            if not isinstance(holidays, list):
                raise ValueError("NFO holiday calendar must be a JSON date list")

        start_key = start.strftime("%Y%m%d")
        end_key = end.strftime("%Y%m%d")
        cache_stem = f"{symbol}_{interval}_{start_key}_{end_key}"
        cache_file = os.path.join(CACHE_DIR, f"{cache_stem}.csv")
        metadata_file = os.path.join(CACHE_DIR, f"{cache_stem}.meta.json")

        if os.path.exists(cache_file) and os.path.exists(metadata_file):
            try:
                with open(metadata_file, "r") as file:
                    metadata = json.load(file)
                cached = pd.read_csv(cache_file, index_col=0, parse_dates=True)
                cached_contracts = metadata.get("contracts", [])
                if (
                    metadata.get("verified") is True
                    and metadata.get("source") == "angel-one"
                    and metadata.get("exchange") == "NFO"
                    and metadata.get("instrumenttype") == "FUTSTK"
                    and metadata.get("underlying") == symbol
                    and metadata.get("start_date") == start.isoformat()
                    and metadata.get("end_date") == end.isoformat()
                    and metadata.get("trading_holidays")
                    == [str(day) for day in holidays]
                    and isinstance(cached_contracts, list)
                    and cached_contracts
                    and all(
                        validate_contract_identity(contract, symbol)
                        for contract in cached_contracts
                    )
                    and {"open", "high", "low", "close", "volume"}.issubset(
                        cached.columns
                    )
                    and np.isfinite(
                        cached[
                            ["open", "high", "low", "close", "volume"]
                        ].to_numpy()
                    ).all()
                    and (cached["close"] > 0).all()
                    and not validate_coverage(cached.index, start, end, holidays)
                ):
                    cached.attrs.update(metadata)
                    return cached
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                pass

        self._load_futures_contract_history()
        contracts = {
            (contract["symbol"], str(contract["token"])): contract
            for contract in (
                list(self.futures_contract_history.values())
                + [
                    {**data, "symbol": future_symbol}
                    for future_symbol, data in self.futures_token_map.items()
                ]
            )
            if validate_contract_identity(contract, symbol)
            and start <= pd.Timestamp(contract["expiry"]).date()
            <= end + timedelta(days=90)
        }
        contracts = sorted(
            contracts.values(),
            key=lambda contract: (
                pd.Timestamp(contract["expiry"]).date(),
                contract["symbol"]
            )
        )
        if not contracts:
            raise IncompleteFuturesDataError(
                f"{symbol}: no verified NFO FUTSTK contracts cover "
                f"{start} through {end}; archived contract tokens are required"
            )

        def chunks(range_start=start, range_end=end):
            chunk_start = range_start
            while chunk_start <= range_end:
                chunk_end = min(
                    range_end,
                    chunk_start + timedelta(days=HISTORY_CHUNK_DAYS - 1)
                )
                yield chunk_start, chunk_end
                chunk_start = chunk_end + timedelta(days=1)

        contract_frames = []
        for contract in contracts:
            contract_expiry = pd.Timestamp(contract["expiry"]).date()
            contract_start = max(start, contract_expiry - timedelta(days=90))
            contract_end = min(end, contract_expiry)
            frames = []
            for chunk_start, chunk_end in chunks(contract_start, contract_end):
                request_end = min(chunk_end, contract_expiry)
                params = {
                    "exchange": "NFO",
                    "symboltoken": str(contract["token"]),
                    "interval": interval,
                    "fromdate": chunk_start.strftime("%Y-%m-%d 09:15"),
                    "todate": request_end.strftime("%Y-%m-%d 15:30")
                }
                frame = self._fetch_candle_data(params, contract["symbol"])
                if frame is not None and not frame.empty:
                    frame = frame.loc[
                        (frame.index.date >= chunk_start)
                        & (frame.index.date <= request_end)
                    ].copy()
                    frames.append(frame)

            if frames:
                frame = pd.concat(frames).sort_index()
                frame = frame[~frame.index.duplicated(keep="last")]
                if any(frame.index.date > contract_expiry):
                    raise IncompleteFuturesDataError(
                        f"{contract['symbol']}: candle date exceeds contract expiry"
                    )
                contract_frames.append((contract, frame))
            elif start <= contract_expiry <= end:
                raise IncompleteFuturesDataError(
                    f"{contract['symbol']}: NFO FUTSTK contract returned no history"
                )

        if not contract_frames:
            raise IncompleteFuturesDataError(f"{symbol}: no futures candles returned")

        # Retry missing interior chunk sessions against the combined futures
        # calendar so ordinary exchange holidays do not trigger false retries.
        all_observed_dates = sorted({
            timestamp.date()
            for _, frame in contract_frames
            for timestamp in frame.index
        })
        for contract_index in range(len(contract_frames)):
            contract, frame = contract_frames[contract_index]
            first_date, last_date = frame.index[0].date(), frame.index[-1].date()
            observed = set(frame.index.date)
            contract_start = max(
                start,
                pd.Timestamp(contract["expiry"]).date() - timedelta(days=90)
            )
            contract_end = min(end, pd.Timestamp(contract["expiry"]).date())
            for chunk_start, chunk_end in chunks(contract_start, contract_end):
                expected_chunk = [
                    day for day in all_observed_dates
                    if chunk_start <= day <= chunk_end
                    and first_date <= day <= last_date
                ]
                missing_chunk = [day for day in expected_chunk if day not in observed]
                if not missing_chunk:
                    continue

                request_end = min(chunk_end, pd.Timestamp(contract["expiry"]).date())
                if chunk_start > request_end:
                    continue
                params = {
                    "exchange": "NFO",
                    "symboltoken": str(contract["token"]),
                    "interval": interval,
                    "fromdate": chunk_start.strftime("%Y-%m-%d 09:15"),
                    "todate": request_end.strftime("%Y-%m-%d 15:30")
                }
                try:
                    retry_frame = retry_incomplete_chunk(
                        lambda: self._fetch_candle_data(
                            params, contract["symbol"]
                        ),
                        expected_chunk,
                        attempts=INCOMPLETE_CHUNK_RETRIES,
                    )
                except IncompleteFuturesDataError as exc:
                    missing_text = ", ".join(day.isoformat() for day in missing_chunk)
                    raise IncompleteFuturesDataError(
                        f"{contract['symbol']}: incomplete historical chunk "
                        f"after {INCOMPLETE_CHUNK_RETRIES} retries; missing "
                        f"{missing_text}"
                    ) from exc
                retry_frame = retry_frame.loc[
                    (retry_frame.index.date >= chunk_start)
                    & (retry_frame.index.date <= request_end)
                ]
                frame = pd.concat([frame, retry_frame])
                frame = frame[
                    ~frame.index.duplicated(keep="last")
                ].sort_index()
            contract_frames[contract_index] = (contract, frame)

        coverage_dates = {
            timestamp.date()
            for _, frame in contract_frames
            for timestamp in frame.index
        }
        missing = validate_coverage(coverage_dates, start, end, holidays)
        if missing:
            for chunk_start, chunk_end in chunks():
                missing_chunk = [
                    day for day in missing if chunk_start <= day <= chunk_end
                ]
                if not missing_chunk:
                    continue
                candidates = [
                    (index, contract, frame)
                    for index, (contract, frame) in enumerate(contract_frames)
                    if pd.Timestamp(contract["expiry"]).date() >= missing_chunk[-1]
                ]
                if not candidates:
                    continue
                candidates.sort(
                    key=lambda item: pd.Timestamp(item[1]["expiry"]).date()
                )
                for contract_index, contract, frame in candidates:
                    request_end = min(
                        chunk_end, pd.Timestamp(contract["expiry"]).date()
                    )
                    params = {
                        "exchange": "NFO",
                        "symboltoken": str(contract["token"]),
                        "interval": interval,
                        "fromdate": chunk_start.strftime("%Y-%m-%d 09:15"),
                        "todate": request_end.strftime("%Y-%m-%d 15:30")
                    }
                    for _ in range(INCOMPLETE_CHUNK_RETRIES):
                        retry_frame = self._fetch_candle_data(
                            params, contract["symbol"]
                        )
                        if retry_frame is not None and not retry_frame.empty:
                            retry_frame = retry_frame.loc[
                                (retry_frame.index.date >= chunk_start)
                                & (retry_frame.index.date <= request_end)
                            ]
                            frame = pd.concat([frame, retry_frame])
                            frame = frame[
                                ~frame.index.duplicated(keep="last")
                            ].sort_index()
                            contract_frames[contract_index] = (contract, frame)
                            coverage_dates.update(retry_frame.index.date)
                            missing = validate_coverage(
                                coverage_dates, start, end, holidays
                            )
                        if not missing:
                            break
                    if not missing:
                        break
                if not missing:
                    break

        if missing:
            missing_text = ", ".join(day.isoformat() for day in missing[:10])
            suffix = "..." if len(missing) > 10 else ""
            raise IncompleteFuturesDataError(
                f"{symbol}: futures history does not cover {start} through {end}; "
                f"missing sessions: {missing_text}{suffix}"
            )

        contract_frames.sort(
            key=lambda entry: pd.Timestamp(entry[0]["expiry"]).date()
        )
        factors = [1.0] * len(contract_frames)
        for index in range(len(contract_frames) - 2, -1, -1):
            older = contract_frames[index][1]
            newer = contract_frames[index + 1][1]
            old_closes = {timestamp.date(): close for timestamp, close in older["close"].items()}
            new_closes = {timestamp.date(): close for timestamp, close in newer["close"].items()}
            _, ratio = validate_rollover_overlap(old_closes, new_closes)
            factors[index] = factors[index + 1] * ratio

        adjusted_frames = []
        for factor, (_, frame) in zip(factors, contract_frames):
            adjusted = frame.copy()
            adjusted.index = pd.to_datetime(adjusted.index).normalize()
            adjusted[["open", "high", "low", "close"]] *= factor
            adjusted_frames.append(adjusted)

        result = pd.concat(adjusted_frames).sort_index(kind="mergesort")
        result = result[~result.index.duplicated(keep="last")]
        if (
            not np.isfinite(
                result[["open", "high", "low", "close", "volume"]].to_numpy()
            ).all()
            or (result["close"] <= 0).any()
        ):
            raise IncompleteFuturesDataError(
                f"{symbol}: futures data contains invalid OHLCV values"
            )
        missing = validate_coverage(result.index, start, end, holidays)
        if missing:
            raise IncompleteFuturesDataError(
                f"{symbol}: stitched futures history has missing sessions"
            )

        metadata = {
            "verified": True,
            "source": "angel-one",
            "exchange": "NFO",
            "instrumenttype": "FUTSTK",
            "underlying": symbol,
            "interval": interval,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "trading_holidays": [str(day) for day in holidays],
            "contracts": [
                {
                    "symbol": contract["symbol"],
                    "token": str(contract["token"]),
                    "expiry": str(contract["expiry"]),
                    "underlying": symbol,
                    "exchange": "NFO",
                    "instrumenttype": "FUTSTK",
                }
                for contract, _ in contract_frames
            ],
            "updated_at": datetime.now().isoformat(),
        }
        result.attrs.update(metadata)
        os.makedirs(CACHE_DIR, exist_ok=True)
        result.to_csv(cache_file)
        temp_file = metadata_file + ".tmp"
        with open(temp_file, "w") as file:
            json.dump(metadata, file, indent=2)
        os.replace(temp_file, metadata_file)
        return result

    # ======================================================
    # LOGOUT
    # ======================================================

    def logout(self):
        try:
            self.smart.logout()
            self.is_login = False
            self.__class__._initialized = False
            print("✅ Angel One logged out")
        except Exception as e:
            print(f"⚠️ Logout error: {e}")


# ==========================================================
# DIRECT TEST
# ==========================================================

if __name__ == "__main__":
    api = AngelAPI()

    print("\n" + "=" * 70)
    print("ANGEL ONE API V23 TEST")
    print("=" * 70)

    print("Cash Tokens:", len(api.cash_token_map))
    print("Futures Tokens:", len(api.futures_token_map))

    test_symbol = "RELIANCE"
    future = api.get_current_futures(test_symbol)
    print("Test Future:", future)

    print("=" * 70)
    print("✅ Test completed.")
