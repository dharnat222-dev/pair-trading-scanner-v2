"""
Sector Mapping for NSE F&O Stocks - Professional Pair Trading Scanner V6

Original sector assignments are preserved.
Adds safe symbol normalization, validation, and diagnostics.
Unknown symbols remain UNKNOWN and must not be paired with mapped sectors.
"""

from types import MappingProxyType

# Original sector assignments preserved exactly as supplied.
_SECTOR_MAP = {
    "360ONE.NS": "FINANCE", "ABB.NS": "INFRA", "APLAPOLLO.NS": "POWER",
    "AUBANK.NS": "BANK", "ADANIENSOL.NS": "POWER", "ADANIENT.NS": "INFRA",
    "ADANIGREEN.NS": "POWER", "ADANIPORTS.NS": "INFRA", "ADANIPOWER.NS": "POWER",
    "ABCAPITAL.NS": "FINANCE", "ALKEM.NS": "PHARMA", "AMBER.NS": "CONSUMER",
    "AMBUJACEM.NS": "CEMENT", "ANGELONE.NS": "FINANCE", "APOLLOHOSP.NS": "HEALTHCARE",
    "ASHOKLEY.NS": "AUTO", "ASIANPAINT.NS": "CHEMICALS", "ASTRAL.NS": "CHEMICALS",
    "AUROPHARMA.NS": "PHARMA", "DMART.NS": "RETAIL", "AXISBANK.NS": "BANK",
    "BSE.NS": "EXCHANGE", "BAJAJ-AUTO.NS": "AUTO", "BAJFINANCE.NS": "FINANCE",
    "BAJAJFINSV.NS": "FINANCE", "BAJAJHLDNG.NS": "FINANCE", "BANDHANBNK.NS": "BANK",
    "BANKBARODA.NS": "BANK", "BANKINDIA.NS": "BANK", "BDL.NS": "DEFENCE",
    "BEL.NS": "DEFENCE", "BHARATFORG.NS": "AUTO", "BHEL.NS": "INFRA",
    "BPCL.NS": "OIL_GAS", "BHARTIARTL.NS": "TELECOM", "BIOCON.NS": "PHARMA",
    "BLUESTARCO.NS": "CONSUMER", "BOSCHLTD.NS": "CONSUMER", "BRITANNIA.NS": "FMCG",
    "CGPOWER.NS": "POWER", "CANBK.NS": "BANK", "CDSL.NS": "EXCHANGE",

    "CHOLAFIN.NS": "FINANCE", "CIPLA.NS": "PHARMA", "COALINDIA.NS": "MINING",
    "COCHINSHIP.NS": "DEFENCE", "COFORGE.NS": "IT", "COLPAL.NS": "FMCG",
    "CAMS.NS": "EXCHANGE", "CONCOR.NS": "LOGISTICS", "CROMPTON.NS": "CONSUMER",
    "CUMMINSIND.NS": "INFRA", "DLF.NS": "REALTY", "DABUR.NS": "FMCG",
    "DALBHARAT.NS": "CEMENT", "DELHIVERY.NS": "LOGISTICS", "DIVISLAB.NS": "PHARMA",
    "DIXON.NS": "CONSUMER", "DRREDDY.NS": "PHARMA", "ETERNAL.NS": "INTERNET",
    "EICHERMOT.NS": "AUTO", "FORCEMOT.NS": "AUTO", "NYKAA.NS": "CONSUMER",
    "FORTIS.NS": "HEALTHCARE", "GAIL.NS": "OIL_GAS", "GVT&D.NS": "INFRA",
    "GMRAIRPORT.NS": "INFRA", "GLENMARK.NS": "PHARMA", "GODFRYPHLP.NS": "FMCG",
    "GODREJCP.NS": "FMCG", "GODREJPROP.NS": "REALTY", "GRASIM.NS": "CEMENT",
    "HCLTECH.NS": "IT", "HDFCAMC.NS": "FINANCE", "HDFCBANK.NS": "BANK",
    "HDFCLIFE.NS": "FINANCE", "HAVELLS.NS": "CONSUMER", "HEROMOTOCO.NS": "AUTO",
    "HINDALCO.NS": "METALS", "HAL.NS": "DEFENCE", "HINDPETRO.NS": "OIL_GAS",
    "HINDUNILVR.NS": "FMCG", "HINDZINC.NS": "METALS", "POWERINDIA.NS": "POWER",

    "HYUNDAI.NS": "AUTO", "ICICIBANK.NS": "BANK", "ICICIGI.NS": "FINANCE",
    "ICICIPRULI.NS": "FINANCE", "IDFCFIRSTB.NS": "BANK", "ITC.NS": "FMCG",
    "INDIANB.NS": "BANK", "IEX.NS": "POWER", "IOC.NS": "OIL_GAS",
    "IRFC.NS": "FINANCE", "IREDA.NS": "FINANCE", "INDUSTOWER.NS": "TELECOM",
    "INDUSINDBK.NS": "BANK", "NAUKRI.NS": "INTERNET", "INFY.NS": "IT",
    "INOXWIND.NS": "POWER", "INDIGO.NS": "AVIATION", "JINDALSTEL.NS": "METALS",
    "JSWENERGY.NS": "POWER", "JSWSTEEL.NS": "METALS", "JIOFIN.NS": "FINANCE",
    "JUBLFOOD.NS": "CONSUMER", "KEI.NS": "POWER", "KPITTECH.NS": "IT",
    "KALYANKJIL.NS": "CONSUMER", "KAYNES.NS": "IT", "KFINTECH.NS": "FINANCE",
    "KOTAKBANK.NS": "BANK", "LTF.NS": "FINANCE", "LICHSGFIN.NS": "FINANCE",
    "LTM.NS": "IT", "LT.NS": "INFRA", "LAURUSLABS.NS": "PHARMA",
    "LICI.NS": "FINANCE", "LODHA.NS": "REALTY", "LUPIN.NS": "PHARMA",
    "M&M.NS": "AUTO", "MANAPPURAM.NS": "FINANCE", "MANKIND.NS": "PHARMA",
    "MARICO.NS": "FMCG", "MARUTI.NS": "AUTO", "MFSL.NS": "FINANCE",

    "MAXHEALTH.NS": "HEALTHCARE", "MAZDOCK.NS": "DEFENCE",
    "MOTILALOFS.NS": "FINANCE", "MPHASIS.NS": "IT", "MCX.NS": "EXCHANGE",
    "MUTHOOTFIN.NS": "FINANCE", "NBCC.NS": "INFRA", "NHPC.NS": "POWER",
    "NMDC.NS": "METALS", "NTPC.NS": "POWER", "NATIONALUM.NS": "METALS",
    "NESTLEIND.NS": "FMCG", "NAM-INDIA.NS": "FINANCE", "OBEROIRLTY.NS": "REALTY",
    "ONGC.NS": "OIL_GAS", "OIL.NS": "OIL_GAS", "PAYTM.NS": "FINANCE",
    "OFSS.NS": "IT", "POLICYBZR.NS": "INTERNET", "PGEL.NS": "POWER",
    "PIIND.NS": "CHEMICALS", "PNBHOUSING.NS": "FINANCE", "PAGEIND.NS": "CONSUMER",
    "PATANJALI.NS": "FMCG", "PERSISTENT.NS": "IT", "PETRONET.NS": "OIL_GAS",
    "PIDILITIND.NS": "CHEMICALS", "POLYCAB.NS": "POWER", "PFC.NS": "FINANCE",
    "POWERGRID.NS": "POWER", "PREMIERENE.NS": "POWER", "PRESTIGE.NS": "REALTY",
    "PNB.NS": "BANK", "RBLBANK.NS": "BANK", "RECLTD.NS": "FINANCE",
    "RADICO.NS": "FMCG", "RVNL.NS": "INFRA", "RELIANCE.NS": "OIL_GAS",
    "SBICARD.NS": "FINANCE", "SBILIFE.NS": "FINANCE", "SHREECEM.NS": "CEMENT",
    "SRF.NS": "CHEMICALS",

    "MOTHERSON.NS": "AUTO", "SHRIRAMFIN.NS": "FINANCE", "SIEMENS.NS": "INFRA",
    "SOLARINDS.NS": "CHEMICALS", "SONACOMS.NS": "AUTO", "SBIN.NS": "BANK",
    "SAIL.NS": "METALS", "SUNPHARMA.NS": "PHARMA", "SUPREMEIND.NS": "PLASTIC",
    "SUZLON.NS": "POWER", "SWIGGY.NS": "INTERNET", "TATACONSUM.NS": "FMCG",
    "TVSMOTOR.NS": "AUTO", "TCS.NS": "IT", "TATAELXSI.NS": "IT",
    "TMPV.NS": "AUTO", "TATAPOWER.NS": "POWER", "TATASTEEL.NS": "METALS",
    "TECHM.NS": "IT", "FEDERALBNK.NS": "BANK", "INDHOTEL.NS": "HOSPITALITY",
    "PHOENIXLTD.NS": "REALTY", "TITAN.NS": "CONSUMER", "TORNTPHARM.NS": "PHARMA",
    "TRENT.NS": "RETAIL", "TIINDIA.NS": "AUTO", "UNOMINDA.NS": "AUTO",
    "UPL.NS": "CHEMICALS", "ULTRACEMCO.NS": "CEMENT", "UNIONBANK.NS": "BANK",
    "UNITDSPR.NS": "FMCG", "VBL.NS": "FMCG", "VEDL.NS": "METALS",
    "VMM.NS": "RETAIL", "IDEA.NS": "TELECOM", "VOLTAS.NS": "CONSUMER",
    "WAAREEENER.NS": "POWER", "WIPRO.NS": "IT", "YESBANK.NS": "BANK",
    "ZYDUSLIFE.NS": "PHARMA",
}

