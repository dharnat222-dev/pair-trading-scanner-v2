import requests
import pandas as pd

MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"


def load_instruments():
    print("Downloading Instrument Master...")

    data = requests.get(MASTER_URL, timeout=30).json()

    df = pd.DataFrame(data)

    print(f"Total Instruments : {len(df)}")

    return df


def get_current_month_futures(df, symbol):

    fut = df[
        (df["name"] == symbol.replace(".NS", "")) &
        (df["instrumenttype"] == "FUTSTK")
    ].copy()

    if fut.empty:
        return None

    fut["expiry"] = pd.to_datetime(fut["expiry"])

    fut = fut.sort_values("expiry")

    return fut.iloc[0]
