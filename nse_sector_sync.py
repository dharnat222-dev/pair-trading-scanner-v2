"""
Dynamic NSE industry lookup for F&O symbols.

Uses NSE-published index constituent CSVs that expose Symbol and Industry.
This is a best-effort enrichment source, not a complete F&O classification feed.
Unknown industries stay unmapped; scanner's correlation-only discovery remains available.
"""
from __future__ import annotations

import csv
import io
import re
import time
from typing import Dict, Iterable, Optional

import requests

NSE_INDUSTRY_SOURCES = (
    "https://nsearchives.nseindia.com/content/indices/ind_niftytotalmarket_list.csv",
    "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
    "https://nsearchives.nseindia.com/content/indices/ind_niftymicrocap250_list.csv",
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "text/csv,text/plain,*/*",
    "Referer": "https://www.nseindia.com/",
}

# Conservative keyword routing from NSE's published Industry field to the
# scanner's broad pair-discovery buckets. Unrecognized labels are NOT guessed.
INDUSTRY_RULES = (
    ("FINANCIAL_SERVICES", ("bank", "finance", "financial", "insurance", "asset management", "capital market", "stock exchange", "depository", "housing finance", "investment")),
    ("AUTOMOBILES", ("automobile", "auto components", "auto ancillary", "two wheelers", "passenger cars", "commercial vehicles", "tyres")),
    ("HEALTHCARE", ("pharma", "pharmaceutical", "healthcare", "hospital", "diagnostic", "biotechnology", "life sciences")),
    ("TECHNOLOGY_TELECOM", ("software", "it services", "information technology", "telecom", "internet", "e-commerce", "digital")),
    ("MATERIALS", ("metals", "mining", "steel", "aluminium", "copper", "cement", "chemicals", "fertilizer", "construction materials", "paper")),
    ("ENERGY_UTILITIES", ("power", "electricity", "oil", "gas", "energy", "utilities", "renewable")),
    ("INDUSTRIALS_INFRASTRUCTURE", ("industrial products", "industrial manufacturing", "capital goods", "engineering", "defence", "infrastructure", "construction", "electrical equipment", "aerospace", "shipbuilding")),
    ("CONSUMER", ("fmcg", "consumer durables", "retail", "food products", "beverages", "textiles", "apparel", "hotels", "restaurants", "consumer services")),
    ("REAL_ASSETS_SERVICES", ("realty", "real estate", "logistics", "transport", "airline", "ports", "shipping", "railways")),
)


def _normalize(value: object) -> str:
    return str(value or "").strip().upper()


def industry_to_pair_sector(industry: object) -> Optional[str]:
    label = re.sub(r"[^a-z0-9 ]+", " ", str(industry or "").lower())
    label = " ".join(label.split())
    if not label:
        return None
    for sector, keywords in INDUSTRY_RULES:
        if any(keyword in label for keyword in keywords):
            return sector
    return None


def _read_nse_csv(content: bytes) -> Iterable[dict]:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return ()
    columns = {str(name).strip().lower(): name for name in reader.fieldnames}
    symbol_col = columns.get("symbol")
    industry_col = columns.get("industry")
    if not symbol_col or not industry_col:
        return ()
    # Normalize header names so BOM/whitespace differences do not drop rows.
    return [
        {
            "symbol": row.get(symbol_col, ""),
            "industry": row.get(industry_col, ""),
        }
        for row in reader
    ]


def fetch_nse_dynamic_sector_map(timeout: int = 15, retries: int = 1) -> Dict[str, str]:
    """Fetch NSE industry labels and return only confidently mapped symbols."""
    session = requests.Session()
    session.headers.update(HEADERS)
    discovered: Dict[str, str] = {}
    successful_sources = 0

    for url in NSE_INDUSTRY_SOURCES:
        for attempt in range(max(1, retries + 1)):
            try:
                response = session.get(url, timeout=timeout)
                response.raise_for_status()
                rows = list(_read_nse_csv(response.content))
                if not rows:
                    raise ValueError("CSV missing Symbol/Industry columns")
                successful_sources += 1
                for row in rows:
                    symbol = _normalize(row.get("symbol"))
                    industry = row.get("industry", "")
                    if not symbol or symbol in {"NAN", "SYMBOL"}:
                        continue
                    sector = industry_to_pair_sector(industry)
                    if sector and symbol not in discovered:
                        discovered[symbol] = sector
                break
            except Exception:
                if attempt + 1 >= max(1, retries + 1):
                    continue
                time.sleep(1)

    if successful_sources == 0:
        raise RuntimeError("All NSE industry CSV sources failed or had an unexpected schema")
    return discovered
