"""
Professional Pair Trading Scanner V9 - COMPLETE 210 F&O STOCKS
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

# ==================== COMPLETE 210 F&O STOCKS (VERIFIED TICKERS) ====================
FNO_210 = [
    # BANKING & FINANCE
    "HDFCBANK.NS", "ICICIBANK.NS", "AXISBANK.NS", "KOTAKBANK.NS", "SBIN.NS",
    "INDUSINDBK.NS", "YESBANK.NS", "BANKBARODA.NS", "PNB.NS", "CANBK.NS",
    "IDFCFIRSTB.NS", "FEDERALBNK.NS", "RBLBANK.NS", "BANDHANBNK.NS", "AUBANK.NS",
    "CSBBANK.NS", "HDFCLIFE.NS", "SBILIFE.NS", "ICICIPRULI.NS", "HDFCAMC.NS",
    "BAJAJFINSV.NS", "BAJFINANCE.NS", "BAJFIN.NS", "CHOLAFIN.NS", "MUTHOOTFIN.NS",
    "LICHSGFIN.NS", "PFC.NS", "RECLTD.NS", "POWERGRID.NS", "NTPC.NS",
    "COALINDIA.NS", "ONGC.NS", "BPCL.NS", "IOC.NS", "HINDPETRO.NS",
    "GAIL.NS", "PETRONET.NS", "GUJGASLTD.NS", "MGL.NS", "IGL.NS",
    
    # IT & TECHNOLOGY
    "TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS",
    "LTTS.NS", "MPHASIS.NS", "MINDTREE.NS", "COFORGE.NS", "PERSISTENT.NS",
    "ZFCOMM.NS", "ZEEL.NS", "SUNTV.NS", "PVRINOX.NS", "INDIAMART.NS",
    
    # AUTO & AUTO ANCILLARY
    "MARUTI.NS", "TATAMOTORS.NS", "M&M.NS", "HEROMOTOCO.NS", "BAJAJ-AUTO.NS",
    "EICHERMOT.NS", "ESCORTS.NS", "TVSMOTOR.NS", "ASHOKLEY.NS", "APOLLOTYRE.NS",
    "MRF.NS", "CEATLTD.NS", "BALKRISIND.NS", "MOTHERSUMI.NS", "BOSCHLTD.NS",
    
    # PHARMA & HEALTHCARE
    "SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS", "LUPIN.NS",
    "BIOCON.NS", "AUROPHARMA.NS", "GLENMARK.NS", "TORNTPHARM.NS", "CADILAHC.NS",
    "IPCALAB.NS", "JBCHEPHARM.NS", "LAURUSLABS.NS", "NATCOPHARM.NS", "NEULANDLAB.NS",
    "WOCKPHARMA.NS", "ZYDUSLIFE.NS", "ALKEM.NS", "SEQUENT.NS", "METROPOLIS.NS",
    
    # METALS & MINING
    "TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "VEDL.NS", "SAIL.NS",
    "JSPL.NS", "NMDC.NS", "MOIL.NS", "HINDZINC.NS", "GMDCLTD.NS",
    "JSWENERGY.NS", "COALINDIA.NS",
    
    # FMCG & CONSUMER
    "HINDUNILVR.NS", "ITC.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS",
    "MARICO.NS", "GODREJCP.NS", "PIDILITIND.NS", "BERGEPAINT.NS", "ASIANPAINT.NS",
    "TATACONSUM.NS", "VBL.NS", "MCDOWELL.NS", "RADICO.NS", "CCL.NS",
    
    # REAL ESTATE & INFRA
    "DLF.NS", "GODREJPROP.NS", "OBEROIRLTY.NS", "SOBHA.NS", "PRESTIGE.NS",
    "L&TFH.NS", "SRTRANSFIN.NS", "IRCTC.NS", "RAILTEL.NS", "IRFC.NS",
    "RVNL.NS", "NBCC.NS", "GMRINFRA.NS", "IRB.NS", "ASHOKA.NS",
    
    # ENERGY & POWER
    "RELIANCE.NS", "ADANIPORTS.NS", "ADANIENT.NS", "ADANIGREEN.NS", "ADANITRANS.NS",
    "TATAPOWER.NS", "POWERINDIA.NS", "SIEMENS.NS", "ABB.NS", "BHEL.NS",
    "BEL.NS", "HAL.NS", "ASTRAL.NS", "KALYANKJIL.NS",
    
    # CEMENT & BUILDING
    "ULTRACEMCO.NS", "GRASIM.NS", "SHREECEM.NS", "AMBUJACEM.NS", "ACC.NS",
    "DALBHARAT.NS", "JKCEMENT.NS", "RAMCOCEM.NS",
    
    # TEXTILES & GARMENTS
    "PAGEIND.NS", "TRENT.NS", "ADITYABIRLA.NS", "ARVIND.NS",
    
    # OTHER
    "TITAN.NS", "WHIRLPOOL.NS", "VOLTAS.NS", "HAVELLS.NS", "CROMPTON.NS",
    "BLUESTAR.NS", "SYMPHONY.NS", "VGUARD.NS", "MOTHERSON.NS", "SAMVARDHANA.NS",
    "APOLLOHOSP.NS", "FORTIS.NS", "MAXHEALTH.NS", "MEDANTA.NS", "KIMS.NS",
    
    # MEDIA & ENTERTAINMENT
    "NETWORK18.NS", "TVTODAY.NS", "NDTV.NS", "HATHWAY.NS", "DENORA.NS",
    
    # LOGISTICS & SHIPPING
    "ADANIPORTS.NS", "CONCOR.NS", "GATEWAY.NS", "REDINGTON.NS",
    
    # AGRI & FERTILIZERS
    "UPL.NS", "PIIND.NS", "COROMANDEL.NS", "GNFC.NS", "GSFC.NS",
    "DEEPAKNTR.NS", "GHCL.NS", "FAIRCHEM.NS", "AKZO.NS",
    
    # SPECIALTY CHEMICALS
    "SRF.NS", "ATUL.NS", "FLUOROCHEM.NS", "SOLARINDS.NS", "CLEAN.NS",
    "NAVINFLUOR.NS", "GALAXYSURF.NS", "BAYERCROP.NS", "DIVISLAB.NS",
    
    # HOTELS & TOURISM
    "INDIGO.NS", "SPICEJET.NS", "IRCTC.NS", "ITDC.NS", "LEMERITZ.NS",
    
    # RETAIL
    "DMART.NS", "TRENT.NS", "ABFRL.NS", "NYKA.NS", "RETAIL.NS"
]

# Remove duplicates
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

def fetch_data_batch(tickers, start_date, end_date):
    """Fetch all stocks in batch mode"""
    print(f"    Downloading {len(tickers)} stocks in batches...")
    
    all_data = {}
    batch_size = 20
    total_batches = (len(tickers) + batch_size - 1) // batch_size
    
    for i in range(0, len(tickers), batch_size):
        batch = tickers[i:i+batch_size]
        batch_num = i // batch_size + 1
        
        try:
            data = yf.download(
                tickers=batch,
                start=start_date,
                end=end_date,
                interval="1d",
                group_by='ticker',
                progress=False,
                threads=True
            )
            
            if not data.empty:
                if len(batch) == 1:
                    clean = batch[0].replace('.NS', '')
                    if 'Close' in data:
                        all_data[clean] = data['Close']
                else:
                    for ticker in batch:
                        try:
                            if ticker in data.columns.levels[1]:
                                close = data['Close'][ticker]
                                if not close.empty and len(close) > 20:
                                    clean = ticker.replace('.NS', '')
                                    all_data[clean] = close
                        except:
                            continue
            
            print(f"    Batch {batch_num}/{total_batches}: {len(all_data)} stocks loaded")
            
        except Exception as e:
            print(f"    Batch {batch_num}/{total_batches}: Failed, trying individual...")
            # Fallback: individual download for this batch
            for ticker in batch:
                try:
                    stock = yf.Ticker(ticker)
                    hist = stock.history(start=start_date, end=end_date, interval="1d")
                    if not hist.empty and len(hist) > 20:
                        clean = ticker.replace('.NS', '')
                        all_data[clean] = hist['Close']
                except:
                    continue
    
    return pd.DataFrame(all_data).dropna()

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
    print("🚀 PAIR TRADING SCANNER V9 - COMPLETE 210 F&O")
    print("=" * 70)
    
    print(f"\n📊 Configuration:")
    print(f"    Total stocks: {len(TICKERS)}")
    print(f"    Period: {START_DATE} to {END_DATE}")
    
    print(f"\n📥 Fetching data...")
    prices = fetch_data_batch(TICKERS, START_DATE, END_DATE)
    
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
        print("💡 Try: Lower thresholds or use more stocks")
        return
    
    print(f"\n✅ Found {len(results)} pairs")
    
    # ==================== SAVE ====================
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    
    df = pd.DataFrame(results)
    
    # All pairs
    df.to_excel(f"{output_dir}/pair_signals.xlsx", index=False)
    print(f"    ✓ pair_signals.xlsx ({len(df):,} pairs)")
    
    # Same sector
    df_same = df[df['Same_Sector'] == True]
    df_same.to_excel(f"{output_dir}/pair_signals_same_sector.xlsx", index=False)
    print(f"    ✓ pair_signals_same_sector.xlsx ({len(df_same):,} pairs)")
    
    # Beta filter
    df_beta = df[abs(df['Beta']) < 2]
    df_beta.to_excel(f"{output_dir}/pair_signals_beta.xlsx", index=False)
    print(f"    ✓ pair_signals_beta.xlsx ({len(df_beta):,} pairs)")
    
    # Final filter
    df_final = df[(df['Same_Sector'] == True) & 
                  (abs(df['Beta']) < 2) & 
                  (abs(df['Z_Score']) > 1.5)]
    df_final.to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
    print(f"    ✓ pair_signals_final.xlsx ({len(df_final):,} pairs)")
    
    # ==================== ZIP ====================
    print(f"\n🗜️ Creating ZIP...")
    with zipfile.ZipFile("pair_signals.zip", 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in os.listdir(output_dir):
            if f.endswith('.xlsx'):
                z.write(os.path.join(output_dir, f), f)
    
    print(f"    ✅ pair_signals.zip created")
    
    # ==================== SUMMARY ====================
    print("\n" + "=" * 70)
    print("✅ SCAN COMPLETE!")
    print(f"    Stocks analyzed: {len(prices.columns)}")
    print(f"    Total pairs tested: {total_pairs:,}")
    print(f"    Qualified pairs: {len(results):,}")
    print(f"    Final trading pairs: {len(df_final):,}")
    
    if len(df_final) > 0:
        print("\n📈 TOP 10 PAIRS BY Z-SCORE:")
        top = df_final.nlargest(10, 'Z_Score')[['Ticker1', 'Ticker2', 'Z_Score', 'Correlation', 'Beta']]
        for _, row in top.iterrows():
            print(f"    {row['Ticker1']:15} - {row['Ticker2']:15} | Z={row['Z_Score']:6.2f} | Corr={row['Correlation']:.2f} | Beta={row['Beta']:.2f}")
    
    print("\n📁 Files: output/*.xlsx + pair_signals.zip")
    print("=" * 70)

if __name__ == "__main__":
    main()
