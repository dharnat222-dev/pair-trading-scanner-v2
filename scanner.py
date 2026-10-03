"""
Professional Pair Trading Scanner V20 - OPTIMIZED + ACCURATE
===============================================================================
"""

print("STEP-1", flush=True)

import pandas as pd
print("STEP-2", flush=True)

import numpy as np
print("STEP-3", flush=True)

from datetime import datetime, timedelta
import os
import zipfile
import requests
import warnings
import concurrent.futures
import threading
import time
warnings.filterwarnings('ignore')

print("STEP-4", flush=True)

from pair_engine import *

print("STEP-5", flush=True)

try:
    from angel_api import AngelAPI
    print("STEP-6", flush=True)
except ImportError:
    print("❌ angel_api.py not found.")
    AngelAPI = None

print("STEP-7", flush=True)

# ==================== CONFIGURATION ====================
MAX_WORKERS = 3                  # 🔥 1 → 3 (parallel, rate-limit-safe with lock)
API_LOCK = threading.Lock()      # 🔥 NEW: Rate limit protection

# ==================== TELEGRAM ====================
try:
    from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_ENABLED
except ImportError:
    TELEGRAM_BOT_TOKEN = ""
    TELEGRAM_CHAT_ID = "953275457"
    TELEGRAM_ENABLED = True

print("STEP-8", flush=True)

def send_telegram_alert(pairs_df, alert_type="ENTRY"):
    print("🚀 send_telegram_alert CALLED", flush=True)
    print(f"Enabled: {TELEGRAM_ENABLED}", flush=True)
    print(f"Bot Token Present: {bool(TELEGRAM_BOT_TOKEN)}", flush=True)
    print(f"Chat ID: {TELEGRAM_CHAT_ID}", flush=True)

    if not TELEGRAM_ENABLED or not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("❌ Telegram config invalid", flush=True)
        return

    print("✅ Telegram config OK", flush=True)

    if pairs_df.empty:
        print("❌ No pairs to send", flush=True)
        return

    print(f"📨 Sending {len(pairs_df)} pairs", flush=True)

    if alert_type == "ENTRY":
        title = "🚨 *PAIRS TRADING ALERT* 🚨"
        footer = "✅ Ready to trade!"
    else:
        title = "📋 *WAITING LIST (Watch These Pairs)*"
        footer = "⏳ Wait for Z-Score to cross ±2.0"

    message = f"{title}\n" + "=" * 30 + "\n\n"
    count = 0
    for _, row in pairs_df.iterrows():
        if count >= 10:
            break
        t1 = row['Ticker1']
        t2 = row['Ticker2']
        zscore = row['Z_Score']
        net = row['Net_Score']
        quality = row['Trade_Quality']
        half_life = row.get('Half_Life', 999)

        action1 = row.get('Action1', 'NO TRADE')
        action2 = row.get('Action2', 'NO TRADE')

        if action1 == 'BUY' and action2 == 'SELL':
            action_line = f"🟩 BUY *{t1}*  &  🟥 SELL *{t2}*"
        elif action1 == 'SELL' and action2 == 'BUY':
            action_line = f"🟥 SELL *{t1}*  &  🟩 BUY *{t2}*"
        else:
            action_line = f"{action1} {t1} / {action2} {t2}"

        if alert_type == "WAIT":
            if zscore > 0:
                distance = ZSCORE_ENTRY - zscore
                need = f"Need Z ≥ +{ZSCORE_ENTRY}"
            else:
                distance = -ZSCORE_ENTRY - zscore
                need = f"Need Z ≤ -{ZSCORE_ENTRY}"
            distance_line = f"   📏 Distance: {distance:.2f} ({need})"
            half_life_line = f"   ⏳ Est. Wait: {half_life:.1f} days (Half-Life)" if half_life != 999 else "   ⏳ Est. Wait: Not mean-reverting"
        else:
            distance_line = ""
            half_life_line = f"   ⏳ Half-Life: {half_life:.1f} days" if half_life != 999 else ""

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

    if count == 0:
        return

    message += f"\n{footer}"
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': message, 'parse_mode': 'Markdown'}

    try:
        response = requests.post(url, data=payload, timeout=10)
        print(f"Status Code: {response.status_code}", flush=True)
        print(f"Response: {response.text}", flush=True)

        if response.status_code == 200:
            print("✅ Telegram message sent!", flush=True)
        else:
            print("❌ Telegram API Failed", flush=True)
    except Exception as e:
        print(f"❌ Telegram send error: {e}", flush=True)

