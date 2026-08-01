"""
Professional Pair Trading Scanner V17.2 - FUTURES DATA
===============================================================================
- Uses Angel One API for Futures Historical Data
- All filters (Sector, Correlation, Cointegration, Beta, ADF, Volatility, Liquidity)
- Telegram alerts for ENTRY and WAIT
- WAIT pairs show BUY/SELL direction
- Runs once and exits
- NO yfinance fallback
- DEBUG: Data shape, row counts, and null values
"""

# ============ STEP 1 ============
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
import time
warnings.filterwarnings('ignore')

print("STEP-4", flush=True)

# ============ IMPORT FROM PAIR ENGINE ============
from pair_engine import *

print("STEP-5", flush=True)

# ============ IMPORT ANGEL API ============
try:
    from angel_api import AngelAPI
    print("STEP-6", flush=True)
except ImportError:
    print("❌ angel_api.py not found.")
    AngelAPI = None

# ==================== CONFIGURATION ====================
MAX_WORKERS = 2  # Parallel workers for data fetch

# ==================== TELEGRAM ====================
try:
    from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_ENABLED
except ImportError:
    TELEGRAM_BOT_TOKEN = ""
    TELEGRAM_CHAT_ID = "953275457"
    TELEGRAM_ENABLED = True

def send_telegram_alert(pairs_df, alert_type="ENTRY"):
    if not TELEGRAM_ENABLED or not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    if pairs_df.empty:
        return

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
            half_life_line = f"   ⏳ Est. Wait: {half_life:.1f} days (Half-Life)" if half_life != 999 else ""
        else:
            distance_line = ""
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

    if count == 0:
        return

    message += f"\n{footer}"
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': message, 'parse_mode': 'Markdown'}
    try:
        response = requests.post(url, data=payload, timeout=10)
        if response.status_code == 200:
            print(f"✅ Telegram {alert_type} alert sent!")
    except Exception as e:
        print(f"⚠️ Telegram error: {e}")

# ==================== F&O STOCKS ====================
def get_ticker_universe():
    fno_stocks = get_fno_stocks_from_nse()
    
    # ========== DEBUG: Check NSE response ==========
    print(f"🔍 NSE returned: {len(fno_stocks) if fno_stocks else 0} stocks")
    
    if not fno_stocks or len(fno_stocks) < 50:
        print(f"⚠️ Fallback to STATIC_FNO_STOCKS ({len(STATIC_FNO_STOCKS)} stocks)")
        fno_stocks = STATIC_FNO_STOCKS
    else:
        print(f"✅ Using NSE F&O list ({len(fno_stocks)} stocks)")
    
    # Remove bad tickers
    filtered = [s for s in fno_stocks if s not in BAD_TICKERS]
    print(f"📊 Final tickers: {len(filtered)} stocks (removed {len(fno_stocks) - len(filtered)} bad tickers)")
    
    return filtered

TICKERS = get_ticker_universe()
START_DATE = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE = datetime.now().strftime("%Y-%m-%d")

print(f"📊 Total stocks loaded: {len(TICKERS)}")

# ==================== DATA FETCHING (Parallel + Per-Worker Login) ====================
def fetch_data_individual(tickers, start_date, end_date):
    """Fetch Futures data using Angel One API - PER-WORKER LOGIN + PARTITION"""
    print(f"    🚀 Fetching {len(tickers)} stocks with {MAX_WORKERS} workers...")

    if AngelAPI is None:
        print("    ❌ AngelAPI not available. Exiting.")
        return pd.DataFrame(), pd.DataFrame()

    # Partition stocks into chunks for each worker
    chunk_size = max(1, len(tickers) // MAX_WORKERS)
    chunks = [tickers[i:i+chunk_size] for i in range(0, len(tickers), chunk_size)]
    
    close_data = {}
    volume_data = {}
    successful = 0
    failed = 0
    total = len(tickers)

    def fetch_chunk(chunk, worker_id):
        """Fetch a chunk of stocks using a dedicated AngelAPI instance"""
        # Each worker creates its own API instance and logs in
        api = AngelAPI()
        if not api.login():
            print(f"    ❌ Worker {worker_id}: Login failed")
            return {}, {}, 0, len(chunk)

        local_close = {}
        local_volume = {}
        success_count = 0
        fail_count = 0

        for idx, ticker in enumerate(chunk, 1):
            clean = ticker.replace('.NS', '')

            try:
                print(f"    [W{worker_id}] 🔄 {clean}...")
                df = api.get_historical_data(
                    symbol=clean,
                    exchange="NFO",
                    interval="ONE_DAY",
                    from_date=start_date,
                    to_date=end_date
                )
                if df is not None and not df.empty and len(df) > 20:
                    local_close[clean] = df['close']
                    local_volume[clean] = df['volume'] if 'volume' in df.columns else pd.Series([1000000] * len(df), index=df.index)
                    print(f"    [W{worker_id}] ✅ {clean}: {len(df)} rows")
                    success_count += 1
                else:
                    print(f"    [W{worker_id}] ⚠️ {clean}: Insufficient data")
                    fail_count += 1
            except Exception as e:
                print(f"    [W{worker_id}] ❌ {clean}: {str(e)[:50]}")
                fail_count += 1

        return local_close, local_volume, success_count, fail_count

    # Launch workers
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(fetch_chunk, chunk, i) for i, chunk in enumerate(chunks)]
        
        for future in concurrent.futures.as_completed(futures):
            try:
                close_chunk, volume_chunk, succ, fail = future.result(timeout=120)  # per worker timeout
                close_data.update(close_chunk)
                volume_data.update(volume_chunk)
                successful += succ
                failed += fail
            except Exception as e:
                print(f"    ⚠️ Worker error: {e}")
                failed += 1

    print(f"\n    📊 Fetch Summary: {successful} successful, {failed} failed out of {total}")
    
    if successful == 0:
        print("    ❌ Angel API returned no data. Exiting.")
        return pd.DataFrame(), pd.DataFrame()

    print(f"    ✅ Loaded {successful} stocks via Angel API")

    close_df = pd.DataFrame(close_data)
    volume_df = pd.DataFrame(volume_data)
    close_df = close_df.dropna(how="all")
    volume_df = volume_df.dropna(how="all")

    common_idx = close_df.index.intersection(volume_df.index)
    if len(common_idx) > 0:
        close_df = close_df.loc[common_idx]
        volume_df = volume_df.loc[common_idx]

    print(f"    📅 Final Data Shape: Rows={len(close_df)}, Columns={len(close_df.columns)}")
    return close_df, volume_df

