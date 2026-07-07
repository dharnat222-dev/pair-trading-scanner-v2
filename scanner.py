from login import login
from Fo_stocks import Fo_STOCKS
import yfinance as yf
import pandas as pd
import numpy as np
from statsmodels.tsa.stattools import coint
from itertools import combinations

print("="*50)
print("🤖 PAIR TRADING SCANNER V3 (Cointegration + Z-Score)")
print("="*50)

# ============================
# 1. ANGEL ONE LOGIN
# ============================
obj, jwt_token, refresh_token, feed_token = login()
print("✅ Login Successful")

# ============================
# 2. DOWNLOAD DATA
# ============================
print("📥 Downloading 1 Year Data...")
data = yf.download(
    Fo_STOCKS,
    period="1y",
    interval="1d",
    auto_adjust=True,
    progress=False,
    group_by="ticker"
)

# Close Price DataFrame
close = pd.DataFrame()
for stock in Fo_STOCKS:
    try:
        close[stock] = data[stock]["Close"]
    except:
        pass

print(f"📊 Total Stocks: {len(close.columns)}")

# ============================
# 3. PAIR SCANNER
# ============================
print("🔍 Scanning pairs...")
results = []
total_pairs = 0

for s1, s2 in combinations(close.columns, 2):
    total_pairs += 1
    
    # 3.1 Correlation
    corr = close[s1].corr(close[s2])
    if corr < 0.70:
        continue
    
    # 3.2 Cointegration (p-value < 0.05)
    try:
        _, p_value, _ = coint(close[s1].dropna(), close[s2].dropna())
        if p_value > 0.05:
            continue
    except:
        continue
    
    # 3.3 Spread & Z-Score
    spread = close[s1] / close[s2]
    z_score = (spread.iloc[-1] - spread.mean()) / spread.std()
    
    # 3.4 Volatility (Annualized)
    volatility = spread.pct_change().std() * np.sqrt(252)
    if volatility > 0.50:
        continue
    
    # 3.5 Signal
    if z_score > 2:
        signal = f"SELL {s1} | BUY {s2}"
    elif z_score < -2:
        signal = f"BUY {s1} | SELL {s2}"
    else:
        signal = "NO TRADE"
    
    results.append([
        s1, s2,
        round(corr, 4),
        round(p_value, 4),
        round(z_score, 2),
        round(volatility, 2),
        signal
    ])

# ============================
# 4. RESULTS
# ============================
df = pd.DataFrame(results, columns=[
    "Stock1", "Stock2", "Correlation", "P-Value", "Z-Score", "Volatility", "Signal"
])

# Sort by absolute Z-Score
df = df.sort_values(by="Z-Score", key=lambda x: abs(x), ascending=False)

print("="*50)
print("🏆 TOP 20 PAIRS (by Z-Score):")
print("="*50)
print(df.head(20))

print("="*50)
print(f"📊 TOTAL PAIRS SCANNED : {total_pairs}")
print(f"✅ QUALIFIED PAIRS      : {len(df)}")
print("="*50)

# ============================
# 5. SAVE EXCEL
# ============================
df.to_excel("pair_signals.xlsx", index=False)
print("✅ Excel saved: pair_signals.xlsx")
print("=" * 50)
print("📊 SECTOR SUMMARY")
print("=" * 50)

from sector_map import SECTOR_MAP

sector_count = {}

for _, row in df.iterrows():

    s1 = row["Stock1"]
    s2 = row["Stock2"]

    sec = SECTOR_MAP.get(s1, "UNKNOWN")

    sector_count[sec] = sector_count.get(sec, 0) + 1

print(pd.DataFrame(
    sector_count.items(),
    columns=["Sector", "Pairs"]
).sort_values("Pairs", ascending=False))
print("=" * 50)
print("✅ SAME SECTOR PAIRS")
print("=" * 50)

from sector_map import SECTOR_MAP

same_sector = df[
    df.apply(
        lambda x: SECTOR_MAP.get(x["Stock1"]) == SECTOR_MAP.get(x["Stock2"]),
        axis=1
    )
].copy()

print(f"Before Filter : {len(df)}")
print(f"After Filter  : {len(same_sector)}")

print("=" * 50)
print("TOP 20 SAME SECTOR PAIRS")
print("=" * 50)

print(same_sector.head(20))