# ==================== F&O STOCKS ====================
def get_ticker_universe():
    print("🔍 [STEP-9] Getting ticker universe...", flush=True)
    fno_stocks = get_fno_stocks_from_nse()

    print(f"🔍 NSE returned: {len(fno_stocks) if fno_stocks else 0} stocks", flush=True)

    if not fno_stocks or len(fno_stocks) < 50:
        print(f"⚠️ Fallback to STATIC_FNO_STOCKS ({len(STATIC_FNO_STOCKS)} stocks)", flush=True)
        fno_stocks = STATIC_FNO_STOCKS
    else:
        print(f"✅ Using NSE F&O list ({len(fno_stocks)} stocks)", flush=True)

    filtered = [s for s in fno_stocks if s not in BAD_TICKERS]
    print(f"📊 Final tickers: {len(filtered)} stocks", flush=True)
    return filtered

print("STEP-9", flush=True)
TICKERS = get_ticker_universe()
START_DATE = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE = datetime.now().strftime("%Y-%m-%d")

print(f"📊 Total stocks loaded: {len(TICKERS)}", flush=True)

# ==================== DATA FETCHING (PARALLEL + THREAD-SAFE + RETRY) ====================
def fetch_data_individual(tickers, start_date, end_date):
    print(f"    🚀 Fetching {len(tickers)} stocks with {MAX_WORKERS} workers...", flush=True)

    if AngelAPI is None:
        print("    ❌ AngelAPI not available. Exiting.", flush=True)
        return pd.DataFrame(), pd.DataFrame()

    chunk_size = max(1, len(tickers) // MAX_WORKERS)
    chunks = [tickers[i:i+chunk_size] for i in range(0, len(tickers), chunk_size)]

    close_data = {}
    oi_data = {}
    successful = 0
    failed = 0
    total = len(tickers)
    failed_symbols = []

    def fetch_chunk(chunk, worker_id):
        print(f"    [W{worker_id}] Creating AngelAPI instance...", flush=True)
        api = AngelAPI()

        local_close = {}
        local_oi = {}
        local_failed = []
        success_count = 0
        fail_count = 0

        for idx, ticker in enumerate(chunk, 1):
            clean = ticker.replace('.NS', '')

            try:
                # 🔥 FIX: Rate limit protection via lock
                with API_LOCK:
                    df = api.get_historical_data(
                        symbol=clean,
                        interval="ONE_DAY",
                        days=365
                    )
                    time.sleep(0.35)  # Angel One: max ~3 req/sec compliance

                if df is not None and not df.empty and len(df) > 20:
                    local_close[clean] = df['close']
                    # 🔥 FIX: Real volume instead of hardcoded zeros
                    if 'volume' in df.columns:
                        local_oi[clean] = df['volume']
                    else:
                        local_oi[clean] = pd.Series([0] * len(df), index=df.index)
                    print(f"    [W{worker_id}] ✅ {clean}: {len(df)} rows", flush=True)
                    success_count += 1
                else:
                    print(f"    [W{worker_id}] ⚠️ {clean}: Insufficient data", flush=True)
                    local_failed.append(clean)
                    fail_count += 1
            except Exception as e:
                print(f"    [W{worker_id}] ❌ {clean}: {str(e)[:50]}", flush=True)
                local_failed.append(clean)
                fail_count += 1

        return local_close, local_oi, local_failed, success_count, fail_count

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(fetch_chunk, chunk, i) for i, chunk in enumerate(chunks)]

        for future in concurrent.futures.as_completed(futures):
            try:
                close_chunk, oi_chunk, failed_chunk, succ, fail = future.result(timeout=300)
                close_data.update(close_chunk)
                oi_data.update(oi_chunk)
                failed_symbols.extend(failed_chunk)
                successful += succ
                failed += fail
            except Exception as e:
                print(f"    ⚠️ Worker error: {e}", flush=True)
                failed += 1

    # ===== RETRY PASS FOR FAILED SYMBOLS =====
    if failed_symbols:
        failed_symbols = sorted(set(failed_symbols))
        print(f"\n    🔄 Retrying {len(failed_symbols)} unique failed symbols...", flush=True)
        print("    ⏳ Cooling down for 10 seconds...", flush=True)
        time.sleep(10)

        api = AngelAPI()
        retry_success = 0

        for symbol in failed_symbols:
            print(f"    🔄 Retry: {symbol}...", flush=True)
            try:
                df = api.get_historical_data(
                    symbol=symbol,
                    interval="ONE_DAY",
                    days=365
                )
                if df is not None and not df.empty and len(df) > 20:
                    close_data[symbol] = df['close']
                    if 'volume' in df.columns:
                        oi_data[symbol] = df['volume']
                    else:
                        oi_data[symbol] = pd.Series([0] * len(df), index=df.index)
                    print(f"    ✅ Retry SUCCESS: {symbol} ({len(df)} rows)", flush=True)
                    retry_success += 1
                else:
                    print(f"    ❌ Retry FAILED: {symbol}", flush=True)
            except Exception as e:
                print(f"    ❌ Retry error {symbol}: {str(e)[:50]}", flush=True)

        successful += retry_success
        failed = total - successful

        print(f"    📊 Retry summary: {retry_success} recovered, {len(failed_symbols) - retry_success} still failed", flush=True)

    print(f"\n    📊 Fetch Summary: {successful} successful, {failed} failed out of {total}", flush=True)

    if successful == 0:
        print("    ❌ Angel API returned no data. Exiting.", flush=True)
        return pd.DataFrame(), pd.DataFrame()

    print(f"    ✅ Loaded {successful} stocks via Angel API", flush=True)

    close_df = pd.DataFrame(close_data)
    oi_df = pd.DataFrame(oi_data)

    close_df = close_df.dropna(how="all")
    oi_df = oi_df.dropna(how="all")

    common_idx = close_df.index.intersection(oi_df.index)
    if len(common_idx) > 0:
        close_df = close_df.loc[common_idx]
        oi_df = oi_df.loc[common_idx]

    print(f"    📅 Final Data Shape: Rows={len(close_df)}, Columns={len(close_df.columns)}", flush=True)
    return close_df, oi_df

