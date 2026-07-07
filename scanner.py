"""
Professional Pair Trading Scanner V6 - OPTIMIZED VERSION
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from statsmodels.tsa.stattools import coint
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
import warnings
warnings.filterwarnings('ignore')

# Config imports with fallback for missing variables
try:
    from config import TICKERS, START_DATE, END_DATE
except (ImportError, AttributeError):
    try:
        from config import FO_STOCKS as TICKERS
    except (ImportError, AttributeError):
        TICKERS = ["RELIANCE.NS", "TCS.NS", "HDFC.NS", "INFY.NS", "HINDUNILVR.NS", 
                   "ICICIBANK.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS"]
    START_DATE = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
    END_DATE = datetime.now().strftime("%Y-%m-%d")

# Ensure tickers have .NS suffix
TICKERS = [ticker if ticker.endswith('.NS') else ticker + '.NS' for ticker in TICKERS]

try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return "UNKNOWN"

def fetch_data(tickers, start_date, end_date):
    """Fetch stock data with minimal overhead"""
    data = {}
    try:
        from tqdm import tqdm
        iterator = tqdm(tickers, desc="Downloading data", ncols=80)
    except ImportError:
        iterator = tickers
    
    for ticker in iterator:
        try:
            # yfinance expects .NS for NSE stocks
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 20:
                # Store without .NS for cleaner display
                clean_ticker = ticker.replace('.NS', '')
                data[clean_ticker] = hist['Close']
                print(f"  ✓ Loaded {clean_ticker}")
            else:
                print(f"  ✗ No data for {ticker}")
        except Exception as e:
            print(f"  ✗ Failed {ticker}: {str(e)[:50]}")
            continue
    return pd.DataFrame(data).dropna()

def analyze_pair(ticker1, ticker2, prices, sector_map):
    """Analyze a single pair with vectorized operations"""
    s1 = prices[ticker1]
    s2 = prices[ticker2]
    
    if len(s1) < 20 or len(s2) < 20:
        return None
    
    ret1 = s1.pct_change().dropna()
    ret2 = s2.pct_change().dropna()
    
    if len(ret1) < 20 or len(ret2) < 20:
        return None
    
    corr = ret1.corr(ret2)
    if pd.isna(corr) or abs(corr) < 0.5:
        return None
    
    try:
        score, p_value, _ = coint(s1, s2)
    except:
        return None
    
    if p_value > 0.05:
        return None
    
    cov_matrix = np.cov(ret1, ret2)
    beta = cov_matrix[0, 1] / cov_matrix[0, 0] if cov_matrix[0, 0] != 0 else 0
    
    spread = s1 - beta * s2
    zscore = (spread.iloc[-1] - spread.mean()) / spread.std()
    
    volatility = ret1.std() * np.sqrt(252)
    
    sector1 = sector_map.get(ticker1, 'Unknown')
    sector2 = sector_map.get(ticker2, 'Unknown')
    same_sector = sector1 == sector2 and sector1 != 'Unknown'
    
    return {
        'Ticker1': ticker1,
        'Ticker2': ticker2,
        'Correlation': round(corr, 4),
        'Cointegration_PValue': round(p_value, 4),
        'Z_Score': round(zscore, 4),
        'Beta': round(beta, 4),
        'Volatility': round(volatility, 4),
        'Sector1': sector1,
        'Sector2': sector2,
        'Same_Sector': same_sector
    }

def create_optimized_zip(output_dir, zip_name):
    """Create optimized ZIP with compression"""
    if not os.path.exists(output_dir):
        return
    
    with zipfile.ZipFile(zip_name, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zipf:
        for file in os.listdir(output_dir):
            if file.endswith('.xlsx'):
                file_path = os.path.join(output_dir, file)
                zipf.write(file_path, os.path.basename(file_path))
                os.remove(file_path)
    
    if os.path.exists(output_dir) and not os.listdir(output_dir):
        os.rmdir(output_dir)

def main():
    """Main execution with minimal output"""
    print("=" * 60)
    print("PAIR TRADING SCANNER V6 - OPTIMIZED")
    print("=" * 60)
    
    print(f"\n[1] Loading configuration...")
    print(f"    Tickers: {len(TICKERS)} stocks")
    print(f"    Start Date: {START_DATE}")
    print(f"    End Date: {END_DATE}")
    
    print(f"\n[2] Fetching stock data...")
    prices = fetch_data(TICKERS, START_DATE, END_DATE)
    
    if prices.empty:
        print("    ERROR: No data available for any stock")
        print("    Please check ticker symbols and internet connection")
        return
    
    print(f"    Successfully loaded {len(prices.columns)} stocks")
    
    if len(prices.columns) < 2:
        print("    ERROR: Need at least 2 stocks for pair trading")
        return
    
    print(f"\n[3] Building sector map...")
    try:
        sector_map = {ticker: get_sector(ticker) for ticker in prices.columns}
    except:
        sector_map = {ticker: "UNKNOWN" for ticker in prices.columns}
    
    print(f"    Sectors found: {len(set(sector_map.values()))}")
    
    tickers = list(prices.columns)
    pairs = [(tickers[i], tickers[j]) 
             for i in range(len(tickers)) 
             for j in range(i+1, len(tickers))]
    
    print(f"\n[4] Testing {len(pairs)} pairs with filters:")
    print("    - Correlation ≥ 0.5")
    print("    - Cointegration p-value ≤ 0.05")
    print("    - |Beta| < 2 (for final)")
    print("    - |Z-Score| > 1.5 (for final)")
    print("    - Same Sector (for filtered)")
    
    print(f"\n[5] Scanning pairs (parallel processing)...")
    results = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(analyze_pair, t1, t2, prices, sector_map): (t1, t2) 
                  for t1, t2 in pairs}
        
        processed = 0
        for future in as_completed(futures):
            result = future.result()
            if result:
                results.append(result)
            processed += 1
            if processed % 50 == 0 or processed == len(pairs):
                print(f"    Processed {processed}/{len(pairs)} pairs")
    
    if not results:
        print("\n    No valid pairs found - Try adjusting thresholds")
        return
    
    print(f"\n[6] Found {len(results)} qualified pairs")
    
    df = pd.DataFrame(results)
    
    print(f"\n[7] Generating Excel files...")
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    
    # All qualified pairs
    df.to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
    print(f"    ✓ pair_signals.xlsx ({len(df)} pairs)")
    
    # Same sector filter
    df_same_sector = df[df['Same_Sector'] == True]
    if not df_same_sector.empty:
        df_same_sector.to_excel(f"{output_dir}/pair_signals_same_sector.xlsx", index=False)
        print(f"    ✓ pair_signals_same_sector.xlsx ({len(df_same_sector)} pairs)")
    
    # Beta filter (|Beta| < 2)
    df_beta = df[abs(df['Beta']) < 2]
    if not df_beta.empty:
        df_beta.to_excel(f"{output_dir}/pair_signals_beta.xlsx", index=False)
        print(f"    ✓ pair_signals_beta.xlsx ({len(df_beta)} pairs)")
    
    # Final filter: same sector & |Beta| < 2 & |Z-Score| > 1.5
    df_final = df[(df['Same_Sector'] == True) & 
                  (abs(df['Beta']) < 2) & 
                  (abs(df['Z_Score']) > 1.5)]
    if not df_final.empty:
        df_final.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx ({len(df_final)} pairs)")
    
    print(f"\n[8] Creating ZIP archive...")
    create_optimized_zip(output_dir, "pair_signals.zip")
    if os.path.exists("pair_signals.zip"):
        print(f"    ✓ pair_signals.zip created")
    
    print("\n" + "=" * 60)
    print("SCAN COMPLETE")
    print(f"  Total pairs found: {len(df)}")
    print(f"  Final trading pairs: {len(df_final) if 'df_final' in locals() else 0}")
    print("=" * 60)

if __name__ == "__main__":
    main()
