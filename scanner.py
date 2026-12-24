"""
Professional Pair Trading Scanner V22
Original PairAnalyzer strategy retained; one combined Telegram report per run.
"""
import os, time, zipfile, threading, warnings, concurrent.futures, requests
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

warnings.filterwarnings("ignore")
from pair_engine import *

try:
    from angel_api import AngelAPI
except ImportError as e:
    print(f"ERROR: angel_api.py import failed: {e}", flush=True)
    AngelAPI = None

MAX_WORKERS = 3
API_LOCK = threading.Lock()
SHARED_API = None
TELEGRAM_MAX_LENGTH = 4000

try:
    from config import (
        TELEGRAM_BOT_TOKEN as CONFIG_BOT_TOKEN,
        TELEGRAM_CHAT_ID as CONFIG_CHAT_ID,
        TELEGRAM_ENABLED as CONFIG_TELEGRAM_ENABLED
    )
except ImportError:
    CONFIG_BOT_TOKEN, CONFIG_CHAT_ID, CONFIG_TELEGRAM_ENABLED = "", "", True

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or CONFIG_BOT_TOKEN
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID") or CONFIG_CHAT_ID
_env_enabled = os.getenv("TELEGRAM_ENABLED")
TELEGRAM_ENABLED = (
    _env_enabled.strip().lower() in ("true", "1", "yes", "on")
    if _env_enabled is not None else CONFIG_TELEGRAM_ENABLED
)


# ==========================================================
# SCORING / REPORT FUNCTIONS
# ==========================================================

def _safe_float(value, default):
    """Convert a value to a finite float; safely handle NaN and missing data."""
    try:
        result = float(value)
        return result if np.isfinite(result) else float(default)
    except (TypeError, ValueError, OverflowError):
        return float(default)


def get_mean_reversion_probability(row):
    """
    Heuristic mean-reversion quality score (0-100).
    This is NOT a statistically validated probability of winning.
    """
    hurst = _safe_float(row.get("Hurst", 0.5), 0.5)
    adf_p = _safe_float(row.get("ADF_PValue", 1.0), 1.0)
    coint_p = _safe_float(row.get("Cointegration_PValue", 1.0), 1.0)
    half_life = _safe_float(row.get("Half_Life", 999), 999)

    hurst_score = float(np.clip(1.0 - hurst, 0.0, 1.0))
    adf_score = float(np.clip(1.0 - adf_p, 0.0, 1.0))
    coint_score = float(np.clip(1.0 - coint_p, 0.0, 1.0))

    if 1.0 <= half_life <= 30.0:
        half_life_score = float(np.clip(1.0 - half_life / 60.0, 0.0, 1.0))
    else:
        half_life_score = 0.0

    score = (
        hurst_score * 0.30
        + adf_score * 0.30
        + coint_score * 0.25
        + half_life_score * 0.15
    )
    return round(float(np.clip(score * 100.0, 0.0, 100.0)), 2)


def get_mean_reversion_rating(row):
    score = get_mean_reversion_probability(row)
    if score >= 80:
        return "Excellent"
    if score >= 65:
        return "Strong"
    if score >= 50:
        return "Moderate"
    return "Weak"


def get_position_size(row):
    """
    Report placeholder only.
    Actual F&O quantity requires the current contract lot size and risk sizing.
    """
    return 1


def get_trade_quality(row):
    net_score = _safe_float(row.get("Net_Score", 0), 0)
    abs_z = _safe_float(row.get("Abs_Z", 0), 0)
    probability_score = get_mean_reversion_probability(row)

    if net_score >= 60 and abs_z >= 2.5 and probability_score >= 70:
        return "Excellent"
    if net_score >= 40 and abs_z >= 2.0 and probability_score >= 60:
        return "Good"
    if net_score >= 20:
        return "Average"
    return "Weak"


# ==========================================================
# ONE COMBINED TELEGRAM REPORT
# ==========================================================

