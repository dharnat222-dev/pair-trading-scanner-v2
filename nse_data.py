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
import numpy as np
import requests

IST = ZoneInfo("Asia/Kolkata")


def _latest_completed_nse_trade_date(now: datetime | None = None) -> date:
    """Use today's Bhavcopy only after its expected evening publication window.

    Manual runs before 18:30 IST (including overnight UTC-triggered runs)
    must end at the prior calendar date, so the loader never demands a
    Bhavcopy for a trading session that has not happened yet.
    """
    current = now or datetime.now(IST)
    if current.tzinfo is None:
        current = current.replace(tzinfo=IST)
    else:
        current = current.astimezone(IST)
    if current.hour * 60 + current.minute < 18 * 60 + 30:
        return current.date() - timedelta(days=1)
    return current.date()
BASE = "https://nsearchives.nseindia.com/content/fo"
LEGACY_BASES = (
    "https://archives.nseindia.com/content/historical/DERIVATIVES",
    "https://nsearchives.nseindia.com/content/historical/DERIVATIVES",
)
UDIFF_START = date(2024, 7, 8)
REPORTS = "https://www.nseindia.com/all-reports-derivatives"
CACHE_DIR = Path("cache/nse_bhavcopy")
MIN_HISTORY_ROWS = 60

# NSE F&O trading holidays from annual derivatives-segment circulars:
# 2023: NSE/FAOP/54759; 2024: NSE/FAOP/59723
# 2025: NSE/FAOP/65588; 2026: NSE/FAOP/71777
# Fail closed for years not covered here; weekdays are not all sessions.
NSE_FO_SPECIAL_SESSIONS = {
    # Official special live sessions / Muhurat sessions in the covered period.
    date(2023, 11, 12),  # Diwali Muhurat
    date(2024, 1, 20),   # Special Saturday live session
    date(2024, 3, 2),    # Special Saturday live session
    date(2024, 11, 1),   # Diwali Muhurat
    date(2025, 2, 1),    # Union Budget Saturday live session
    date(2025, 10, 21),  # Diwali Muhurat
    date(2026, 11, 8),   # Diwali Muhurat
}

NSE_FO_HOLIDAYS = {
    2023: {
        "2023-01-26", "2023-03-07", "2023-03-30", "2023-04-04",
        "2023-04-07", "2023-04-14", "2023-05-01", "2023-06-28",
        "2023-08-15", "2023-09-19", "2023-10-02", "2023-10-24",
        "2023-11-14", "2023-11-27", "2023-12-25",
    },
    2024: {
        "2024-01-22", "2024-01-26", "2024-03-08", "2024-03-25", "2024-03-29",
        "2024-04-11", "2024-04-17", "2024-05-01", "2024-05-20", "2024-06-17",
        "2024-07-17", "2024-08-15", "2024-10-02", "2024-11-01",
        "2024-11-15", "2024-11-20", "2024-12-25",
    },
    2025: {
        "2025-02-26", "2025-03-14", "2025-03-31", "2025-04-10",
        "2025-04-14", "2025-04-18", "2025-05-01", "2025-08-15",
        "2025-08-27", "2025-10-02", "2025-10-21", "2025-10-22",
        "2025-11-05", "2025-12-25",
    },
    2026: {
        "2026-01-15", "2026-01-26", "2026-03-03", "2026-03-26", "2026-03-31",
        "2026-04-03", "2026-04-14", "2026-05-01", "2026-05-28",
        "2026-06-26", "2026-09-14", "2026-10-02", "2026-10-20",
        "2026-11-10", "2026-11-24", "2026-12-25",
    },
}


