"""
Professional Pair Trading Scanner V23
Original PairAnalyzer strategy retained; one combined Telegram report per run.
"""
import os, time, zipfile, threading, warnings, concurrent.futures, requests
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

warnings.filterwarnings("ignore")
from pair_engine import *
from sector_map import get_sectors, MIN_STOCKS_PER_PAIR_SECTOR
from nse_sector_sync import fetch_nse_dynamic_sector_map
from nse_data import get_latest_stock_futures_universe, load_nse_futures_history
from expiry_contract_backtest import backtest_expiry_pairs

MAX_WORKERS = 3
TELEGRAM_MAX_LENGTH = 4000
MAX_ONE_LOT_VALUE_DIFFERENCE = 150000  # INR; reject pairs above this difference

try:
    from config import (
        TELEGRAM_BOT_TOKEN as CONFIG_BOT_TOKEN,
        TELEGRAM_CHAT_ID as CONFIG_CHAT_ID,
        TELEGRAM_ENABLED as CONFIG_TELEGRAM_ENABLED
    )
except ImportError:
    CONFIG_BOT_TOKEN, CONFIG_CHAT_ID, CONFIG_TELEGRAM_ENABLED = "", "", True

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or CONFIG_BOT_TOKEN
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID") or CONFIG_CHAT_ID
_env_enabled = os.getenv("TELEGRAM_ENABLED")
TELEGRAM_ENABLED = (
    _env_enabled.strip().lower() in ("true", "1", "yes", "on")
    if _env_enabled is not None else CONFIG_TELEGRAM_ENABLED
)


# ==========================================================
# ONE COMBINED TELEGRAM REPORT
# ==========================================================

def _format_rows(frame, section, limit):
    if frame is None or frame.empty or limit <= 0:
        return "No pairs in this section.\n"

    output = []
    for _, row in frame.head(limit).iterrows():
        try:
            t1, t2 = str(row.get("Ticker1", "?")), str(row.get("Ticker2", "?"))
            z = float(row.get("Z_Score", 0))
            action1, action2 = str(row.get("Action1", "NO TRADE")), str(row.get("Action2", "NO TRADE"))
            if action1 == "BUY" and action2 == "SELL":
                action = f"BUY {t1} & SELL {t2}"
            elif action1 == "SELL" and action2 == "BUY":
                action = f"SELL {t1} & BUY {t2}"
            else:
                action = f"{action1} {t1} / {action2} {t2}"

            output.extend([
                f"Pair: {t1} / {t2}",
                f"Z-Score: {z:.2f}",
                f"Net Score: {row.get('Net_Score', 'N/A')}",
                f"Quality: {row.get('Trade_Quality', 'N/A')}",
                f"Action: {action}",
            ])

            half_life = row.get("Half_Life", 999)
            try:
                hl = float(half_life)
                if np.isfinite(hl) and hl != 999:
                    output.append(f"Half-Life: {hl:.1f} days")
            except (TypeError, ValueError):
                pass

            if section == "WAIT":
                if z > 0:
                    distance, need = ZSCORE_ENTRY - z, f"Need Z >= +{ZSCORE_ENTRY}"
                else:
                    distance, need = -ZSCORE_ENTRY - z, f"Need Z <= -{ZSCORE_ENTRY}"
                output.append(f"Distance: {distance:.2f} ({need})")
            output.append("--------------------")
        except Exception as exc:
            print(f"Telegram formatting error: {exc}", flush=True)

    return "\n".join(output) + "\n"


def build_telegram_report(df_entry, df_wait, status="COMPLETE"):
    n_entry = 0 if df_entry is None else len(df_entry)
    n_wait = 0 if df_wait is None else len(df_wait)
    header = (
        "PAIR TRADING NEXT-DAY WATCHLIST\n"
        f"Date: {datetime.now(IST).strftime('%d-%b-%Y %I:%M %p')}\n"
        f"Status: {status}\nENTRY WATCHLIST: {n_entry} | WAITING: {n_wait}\n"
        "Next trading day 9:30 AM: manually confirm live conditions. No auto-entry.\n"
        "================================\n\n"
    )
    entry_limit, wait_limit = min(10, n_entry), min(10, n_wait)

    # Trim WAIT first, then ENTRY, until the message fits Telegram's limit.
    while True:
        entry_text = (
            _format_rows(df_entry, "ENTRY", entry_limit)
            if entry_limit else "No ENTRY signals today.\n"
        )
        wait_text = (
            _format_rows(df_wait, "WAIT", wait_limit)
            if wait_limit else "No WAITING pairs today.\n"
        )
        message = (
            header + "ENTRY WATCHLIST (MANUAL 9:30 CHECK)\n--------------------\n" + entry_text
            + "\nWAITING LIST (TOP 10)\n--------------------\n"
            + wait_text + "\nEnd of report."
        )
        if len(message) <= TELEGRAM_MAX_LENGTH:
            return message
        if wait_limit:
            wait_limit -= 1
        elif entry_limit:
            entry_limit -= 1
        else:
            return (header + "ENTRY: No signals.\nWAITING: Report shortened.\nEnd.")[:TELEGRAM_MAX_LENGTH]