# ==================== MAIN ====================
analyzer = PairAnalyzer()

def main():
    print("=" * 80, flush=True)
    print("🚀 PROFESSIONAL PAIR TRADING SCANNER V20 - OPTIMIZED", flush=True)
    print("=" * 80, flush=True)
    print(f"📋 FILTERS:", flush=True)
    print(f"   • Sector filter: ON", flush=True)
    print(f"   • Correlation ≥ {CORRELATION_THRESHOLD}", flush=True)
    print(f"   • Rolling Correlation (Window: {ZSCORE_WINDOW} days) ≥ 0.50", flush=True)
    print(f"   • Cointegration p ≤ {COINTEGRATION_THRESHOLD}", flush=True)
    print(f"   • Beta ({BETA_MIN}-{BETA_MAX})", flush=True)
    print(f"   • ADF p ≤ {ADF_THRESHOLD}", flush=True)
    print(f"   • Hurst < {HURST_THRESHOLD}", flush=True)                      # 🔥 NEW
    print(f"   • Half-Life ({HALF_LIFE_MIN}-{HALF_LIFE_MAX} days)", flush=True)  # 🔥 NEW
    print(f"   • Volatility ≤ {VOLATILITY_THRESHOLD}", flush=True)
    print(f"   • Min Liquidity ≥ {MIN_LIQUIDITY:,}", flush=True)              # 🔥 NEW
    print(f"   • Net Score ≥ {MIN_NET_SCORE}", flush=True)
    print(f"   • Z-Score ≥ ±{ZSCORE_ENTRY} for entry", flush=True)
    print("=" * 80, flush=True)

    t_start = time.time()

    print(f"\n📥 Fetching Futures data...", flush=True)
    close_prices, oi_data = fetch_data_individual(TICKERS, START_DATE, END_DATE)

    t_fetch_done = time.time()
    print(f"    ⏱️ Data fetch took: {(t_fetch_done - t_start):.1f}s ({(t_fetch_done - t_start)/60:.1f} min)", flush=True)

    if close_prices.empty:
        print("❌ No data available", flush=True)
        return

    print(f"\n✅ Loaded {len(close_prices.columns)} stocks", flush=True)
    print(f"\n🔍 Data Shape: Rows={len(close_prices)}, Columns={len(close_prices.columns)}", flush=True)

    expected = set(TICKERS)
    loaded = set(close_prices.columns)
    missing = sorted(expected - loaded)

    print(f"\n📊 Expected Stocks : {len(expected)}", flush=True)
    print(f"📊 Loaded Stocks   : {len(loaded)}", flush=True)
    print(f"📊 Missing Stocks  : {len(missing)}", flush=True)

    if missing:
        print("❌ Missing Symbols (first 20):", flush=True)
        for s in missing[:20]:
            print(f"   - {s}", flush=True)
        if len(missing) > 20:
            print(f"   ... and {len(missing) - 20} more", flush=True)

    tickers = sorted(close_prices.columns.tolist())

    if len(tickers) < 2:
        print("❌ Need at least 2 stocks", flush=True)
        return

    # ========== 🔥 SECTOR-BASED PRE-FILTERING (Major Speed Boost) ==========
    print(f"\n🔍 Building sector groups for pre-filtering...", flush=True)
    from collections import defaultdict

    sector_groups = defaultdict(list)
    for ticker in tickers:
        sector = get_sector(ticker + ".NS")
        if sector and sector != "UNKNOWN":
            sector_groups[sector].append(ticker)

    pairs = []
    pair_set = set()
    for sector, stocks_in_sector in sector_groups.items():
        for i in range(len(stocks_in_sector)):
            for j in range(i + 1, len(stocks_in_sector)):
                t1, t2 = sorted([stocks_in_sector[i], stocks_in_sector[j]])
                if (t1, t2) not in pair_set:
                    pair_set.add((t1, t2))
                    pairs.append((t1, t2))

    total_pairs = len(pairs)
    print(f"✅ Sector pre-filter applied: {total_pairs:,} pairs (within same sector only)", flush=True)
    # ========================================================================

    print(f"\n🔍 Scanning {total_pairs:,} pairs...", flush=True)

    t_scan_start = time.time()

    results = []
    counts = {
        'Sector': 0, 'Length': 0, 'Correlation': 0, 'RollCorr': 0,
        'Cointegration': 0, 'Beta': 0, 'ADF': 0,
        'Hurst': 0, 'HalfLife': 0, 'Liquidity': 0,          # 🔥 NEW keys
        'Volatility': 0, 'NetScore': 0, 'Error': 0,         # 🔥 Error added
        'Passed': 0
    }

    for i, (t1, t2) in enumerate(pairs):
        if (i+1) % 500 == 0:
            print(f"    Processing pair {i+1}/{total_pairs}...", flush=True)

        result, stage = analyzer.analyze_pair(t1, t2, close_prices, oi_data)

        if result is not None:
            results.append(result)
            counts['Passed'] += 1
        else:
            if stage in counts:
                counts[stage] += 1
            else:
                counts['Error'] += 1  # 🔥 Unknown stage fallback to Error

    t_scan_done = time.time()

    print("\n" + "="*60, flush=True)
    print("📊 FILTER-WISE PAIR COUNT REPORT:", flush=True)
    print("="*60, flush=True)
    print(f"🔄 Total pairs tested (same sector)  : {total_pairs:,}", flush=True)
    print(f"❌ Failed at Sector                   : {counts['Sector']:,}", flush=True)
    print(f"❌ Failed at Length/Data              : {counts['Length']:,}", flush=True)
    print(f"❌ Failed at Correlation (≥{CORRELATION_THRESHOLD})      : {counts['Correlation']:,}", flush=True)
    print(f"❌ Failed at Rolling Corr (≥0.50)     : {counts['RollCorr']:,}", flush=True)
    print(f"❌ Failed at Cointegration (p≤{COINTEGRATION_THRESHOLD}) : {counts['Cointegration']:,}", flush=True)
    print(f"❌ Failed at Beta (0.5-1.5)           : {counts['Beta']:,}", flush=True)
    print(f"❌ Failed at ADF (p≤0.10)             : {counts['ADF']:,}", flush=True)
    print(f"❌ Failed at Hurst (<{HURST_THRESHOLD})         : {counts['Hurst']:,}", flush=True)       # 🔥 NEW
    print(f"❌ Failed at Half-Life ({HALF_LIFE_MIN}-{HALF_LIFE_MAX}d)    : {counts['HalfLife']:,}", flush=True)  # 🔥 NEW
    print(f"❌ Failed at Liquidity (≥{MIN_LIQUIDITY:,})  : {counts['Liquidity']:,}", flush=True)  # 🔥 NEW
    print(f"❌ Failed at Volatility (≤0.60)       : {counts['Volatility']:,}", flush=True)
    print(f"❌ Failed at Net Score (≥{MIN_NET_SCORE})       : {counts['NetScore']:,}", flush=True)
    print(f"❌ Errors (exceptions)                : {counts['Error']:,}", flush=True)        # 🔥 NEW
    print("-" * 60, flush=True)
    print(f"✅ QUALIFIED PAIRS                     : {counts['Passed']:,}", flush=True)
    print("="*60, flush=True)
    print(f"⏱️ Pair scanning took: {(t_scan_done - t_scan_start):.1f}s ({(t_scan_done - t_scan_start)/60:.1f} min)", flush=True)

    df = pd.DataFrame(results)

    if not df.empty:
        df['MeanReversion_Prob'] = df.apply(get_mean_reversion_probability, axis=1)
        df['MeanReversion_Rating'] = df.apply(get_mean_reversion_rating, axis=1)
        df['Position_Size'] = df.apply(get_position_size, axis=1)
        df['Trade_Quality'] = df.apply(get_trade_quality, axis=1)
        df = df.sort_values(by=['Net_Score', 'Abs_Z'], ascending=[False, False])

        final_columns = [
            'Ticker1', 'Action1', 'Ticker2', 'Action2',
            'Net_Score', 'Z_Score', 'Abs_Z', 'Entry_Status',
            'Trade_Quality', 'MeanReversion_Rating', 'MeanReversion_Prob',
            'Hurst_Score', 'CADF_Score',
            'Hurst', 'CADF_Confidence', 'Correlation',
            'Rolling_Correlation', 'Cointegration_PValue',
            'ADF_Statistic', 'ADF_PValue', 'Beta', 'Alpha', 'Half_Life',
            'Position_Size', 'Volatility',
            'Spread', 'Rolling_Mean', 'Rolling_Std',
            'ZScore_Percentile', 'OI_1', 'OI_2',
            'ZScore_Window', 'Min_Net_Score_Required', 'ZScore_Entry_Threshold'
        ]

        df_entry = df[df['Entry_Status'] == '✅ ENTRY']
        df_wait = df[df['Entry_Status'] == '⏳ WAIT']

        output_dir = "output"
        os.makedirs(output_dir, exist_ok=True)

        df[final_columns].to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx ({len(df):,} pairs)", flush=True)

        if not df_entry.empty:
            df_entry[final_columns].to_excel(f"{output_dir}/pair_signals_entry.xlsx", index=False)
            print(f"    ✓ pair_signals_entry.xlsx ({len(df_entry):,} ENTRY pairs)", flush=True)
            send_telegram_alert(df_entry, alert_type="ENTRY")

        if not df_wait.empty:
            df_wait[final_columns].to_excel(f"{output_dir}/pair_signals_wait.xlsx", index=False)
            print(f"    ✓ pair_signals_wait.xlsx ({len(df_wait):,} WAIT pairs)", flush=True)
            df_wait_top10 = df_wait.nlargest(10, ['Net_Score', 'Abs_Z'])
            send_telegram_alert(df_wait_top10, alert_type="WAIT")

        df_top10 = df_entry.nlargest(10, ['Net_Score', 'Abs_Z']) if not df_entry.empty else df.nlargest(10, ['Net_Score', 'Abs_Z'])
        df_top10[final_columns].to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)
        print(f"    ✓ pair_signals_top10.xlsx ({len(df_top10)} best opportunities)", flush=True)

        with zipfile.ZipFile("pair_signals.zip", 'w', zipfile.ZIP_DEFLATED) as z:
            for f in os.listdir(output_dir):
                if f.endswith('.xlsx'):
                    z.write(os.path.join(output_dir, f), f)
        print(f"    ✅ pair_signals.zip created", flush=True)
    else:
        print("    ⚠️ No pairs found", flush=True)

    t_end = time.time()

    print("\n" + "=" * 80, flush=True)
    print("✅ SCAN COMPLETE!", flush=True)
    print(f"    Pairs tested: {total_pairs:,}", flush=True)
    print(f"    Qualified pairs: {len(results):,}", flush=True)
    if not df.empty:
        print(f"    ENTRY PAIRS: {len(df[df['Entry_Status'] == '✅ ENTRY']):,}", flush=True)
        print(f"    WAIT PAIRS: {len(df[df['Entry_Status'] == '⏳ WAIT']):,}", flush=True)
    print(f"\n⏱️ TOTAL TIME: {(t_end - t_start):.1f}s ({(t_end - t_start)/60:.1f} min)", flush=True)
    print(f"    Data Fetch: {(t_fetch_done - t_start):.1f}s", flush=True)
    print(f"    Pair Scan:  {(t_scan_done - t_scan_start):.1f}s", flush=True)
    print("=" * 80, flush=True)

if __name__ == "__main__":
    main()
    print("✅ GitHub Actions workflow finished successfully. Exiting now.", flush=True)