def _format_rows(frame, section, limit):
    if frame is None or frame.empty or limit <= 0:
        return "No pairs in this section.\n"

    output = []
    for _, row in frame.head(limit).iterrows():
        try:
            t1, t2 = str(row.get("Ticker1", "?")), str(row.get("Ticker2", "?"))
            z = _safe_float(row.get("Z_Score", 0), 0)
            action1 = str(row.get("Action1", "NO TRADE"))
            action2 = str(row.get("Action2", "NO TRADE"))
            if action1 == "BUY" and action2 == "SELL":
                action = f"BUY {t1} & SELL {t2}"
            elif action1 == "SELL" and action2 == "BUY":
                action = f"SELL {t1} & BUY {t2}"
            else:
                action = f"{action1} {t1} / {action2} {t2}"

            output.extend([
                f"Pair: {t1} / {t2}",
                f"Z-Score: {z:.2f}",
                f"Net Score: {row.get('Net_Score', 'N/A')}",
                f"Quality: {row.get('Trade_Quality', 'N/A')}",
                f"Action: {action}",
            ])

            half_life = _safe_float(row.get("Half_Life", 999), 999)
            if np.isfinite(half_life) and half_life != 999:
                output.append(f"Half-Life: {half_life:.1f} days")

            if section == "WAIT":
                if z > 0:
                    distance, need = ZSCORE_ENTRY - z, f"Need Z >= +{ZSCORE_ENTRY}"
                else:
                    distance, need = -ZSCORE_ENTRY - z, f"Need Z <= -{ZSCORE_ENTRY}"
                output.append(f"Distance: {distance:.2f} ({need})")
            output.append("--------------------")
        except Exception as exc:
            print(f"Telegram formatting error: {exc}", flush=True)

    return "\n".join(output) + "\n"


def build_telegram_report(df_entry, df_wait, status="COMPLETE"):
    n_entry = 0 if df_entry is None else len(df_entry)
    n_wait = 0 if df_wait is None else len(df_wait)
    header = (
        "PAIR TRADING DAILY REPORT\n"
        f"Date: {datetime.now(IST).strftime('%d-%b-%Y %I:%M %p')}\n"
        f"Status: {status}\nENTRY: {n_entry} | WAITING: {n_wait}\n"
        "================================\n\n"
    )
    entry_limit, wait_limit = min(10, n_entry), min(10, n_wait)

    while True:
        entry_text = (
            _format_rows(df_entry, "ENTRY", entry_limit)
            if entry_limit else "No ENTRY signals today.\n"
        )
        wait_text = (
            _format_rows(df_wait, "WAIT", wait_limit)
            if wait_limit else "No WAITING pairs today.\n"
        )
        message = (
            header + "ENTRY SIGNALS\n--------------------\n" + entry_text
            + "\nWAITING LIST (TOP 10)\n--------------------\n"
            + wait_text + "\nEnd of report."
        )
        if len(message) <= TELEGRAM_MAX_LENGTH:
            return message
        if wait_limit:
            wait_limit -= 1
        elif entry_limit:
            entry_limit -= 1
        else:
            return (header + "ENTRY: No signals.\nWAITING: Report shortened.\nEnd.")[:TELEGRAM_MAX_LENGTH]


def send_telegram_report(df_entry=None, df_wait=None, status="COMPLETE"):
    print("Telegram combined report function called", flush=True)
    if not TELEGRAM_ENABLED or not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram disabled or configuration missing.", flush=True)
        return False

    message_text = build_telegram_report(df_entry, df_wait, status)
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        response = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "text": message_text},
            timeout=20
        )
        try:
            result = response.json()
        except Exception:
            result = {}
        if response.status_code == 200 and result.get("ok"):
            print("Combined Telegram report sent.", flush=True)
            return True
        print(f"Telegram API failed: {result}", flush=True)
    except Exception as exc:
        print(f"Telegram send error: {exc}", flush=True)
    return False


# ==========================================================
# F&O STOCK UNIVERSE
# ==========================================================

