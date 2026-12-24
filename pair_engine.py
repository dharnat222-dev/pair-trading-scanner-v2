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
# CONFIGURATION - ORIGINAL THRESHOLDS PRESERVED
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
# STATIC F&O STOCKS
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
    "ADANITRANS",
]


# ==========================================================
# HURST EXPONENT
# ==========================================================

def calculate_hurst(spread, max_lag=20):
    spread = np.asarray(spread, dtype=float)

    max_lag = min(max_lag, len(spread) // 2)
    if max_lag < 3:
        return 0.5

    lags = range(2, max_lag)
    tau = [
        np.std(spread[lag:] - spread[:-lag])
        for lag in lags
    ]
    tau = [max(value, 1e-10) for value in tau]

    try:
        slope = np.polyfit(
            np.log(list(lags)),
            np.log(tau),
            1
        )[0]
        hurst = slope * 2.0
        return float(np.clip(hurst, 0, 1))
    except Exception:
        return 0.5


# ==========================================================
# HALF-LIFE
# ==========================================================

def calculate_half_life(spread):
    spread = np.asarray(spread, dtype=float)

    spread_lag = spread[:-1]
    spread_diff = np.diff(spread)

    if len(spread_lag) < 5:
        return 999

    try:
        model = sm.OLS(
            spread_diff,
            sm.add_constant(spread_lag)
        ).fit()

        params = np.asarray(model.params, dtype=float)
        theta = float(params[1])

        if not np.isfinite(theta) or theta >= 0:
            return 999

        half_life = -np.log(2) / theta
        return float(np.clip(half_life, 1, 999))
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

    def _get_sector(self, ticker):
        try:
            return get_sector(ticker)
        except Exception:
            return "UNKNOWN"

    def analyze_pair(self, ticker1, ticker2, close_prices, volume_data):
        try:
            # 1. Sector filter
            sector1 = self._get_sector(ticker1 + ".NS")
            sector2 = self._get_sector(ticker2 + ".NS")

            if (
                sector1 == "UNKNOWN"
                or sector2 == "UNKNOWN"
                or sector1 != sector2
            ):
                return None, "Sector"

            # 2. Clean and align data
            pair_data = pd.concat(
                [
                    close_prices[ticker1].rename("s1"),
                    close_prices[ticker2].rename("s2"),
                ],
                axis=1,
            ).dropna()

            if len(pair_data) < self.min_data_points:
                return None, "Length"

            s1_clean = pair_data["s1"].to_numpy(dtype=float)
            s2_clean = pair_data["s2"].to_numpy(dtype=float)
            length = len(pair_data)

            if (
                not np.all(np.isfinite(s1_clean))
                or not np.all(np.isfinite(s2_clean))
            ):
                return None, "Length"

            rolling_window = min(
                self.zscore_window,
                max(20, length // 2),
            )

            # 3. Correlation (extract scalar from 2x2 matrix)
            corr = float(np.corrcoef(s1_clean, s2_clean)[0, 1])

            if (
                not np.isfinite(corr)
                or abs(corr) < self.correlation_threshold
            ):
                return None, "Correlation"

            # 4. Rolling correlation
            if length > rolling_window:
                last_roll_corr = float(
                    np.corrcoef(
                        s1_clean[-rolling_window:],
                        s2_clean[-rolling_window:],
                    )[0, 1]
                )

                if (
                    not np.isfinite(last_roll_corr)
                    or last_roll_corr < 0.50
                ):
                    return None, "RollCorr"

                rolling_corr = last_roll_corr
            else:
                rolling_corr = corr

            # 5. Cointegration
            # Direction matches OLS: Ticker2 = alpha + beta * Ticker1.
            try:
                coint_t, p_value, _ = coint(s2_clean, s1_clean)

                if (
                    not np.isfinite(p_value)
                    or p_value > self.cointegration_threshold
                ):
                    return None, "Cointegration"
            except Exception:
                return None, "Cointegration"

            # 6. OLS: Ticker2 = alpha + beta * Ticker1 + residual
            try:
                model = sm.OLS(
                    s2_clean,
                    sm.add_constant(s1_clean),
                ).fit()

                params = np.asarray(model.params, dtype=float)
                alpha = float(params[0])
                beta = float(params[1])
                spread = np.asarray(model.resid, dtype=float)

                if not np.isfinite(beta):
                    return None, "Beta"
            except Exception:
                return None, "Beta"

            if beta < self.beta_min or beta > self.beta_max:
                return None, "Beta"

            # 7. ADF test on residual spread
            try:
                adf_result = adfuller(spread, autolag="AIC")
                adf_stat = float(adf_result[0])
                adf_p = float(adf_result[1])

                if (
                    not np.isfinite(adf_p)
                    or adf_p > self.adf_threshold
                ):
                    return None, "ADF"
            except Exception:
                return None, "ADF"

            # 8. Hurst
            hurst = calculate_hurst(spread)

            # 9. Half-life
            half_life = calculate_half_life(spread)

            if (
                half_life < self.half_life_min
                or half_life > self.half_life_max
            ):
                return None, "HalfLife"

            # 10. Volatility
            avg_price_level = float(np.mean(np.abs(s2_clean)))
            spread_vol = float(
                np.std(spread) / (avg_price_level + 1e-6)
            )

            if (
                not np.isfinite(spread_vol)
                or spread_vol > self.volatility_threshold
            ):
                return None, "Volatility"

            # 11. Volume proxy (this is volume, not open interest)
            oi1, oi2 = 0.0, 0.0

            if (
                volume_data is not None
                and ticker1 in volume_data.columns
                and ticker2 in volume_data.columns
            ):
                oi1 = float(volume_data[ticker1].tail(20).mean())
                oi2 = float(volume_data[ticker2].tail(20).mean())

                if self.enable_liquidity_filter:
                    if (
                        oi1 < self.min_liquidity
                        or oi2 < self.min_liquidity
                    ):
                        return None, "Liquidity"

            # 12. Z-score of the residual spread
            recent_spread = spread[-rolling_window:]
            spread_mean = float(np.mean(recent_spread))
            spread_std = float(np.std(recent_spread))
            current_spread = float(spread[-1])

            if spread_std > 0:
                z_score = (current_spread - spread_mean) / spread_std
            else:
                z_score = 0.0

            if not np.isfinite(z_score):
                return None, "Length"

            # 13. Entry status
            entry_status = (
                "✅ ENTRY"
                if abs(z_score) >= self.zscore_entry
                else "⏳ WAIT"
            )

            # 14. Mean-reversion actions
            # Positive spread: BUY Ticker1 / SELL Ticker2.
            # Negative spread: SELL Ticker1 / BUY Ticker2.
            if z_score > 0:
                action1, action2 = "BUY", "SELL"
            else:
                action1, action2 = "SELL", "BUY"

            # 15. Net score
            net_score = self.calculate_net_score(
                corr=corr,
                coint_p=p_value,
                adf_p=adf_p,
                beta=beta,
                vol=spread_vol,
                length=length,
                z_score=z_score,
                hurst=hurst,
                half_life=half_life,
            )

            if net_score < self.min_net_score:
                return None, "NetScore"

            # 16. Additional scores
            hurst_score = max(0, 1 - hurst * 2) * 100

            # 17. Result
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
                "CADF_Confidence": 1 - adf_p,
                "CADF_Score": min(100, (1 - adf_p) * 100),
                "OI_1": oi1,
                "OI_2": oi2,
                "Data_Points": length,
                "ZScore_Window": rolling_window,
                "ZScore_Entry_Threshold": self.zscore_entry,
                "Min_Net_Score_Required": self.min_net_score,
            }

            return result, "Pass"

        except Exception as exc:
            print(
                f"analyze_pair error {ticker1}-{ticker2}: "
                f"{type(exc).__name__}: {exc}",
                flush=True
            )
            return None, "Error"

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
        half_life,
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

        # Z-score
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

        # Half-life
        if 3 <= half_life <= 10:
            score += 10
        elif 1 <= half_life <= 20:
            score += 6
        elif 1 <= half_life <= 30:
            score += 3

        # Data length contribution
        if length >= 252:
            score += 5
        elif length >= 120:
            score += 3
        elif length >= self.min_data_points:
            score += 1

        return int(score)
