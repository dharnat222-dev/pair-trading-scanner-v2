
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.stattools import coint, adfuller
import statsmodels.api as sm
import warnings

warnings.filterwarnings("ignore")


# ==========================================================
# IMPORT SECTOR MAP
# ==========================================================

try:
    from sector_map import get_sector, get_sectors

except ImportError:

    def get_sector(ticker):
        return "UNKNOWN"

    def get_sectors(ticker):
        return ()


# ==========================================================
# CONFIGURATION - ORIGINAL VALUES PRESERVED
# ==========================================================

MIN_DATA_POINTS = 60

CORRELATION_THRESHOLD = 0.55
COINTEGRATION_THRESHOLD = 0.15

BETA_MIN = 0.5
BETA_MAX = 1.5

ADF_THRESHOLD = 0.10
VOLATILITY_THRESHOLD = 0.08

MIN_NET_SCORE = 3  # Preserve existing behavior; no unvalidated threshold change.

ZSCORE_ENTRY = 2.0
ZSCORE_WINDOW = 30
ROLLING_CORRELATION_WINDOW = 60

HURST_THRESHOLD = 0.45

HALF_LIFE_MIN = 1
HALF_LIFE_MAX = 30

MIN_AVG_DAILY_VOLUME = 500000

# Kept OFF until a historical liquidity audit validates the threshold.
ENABLE_LIQUIDITY_FILTER = False
# Backward-compatible alias; this threshold refers to traded volume, not OI.
MIN_LIQUIDITY = MIN_AVG_DAILY_VOLUME

OI_THRESHOLD = 10000


# ==========================================================
# STATIC F&O STOCKS - ORIGINAL LIST
# ==========================================================

STATIC_FNO_STOCKS = [
    "360ONE","ABB","APLAPOLLO","AUBANK","ADANIENSOL","ADANIENT","ADANIGREEN",
    "ADANIPORTS","ADANIPOWER","ABCAPITAL","ALKEM","AMBER","AMBUJACEM",
    "ANGELONE","APOLLOHOSP","ASHOKLEY","ASIANPAINT","ASTRAL","AUROPHARMA",
    "DMART","AXISBANK","BSE","BAJAJ-AUTO","BAJFINANCE","BAJAJFINSV",
    "BAJAJHLDNG","BANDHANBNK","BANKBARODA","BANKINDIA","BDL","BEL",
    "BHARATFORG","BHEL","BPCL","BHARTIARTL","BIOCON","BLUESTARCO","BOSCHLTD",
    "BRITANNIA","CGPOWER","CANBK","CDSL","CHOLAFIN","CIPLA","COALINDIA",
    "COCHINSHIP","COFORGE","COLPAL","CAMS","CONCOR","CROMPTON","CUMMINSIND",
    "DLF","DABUR","DALBHARAT","DELHIVERY","DIVISLAB","DIXON","DRREDDY",
    "ETERNAL","EICHERMOT","FORCEMOT","NYKAA","FORTIS","GAIL","GVT&D",
    "GMRAIRPORT","GLENMARK","GODFRYPHLP","GODREJCP","GODREJPROP","GRASIM",
    "HCLTECH","HDFCAMC","HDFCBANK","HDFCLIFE","HAVELLS","HEROMOTOCO",
    "HINDALCO","HAL","HINDPETRO","HINDUNILVR","HINDZINC","POWERINDIA",
    "HYUNDAI","ICICIBANK","ICICIGI","ICICIPRULI","IDFCFIRSTB","ITC",
    "INDIANB","IEX","IOC","IRFC","IREDA","INDUSTOWER","INDUSINDBK",
    "NAUKRI","INFY","INOXWIND","INDIGO","JINDALSTEL","JSWENERGY","JSWSTEEL",
    "JIOFIN","JUBLFOOD","KEI","KPITTECH","KALYANKJIL","KAYNES","KFINTECH",
    "KOTAKBANK","LTF","LICHSGFIN","LTM","LT","LAURUSLABS","LICI","LODHA",
    "LUPIN","M&M","MANAPPURAM","MANKIND","MARICO","MARUTI","MFSL","MAXHEALTH",
    "MAZDOCK","MOTILALOFS","MPHASIS","MCX","MUTHOOTFIN","NBCC","NHPC",
    "NMDC","NTPC","NATIONALUM","NESTLEIND","NAM-INDIA","OBEROIRLTY","ONGC",
    "OIL","PAYTM","OFSS","POLICYBZR","PGEL","PIIND","PNBHOUSING","PAGEIND",
    "PATANJALI","PERSISTENT","PETRONET","PIDILITIND","POLYCAB","PFC",
    "POWERGRID","PREMIERENE","PRESTIGE","PNB","RBLBANK","RECLTD","RADICO",
    "RVNL","RELIANCE","SBICARD","SBILIFE","SHREECEM","SRF","MOTHERSON",
    "SHRIRAMFIN","SIEMENS","SOLARINDS","SONACOMS","SBIN","SAIL","SUNPHARMA",
    "SUPREMEIND","SUZLON","SWIGGY","TATACONSUM","TVSMOTOR","TCS","TATAELXSI",
    "TMPV","TATAPOWER","TATASTEEL","TECHM","FEDERALBNK","INDHOTEL",
    "PHOENIXLTD","TITAN","TORNTPHARM","TRENT","TIINDIA","UNOMINDA","UPL",
    "ULTRACEMCO","UNIONBANK","UNITDSPR","VBL","VEDL","VMM","IDEA","VOLTAS",
    "WAAREEENER","WIPRO","YESBANK","ZYDUSLIFE",
]