def _expected_nse_fo_sessions(start_day: date, end_day: date) -> list[date]:
    """Return expected NSE F&O sessions using the published annual calendars."""
    if end_day < start_day:
        return []
    years = range(start_day.year, end_day.year + 1)
    unsupported = [year for year in years if year not in NSE_FO_HOLIDAYS]
    if unsupported:
        raise RuntimeError(
            "NSE F&O holiday calendar is not configured for year(s): "
            + ", ".join(map(str, unsupported))
            + ". Update the official calendar before scanning."
        )
    holidays = set().union(*(NSE_FO_HOLIDAYS[year] for year in years))
    sessions = []
    day = start_day
    while day <= end_day:
        if (
            (day.weekday() < 5 and day.isoformat() not in holidays)
            or day in NSE_FO_SPECIAL_SESSIONS
        ):
            sessions.append(day)
        day += timedelta(days=1)
    return sessions


def _validate_bhavcopy_trade_date(frame: pd.DataFrame, requested_day: date) -> None:
    """Reject an archive whose embedded trade date differs from its filename date."""
    if "TradDt" not in frame.columns:
        raise RuntimeError(f"NSE Bhavcopy schema changed on {requested_day}; missing TradDt")
    file_trade_dates = pd.to_datetime(frame["TradDt"], errors="coerce").dropna().dt.date.unique()
    if len(file_trade_dates) != 1 or file_trade_dates[0] != requested_day:
        raise RuntimeError(
            f"NSE Bhavcopy date mismatch for requested {requested_day}: "
            f"file contains {list(file_trade_dates[:3])}"
        )


def _validate_bhavcopy_session_coverage(
    start_day: date, end_day: date, available_days: set[date]
) -> None:
    """Fail closed if an expected F&O session has no downloaded Bhavcopy."""
    missing = [
        day for day in _expected_nse_fo_sessions(start_day, end_day)
        if day not in available_days
    ]
    if missing:
        sample = ", ".join(day.isoformat() for day in missing[:12])
        extra = f" (+{len(missing) - 12} more)" if len(missing) > 12 else ""
        raise RuntimeError(
            f"Missing NSE F&O Bhavcopy for {len(missing)} expected trading session(s): "
            f"{sample}{extra}. Refusing to calculate returns across missing market days."
        )
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}



def _validate_history_freshness(latest_trade_date, today=None, max_age_days: int = 10) -> int:
    """Raise when the newest futures observation exceeds the age limit."""
    latest = pd.Timestamp(latest_trade_date).date()
    reference_day = today or datetime.now(IST).date()
    age_days = (reference_day - latest).days
    if age_days < 0:
        raise RuntimeError(
            f"NSE futures history has a future TradeDate: {latest}."
        )
    if age_days > max_age_days:
        raise RuntimeError(
            f"NSE futures history is stale: latest TradeDate {latest} "
            f"is {age_days} calendar days old (maximum {max_age_days})."
        )
    return age_days

def _find_price_anomaly_symbols(close: pd.DataFrame, max_abs_daily_return: float = 0.25) -> set[str]:
    """Return symbols with invalid prices or unverified large daily moves.

    This is a per-symbol safety hold, not a corporate-action adjustment.
    """
    if close.empty or close.shape[0] < 2 or close.shape[1] == 0:
        raise RuntimeError("NSE futures price panel is empty or too short.")
    flagged = set()
    for symbol in close.columns:
        series = pd.to_numeric(close[symbol], errors="coerce")
        observed = series.dropna()
        if observed.empty or not np.isfinite(observed.to_numpy(dtype=float)).all() or (observed <= 0).any():
            flagged.add(symbol)
            continue
        # Keep missing exchange-session rows in place. Dropping them first
        # would turn a multi-session move into a false one-day return.
        returns = series.sort_index().pct_change(fill_method=None)
        if (returns.abs() > max_abs_daily_return).any():
            flagged.add(symbol)
    return flagged


