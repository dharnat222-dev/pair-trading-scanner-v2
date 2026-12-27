#!/usr/bin/env python3
"""Safe one-contract OpenChart availability probe; never substitutes another expiry."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from openchart import NSEData


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="ABB")
    parser.add_argument("--expiry", default="2024-10-31")
    parser.add_argument("--start", default="2024-10-01")
    parser.add_argument("--end", default="2024-10-31")
    parser.add_argument("--interval", default="5m")
    parser.add_argument("--out", default="openchart_probe")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "provider": "OpenChart / NSE public charting data",
        "symbol": args.symbol.upper(),
        "expiry": args.expiry,
        "interval": args.interval,
        "status": "NOT_TESTED",
        "warning": "No alternate contract or expiry will be substituted.",
    }

    nse = NSEData()
    print(f"Searching NSE FO master for {args.symbol.upper()} ...")
    matches = nse.search(args.symbol.upper(), "FO")
    if matches is None or matches.empty:
        report.update(status="NO_FO_SEARCH_RESULTS",
                      detail="OpenChart FO search returned no contracts.")
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2

    matches.to_csv(out / "fo_search_results.csv", index=False)
    print(matches.to_string(index=False))
    expiry_date = datetime.strptime(args.expiry, "%Y-%m-%d")
    # Only accept a contract whose returned description explicitly identifies
    # the requested expiry date. Never take the first/nearest contract.
    date_tokens = {
        expiry_date.strftime("%d %b %Y").upper(),
        expiry_date.strftime("%d %b %y").upper(),
        expiry_date.strftime("%d-%b-%Y").upper(),
    }
    selected = None
    for _, row in matches.iterrows():
        desc = str(row.get("description", "")).upper()
        symbol = str(row.get("symbol", "")).upper()
        if any(token in desc for token in date_tokens):
            selected = row
            break

    if selected is None:
        report.update(
            status="EXPIRED_CONTRACT_NOT_FOUND_IN_MASTER",
            detail=("The FO master returned contracts, but none explicitly matched "
                    "the requested expiry. Historical candles were NOT requested, "
                    "to prevent accidentally downloading a different contract."),
            candidates=matches.head(30).to_dict(orient="records"),
        )
        (out / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(json.dumps(report, indent=2, default=str))
        return 3

    contract_symbol = str(selected["symbol"])
    report["contract_symbol"] = contract_symbol
    print(f"Exact expiry match: {contract_symbol}")
    data = nse.historical(
        contract_symbol, "FO",
        datetime.strptime(args.start, "%Y-%m-%d"),
        datetime.strptime(args.end, "%Y-%m-%d"),
        args.interval,
    )
    if data is None or data.empty:
        report.update(status="CONTRACT_FOUND_BUT_NO_CANDLES",
                      detail="Exact contract was found, but NSE returned no candles.")
        (out / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(json.dumps(report, indent=2, default=str))
        return 4

    data.to_csv(out / "candles.csv")
    report.update(
        status="SUCCESS",
        rows=int(len(data)),
        first_timestamp=str(data.index.min()),
        last_timestamp=str(data.index.max()),
        columns=list(data.columns),
        candle_file="candles.csv",
    )
    (out / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
