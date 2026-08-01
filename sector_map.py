# sector_map.py
"""
Sector Mapping for NSE F&O Stocks - Professional Pair Trading Scanner V5
Only same-sector pairs are considered as per requirements.
"""

# Your existing SECTOR_MAP - kept 100% unchanged
SECTOR_MAP = {
    SECTOR_MAP = {

    # ================= IT =================
    "TCS.NS": "IT",
    "INFY.NS": "IT",
    "HCLTECH.NS": "IT",
    "WIPRO.NS": "IT",
    "TECHM.NS": "IT",
    "COFORGE.NS": "IT",
    "LTTS.NS": "IT",
    "MPHASIS.NS": "IT",
    "PERSISTENT.NS": "IT",
    "KPITTECH.NS": "IT",
    "OFSS.NS": "IT",
    "KAYNES.NS": "IT",
    "TATAELXSI.NS": "IT",

    # ================= BANK =================
    "HDFCBANK.NS": "BANK",
    "ICICIBANK.NS": "BANK",
    "SBIN.NS": "BANK",
    "AXISBANK.NS": "BANK",
    "KOTAKBANK.NS": "BANK",
    "INDUSINDBK.NS": "BANK",
    "BANKBARODA.NS": "BANK",
    "PNB.NS": "BANK",
    "FEDERALBNK.NS": "BANK",
    "IDFCFIRSTB.NS": "BANK",
    "AUBANK.NS": "BANK",
    "CANBK.NS": "BANK",
    "UNIONBANK.NS": "BANK",
    "BANKINDIA.NS": "BANK",
    "INDIANB.NS": "BANK",
    "YESBANK.NS": "BANK",

    # ================= FINANCE =================
    "BAJFINANCE.NS": "FINANCE",
    "SBICARD.NS": "FINANCE",
    "SBILIFE.NS": "FINANCE",
    "SHRIRAMFIN.NS": "FINANCE",
    "LICI.NS": "FINANCE",
    "LTF.NS": "FINANCE",
    "JIOFIN.NS": "FINANCE",
    "PAYTM.NS": "FINANCE",
    "360ONE.NS": "FINANCE",
    "BSE.NS": "FINANCE",
    "CAMS.NS": "FINANCE",
    "CDSL.NS": "FINANCE",
    "IREDA.NS": "FINANCE",
    "IRFC.NS": "FINANCE",
    "KFINTECH.NS": "FINANCE",
    "MANAPPURAM.NS": "FINANCE",
    "MOTILALOFS.NS": "FINANCE",
    "NAM-INDIA.NS": "FINANCE",
    "NUVAMA.NS": "FINANCE",
    "PNBHOUSING.NS": "FINANCE",
    "POLICYBZR.NS": "FINANCE",
    "ABCAPITAL.NS": "FINANCE",

    # ================= AUTO =================
    "MARUTI.NS": "AUTO",
    "M&M.NS": "AUTO",
    "HEROMOTOCO.NS": "AUTO",
    "EICHERMOT.NS": "AUTO",
    "TVSMOTOR.NS": "AUTO",
    "TMPV.NS": "AUTO",
    "SONACOMS.NS": "AUTO",
    "MOTHERSON.NS": "AUTO",
    "TIINDIA.NS": "AUTO",
    "UNOMINDA.NS": "AUTO",
    "EXIDEIND.NS": "AUTO",
    # ================= PHARMA =================
    "SUNPHARMA.NS": "PHARMA",
    "DRREDDY.NS": "PHARMA",
    "CIPLA.NS": "PHARMA",
    "DIVISLAB.NS": "PHARMA",
    "LUPIN.NS": "PHARMA",
    "AUROPHARMA.NS": "PHARMA",
    "BIOCON.NS": "PHARMA",
    "TORNTPHARM.NS": "PHARMA",
    "LAURUSLABS.NS": "PHARMA",
    "ZYDUSLIFE.NS": "PHARMA",

    # ================= HEALTHCARE =================
    "APOLLOHOSP.NS": "HEALTHCARE",
    "FORTIS.NS": "HEALTHCARE",

    # ================= FMCG =================
    "ITC.NS": "FMCG",
    "HINDUNILVR.NS": "FMCG",
    "NESTLEIND.NS": "FMCG",
    "TATACONSUM.NS": "FMCG",
    "BRITANNIA.NS": "FMCG",
    "DABUR.NS": "FMCG",
    "GODREJCP.NS": "FMCG",
    "PATANJALI.NS": "FMCG",
    "RADICO.NS": "FMCG",
    "UNITDSPR.NS": "FMCG",
    "VBL.NS": "FMCG",
    "GODFRYPHLP.NS": "FMCG",

    # ================= CHEMICALS =================
    "PIDILITIND.NS": "CHEMICALS",
    "ASIANPAINT.NS": "CHEMICALS",
    "BERGEPAINT.NS": "CHEMICALS",
    "SRF.NS": "CHEMICALS",
    "DEEPAKNTR.NS": "CHEMICALS",
    "UPL.NS": "CHEMICALS",
    "COROMANDEL.NS": "CHEMICALS",
    "SOLARINDS.NS": "CHEMICALS",

    # ================= CEMENT =================
    "ULTRACEMCO.NS": "CEMENT",
    "GRASIM.NS": "CEMENT",
    "AMBUJACEM.NS": "CEMENT",
    "SHREECEM.NS": "CEMENT",
    "RAMCOCEM.NS": "CEMENT",
    "DALBHARAT.NS": "CEMENT",

    # ================= METALS =================
    "TATASTEEL.NS": "METALS",
    "JSWSTEEL.NS": "METALS",
    "HINDALCO.NS": "METALS",
    "SAIL.NS": "METALS",
    "JINDALSTEL.NS": "METALS",
    "VEDL.NS": "METALS",
    "NMDC.NS": "METALS",
    "HINDCOPPER.NS": "METALS",
    "NATIONALUM.NS": "METALS",
    "HINDZINC.NS": "METALS",
    # ================= POWER =================
    "NTPC.NS": "POWER",
    "POWERGRID.NS": "POWER",
    "TATAPOWER.NS": "POWER",
    "TORNTPOWER.NS": "POWER",
    "ADANIPOWER.NS": "POWER",
    "ADANIENSOL.NS": "POWER",
    "POWERINDIA.NS": "POWER",
    "JSWENERGY.NS": "POWER",
    "WAAREEENER.NS": "POWER",
    "SUZLON.NS": "POWER",
    "PGEL.NS": "POWER",
    "INOXWIND.NS": "POWER",
    "KEI.NS": "POWER",
    "POLYCAB.NS": "POWER",
    "APLAPOLLO.NS": "POWER",

    # ================= OIL & GAS =================
    "RELIANCE.NS": "OIL_GAS",
    "ONGC.NS": "OIL_GAS",
    "IOC.NS": "OIL_GAS",
    "HINDPETRO.NS": "OIL_GAS",

    # ================= INFRA =================
    "LT.NS": "INFRA",
    "ADANIPORTS.NS": "INFRA",
    "SIEMENS.NS": "INFRA",
    "BHEL.NS": "INFRA",
    "CUMMINSIND.NS": "INFRA",
    "NBCC.NS": "INFRA",
    "RVNL.NS": "INFRA",
    "SUPREMEIND.NS": "INFRA",
    "KALYANKJIL.NS": "INFRA",

    # ================= REALTY =================
    "DLF.NS": "REALTY",
    "LODHA.NS": "REALTY",
    "GODREJPROP.NS": "REALTY",
    "OBEROIRLTY.NS": "REALTY",
    "PRESTIGE.NS": "REALTY",
    "PHOENIXLTD.NS": "REALTY",

    # ================= DEFENCE =================
    "HAL.NS": "DEFENCE",
    "COCHINSHIP.NS": "DEFENCE",
    "MAZDOCK.NS": "DEFENCE",

    # ================= TELECOM =================
    "BHARTIARTL.NS": "TELECOM",
    "IDEA.NS": "TELECOM",
    "INDUSTOWER.NS": "TELECOM",

    # ================= AVIATION =================
    "INDIGO.NS": "AVIATION",
    "INTERGLOBE.NS": "AVIATION",
    # ================= CONSUMER =================
    "DIXON.NS": "CONSUMER",
    "NYKAA.NS": "CONSUMER",
    "SWIGGY.NS": "CONSUMER",
    "VOLTAS.NS": "CONSUMER",
    "VMM.NS": "CONSUMER",
    "TITAN.NS": "CONSUMER",
    "CROMPTON.NS": "CONSUMER",
    "BOSCHLTD.NS": "CONSUMER",
    "MRF.NS": "CONSUMER",
    "PAGEIND.NS": "CONSUMER",

    # ================= LOGISTICS =================
    "DELHIVERY.NS": "LOGISTICS",

    # ================= MINING =================
    "COALINDIA.NS": "MINING",

    # ================= EXCHANGE =================
    "MCX.NS": "EXCHANGE",

    # ================= MISC =================
    "BSE.NS": "EXCHANGE",
    "CAMS.NS": "EXCHANGE",
    "CDSL.NS": "EXCHANGE",

    "TRIDENT.NS": "TEXTILE",
    "WELCORP.NS": "TEXTILE",

    "NAUKRI.NS": "INTERNET",
    "ZOMATO.NS": "INTERNET",
    "PAYTM.NS": "INTERNET",
    "POLICYBZR.NS": "INTERNET",

    "PVRINOX.NS": "MEDIA",
    "ZEEL.NS": "MEDIA",

    "RECLTD.NS": "FINANCE",
    "MGL.NS": "GAS",
    "IOCL.NS": "OIL_GAS",
    "TMB.NS": "BANK",
    "GMRINFRA.NS": "INFRA",
    "JINDALSAW.NS": "METALS",
    "RENUKA.NS": "SUGAR",
    "STAR.NS": "RETAIL",
    "PEL.NS": "FINANCE",
    "PIRAMAL.NS": "FINANCE",
    "UJJIVAN.NS": "BANK",
    "ITI.NS": "TELECOM"
}
}

def get_sector_map():
    """
    Returns the sector mapping dictionary.
    Used by scanner.py for same-sector pair filtering.
    """
    return SECTOR_MAP


def get_sector(symbol):
    """Helper function to get sector for a symbol (with or without .NS)"""
    if not symbol.endswith(".NS"):
        symbol = symbol + ".NS"
    return SECTOR_MAP.get(symbol, "UNKNOWN")


# Utility for summary
if __name__ == "__main__":
    sector_map = get_sector_map()
    sectors = {}
    for stock, sector in sector_map.items():
        sectors[sector] = sectors.get(sector, 0) + 1
    
    print(f"Total stocks mapped: {len(sector_map)}")
    print("Sector Distribution:")
    for sector, count in sorted(sectors.items(), key=lambda x: x[1], reverse=True):
        print(f"  {sector}: {count} stocks")