def _find_roll_gap(
    contracts: pd.DataFrame,
    symbol: str,
    old_expiry: pd.Timestamp,
    new_expiry: pd.Timestamp,
    prior_date: pd.Timestamp,
    max_lookback_days: int = 7,
):
    """Find a verified old/new contract price overlap on or before the roll.

    NSE bhavcopy can occasionally omit one leg on the immediately preceding
    session. Use the most recent earlier overlap (past data only), but never
    look forward or guess a roll gap. Return (gap, overlap_date), else None.
    """
    prior_date = pd.Timestamp(prior_date)
    lower_bound = prior_date - pd.Timedelta(days=max_lookback_days)
    history = contracts.loc[
        (contracts["Symbol"] == symbol)
        & (contracts["TradeDate"] <= prior_date)
        & (contracts["TradeDate"] >= lower_bound)
    ]
    for overlap_date, rows in history.sort_values("TradeDate", ascending=False).groupby("TradeDate", sort=False):
        old_rows = rows.loc[rows["ExpiryDate"] == old_expiry]
        new_rows = rows.loc[rows["ExpiryDate"] == new_expiry]
        if old_rows.empty or new_rows.empty:
            continue
        old_close = float(old_rows.iloc[0]["Close"])
        new_close = float(new_rows.iloc[0]["Close"])
        gap = new_close - old_close
        if (
            np.isfinite(old_close) and np.isfinite(new_close)
            and old_close > 0 and new_close > 0
            and np.isfinite(gap)
            and abs(gap) < max(abs(old_close), abs(new_close), 1.0)
        ):
            return gap, pd.Timestamp(overlap_date)
    return None


def _truncate_before_unsafe_roll(
    selected: pd.DataFrame,
    unsafe_roll_starts: dict[str, pd.Timestamp],
) -> pd.DataFrame:
    """Keep only the contiguous history after each symbol's latest unresolved roll.

    Never guess an unverified roll gap. Start a fresh continuous segment at
    the new contract's first selected date, discarding all earlier history.
    """
    if not unsafe_roll_starts:
        return selected.copy()
    keep = pd.Series(True, index=selected.index)
    for symbol, start_date in unsafe_roll_starts.items():
        symbol_rows = selected["Symbol"].eq(symbol)
        keep.loc[symbol_rows] = selected.loc[symbol_rows, "TradeDate"].ge(
            pd.Timestamp(start_date)
        ).to_numpy()
    return selected.loc[keep].copy()


def _filename(day: date) -> str:
    if day < UDIFF_START:
        return f"fo{day:%d}{day.strftime('%b').upper()}{day:%Y}bhav.csv.zip"
    return f"BhavCopy_NSE_FO_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"


def _normalize_legacy_bhavcopy(frame: pd.DataFrame, requested_day: date) -> pd.DataFrame:
    """Map pre-UDiFF FO bhavcopy columns to the common internal schema.

    Legacy bhavcopy does not contain NewBrdLotQty. Lot size therefore remains
    missing for those historical rows; current one-lot notional uses only the
    latest dated observation and is never backfilled with today's lot size.
    """
    required = {"INSTRUMENT", "SYMBOL", "EXPIRY_DT", "CLOSE", "CONTRACTS", "OPEN_INT", "TIMESTAMP"}
    absent = required - set(frame.columns)
    if absent:
        raise RuntimeError(f"Legacy NSE FO Bhavcopy schema changed; missing {sorted(absent)}")
    out = frame.copy()
    out["TradDt"] = out["TIMESTAMP"]
    out["FinInstrmTp"] = out["INSTRUMENT"].astype(str).str.strip().str.upper().replace({"FUTSTK": "STF"})
    out["TckrSymb"] = out["SYMBOL"]
    out["XpryDt"] = out["EXPIRY_DT"]
    out["ClsPric"] = out["CLOSE"]
    out["TtlTradgVol"] = out["CONTRACTS"]
    out["OpnIntrst"] = out["OPEN_INT"]
    out["NewBrdLotQty"] = np.nan
    out["_SourceFormat"] = "LEGACY"
    return out


