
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
    from sector_map import get_sector

except ImportError:

    def get_sector(ticker):
        return "UNKNOWN"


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

MIN_NET_SCORE = 3

ZSCORE_ENTRY = 2.0
ZSCORE_WINDOW = 30

HURST_THRESHOLD = 0.45

HALF_LIFE_MIN = 1
HALF_LIFE_MAX = 30

MIN_LIQUIDITY = 500000

# Original setting preserved.
ENABLE_LIQUIDITY_FILTER = False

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

        hurst = poly[0] * 2.0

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
        volume_data
    ):

        try:

            # ==============================================
            # 1. SECTOR FILTER
            # ==============================================

            sector1 = self._get_sector(
                ticker1 + ".NS"
            )

            sector2 = self._get_sector(
                ticker2 + ".NS"
            )

            if (
                sector1 == "UNKNOWN"
                or sector2 == "UNKNOWN"
                or sector1 != sector2
            ):

                return None, "Sector"

            # ==============================================
            # 2. DATA CLEANING
            # ==============================================

            s1 = close_prices[ticker1].values
            s2 = close_prices[ticker2].values

            mask = (
                (~np.isnan(s1))
                & (~np.isnan(s2))
            )

            s1_clean = s1[mask]
            s2_clean = s2[mask]

            if len(s1_clean) < self.min_data_points:

                return None, "Length"

            length = len(s1_clean)

            rolling_window = min(
                self.zscore_window,
                max(20, length // 2)
            )

            # ==============================================
            # 3. CORRELATION
            # ==============================================

            corr = np.corrcoef(
                s1_clean,
                s2_clean
            )[0, 1]

            if not np.isfinite(corr):

                return None, "Correlation"

            if abs(corr) < self.correlation_threshold:

                return None, "Correlation"

            # ==============================================
            # 4. ROLLING CORRELATION
            # ==============================================

            if length > rolling_window:

                last_roll_corr = np.corrcoef(
                    s1_clean[-rolling_window:],
                    s2_clean[-rolling_window:]
                )[0, 1]

                if not np.isfinite(last_roll_corr):

                    return None, "RollCorr"

                # Original condition preserved.
                if last_roll_corr < 0.50:

                    return None, "RollCorr"

                rolling_corr = last_roll_corr

            else:

                rolling_corr = corr

            # ==============================================
            # 5. COINTEGRATION
            # ==============================================

            try:

                coint_t, p_value, _ = coint(
                    s1_clean,
                    s2_clean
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

            try:

                adf_result = adfuller(
                    spread,
                    autolag="AIC"
                )

                adf_p = adf_result[1]

                if (
                    not np.isfinite(adf_p)
                    or adf_p > self.adf_threshold
                ):

                    return None, "ADF"

            except Exception:

                return None, "ADF"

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

            oi1, oi2 = 0, 0

            if (
                volume_data is not None
                and ticker1 in volume_data.columns
                and ticker2 in volume_data.columns
            ):

                oi1 = volume_data[ticker1].tail(20).mean()
                oi2 = volume_data[ticker2].tail(20).mean()

                # Original hard filter setting preserved.
                if self.enable_liquidity_filter:

                    if (
                        oi1 < self.min_liquidity
                        or oi2 < self.min_liquidity
                    ):

                        return None, "Liquidity"

            # ==============================================
            # 12. Z-SCORE
            # ==============================================

            if length >= rolling_window:

                recent_spread = spread[-rolling_window:]

            else:

                recent_spread = spread

            spread_mean = np.mean(
                recent_spread
            )

            spread_std = np.std(
                recent_spread
            )

            current_spread = spread[-1]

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

            if z_score >= self.zscore_entry:

                action1, action2 = "SELL", "BUY"

            elif z_score <= -self.zscore_entry:

                action1, action2 = "BUY", "SELL"

            else:

                if z_score > 0:

                    action1, action2 = "SELL", "BUY"

                else:

                    action1, action2 = "BUY", "SELL"

            # ==============================================
            # 15. NET SCORE
            # ==============================================

            net_score = self.calculate_net_score(
                corr,
                p_value,
                adf_p,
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
                (1 - hurst * 2)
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

                "ADF_Statistic": adf_result[0],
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

                "CADF_Confidence": 1 - adf_p,

                "CADF_Score": min(
                    100,
                    (1 - adf_p) * 100
                ),

                "OI_1": oi1,
                "OI_2": oi2,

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
        adf_p,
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
        if coint_p <= 0.01:

            score += 15

        elif coint_p <= 0.03:

            score += 12

        elif coint_p <= 0.05:

            score += 8

        elif coint_p <= 0.15:

            score += 4

        # ADF
        if adf_p <= 0.01:

            score += 15

        elif adf_p <= 0.05:

            score += 12

        elif adf_p <= 0.10:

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

def get_mean_reversion_probability(row):

    cadf = row.get(
        "CADF_Confidence",
        0.5
    )

    z_percentile = row.get(
        "ZScore_Percentile",
        0.5
    )

    prob = (
        cadf * 0.6
        + (1 - abs(z_percentile - 0.5) * 2) * 0.4
    )

    return max(
        0,
        min(100, prob * 100)
    )


def get_mean_reversion_rating(row):

    prob = row.get(
        "MeanReversion_Prob",
        0
    )

    if prob >= 80:

        return "EXCELLENT"

    elif prob >= 60:

        return "GOOD"

    elif prob >= 40:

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

    try:

        import requests
        from io import StringIO

        url = (
            "https://archives.nseindia.com/"
            "content/fo/fo_mktlots.csv"
        )

        print(
            "📥 Fetching NSE F&O list...",
            flush=True
        )

        response = requests.get(
            url,
            timeout=10
        )

        response.raise_for_status()

        df = pd.read_csv(
            StringIO(response.text)
        )

        if "SYMBOL" not in df.columns:

            raise ValueError(
                "SYMBOL column missing in NSE F&O file"
            )

        symbols = (
            df["SYMBOL"]
            .dropna()
            .astype(str)
            .str.strip()
            .str.upper()
            .tolist()
        )

        symbols = list(
            dict.fromkeys(symbols)
        )

        print(
            f"✅ NSE list fetched: {len(symbols)} symbols",
            flush=True
        )

        return symbols

    except Exception as e:

        print(
            f"⚠️ NSE fetch failed: {e}, using static list",
            flush=True
        )

        return STATIC_FNO_STOCKS


# ==========================================================
# END OF PAIR ENGINE
# ==========================================================
