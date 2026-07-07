```python
"""
Professional Pair Trading Scanner V13 - ADVANCED STATISTICAL ANALYSIS
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from statsmodels.tsa.stattools import coint, adfuller
import statsmodels.api as sm
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import warnings
warnings.filterwarnings('ignore')

# ==================== 210 F&O STOCKS (CLEAN, VERIFIED) ====================
FNO_210 = [
    # BANKING & FINANCE
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "HINDUNILVR.NS",
    "ICICIBANK.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "HCLTECH.NS", "WIPRO.NS", "AXISBANK.NS", "LT.NS", "ASIANPAINT.NS",
    "MARUTI.NS", "SUNPHARMA.NS", "TITAN.NS", "ULTRACEMCO.NS", "BAJFINANCE.NS",
    "NTPC.NS", "ONGC.NS", "POWERGRID.NS", "M&M.NS", "TATASTEEL.NS",
    "JSWSTEEL.NS", "HDFCLIFE.NS", "SBILIFE.NS", "TECHM.NS", "NESTLEIND.NS",
    "BRITANNIA.NS", "HINDALCO.NS", "GRASIM.NS", "DIVISLAB.NS", "DRREDDY.NS",
    "CIPLA.NS", "APOLLOHOSP.NS", "COALINDIA.NS", "EICHERMOT.NS", "HEROMOTOCO.NS",
    "BAJAJ-AUTO.NS", "TATAMOTORS.NS", "TATACONSUM.NS", "TATAPOWER.NS", "VEDL.NS",
    "INDUSINDBK.NS", "BANKBARODA.NS", "PNB.NS", "CANBK.NS", "IOC.NS",
    "BPCL.NS", "GAIL.NS", "HAL.NS", "BEL.NS", "BHEL.NS",
    "SAIL.NS", "PEL.NS", "ADANIPORTS.NS", "ADANIENT.NS", "ADANIGREEN.NS",
    "ADANITRANS.NS", "AMBUJACEM.NS", "ACC.NS", "DABUR.NS", "MARICO.NS",
    "GODREJCP.NS", "GODREJPROP.NS", "HAVELLS.NS", "VOLTAS.NS", "WHIRLPOOL.NS",
    "BLUESTAR.NS", "CROMPTON.NS", "LAURUSLABS.NS", "BIOCON.NS", "LUPIN.NS",
    "AUROPHARMA.NS", "GLENMARK.NS", "TORNTPHARM.NS", "ABB.NS", "SIEMENS.NS",
    "BOSCHLTD.NS", "KALYANKJIL.NS", "MPHASIS.NS", "MINDTREE.NS", "LTTS.NS",
    "COFORGE.NS", "PERSISTENT.NS", "ZFCOMM.NS", "MOTHERSUMI.NS", "ESCORTS.NS",
    "TVSMOTOR.NS", "ASHOKLEY.NS", "BALKRISIND.NS", "MRF.NS", "CEATLTD.NS",
    "APOLLOTYRE.NS", "PIDILITIND.NS", "SRTRANSFIN.NS", "CHOLAFIN.NS", "BAJFIN.NS",
    "MUTHOOTFIN.NS", "LICHSGFIN.NS", "PFC.NS", "RECLTD.NS", "PIRAMAL.NS",
    "SUNTV.NS", "ZEEL.NS", "PVRINOX.NS", "IDEA.NS", "JIOFIN.NS",
    "ASTRAL.NS", "BERGEPAINT.NS", "INDIGO.NS", "GMRINFRA.NS", "L&TFH.NS",
    "RBLBANK.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS", "BANDHANBNK.NS", "AUBANK.NS",
    "CSBBANK.NS", "KSCL.NS", "DELTACORP.NS", "JINDALSTEL.NS", "JSWENERGY.NS",
    "JSPL.NS", "NMDC.NS", "MOIL.NS", "HINDZINC.NS", "GMDCLTD.NS",
    "GUJGASLTD.NS", "PETRONET.NS", "CASTROLIND.NS", "HINDPETRO.NS", "INDIAMART.NS",
    "METROPOLIS.NS", "SIS.NS", "KEI.NS", "VGUARD.NS", "SYMPHONY.NS",
    "VBL.NS", "MCDOWELL-N.NS", "SUNTECK.NS", "PNCINFRA.NS", "HGINFRA.NS",
    "IRCTC.NS", "RAILTEL.NS", "IRFC.NS", "RVNL.NS", "NBCC.NS",
    "POWERINDIA.NS", "AIAENG.NS", "KIRLOSBROS.NS", "LTF.NS", "M&MFIN.NS",
    "RELAXO.NS", "TIMKEN.NS", "SKFINDIA.NS", "GALAXYSURF.NS", "BAYERCROP.NS",
    "DEEPAKNTR.NS", "GHCL.NS", "JBCHEPHARM.NS", "NATCOPHARM.NS", "NEULANDLAB.NS",
    "SEQUENT.NS", "WOCKPHARMA.NS", "ZYDUSLIFE.NS", "ALKEM.NS", "CADILAHC.NS",
    "IPCALAB.NS", "JUBLFOOD.NS", "RADICO.NS", "CCL.NS", "NDTV.NS",
    "TVTODAY.NS", "NETWORK18.NS", "HATHWAY.NS", "DENORA.NS", "AMBER.NS",
    "IGL.NS", "MGL.NS", "CNH.NS", "ASHOKA.NS", "IRB.NS"
]

# Remove duplicates and bad tickers
BAD_TICKERS = ['AKZO.NS', 'SPICEJET.NS', 'FAIRCHEM.NS', 'NYKA.NS', 'LEMERITZ.NS', 'MCDOWELL.NS']
FNO_210 = [t for t in FNO_210 if t not in BAD_TICKERS]
FNO_210 = list(dict.fromkeys(FNO_210))

try:
    from config import TICKERS, START_DATE, END_DATE
    TICKERS = [t if t.endswith('.NS') else t + '.NS' for t in TICKERS]
except:
    TICKERS = FNO_210
    START_DATE = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
    END_DATE = datetime.now().strftime("%Y-%m-%d")

try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return "UNKNOWN"

def fetch_data_individual(tickers, start_date, end_date):
    """Fetch stocks individually - SLOW BUT RELIABLE"""
    print(f"    Downloading {len(tickers)} stocks individually...")
    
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
            if i % 50 == 0:
                print(f"    Warning: Failed at {i}/{total}")
            continue
    
    print(f"    ✅ Loaded {len(close_data)}/{total} stocks")
    
    # Create DataFrames from the dictionaries
    close_df = pd.DataFrame(close_data).dropna()
    volume_df = pd.DataFrame(volume_data).dropna()
    
    # Align indices (ensure same dates)
    common_idx = close_df.index.intersection(volume_df.index)
    if len(common_idx) > 0:
        close_df = close_df.loc[common_idx]
        volume_df = volume_df.loc[common_idx]
    
    return close_df, volume_df

def calculate_half_life(spread):
    """Calculate half-life of mean reversion using OLS"""
    try:
        spread_lag = spread.shift(1).dropna()
        spread_diff = spread.diff().dropna()
        
        # Align the series
        min_len = min(len(spread_lag), len(spread_diff))
        spread_lag = spread_lag.iloc[-min_len:]
        spread_diff = spread_diff.iloc[-min_len:]
        
        # OLS regression: spread_diff = alpha + theta * spread_lag
        X = sm.add_constant(spread_lag)
        model = sm.OLS(spread_diff, X).fit()
        theta = model.params.iloc[1] if len(model.params) > 1 else -0.1
        
        if theta >= 0:
            return float('inf')
        
        half_life = -np.log(2) / theta
        return half_life
    except:
        return float('inf')

def calculate_hurst_exponent(price_series, max_lag=20):
    """Calculate Hurst Exponent using Rescaled Range (R/S) analysis"""
    try:
        series = price_series.dropna().values
        if len(series) < 100:
            return 0.5
        
        lags = range(2, min(max_lag, len(series) // 2))
        tau = []
        lag_values = []
        
        for lag in lags:
            if lag < 2:
                continue
            # Split the series into chunks
            n_chunks = len(series) // lag
            if n_chunks < 2:
                continue
                
            chunks = np.array_split(series[:n_chunks * lag], n_chunks)
            
            # Calculate R/S for each chunk
            rs_values = []
            for chunk in chunks:
                if len(chunk) < 2:
                    continue
                mean_chunk = np.mean(chunk)
                cumsum = np.cumsum(chunk - mean_chunk)
                R = np.max(cumsum) - np.min(cumsum)
                S = np.std(chunk)
                if S > 0:
                    rs_values.append(R / S)
            
            if rs_values:
                rs_mean = np.mean(rs_values)
                if rs_mean > 0:
                    tau.append(rs_mean)
                    lag_values.append(lag)
        
        if len(tau) > 2:
            # Log-log regression
            log_lag = np.log(lag_values)
            log_tau = np.log(tau)
            hurst, _ = np.polyfit(log_lag, log_tau, 1)
            return max(0, min(1, hurst))
        
        return 0.5
    except:
        return 0.5

def calculate_position_size(row):
    """Calculate position size score based on volatility, liquidity, and beta"""
    vol_score = 1 - min(row['Volatility'] / 0.4, 1)
    liq_score = min(row['Avg_Volume_1'] / 10000000, 1)
    beta_score = 1 - min(abs(row['Beta'] - 1) / 0.2, 1)
    
    total_score = (0.4 * vol_score + 0.4 * liq_score + 0.2 * beta_score)
    
    if total_score >= 0.7:
        return "Large"
    elif total_score >= 0.4:
        return "Medium"
    else:
        return "Small"

def get_mean_reversion_rating(row):
    """Determine Mean Reversion Rating based on multiple factors"""
    half_life = row.get('Half_Life', 60)
    hurst = row.get('Hurst', 0.5)
    coint = row.get('Cointegration_PValue', 0.05)
    corr = abs(row.get('Correlation', 0.7))
    
    score = 0
    # Half-Life scoring
    if half_life < 30:
        score += 4
    elif half_life < 60:
        score += 3
    elif half_life < 90:
        score += 2
    else:
        score += 1
    
    # Hurst scoring
    if hurst < 0.45:
        score += 4
    elif hurst < 0.55:
        score += 3
    elif hurst < 0.60:
        score += 2
    else:
        score += 1
    
    # Cointegration scoring
    if coint <= 0.01:
        score += 4
    elif coint <= 0.03:
        score += 3
    elif coint <= 0.05:
        score += 2
    else:
        score += 1
    
    # Correlation scoring
    if corr >= 0.85:
        score += 4
    elif corr >= 0.75:
        score += 3
    elif corr >= 0.70:
        score += 2
    else:
        score += 1
    
    if score >= 14:
        return "Excellent"
    elif score >= 11:
        return "Good"
    elif score >= 8:
        return "Average"
    else:
        return "Poor"

def calculate_risk_reward(spread, rolling_mean, rolling_std, z_score):
    """Calculate Risk Reward Ratio"""
    try:
        if rolling_std <= 0:
            return 0
        
        # Expected move to mean
        expected_move = abs(spread - rolling_mean)
        max_risk = 3 * rolling_std
        
        if max_risk == 0:
            return 0
        
        rr_ratio = expected_move / max_risk
        return min(rr_ratio, 5.0)  # Cap at 5x
    except:
        return 0

def calculate_mean_reversion_probability(row):
    """Calculate Mean Reversion Probability (0-100%) using multiple factors"""
    try:
        # Extract values
        corr = abs(row.get('Correlation', 0.7))
        coint_p = row.get('Cointegration_PValue', 0.05)
        hurst = row.get('Hurst', 0.5)
        half_life = row.get('Half_Life', 60)
        adf_p = row.get('ADF_PValue', 0.05)
        z_score = abs(row.get('Z_Score', 0))
        
        # Score components (0-1 range)
        # Correlation score (higher is better)
        corr_score = min(corr / 0.9, 1.0)
        
        # Cointegration score (lower p-value is better)
        coint_score = 1 - min(coint_p / 0.05, 1.0)
        
        # Hurst score (lower is better for mean reversion)
        if hurst < 0.45:
            hurst_score = 1.0
        elif hurst < 0.55:
            hurst_score = 0.7
        elif hurst < 0.60:
            hurst_score = 0.4
        else:
            hurst_score = 0.1
        
        # Half-Life score (shorter is better)
        if half_life <= 30:
            hl_score = 1.0
        elif half_life <= 60:
            hl_score = 0.7
        elif half_life <= 90:
            hl_score = 0.4
        else:
            hl_score = 0.1
        
        # ADF score (lower p-value is better)
        adf_score = 1 - min(adf_p / 0.05, 1.0)
        
        # Z-Score magnitude score (higher absolute Z is better, cap at 3)
        z_score_score = min(z_score / 3, 1.0)
        
        # Weighted average (weights sum to 1)
        weights = {
            'correlation': 0.25,
            'cointegration': 0.20,
            'hurst': 0.15,
            'half_life': 0.15,
            'adf': 0.15,
            'z_score': 0.10
        }
        
        total_score = (
            weights['correlation'] * corr_score +
            weights['cointegration'] * coint_score +
            weights['hurst'] * hurst_score +
            weights['half_life'] * hl_score +
            weights['adf'] * adf_score +
            weights['z_score'] * z_score_score
        )
        
        # Convert to percentage
        probability = total_score * 100
        return min(round(probability, 2), 100.0)
        
    except:
        return 50.0

def get_trade_quality(row):
    """Determine Trade Quality based on FinalScore and Mean Reversion Probability"""
    final_score = row.get('FinalScore', 50)
    mr_prob = row.get('MeanReversion_Prob', 50)
    
    # Combined score
    combined = (0.6 * final_score + 0.4 * mr_prob)
    
    if combined >= 85:
        return "A+"
    elif combined >= 75:
        return "A"
    elif combined >= 65:
        return "B+"
    elif combined >= 55:
        return "B"
    else:
        return "C"

def analyze_pair(ticker1, ticker2, close_prices, volume_data, sector_map):
    """Analyze a single pair with professional metrics"""
    s1 = close_prices[ticker1]
    s2 = close_prices[ticker2]
    
    if len(s1) < 100 or len(s2) < 100:
        return None
    
    ret1 = s1.pct_change().dropna()
    ret2 = s2.pct_change().dropna()
    
    if len(ret1) < 100 or len(ret2) < 100:
        return None
    
    # Correlation filter
    corr = ret1.corr(ret2)
    if pd.isna(corr) or abs(corr) < 0.70:
        return None
    
    # Rolling Correlation (last 60 days)
    rolling_corr = ret1.rolling(window=60).corr(ret2)
    if len(rolling_corr) > 0:
        rolling_corr_last = rolling_corr.iloc[-1]
        if pd.isna(rolling_corr_last) or abs(rolling_corr_last) < 0.70:
            return None
    else:
        return None
    
    # Cointegration test
    try:
        score, p_value, _ = coint(s1, s2)
    except:
        return None
    
    if p_value > 0.05:
        return None
    
    # Calculate Hedge Ratio using OLS (statsmodels.api)
    try:
        # Prepare data for OLS
        X = sm.add_constant(s1)
        model = sm.OLS(s2, X).fit()
        beta = model.params.iloc[1] if len(model.params) > 1 else 1.0
        alpha = model.params.iloc[0] if len(model.params) > 0 else 0.0
    except:
        # Fallback to polyfit if OLS fails
        beta, alpha = np.polyfit(s1.values, s2.values, 1)
    
    # Beta filter: 0.8 to 1.2
    if beta < 0.8 or beta > 1.2:
        return None
    
    # Calculate Spread using Beta
    spread = s1 - beta * s2
    
    # Rolling 60-day statistics
    if len(spread) < 60:
        return None
    
    rolling_mean = spread.rolling(window=60).mean()
    rolling_std = spread.rolling(window=60).std()
    
    # Get last values
    last_spread = spread.iloc[-1]
    last_mean = rolling_mean.iloc[-1]
    last_std = rolling_std.iloc[-1]
    
    if pd.isna(last_mean) or pd.isna(last_std) or last_std == 0:
        return None
    
    zscore = (last_spread - last_mean) / last_std
    
    # Percentile Rank of current Z-Score over last 1 year
    try:
        # Calculate Z-Score for entire spread history
        full_mean = spread.mean()
        full_std = spread.std()
        if full_std > 0:
            full_z_scores = (spread - full_mean) / full_std
            # Get percentile of current Z-Score
            zscore_percentile = (full_z_scores < zscore).sum() / len(full_z_scores) * 100
            zscore_percentile = round(zscore_percentile, 2)
        else:
            zscore_percentile = 50.0
    except:
        zscore_percentile = 50.0
    
    distance_pct = ((last_spread - last_mean) / last_mean) * 100 if last_mean != 0 else 0
    
    # Volatility filter
    annualized_vol = ret1.std() * np.sqrt(252)
    if annualized_vol > 0.40:
        return None
    
    # Volume filter - use cached volume data
    try:
        vol1 = volume_data[ticker1].tail(20).mean()
        vol2 = volume_data[ticker2].tail(20).mean()
        
        if vol1 < 500000 or vol2 < 500000:
            return None
    except:
        return None
    
    sector1 = sector_map.get(ticker1, 'Unknown')
    sector2 = sector_map.get(ticker2, 'Unknown')
    same_sector = sector1 == sector2 and sector1 != 'Unknown'
    
    # Same sector filter
    if not same_sector:
        return None
    
    # Calculate Half-Life
    half_life = calculate_half_life(spread)
    
    # Calculate Hurst Exponent
    hurst = calculate_hurst_exponent(spread)
    
    # Calculate ADF Test on Spread
    try:
        adf_result = adfuller(spread.dropna(), autolag='AIC')
        adf_stat = adf_result[0]
        adf_pvalue = adf_result[1]
        
        # Reject if ADF P-Value > 0.05
        if adf_pvalue > 0.05:
            return None
    except:
        adf_stat = -2.0
        adf_pvalue = 0.10
        # If ADF test fails, still proceed but log warning (skip if p > 0.05)
        if adf_pvalue > 0.05:
            return None
    
    # Calculate Entry and Target levels
    entry_spread = last_spread
    target_spread = last_mean
    stop_spread = last_mean + 3 * last_std
    
    # Expected spread move
    expected_move = abs(entry_spread - target_spread)
    expected_return_pct = (expected_move / abs(entry_spread)) * 100 if entry_spread != 0 else 0
    
    # Risk Reward Ratio
    risk_reward = calculate_risk_reward(last_spread, last_mean, last_std, zscore)
    
    return {
        'Ticker1': ticker1,
        'Ticker2': ticker2,
        'Correlation': round(corr, 4),
        'Rolling_Correlation': round(rolling_corr_last, 4),
        'Cointegration_PValue': round(p_value, 4),
        'Z_Score': round(zscore, 4),
        'ZScore_Percentile': zscore_percentile,
        'Beta': round(beta, 4),
        'Volatility': round(annualized_vol, 4),
        'Spread': round(last_spread, 4),
        'Rolling_Mean': round(last_mean, 4),
        'Rolling_Std': round(last_std, 4),
        'Distance_Pct': round(distance_pct, 2),
        'Avg_Volume_1': round(vol1, 0) if 'vol1' in locals() else 0,
        'Avg_Volume_2': round(vol2, 0) if 'vol2' in locals() else 0,
        'Half_Life': round(half_life, 2) if half_life != float('inf') else float('inf'),
        'Hurst': round(hurst, 4) if hurst else 0.5,
        'ADF_Statistic': round(adf_stat, 4),
        'ADF_PValue': round(adf_pvalue, 4),
        'Entry_Spread': round(entry_spread, 4),
        'Target_Spread': round(target_spread, 4),
        'Stop_Spread': round(stop_spread, 4),
        'Expected_Move': round(expected_move, 4),
        'Expected_Return_Pct': round(expected_return_pct, 2),
        'Risk_Reward': round(risk_reward, 2),
        'Sector1': sector1,
        'Sector2': sector2,
        'Same_Sector': same_sector
    }

def main():
    print("=" * 70)
    print("🚀 PROFESSIONAL PAIR TRADING SCANNER V13")
    print("    Advanced Statistical Analysis (ADF, Rolling Correlation, Percentile)")
    print("=" * 70)
    
    print(f"\n📊 Configuration:")
    print(f"    Total stocks: {len(TICKERS)}")
    print(f"    Period: {START_DATE} to {END_DATE}")
    
    print(f"\n📥 Fetching data...")
    close_prices, volume_data = fetch_data_individual(TICKERS, START_DATE, END_DATE)
    
    if close_prices.empty:
        print("❌ No data available")
        return
    
    print(f"\n✅ Loaded {len(close_prices.columns)} stocks")
    
    if len(close_prices.columns) < 2:
        print("❌ Need at least 2 stocks")
        return
    
    print(f"\n🏢 Building sector map...")
    sector_map = {t: get_sector(t) for t in close_prices.columns}
    sectors = len(set(sector_map.values()))
    print(f"    ✅ {sectors} sectors found")
    
    tickers = list(close_prices.columns)
    total_pairs = len(tickers) * (len(tickers) - 1) // 2
    
    print(f"\n🔍 Testing {total_pairs:,} pairs...")
    print("    Filters: Correlation≥0.70 | Rolling Corr≥0.70 | Cointegration≤0.05")
    print("             | Beta 0.8-1.2 | Volatility≤0.40 | Liquidity>500K")
    print("             | Same Sector | ADF P-Value≤0.05 | Half-Life & Hurst")
    
    pairs = [(tickers[i], tickers[j]) 
             for i in range(len(tickers)) 
             for j in range(i+1, len(tickers))]
    
    results = []
    
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(analyze_pair, t1, t2, close_prices, volume_data, sector_map): (t1, t2) 
                  for t1, t2 in pairs}
        
        processed = 0
        for future in as_completed(futures):
            result = future.result()
            if result:
                results.append(result)
            processed += 1
            
            if processed % 500 == 0 or processed == total_pairs:
                print(f"    Processed {processed:,}/{total_pairs:,} pairs ({len(results)} found)")
    
    if not results:
        print("\n⚠️  No pairs found!")
        return
    
    print(f"\n✅ Found {len(results)} pairs")
    
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    
    df = pd.DataFrame(results)
    
    # All pairs (already filtered)
    df.to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
    print(f"    ✓ pair_signals.xlsx ({len(df):,} pairs)")
    
    # Same sector filter
    df_same = df[df['Same_Sector'] == True]
    df_same.to_excel(f"{output_dir}/pair_signals_same_sector.xlsx", index=False)
    print(f"    ✓ pair_signals_same_sector.xlsx ({len(df_same):,} pairs)")
    
    # Beta filter: (Beta >= 0.8) & (Beta <= 1.2)
    df_beta = df[(df['Beta'] >= 0.8) & (df['Beta'] <= 1.2)]
    df_beta.to_excel(f"{output_dir}/pair_signals_beta.xlsx", index=False)
    print(f"    ✓ pair_signals_beta.xlsx ({len(df_beta):,} pairs)")
    
    # Final filter with all conditions
    df_final = df[(df['Same_Sector'] == True) & 
                  (df['Beta'] >= 0.8) & 
                  (df['Beta'] <= 1.2) & 
                  (abs(df['Z_Score']) > 2) &
                  (df['Volatility'] <= 0.40) &
                  (df['Avg_Volume_1'] >= 500000) &
                  (df['Avg_Volume_2'] >= 500000) &
                  (df['ADF_PValue'] <= 0.05) &
                  (abs(df['Rolling_Correlation']) >= 0.70)]
    
    if not df_final.empty:
        # Calculate Mean Reversion Probability
        df_final['MeanReversion_Prob'] = df_final.apply(calculate_mean_reversion_probability, axis=1)
        
        # Add Mean Reversion Rating
        df_final['MeanReversion_Rating'] = df_final.apply(get_mean_reversion_rating, axis=1)
        
        # Add Position Size
        df_final['Position_Size'] = df_final.apply(calculate_position_size, axis=1)
        
        # Add FinalScore with new weights
        df_final['FinalScore'] = df_final.apply(calculate_final_score_professional, axis=1)
        
        # Add Trade Quality
        df_final['Trade_Quality'] = df_final.apply(get_trade_quality, axis=1)
        
        # Sort: Highest FinalScore, Highest Z-Score, Lowest Cointegration P-Value
        df_final = df_final.sort_values(
            by=['FinalScore', 'Z_Score', 'Cointegration_PValue'],
            ascending=[False, False, True]
        )
        
        # Reorder columns professionally with new metrics
        column_order = [
            'Ticker1', 'Ticker2', 'Trade_Quality', 'MeanReversion_Rating',
            'MeanReversion_Prob', 'FinalScore', 'Z_Score', 'ZScore_Percentile',
            'Correlation', 'Rolling_Correlation', 'Cointegration_PValue',
            'ADF_Statistic', 'ADF_PValue', 'Beta', 'Half_Life', 'Hurst',
            'Position_Size', 'Risk_Reward', 'Volatility', 'Spread',
            'Rolling_Mean', 'Rolling_Std', 'Distance_Pct',
            'Entry_Spread', 'Target_Spread', 'Stop_Spread',
            'Expected_Move', 'Expected_Return_Pct',
            'Avg_Volume_1', 'Avg_Volume_2',
            'Sector1', 'Sector2', 'Same_Sector'
        ]
        df_final = df_final[column_order]
        
        df_final.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx ({len(df_final):,} pairs)")
        
        # Create TOP 10 Excel file with proper ranking
        # Create temporary numeric rank for Trade_Quality
        quality_rank = {'A+': 5, 'A': 4, 'B+': 3, 'B': 2, 'C': 1}
        df_final['Trade_Quality_Score'] = df_final['Trade_Quality'].map(quality_rank)
        
        # Sort by Trade_Quality_Score, FinalScore, MeanReversion_Prob
        df_top10 = df_final.nlargest(10, ['Trade_Quality_Score', 'FinalScore', 'MeanReversion_Prob'])
        
        # Remove temporary column before saving
        df_top10 = df_top10.drop(columns=['Trade_Quality_Score'])
        
        df_top10.to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)
        print(f"    ✓ pair_signals_top10.xlsx (10 best opportunities)")
        
    else:
        # Create empty files with professional columns
        empty_df = pd.DataFrame(columns=[
            'Ticker1', 'Ticker2', 'Trade_Quality', 'MeanReversion_Rating',
            'MeanReversion_Prob', 'FinalScore', 'Z_Score', 'ZScore_Percentile',
            'Correlation', 'Rolling_Correlation', 'Cointegration_PValue',
            'ADF_Statistic', 'ADF_PValue', 'Beta', 'Half_Life', 'Hurst',
            'Position_Size', 'Risk_Reward', 'Volatility', 'Spread',
            'Rolling_Mean', 'Rolling_Std', 'Distance_Pct',
            'Entry_Spread', 'Target_Spread', 'Stop_Spread',
            'Expected_Move', 'Expected_Return_Pct',
            'Avg_Volume_1', 'Avg_Volume_2',
            'Sector1', 'Sector2', 'Same_Sector'
        ])
        empty_df.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        print(f"    ✓ pair_signals_final.xlsx (0 pairs)")
        
        empty_df.to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)
        print(f"    ✓ pair_signals_top10.xlsx (0 pairs)")
    
    print(f"\n🗜️ Creating ZIP...")
    with zipfile.ZipFile("pair_signals.zip", 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in os.listdir(output_dir):
            if f.endswith('.xlsx'):
                z.write(os.path.join(output_dir, f), f)
    
    print(f"    ✅ pair_signals.zip created")
    
    print("\n" + "=" * 70)
    print("✅ SCAN COMPLETE!")
    print(f"    Stocks: {len(close_prices.columns)}")
    print(f"    Pairs tested: {total_pairs:,}")
    print(f"    Qualified: {len(results):,}")
    print(f"    FINAL: {len(df_final) if not df_final.empty else 0:,}")
    
    if not df_final.empty and len(df_final) > 0:
        print("\n📈 TOP 5 PAIRS BY TRADE QUALITY:")
        top = df_final.nlargest(5, ['Trade_Quality', 'FinalScore'])[
            ['Ticker1', 'Ticker2', 'Trade_Quality', 'MeanReversion_Rating', 
             'MeanReversion_Prob', 'FinalScore', 'Z_Score']
        ]
        for _, row in top.iterrows():
            print(f"    {row['Ticker1']:15} - {row['Ticker2']:15} | Quality={row['Trade_Quality']} | MR_Prob={row['MeanReversion_Prob']:.1f}%")
    
    print("=" * 70)

if __name__ == "__main__":
    main()
```
