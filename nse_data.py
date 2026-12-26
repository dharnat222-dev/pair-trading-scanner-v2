"""NSE UDiFF F&O Bhavcopy historical daily futures loader.

Builds a continuous front-month daily series from NSE's official daily files.
No broker login/API credentials are used.
"""
from __future__ import annotations

import io
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

IST = ZoneInfo("Asia/Kolkata")
BASE = "https://nsearchives.nseindia.com/content/fo"
REPORTS = "https://www.nseindia.com/all-reports-derivatives"
CACHE_DIR = Path("cache/nse_bhavcopy")
MIN_HISTORY_ROWS = 60
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}

def _filename(day: date) -> str:
    return f"BhavCopy_NSE_FO_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"

def _download_day(session: requests.Session, day: date) -> pd.DataFrame | None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached = CACHE_DIR / _filename(day)
    if cached.exists() and cached.stat().st_size > 1000:
        payload = cached.read_bytes()
    else:
        url = f"{BASE}/{_filename(day)}"
        for attempt in range(3):
            try:
                response = session.get(url, timeout=(10, 45))
                if response.status_code == 404:
                    return None  # weekend, exchange holiday, or file not published
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < 2:
                        time.sleep(2 ** (attempt + 1))
                        continue
                response.raise_for_status()
                payload = response.content
                if not payload.startswith(b"PK"):
                    raise ValueError(f"NSE returned a non-ZIP response for {day}")
                cached.write_bytes(payload)
                break
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))
        else:
            return None

    if not payload.startswith(b"PK"):
        raise ValueError(f"Cached NSE file is not a ZIP: {cached}")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        csv_files = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not csv_files:
            raise ValueError(f"No CSV found inside NSE archive for {day}")
        with archive.open(csv_files[0]) as source:
            return pd.read_csv(source, low_memory=False)

def get_latest_stock_futures_universe(lookback_calendar_days: int = 14) -> list[str]:
    """Get current stock-Futures symbols from the newest available NSE Bhavcopy."""
    session = requests.Session()
    session.headers.update(HEADERS)
    landing = session.get(REPORTS, timeout=(10, 30))
    landing.raise_for_status()
    today = datetime.now(IST).date()
    for offset in range(lookback_calendar_days):
        day = today - timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        frame = _download_day(session, day)
        if frame is None or frame.empty:
            continue
        required = {"FinInstrmTp", "TckrSymb"}
        if not required.issubset(frame.columns):
            raise RuntimeError(f"NSE Bhavcopy schema changed; missing {sorted(required - set(frame.columns))}")
        types = frame["FinInstrmTp"].astype(str).str.strip().str.upper()
        symbols = frame.loc[types == "STF", "TckrSymb"].dropna().astype(str).str.strip().str.upper().unique().tolist()
        if symbols:
            print(f"NSE dynamic Stock Futures universe: {len(symbols)} symbols from {day}", flush=True)
            return sorted(symbols)
    raise RuntimeError("Could not find a recent NSE Stock Futures Bhavcopy in the lookback window.")


