# scanner.py
"""
Professional Pair Trading Scanner V5 - DEBUG VERSION
"""

import os
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
import logging
import warnings
from itertools import combinations
import time

from config import (
    DATA_DIR, OUTPUT_DIR, START_DATE, END_DATE,
    CORR_THRESHOLD, COINT_PVALUE_THRESHOLD, VOL_THRESHOLD,
    AVG_VOL_THRESHOLD, MIN_DATA_POINTS
)
from login import get_angel_client
from Fo_stocks import get_fo_stocks
from sector_map import get_sector_map

warnings.filterwarnings('ignore')

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.FileHandler(os.path.join(OUTPUT_DIR, 'scanner.log')), logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

def ensure_directories():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

def download_historical_data(symbols):
    logger.info(f"Downloading data for {len(symbols)} symbols...")
    data = {}
    for i, symbol in enumerate(symbols):
        try:
            ticker = f"{symbol}.NS" if not symbol.endswith('.NS') else symbol
            df = yf.download(ticker, period="1y", progress=False)
            if len(df) >= MIN_DATA_POINTS:
                data[symbol] = df[['Open', 'High', 'Low', 'Close', 'Volume']]
                if i % 30 == 0:
                    logger.info(f"Downloaded {symbol} ({i+1}/{len(symbols)})")
            time.sleep(0.5)
        except Exception as e:
            logger.warning(f"Failed {symbol}: {e}")
    logger.info(f"Successfully downloaded {len(data)} symbols")
    return data

def analyze_pair(df1, df2, s1, s2):
    try:
        common = df1.index.intersection(df2.index)
        if len(common) < MIN_DATA_POINTS:
            return None
        c1 = df1.loc[common]['Close']
        c2 = df2.loc[common]['Close']
        r1 = c1.pct_change().dropna()
        r2 = c2.pct_change().dropna()
        
        corr = r1.corr(r2)
        score, pvalue, _ = coint(c1, c2)
        beta = sm.OLS(r2, sm.add_constant(r1)).fit().params[1]
        spread = c1 - beta * c2
        zscore = (spread - spread.mean()) / spread.std()
        vol = spread.pct_change().std() * np.sqrt(252)
        avg_vol = (df1['Volume'].tail(20).mean() + df2['Volume'].tail(20).mean()) / 2

        return {
            'symbol1': s1, 'symbol2': s2, 'correlation': corr, 'coint_pvalue': pvalue,
            'beta': beta, 'volatility': vol, 'avg_volume': avg_vol,
            'current_zscore': zscore.iloc[-1], 'sector': get_sector_map().get(s1 + ".NS", "UNKNOWN")
        }
    except:
        return None

def main():
    logger.info("=== DEBUG Pair Trading Scanner Started ===")
    ensure_directories()
    
    fo_stocks = get_fo_stocks()
    price_data = download_historical_data(fo_stocks)
    
    qualified = []
    sector_map = get_sector_map()
    
    for sector in set(sector_map.values()):
        symbols = [s.replace(".NS","") for s in sector_map if sector_map[s] == sector]
        symbols = [s for s in symbols if s in price_data]
        if len(symbols) < 2: continue
            
        logger.info(f"Scanning {sector} sector ({len(symbols)} stocks)")
        for s1, s2 in combinations(symbols, 2):
            res = analyze_pair(price_data[s1], price_data[s2], s1, s2)
            if res and res['correlation'] > 0.5 and res['coint_pvalue'] < 0.25 and res['avg_volume'] > 20000:
                qualified.append(res)
    
    logger.info(f"Total qualified pairs found: {len(qualified)}")
    
    if qualified:
        df = pd.DataFrame(qualified)
        df.to_excel(os.path.join(OUTPUT_DIR, "pair_signals_final.xlsx"), index=False)
        logger.info("Excel file created successfully!")
    else:
        logger.warning("Still no pairs. Thresholds are very strict.")

if __name__ == "__main__":
    main()