# Public mapping is read-only to prevent accidental changes during scanning.
SECTOR_MAP = MappingProxyType(_SECTOR_MAP)

VALID_SECTORS = frozenset(_SECTOR_MAP.values())


def normalize_symbol(symbol):
    """
    Normalize symbols such as ' sbin ', 'SBIN.NS', and 'sbin.ns'.
    Returns an empty string for invalid/empty input.
    """
    if symbol is None:
        return ""
    value = str(symbol).strip().upper()
    if not value:
        return ""
    if not value.endswith(".NS"):
        value += ".NS"
    return value


def get_sector_map():
    """Return the read-only sector mapping."""
    return SECTOR_MAP


def get_sector(symbol):
    """Return mapped sector, or 'UNKNOWN' for an unmapped/invalid symbol."""
    normalized = normalize_symbol(symbol)
    if not normalized:
        return "UNKNOWN"
    return SECTOR_MAP.get(normalized, "UNKNOWN")


def is_same_sector(symbol1, symbol2):
    """
    True only when both symbols have known and identical sectors.
    UNKNOWN symbols are never considered a valid same-sector pair.
    """
    sector1 = get_sector(symbol1)
    sector2 = get_sector(symbol2)
    return sector1 != "UNKNOWN" and sector1 == sector2


def validate_sector_map():
    """
    Return a list of validation problems.
    Empty list means the mapping passed structural validation.
    """
    problems = []
    seen = set()

    for raw_symbol, sector in _SECTOR_MAP.items():
        normalized = normalize_symbol(raw_symbol)

        if not normalized:
            problems.append(f"Empty/invalid symbol: {raw_symbol!r}")
            continue

        if normalized in seen:
            problems.append(f"Duplicate normalized symbol: {normalized}")
        seen.add(normalized)

        if not isinstance(sector, str) or not sector.strip():
            problems.append(f"Invalid sector for {normalized}: {sector!r}")

    return problems


def get_sector_distribution():
    """Return sector counts as a new dictionary, sorted by count descending."""
    distribution = {}
    for sector in SECTOR_MAP.values():
        distribution[sector] = distribution.get(sector, 0) + 1
    return dict(sorted(distribution.items(), key=lambda item: (-item[1], item[0])))


if __name__ == "__main__":
    problems = validate_sector_map()
    print(f"Total stocks mapped: {len(SECTOR_MAP)}")

    if problems:
        print("\nVALIDATION ERRORS:")
        for problem in problems:
            print(f"  - {problem}")
    else:
        print("Validation: PASSED")

    print("\nSector Distribution:")
    for sector, count in get_sector_distribution().items():
        print(f"  {sector}: {count} stocks")

    print("\nQuick checks:")
    for test_symbol in ("sbin", "SBIN.NS", "M&M", "GVT&D", "UNKNOWNSTOCK"):
        print(f"  {test_symbol!r} -> {get_sector(test_symbol)}")