# ==================== WRAPPER FUNCTIONS FOR SCANNER ====================
# Initialize analyzer once
analyzer = PairAnalyzer()

def analyze_pair_debug(ticker1, ticker2, close_prices, volume_data):
    """Wrapper for pair_engine's analyze_pair with debug info"""
    result, stage = analyzer.analyze_pair(ticker1, ticker2, close_prices, volume_data)
    if result is None:
        return None, stage
    return result, stage

# ==================== MAIN SCANNER ====================
def main():
    print("=" * 80)
    print("🚀 PROFESSIONAL PAIR TRADING SCANNER V17.4 - PARALLEL FETCH")
    print("=" * 80)
    print(f"📋 FILTERS (SAME AS PAIR ENGINE):")
    print(f"   • Sector filter: ON")
    print(f"   • Correlation ≥ {CORRELATION_THRESHOLD}")
    print(f"   • Rolling Correlation (Window: {ZSCORE_WINDOW} days) ≥ 0.50")
    print(f"   • Cointegration p ≤ {COINTEGRATION_THRESHOLD}")
    print(f"   • Beta ({BETA_MIN}-{BETA_MAX})")
    print(f"   • ADF p ≤ {ADF_THRESHOLD}")
    print(f"   • Volatility ≤ {VOLATILITY_THRESHOLD}")
    print(f"   • Liquidity ≥ {LIQUIDITY_THRESHOLD}")
    print(f"   • Net Score ≥ {MIN_NET_SCORE}")
    print(f"   • Z-Score ≥ ±{ZSCORE_ENTRY} for entry")
    print("=" * 80)

    print(f"\n📥 Fetching Futures data...")
    close_prices, volume_data = fetch_data_individual(TICKERS, START_DATE, END_DATE)

    if close_prices.empty:
        print("❌ No data available")
        return

    print(f"\n✅ Loaded {len(close_prices.columns)} stocks")

    # ========== DEBUG: Check data shape ==========
    print(f"\n🔍 Data Shape:")
    print(f"   Rows: {len(close_prices)}")
    print(f"   Columns: {len(close_prices.columns)}")

    print("\n🔍 Row count per ticker (first 10):")
    for c in close_prices.columns[:10]:
        print(f"   {c}: {close_prices[c].count()} rows")

    print("\n🔍 First 5 dates:")
    print(close_prices.index[:5])

    print("\n🔍 Last 5 dates:")
    print(close_prices.index[-5:])

    print("\n🔍 Stocks with most null values (top 20):")
    print(close_prices.isna().sum().sort_values(ascending=False).head(20))

    print("\n🔍 Stocks with least data (top 20):")
    print(close_prices.count().sort_values().head(20))

    tickers = list(close_prices.columns)

    if len(tickers) < 2:
        print("❌ Need at least 2 stocks")
        return

    pairs = [(tickers[i], tickers[j]) for i in range(len(tickers)) for j in range(i+1, len(tickers))]
    total_pairs = len(pairs)
    print(f"\n🔍 Scanning {total_pairs:,} pairs...")

    results = []
    counts = {
        'Sector': 0, 'Length': 0, 'Correlation': 0, 'RollCorr': 0,
        'Cointegration': 0, 'Beta': 0, 'ADF': 0, 'Volatility': 0,
        'Liquidity': 0, 'NetScore': 0, 'Passed': 0
    }

    for i, (t1, t2) in enumerate(pairs):
        if (i+1) % 1000 == 0:
            print(f"    Processing pair {i+1}/{total_pairs}...")

        result, stage = analyzer.analyze_pair(t1, t2, close_prices, volume_data)

        if result is not None:
            results.append(result)
            counts['Passed'] += 1
        else:
            if stage in counts:
                counts[stage] += 1
            elif stage == 'Sector':
                counts['Sector'] += 1
            elif stage in ['Length', 'Correlation', 'RollCorr', 'Cointegration', 'Beta', 'ADF', 'Volatility', 'Liquidity', 'NetScore']:
                counts[stage] += 1
            else:
                counts['Length'] += 1

    # Print debug report
    print("\n" + "="*60)
    print("📊 FILTER-WISE PAIR COUNT REPORT:")
    print("="*60)
    print(f"🔄 Total pairs tested              : {total_pairs:,}")
    print(f"❌ Failed at Sector                : {counts['Sector']:,}")
    print(f"❌ Failed at Length/Data           : {counts['Length']:,}")
    print(f"❌ Failed at Correlation (≥{CORRELATION_THRESHOLD})   : {counts['Correlation']:,}")
    print(f"❌ Failed at Rolling Corr (≥0.50)  : {counts['RollCorr']:,}")
    print(f"❌ Failed at Cointegration (p≤{COINTEGRATION_THRESHOLD}): {counts['Cointegration']:,}")
    print(f"❌ Failed at Beta (0.5-1.5)        : {counts['Beta']:,}")
    print(f"❌ Failed at ADF (p≤0.10)          : {counts['ADF']:,}")
    print(f"❌ Failed at Volatility (≤0.60)    : {counts['Volatility']:,}")
    print(f"❌ Failed at Liquidity (≥50k)      : {counts['Liquidity']:,}")
    print(f"❌ Failed at Net Score (≥{MIN_NET_SCORE})   : {counts['NetScore']:,}")
    print("-" * 60)
    print(f"✅ QUALIFIED PAIRS                  : {counts['Passed']:,}")
    print("="*60)

    # Create DataFrame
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
            'Hurst_Score', 'CADF_Score', 'Correlation_Score',
            'Hurst', 'CADF_Confidence', 'Correlation',
            'Rolling_Correlation', 'Cointegration_PValue', 
            'ADF_Statistic', 'ADF_PValue', 'Beta', 'Half_Life',
            'Position_Size', 'Risk_Reward', 'Volatility',
            'Spread', 'Rolling_Mean', 'Rolling_Std', 'Distance_Pct',
            'ZScore_Percentile',
            'Entry_Spread', 'Target_Spread', 'Stop_Spread',
            'Expected_Move', 'Expected_Return_Pct',
            'Avg_Volume_1', 'Avg_Volume_2',
            'ZScore_Window', 'Min_Net_Score_Required', 'ZScore_Entry_Threshold'
        ]

        df_entry = df[df['Entry_Status'] == '✅ ENTRY']
        df_wait = df[df['Entry_Status'] == '⏳ WAIT']

        output_dir = "output"
        os.makedirs(output_dir, exist_ok=True)

        df[final_columns].to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx ({len(df):,} pairs)")

        if not df_entry.empty:
            df_entry[final_columns].to_excel(f"{output_dir}/pair_signals_entry.xlsx", index=False)
            print(f"    ✓ pair_signals_entry.xlsx ({len(df_entry):,} ENTRY pairs)")
            send_telegram_alert(df_entry, alert_type="ENTRY")

        if not df_wait.empty:
            df_wait[final_columns].to_excel(f"{output_dir}/pair_signals_wait.xlsx", index=False)
            print(f"    ✓ pair_signals_wait.xlsx ({len(df_wait):,} WAIT pairs)")
            df_wait_top10 = df_wait.nlargest(10, ['Net_Score', 'Abs_Z'])
            send_telegram_alert(df_wait_top10, alert_type="WAIT")

        df_top10 = df_entry.nlargest(10, ['Net_Score', 'Abs_Z']) if not df_entry.empty else df.nlargest(10, ['Net_Score', 'Abs_Z'])
        df_top10[final_columns].to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)
        print(f"    ✓ pair_signals_top10.xlsx ({len(df_top10)} best opportunities)")

        # Create ZIP
        with zipfile.ZipFile("pair_signals.zip", 'w', zipfile.ZIP_DEFLATED) as z:
            for f in os.listdir(output_dir):
                if f.endswith('.xlsx'):
                    z.write(os.path.join(output_dir, f), f)
        print(f"    ✅ pair_signals.zip created")

    else:
        print("    ⚠️ No pairs found")

    print("\n" + "=" * 80)
    print("✅ SCAN COMPLETE!")
    print(f"    Pairs tested: {total_pairs:,}")
    print(f"    Qualified pairs: {len(results):,}")
    if not df.empty:
        print(f"    ENTRY PAIRS: {len(df[df['Entry_Status'] == '✅ ENTRY']):,}")
        print(f"    WAIT PAIRS: {len(df[df['Entry_Status'] == '⏳ WAIT']):,}")
    print("=" * 80)

if __name__ == "__main__":
    main()
    print("✅ GitHub Actions workflow finished successfully. Exiting now.")