# sector_map.py
"""
Sector Mapping for NSE F&O Stocks - Professional Pair Trading Scanner V5
Primary business-group mapping with optional multi-group membership for cross-sector screening.
"""

# Industry buckets are grouped by related business models for broader pair screening; verify pair-level fundamentals before trading.
# They are intentionally narrower than broad macro sectors. This is a practical
# mapping, not a substitute for the official NSE four-level classification.
SECTOR_MAP = {
    
   # ================= PART 1 =================

"360ONE.NS": "FINANCIAL_SERVICES",
"ABB.NS": "INDUSTRIAL_EQUIPMENT",
"APLAPOLLO.NS": "BUILDING_MATERIALS",
"AUBANK.NS": "BANKS",
"ADANIENSOL.NS": "POWER_UTILITIES",
"ADANIENT.NS": "DIVERSIFIED",
"ADANIGREEN.NS": "POWER_UTILITIES",
"ADANIPORTS.NS": "INFRASTRUCTURE",
"ADANIPOWER.NS": "POWER_UTILITIES",
"ABCAPITAL.NS": "FINANCIAL_SERVICES",
"ALKEM.NS": "PHARMA_BIOTECH",
"AMBER.NS": "CONSUMER_DURABLES",
"AMBUJACEM.NS": "CEMENT",
"ANGELONE.NS": "FINANCIAL_SERVICES",
"APOLLOHOSP.NS": "HEALTHCARE_SERVICES",
"ASHOKLEY.NS": "AUTO_OEM",
"ASIANPAINT.NS": "BUILDING_MATERIALS",
"ASTRAL.NS": "BUILDING_MATERIALS",
"AUROPHARMA.NS": "PHARMA_BIOTECH",
"DMART.NS": "RETAIL",
"AXISBANK.NS": "BANKS",
"BSE.NS": "EXCHANGES_DEPOSITORY",
"BAJAJ-AUTO.NS": "AUTO_OEM",
"BAJFINANCE.NS": "FINANCIAL_SERVICES",
"BAJAJFINSV.NS": "FINANCIAL_SERVICES",
"BAJAJHLDNG.NS": "FINANCIAL_SERVICES",
"BANDHANBNK.NS": "BANKS",
"BANKBARODA.NS": "BANKS",
"BANKINDIA.NS": "BANKS",
"BDL.NS": "DEFENCE",
"BEL.NS": "DEFENCE",
"BHARATFORG.NS": "AUTO_COMPONENTS",
"BHEL.NS": "INDUSTRIAL_EQUIPMENT",
"BPCL.NS": "OIL_GAS",
"BHARTIARTL.NS": "TELECOM",
"BIOCON.NS": "PHARMA_BIOTECH",
"BLUESTARCO.NS": "CONSUMER_DURABLES",
"BOSCHLTD.NS": "AUTO_COMPONENTS",
"BRITANNIA.NS": "FMCG",
"CGPOWER.NS": "ELECTRICAL_EQUIPMENT",
"CANBK.NS": "BANKS",
"CDSL.NS": "EXCHANGES_DEPOSITORY",
# ================= PART 2 =================

"CHOLAFIN.NS": "FINANCIAL_SERVICES",
"CIPLA.NS": "PHARMA_BIOTECH",
"COALINDIA.NS": "METALS_MINING",
"COCHINSHIP.NS": "DEFENCE",
"COFORGE.NS": "IT_SOFTWARE",
"COLPAL.NS": "FMCG",
"CAMS.NS": "EXCHANGES_DEPOSITORY",
"CONCOR.NS": "TRANSPORT_LOGISTICS",
"CROMPTON.NS": "CONSUMER_DURABLES",
"CUMMINSIND.NS": "INDUSTRIAL_EQUIPMENT",
"DLF.NS": "REALTY",
"DABUR.NS": "FMCG",
"DALBHARAT.NS": "CEMENT",
"DELHIVERY.NS": "TRANSPORT_LOGISTICS",
"DIVISLAB.NS": "PHARMA_BIOTECH",
"DIXON.NS": "CONSUMER_DURABLES",
"DRREDDY.NS": "PHARMA_BIOTECH",
"ETERNAL.NS": "INTERNET_DIGITAL",
"EICHERMOT.NS": "AUTO_OEM",
"FORCEMOT.NS": "AUTO_OEM",
"NYKAA.NS": "INTERNET_DIGITAL",
"FORTIS.NS": "HEALTHCARE_SERVICES",
"GAIL.NS": "OIL_GAS",
"GVT&D.NS": "ELECTRICAL_EQUIPMENT",
"GMRAIRPORT.NS": "INFRASTRUCTURE",
"GLENMARK.NS": "PHARMA_BIOTECH",
"GODFRYPHLP.NS": "FMCG",
"GODREJCP.NS": "FMCG",
"GODREJPROP.NS": "REALTY",
"GRASIM.NS": "DIVERSIFIED",
"HCLTECH.NS": "IT_SOFTWARE",
"HDFCAMC.NS": "FINANCIAL_SERVICES",
"HDFCBANK.NS": "BANKS",
"HDFCLIFE.NS": "FINANCIAL_SERVICES",
"HAVELLS.NS": "CONSUMER_DURABLES",
"HEROMOTOCO.NS": "AUTO_OEM",
"HINDALCO.NS": "METALS_MINING",
"HAL.NS": "DEFENCE",
"HINDPETRO.NS": "OIL_GAS",
"HINDUNILVR.NS": "FMCG",
"HINDZINC.NS": "METALS_MINING",
"POWERINDIA.NS": "ELECTRICAL_EQUIPMENT",
# ================= PART 3 =================

"HYUNDAI.NS": "AUTO_OEM",
"ICICIBANK.NS": "BANKS",
"ICICIGI.NS": "FINANCIAL_SERVICES",
"ICICIPRULI.NS": "FINANCIAL_SERVICES",
"IDFCFIRSTB.NS": "BANKS",
"ITC.NS": "FMCG",
"INDIANB.NS": "BANKS",
"IEX.NS": "EXCHANGES_DEPOSITORY",
"IOC.NS": "OIL_GAS",
"IRFC.NS": "FINANCIAL_SERVICES",
"IREDA.NS": "FINANCIAL_SERVICES",
"INDUSTOWER.NS": "TELECOM",
"INDUSINDBK.NS": "BANKS",
"NAUKRI.NS": "INTERNET_DIGITAL",
"INFY.NS": "IT_SOFTWARE",
"INOXWIND.NS": "ELECTRICAL_EQUIPMENT",
"INDIGO.NS": "TRANSPORT_LOGISTICS",
"JINDALSTEL.NS": "METALS_MINING",
"JSWENERGY.NS": "POWER_UTILITIES",
"JSWSTEEL.NS": "METALS_MINING",
"JIOFIN.NS": "FINANCIAL_SERVICES",
"JUBLFOOD.NS": "CONSUMER_HOSPITALITY",
"KEI.NS": "ELECTRICAL_EQUIPMENT",
"KPITTECH.NS": "IT_SOFTWARE",
"KALYANKJIL.NS": "RETAIL",
"KAYNES.NS": "ELECTRICAL_EQUIPMENT",
"KFINTECH.NS": "FINANCIAL_SERVICES",
"KOTAKBANK.NS": "BANKS",
"LTF.NS": "FINANCIAL_SERVICES",
"LICHSGFIN.NS": "FINANCIAL_SERVICES",
"LTM.NS": "IT_SOFTWARE",
"LT.NS": "INFRASTRUCTURE",
"LAURUSLABS.NS": "PHARMA_BIOTECH",
"LICI.NS": "FINANCIAL_SERVICES",
"LODHA.NS": "REALTY",
"LUPIN.NS": "PHARMA_BIOTECH",
"M&M.NS": "AUTO_OEM",
"MANAPPURAM.NS": "FINANCIAL_SERVICES",
"MANKIND.NS": "PHARMA_BIOTECH",
"MARICO.NS": "FMCG",
"MARUTI.NS": "AUTO_OEM",
"MFSL.NS": "FINANCIAL_SERVICES",
# ================= PART 4 =================

"MAXHEALTH.NS": "HEALTHCARE_SERVICES",
"MAZDOCK.NS": "DEFENCE",
"MOTILALOFS.NS": "FINANCIAL_SERVICES",
"MPHASIS.NS": "IT_SOFTWARE",
"MCX.NS": "EXCHANGES_DEPOSITORY",
"MUTHOOTFIN.NS": "FINANCIAL_SERVICES",
"NBCC.NS": "INFRASTRUCTURE",
"NHPC.NS": "POWER_UTILITIES",
"NMDC.NS": "METALS_MINING",
"NTPC.NS": "POWER_UTILITIES",
"NATIONALUM.NS": "METALS_MINING",
"NESTLEIND.NS": "FMCG",
"NAM-INDIA.NS": "FINANCIAL_SERVICES",
"OBEROIRLTY.NS": "REALTY",
"ONGC.NS": "OIL_GAS",
"OIL.NS": "OIL_GAS",
"PAYTM.NS": "FINANCIAL_SERVICES",
"OFSS.NS": "IT_SOFTWARE",
"POLICYBZR.NS": "INTERNET_DIGITAL",
"PGEL.NS": "CONSUMER_DURABLES",
"PIIND.NS": "CHEMICALS",
"PNBHOUSING.NS": "FINANCIAL_SERVICES",
"PAGEIND.NS": "RETAIL",
"PATANJALI.NS": "FMCG",
"PERSISTENT.NS": "IT_SOFTWARE",
"PETRONET.NS": "OIL_GAS",
"PIDILITIND.NS": "CHEMICALS",
"POLYCAB.NS": "ELECTRICAL_EQUIPMENT",
"PFC.NS": "FINANCIAL_SERVICES",
"POWERGRID.NS": "POWER_UTILITIES",
"PREMIERENE.NS": "ELECTRICAL_EQUIPMENT",
"PRESTIGE.NS": "REALTY",
"PNB.NS": "BANKS",
"RBLBANK.NS": "BANKS",
"RECLTD.NS": "FINANCIAL_SERVICES",
"RADICO.NS": "FMCG",
"RVNL.NS": "INFRASTRUCTURE",
"RELIANCE.NS": "DIVERSIFIED",
"SBICARD.NS": "FINANCIAL_SERVICES",
"SBILIFE.NS": "FINANCIAL_SERVICES",
"SHREECEM.NS": "CEMENT",
"SRF.NS": "CHEMICALS",
# ================= PART 5 =================

"MOTHERSON.NS": "AUTO_COMPONENTS",
"SHRIRAMFIN.NS": "FINANCIAL_SERVICES",
"SIEMENS.NS": "INDUSTRIAL_EQUIPMENT",
"SOLARINDS.NS": "DEFENCE",
"SONACOMS.NS": "AUTO_COMPONENTS",
"SBIN.NS": "BANKS",
"SAIL.NS": "METALS_MINING",
"SUNPHARMA.NS": "PHARMA_BIOTECH",
"SUPREMEIND.NS": "BUILDING_MATERIALS",
"SUZLON.NS": "ELECTRICAL_EQUIPMENT",
"SWIGGY.NS": "CONSUMER_HOSPITALITY",
"TATACONSUM.NS": "FMCG",
"TVSMOTOR.NS": "AUTO_OEM",
"TCS.NS": "IT_SOFTWARE",
"TATAELXSI.NS": "IT_SOFTWARE",
"TMPV.NS": "AUTO_OEM",
"TATAPOWER.NS": "POWER_UTILITIES",
"TATASTEEL.NS": "METALS_MINING",
"TECHM.NS": "IT_SOFTWARE",
"FEDERALBNK.NS": "BANKS",
"INDHOTEL.NS": "CONSUMER_HOSPITALITY",
"PHOENIXLTD.NS": "REALTY",
"TITAN.NS": "RETAIL",
"TORNTPHARM.NS": "PHARMA_BIOTECH",
"TRENT.NS": "RETAIL",
"TIINDIA.NS": "AUTO_COMPONENTS",
"UNOMINDA.NS": "AUTO_COMPONENTS",
"UPL.NS": "CHEMICALS",
"ULTRACEMCO.NS": "CEMENT",
"UNIONBANK.NS": "BANKS",
"UNITDSPR.NS": "FMCG",
"VBL.NS": "FMCG",
"VEDL.NS": "METALS_MINING",
"VMM.NS": "RETAIL",
"IDEA.NS": "TELECOM",
"VOLTAS.NS": "CONSUMER_DURABLES",
"WAAREEENER.NS": "ELECTRICAL_EQUIPMENT",
"WIPRO.NS": "IT_SOFTWARE",
"YESBANK.NS": "BANKS",
"ZYDUSLIFE.NS": "PHARMA_BIOTECH",
    
}


