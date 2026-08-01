"""
Professional Pair Trading Scanner V17.2 - FUTURES DATA
===============================================================================
- Uses Angel One API for Futures Historical Data
- All filters (Sector, Correlation, Cointegration, Beta, ADF, Volatility, Liquidity)
- Telegram alerts for ENTRY and WAIT
- WAIT pairs show BUY/SELL direction
- Runs once and exits
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import zipfile
import warnings
warnings.filterwarnings('ignore')

# ==================== IMPORT FROM PAIR ENGINE ====================
from pair_engine import *

# ==================== IMPORT ANGEL API ====================
try:
    from angel_api import AngelAPI
    print("✅ AngelAPI imported successfully")
except ImportError:
    print("❌ angel_api.py not found. Falling back to yfinance...")
    AngelAPI = None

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
    if not fno_stocks or len(fno_stocks) < 50:
        fno_stocks = STATIC_FNO_STOCKS
    return [s for s in fno_stocks if s not in BAD_TICKERS]

TICKERS = get_ticker_universe()
START_DATE = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE = datetime.now().strftime("%Y-%m-%d")

print(f"📊 Total stocks loaded: {len(TICKERS)}")

# ==================== DATA FETCHING (Angel One Futures) ====================
def fetch_data_individual(tickers, start_date, end_date):
    """Fetch Futures data using Angel One API"""
    print(f"    Fetching Futures data for {len(tickers)} stocks...")
    
    # If Angel API is not available, fallback to yfinance
    if AngelAPI is None:
        print("    ⚠️ AngelAPI not available. Falling back to yfinance...")
        return fetch_data_yfinance_fallback(tickers, start_date, end_date)
    
    api = AngelAPI()
    
    # Login (mock mode will skip)
    if not api.login():
        print("    ⚠️ Angel API login failed. Falling back to yfinance...")
        return fetch_data_yfinance_fallback(tickers, start_date, end_date)
    
    close_data = {}
    volume_data = {}
    total = len(tickers)
    successful = 0
    
    for i, ticker in enumerate(tickers, 1):
        clean = ticker.replace('.NS', '')
        
        try:
            # Fetch Futures data
            df = api.get_historical_data(
                symbol=clean,
                exchange="NFO",
                interval="ONE_DAY",
                from_date=start_date,
                to_date=end_date
            )
            
            if not df.empty and len(df) > 20:
                close_data[clean] = df['close']
                if 'volume' in df.columns:
                    volume_data[clean] = df['volume']
                else:
                    volume_data[clean] = pd.Series([1000000] * len(df), index=df.index)
                successful += 1
                if i % 20 == 0:
                    print(f"    Fetched {i}/{total} stocks ({successful} successful)")
            else:
                print(f"    ⚠️ No Futures data for {ticker}, trying yfinance...")
                stock = yf.Ticker(ticker)
                hist = stock.history(start=start_date, end=end_date, interval="1d")
                if not hist.empty and len(hist) > 20:
                    close_data[clean] = hist['Close']
                    volume_data[clean] = hist['Volume']
                    successful += 1
                    
        except Exception as e:
            print(f"    ⚠️ Error fetching {ticker}: {e}")
            
        if i % 10 == 0 and i > 0:
            print(f"    Fetched {i}/{total} stocks ({successful} successful)")
    
    # If Angel returned too few, fallback entirely
    if successful < len(tickers) * 0.5:
        print("    ⚠️ Angel API returned too few stocks. Falling back to yfinance...")
        return fetch_data_yfinance_fallback(tickers, start_date, end_date)
    
    print(f"    ✅ Loaded {successful} stocks via Angel API")
    
    close_df = pd.DataFrame(close_data).dropna()
    volume_df = pd.DataFrame(volume_data).dropna()
    
    common_idx = close_df.index.intersection(volume_df.index)
    if len(common_idx) > 0:
        close_df = close_df.loc[common_idx]
        volume_df = volume_df.loc[common_idx]
    
    return close_df, volume_df

def fetch_data_yfinance_fallback(tickers, start_date, end_date):
    """Fallback to yfinance if Angel API fails"""
    print(f"    Falling back to yfinance for {len(tickers)} stocks...")
    close_data = {}
    volume_data = {}
    total = len(tickers)
    for i, ticker in enumerate(tickers, 1):
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 20:
                clean = ticker.replace('.NS', '')
                close_data[clean] = hist['Close']
                volume_data[clean] = hist['Volume']
            if i % 20 == 0:
                print(f"    Downloaded {i}/{total} stocks ({len(close_data)} successful)")
        except:
            continue
    print(f"    ✅ Loaded {len(close_data)} stocks via yfinance")
    close_df = pd.DataFrame(close_data).dropna()
    volume_df = pd.DataFrame(volume_data).dropna()
    common_idx = close_df.index.intersection(volume_df.index)
    if len(common_idx) > 0:
        close_df = close_df.loc[common_idx]
        volume_df = volume_df.loc[common_idx]
    return close_df, volume_df

# ==================== WRAPPER FUNCTIONS FOR SCANNER ====================
def analyze_pair_debug(ticker1, ticker2, close_prices, volume_data):
    """Wrapper for pair_engine's analyze_pair with debug info"""
    result, stage = analyzer.analyze_pair(ticker1, ticker2, close_prices, volume_data)
    if result is None:
        return None, stage
    return result, stage

# Initialize analyzer once
analyzer = PairAnalyzer()

# ==================== MAIN SCANNER ====================
def main():
    print("=" * 80)
    print("🚀 PROFESSIONAL PAIR TRADING SCANNER V17.2 - FUTURES DATA")
    print("=" * 80)
    print(f"📋 FILTERS (SAME AS PAIR ENGINE):")
    print(f"   • Sector filter: ON")
    print(f"   • Correlation ≥ {CORRELATION_THRESHOLD}")
    print(f"   • Rolling Correlation ≥ 0.50")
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