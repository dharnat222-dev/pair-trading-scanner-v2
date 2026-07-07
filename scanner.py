"""
Professional Pair Trading Scanner V10 - RELIABLE 210 F&O
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from statsmodels.tsa.stattools import coint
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
    
    data = {}
    total = len(tickers)
    
    for i, ticker in enumerate(tickers, 1):
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(start=start_date, end=end_date, interval="1d")
            if not hist.empty and len(hist) > 20:
                clean = ticker.replace('.NS', '')
                data[clean] = hist['Close']
            if i % 20 == 0:
                print(f"    Downloaded {i}/{total} stocks ({len(data)} successful)")
        except:
            if i % 50 == 0:
                print(f"    Warning: Failed at {i}/{total}")
            continue
    
    print(f"    ✅ Loaded {len(data)}/{total} stocks")
    return pd.DataFrame(data).dropna()

def analyze_pair(ticker1, ticker2, prices, sector_map):
    """Analyze a single pair"""
    s1 = prices[ticker1]
    s2 = prices[ticker2]
    
    if len(s1) < 20 or len(s2) < 20:
        return None
    
    ret1 = s1.pct_change().dropna()
    ret2 = s2.pct_change().dropna()
    
    if len(ret1) < 20 or len(ret2) < 20:
        return None
    
    corr = ret1.corr(ret2)
    if pd.isna(corr) or abs(corr) < 0.3:
        return None
    
    try:
        score, p_value, _ = coint(s1, s2)
    except:
        return None
    
    if p_value > 0.10:
        return None
    
    cov_matrix = np.cov(ret1, ret2)
    beta = cov_matrix[0, 1] / cov_matrix[0, 0] if cov_matrix[0, 0] != 0 else 0
    
    spread = s1 - beta * s2
    zscore = (spread.iloc[-1] - spread.mean()) / spread.std()
    vol = ret1.std() * np.sqrt(252)
    
    sector1 = sector_map.get(ticker1, 'Unknown')
    sector2 = sector_map.get(ticker2, 'Unknown')
    same = sector1 == sector2 and sector1 != 'Unknown'
    
    return {
        'Ticker1': ticker1, 'Ticker2': ticker2,
        'Correlation': round(corr, 4),
        'Cointegration_PValue': round(p_value, 4),
        'Z_Score': round(zscore, 4),
        'Beta': round(beta, 4),
        'Volatility': round(vol, 4),
        'Sector1': sector1, 'Sector2': sector2,
        'Same_Sector': same
    }

def main():
    print("=" * 70)
    print("🚀 PAIR TRADING SCANNER V10 - RELIABLE")
    print("=" * 70)
    
    print(f"\n📊 Configuration:")
    print(f"    Total stocks: {len(TICKERS)}")
    print(f"    Period: {START_DATE} to {END_DATE}")
    
    print(f"\n📥 Fetching data...")
    prices = fetch_data_individual(TICKERS, START_DATE, END_DATE)
    
    if prices.empty:
        print("❌ No data available")
        return
    
    print(f"\n✅ Loaded {len(prices.columns)} stocks")
    
    if len(prices.columns) < 2:
        print("❌ Need at least 2 stocks")
        return
    
    print(f"\n🏢 Building sector map...")
    sector_map = {t: get_sector(t) for t in prices.columns}
    sectors = len(set(sector_map.values()))
    print(f"    ✅ {sectors} sectors found")
    
    tickers = list(prices.columns)
    total_pairs = len(tickers) * (len(tickers) - 1) // 2
    
    print(f"\n🔍 Testing {total_pairs:,} pairs...")
    print("    Filters: Correlation≥0.3 | Cointegration≤0.10 | Beta<2 | Z-Score>1.5")
    
    pairs = [(tickers[i], tickers[j]) 
             for i in range(len(tickers)) 
             for j in range(i+1, len(tickers))]
    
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
            
            if processed % 500 == 0 or processed == total_pairs:
                print(f"    Processed {processed:,}/{total_pairs:,} pairs ({len(results)} found)")
    
    if not results:
        print("\n⚠️  No pairs found!")
        return
    
    print(f"\n✅ Found {len(results)} pairs")
    
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    
    df = pd.DataFrame(results)
    
    df.to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
    print(f"    ✓ pair_signals.xlsx ({len(df):,} pairs)")
    
    df_same = df[df['Same_Sector'] == True]
    df_same.to_excel(f"{output_dir}/pair_signals_same_sector.xlsx", index=False)
    print(f"    ✓ pair_signals_same_sector.xlsx ({len(df_same):,} pairs)")
    
    df_beta = df[abs(df['Beta']) < 2]
    df_beta.to_excel(f"{output_dir}/pair_signals_beta.xlsx", index=False)
    print(f"    ✓ pair_signals_beta.xlsx ({len(df_beta):,} pairs)")
    
    df_final = df[(df['Same_Sector'] == True) & 
                  (abs(df['Beta']) < 2) & 
                  (abs(df['Z_Score']) > 1.5)]
    df_final.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
    print(f"    ✓ pair_signals_final.xlsx ({len(df_final):,} pairs)")
    
    print(f"\n🗜️ Creating ZIP...")
    with zipfile.ZipFile("pair_signals.zip", 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in os.listdir(output_dir):
            if f.endswith('.xlsx'):
                z.write(os.path.join(output_dir, f), f)
    
    print(f"    ✅ pair_signals.zip created")
    
    print("\n" + "=" * 70)
    print("✅ SCAN COMPLETE!")
    print(f"    Stocks: {len(prices.columns)}")
    print(f"    Pairs tested: {total_pairs:,}")
    print(f"    Qualified: {len(results):,}")
    print(f"    FINAL: {len(df_final):,}")
    
    if len(df_final) > 0:
        print("\n📈 TOP 5 PAIRS:")
        top = df_final.nlargest(5, 'Z_Score')[['Ticker1', 'Ticker2', 'Z_Score', 'Correlation']]
        for _, row in top.iterrows():
            print(f"    {row['Ticker1']:15} - {row['Ticker2']:15} | Z={row['Z_Score']:.2f}")
    
    print("=" * 70)

if __name__ == "__main__":
    main()
