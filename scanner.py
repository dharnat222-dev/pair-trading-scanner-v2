
"""
Professional Pair Trading Scanner V21
- Thread-Safe AngelAPI Shared Instance
- Futures Data Fetch + Retry
- Telegram Environment Configuration
- Original Pair Strategy Preserved
- Original Telegram Message Format Preserved
"""

print("STEP-1", flush=True)

import os
import time
import zipfile
import threading
import warnings
import concurrent.futures
import requests

import pandas as pd
import numpy as np

from datetime import datetime, timedelta

warnings.filterwarnings("ignore")

print("STEP-2", flush=True)

from pair_engine import *

print("STEP-3", flush=True)

try:
    from angel_api import AngelAPI
    print("STEP-4: AngelAPI imported successfully", flush=True)
except ImportError as e:
    print(f"ERROR: angel_api.py import failed: {e}", flush=True)
    AngelAPI = None

print("STEP-5", flush=True)


# ==========================================================
# CONFIGURATION
# ==========================================================

MAX_WORKERS = 3

# Protect all Angel One historical API calls.
API_LOCK = threading.Lock()

# One shared API instance for all workers.
SHARED_API = None


# ==========================================================
# TELEGRAM CONFIGURATION
# ==========================================================

try:
    from config import (
        TELEGRAM_BOT_TOKEN as CONFIG_BOT_TOKEN,
        TELEGRAM_CHAT_ID as CONFIG_CHAT_ID,
        TELEGRAM_ENABLED as CONFIG_TELEGRAM_ENABLED
    )
except ImportError:
    CONFIG_BOT_TOKEN = ""
    CONFIG_CHAT_ID = ""
    CONFIG_TELEGRAM_ENABLED = True


# GitHub Secrets / Environment Variables take priority.
TELEGRAM_BOT_TOKEN = (
    os.getenv("TELEGRAM_BOT_TOKEN")
    or CONFIG_BOT_TOKEN
)

TELEGRAM_CHAT_ID = (
    os.getenv("TELEGRAM_CHAT_ID")
    or CONFIG_CHAT_ID
)

_env_enabled = os.getenv("TELEGRAM_ENABLED")

if _env_enabled is not None:
    TELEGRAM_ENABLED = _env_enabled.strip().lower() in (
        "true", "1", "yes", "on"
    )
else:
    TELEGRAM_ENABLED = CONFIG_TELEGRAM_ENABLED


print("STEP-6", flush=True)


# ==========================================================
# TELEGRAM ALERT
# ==========================================================

