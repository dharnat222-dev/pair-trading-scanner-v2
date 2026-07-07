from login import login
from Fo_stocks import FO_STOCKS

import yfinance as yf
import pandas as pd

print("================================")
print("PAIR TRADING SCANNER V3")
print("================================")

obj, jwt_token, refresh_token, feed_token = login()

print("Login Successful")
print("Downloading 1 Year Data...")

data = yf.download(
    FO_STOCKS,
    period="1y",
    interval="1d",
    auto_adjust=True,
    progress=False,
    group_by="ticker"
)

close = pd.DataFrame()

for stock in FO_STOCKS:
    try:
        close[stock] = data[stock]["Close"]
    except:
        pass

print("================================")
print("TOTAL STOCKS :", len(close.columns))
print("================================")

corr = close.corr()

pairs = []

for i in range(len(corr.columns)):
    for j in range(i + 1, len(corr.columns)):

        c = corr.iloc[i, j]

        if c >= 0.70:
            pairs.append([
                corr.columns[i],
                corr.columns[j],
                round(c, 4)
            ])

pairs = sorted(pairs, key=lambda x: x[2], reverse=True)

print("================================")
print("HIGH CORRELATION PAIRS")
print("================================")

for p in pairs[:50]:
    print(p)

print("================================")
print("TOTAL PAIRS :", len(pairs))
print("================================")
