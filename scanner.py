# scanner.py
"""
Professional Pair Trading Scanner V5
Main orchestration script for scanning F&O stock pairs for pair trading opportunities.

This script:
1. Loads configuration and F&O stocks
2. Downloads historical data using yfinance
3. Computes pair metrics (correlation, cointegration, beta, etc.)
4. Filters pairs based on criteria
5. Computes final scores and ranks
6. Exports multiple Excel reports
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

# Import project modules
from config import (
    DATA_DIR, OUTPUT_DIR, START_DATE, END_DATE,
    CORR_THRESHOLD, COINT_PVALUE_THRESHOLD, VOL_THRESHOLD,
    AVG_VOL_THRESHOLD, MIN_DATA_POINTS
)
from login import get_angel_client  # For potential future live data / order placement
from Fo_stocks import get_fo_stocks
from sector_map import get_sector_map

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(OUTPUT_DIR, 'scanner.log')),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def ensure_directories():
    """Ensure required directories exist."""
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def download_historical_data(symbols, period="1y"):
    """
    Download 1 year daily OHLCV data for all symbols using yfinance.
    
    Args:
        symbols: List of stock symbols (NSE format)
        period: Download period
    
    Returns:
        dict: Symbol -> DataFrame with 'Close' prices (and full OHLCV)
    """
    logger.info(f"Downloading historical data for {len(symbols)} symbols...")
    data = {}
    failed = []
    
    for i, symbol in enumerate(symbols):
        try:
            # yfinance expects .NS suffix for NSE
            ticker = f"{symbol}.NS" if not symbol.endswith('.NS') else symbol
            df = yf.download(ticker, period=period, progress=False)
            
            if df.empty or len(df) < MIN_DATA_POINTS:
                failed.append(symbol)
                logger.warning(f"Insufficient data for {symbol}")
                continue
                
            df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
            data[symbol] = df
            logger.info(f"Downloaded {symbol} ({i+1}/{len(symbols)})")
            
            # Small delay to be respectful to yfinance
            if i % 20 == 0 and i > 0:
                time.sleep(1)
                
        except Exception as e:
            failed.append(symbol)
            logger.error(f"Failed to download {symbol}: {e}")
    
    logger.info(f"Successfully downloaded data for {len(data)} symbols. Failed: {len(failed)}")
    return data


def calculate_beta(returns1, returns2):
    """Calculate hedge ratio (beta) using OLS regression."""
    X = sm.add_constant(returns1)
    model = sm.OLS(returns2, X).fit()
    return model.params[1]  # beta coefficient


def analyze_pair(df1, df2, symbol1, symbol2):
    """
    Compute all metrics for a pair.
    
    Returns dict with metrics or None if insufficient data.
    """
    try:
        # Align dates
        common_index = df1.index.intersection(df2.index)
        if len(common_index) < MIN_DATA_POINTS:
            return None
            
        close1 = df1.loc[common_index]['Close']
        close2 = df2.loc[common_index]['Close']
        vol1 = df1.loc[common_index]['Volume']
        vol2 = df2.loc[common_index]['Volume']
        
        # Returns
        returns1 = close1.pct_change().dropna()
        returns2 = close2.pct_change().dropna()
        
        if len(returns1) < 100:
            return None
            
        # Correlation
        correlation = returns1.corr(returns2)
        
        # Cointegration test
        score, pvalue, _ = coint(close1, close2)
        
        # Beta / Hedge Ratio
        beta = calculate_beta(returns1, returns2)
        
        # Spread
        spread = close1 - beta * close2
        
        # Z-Score
        zscore = (spread - spread.mean()) / spread.std()
        current_zscore = zscore.iloc[-1]
        
        # Annualized Volatility of spread
        spread_returns = spread.pct_change().dropna()
        volatility = spread_returns.std() * np.sqrt(252)
        
        # Average Volume (last 20 days)
        avg_vol = (vol1.tail(20).mean() + vol2.tail(20).mean()) / 2
        
        # Sector check (will be filtered later)
        
        return {
            'symbol1': symbol1,
            'symbol2': symbol2,
            'correlation': correlation,
            'coint_pvalue': pvalue,
            'beta': beta,
            'volatility': volatility,
            'avg_volume': avg_vol,
            'current_zscore': current_zscore,
            'spread_std': spread.std(),
            'data_points': len(common_index)
        }
        
    except Exception as e:
        logger.debug(f"Error analyzing pair {symbol1}-{symbol2}: {e}")
        return None


def compute_final_score(pair):
    """
    Compute a composite score for ranking pairs.
    Higher score = better pair.
    """
    score = 0.0
    
    # Correlation (higher better)
    score += pair['correlation'] * 30
    
    # Cointegration (lower p-value better)
    if pair['coint_pvalue'] < 0.01:
        score += 25
    elif pair['coint_pvalue'] < 0.03:
        score += 18
    elif pair['coint_pvalue'] < COINT_PVALUE_THRESHOLD:
        score += 12
    
    # Beta closeness to 1
    beta_score = max(0, 15 - abs(pair['beta'] - 1.0) * 10)
    score += beta_score
    
    # Liquidity (volume)
    vol_score = min(20, pair['avg_volume'] / 500000 * 10)
    score += vol_score
    
    # Z-Score quality (closer to extremes better for entry)
    z_abs = abs(pair['current_zscore'])
    if z_abs > 2.5:
        score += 12
    elif z_abs > 2.0:
        score += 8
    elif z_abs > 1.5:
        score += 4
    
    # Volatility (lower better for stability)
    if pair['volatility'] < 0.3:
        score += 8
    elif pair['volatility'] < VOL_THRESHOLD:
        score += 4
    
    return round(score, 2)


def main():
    """Main execution pipeline."""
    start_time = time.time()
    logger.info("=== Starting Professional Pair Trading Scanner V5 ===")
    
    ensure_directories()
    
    # Load F&O stocks and sector map
    fo_stocks = get_fo_stocks()
    sector_map = get_sector_map()
    
    logger.info(f"Loaded {len(fo_stocks)} F&O stocks")
    
    # Download data
    price_data = download_historical_data(fo_stocks)
    
    if len(price_data) < 50:
        logger.error("Insufficient data downloaded. Exiting.")
        return
    
    # Filter stocks that have data
    valid_symbols = list(price_data.keys())
    logger.info(f"Proceeding with {len(valid_symbols)} symbols")
    
    # Generate pairs (same sector only)
    qualified_pairs = []
    pair_data = []
    
    logger.info("Analyzing same-sector pairs...")
    
    # Group by sector
    sector_groups = {}
    for sym in valid_symbols:
        sector = sector_map.get(sym, "Unknown")
        if sector not in sector_groups:
            sector_groups[sector] = []
        sector_groups[sector].append(sym)
    
    for sector, symbols in sector_groups.items():
        if len(symbols) < 2:
            continue
            
        logger.info(f"Scanning sector: {sector} ({len(symbols)} stocks)")
        
        for sym1, sym2 in combinations(symbols, 2):
            df1 = price_data[sym1]
            df2 = price_data[sym2]
            
            result = analyze_pair(df1, df2, sym1, sym2)
            if not result:
                continue
            
            # Apply filters
            if (result['correlation'] > CORR_THRESHOLD and
                result['coint_pvalue'] < COINT_PVALUE_THRESHOLD and
                result['volatility'] < VOL_THRESHOLD and
                result['avg_volume'] > AVG_VOL_THRESHOLD):
                
                result['sector'] = sector
                result['final_score'] = compute_final_score(result)
                qualified_pairs.append(result)
                pair_data.append(result)
    
    if not qualified_pairs:
        logger.warning("No pairs met the filtering criteria.")
        return
    
    # Create DataFrame and rank
    df_pairs = pd.DataFrame(qualified_pairs)
    df_pairs = df_pairs.sort_values(by='final_score', ascending=False)
    
    logger.info(f"Found {len(df_pairs)} qualified pairs")
    
    # Top 10
    top_10 = df_pairs.head(10)
    logger.info("\n=== TOP 10 BEST PAIRS ===")
    print(top_10[['symbol1', 'symbol2', 'sector', 'correlation', 
                  'coint_pvalue', 'beta', 'volatility', 'avg_volume', 'final_score']])
    
    # Export reports
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    
    # All qualified pairs
    df_pairs.to_excel(os.path.join(OUTPUT_DIR, f"pair_signals_{timestamp}.xlsx"), index=False)
    
    # Same sector (already filtered)
    df_pairs.to_excel(os.path.join(OUTPUT_DIR, "pair_signals_same_sector.xlsx"), index=False)
    
    # Beta close to 1
    beta_pairs = df_pairs[abs(df_pairs['beta'] - 1.0) < 0.3].copy()
    beta_pairs.to_excel(os.path.join(OUTPUT_DIR, "pair_signals_beta.xlsx"), index=False)
    
    # High liquidity
    liquid_pairs = df_pairs[df_pairs['avg_volume'] > 500000].copy()
    liquid_pairs.to_excel(os.path.join(OUTPUT_DIR, "pair_signals_liquid.xlsx"), index=False)
    
    # Final ranked
    df_pairs.to_excel(os.path.join(OUTPUT_DIR, "pair_signals_final.xlsx"), index=False)
    
    elapsed = time.time() - start_time
    logger.info(f"Scan completed in {elapsed:.1f} seconds.")
    logger.info(f"Reports exported to {OUTPUT_DIR}")
    logger.info("=== Pair Trading Scanner V5 Finished Successfully ===")


if __name__ == "__main__":
    main()