def send_telegram_alert(pairs_df, alert_type="ENTRY"):

    print("🚀 send_telegram_alert CALLED", flush=True)

    print(
        f"Enabled: {TELEGRAM_ENABLED}",
        flush=True
    )

    print(
        f"Bot Token Present: {bool(TELEGRAM_BOT_TOKEN)}",
        flush=True
    )

    print(
        f"Chat ID Present: {bool(TELEGRAM_CHAT_ID)}",
        flush=True
    )

    if (
        not TELEGRAM_ENABLED
        or not TELEGRAM_BOT_TOKEN
        or not TELEGRAM_CHAT_ID
    ):

        print(
            "❌ Telegram configuration invalid",
            flush=True
        )

        return False

    if pairs_df is None or pairs_df.empty:

        print(
            "❌ No pairs to send",
            flush=True
        )

        return False

    print(
        f"📨 Sending {len(pairs_df)} pairs",
        flush=True
    )

    if alert_type == "ENTRY":

        title = "🚨 *PAIRS TRADING ALERT* 🚨"
        footer = "✅ Ready to trade!"

    else:

        title = "📋 *WAITING LIST (Watch These Pairs)*"
        footer = "⏳ Wait for Z-Score to cross ±2.0"

    message = (
        f"{title}\n"
        + "=" * 30
        + "\n\n"
    )

    count = 0

    for _, row in pairs_df.iterrows():

        if count >= 10:
            break

        try:

            t1 = row["Ticker1"]
            t2 = row["Ticker2"]

            zscore = float(row["Z_Score"])
            net = row["Net_Score"]
            quality = row["Trade_Quality"]

            half_life = row.get("Half_Life", 999)

            action1 = row.get(
                "Action1",
                "NO TRADE"
            )

            action2 = row.get(
                "Action2",
                "NO TRADE"
            )

            if action1 == "BUY" and action2 == "SELL":

                action_line = (
                    f"🟩 BUY *{t1}*  &  🟥 SELL *{t2}*"
                )

            elif action1 == "SELL" and action2 == "BUY":

                action_line = (
                    f"🟥 SELL *{t1}*  &  🟩 BUY *{t2}*"
                )

            else:

                action_line = (
                    f"{action1} {t1} / {action2} {t2}"
                )

            if alert_type == "WAIT":

                if zscore > 0:

                    distance = ZSCORE_ENTRY - zscore
                    need = f"Need Z ≥ +{ZSCORE_ENTRY}"

                else:

                    distance = -ZSCORE_ENTRY - zscore
                    need = f"Need Z ≤ -{ZSCORE_ENTRY}"

                distance_line = (
                    f"   📏 Distance: {distance:.2f} ({need})"
                )

                if pd.notna(half_life) and half_life != 999:

                    half_life_line = (
                        f"   ⏳ Est. Wait: {half_life:.1f} "
                        "days (Half-Life)"
                    )

                else:

                    half_life_line = (
                        "   ⏳ Est. Wait: Not mean-reverting"
                    )

            else:

                distance_line = ""

                if pd.notna(half_life) and half_life != 999:

                    half_life_line = (
                        f"   ⏳ Half-Life: {half_life:.1f} days"
                    )

                else:

                    half_life_line = ""

            message += f"📊 *{t1}* ↔ *{t2}*\n"
            message += f"   Z-Score: {zscore:.2f}\n"
            message += f"   Net Score: {net}\n"
            message += f"   Quality: {quality}\n"
            message += f"   Action: {action_line}\n"

            if distance_line:
                message += distance_line + "\n"

            if half_life_line:
                message += half_life_line + "\n"

            message += "-" * 20 + "\n"

            count += 1

        except Exception as e:

            print(
                f"⚠️ Telegram formatting error: {e}",
                flush=True
            )

    if count == 0:

        print(
            "❌ No valid pair rows for Telegram",
            flush=True
        )

        return False

    message += f"\n{footer}"

    url = (
        "https://api.telegram.org/bot"
        f"{TELEGRAM_BOT_TOKEN}/sendMessage"
    )

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }

    try:

        response = requests.post(
            url,
            data=payload,
            timeout=20
        )

        print(
            f"Telegram HTTP Status: {response.status_code}",
            flush=True
        )

        try:
            result = response.json()
        except Exception:
            result = {}

        if response.status_code == 200 and result.get("ok"):

            print(
                "✅ Telegram message sent successfully!",
                flush=True
            )

            return True

        print(
            f"❌ Telegram API Failed: {result}",
            flush=True
        )

        return False

    except Exception as e:

        print(
            f"❌ Telegram send error: {e}",
            flush=True
        )

        return False


# ==========================================================
# F&O STOCK UNIVERSE
# ==========================================================

def get_ticker_universe():

    print(
        "🔍 [STEP-7] Getting ticker universe...",
        flush=True
    )

    try:

        fno_stocks = get_fno_stocks_from_nse()

    except Exception as e:

        print(
            f"⚠️ NSE F&O list error: {e}",
            flush=True
        )

        fno_stocks = []

    print(
        f"🔍 NSE returned: "
        f"{len(fno_stocks) if fno_stocks else 0} stocks",
        flush=True
    )

    if not fno_stocks or len(fno_stocks) < 50:

        print(
            f"⚠️ Fallback to STATIC_FNO_STOCKS "
            f"({len(STATIC_FNO_STOCKS)} stocks)",
            flush=True
        )

        fno_stocks = STATIC_FNO_STOCKS

    else:

        print(
            f"✅ Using NSE F&O list ({len(fno_stocks)} stocks)",
            flush=True
        )

    filtered = [
        normalize_ticker
        for normalize_ticker in (
            str(s).replace(".NS", "").strip().upper()
            for s in fno_stocks
        )
        if normalize_ticker not in BAD_TICKERS
    ]

    # Remove duplicates while preserving order.
    filtered = list(dict.fromkeys(filtered))

    print(
        f"📊 Final tickers: {len(filtered)} stocks",
        flush=True
    )

    return filtered


print("STEP-8", flush=True)

