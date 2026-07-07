"""
Professional Pair Trading Scanner V6 - 210 F&O STOCKS OPTIMIZED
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

# ==================== CONFIGURATION ====================
# All 210 F&O stocks with .NS suffix
FNO_STOCKS = [
    "RELIANCE.NS", "TCS.NS", "HDFC.NS", "INFY.NS", "HINDUNILVR.NS",
    "ICICIBANK.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "HCLTECH.NS", "WIPRO.NS", "AXISBANK.NS", "LT.NS", "ASIANPAINT.NS",
    "MARUTI.NS", "SUNPHARMA.NS", "TITAN.NS", "ULTRACEMCO.NS", "BAJFINANCE.NS",
    "NTPC.NS", "ONGC.NS", "POWERGRID.NS", "M&M.NS", "TATASTEEL.NS",
    "JSWSTEEL.NS", "HDFCLIFE.NS", "SBILIFE.NS", "ICICIPRULI.NS", "HDFCAMC.NS",
    "BAJAJFINSV.NS", "TECHM.NS", "NESTLEIND.NS", "BRITANNIA.NS", "HINDALCO.NS",
    "GRASIM.NS", "DIVISLAB.NS", "DRREDDY.NS", "CIPLA.NS", "APOLLOHOSP.NS",
    "COALINDIA.NS", "SHREECEM.NS", "EICHERMOT.NS", "HEROMOTOCO.NS", "BAJAJ-AUTO.NS",
    "TATAMOTORS.NS", "TATACONSUM.NS", "TATAPOWER.NS", "VEDL.NS", "INDUSINDBK.NS",
    "YESBANK.NS", "BANKBARODA.NS", "PNB.NS", "CANBK.NS", "IOC.NS",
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
    "ASTRAL.NS", "BERGEPAINT.NS", "INDIGO.NS", "SPICEJET.NS", "GMRINFRA.NS",
    "L&TFH.NS", "RBLBANK.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS", "BANDHANBNK.NS",
    "AUBANK.NS", "CSBBANK.NS", "KSCL.NS", "NAM-INDIA.NS", "DELTACORP.NS",
    "JINDALSTEL.NS", "JSWENERGY.NS", "JSPL.NS", "NMDC.NS", "MOIL.NS",
    "HINDZINC.NS", "GMDCLTD.NS", "GUJGASLTD.NS", "PETRONET.NS", "CASTROLIND.NS",
    "HINDPETRO.NS", "INDIAMART.NS", "METROPOLIS.NS", "SIS.NS", "KEI.NS",
    "VGUARD.NS", "SYMPHONY.NS", "VBL.NS", "MCDOWELL-N.NS", "SUNTECK.NS",
    "PNCINFRA.NS", "HGINFRA.NS", "IRCTC.NS", "RAILTEL.NS", "IRFC.NS",
    "RVNL.NS", "NBCC.NS", "NPTC.NS", "POWERINDIA.NS", "SIEMENS.NS",
    "AIAENG.NS", "KIRLOSBROS.NS", "LTF.NS", "M&MFIN.NS", "RELAXO.NS",
    "TIMKEN.NS", "SKFINDIA.NS", "FAIRCHEM.NS", "GALAXYSURF.NS", "AKZO.NS",
    "BAYERCROP.NS", "DEEPAKNTR.NS", "GHCL.NS", "JBCHEPHARM.NS", "NATCOPHARM.NS",
    "NEULANDLAB.NS", "SEQUENT.NS", "SUNPHARMA.NS", "WOCKPHARMA.NS", "ZYDUSLIFE.NS",
    "ALKEM.NS", "CADILAHC.NS", "IPCALAB.NS", "JUBLFOOD.NS", "RADICO.NS",
    "CCL.NS", "NDTV.NS", "TVTODAY.NS", "NETWORK18.NS", "HATHWAY.NS",
    "DENORA.NS", "AMBER.NS", "BBL.NS", "HPL.NS", "IGL.NS",
    "MGL.NS", "CNH.NS", "ASHOKA.NS", "IRB.NS", "ITDC.NS"
]

# Fallback config
try:
    from config import TICKERS, START_DATE, END_DATE
    TICKERS = [t if t.endswith('.NS') else t + '.NS' for t in TICKERS]
except:
    TICKERS = FNO_STOCKS
    START_DATE = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
    END_DATE = datetime.now().strftime("%Y-%m-%d")

try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return "UNKNOWN"

# ==================== CORE FUNCTIONS ====================

def fetch_data(tickers, start_date, end_date):
    """Fetch stock data in batches for speed"""
    data = {}
    total = len(tickers)
    
    print(f"    Downloading {total} stocks (this may take 3-5 minutes)...")
    
    for i, ticker in enumerate(tickers, 1):
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 20:
                clean_ticker = ticker.replace('.NS', '')
                data[clean_ticker] = hist['Close']
            
            # Show progress every 20 stocks
            if i % 20 == 0:
                print(f"    Downloaded {i}/{total} stocks ({len(data)} successful)")
                
        except Exception:
            continue
    
    print(f"    ✓ Successfully loaded {len(data)}/{total} stocks")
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
    
    # Correlation filter (looser for more pairs)
    corr = ret1.corr(ret2)
    if pd.isna(corr) or abs(corr) < 0.3:
        return None
    
    # Cointegration test
    try:
        score, p_value, _ = coint(s1, s2)
    except:
        return None
    
    if p_value > 0.10:
        return None
    
    # Beta calculation
    cov_matrix = np.cov(ret1, ret2)
    beta = cov_matrix[0, 1] / cov_matrix[0, 0] if cov_matrix[0, 0] != 0 else 0
    
    # Z-Score
    spread = s1 - beta * s2
    zscore = (spread.iloc[-1] - spread.mean()) / spread.std()
    
    # Volatility
    volatility = ret1.std() * np.sqrt(252)
    
    # Sector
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

# ==================== MAIN ====================

def main():
    """Main execution with 210 F&O stocks"""
    print("=" * 70)
    print("🚀 PAIR TRADING SCANNER V6 - 210 F&O STOCKS")
    print("=" * 70)
    
    print(f"\n📊 Configuration:")
    print(f"    Total stocks: {len(TICKERS)}")
    print(f"    Start Date: {START_DATE}")
    print(f"    End Date: {END_DATE}")
    
    print(f"\n📥 Fetching stock data...")
    prices = fetch_data(TICKERS, START_DATE, END_DATE)
    
    if prices.empty:
        print("❌ No data available")
        return
    
    if len(prices.columns) < 2:
        print("❌ Need at least 2 stocks")
        return
    
    print(f"\n🏢 Building sector map...")
    try:
        sector_map = {ticker: get_sector(ticker) for ticker in prices.columns}
    except:
        sector_map = {ticker: "UNKNOWN" for ticker in prices.columns}
    
    print(f"    Sectors found: {len(set(sector_map.values()))}")
    
    tickers = list(prices.columns)
    total_pairs = len(tickers) * (len(tickers) - 1) // 2
    pairs = [(tickers[i], tickers[j]) 
             for i in range(len(tickers)) 
             for j in range(i+1, len(tickers))]
    
    print(f"\n🔍 Testing {total_pairs} pairs with filters:")
    print("    ✅ Correlation ≥ 0.3")
    print("    ✅ Cointegration p-value ≤ 0.10")
    print("    ✅ |Beta| < 2 (final)")
    print("    ✅ |Z-Score| > 1.5 (final)")
    print("    ✅ Same Sector (filtered)")
    
    print(f"\n⚡ Scanning pairs (parallel processing, 8 workers)...")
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
            
            # Show progress every 500 pairs
            if processed % 500 == 0 or processed == total_pairs:
                print(f"    Processed {processed}/{total_pairs} pairs ({len(results)} qualified)")
    
    if not results:
        print("\n⚠️  No pairs found!")
        print("💡 Suggestions:")
        print("   - Add more stocks")
        print("   - Use longer time period")
        print("   - Lower correlation threshold to 0.25")
        return
    
    print(f"\n✅ Found {len(results)} qualified pairs")
    
    df = pd.DataFrame(results)
    
    print(f"\n📁 Generating Excel files...")
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    
    # All qualified pairs
    df.to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
    print(f"    ✓ pair_signals.xlsx ({len(df)} pairs)")
    
    # Same sector filter
    df_same_sector = df[df['Same_Sector'] == True]
    df_same_sector.to_excel(f"{output_dir}/pair_signals_same_sector.xlsx", index=False)
    print(f"    ✓ pair_signals_same_sector.xlsx ({len(df_same_sector)} pairs)")
    
    # Beta filter
    df_beta = df[abs(df['Beta']) < 2]
    df_beta.to_excel(f"{output_dir}/pair_signals_beta.xlsx", index=False)
    print(f"    ✓ pair_signals_beta.xlsx ({len(df_beta)} pairs)")
    
    # Final filter: same sector + beta < 2 + zscore > 1.5
    df_final = df[(df['Same_Sector'] == True) & 
                  (abs(df['Beta']) < 2) & 
                  (abs(df['Z_Score']) > 1.5)]
    df_final.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
    print(f"    ✓ pair_signals_final.xlsx ({len(df_final)} pairs)")
    
    print(f"\n🗜️ Creating ZIP archive...")
    create_optimized_zip(output_dir, "pair_signals.zip")
    print(f"    ✓ pair_signals.zip created")
    
    print("\n" + "=" * 70)
    print("✅ SCAN COMPLETE!")
    print(f"    Total pairs found: {len(df)}")
    print(f"    Final trading pairs: {len(df_final)}")
    print("=" * 70)
    
    # Summary of top pairs
    if len(df_final) > 0:
        print("\n📈 Top 5 Pairs by Z-Score:")
        top_pairs = df_final.nlargest(5, 'Z_Score')[['Ticker1', 'Ticker2', 'Z_Score', 'Correlation']]
        print(top_pairs.to_string(index=False))

if __name__ == "__main__":
    main()