def send_telegram_report(df_entry=None, df_wait=None, status="COMPLETE"):
    print("Telegram combined report function called", flush=True)
    if not TELEGRAM_ENABLED or not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram disabled or configuration missing.", flush=True)
        return False

    text = build_telegram_report(df_entry, df_wait, status)
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        response = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "text": text},
            timeout=20
        )
        try:
            result = response.json()
        except Exception:
            result = {}
        if response.status_code == 200 and result.get("ok"):
            print("Combined Telegram report sent.", flush=True)
            return True
        print(f"Telegram API failed: {result}", flush=True)
    except Exception as exc:
        print(f"Telegram send error: {exc}", flush=True)
    return False


# ==========================================================
# F&O STOCK UNIVERSE
# ==========================================================

def get_ticker_universe():
    print("Loading current NSE Stock Futures universe from latest Bhavcopy...", flush=True)
    symbols = get_latest_stock_futures_universe()
    filtered = sorted({str(s).replace(".NS", "").strip().upper() for s in symbols if str(s).strip()})
    if len(filtered) < 100:
        raise RuntimeError(f"Unsafe NSE Stock Futures universe size ({len(filtered)}); refusing to scan.")
    print(f"Validated NSE Stock Futures universe: {len(filtered)} symbols", flush=True)
    return filtered