TICKERS = get_ticker_universe()

START_DATE = (
    datetime.now() - timedelta(days=365)
).strftime("%Y-%m-%d")

END_DATE = datetime.now().strftime("%Y-%m-%d")

print(
    f"📊 Total stocks loaded: {len(TICKERS)}",
    flush=True
)


# ==========================================================
# SHARED ANGEL API INITIALIZATION
# ==========================================================

def initialize_shared_api():

    global SHARED_API

    if AngelAPI is None:

        raise RuntimeError(
            "AngelAPI class is unavailable"
        )

    if SHARED_API is None:

        print(
            "🔐 Initializing shared AngelAPI...",
            flush=True
        )

        SHARED_API = AngelAPI()

    return SHARED_API


# ==========================================================
# DATA FETCHING
# ==========================================================

def fetch_data_individual(
    tickers,
    start_date,
    end_date
):

    print(
        f"\n🚀 Fetching {len(tickers)} stocks "
        f"with {MAX_WORKERS} workers...",
        flush=True
    )

    if AngelAPI is None:

        print(
            "❌ AngelAPI not available.",
            flush=True
        )

        return pd.DataFrame(), pd.DataFrame()

    if not tickers:

        print(
            "❌ No tickers available.",
            flush=True
        )

        return pd.DataFrame(), pd.DataFrame()

    # Initialize only once, before starting worker threads.
    try:

        api = initialize_shared_api()

    except Exception as e:

        print(
            f"❌ AngelAPI initialization failed: {e}",
            flush=True
        )

        return pd.DataFrame(), pd.DataFrame()

    chunk_size = max(
        1,
        (len(tickers) + MAX_WORKERS - 1) // MAX_WORKERS
    )

    chunks = [
        tickers[i:i + chunk_size]
        for i in range(0, len(tickers), chunk_size)
    ]

    close_data = {}
    oi_data = {}

    successful = 0
    failed = 0

    total = len(tickers)

    failed_symbols = []

    # ------------------------------------------------------
    # WORKER
    # ------------------------------------------------------

    def fetch_chunk(chunk, worker_id):

        print(
            f"[W{worker_id}] Starting {len(chunk)} stocks",
            flush=True
        )

        local_close = {}
        local_oi = {}
        local_failed = []

        success_count = 0
        fail_count = 0

        for idx, ticker in enumerate(chunk, 1):

            clean = str(ticker).replace(".NS", "").upper()

            try:

                # Every API request is protected.
                with API_LOCK:

                    df = api.get_historical_data(
                        symbol=clean,
                        interval="ONE_DAY",
                        days=365
                    )

                    # Keep a small additional delay.
                    time.sleep(0.35)

                if (
                    df is not None
                    and not df.empty
                    and len(df) > 20
                    and "close" in df.columns
                ):

                    local_close[clean] = df["close"]

                    # Preserving existing strategy input.
                    # This is candle volume, not exchange OI.
                    if "volume" in df.columns:

                        local_oi[clean] = df["volume"]

                    else:

                        local_oi[clean] = pd.Series(
                            [0] * len(df),
                            index=df.index
                        )

                    print(
                        f"[W{worker_id}] "
                        f"✅ {clean}: {len(df)} rows",
                        flush=True
                    )

                    success_count += 1

                else:

                    print(
                        f"[W{worker_id}] "
                        f"⚠️ {clean}: Insufficient data",
                        flush=True
                    )

                    local_failed.append(clean)
                    fail_count += 1

            except Exception as e:

                print(
                    f"[W{worker_id}] "
                    f"❌ {clean}: {str(e)[:200]}",
                    flush=True
                )

                local_failed.append(clean)
                fail_count += 1

        return (
            local_close,
            local_oi,
            local_failed,
            success_count,
            fail_count
        )

    # ------------------------------------------------------
    # PARALLEL WORKERS
    # ------------------------------------------------------

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = [
            executor.submit(
                fetch_chunk,
                chunk,
                i + 1
            )
            for i, chunk in enumerate(chunks)
        ]

        for future in concurrent.futures.as_completed(futures):

            try:

                (
                    close_chunk,
                    oi_chunk,
                    failed_chunk,
                    succ,
                    fail
                ) = future.result()

                close_data.update(close_chunk)
                oi_data.update(oi_chunk)

                failed_symbols.extend(failed_chunk)

                successful += succ
                failed += fail

            except Exception as e:

                print(
                    f"⚠️ Worker error: {e}",
                    flush=True
                )

    # ------------------------------------------------------
    # RETRY FAILED SYMBOLS
    # ------------------------------------------------------

    if failed_symbols:

        failed_symbols = sorted(
            set(failed_symbols)
        )

        print(
            f"\n🔄 Retrying {len(failed_symbols)} "
            "unique failed symbols...",
            flush=True
        )

        print(
            "⏳ Cooling down for 10 seconds...",
            flush=True
        )

        time.sleep(10)

        retry_success = 0

        for symbol in failed_symbols:

            print(
                f"🔄 Retry: {symbol}...",
                flush=True
            )

            try:

                # Retry also uses API_LOCK.
                with API_LOCK:

                    df = api.get_historical_data(
                        symbol=symbol,
                        interval="ONE_DAY",
                        days=365
                    )

                    time.sleep(0.50)

                if (
                    df is not None
                    and not df.empty
                    and len(df) > 20
                    and "close" in df.columns
                ):

                    close_data[symbol] = df["close"]

                    if "volume" in df.columns:

                        oi_data[symbol] = df["volume"]

                    else:

                        oi_data[symbol] = pd.Series(
                            [0] * len(df),
                            index=df.index
                        )

                    print(
                        f"✅ Retry SUCCESS: "
                        f"{symbol} ({len(df)} rows)",
                        flush=True
                    )

                    retry_success += 1

                else:

                    print(
                        f"❌ Retry FAILED: {symbol}",
                        flush=True
                    )

            except Exception as e:

                print(
                    f"❌ Retry error {symbol}: {str(e)[:200]}",
                    flush=True
                )

        successful += retry_success

        failed = total - successful

        print(
            f"📊 Retry summary: {retry_success} recovered, "
            f"{len(failed_symbols) - retry_success} still failed",
            flush=True
        )

    # ------------------------------------------------------
    # FINAL FETCH SUMMARY
    # ------------------------------------------------------

    print(
        f"\n📊 Fetch Summary: "
        f"{successful} successful, "
        f"{failed} failed out of {total}",
        flush=True
    )

    if successful == 0:

        print(
            "❌ Angel API returned no data. "
            "Pair analysis and Telegram alerts cannot run.",
            flush=True
        )

        return pd.DataFrame(), pd.DataFrame()

    print(
        f"✅ Loaded {successful} stocks via Angel API",
        flush=True
    )

    close_df = pd.DataFrame(close_data)
    oi_df = pd.DataFrame(oi_data)

    close_df = close_df.dropna(how="all")
    oi_df = oi_df.dropna(how="all")

    common_idx = close_df.index.intersection(
        oi_df.index
    )

    if len(common_idx) > 0:

        close_df = close_df.loc[common_idx]
        oi_df = oi_df.loc[common_idx]

    print(
        f"📅 Final Data Shape: "
        f"Rows={len(close_df)}, "
        f"Columns={len(close_df.columns)}",
        flush=True
    )

    return close_df, oi_df


