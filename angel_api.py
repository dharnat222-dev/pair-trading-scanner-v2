"""
Professional Angel One API V20
JWT Authentication + Historical Data
"""

import os
import json
import time
import pyotp
import requests
import pandas as pd
from datetime import datetime, timedelta
from SmartApi import SmartConnect


class AngelAPI:

    def __init__(self):
        print("🔧 [angel_api] Initializing...")

        self.api_key = os.getenv("ANGEL_API_KEY")
        self.client_id = os.getenv("ANGEL_CLIENT_ID")
        self.password = os.getenv("ANGEL_PASSWORD")
        self.totp_secret = os.getenv("ANGEL_TOTP_SECRET")

        self.smart = SmartConnect(api_key=self.api_key)

        self.jwt_token = None
        self.refresh_token = None
        self.feed_token = None
        self.token_map = {}

        self.login()

    def login(self):
        totp = pyotp.TOTP(self.totp_secret).now()
        print(f"🔑 TOTP: {totp}")

        data = self.smart.generateSession(
            self.client_id,
            self.password,
            totp
        )

        if not data["status"]:
            raise Exception(f"Login Failed : {data}")

        self.jwt_token = data["data"]["jwtToken"]
        self.refresh_token = data["data"]["refreshToken"]
        self.feed_token = self.smart.getfeedToken()

        print("✅ Login Successful")
        print(f"🔑 JWT Token: {self.jwt_token[:20]}... (length {len(self.jwt_token)})")
        print(f"🔑 Feed Token: {self.feed_token[:20]}...")

        self.build_token_map()

    def build_token_map(self):
        print("📥 Downloading Angel Scrip Master...")

        url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

        data = requests.get(url, timeout=30).json()

        self.token_map = {}

        for row in data:
            if (
                row.get("exch_seg") == "NSE"
                and row.get("symbol")
            ):
                symbol = row["symbol"].replace("-EQ", "").upper()
                self.token_map[symbol] = str(row["token"])

        print(f"✅ Built token map: {len(self.token_map)} symbols")

    def get_token(self, symbol):
        symbol = symbol.replace(".NS", "").upper()
        return self.token_map.get(symbol)

    def get_headers(self):
        return {
            "Authorization": f"Bearer {self.jwt_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-PrivateKey": self.api_key,
            "X-UserType": "USER",
            "X-SourceID": "WEB"
        }

    def get_historical_data(
        self,
        symbol,
        interval="ONE_DAY",
        days=365
    ):
        token = self.get_token(symbol)

        if not token:
            print(f"⚠️ {symbol}: Token not found")
            return None

        to_date = datetime.now()
        from_date = to_date - timedelta(days=days)

        payload = {
            "exchange": "NSE",
            "symboltoken": token,
            "interval": interval,
            "fromdate": from_date.strftime("%Y-%m-%d 09:15"),
            "todate": to_date.strftime("%Y-%m-%d 15:30")
        }

        url = "https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getCandleData"

        try:
            response = requests.post(
                url,
                headers=self.get_headers(),
                json=payload,
                timeout=30
            )

            if response.status_code != 200:
                print(f"❌ {symbol}: HTTP {response.status_code}")
                return None

            result = response.json()

            if not result.get("status"):
                print(f"❌ {symbol}: {result.get('message')}")
                return None

            candles = result.get("data")

            if not candles:
                print(f"⚠️ {symbol}: Empty data")
                return None

            df = pd.DataFrame(
                candles,
                columns=[
                    "datetime",
                    "open",
                    "high",
                    "low",
                    "close",
                    "volume"
                ]
            )

            df["datetime"] = pd.to_datetime(df["datetime"])

            for col in [
                "open",
                "high",
                "low",
                "close",
                "volume"
            ]:
                df[col] = pd.to_numeric(df[col])

            df.set_index("datetime", inplace=True)

            print(f"✅ {symbol}: {len(df)} candles")

            return df

        except Exception as e:
            print(f"❌ {symbol}: {e}")
            return None

    def logout(self):
        try:
            self.smart.logout()
            print("✅ Logged out")
        except:
            pass


if __name__ == "__main__":
    api = AngelAPI()
    df = api.get_historical_data("RELIANCE")
    if df is not None:
        print(df.tail())
    else:
        print("❌ No data received")