START_DATE = (datetime.now(IST) - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE = datetime.now(IST).strftime("%Y-%m-%d")


# ==========================================================
# NSE BHAVCOPY DATA FETCH
# ==========================================================

def fetch_data_individual(tickers, start_date, end_date):
    print(f"Fetching {len(tickers)} stocks from NSE daily futures Bhavcopy...", flush=True)
    close_df, volume_df, oi_df, lot_size_df, actual_close_df, contract_history = load_nse_futures_history(
        tickers, lookback_days=1095, include_lot_size=True, include_actual_close=True, include_contract_history=True
    )
    if close_df.empty:
        raise RuntimeError("NSE returned empty futures close data.")
    volume_df = volume_df.reindex(index=close_df.index, columns=close_df.columns)
    oi_df = oi_df.reindex(index=close_df.index, columns=close_df.columns)
    lot_size_df = lot_size_df.reindex(index=close_df.index, columns=close_df.columns)
    actual_close_df = actual_close_df.reindex(index=close_df.index, columns=close_df.columns)
    print(f"NSE data loaded: {close_df.shape[1]} stocks, {close_df.shape[0]} trading dates.", flush=True)
    print("Data panels: adjusted close for signals; actual close + actual lot size for one-lot value; volume and OI.", flush=True)
    return close_df, volume_df, oi_df, lot_size_df, actual_close_df, contract_history


TICKERS = get_ticker_universe()
START_DATE = (datetime.now(IST) - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE = datetime.now(IST).strftime("%Y-%m-%d")


# ==========================================================
# PAIR ANALYSIS
# ==========================================================

analyzer = PairAnalyzer()




def backtest_ratio_breakouts(series, output_dir="output", horizons=(5,  10, 20)):
    """Event-based ratio Z-score reversion audit; reports signal statistics, not PnL."""
    if series is None or series.empty:
        pd.DataFrame().to_csv(os.path.join(output_dir, "ratio_breakout_events.csv"), index=False)
        pd.DataFrame().to_csv(os.path.join(output_dir, "ratio_breakout_backtest_summary.csv"), index=False)
        print("Ratio breakout backtest: no time-series rows available.", flush=True)
        return pd.DataFrame(), pd.DataFrame()

    events = []
    for (t1, t2), raw in series.groupby(["Ticker1", "Ticker2"], sort=True):
        frame = raw.sort_values("Date").reset_index(drop=True).copy()
        frame["Date"] = pd.to_datetime(frame["Date"], errors="coerce")
        frame = frame.dropna(subset=["Date", "Ratio_ZScore30", "Ratio_MA30", "Ratio_STD30"])
        frame = frame[frame["Ratio_STD30"] > 0].reset_index(drop=True)
        z = frame["Ratio_ZScore30"].astype(float)
        # Count only the first day of each continuous +/-2SD excursion.
        signal_mask = ((z >= 2) & (z.shift(1).fillna(0) < 2)) | ((z <= -2) & (z.shift(1).fillna(0) > -2))
        for idx in frame.index[signal_mask]:
            entry = frame.iloc[idx]
            entry_z = float(entry["Ratio_ZScore30"])
            row = {
                "Ticker1": t1, "Ticker2": t2,
                "SignalDate": entry["Date"].date().isoformat(),
                "Direction": "RATIO_HIGH" if entry_z >= 2 else "RATIO_LOW",
                "Suggested_Ratio_Convergence": f"SHORT {t1} / LONG {t2}" if entry_z >= 2 else f"LONG {t1} / SHORT {t2}",
                "Entry_Ratio": float(entry["Ratio"]),
                "Entry_Z": entry_z,
                "Frozen_MA30": float(entry["Ratio_MA30"]),
                "Frozen_STD30": float(entry["Ratio_STD30"]),
            }
            for horizon in horizons:
                future_idx = idx + int(horizon)
                if future_idx >= len(frame):
                    row[f"Z_{horizon}D"] = np.nan
                    row[f"Z_Improvement_{horizon}D"] = np.nan
                    row[f"Reverted_{horizon}D"] = np.nan
                    continue
                future = frame.iloc[future_idx]
                future_z = (float(future["Ratio"]) - row["Frozen_MA30"]) / row["Frozen_STD30"]
                improvement = abs(entry_z) - abs(future_z)
                row[f"Z_{horizon}D"] = future_z
                row[f"Z_Improvement_{horizon}D"] = improvement
                row[f"Reverted_{horizon}D"] = bool(improvement > 0)
            events.append(row)

    event_df = pd.DataFrame(events)
    summary_rows = []
    if not event_df.empty:
        for horizon in horizons:
            col = f"Reverted_{horizon}D"
            valid = event_df[col].dropna()
            improvements = event_df[f"Z_Improvement_{horizon}D"].dropna()
            summary_rows.append({
                "Horizon_Trading_Days": int(horizon),
                "Signals_With_Forward_Data": int(len(valid)),
                "Pairs_With_Signals": int(event_df.loc[event_df[col].notna(), ["Ticker1", "Ticker2"]].drop_duplicates().shape[0]),
                "Z_Reversion_Win_Rate_Pct": round(float(valid.astype(bool).mean() * 100), 2) if len(valid) else np.nan,
                "Average_Absolute_Z_Improvement": round(float(improvements.mean()), 4) if len(improvements) else np.nan,
                "Median_Absolute_Z_Improvement": round(float(improvements.median()), 4) if len(improvements) else np.nan,
            })
    summary_df = pd.DataFrame(summary_rows)
    event_df.to_csv(os.path.join(output_dir, "ratio_breakout_events.csv"), index=False)
    summary_df.to_csv(os.path.join(output_dir, "ratio_breakout_backtest_summary.csv"), index=False)
    print(f"Ratio breakout event backtest: {len(event_df)} non-overlapping breakout episodes.", flush=True)
    if not summary_df.empty:
        print(summary_df.to_string(index=False), flush=True)
    print("Backtest measures frozen-band Z-score contraction only; it is NOT a net PnL or profitability test.", flush=True)
    return event_df, summary_df




def backtest_ratio_breakouts_pnl(adjusted_prices, actual_prices, lot_sizes, qualified_pairs,
                                  output_dir="output", horizons=(5, 10, 20),
                                  stop_loss=10000.0, profit_target=25000.0,
                                  cost_rate_per_side=0.00112):
    """One-lot-per-leg futures P&L simulation; signal close, enter next trading close."""
    os.makedirs(output_dir, exist_ok=True)
    prices = adjusted_prices.sort_index()
    actual = actual_prices.reindex(index=prices.index, columns=prices.columns)
    lots = lot_sizes.reindex(index=prices.index, columns=prices.columns)
    all_trades, summaries = [], []

    for t1, t2 in qualified_pairs:
        if t1 not in prices.columns or t2 not in prices.columns:
            continue
        frame = pd.concat({
            "p1": prices[t1], "p2": prices[t2],
            "a1": actual[t1], "a2": actual[t2],
            "l1": lots[t1], "l2": lots[t2],
        }, axis=1).dropna().sort_index()
        frame = frame[(frame[["p1", "p2", "a1", "a2", "l1", "l2"]] > 0).all(axis=1)]
        if len(frame) < 35:
            continue
        ratio = frame["p1"] / frame["p2"]
        mean = ratio.rolling(30, min_periods=30).mean()
        std = ratio.rolling(30, min_periods=30).std(ddof=1)
        z = (ratio - mean) / std.replace(0, np.nan)
        prev = z.shift(1)
        mask = ((z >= 2) & (prev < 2)) | ((z <= -2) & (prev > -2))
        signal_positions = np.flatnonzero(mask.fillna(False).to_numpy())

        for horizon in horizons:
            rows, next_allowed = [], 0
            for sig_pos in signal_positions:
                entry_pos = int(sig_pos) + 1
                if sig_pos < next_allowed or entry_pos >= len(frame):
                    continue
                entry = frame.iloc[entry_pos]
                entry_z = float(z.iloc[sig_pos])
                high = entry_z >= 2
                s1, s2 = (-1, 1) if high else (1, -1)
                q1, q2 = int(round(entry["l1"])), int(round(entry["l2"]))
                if q1 <= 0 or q2 <= 0:
                    continue
                entry_cost = (entry["a1"] * q1 + entry["a2"] * q2) * cost_rate_per_side
                last_pos = min(entry_pos + int(horizon), len(frame) - 1)
                exit_pos, reason = last_pos, f"HORIZON_{horizon}D"
                for pos in range(entry_pos, last_pos + 1):
                    mark = frame.iloc[pos]
                    gross = s1 * (mark["p1"] - entry["p1"]) * q1 + s2 * (mark["p2"] - entry["p2"]) * q2
                    costs = entry_cost + (mark["a1"] * q1 + mark["a2"] * q2) * cost_rate_per_side
                    net = gross - costs
                    if net <= -abs(stop_loss):
                        exit_pos, reason = pos, "STOP_LOSS"
                        break
                    if net >= abs(profit_target):
                        exit_pos, reason = pos, "PROFIT_TARGET"
                        break
                exit_row = frame.iloc[exit_pos]
                gross = s1 * (exit_row["p1"] - entry["p1"]) * q1 + s2 * (exit_row["p2"] - entry["p2"]) * q2
                exit_cost = (exit_row["a1"] * q1 + exit_row["a2"] * q2) * cost_rate_per_side
                net = gross - entry_cost - exit_cost
                row = {
                    "Ticker1": t1, "Ticker2": t2, "Horizon_Trading_Days": int(horizon),
                    "SignalDate": frame.index[sig_pos].date().isoformat(),
                    "EntryDate": frame.index[entry_pos].date().isoformat(),
                    "ExitDate": frame.index[exit_pos].date().isoformat(),
                    "Direction": "RATIO_HIGH" if high else "RATIO_LOW",
                    "Entry_Z": entry_z, "LotSize1": q1, "LotSize2": q2,
                    "Gross_PnL_INR": round(float(gross), 2),
                    "Entry_Cost_INR": round(float(entry_cost), 2),
                    "Exit_Cost_INR": round(float(exit_cost), 2),
                    "Net_PnL_INR": round(float(net), 2),
                    "Holding_Trading_Days": int(exit_pos - entry_pos + 1),
                    "Exit_Reason": reason,
                }
                all_trades.append(row)
                rows.append(row)
                next_allowed = exit_pos + 1

            if rows:
                d = pd.DataFrame(rows)
                p = d["Net_PnL_INR"].astype(float)
                wins, losses = p[p > 0], p[p < 0]
                gp, gl = float(wins.sum()), abs(float(losses.sum()))
                cum = p.cumsum()
                summaries.append({
                    "Horizon_Trading_Days": int(horizon), "Trades": len(d),
                    "Winning_Trades": int((p > 0).sum()), "Losing_Trades": int((p < 0).sum()),
                    "Win_Rate_Pct": round(float((p > 0).mean() * 100), 2),
                    "Gross_PnL_INR": round(float(d["Gross_PnL_INR"].sum()), 2),
                    "Estimated_Costs_INR": round(float((d["Entry_Cost_INR"] + d["Exit_Cost_INR"]).sum()), 2),
                    "Net_PnL_INR": round(float(p.sum()), 2),
                    "Average_Net_PnL_INR": round(float(p.mean()), 2),
                    "Profit_Factor": round(gp / gl, 3) if gl else np.inf,
                    "Max_TradeSequence_Drawdown_INR": round(float((cum - cum.cummax()).min()), 2),
                    "Average_Holding_Trading_Days": round(float(d["Holding_Trading_Days"].mean()), 2),
                    "Stop_Loss_Trades": int((d["Exit_Reason"] == "STOP_LOSS").sum()),
                    "Profit_Target_Trades": int((d["Exit_Reason"] == "PROFIT_TARGET").sum()),
                })
            else:
                summaries.append({"Horizon_Trading_Days": int(horizon), "Trades": 0})

    # Aggregate across all pairs for each holding horizon (not one summary per pair).
    summaries = []
    if all_trades:
        all_df = pd.DataFrame(all_trades)
        for horizon, d in all_df.groupby("Horizon_Trading_Days"):
            p = d["Net_PnL_INR"].astype(float)
            wins, losses = p[p > 0], p[p < 0]
            gp, gl = float(wins.sum()), abs(float(losses.sum()))
            cum = p.cumsum()
            summaries.append({
                "Horizon_Trading_Days": int(horizon), "Trades": int(len(d)),
                "Winning_Trades": int((p > 0).sum()), "Losing_Trades": int((p < 0).sum()),
                "Win_Rate_Pct": round(float((p > 0).mean() * 100), 2),
                "Gross_PnL_INR": round(float(d["Gross_PnL_INR"].sum()), 2),
                "Estimated_Costs_INR": round(float((d["Entry_Cost_INR"] + d["Exit_Cost_INR"]).sum()), 2),
                "Net_PnL_INR": round(float(p.sum()), 2),
                "Average_Net_PnL_INR": round(float(p.mean()), 2),
                "Profit_Factor": round(gp / gl, 3) if gl else np.inf,
                "Max_TradeSequence_Drawdown_INR": round(float((cum - cum.cummax()).min()), 2),
                "Average_Holding_Trading_Days": round(float(d["Holding_Trading_Days"].mean()), 2),
                "Stop_Loss_Trades": int((d["Exit_Reason"] == "STOP_LOSS").sum()),
                "Profit_Target_Trades": int((d["Exit_Reason"] == "PROFIT_TARGET").sum()),
            })
    trades_df, summary_df = pd.DataFrame(all_trades), pd.DataFrame(summaries)
    trades_df.to_csv(os.path.join(output_dir, "ratio_breakout_pnl_trades.csv"), index=False)
    summary_df.to_csv(os.path.join(output_dir, "ratio_breakout_pnl_summary.csv"), index=False)
    print("One-lot ratio futures P&L backtest (estimated costs; next-session-close entry):", flush=True)
    if not summary_df.empty:
        print(summary_df.to_string(index=False), flush=True)
    print(f"Assumptions: one lot per leg; SL Rs {stop_loss:,.0f}; target Rs {profit_target:,.0f}; estimated cost {cost_rate_per_side*100:.3f}% per side.", flush=True)
    print("P&L uses back-adjusted front-month prices; lot sizes fixed at entry. Simulation only.", flush=True)
    return trades_df, summary_df

def build_ratio_analysis(close_prices, qualified_pairs, output_dir="output"):
    """Export simple price-ratio bands for qualified pairs; diagnostic only, not an entry rule."""
    summary_rows, series_frames = [], []
    prices = close_prices.sort_index()
    for t1, t2 in qualified_pairs:
        if t1 not in prices.columns or t2 not in prices.columns:
            continue
        pair = pd.concat([prices[t1].rename("Price1"), prices[t2].rename("Price2")], axis=1).dropna()
        pair = pair[(pair["Price1"] > 0) & (pair["Price2"] > 0)].copy()
        if len(pair) < 35:
            continue
        pair["Ratio"] = pair["Price1"] / pair["Price2"]
        pair["Ratio_MA30"] = pair["Ratio"].rolling(30, min_periods=30).mean()
        pair["Ratio_STD30"] = pair["Ratio"].rolling(30, min_periods=30).std(ddof=1)
        pair["Ratio_ZScore30"] = (pair["Ratio"] - pair["Ratio_MA30"]) / pair["Ratio_STD30"].replace(0, np.nan)
        pair["Ratio_Upper2SD"] = pair["Ratio_MA30"] + 2 * pair["Ratio_STD30"]
        pair["Ratio_Lower2SD"] = pair["Ratio_MA30"] - 2 * pair["Ratio_STD30"]
        pair["Ticker1"], pair["Ticker2"] = t1, t2
        pair["Ratio_Breakout"] = np.select(
            [pair["Ratio_ZScore30"] >= 2, pair["Ratio_ZScore30"] <= -2],
            ["RATIO_HIGH_ABOVE_+2SD", "RATIO_LOW_BELOW_-2SD"],
            default="NO_2SD_BREAKOUT"
        )
        valid = pair.dropna(subset=["Ratio_ZScore30"])
        if valid.empty:
            continue
        latest = valid.iloc[-1]
        summary_rows.append({
            "Ticker1": t1, "Ticker2": t2, "Date": str(pd.Timestamp(latest.name).date()),
            "Price1": float(latest["Price1"]), "Price2": float(latest["Price2"]),
            "Ratio": float(latest["Ratio"]), "Ratio_MA30": float(latest["Ratio_MA30"]),
            "Ratio_Upper2SD": float(latest["Ratio_Upper2SD"]),
            "Ratio_Lower2SD": float(latest["Ratio_Lower2SD"]),
            "Ratio_ZScore30": float(latest["Ratio_ZScore30"]),
            "Ratio_Breakout": str(latest["Ratio_Breakout"]), "Observations": int(len(pair))
        })
        series_frames.append(pair.rename_axis("Date").reset_index())
    summary = pd.DataFrame(summary_rows)
    series = pd.concat(series_frames, ignore_index=True) if series_frames else pd.DataFrame()
    summary.to_csv(os.path.join(output_dir, "ratio_analysis_summary.csv"), index=False)
    series.to_csv(os.path.join(output_dir, "ratio_analysis_timeseries.csv"), index=False)
    breakout_count = int(summary["Ratio_Breakout"].ne("NO_2SD_BREAKOUT").sum()) if not summary.empty else 0
    print(f"Ratio analysis exported: {len(summary)} pairs; current +/-2SD breakouts: {breakout_count}", flush=True)
    print("NOTE: Simple price ratio is diagnostic only, not a validated trade signal.", flush=True)
    return summary, series


def main():
    print("=" * 80, flush=True)
    print("PROFESSIONAL PAIR TRADING SCANNER V23 - MULTI-SECTOR", flush=True)
    print("=" * 80, flush=True)
    print("Filters:", flush=True)
    print(f"Correlation >= {CORRELATION_THRESHOLD}", flush=True)
    print(f"Rolling return-correlation window: {ROLLING_CORRELATION_WINDOW}", flush=True)
    print(f"Cointegration p <= {COINTEGRATION_THRESHOLD}", flush=True)
    print(f"Beta: {BETA_MIN}-{BETA_MAX}", flush=True)
    print("ADF residual p-value: diagnostic only; Engle-Granger p-value is the cointegration gate.", flush=True)
    print(f"Hurst: scored in Net Score; not a hard rejection filter (reference {HURST_THRESHOLD})", flush=True)
    print(f"Half-Life: {HALF_LIFE_MIN}-{HALF_LIFE_MAX}", flush=True)
    print(f"Volatility <= {VOLATILITY_THRESHOLD}", flush=True)
    print(
        f"Average daily traded-volume filter: "
        f"{'ON' if ENABLE_LIQUIDITY_FILTER else 'OFF'} "
        f"(threshold {MIN_AVG_DAILY_VOLUME:,}; 20-day average)",
        flush=True
    )
    print("Open Interest: collected and reported separately; no OI hard filter.", flush=True)
    print(f"Net score >= {MIN_NET_SCORE}", flush=True)
    print(f"Z-score entry threshold: +/-{ZSCORE_ENTRY}", flush=True)
    print(f"Maximum one-lot value difference: Rs {MAX_ONE_LOT_VALUE_DIFFERENCE:,}", flush=True)

    start_time = time.time()
    df_entry, df_wait = pd.DataFrame(), pd.DataFrame()
    status = "COMPLETE"

    print("Fetching market data...", flush=True)
    close_prices, volume_data, oi_data, lot_size_data, actual_close_prices, contract_history = fetch_data_individual(TICKERS, START_DATE, END_DATE)
    fetch_done = time.time()

    if close_prices.empty:
        status = "SCAN FAILED - DATA UNAVAILABLE"
        print("No market data; scan failed.", flush=True)
        send_telegram_report(df_entry, df_wait, status)
        return

    tickers = sorted(close_prices.columns.tolist())
    print(f"Loaded {len(tickers)} stocks.", flush=True)
    if len(tickers) < 2:
        status = "SCAN FAILED - LESS THAN 2 STOCKS"
        send_telegram_report(df_entry, df_wait, status)
        return

    # MULTI-SECTOR + CORRELATION candidate discovery.
    # Sector overlap creates candidates; cross-sector candidates require
    # >= 0.70 one-year daily-return correlation and >= 0.50 recent 60-day
    # return correlation. PairAnalyzer still applies cointegration, ADF,
    # beta, half-life, volatility and Z-score filters.
    from collections import defaultdict
    sector_groups = defaultdict(list)
    unmapped = []
    try:
        dynamic_sector_map = fetch_nse_dynamic_sector_map()
        print(
            f"NSE dynamic industry lookup loaded: {len(dynamic_sector_map)} symbols",
            flush=True
        )
    except Exception as exc:
        dynamic_sector_map = {}
        print(
            f"WARNING: NSE dynamic industry lookup unavailable; "
            f"using maintained sector map only. Reason: {str(exc)[:180]}",
            flush=True
        )

    static_mapped = dynamic_mapped = 0
    for ticker in tickers:
        groups = get_sectors(ticker + ".NS")
        if groups:
            static_mapped += 1
        else:
            dynamic_group = dynamic_sector_map.get(ticker)
            groups = (dynamic_group,) if dynamic_group else ()
            if groups:
                dynamic_mapped += 1
            else:
                unmapped.append(ticker)
        for group in groups:
            sector_groups[group].append(ticker)

    print(
        f"Sector coverage: static={static_mapped}, NSE-dynamic={dynamic_mapped}, "
        f"unmapped={len(unmapped)}",
        flush=True
    )

    # Runtime minimum: a sector is eligible for same-sector pair discovery
    # only when at least six ACTIVE F&O stocks are present in this scan.
    # Smaller live groups are reported and skipped; their stocks remain
    # eligible for the independent cross-sector correlation discovery below.
    eligible_sector_groups = {}
    print("ACTIVE F&O PAIR-SECTOR COUNTS (minimum 6):", flush=True)
    for group, members in sorted(sector_groups.items()):
        unique_members = sorted(set(members))
        if len(unique_members) >= MIN_STOCKS_PER_PAIR_SECTOR:
            eligible_sector_groups[group] = unique_members
            print(f"  {group}: {len(unique_members)} [ACTIVE]", flush=True)
        else:
            print(
                f"  {group}: {len(unique_members)} [SKIPPED - below minimum "
                f"{MIN_STOCKS_PER_PAIR_SECTOR}]",
                flush=True
            )

    pairs, pair_set = [], set()
    for group, members in eligible_sector_groups.items():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                t1, t2 = sorted((members[i], members[j]))
                if t1 != t2 and (t1, t2) not in pair_set:
                    pair_set.add((t1, t2))
                    pairs.append((t1, t2))

    returns = close_prices.sort_index().pct_change().replace(
        [np.inf, -np.inf], np.nan
    )
    correlation_matrix = returns.corr(min_periods=60)
    rolling_returns = returns.tail(60)
    rolling_matrix = rolling_returns.corr(min_periods=40)
    cross_sector_added = 0

    for i, t1 in enumerate(tickers):
        for t2 in tickers[i + 1:]:
            if (t1, t2) in pair_set:
                continue
            corr = correlation_matrix.at[t1, t2]
            rolling_corr = rolling_matrix.at[t1, t2]
            if (
                pd.notna(corr) and pd.notna(rolling_corr)
                and corr >= 0.70 and rolling_corr >= 0.50
            ):
                pair_set.add((t1, t2))
                pairs.append((t1, t2))
                cross_sector_added += 1

    print(
        f"Mapped stocks: {len(tickers) - len(unmapped)}/{len(tickers)}; "
        f"unmapped: {len(unmapped)}",
        flush=True
    )
    if unmapped:
        print(f"Unmapped symbols (review sector map): {', '.join(unmapped)}", flush=True)

    # Reject pairs whose current one-lot notional values differ by more than the configured limit.
    # Each symbol uses its own latest date with both a valid futures close and lot size.
    latest_lot_values = {}
    for ticker in tickers:
        valid = (
            actual_close_prices[ticker].notna()
            & lot_size_data[ticker].notna()
            & (actual_close_prices[ticker] > 0)
            & (lot_size_data[ticker] > 0)
        )
        if valid.any():
            latest_date = valid[valid].index[-1]
            latest_lot_values[ticker] = float(
                actual_close_prices.at[latest_date, ticker] * lot_size_data.at[latest_date, ticker]
            )

    # Preserve the discovery candidates for historical backtesting. The backtest
    # applies the one-lot notional rule using each historical entry date, not today's values.
    historical_candidate_pairs = list(pairs)
    pre_lot_filter_pairs = len(pairs)
    eligible_pairs = []
    lot_value_rejected = 0
    lot_value_unavailable = 0
    lot_value_reject_rows = []
    lot_value_symbol_rows = []
    candidate_audit_rows = []
    for ticker, value in latest_lot_values.items():
        valid = actual_close_prices[ticker].notna() & lot_size_data[ticker].notna() & (actual_close_prices[ticker] > 0) & (lot_size_data[ticker] > 0)
        latest_date = valid[valid].index[-1]
        lot_value_symbol_rows.append({
            "Symbol": ticker, "TradeDate": str(pd.Timestamp(latest_date).date()),
            "ActualFuturesClose": float(actual_close_prices.at[latest_date, ticker]),
            "ActualLotSize": int(lot_size_data.at[latest_date, ticker]),
            "OneLotContractValue": float(value)
        })
    for t1, t2 in pairs:
        value1, value2 = latest_lot_values.get(t1), latest_lot_values.get(t2)
        if value1 is None or value2 is None or not np.isfinite(value1 + value2):
            lot_value_unavailable += 1
            lot_value_reject_rows.append({"Ticker1": t1, "Ticker2": t2, "Reason": "MISSING_VALUE",
                "LotValue1": value1, "LotValue2": value2, "AbsoluteDifference": None})
            candidate_audit_rows.append({"Ticker1": t1, "Ticker2": t2, "Stage": "LotValue",
                "Outcome": "REJECTED", "Reason": "MISSING_VALUE", "LotValue1": value1,
                "LotValue2": value2, "AbsoluteDifference": None})
            continue
        difference = abs(value1 - value2)
        if difference > MAX_ONE_LOT_VALUE_DIFFERENCE:
            lot_value_rejected += 1
            lot_value_reject_rows.append({"Ticker1": t1, "Ticker2": t2, "Reason": "DIFFERENCE_OVER_LIMIT",
                "LotValue1": value1, "LotValue2": value2, "AbsoluteDifference": difference})
            candidate_audit_rows.append({"Ticker1": t1, "Ticker2": t2, "Stage": "LotValue",
                "Outcome": "REJECTED", "Reason": "DIFFERENCE_OVER_LIMIT", "LotValue1": value1,
                "LotValue2": value2, "AbsoluteDifference": difference})
            continue
        eligible_pairs.append((t1, t2))
        candidate_audit_rows.append({"Ticker1": t1, "Ticker2": t2, "Stage": "LotValue",
            "Outcome": "PASSED", "Reason": "", "LotValue1": value1,
            "LotValue2": value2, "AbsoluteDifference": difference})
    os.makedirs("output", exist_ok=True)
    pd.DataFrame(lot_value_reject_rows).to_csv("output/lot_value_rejected_pairs.csv", index=False)
    pd.DataFrame(lot_value_symbol_rows).to_csv("output/lot_value_symbol_audit.csv", index=False)
    pairs = eligible_pairs
    total_pairs = len(pairs)
    print(
        f"One-lot value filter: rejected {lot_value_rejected}; "
        f"missing lot-value data {lot_value_unavailable}; "
        f"eligible {total_pairs}/{pre_lot_filter_pairs}",
        flush=True
    )
    print(
        f"Multi-sector + correlation candidates: {total_pairs} "
        f"(cross-sector correlation additions: {cross_sector_added})",
        flush=True
    )

    results = []
    same_sector_candidates = pre_lot_filter_pairs - cross_sector_added
    counts = {
        "Length": 0, "Correlation": 0, "RollCorr": 0,
        "Cointegration": 0, "Beta": 0,
        "HalfLife": 0, "Liquidity": 0, "Volatility": 0,
        "NetScore": 0, "Error": 0, "Passed": 0
    }
    scan_start = time.time()

    for index, (t1, t2) in enumerate(pairs):
        if (index + 1) % 500 == 0:
            print(f"Processing {index + 1}/{total_pairs}", flush=True)
        try:
            result, stage = analyzer.analyze_pair(
                t1, t2, close_prices, volume_data, oi_data=oi_data
            )
            if result is not None:
                results.append(result)
                counts["Passed"] += 1
                candidate_audit_rows.append({"Ticker1": t1, "Ticker2": t2, "Stage": "Strategy",
                    "Outcome": "PASSED", "Reason": "QUALIFIED"})
            elif stage in counts:
                counts[stage] += 1
                candidate_audit_rows.append({"Ticker1": t1, "Ticker2": t2, "Stage": "Strategy",
                    "Outcome": "REJECTED", "Reason": str(stage)})
            else:
                counts["Error"] += 1
                candidate_audit_rows.append({"Ticker1": t1, "Ticker2": t2, "Stage": "Strategy",
                    "Outcome": "ERROR", "Reason": str(stage)})
        except Exception as exc:
            counts["Error"] += 1
            candidate_audit_rows.append({"Ticker1": t1, "Ticker2": t2, "Stage": "Strategy",
                "Outcome": "ERROR", "Reason": str(exc)[:300]})
            print(f"Pair error {t1}-{t2}: {str(exc)[:150]}", flush=True)

    scan_done = time.time()
    pd.DataFrame(candidate_audit_rows).to_csv("output/pair_level_diagnostics.csv", index=False)
    print("Pair-level diagnostics saved: output/pair_level_diagnostics.csv", flush=True)
    print("FILTER REPORT", flush=True)
    print(f"Pairs tested: {total_pairs}; Qualified: {len(results)}", flush=True)
    print(
        f"Candidate origins: same/broad-sector={same_sector_candidates}; "
        f"cross-sector correlation={cross_sector_added}",
        flush=True
    )
    for key, value in counts.items():
        pct = (value / total_pairs * 100) if total_pairs else 0.0
        print(f"{key}: {value} ({pct:.1f}%)", flush=True)

    # Machine-readable audit for every candidate and rejection stage.
    audit_rows = [
        {"Stage": "Same/Broad-sector candidates", "Count": same_sector_candidates,
         "Percent_of_candidates": (same_sector_candidates / pre_lot_filter_pairs * 100) if pre_lot_filter_pairs else 0.0},
        {"Stage": "Cross-sector correlation candidates", "Count": cross_sector_added,
         "Percent_of_candidates": (cross_sector_added / pre_lot_filter_pairs * 100) if pre_lot_filter_pairs else 0.0},
        {"Stage": "One-lot value difference rejected", "Count": lot_value_rejected,
         "Percent_of_candidates": (lot_value_rejected / pre_lot_filter_pairs * 100) if pre_lot_filter_pairs else 0.0},
        {"Stage": "One-lot value data missing", "Count": lot_value_unavailable,
         "Percent_of_candidates": (lot_value_unavailable / pre_lot_filter_pairs * 100) if pre_lot_filter_pairs else 0.0},
    ]
    audit_rows.extend(
        {"Stage": stage, "Count": value,
         "Percent_of_candidates": (value / total_pairs * 100) if total_pairs else 0.0}
        for stage, value in counts.items()
    )
    os.makedirs("output", exist_ok=True)
    pd.DataFrame(audit_rows).to_csv("output/filter_audit.csv", index=False)

    df = pd.DataFrame(results)
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    # Historical expiry research must run even when today's qualified watchlist is empty.
    backtest_expiry_pairs(
        close_prices, contract_history,
        historical_candidate_pairs,
        output_dir=output_dir,
        volume_data=volume_data,
        oi_data=oi_data,
        max_one_lot_value_difference=MAX_ONE_LOT_VALUE_DIFFERENCE
    )

    if not df.empty:
        df["MeanReversion_Prob"] = df.apply(get_mean_reversion_probability, axis=1)
        df["MeanReversion_Rating"] = df.apply(get_mean_reversion_rating, axis=1)
        df["Position_Size"] = df.apply(get_position_size, axis=1)
        df["Trade_Quality"] = df.apply(get_trade_quality, axis=1)
        df = df.sort_values(by=["Net_Score", "Abs_Z"], ascending=[False, False])
        ratio_summary, ratio_series = build_ratio_analysis(
            close_prices,
            list(zip(df["Ticker1"].astype(str), df["Ticker2"].astype(str))),
            output_dir
        )
        backtest_ratio_breakouts(ratio_series, output_dir)

        final_columns = [
            "Ticker1", "Action1", "Ticker2", "Action2", "Net_Score", "Z_Score",
            "Abs_Z", "Entry_Status", "Trade_Quality", "MeanReversion_Rating",
            "MeanReversion_Prob", "Hurst_Score", "CADF_Score", "Hurst",
            "CADF_Confidence", "Correlation", "Rolling_Correlation",
            "Cointegration_PValue", "ADF_Statistic", "ADF_PValue", "Beta",
            "Alpha", "Half_Life", "Position_Size", "Volatility", "Spread",
            "Rolling_Mean", "Rolling_Std", "ZScore_Percentile",
            "AVG_VOLUME_20D_1", "AVG_VOLUME_20D_2",
            "AVG_OI_20D_1", "AVG_OI_20D_2",
            "ZScore_Window", "Min_Net_Score_Required", "ZScore_Entry_Threshold"
        ]
        for column in final_columns:
            if column not in df.columns:
                df[column] = np.nan

        df_entry = df[df["Entry_Status"] == "✅ ENTRY"].copy()
        df_wait = df[df["Entry_Status"] == "⏳ WAIT"].copy()

        df[final_columns].to_excel(f"{output_dir}/pair_signals_final.xlsx", index=False)
        if not df_entry.empty:
            df_entry[final_columns].to_excel(f"{output_dir}/pair_signals_entry.xlsx", index=False)
        if not df_wait.empty:
            df_wait[final_columns].to_excel(f"{output_dir}/pair_signals_wait.xlsx", index=False)

        best = (
            df_entry.nlargest(10, ["Net_Score", "Abs_Z"])
            if not df_entry.empty
            else df.nlargest(10, ["Net_Score", "Abs_Z"])
        )
        best[final_columns].to_excel(f"{output_dir}/pair_signals_top10.xlsx", index=False)

        with zipfile.ZipFile("pair_signals.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for filename in os.listdir(output_dir):
                if filename.endswith((".xlsx", ".csv")):
                    archive.write(os.path.join(output_dir, filename), filename)
        print("Excel and ZIP reports created.", flush=True)
    else:
        print("NO PAIRS FOUND after strategy filters.", flush=True)

    # Exactly one Telegram send in every normal scan completion.
    if df.empty:
        status = "COMPLETE - NO PAIRS FOUND"
    send_telegram_report(df_entry, df_wait, status)

    print("=" * 80, flush=True)
    print("SCAN COMPLETE", flush=True)
    print(f"Pairs tested: {total_pairs}", flush=True)
    print(f"Qualified: {len(results)} | ENTRY: {len(df_entry)} | WAIT: {len(df_wait)}", flush=True)
    print(f"Data fetch: {fetch_done - start_time:.1f}s", flush=True)
    print(f"Pair scan: {scan_done - scan_start:.1f}s", flush=True)
    print(f"Total: {time.time() - start_time:.1f}s", flush=True)
    print("=" * 80, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"SCANNER FATAL ERROR: {exc}", flush=True)
        # Fatal errors outside the handled main flow get one failure report.
        try:
            send_telegram_report(
                pd.DataFrame(), pd.DataFrame(),
                status=f"SCAN FAILED - {str(exc)[:160]}"
            )
        except Exception as telegram_exc:
            print(f"Failure report error: {telegram_exc}", flush=True)
        raise
    finally:
        print("GitHub Actions scanner process finished.", flush=True)