def load_nse_futures_history(tickers: list[str], lookback_days: int = 365, include_lot_size: bool = False):
    """Return (close_prices, traded_volume, open_interest), optionally lot_size, indexed by trading date.

    For each stock and date, select the nearest unexpired STF contract.
    This creates a daily front-month series and rolls after expiry.
    """
    wanted = {str(t).replace(".NS", "").strip().upper() for t in tickers}
    if not wanted:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    session = requests.Session()
    session.headers.update(HEADERS)
    print("Connecting to NSE reports page...", flush=True)
    landing = session.get(REPORTS, timeout=(10, 30))
    landing.raise_for_status()
    print(f"NSE reports page: HTTP {landing.status_code}", flush=True)

    today = datetime.now(IST).date()
    first_day = today - timedelta(days=max(lookback_days, 365))
    all_rows = []
    attempted = 0
    downloaded = 0
    missing = 0

    # Download weekday files only; NSE 404s on holidays are expected.
    day = first_day
    while day <= today:
        if day.weekday() < 5:
            attempted += 1
            try:
                frame = _download_day(session, day)
            except Exception as exc:
                raise RuntimeError(f"NSE Bhavcopy download failed for {day}: {exc}") from exc
            if frame is None or frame.empty:
                missing += 1
            else:
                downloaded += 1
                required = {"TradDt", "TckrSymb", "FinInstrmTp", "XpryDt", "ClsPric", "TtlTradgVol", "OpnIntrst", "NewBrdLotQty"}
                absent = required - set(frame.columns)
                if absent:
                    raise RuntimeError(f"NSE Bhavcopy schema changed on {day}; missing {sorted(absent)}")
                types = frame["FinInstrmTp"].astype(str).str.strip().str.upper()
                frame = frame[(types == "STF") & frame["TckrSymb"].astype(str).str.upper().isin(wanted)].copy()
                if not frame.empty:
                    frame["TradeDate"] = pd.to_datetime(frame["TradDt"], errors="coerce")
                    frame["ExpiryDate"] = pd.to_datetime(frame["XpryDt"], errors="coerce")
                    frame["Close"] = pd.to_numeric(frame["ClsPric"], errors="coerce")
                    frame["Volume"] = pd.to_numeric(frame["TtlTradgVol"], errors="coerce").fillna(0)
                    frame["OpenInterest"] = pd.to_numeric(frame["OpnIntrst"], errors="coerce")
                    frame["LotSize"] = pd.to_numeric(frame["NewBrdLotQty"], errors="coerce")
                    frame["Symbol"] = frame["TckrSymb"].astype(str).str.strip().str.upper()
                    frame = frame.dropna(subset=["TradeDate", "ExpiryDate", "Close", "OpenInterest", "LotSize"])
                    frame = frame[frame["LotSize"] > 0]
                    # Front month: nearest expiry that has not expired on this trade date.
                    frame = frame[frame["ExpiryDate"].dt.date >= day]
                    if not frame.empty:
                        frame = frame.sort_values(["Symbol", "ExpiryDate", "TtlTradgVol"], ascending=[True, True, False])
                        frame = frame.drop_duplicates(["Symbol", "TradeDate"], keep="first")
                        all_rows.append(frame[["TradeDate", "Symbol", "Close", "Volume", "OpenInterest", "LotSize"]])
            if attempted % 20 == 0:
                print(f"NSE history progress: {attempted} weekdays checked; {downloaded} files loaded; {missing} unavailable", flush=True)
            time.sleep(0.12)
        day += timedelta(days=1)

    if not all_rows:
        raise RuntimeError("NSE returned no Stock Futures (STF) history for the requested universe.")
    history = pd.concat(all_rows, ignore_index=True)
    history = history.drop_duplicates(["TradeDate", "Symbol"], keep="last")
    history = history.sort_values(["TradeDate", "Symbol"])

    close = history.pivot(index="TradeDate", columns="Symbol", values="Close").sort_index()
    traded_volume = history.pivot(index="TradeDate", columns="Symbol", values="Volume").sort_index()
    open_interest = history.pivot(index="TradeDate", columns="Symbol", values="OpenInterest").sort_index()
    lot_size = history.pivot(index="TradeDate", columns="Symbol", values="LotSize").sort_index()
    close = close.dropna(axis=1, thresh=MIN_HISTORY_ROWS)
    traded_volume = traded_volume.reindex(index=close.index, columns=close.columns)
    open_interest = open_interest.reindex(index=close.index, columns=close.columns)
    lot_size = lot_size.reindex(index=close.index, columns=close.columns)
    close = close.loc[:, sorted(close.columns)]
    traded_volume = traded_volume.loc[:, close.columns]
    open_interest = open_interest.loc[:, close.columns]
    lot_size = lot_size.loc[:, close.columns]

    print(f"NSE history summary: {downloaded} Bhavcopy files loaded; {missing} weekdays/holidays unavailable", flush=True)
    print(f"NSE front-month Stock Futures data shape: {close.shape}", flush=True)
    if close.shape[0] < MIN_HISTORY_ROWS or close.shape[1] < 2:
        raise RuntimeError(f"Insufficient NSE futures history: {close.shape}; need at least {MIN_HISTORY_ROWS} dates and 2 symbols.")
    if include_lot_size:
        return close, traded_volume, open_interest, lot_size
    return close, traded_volume, open_interest
