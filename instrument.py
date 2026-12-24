import requests
import pandas as pd

from futures_validation import validate_contract_identity

MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"


def load_instruments():
    print("Downloading Instrument Master...")

    data = requests.get(MASTER_URL, timeout=30).json()

    df = pd.DataFrame(data)

    print(f"Total Instruments : {len(df)}")

    return df


def get_current_month_futures(df, symbol):
    underlying = symbol.replace(".NS", "").replace("-EQ", "").strip().upper()
    required = {"exch_seg", "instrumenttype", "name", "expiry", "symbol", "token"}
    if not required.issubset(df.columns):
        return None
    fut = df[
        (df["exch_seg"].astype(str).str.upper() == "NFO") &
        (df["instrumenttype"].astype(str).str.upper() == "FUTSTK") &
        (df["name"].astype(str).str.upper() == underlying)
    ].copy()

    if fut.empty:
        return None

    fut["expiry"] = pd.to_datetime(fut["expiry"], errors="coerce")
    fut["symbol"] = fut["symbol"].astype(str).str.upper()
    fut["token"] = fut["token"].astype(str)
    fut = fut[fut["expiry"].notna() & fut["token"].ne("")]
    valid_contracts = fut.apply(
        lambda row: validate_contract_identity(
            {
                "symbol": row["symbol"],
                "token": row["token"],
                "underlying": row["name"],
                "expiry": row["expiry"],
                "exchange": row["exch_seg"],
                "instrumenttype": row["instrumenttype"],
            },
            underlying,
            pd.Timestamp.now().date(),
        ),
        axis=1,
    )
    fut = fut[valid_contracts]
    if fut.empty:
        return None

    fut = fut.sort_values("expiry")

    return fut.iloc[0]