# Multi-group membership is used for candidate discovery only. A stock remains one
# listed security; segment memberships do not imply separate listed companies.
MULTI_SECTOR_MAP = {
    "RELIANCE.NS": ("DIVERSIFIED", "OIL_GAS", "RETAIL", "TELECOM"),
}

def get_sector_map():
    """Return the primary business-group mapping."""
    return SECTOR_MAP


def _normalize_symbol(symbol):
    if not isinstance(symbol, str):
        return None
    symbol = symbol.strip().upper()
    if not symbol:
        return None
    return symbol if symbol.endswith(".NS") else symbol + ".NS"


# Broad pair-discovery groups. These intentionally combine related smaller
# business buckets so every group has at least six mapped stocks. This is a
# scanner grouping rule, NOT the official NSE four-level company classification.
MIN_STOCKS_PER_PAIR_SECTOR = 6

PAIR_SECTOR_BY_BUSINESS_GROUP = {
    "FINANCIAL_SERVICES": "FINANCIAL_SERVICES",
    "BANKS": "FINANCIAL_SERVICES",
    "EXCHANGES_DEPOSITORY": "FINANCIAL_SERVICES",

    "AUTO_OEM": "AUTOMOBILES",
    "AUTO_COMPONENTS": "AUTOMOBILES",

    "PHARMA_BIOTECH": "HEALTHCARE",
    "HEALTHCARE_SERVICES": "HEALTHCARE",

    "IT_SOFTWARE": "TECHNOLOGY_TELECOM",
    "INTERNET_DIGITAL": "TECHNOLOGY_TELECOM",
    "TELECOM": "TECHNOLOGY_TELECOM",

    "METALS_MINING": "MATERIALS",
    "CHEMICALS": "MATERIALS",
    "CEMENT": "MATERIALS",
    "BUILDING_MATERIALS": "MATERIALS",

    "POWER_UTILITIES": "ENERGY_UTILITIES",
    "OIL_GAS": "ENERGY_UTILITIES",

    "INDUSTRIAL_EQUIPMENT": "INDUSTRIALS_INFRASTRUCTURE",
    "ELECTRICAL_EQUIPMENT": "INDUSTRIALS_INFRASTRUCTURE",
    "DEFENCE": "INDUSTRIALS_INFRASTRUCTURE",
    "INFRASTRUCTURE": "INDUSTRIALS_INFRASTRUCTURE",

    "FMCG": "CONSUMER",
    "CONSUMER_DURABLES": "CONSUMER",
    "RETAIL": "CONSUMER",
    "CONSUMER_HOSPITALITY": "CONSUMER",

    "REALTY": "REAL_ASSETS_SERVICES",
    "TRANSPORT_LOGISTICS": "REAL_ASSETS_SERVICES",
}