# ==========================================================
# PAIR ANALYZER
# ==========================================================

analyzer = PairAnalyzer()


# ==========================================================
# MAIN
# ==========================================================

def main():

    print("=" * 80, flush=True)

    print(
        "🚀 PROFESSIONAL PAIR TRADING SCANNER V21",
        flush=True
    )

    print("=" * 80, flush=True)

    print("📋 FILTERS:", flush=True)

    print(
        f"   • Sector filter: ON",
        flush=True
    )

    print(
        f"   • Correlation ≥ {CORRELATION_THRESHOLD}",
        flush=True
    )

    print(
        f"   • Rolling Correlation "
        f"(Window: {ZSCORE_WINDOW} days) ≥ 0.50",
        flush=True
    )

    print(
        f"   • Cointegration p ≤ {COINTEGRATION_THRESHOLD}",
        flush=True
    )

    print(
        f"   • Beta ({BETA_MIN}-{BETA_MAX})",
        flush=True
    )

    print(
        f"   • ADF p ≤ {ADF_THRESHOLD}",
        flush=True
    )

    print(
        f"   • Hurst < {HURST_THRESHOLD}",
        flush=True
    )

    print(
        f"   • Half-Life ({HALF_LIFE_MIN}-{HALF_LIFE_MAX} days)",
        flush=True
    )

    print(
        f"   • Volatility ≤ {VOLATILITY_THRESHOLD}",
        flush=True
    )

    print(
        f"   • Min Liquidity ≥ {MIN_LIQUIDITY:,}",
        flush=True
    )

    print(
        f"   • Net Score ≥ {MIN_NET_SCORE}",
        flush=True
    )

    print(
        f"   • Z-Score ≥ ±{ZSCORE_ENTRY} for entry",
        flush=True
    )

    print("=" * 80, flush=True)

    t_start = time.time()

    # ------------------------------------------------------
    # FETCH FUTURES DATA
    # ------------------------------------------------------

    print(
        "\n📥 Fetching Futures data...",
        flush=True
    )

    close_prices, oi_data = fetch_data_individual(
        TICKERS,
        START_DATE,
        END_DATE
    )

    t_fetch_done = time.time()

    print(
        f"⏱️ Data fetch took: "
        f"{(t_fetch_done - t_start):.1f}s "
        f"({(t_fetch_done - t_start) / 60:.1f} min)",
        flush=True
    )

    if close_prices.empty:

        print(
            "❌ No data available. "
            "No pair analysis or Telegram alert was generated.",
            flush=True
        )

        return

    print(
        f"\n✅ Loaded {len(close_prices.columns)} stocks",
        flush=True
    )

    print(
        f"\n🔍 Data Shape: "
        f"Rows={len(close_prices)}, "
        f"Columns={len(close_prices.columns)}",
        flush=True
    )

    expected = set(TICKERS)
    loaded = set(close_prices.columns)

    missing = sorted(
        expected - loaded
    )

    print(
        f"\n📊 Expected Stocks : {len(expected)}",
        flush=True
    )

    print(
        f"📊 Loaded Stocks   : {len(loaded)}",
        flush=True
    )

    print(
        f"📊 Missing Stocks  : {len(missing)}",
        flush=True
    )

    if missing:

        print(
            "❌ Missing Symbols (first 20):",
            flush=True
        )

        for symbol in missing[:20]:

            print(
                f"   - {symbol}",
                flush=True
            )

        if len(missing) > 20:

            print(
                f"   ... and {len(missing) - 20} more",
                flush=True
            )

    tickers = sorted(
        close_prices.columns.tolist()
    )

    if len(tickers) < 2:

        print(
            "❌ Need at least 2 stocks",
            flush=True
        )

        return

    # ------------------------------------------------------
    # SECTOR PRE-FILTERING
    # ------------------------------------------------------

    print(
        "\n🔍 Building sector groups for pre-filtering...",
        flush=True
    )

    from collections import defaultdict

    sector_groups = defaultdict(list)

    for ticker in tickers:

        sector = get_sector(
            ticker + ".NS"
        )

        if sector and sector != "UNKNOWN":

            sector_groups[sector].append(ticker)

    pairs = []
    pair_set = set()

    for sector, stocks_in_sector in sector_groups.items():

        for i in range(len(stocks_in_sector)):

            for j in range(i + 1, len(stocks_in_sector)):

                t1, t2 = sorted(
                    [
                        stocks_in_sector[i],
                        stocks_in_sector[j]
                    ]
                )

                if (t1, t2) not in pair_set:

                    pair_set.add(
                        (t1, t2)
                    )

                    pairs.append(
                        (t1, t2)
                    )

    total_pairs = len(pairs)

    print(
        f"✅ Sector pre-filter applied: "
        f"{total_pairs:,} pairs "
        "(within same sector only)",
        flush=True
    )

    # ------------------------------------------------------
    # PAIR SCANNING
    # ------------------------------------------------------

    print(
        f"\n🔍 Scanning {total_pairs:,} pairs...",
        flush=True
    )

    t_scan_start = time.time()

    results = []

    counts = {
        "Sector": 0,
        "Length": 0,
        "Correlation": 0,
        "RollCorr": 0,
        "Cointegration": 0,
        "Beta": 0,
        "ADF": 0,
        "Hurst": 0,
        "HalfLife": 0,
        "Liquidity": 0,
        "Volatility": 0,
        "NetScore": 0,
        "Error": 0,
        "Passed": 0
    }

    for i, (t1, t2) in enumerate(pairs):

        if (i + 1) % 500 == 0:

            print(
                f"Processing pair {i + 1}/{total_pairs}...",
                flush=True
            )

        try:

            result, stage = analyzer.analyze_pair(
                t1,
                t2,
                close_prices,
                oi_data
            )

            if result is not None:

                results.append(result)
                counts["Passed"] += 1

            else:

                if stage in counts:

                    counts[stage] += 1

                else:

                    counts["Error"] += 1

        except Exception as e:

            counts["Error"] += 1

            print(
                f"⚠️ Pair analysis error "
                f"{t1}-{t2}: {str(e)[:150]}",
                flush=True
            )

    t_scan_done = time.time()

    # ------------------------------------------------------
    # FILTER REPORT
    # ------------------------------------------------------

    print("\n" + "=" * 60, flush=True)

    print(
        "📊 FILTER-WISE PAIR COUNT REPORT:",
        flush=True
    )

    print("=" * 60, flush=True)

    print(
        f"🔄 Total pairs tested (same sector) : {total_pairs:,}",
        flush=True
    )

    print(
        f"❌ Failed at Sector                 : {counts['Sector']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Length/Data            : {counts['Length']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Correlation            : {counts['Correlation']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Rolling Corr           : {counts['RollCorr']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Cointegration          : {counts['Cointegration']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Beta                   : {counts['Beta']:,}",
        flush=True
    )

    print(
        f"❌ Failed at ADF                    : {counts['ADF']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Hurst                  : {counts['Hurst']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Half-Life              : {counts['HalfLife']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Liquidity              : {counts['Liquidity']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Volatility             : {counts['Volatility']:,}",
        flush=True
    )

    print(
        f"❌ Failed at Net Score              : {counts['NetScore']:,}",
        flush=True
    )

    print(
        f"❌ Errors                            : {counts['Error']:,}",
        flush=True
    )

    print("-" * 60, flush=True)

    print(
        f"✅ QUALIFIED PAIRS                   : {counts['Passed']:,}",
        flush=True
    )

    print("=" * 60, flush=True)

    print(
        f"⏱️ Pair scanning took: "
        f"{(t_scan_done - t_scan_start):.1f}s "
        f"({(t_scan_done - t_scan_start) / 60:.1f} min)",
        flush=True
    )

    # ------------------------------------------------------
    # RESULTS
    # ------------------------------------------------------

    df = pd.DataFrame(results)

    if not df.empty:

        df["MeanReversion_Prob"] = df.apply(
            get_mean_reversion_probability,
            axis=1
        )

        df["MeanReversion_Rating"] = df.apply(
            get_mean_reversion_rating,
            axis=1
        )

        df["Position_Size"] = df.apply(
            get_position_size,
            axis=1
        )

        df["Trade_Quality"] = df.apply(
            get_trade_quality,
            axis=1
        )

        df = df.sort_values(
            by=["Net_Score", "Abs_Z"],
            ascending=[False, False]
        )

        final_columns = [
            "Ticker1",
            "Action1",
            "Ticker2",
            "Action2",
            "Net_Score",
            "Z_Score",
            "Abs_Z",
            "Entry_Status",
            "Trade_Quality",
            "MeanReversion_Rating",
            "MeanReversion_Prob",
            "Hurst_Score",
            "CADF_Score",
            "Hurst",
            "CADF_Confidence",
            "Correlation",
            "Rolling_Correlation",
            "Cointegration_PValue",
            "ADF_Statistic",
            "ADF_PValue",
            "Beta",
            "Alpha",
            "Half_Life",
            "Position_Size",
            "Volatility",
            "Spread",
            "Rolling_Mean",
            "Rolling_Std",
            "ZScore_Percentile",
            "OI_1",
            "OI_2",
            "ZScore_Window",
            "Min_Net_Score_Required",
            "ZScore_Entry_Threshold"
        ]

        # Do not allow a missing optional output column
        # to crash the entire scanner.
        for col in final_columns:

            if col not in df.columns:
                df[col] = np.nan

        df_entry = df[
            df["Entry_Status"] == "✅ ENTRY"
        ]

        df_wait = df[
            df["Entry_Status"] == "⏳ WAIT"
        ]

        output_dir = "output"

        os.makedirs(
            output_dir,
            exist_ok=True
        )

        df[final_columns].to_excel(
            f"{output_dir}/pair_signals_final.xlsx",
            index=False
        )

        print(
            f"✓ pair_signals_final.xlsx ({len(df):,} pairs)",
            flush=True
        )

        # --------------------------------------------------
        # ENTRY ALERT
        # --------------------------------------------------

        if not df_entry.empty:

            df_entry[final_columns].to_excel(
                f"{output_dir}/pair_signals_entry.xlsx",
                index=False
            )

            print(
                f"✓ pair_signals_entry.xlsx "
                f"({len(df_entry):,} ENTRY pairs)",
                flush=True
            )

            send_telegram_alert(
                df_entry,
                alert_type="ENTRY"
            )

        else:

            print(
                "ℹ️ No ENTRY pairs found.",
                flush=True
            )

        # --------------------------------------------------
        # WAIT ALERT
        # --------------------------------------------------

        if not df_wait.empty:

            df_wait[final_columns].to_excel(
                f"{output_dir}/pair_signals_wait.xlsx",
                index=False
            )

            print(
                f"✓ pair_signals_wait.xlsx "
                f"({len(df_wait):,} WAIT pairs)",
                flush=True
            )

            df_wait_top10 = df_wait.nlargest(
                10,
                ["Net_Score", "Abs_Z"]
            )

            send_telegram_alert(
                df_wait_top10,
                alert_type="WAIT"
            )

        else:

            print(
                "ℹ️ No WAIT pairs found.",
                flush=True
            )

        # --------------------------------------------------
        # TOP 10
        # --------------------------------------------------

        if not df_entry.empty:

            df_top10 = df_entry.nlargest(
                10,
                ["Net_Score", "Abs_Z"]
            )

        else:

            df_top10 = df.nlargest(
                10,
                ["Net_Score", "Abs_Z"]
            )

        df_top10[final_columns].to_excel(
            f"{output_dir}/pair_signals_top10.xlsx",
            index=False
        )

        print(
            f"✓ pair_signals_top10.xlsx "
            f"({len(df_top10)} best opportunities)",
            flush=True
        )

        # --------------------------------------------------
        # ZIP REPORT
        # --------------------------------------------------

        with zipfile.ZipFile(
            "pair_signals.zip",
            "w",
            zipfile.ZIP_DEFLATED
        ) as z:

            for filename in os.listdir(output_dir):

                if filename.endswith(".xlsx"):

                    z.write(
                        os.path.join(output_dir, filename),
                        filename
                    )

        print(
            "✅ pair_signals.zip created",
            flush=True
        )

    else:

        print(
            "⚠️ No pairs found after strategy filters.",
            flush=True
        )

    # ------------------------------------------------------
    # SCAN COMPLETE
    # ------------------------------------------------------

    t_end = time.time()

    print("\n" + "=" * 80, flush=True)

    print(
        "✅ SCAN COMPLETE!",
        flush=True
    )

    print(
        f"Pairs tested: {total_pairs:,}",
        flush=True
    )

    print(
        f"Qualified pairs: {len(results):,}",
        flush=True
    )

    if not df.empty:

        print(
            f"ENTRY PAIRS: "
            f"{len(df[df['Entry_Status'] == '✅ ENTRY'])}",
            flush=True
        )

        print(
            f"WAIT PAIRS: "
            f"{len(df[df['Entry_Status'] == '⏳ WAIT'])}",
            flush=True
        )

    print(
        f"\n⏱️ TOTAL TIME: "
        f"{(t_end - t_start):.1f}s "
        f"({(t_end - t_start) / 60:.1f} min)",
        flush=True
    )

    print(
        f"Data Fetch: {(t_fetch_done - t_start):.1f}s",
        flush=True
    )

    print(
        f"Pair Scan: {(t_scan_done - t_scan_start):.1f}s",
        flush=True
    )

    print("=" * 80, flush=True)


# ==========================================================
# ENTRY POINT
# ==========================================================

if __name__ == "__main__":

    try:

        main()

    except Exception as e:

        print(
            f"❌ SCANNER FATAL ERROR: {e}",
            flush=True
        )

        raise

    finally:

        print(
            "✅ GitHub Actions scanner process finished.",
            flush=True
        )