def get_ticker_universe():
    print("Getting ticker universe...", flush=True)
    try:
        fno_stocks = get_fno_stocks_from_nse()
    except Exception as exc:
        print(f"NSE F&O list error: {exc}", flush=True)
        fno_stocks = []

    if not fno_stocks or len(fno_stocks) < 50:
        print(f"Using STATIC_FNO_STOCKS ({len(STATIC_FNO_STOCKS)} stocks)", flush=True)
        fno_stocks = STATIC_FNO_STOCKS

    filtered = [
        str(s).replace(".NS", "").strip().upper()
        for s in fno_stocks
        if str(s).replace(".NS", "").strip().upper() not in BAD_TICKERS
    ]
    filtered = list(dict.fromkeys(filtered))
    print(f"Final tickers: {len(filtered)}", flush=True)
    return filtered


TICKERS = get_ticker_universe()
START_DATE = (datetime.now(IST) - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE = datetime.now(IST).strftime("%Y-%m-%d")


# ==========================================================
# ANGEL API + DATA FETCH
# ==========================================================

def initialize_shared_api():
    global SHARED_API
    if AngelAPI is None:
        raise RuntimeError("AngelAPI class unavailable")
    if SHARED_API is None:
        print("Initializing shared AngelAPI...", flush=True)
        SHARED_API = AngelAPI()
    return SHARED_API


def fetch_data_individual(tickers, start_date, end_date):
    print(f"Fetching {len(tickers)} stocks with {MAX_WORKERS} workers...", flush=True)
    if AngelAPI is None or not tickers:
        return pd.DataFrame(), pd.DataFrame()
    try:
        api = initialize_shared_api()
    except Exception as exc:
        print(f"AngelAPI initialization failed: {exc}", flush=True)
        return pd.DataFrame(), pd.DataFrame()

    chunk_size = max(1, (len(tickers) + MAX_WORKERS - 1) // MAX_WORKERS)
    chunks = [tickers[i:i + chunk_size] for i in range(0, len(tickers), chunk_size)]
    close_data, oi_data, failed_symbols = {}, {}, []

    def fetch_chunk(chunk, worker_id):
        local_close, local_oi, local_failed = {}, {}, []
        for ticker in chunk:
            symbol = str(ticker).replace(".NS", "").upper()
            try:
                with API_LOCK:
                    data = api.get_historical_data(symbol=symbol, interval="ONE_DAY", days=365)
                    time.sleep(0.35)
                if data is not None and not data.empty and len(data) > 20 and "close" in data.columns:
                    local_close[symbol] = data["close"]
                    local_oi[symbol] = (
                        data["volume"] if "volume" in data.columns
                        else pd.Series([0] * len(data), index=data.index)
                    )
                    print(f"[W{worker_id}] OK {symbol}: {len(data)} rows", flush=True)
                else:
                    local_failed.append(symbol)
                    print(f"[W{worker_id}] Insufficient data: {symbol}", flush=True)
            except Exception as exc:
                local_failed.append(symbol)
                print(f"[W{worker_id}] Failed {symbol}: {str(exc)[:180]}", flush=True)
        return local_close, local_oi, local_failed

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(fetch_chunk, chunk, i + 1) for i, chunk in enumerate(chunks)]
        for future in concurrent.futures.as_completed(futures):
            try:
                c, o, f = future.result()
                close_data.update(c)
                oi_data.update(o)
                failed_symbols.extend(f)
            except Exception as exc:
                print(f"Worker error: {exc}", flush=True)

    if failed_symbols:
        failed_symbols = sorted(set(failed_symbols))
        print(f"Retrying {len(failed_symbols)} failed symbols after cooldown...", flush=True)
        time.sleep(10)
        for symbol in failed_symbols:
            try:
                with API_LOCK:
                    data = api.get_historical_data(symbol=symbol, interval="ONE_DAY", days=365)
                    time.sleep(0.50)
                if data is not None and not data.empty and len(data) > 20 and "close" in data.columns:
                    close_data[symbol] = data["close"]
                    oi_data[symbol] = (
                        data["volume"] if "volume" in data.columns
                        else pd.Series([0] * len(data), index=data.index)
                    )
                    print(f"Retry success: {symbol}", flush=True)
                else:
                    print(f"Retry failed: {symbol}", flush=True)
            except Exception as exc:
                print(f"Retry error {symbol}: {str(exc)[:180]}", flush=True)

    print(f"Fetch summary: {len(close_data)} successful, {len(set(tickers) - set(close_data))} failed", flush=True)
    if not close_data:
        return pd.DataFrame(), pd.DataFrame()

    close_df = pd.DataFrame(close_data).dropna(how="all")
    oi_df = pd.DataFrame(oi_data).dropna(how="all")
    common_index = close_df.index.intersection(oi_df.index)
    if len(common_index):
        close_df, oi_df = close_df.loc[common_index], oi_df.loc[common_index]
    print(f"Final data shape: {close_df.shape}", flush=True)
    return close_df, oi_df


# ==========================================================
# PAIR ANALYSIS
# ==========================================================

analyzer = PairAnalyzer()


def main():
    print("=" * 80, flush=True)
    print("PROFESSIONAL PAIR TRADING SCANNER V22", flush=True)
    print("=" * 80, flush=True)
    print("Filters:", flush=True)
    print(f"Correlation >= {CORRELATION_THRESHOLD}", flush=True)
    print(f"Rolling correlation window: {ZSCORE_WINDOW}", flush=True)
    print(f"Cointegration p <= {COINTEGRATION_THRESHOLD}", flush=True)
    print(f"Beta: {BETA_MIN}-{BETA_MAX}", flush=True)
    print(f"ADF p <= {ADF_THRESHOLD}", flush=True)
    print(f"Hurst < {HURST_THRESHOLD}", flush=True)
    print(f"Half-Life: {HALF_LIFE_MIN}-{HALF_LIFE_MAX}", flush=True)
    print(f"Volatility <= {VOLATILITY_THRESHOLD}", flush=True)
    print(f"Min liquidity >= {MIN_LIQUIDITY:,}", flush=True)
    print(f"Net score >= {MIN_NET_SCORE}", flush=True)
    print(f"Z-score entry threshold: +/-{ZSCORE_ENTRY}", flush=True)

    start_time = time.time()
    df_entry, df_wait = pd.DataFrame(), pd.DataFrame()
    status = "COMPLETE"

    print("Fetching market data...", flush=True)
    close_prices, oi_data = fetch_data_individual(TICKERS, START_DATE, END_DATE)
    fetch_done = time.time()

    if close_prices.empty:
        status = "SCAN FAILED - DATA UNAVAILABLE"
        print("No market data; scan failed.", flush=True)
        send_telegram_report(df_entry, df_wait, status)
        return

    tickers = sorted(close_prices.columns.tolist())
    print(f"Loaded {len(tickers)} stocks.", flush=True)
    if len(tickers) < 2:
        status = "SCAN FAILED - LESS THAN 2 STOCKS"
        send_telegram_report(df_entry, df_wait, status)
        return

    from collections import defaultdict
    sector_groups = defaultdict(list)
    for ticker in tickers:
        sector = get_sector(ticker + ".NS")
        if sector and sector != "UNKNOWN":
            sector_groups[sector].append(ticker)

    pairs, pair_set = [], set()
    for sector, members in sector_groups.items():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                t1, t2 = sorted([members[i], members[j]])
                if (t1, t2) not in pair_set:
                    pair_set.add((t1, t2))
                    pairs.append((t1, t2))

    total_pairs = len(pairs)
    print(f"Same-sector pairs to scan: {total_pairs}", flush=True)

    results = []
    counts = {
        "Sector": 0, "Length": 0, "Correlation": 0, "RollCorr": 0,
        "Cointegration": 0, "Beta": 0, "ADF": 0, "Hurst": 0,
        "HalfLife": 0, "Liquidity": 0, "Volatility": 0,
        "NetScore": 0, "Error": 0, "Passed": 0
    }
    scan_start = time.time()

    for index, (t1, t2) in enumerate(pairs):
        if (index + 1) % 500 == 0:
            print(f"Processing {index + 1}/{total_pairs}", flush=True)
        try:
            result, stage = analyzer.analyze_pair(t1, t2, close_prices, oi_data)
            if result is not None:
                results.append(result)
                counts["Passed"] += 1
            elif stage in counts:
                counts[stage] += 1
            else:
                counts["Error"] += 1
        except Exception as exc:
            counts["Error"] += 1
            print(f"Pair error {t1}-{t2}: {str(exc)[:150]}", flush=True)

    scan_done = time.time()
    print("FILTER REPORT", flush=True)
    print(f"Pairs tested: {total_pairs}; Qualified: {len(results)}", flush=True)
    for key, value in counts.items():
        print(f"{key}: {value}", flush=True)

    df = pd.DataFrame(results)
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    if not df.empty:
        df["MeanReversion_Prob"] = df.apply(get_mean_reversion_probability, axis=1)
        df["MeanReversion_Rating"] = df.apply(get_mean_reversion_rating, axis=1)
        df["Position_Size"] = df.apply(get_position_size, axis=1)
        df["Trade_Quality"] = df.apply(get_trade_quality, axis=1)
        df = df.sort_values(by=["Net_Score", "Abs_Z"], ascending=[False, False])

        final_columns = [
            "Ticker1", "Action1", "Ticker2", "Action2", "Net_Score", "Z_Score",
            "Abs_Z", "Entry_Status", "Trade_Quality", "MeanReversion_Rating",
            "MeanReversion_Prob", "Hurst_Score", "CADF_Score", "Hurst",
            "CADF_Confidence", "Correlation", "Rolling_Correlation",
            "Cointegration_PValue", "ADF_Statistic", "ADF_PValue", "Beta",
            "Alpha", "Half_Life", "Position_Size", "Volatility", "Spread",
            "Rolling_Mean", "Rolling_Std", "ZScore_Percentile", "OI_1", "OI_2",
            "ZScore_Window", "Min_Net_Score_Required", "ZScore_Entry_Threshold"
        ]
        for column in final_columns:
            if column not in df.columns:
                df[column] = np.nan

        df_entry = df[df["Entry_Status"] == "✅ ENTRY"].copy()
        df_wait = df[df["Entry_Status"] == "⏳ WAIT"].copy()

        df[final_columns].to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        if not df_entry.empty:
            df_entry[final_columns].to_excel(f"{output_dir}/pair_signals_entry.xlsx", index=False)
        if not df_wait.empty:
            df_wait[final_columns].to_excel(f"{output_dir}/pair_signals_wait.xlsx", index=False)

        best = (
            df_entry.nlargest(10, ["Net_Score", "Abs_Z"])
            if not df_entry.empty
            else df.nlargest(10, ["Net_Score", "Abs_Z"])
        )
        best[final_columns].to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)

        with zipfile.ZipFile("pair_signals.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for filename in os.listdir(output_dir):
                if filename.endswith(".xlsx"):
                    archive.write(os.path.join(output_dir, filename), filename)
        print("Excel and ZIP reports created.", flush=True)
    else:
        print("NO PAIRS FOUND after strategy filters.", flush=True)

    if df.empty:
        status = "COMPLETE - NO PAIRS FOUND"
    send_telegram_report(df_entry, df_wait, status)

    print("=" * 80, flush=True)
    print("SCAN COMPLETE", flush=True)
    print(f"Pairs tested: {total_pairs}", flush=True)
    print(f"Qualified: {len(results)} | ENTRY: {len(df_entry)} | WAIT: {len(df_wait)}", flush=True)
    print(f"Data fetch: {fetch_done - start_time:.1f}s", flush=True)
    print(f"Pair scan: {scan_done - scan_start:.1f}s", flush=True)
    print(f"Total: {time.time() - start_time:.1f}s", flush=True)
    print("=" * 80, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"SCANNER FATAL ERROR: {exc}", flush=True)
        try:
            send_telegram_report(
                pd.DataFrame(), pd.DataFrame(),
                status=f"SCAN FAILED - {str(exc)[:160]}"
            )
        except Exception as telegram_exc:
            print(f"Failure report error: {telegram_exc}", flush=True)
        raise
    finally:
        print("GitHub Actions scanner process finished.", flush=True)