def _download_day(session: requests.Session, day: date) -> pd.DataFrame | None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached = CACHE_DIR / _filename(day)
    if cached.exists() and cached.stat().st_size > 1000:
        payload = cached.read_bytes()
    else:
        if day < UDIFF_START:
            month = day.strftime("%b").upper()
            filename = _filename(day)
            urls = [f"{base}/{day:%Y}/{month}/{filename}" for base in LEGACY_BASES]
        else:
            urls = [f"{BASE}/{_filename(day)}"]
        payload = None
        for url in urls:
            for attempt in range(3):
                try:
                    response = session.get(url, timeout=(10, 45))
                    if response.status_code == 404:
                        break
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt < 2:
                            time.sleep(2 ** (attempt + 1))
                            continue
                    response.raise_for_status()
                    candidate = response.content
                    if not candidate.startswith(b"PK"):
                        raise ValueError(f"NSE returned a non-ZIP response for {day}")
                    payload = candidate
                    cached.write_bytes(payload)
                    break
                except requests.RequestException:
                    if attempt == 2:
                        if url == urls[-1]:
                            raise
                        break
                    time.sleep(2 ** (attempt + 1))
            if payload is not None:
                break
        if payload is None:
            return None

    if not payload.startswith(b"PK"):
        raise ValueError(f"Cached NSE file is not a ZIP: {cached}")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        csv_files = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not csv_files:
            raise ValueError(f"No CSV found inside NSE archive for {day}")
        with archive.open(csv_files[0]) as source:
            frame = pd.read_csv(source, low_memory=False)
    if day < UDIFF_START:
        frame = _normalize_legacy_bhavcopy(frame, day)
    else:
        frame["_SourceFormat"] = "UDIFF"
    return frame

def get_latest_stock_futures_universe(lookback_calendar_days: int = 7) -> list[str]:
    """Get the active Stock-Futures universe from a fresh NSE Bhavcopy only.

    Never fall back to a static list or an old cached universe. If NSE has not
    published a recent file, fail closed so removed contracts are not retained.
    """
    session = requests.Session()
    session.headers.update(HEADERS)
    landing = session.get(REPORTS, timeout=(10, 30))
    landing.raise_for_status()
    today = _latest_completed_nse_trade_date()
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
            age_days = (today - day).days
            if age_days > lookback_calendar_days:
                raise RuntimeError(f"NSE Stock Futures universe is stale: latest file {day} is {age_days} days old.")
            print(f"NSE dynamic Stock Futures universe: {len(symbols)} symbols from {day} (age {age_days} calendar days)", flush=True)
            return sorted(symbols)
    raise RuntimeError("Could not find a recent NSE Stock Futures Bhavcopy in the lookback window.")