STATIC_FNO_STOCKS = sorted(set(STATIC_FNO_STOCKS))

BAD_TICKERS = [
    "ADANIGREEN",
    "ADANITRANS"
]


# ==========================================================
# HELPER: HURST EXPONENT
# ==========================================================

def calculate_hurst(spread, max_lag=20):

    spread = np.asarray(spread, dtype=float)

    max_lag = min(
        max_lag,
        len(spread) // 2
    )

    if max_lag < 2:
        return 0.5

    lags = range(2, max_lag)

    tau = [
        np.std(
            np.subtract(
                spread[lag:],
                spread[:-lag]
            )
        )
        for lag in lags
    ]

    tau = [
        t if t > 1e-10 else 1e-10
        for t in tau
    ]

    try:

        poly = np.polyfit(
            np.log(list(lags)),
            np.log(tau),
            1
        )

        hurst = poly[0]

        return max(
            0,
            min(1, hurst)
        )

    except Exception:

        return 0.5


# ==========================================================
# HELPER: HALF-LIFE
# ==========================================================

def calculate_half_life(spread):

    spread = np.asarray(spread, dtype=float)

    spread_lag = spread[:-1]
    spread_diff = np.diff(spread)

    if len(spread_lag) < 5:
        return 999

    spread_lag_const = sm.add_constant(
        spread_lag
    )

    try:

        model = sm.OLS(
            spread_diff,
            spread_lag_const
        ).fit()

        theta = model.params[1]

        if theta >= 0:
            return 999

        half_life = -np.log(2) / theta

        return max(
            1,
            min(999, half_life)
        )

    except Exception:

        return 999


# ==========================================================
# PAIR ANALYZER
# ==========================================================