same_sector.to_excel(
    "pair_signals_same_sector.xlsx",
    index=False
)

print("✅ Excel Saved : pair_signals_same_sector.xlsx")
print("=" * 50)
print("📈 BETA (HEDGE RATIO)")
print("=" * 50)

beta_list = []

for _, row in same_sector.iterrows():

    s1 = row["Stock1"]
    s2 = row["Stock2"]

    try:
        x = close[s2].dropna()
        y = close[s1].dropna()

        common = pd.concat([x, y], axis=1).dropna()

        x = common.iloc[:, 0]
        y = common.iloc[:, 1]

        beta = np.polyfit(x, y, 1)[0]

    except:
        beta = np.nan

    beta_list.append(beta)

same_sector["Beta"] = beta_list

print(
    same_sector[
        [
            "Stock1",
            "Stock2",
            "Correlation",
            "P-Value",
            "Z-Score",
            "Beta",
            "Signal"
        ]
    ].head(20)
)

same_sector.to_excel(
    "pair_signals_beta.xlsx",
    index=False
)

print("=" * 50)
print("✅ Beta Excel Saved : pair_signals_beta.xlsx")
print("=" * 50)
print("=" * 50)
print("💰 LIQUIDITY FILTER")
print("=" * 50)

volume_list = []

for _, row in same_sector.iterrows():

    s1 = row["Stock1"]
    s2 = row["Stock2"]

    try:
        v1 = data[s1]["Volume"].tail(20).mean()
    except:
        v1 = 0

    try:
        v2 = data[s2]["Volume"].tail(20).mean()
    except:
        v2 = 0

    volume_list.append(min(v1, v2))

same_sector["AvgVolume"] = volume_list

liquid_pairs = same_sector[
    same_sector["AvgVolume"] > 100000
].copy()

print(f"Pairs Before Liquidity Filter : {len(same_sector)}")
print(f"Pairs After Liquidity Filter  : {len(liquid_pairs)}")

print("=" * 50)
print("TOP 20 LIQUID PAIRS")
print("=" * 50)

print(
    liquid_pairs[
        [
            "Stock1",
            "Stock2",
            "Correlation",
            "P-Value",
            "Z-Score",
            "Beta",
            "AvgVolume",
            "Signal"
        ]
    ].head(20)
)

liquid_pairs.to_excel(
    "pair_signals_liquid.xlsx",
    index=False
)

print("=" * 50)
print("✅ Liquidity Excel Saved : pair_signals_liquid.xlsx")
print("=" * 50)
print("=" * 50)
print("🏆 FINAL SCORE RANKING")
print("=" * 50)

score_df = liquid_pairs.copy()

# Correlation Score
score_df["CorrScore"] = score_df["Correlation"] * 40

# Cointegration Score
score_df["CoinScore"] = (1 - score_df["P-Value"]) * 20

# Z-Score (2 ની નજીક હોય તો વધારે score)
score_df["ZScoreScore"] = (4 - abs(score_df["Z-Score"])) * 10
score_df["ZScoreScore"] = score_df["ZScoreScore"].clip(lower=0)

# Beta (1 ની નજીક હોય તો વધારે score)
score_df["BetaScore"] = (2 - abs(score_df["Beta"] - 1)) * 10
score_df["BetaScore"] = score_df["BetaScore"].clip(lower=0)

# Liquidity Score
max_vol = score_df["AvgVolume"].max()
score_df["LiquidityScore"] = (
    score_df["AvgVolume"] / max_vol
) * 20

# Final Score
score_df["FinalScore"] = (
    score_df["CorrScore"] +
    score_df["CoinScore"] +
    score_df["ZScoreScore"] +
    score_df["BetaScore"] +
    score_df["LiquidityScore"]
)

score_df = score_df.sort_values(
    "FinalScore",
    ascending=False
)

print(score_df[
    [
        "Stock1",
        "Stock2",
        "FinalScore",
        "Correlation",
        "P-Value",
        "Z-Score",
        "Beta",
        "AvgVolume",
        "Signal"
    ]
].head(10))

score_df.to_excel(
    "pair_signals_final.xlsx",
    index=False
)

print("=" * 50)
print("🏆 TOP 10 BEST PAIRS READY")
print("✅ Excel Saved : pair_signals_final.xlsx")
print("=" * 50)