def load_nse_futures_history(tickers: list[str], lookback_days: int = 365, include_lot_size: bool = False, include_actual_close: bool = False, include_contract_history: bool = False):
    """Return back-adjusted front-month close, volume and OI panels.

    The selected contract is the nearest unexpired STF contract for each symbol
    and date. At every expiry roll, the previous history is shifted by the
    deferred-vs-front contract price difference observed on the prior trading
    date. This removes artificial roll gaps for pair signals.

    Lot size is the actual NSE NewBrdLotQty of the selected contract. The
    optional actual-close panel is unadjusted and must be used for current
    one-lot notional calculations; adjusted closes are for signals only.
    """
    wanted = {str(t).replace(".NS", "").strip().upper() for t in tickers}
    if not wanted:
        empty = pd.DataFrame()
        if include_lot_size and include_actual_close and include_contract_history:
            return empty, empty, empty, empty, empty, pd.DataFrame()
        if include_lot_size and include_actual_close:
            return empty, empty, empty, empty, empty
        if include_lot_size:
            return empty, empty, empty, empty
        return empty, empty, empty

    session = requests.Session()
    session.headers.update(HEADERS)
    print("Connecting to NSE reports page...", flush=True)
    landing = session.get(REPORTS, timeout=(10, 30))
    landing.raise_for_status()
    print(f"NSE reports page: HTTP {landing.status_code}", flush=True)

    today = _latest_completed_nse_trade_date()
    first_day = today - timedelta(days=max(lookback_days, 365))
    contract_frames = []
    attempted = downloaded = missing = 0
    available_bhavcopy_days: set[date] = set()

    day = first_day
    while day <= today:
        if day.weekday() < 5 or day in NSE_FO_SPECIAL_SESSIONS:
            attempted += 1
            try:
                frame = _download_day(session, day)
            except Exception as exc:
                raise RuntimeError(f"NSE Bhavcopy download failed for {day}: {exc}") from exc
            if frame is None or frame.empty:
                missing += 1
            else:
                downloaded += 1
                available_bhavcopy_days.add(day)
                required = {"TradDt", "TckrSymb", "FinInstrmTp", "XpryDt", "ClsPric",
                            "TtlTradgVol", "OpnIntrst", "NewBrdLotQty"}
                absent = required - set(frame.columns)
                if absent:
                    raise RuntimeError(f"NSE Bhavcopy schema changed on {day}; missing {sorted(absent)}")
                _validate_bhavcopy_trade_date(frame, day)
                types = frame["FinInstrmTp"].astype(str).str.strip().str.upper()
                frame = frame[(types == "STF") &
                              frame["TckrSymb"].astype(str).str.strip().str.upper().isin(wanted)].copy()
                if not frame.empty:
                    frame["TradeDate"] = pd.to_datetime(frame["TradDt"], errors="coerce")
                    frame["ExpiryDate"] = pd.to_datetime(frame["XpryDt"], errors="coerce")
                    frame["Close"] = pd.to_numeric(frame["ClsPric"], errors="coerce")
                    frame["Volume"] = pd.to_numeric(frame["TtlTradgVol"], errors="coerce").fillna(0)
                    frame["OpenInterest"] = pd.to_numeric(frame["OpnIntrst"], errors="coerce")
                    frame["LotSize"] = pd.to_numeric(frame["NewBrdLotQty"], errors="coerce")
                    frame["Symbol"] = frame["TckrSymb"].astype(str).str.strip().str.upper()
                    # Preserve exact source fields for audit of anomaly exclusions.
                    raw_columns = {
                        "Raw_TradDt": "TradDt",
                        "Raw_TckrSymb": "TckrSymb",
                        "Raw_FinInstrmTp": "FinInstrmTp",
                        "Raw_XpryDt": "XpryDt",
                        "Raw_ClsPric": "ClsPric",
                        "Raw_TtlTradgVol": "TtlTradgVol",
                        "Raw_OpnIntrst": "OpnIntrst",
                        "Raw_NewBrdLotQty": "NewBrdLotQty",
                    }
                    for output_column, source_column in raw_columns.items():
                        frame[output_column] = frame[source_column]
                    frame = frame.dropna(subset=["TradeDate", "ExpiryDate", "Close", "OpenInterest"])
                    # Legacy bhavcopy has no lot-size field; preserve its price/OI history
                    # without inventing a historical lot size. Current notional uses the
                    # latest UDiFF observation where NewBrdLotQty is available.
                    frame = frame[(frame["LotSize"].isna() | (frame["LotSize"] > 0)) & (frame["ExpiryDate"].dt.date >= day)]
                    if not frame.empty:
                        contract_frames.append(
                            frame[["TradeDate", "ExpiryDate", "Symbol", "Close", "Volume",
                                   "OpenInterest", "LotSize", *raw_columns.keys()]].copy()
                        )
            if attempted % 20 == 0:
                print(f"NSE history progress: {attempted} weekdays checked; {downloaded} files loaded; {missing} unavailable", flush=True)
            time.sleep(0.12)
        day += timedelta(days=1)

    _validate_bhavcopy_session_coverage(first_day, today, available_bhavcopy_days)

    if not contract_frames:
        raise RuntimeError("NSE returned no Stock Futures (STF) history for the requested universe.")

    contracts = pd.concat(contract_frames, ignore_index=True)
    contracts = contracts.drop_duplicates(["TradeDate", "Symbol", "ExpiryDate"], keep="last")
    contracts = contracts.sort_values(["Symbol", "TradeDate", "ExpiryDate"])

    # Select the nearest unexpired contract independently for every symbol/day.
    selected = contracts.sort_values(
        ["TradeDate", "Symbol", "ExpiryDate", "Volume"],
        ascending=[True, True, True, False]
    ).drop_duplicates(["TradeDate", "Symbol"], keep="first")
    selected = selected.sort_values(["Symbol", "TradeDate"]).reset_index(drop=True)
    selected["AdjustedClose"] = selected["Close"].astype(float)

    # Back-adjust prior observations at each roll. The gap is measured on
    # the previous trading date, when both old and incoming contracts should
    # normally coexist in the NSE Bhavcopy.
    roll_count = 0
    missing_roll_gap = []
    unsafe_roll_starts: dict[str, pd.Timestamp] = {}
    for symbol, group in selected.groupby("Symbol", sort=False):
        row_indices = group.index.tolist()
        for pos in range(1, len(row_indices)):
            current_idx, previous_idx = row_indices[pos], row_indices[pos - 1]
            current = selected.loc[current_idx]
            previous = selected.loc[previous_idx]
            if pd.Timestamp(current["ExpiryDate"]) == pd.Timestamp(previous["ExpiryDate"]):
                continue

            prior_date = previous["TradeDate"]
            old_expiry = previous["ExpiryDate"]
            new_expiry = current["ExpiryDate"]
            roll_gap = _find_roll_gap(
                contracts, symbol, old_expiry, new_expiry, prior_date,
                max_lookback_days=7,
            )
            if roll_gap is None:
                missing_roll_gap.append(f"{symbol}:{pd.Timestamp(current['TradeDate']).date()}")
                unsafe_roll_starts[symbol] = pd.Timestamp(current["TradeDate"])
                continue

            gap, overlap_date = roll_gap
            if overlap_date != pd.Timestamp(prior_date):
                print(
                    f"Roll overlap fallback: {symbol} {pd.Timestamp(current['TradeDate']).date()} "
                    f"used prior verified overlap {overlap_date.date()} (gap {gap:.4f})",
                    flush=True,
                )

            # Shift all observations before the roll by the observed contract gap.
            selected.loc[row_indices[:pos], "AdjustedClose"] += gap
            roll_count += 1

    if unsafe_roll_starts:
        examples = ", ".join(
            f"{symbol}:{start.date()}"
            for symbol, start in sorted(unsafe_roll_starts.items())[:30]
        )
        print(
            f"Resetting {len(unsafe_roll_starts)} symbol(s) to the first verified "
            f"continuous segment after an unresolved roll: {examples}",
            flush=True,
        )
    selected = _truncate_before_unsafe_roll(selected, unsafe_roll_starts)
    if selected.empty:
        raise RuntimeError(
            "No symbols remain after resetting unresolved futures-roll history. "
            "Refusing to scan discontinuous data."
        )

    selected = selected.sort_values(["TradeDate", "Symbol"])
    latest_trade_date = pd.Timestamp(selected["TradeDate"].max()).date()
    data_age_days = _validate_history_freshness(latest_trade_date)
    # Ten calendar days allow longer exchange holiday closures while still
    # rejecting stale cached histories. This is a safety bound, not proof
    # that every intervening trading session is present.
    print(
        f"NSE futures history freshness: latest TradeDate {latest_trade_date} "
        f"({data_age_days} calendar days old).", flush=True
    )
    close = selected.pivot(index="TradeDate", columns="Symbol", values="AdjustedClose").sort_index()
    if close.index.has_duplicates or close.columns.has_duplicates:
        raise RuntimeError("NSE adjusted futures panel contains duplicate dates or symbols.")
    # Reinsert every expected exchange session. Otherwise a day with no rows
    # for the selected universe disappears from the index and later statistics
    # can mistake a multi-session gap for one daily observation.
    expected_session_index = pd.DatetimeIndex(
        pd.to_datetime(_expected_nse_fo_sessions(first_day, today)),
        name="TradeDate",
    )
    close = close.reindex(expected_session_index)
    anomaly_symbols = _find_price_anomaly_symbols(close)
    if anomaly_symbols:
        audit_columns = [
            "TradeDate", "Symbol", "ExpiryDate", "Close", "Volume",
            "OpenInterest", "LotSize", "Raw_TradDt", "Raw_TckrSymb",
            "Raw_FinInstrmTp", "Raw_XpryDt", "Raw_ClsPric",
            "Raw_TtlTradgVol", "Raw_OpnIntrst", "Raw_NewBrdLotQty",
        ]
        anomaly_raw_rows = contracts.loc[
            contracts["Symbol"].isin(anomaly_symbols), audit_columns
        ].sort_values(["Symbol", "TradeDate", "ExpiryDate"])
        Path("output").mkdir(parents=True, exist_ok=True)
        anomaly_raw_rows.to_csv("output/anomaly_raw_bhavcopy_rows.csv", index=False)
        print(
            f"Saved {len(anomaly_raw_rows)} original NSE Bhavcopy contract rows "
            "for anomaly-excluded symbols: output/anomaly_raw_bhavcopy_rows.csv",
            flush=True,
        )
        examples = ", ".join(sorted(anomaly_symbols)[:30])
        print(
            f"Excluding {len(anomaly_symbols)} symbol(s) with invalid prices or unverified >25% daily moves "
            f"(possible corporate action/data anomaly): {examples}",
            flush=True
        )
        selected = selected.loc[~selected["Symbol"].isin(anomaly_symbols)].copy()
    if selected.empty:
        raise RuntimeError("No symbols remain after per-symbol price anomaly checks.")
    close = selected.pivot(index="TradeDate", columns="Symbol", values="AdjustedClose").sort_index().reindex(expected_session_index)
    actual_close = selected.pivot(index="TradeDate", columns="Symbol", values="Close").sort_index().reindex(expected_session_index)
    traded_volume = selected.pivot(index="TradeDate", columns="Symbol", values="Volume").sort_index().reindex(expected_session_index)
    open_interest = selected.pivot(index="TradeDate", columns="Symbol", values="OpenInterest").sort_index().reindex(expected_session_index)
    lot_size = selected.pivot(index="TradeDate", columns="Symbol", values="LotSize").sort_index().reindex(expected_session_index)

    before_history_filter = list(close.columns)
    close = close.dropna(axis=1, thresh=MIN_HISTORY_ROWS)
    excluded_short_history = sorted(set(before_history_filter) - set(close.columns))
    if excluded_short_history:
        examples = ", ".join(excluded_short_history[:30])
        extra = f" ... +{len(excluded_short_history) - 30} more" if len(excluded_short_history) > 30 else ""
        print(
            f"New/insufficient-history F&O symbols not pair-eligible yet (<{MIN_HISTORY_ROWS} trading rows): {examples}{extra}",
            flush=True
        )
    actual_close = actual_close.reindex(index=close.index, columns=close.columns)
    traded_volume = traded_volume.reindex(index=close.index, columns=close.columns)
    open_interest = open_interest.reindex(index=close.index, columns=close.columns)
    lot_size = lot_size.reindex(index=close.index, columns=close.columns)
    close = close.loc[:, sorted(close.columns)]
    actual_close = actual_close.loc[:, close.columns]
    traded_volume = traded_volume.loc[:, close.columns]
    open_interest = open_interest.loc[:, close.columns]
    lot_size = lot_size.loc[:, close.columns]

    print(f"NSE history summary: {downloaded} Bhavcopy files loaded; {missing} weekdays/holidays unavailable", flush=True)
    print(f"NSE front-month series back-adjusted: {roll_count} expiry rolls; data shape {close.shape}", flush=True)
    if close.shape[0] < MIN_HISTORY_ROWS or close.shape[1] < 2:
        raise RuntimeError(f"Insufficient NSE futures history: {close.shape}; need at least {MIN_HISTORY_ROWS} dates and 2 symbols.")
    if include_lot_size and include_actual_close and include_contract_history:
        return close, traded_volume, open_interest, lot_size, actual_close, contracts.copy()
    if include_lot_size and include_actual_close:
        return close, traded_volume, open_interest, lot_size, actual_close
    if include_lot_size:
        return close, traded_volume, open_interest, lot_size
    return close, traded_volume, open_interest