class PairAnalyzer:

    def __init__(self):

        self.min_data_points = MIN_DATA_POINTS

        self.correlation_threshold = CORRELATION_THRESHOLD
        self.cointegration_threshold = COINTEGRATION_THRESHOLD

        self.beta_min = BETA_MIN
        self.beta_max = BETA_MAX

        self.adf_threshold = ADF_THRESHOLD
        self.volatility_threshold = VOLATILITY_THRESHOLD

        self.min_net_score = MIN_NET_SCORE

        self.zscore_entry = ZSCORE_ENTRY
        self.zscore_window = ZSCORE_WINDOW

        self.oi_threshold = OI_THRESHOLD

        self.hurst_threshold = HURST_THRESHOLD

        self.half_life_min = HALF_LIFE_MIN
        self.half_life_max = HALF_LIFE_MAX

        self.min_liquidity = MIN_LIQUIDITY

        self.enable_liquidity_filter = ENABLE_LIQUIDITY_FILTER

    # ------------------------------------------------------
    # SECTOR
    # ------------------------------------------------------

    def _get_sector(self, ticker):

        try:

            return get_sector(ticker)

        except Exception:

            return "UNKNOWN"

    # ------------------------------------------------------
    # ANALYZE PAIR
    # ------------------------------------------------------

    def analyze_pair(
        self,
        ticker1,
        ticker2,
        close_prices,
        volume_data,
        date_idx=None,
        oi_data=None
    ):

        # Walk-forward mode: never expose future candles to the analysis.
        if date_idx is not None:
            close_prices = close_prices.iloc[:date_idx + 1]
            if volume_data is not None:
                volume_data = volume_data.iloc[:date_idx + 1]
            if oi_data is not None:
                oi_data = oi_data.iloc[:date_idx + 1]

        try:

            # ==============================================
            # 1. DATA CLEANING
            # Sector membership is a discovery feature, not a hard
            # rejection rule. Cross-sector pairs are allowed when their
            # return correlation passes the statistical filters below.
            # ==============================================

            # ==============================================
            # 2. DATA CLEANING
            # ==============================================

            pair_prices = close_prices[[ticker1, ticker2]].apply(
                pd.to_numeric, errors="coerce"
            )
            valid_mask = pair_prices.notna().all(axis=1).to_numpy()
            valid_positions = np.flatnonzero(valid_mask)

            if len(valid_positions) < self.min_data_points:
                return None, "Length"

            # Statistical tests below assume equally spaced daily observations.
            # Use only the latest uninterrupted run on the exchange-session
            # index; never compress missing sessions into adjacent observations.
            breaks = np.where(np.diff(valid_positions) != 1)[0] + 1
            contiguous_runs = np.split(valid_positions, breaks)
            latest_run = contiguous_runs[-1]
            if len(latest_run) < self.min_data_points:
                return None, "Length"

            pair_prices = pair_prices.iloc[latest_run]
            s1_clean = pair_prices[ticker1].to_numpy(dtype=float)
            s2_clean = pair_prices[ticker2].to_numpy(dtype=float)
            length = len(s1_clean)

            rolling_window = min(
                self.zscore_window,
                max(20, length // 2)
            )

            # ==============================================
            # 3. CORRELATION ON DAILY RETURNS
            # Avoid spurious correlation caused by trending price levels.
            # ==============================================

            returns1 = pd.Series(s1_clean, index=pair_prices.index).pct_change(fill_method=None).replace(
                [np.inf, -np.inf], np.nan
            ).dropna()
            returns2 = pd.Series(s2_clean, index=pair_prices.index).pct_change(fill_method=None).replace(
                [np.inf, -np.inf], np.nan
            ).dropna()
            aligned_returns = pd.concat(
                [returns1.rename("r1"), returns2.rename("r2")], axis=1
            ).dropna()

            if len(aligned_returns) < self.min_data_points - 1:
                return None, "Length"

            corr = aligned_returns["r1"].corr(aligned_returns["r2"])

            if not np.isfinite(corr) or corr < self.correlation_threshold:
                return None, "Correlation"

            # ==============================================
            # 4. ROLLING RETURN CORRELATION
            # ==============================================

            return_window = min(ROLLING_CORRELATION_WINDOW, len(aligned_returns))
            last_roll_corr = aligned_returns["r1"].tail(return_window).corr(
                aligned_returns["r2"].tail(return_window)
            )

            if not np.isfinite(last_roll_corr) or last_roll_corr < 0.50:
                return None, "RollCorr"

            rolling_corr = last_roll_corr

            # ==============================================
            # 5. COINTEGRATION
            # ==============================================

            try:

                coint_t, p_value, _ = coint(
                    s2_clean,
                    s1_clean
                )

                if (
                    not np.isfinite(p_value)
                    or p_value > self.cointegration_threshold
                ):

                    return None, "Cointegration"

            except Exception:

                return None, "Cointegration"

            # ==============================================
            # 6. BETA / OLS
            # ==============================================

            try:

                X = sm.add_constant(
                    s1_clean
                )

                model = sm.OLS(
                    s2_clean,
                    X
                ).fit()

                alpha = model.params[0]
                beta = model.params[1]

                spread = model.resid

                if not np.isfinite(beta):

                    return None, "Beta"

            except Exception:

                return None, "Beta"

            if (
                beta < self.beta_min
                or beta > self.beta_max
            ):

                return None, "Beta"

            # ==============================================
            # 7. ADF
            # ==============================================

            adf_stat = np.nan
            adf_p = np.nan
            try:
                adf_result = adfuller(spread, autolag="AIC")
                adf_stat = float(adf_result[0])
                adf_p = float(adf_result[1])
            except Exception:
                # Supplementary diagnostic only. ADF failure must not reject
                # a pair that passed the Engle-Granger cointegration test.
                pass

            # ==============================================
            # 8. HURST
            # ==============================================

            hurst = calculate_hurst(
                spread
            )

            # Original behavior preserved:
            # Hurst is scored, not used as a hard rejection filter.

            # ==============================================
            # 9. HALF-LIFE
            # ==============================================

            half_life = calculate_half_life(
                spread
            )

            if (
                half_life < self.half_life_min
                or half_life > self.half_life_max
            ):

                return None, "HalfLife"

            # ==============================================
            # 10. VOLATILITY
            # ==============================================

            avg_price_level = np.mean(
                np.abs(s2_clean)
            )

            spread_vol = (
                np.std(spread)
                / (avg_price_level + 1e-6)
            )

            if (
                not np.isfinite(spread_vol)
                or spread_vol > self.volatility_threshold
            ):

                return None, "Volatility"

            # ==============================================
            # 11. LIQUIDITY
            # ==============================================

            avg_volume1, avg_volume2 = np.nan, np.nan
            avg_oi1, avg_oi2 = np.nan, np.nan

            if volume_data is not None:
                if ticker1 in volume_data.columns:
                    avg_volume1 = volume_data[ticker1].tail(20).mean()
                if ticker2 in volume_data.columns:
                    avg_volume2 = volume_data[ticker2].tail(20).mean()

            if oi_data is not None:
                if ticker1 in oi_data.columns:
                    avg_oi1 = oi_data[ticker1].tail(20).mean()
                if ticker2 in oi_data.columns:
                    avg_oi2 = oi_data[ticker2].tail(20).mean()

            # Optional filter is based on average traded volume, not OI.
            # It remains disabled until the threshold is validated historically.
            if self.enable_liquidity_filter:
                if (
                    not np.isfinite(avg_volume1)
                    or not np.isfinite(avg_volume2)
                    or avg_volume1 < self.min_liquidity
                    or avg_volume2 < self.min_liquidity
                ):
                    return None, "Liquidity"

            # ==============================================
            # 12. Z-SCORE
            # ==============================================

            # Compare today's spread with the PREVIOUS observations only.
            # Excluding the current observation avoids diluting its own Z-score.
            current_spread = spread[-1]
            reference_spread = spread[-(rolling_window + 1):-1]

            if len(reference_spread) < 20:
                return None, "Length"

            spread_mean = np.mean(reference_spread)
            spread_std = np.std(reference_spread)
            recent_spread = reference_spread

            if spread_std > 0:

                z_score = (
                    current_spread - spread_mean
                ) / spread_std

            else:

                z_score = 0

            if not np.isfinite(z_score):

                return None, "Length"

            # ==============================================
            # 13. ENTRY STATUS
            # ==============================================

            if abs(z_score) >= self.zscore_entry:

                entry_status = "✅ ENTRY"

            else:

                entry_status = "⏳ WAIT"

            # ==============================================
            # 14. BUY / SELL ACTION
            # ==============================================

            # Spread is Y - (alpha + beta * X). A positive Z-score
            # means Y is rich versus X: BUY X (Ticker1), SELL Y (Ticker2).
            # A negative Z-score means Y is cheap versus X: SELL X, BUY Y.
            if np.isclose(z_score, 0.0, atol=1e-12):
                action1, action2 = "NO TRADE", "NO TRADE"
                entry_status = "⛔ NO TRADE"
            elif z_score >= self.zscore_entry:
                action1, action2 = "BUY", "SELL"
            elif z_score <= -self.zscore_entry:
                action1, action2 = "SELL", "BUY"
            else:
                action1, action2 = "WAIT", "WAIT"

            # ==============================================
            # 15. NET SCORE
            # ==============================================

            net_score = self.calculate_net_score(
                corr,
                p_value,
                beta,
                spread_vol,
                length,
                z_score,
                hurst,
                half_life
            )

            if net_score < self.min_net_score:

                return None, "NetScore"

            # ==============================================
            # 16. ADDITIONAL SCORES
            # ==============================================

            hurst_score = max(
                0,
                (1 - hurst)
            ) * 100

            # ==============================================
            # 17. FINAL RESULT
            # ==============================================

            result = {

                "Ticker1": ticker1,
                "Ticker2": ticker2,

                "Action1": action1,
                "Action2": action2,

                "Entry_Status": entry_status,

                "Z_Score": z_score,
                "Abs_Z": abs(z_score),

                "Correlation": corr,
                "Rolling_Correlation": rolling_corr,

                "Cointegration_PValue": p_value,
                "Cointegration_TStat": coint_t,

                "ADF_Statistic": adf_stat,
                "ADF_PValue": adf_p,

                "Beta": beta,
                "Alpha": alpha,

                "Half_Life": half_life,

                "Volatility": spread_vol,

                "Spread": current_spread,

                "Rolling_Mean": spread_mean,
                "Rolling_Std": spread_std,

                "ZScore_Percentile": (
                    stats.percentileofscore(
                        recent_spread,
                        current_spread
                    ) / 100
                ),

                "Net_Score": net_score,

                "Hurst": hurst,
                "Hurst_Score": hurst_score,

                # Cointegration confidence is based on the Engle-Granger
                # p-value; ADF_PValue remains a supplementary diagnostic.
                "CADF_Confidence": 1 - p_value,

                "CADF_Score": min(
                    100,
                    (1 - p_value) * 100
                ),

                "AVG_VOLUME_20D_1": avg_volume1,
                "AVG_VOLUME_20D_2": avg_volume2,
                "AVG_OI_20D_1": avg_oi1,
                "AVG_OI_20D_2": avg_oi2,

                "Data_Points": length,

                "ZScore_Window": rolling_window,

                "ZScore_Entry_Threshold": self.zscore_entry,

                "Min_Net_Score_Required": self.min_net_score
            }

            return result, "Pass"

        except Exception:

            return None, "Error"

    # ======================================================
    # NET SCORE
    # ======================================================

    def calculate_net_score(
        self,
        corr,
        coint_p,
        beta,
        vol,
        length,
        z_score,
        hurst,
        half_life
    ):

        score = 0

        # Correlation
        if abs(corr) >= 0.8:

            score += 20

        elif abs(corr) >= 0.7:

            score += 16

        elif abs(corr) >= 0.6:

            score += 12

        else:

            score += 8

        # Cointegration
        # Engle-Granger cointegration is the formal residual stationarity
        # test. Give this single, correctly calibrated test the combined
        # weight previously split between Cointegration and residual ADF.
        if coint_p <= 0.01:

            score += 30

        elif coint_p <= 0.03:

            score += 24

        elif coint_p <= 0.05:

            score += 16

        elif coint_p <= 0.15:

            score += 8

        # Beta
        if 0.8 <= beta <= 1.2:

            score += 12

        elif 0.6 <= beta <= 1.4:

            score += 8

        else:

            score += 4

        # Volatility
        if vol <= 0.03:

            score += 8

        elif vol <= 0.05:

            score += 5

        else:

            score += 2

        # Z-Score
        if abs(z_score) >= 2.5:

            score += 8

        elif abs(z_score) >= 2.0:

            score += 5

        elif abs(z_score) >= 1.5:

            score += 3

        # Hurst
        if hurst <= 0.3:

            score += 12

        elif hurst <= 0.4:

            score += 9

        elif hurst <= 0.5:

            score += 6

        elif hurst <= 0.6:

            score += 3

        else:

            score += 0

        # Half-Life
        if 3 <= half_life <= 10:

            score += 10

        elif 1 <= half_life <= 20:

            score += 6

        else:

            score += 2

        return score


# ==========================================================
# HELPER FUNCTIONS
# ==========================================================

def get_mean_reversion_score(row):

    cadf = row.get(
        "CADF_Confidence",
        0.5
    )

    z_percentile = row.get(
        "ZScore_Percentile",
        0.5
    )

    score = (
        cadf * 0.6
        + (1 - abs(z_percentile - 0.5) * 2) * 0.4
    )

    return max(0, min(100, score * 100))


# Backward-compatible alias; this heuristic is not a calibrated probability.
get_mean_reversion_probability = get_mean_reversion_score


def get_mean_reversion_rating(row):

    score = row.get(
        "MeanReversion_Score",
        row.get("MeanReversion_Prob", 0)
    )

    if score >= 80:

        return "EXCELLENT"

    elif score >= 60:

        return "GOOD"

    elif score >= 40:

        return "AVERAGE"

    else:

        return "POOR"


def get_position_size(row):

    net_score = row.get(
        "Net_Score",
        0
    )

    if net_score >= 80:

        return 5

    elif net_score >= 70:

        return 4

    elif net_score >= 60:

        return 3

    elif net_score >= 50:

        return 2

    else:

        return 1


def get_trade_quality(row):

    net_score = row.get(
        "Net_Score",
        0
    )

    if net_score >= 80:

        return "⭐⭐⭐⭐⭐ PREMIUM"

    elif net_score >= 70:

        return "⭐⭐⭐⭐ EXCELLENT"

    elif net_score >= 60:

        return "⭐⭐⭐ GOOD"

    elif net_score >= 50:

        return "⭐⭐ AVERAGE"

    else:

        return "⭐ POOR"


# ==========================================================
# F&O STOCKS - NSE
# ==========================================================

def get_fno_stocks_from_nse():
    """
    Read the latest available NSE daily MII F&O contract master.
    Only FUTSTK/OPTSTK underlyings are included; index derivatives are excluded.
    Fail closed: never silently use a stale hard-coded list.
    """
    import gzip
    from io import BytesIO
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    import requests

    base_url = "https://nsearchives.nseindia.com/content/fo/"
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/all-reports-derivatives",
        "Connection": "keep-alive",
    })

    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    last_error = None

    for offset in range(0, 8):
        report_date = today - timedelta(days=offset)
        date_tag = report_date.strftime("%d%m%Y")
        filename = f"NSE_FO_contract_{date_tag}.csv.gz"
        url = base_url + filename
        try:
            response = session.get(url, timeout=25)
            if response.status_code != 200 or not response.content:
                last_error = f"{filename}: HTTP {response.status_code}"
                continue

            raw = gzip.decompress(response.content)
            df = pd.read_csv(BytesIO(raw), low_memory=False)
            df.columns = [str(col).strip() for col in df.columns]
            normalized = {str(col).strip().lower(): col for col in df.columns}

            instrument_col = next(
                (normalized[k] for k in ("fininstrmnm", "instrument", "fininstrmtp", "instrmnttp", "instrumenttype") if k in normalized),
                None
            )
            symbol_col = next(
                (normalized[k] for k in ("symbol", "ticker_symbol", "tckrsymb", "underlyingsymbol") if k in normalized),
                None
            )

            if not symbol_col:
                raise ValueError(f"Symbol column not found. Columns: {list(df.columns)[:20]}")

            symbols = df[symbol_col].astype(str).str.strip().str.upper()
            if instrument_col:
                instruments = df[instrument_col].astype(str).str.strip().str.upper()
                stock_rows = instruments.isin({"FUTSTK", "OPTSTK", "STF", "STO", "STOCK_FUTURE", "STOCK_OPTION"})
                if not stock_rows.any():
                    raise ValueError(
                        f"No stock derivative rows found in {filename}; instrument values: "
                        f"{sorted(instruments.dropna().unique())[:20]}"
                    )
                symbols = symbols[stock_rows]
            else:
                # A symbol-only file is not sufficient evidence of active stock F&O.
                raise ValueError("Instrument type column missing; refusing an unsafe symbol-only list")

            symbols = symbols[
                symbols.ne("")
                & symbols.ne("NAN")
                & symbols.str.fullmatch(r"[A-Z0-9&-]+", na=False)
            ]
            result = sorted(set(symbols.tolist()))

            if len(result) < 100:
                raise ValueError(f"Suspiciously small active F&O stock universe: {len(result)}")

            print(
                f"\u2705 NSE active stock F&O universe: {len(result)} symbols "
                f"from {filename}",
                flush=True
            )
            return result

        except Exception as exc:
            last_error = f"{filename}: {exc}"
            print(f"NSE contract file attempt failed: {last_error}", flush=True)

    raise RuntimeError(
        "Could not load a valid recent NSE F&O contract master (last 8 calendar days). "
        f"Scanner stopped to prevent using a stale stock list. Last error: {last_error}"
    )


# ==========================================================
# END OF PAIR ENGINE
# ==========================================================
