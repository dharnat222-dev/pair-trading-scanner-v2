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

from config import TICKERS, START_DATE, END_DATE
from sector_map import get_sector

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
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 20:
                data[ticker] = hist['Close']
        except Exception:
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
    from config import TICKERS, START_DATE, END_DATE
    from sector_map import get_sector
    
    print("Loading stock data...")
    prices = fetch_data(TICKERS, START_DATE, END_DATE)
    
    if prices.empty:
        print("No data available")
        return
    
    print(f"Analyzing {len(prices.columns)} stocks...")
    
    sector_map = {ticker: get_sector(ticker) for ticker in prices.columns}
    
    tickers = list(prices.columns)
    pairs = [(tickers[i], tickers[j]) 
             for i in range(len(tickers)) 
             for j in range(i+1, len(tickers))]
    
    print(f"Testing {len(pairs)} pairs...")
    
    results = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(analyze_pair, t1, t2, prices, sector_map): (t1, t2) 
                  for t1, t2 in pairs}
        
        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            if result:
                results.append(result)
            if i % 100 == 0:
                print(f"Processed {i}/{len(pairs)} pairs")
    
    if not results:
        print("No valid pairs found")
        return
    
    df = pd.DataFrame(results)
    
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    
    df.to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
    
    df_same_sector = df[df['Same_Sector'] == True]
    df_same_sector.to_excel(f"{output_dir}/pair_signals_same_sector.xlsx", index=False)
    
    df_beta = df[abs(df['Beta']) < 2]
    df_beta.to_excel(f"{output_dir}/pair_signals_beta.xlsx", index=False)
    
    df_final = df[(df['Same_Sector'] == True) & 
                  (abs(df['Beta']) < 2) & 
                  (abs(df['Z_Score']) > 1.5)]
    df_final.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
    
    print(f"Results saved: {len(df)} total, {len(df_final)} final pairs")
    
    create_optimized_zip(output_dir, "pair_signals.zip")
    print("ZIP created: pair_signals.zip")

if __name__ == "__main__":
    main()
