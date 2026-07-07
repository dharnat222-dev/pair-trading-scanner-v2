from login import login
from Fo_stocks import FO_STOCKS

import yfinance as yf
import pandas as pd

print("================================")
print("PAIR TRADING SCANNER V2")
print("================================")

obj, jwt_token, refresh_token, feed_token = login()

print("================================")
print("SCANNER STARTED")
print("================================")

print("JWT Token :", jwt_token)
print("Feed Token :", feed_token)

profile = obj.getProfile(refresh_token)

print("================================")
print("PROFILE")
print(profile)
print("================================")

print("Downloading 1 Year Data...")
print("================================")

data = yf.download(
    FO_STOCKS,
    period="1y",
    interval="1d",
    auto_adjust=True,
    progress=False,
    group_by="ticker"
)

print("================================")
print("TOTAL STOCKS :", len(FO_STOCKS))
print("================================")

print(data.tail())

print("================================")
print("DOWNLOAD COMPLETED")
print("================================")