# Companies whose broad/diversified business mix needs explicit pair-screening
# memberships rather than being forced into a small DIVERSIFIED bucket.
PAIR_SECTOR_OVERRIDES = {
    "ADANIENT.NS": ("INDUSTRIALS_INFRASTRUCTURE",),
    "GRASIM.NS": ("MATERIALS",),
}

def get_sectors(symbol):
    """Return broad pair-discovery group(s); unknown/unclassified stocks return ()."""
    key = _normalize_symbol(symbol)
    if key is None:
        return ()

    override = PAIR_SECTOR_OVERRIDES.get(key)
    if override:
        return tuple(override)

    source_groups = MULTI_SECTOR_MAP.get(key)
    if not source_groups:
        primary = SECTOR_MAP.get(key)
        source_groups = (primary,) if primary else ()

    result = []
    for source_group in source_groups:
        pair_group = PAIR_SECTOR_BY_BUSINESS_GROUP.get(source_group)
        if pair_group and pair_group not in result:
            result.append(pair_group)
    return tuple(result)


def get_sector(symbol):
    """Return the first broad pair-discovery group for backward compatibility."""
    groups = get_sectors(symbol)
    return groups[0] if groups else "UNKNOWN"


def get_pair_sector_counts():
    """Return counts of unique mapped stocks in each broad pair-discovery group."""
    counts = {}
    for symbol in SECTOR_MAP:
        for group in get_sectors(symbol):
            counts[group] = counts.get(group, 0) + 1
    return counts


def validate_pair_sector_minimum():
    """Raise if any configured pair-discovery group has fewer than six stocks."""
    counts = get_pair_sector_counts()
    below_minimum = {
        group: count for group, count in counts.items()
        if count < MIN_STOCKS_PER_PAIR_SECTOR
    }
    if below_minimum:
        raise ValueError(
            f"Pair sectors below minimum of {MIN_STOCKS_PER_PAIR_SECTOR}: "
            f"{below_minimum}"
        )
    return counts


# Utility for summary
if __name__ == "__main__":
    sector_map = get_sector_map()
    sectors = {}
    for stock, sector in sector_map.items():
        sectors[sector] = sectors.get(sector, 0) + 1
    
    print(f"Total stocks mapped: {len(sector_map)}")
    print("Broad Pair-Sector Distribution (minimum 6):")
    for sector, count in sorted(get_pair_sector_counts().items(), key=lambda x: x[1], reverse=True):
        print(f"  {sector}: {count} stocks")
    validate_pair_sector_minimum()
