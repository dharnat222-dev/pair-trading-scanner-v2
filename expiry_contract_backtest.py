"""Expiry-aware pair P&L research using exact NSE stock-futures contracts.

Signals reproduce PairAnalyzer's OLS residual Z-score and historical quality
filters using data available only through each signal date. Execution P&L uses
the same explicit Symbol + ExpiryDate contract for both legs throughout each
trade. No rollover, stop-loss, or profit-target exit is permitted.

MFE/MAE use combined two-leg daily mark-to-market P&L from entry through the
last common quote on/before expiry. Transaction costs are excluded.
"""
from __future__ import annotations

import os
import numpy as np
import pandas as pd


def _scanner_residual_zscore_series(history: pd.DataFrame, ticker1: str, ticker2: str,
                                      zscore_window: int = 30) -> pd.Series:
    """Vectorized expanding-OLS residual Z-scores matching PairAnalyzer.

    For each date, OLS is fitted on all valid observations through that date.
    The current residual is compared with the prior 30 residuals recalculated
    under that same date's OLS fit, exactly as PairAnalyzer does.
    """
    pair = history[[ticker1, ticker2]].dropna()
    if len(pair) < 60:
        return pd.Series(dtype=float)
    x = pair[ticker1].to_numpy(dtype=float)
    y = pair[ticker2].to_numpy(dtype=float)
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        return pd.Series(dtype=float)

    n = len(x)
    # Prefix sums make each expanding OLS fit and prior-window residual
    # moments O(1), avoiding a quadratic loop over all historical dates.
    def prefix(values):
        return np.concatenate(([0.0], np.cumsum(values, dtype=float)))

    px, py = prefix(x), prefix(y)
    pxx, pyy, pxy = prefix(x * x), prefix(y * y), prefix(x * y)
    z_values = np.full(n, np.nan, dtype=float)
    for k in range(59, n):
        count = k + 1
        sx, sy = px[count], py[count]
        sxx, sxy = pxx[count], pxy[count]
        denominator = count * sxx - sx * sx
        if not np.isfinite(denominator) or denominator <= 1e-12:
            continue
        beta = (count * sxy - sx * sy) / denominator
        alpha = (sy - beta * sx) / count
        if not np.isfinite(alpha) or not np.isfinite(beta):
            continue

        window = min(zscore_window, max(20, count // 2))
        left, right = k - window, k
        n_ref = right - left
        if n_ref < 20:
            continue
        rx = px[right] - px[left]
        ry = py[right] - py[left]
        rxx = pxx[right] - pxx[left]
        ryy = pyy[right] - pyy[left]
        rxy = pxy[right] - pxy[left]

        residual_mean = (ry - alpha * n_ref - beta * rx) / n_ref
        residual_second = (
            ryy - 2.0 * alpha * ry - 2.0 * beta * rxy
            + alpha * alpha * n_ref + 2.0 * alpha * beta * rx
            + beta * beta * rxx
        ) / n_ref
        variance = residual_second - residual_mean * residual_mean
        if not np.isfinite(variance):
            continue
        if variance < 0 and variance > -1e-9:
            variance = 0.0
        if variance <= 0:
            z_values[k] = 0.0
            continue
        current_residual = y[k] - alpha - beta * x[k]
        z = (current_residual - residual_mean) / np.sqrt(variance)
        if np.isfinite(z):
            z_values[k] = float(z)

    return pd.Series(z_values, index=pair.index, name="Z_Score")


def _passes_fast_pair_gates(history: pd.DataFrame, ticker1: str, ticker2: str,
                            analyzer) -> bool:
    """Cheap historical filters applied before the slower cointegration test."""
    pair = history[[ticker1, ticker2]].dropna()
    if len(pair) < analyzer.min_data_points:
        return False
    s1 = pair[ticker1].to_numpy(dtype=float)
    s2 = pair[ticker2].to_numpy(dtype=float)
    r1 = pd.Series(s1).pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    r2 = pd.Series(s2).pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    aligned = pd.concat([r1.rename("r1"), r2.rename("r2")], axis=1).dropna()
    if len(aligned) < analyzer.min_data_points - 1:
        return False
    corr = aligned["r1"].corr(aligned["r2"])
    if not np.isfinite(corr) or corr < analyzer.correlation_threshold:
        return False
    return_window = min(60, len(aligned))
    rolling_corr = aligned["r1"].tail(return_window).corr(
        aligned["r2"].tail(return_window)
    )
    if not np.isfinite(rolling_corr) or rolling_corr < 0.50:
        return False
    design = np.column_stack((np.ones(len(s1)), s1))
    try:
        beta = float(np.linalg.lstsq(design, s2, rcond=None)[0][1])
    except (ValueError, np.linalg.LinAlgError, IndexError):
        return False
    return np.isfinite(beta) and analyzer.beta_min <= beta <= analyzer.beta_max


def _scanner_residual_zscore(history: pd.DataFrame, ticker1: str, ticker2: str,
                             zscore_window: int = 30):
    """Return latest valid value; retained as a small testable helper."""
    series = _scanner_residual_zscore_series(history, ticker1, ticker2, zscore_window)
    valid = series.dropna()
    return None if valid.empty else float(valid.iloc[-1])


def backtest_expiry_pairs(adjusted_prices, contract_history, candidate_pairs,
                          output_dir="output", volume_data=None, oi_data=None,
                          max_one_lot_value_difference=150000.0):
    """Walk-forward signal validation + exact-contract expiry P&L.

    Candidate pairs are re-tested with PairAnalyzer on each historical signal
    date. The candidate list itself is still drawn from the scanner's current
    active-symbol/sector discovery universe; see summary limitation field.
    """
    from pair_engine import PairAnalyzer, ZSCORE_ENTRY

    os.makedirs(output_dir, exist_ok=True)
    required = {"TradeDate", "ExpiryDate", "Symbol", "Close", "LotSize"}
    missing = required - set(contract_history.columns)
    if missing:
        raise ValueError(f"Raw contract history missing columns: {sorted(missing)}")
    if adjusted_prices is None or adjusted_prices.empty:
        raise ValueError("Adjusted price history is empty.")

    prices = adjusted_prices.sort_index()
    prices.index = pd.to_datetime(prices.index).normalize()
    analyzer = PairAnalyzer()

    raw = contract_history.copy()
    raw["TradeDate"] = pd.to_datetime(raw["TradeDate"], errors="coerce").dt.normalize()
    raw["ExpiryDate"] = pd.to_datetime(raw["ExpiryDate"], errors="coerce").dt.normalize()
    raw["Symbol"] = raw["Symbol"].astype(str).str.upper().str.strip()
    raw["Close"] = pd.to_numeric(raw["Close"], errors="coerce")
    raw["LotSize"] = pd.to_numeric(raw["LotSize"], errors="coerce")
    raw = raw.dropna(subset=["TradeDate", "ExpiryDate", "Close", "LotSize"])
    raw = raw[(raw["Close"] > 0) & (raw["LotSize"] > 0)]
    raw = raw.drop_duplicates(["TradeDate", "Symbol", "ExpiryDate"], keep="last")

    by_key = {
        (sym, expiry): group.set_index("TradeDate").sort_index()
        for (sym, expiry), group in raw.groupby(["Symbol", "ExpiryDate"])
    }
    expiries_by_symbol = {}
    for sym, expiry in by_key:
        expiries_by_symbol.setdefault(sym, set()).add(expiry)

    trades = []
    daily_trade_rows = []
    audit = {
        "candidate_pairs_received": 0,
        "historical_signals_pre_screen": 0,
        "historical_signals_passed_pair_analyzer": 0,
        "fast_historical_gate_rejected": 0,
        "rejected_pair_analyzer": 0,
        "rejected_entry_contract_or_lot_value": 0,
        "rejected_lot_size_changed_during_contract": 0,
        "trades_completed": 0,
    }

    normalized_pairs = sorted({
        tuple(sorted((str(a).upper().strip(), str(b).upper().strip())))
        for a, b in candidate_pairs
        if str(a).upper().strip() != str(b).upper().strip()
    })
    audit["candidate_pairs_received"] = len(normalized_pairs)

    for t1, t2 in normalized_pairs:
        if t1 not in prices.columns or t2 not in prices.columns:
            continue
        last_exit = None

        # Vectorized walk-forward OLS Z-scores: one expanding fit per date,
        # with no future rows used. Expensive PairAnalyzer cointegration and
        # quality filters run only on dates where |Z| reaches the entry threshold.
        z_series = _scanner_residual_zscore_series(
            prices, t1, t2, analyzer.zscore_window
        )
        for signal_date, precheck_z in z_series.dropna().items():
            signal_date = pd.Timestamp(signal_date).normalize()
            if abs(float(precheck_z)) < ZSCORE_ENTRY:
                continue
            signal_i = prices.index.get_loc(signal_date)
            if not isinstance(signal_i, (int, np.integer)):
                continue
            if signal_i + 1 >= len(prices):
                continue
            if last_exit is not None and signal_date <= last_exit:
                continue
            audit["historical_signals_pre_screen"] += 1

            # Apply the cheap historical return-correlation and beta gates first.
            # This avoids thousands of unnecessary Engle-Granger cointegration fits.
            history = prices.iloc[:signal_i + 1]
            if not _passes_fast_pair_gates(history, t1, t2, analyzer):
                audit["fast_historical_gate_rejected"] += 1
                continue

            # Re-run the actual scanner's complete filters on this historical
            # date; analyze_pair truncates every input at signal_i (no future data).
            result, stage = analyzer.analyze_pair(
                t1, t2, prices, volume_data,
                date_idx=signal_i, oi_data=oi_data
            )
            if result is None or result.get("Entry_Status") != "✅ ENTRY":
                audit["rejected_pair_analyzer"] += 1
                continue
            zscore = float(result["Z_Score"])
            if not np.isfinite(zscore) or abs(zscore) < ZSCORE_ENTRY:
                audit["rejected_pair_analyzer"] += 1
                continue
            audit["historical_signals_passed_pair_analyzer"] += 1

            entry_date = pd.Timestamp(prices.index[signal_i + 1]).normalize()
            expiries1 = expiries_by_symbol.get(t1, set())
            expiries2 = expiries_by_symbol.get(t2, set())
            common_expiries = sorted(
                expiry for expiry in (expiries1 & expiries2)
                if expiry >= entry_date
                and (t1, expiry) in by_key
                and (t2, expiry) in by_key
                and entry_date in by_key[(t1, expiry)].index
                and entry_date in by_key[(t2, expiry)].index
            )
            if not common_expiries:
                audit["rejected_entry_contract_or_lot_value"] += 1
                continue

            expiry = common_expiries[0]
            g1, g2 = by_key[(t1, expiry)], by_key[(t2, expiry)]
            e1, e2 = g1.loc[entry_date], g2.loc[entry_date]
            lot1_raw, lot2_raw = float(e1["LotSize"]), float(e2["LotSize"])
            lot1, lot2 = int(round(lot1_raw)), int(round(lot2_raw))
            entry_price1, entry_price2 = float(e1["Close"]), float(e2["Close"])
            if (
                lot1 <= 0 or lot2 <= 0
                or not np.isclose(lot1_raw, lot1) or not np.isclose(lot2_raw, lot2)
                or entry_price1 <= 0 or entry_price2 <= 0
            ):
                audit["rejected_entry_contract_or_lot_value"] += 1
                continue

            # Apply the scanner's one-lot value-difference rule on the actual
            # historical entry date, using the exact selected expiry contracts.
            one_lot_value1 = entry_price1 * lot1
            one_lot_value2 = entry_price2 * lot2
            if abs(one_lot_value1 - one_lot_value2) > float(max_one_lot_value_difference):
                audit["rejected_entry_contract_or_lot_value"] += 1
                continue

            action1, action2 = result["Action1"], result["Action2"]
            if (action1, action2) == ("SELL", "BUY"):
                sign1, sign2 = -1, 1
                direction = "SELL_T1_BUY_T2"
            elif (action1, action2) == ("BUY", "SELL"):
                sign1, sign2 = 1, -1
                direction = "BUY_T1_SELL_T2"
            else:
                audit["rejected_pair_analyzer"] += 1
                continue

            common_dates = sorted(set(g1.index).intersection(g2.index))
            marks = [day for day in common_dates if entry_date <= day <= expiry]
            daily_marks = []
            lot_size_changed = False
            for day in marks:
                row1, row2 = g1.loc[day], g2.loc[day]
                day_lot1, day_lot2 = float(row1["LotSize"]), float(row2["LotSize"])
                # Fail closed if exchange contract lot size changes during the
                # same expiry series; silently using stale quantity is unsafe.
                if not np.isclose(day_lot1, lot1) or not np.isclose(day_lot2, lot2):
                    lot_size_changed = True
                    break
                mark1, mark2 = float(row1["Close"]), float(row2["Close"])
                if not np.isfinite(mark1) or not np.isfinite(mark2) or mark1 <= 0 or mark2 <= 0:
                    continue
                combined_pnl = (
                    sign1 * (mark1 - entry_price1) * lot1
                    + sign2 * (mark2 - entry_price2) * lot2
                )
                daily_marks.append((day, float(combined_pnl), mark1, mark2))

            if lot_size_changed:
                audit["rejected_lot_size_changed_during_contract"] += 1
                continue
            if not daily_marks:
                audit["rejected_entry_contract_or_lot_value"] += 1
                continue

            # Last paired quote at or before expiry is the only exit.
            exit_date, final_pnl, exit_price1, exit_price2 = daily_marks[-1]
            mfe_day, mfe_pnl, _, _ = max(daily_marks, key=lambda row: row[1])
            mae_day, mae_pnl, _, _ = min(daily_marks, key=lambda row: row[1])

            trade_id = len(trades) + 1
            previous_mark_pnl = 0.0
            for day_number, (mark_day, mark_pnl, mark1, mark2) in enumerate(daily_marks, start=1):
                daily_trade_rows.append({
                    "Trade_ID": trade_id,
                    "Ticker1": t1,
                    "Ticker2": t2,
                    "SignalDate": signal_date.date().isoformat(),
                    "EntryDate": entry_date.date().isoformat(),
                    "ContractExpiry": expiry.date().isoformat(),
                    "TradeDate": mark_day.date().isoformat(),
                    "Day_Number_From_Entry": day_number,
                    "Days_From_Entry_Calendar": int((mark_day - entry_date).days),
                    "Action1": action1,
                    "Action2": action2,
                    "LotSize1": lot1,
                    "LotSize2": lot2,
                    "FuturesClose1": mark1,
                    "FuturesClose2": mark2,
                    "Combined_PnL_From_Entry_INR": round(mark_pnl, 2),
                    "Change_From_Previous_Trading_Day_INR": round(mark_pnl - previous_mark_pnl, 2),
                    "Is_Entry_Day": bool(day_number == 1),
                    "Is_Last_Common_Quote": bool(mark_day == exit_date),
                })
                previous_mark_pnl = mark_pnl

            trades.append({
                "Trade_ID": trade_id,
                "Ticker1": t1,
                "Ticker2": t2,
                "SignalDate": signal_date.date().isoformat(),
                "EntryDate": entry_date.date().isoformat(),
                "ExitDate": exit_date.date().isoformat(),
                "ContractExpiry": expiry.date().isoformat(),
                "Direction": direction,
                "Entry_Z": round(zscore, 6),
                "Action1": action1,
                "Action2": action2,
                "LotSize1": lot1,
                "LotSize2": lot2,
                "OneLotValue1_INR": round(one_lot_value1, 2),
                "OneLotValue2_INR": round(one_lot_value2, 2),
                "OneLotValueDifference_INR": round(abs(one_lot_value1 - one_lot_value2), 2),
                "EntryPrice1": entry_price1,
                "EntryPrice2": entry_price2,
                "ExitPrice1": exit_price1,
                "ExitPrice2": exit_price2,
                "MFE_Max_Profit_INR": round(mfe_pnl, 2),
                "MFE_Date": mfe_day.date().isoformat(),
                "MAE_Worst_Combined_PnL_INR": round(mae_pnl, 2),
                "MAE_Date": mae_day.date().isoformat(),
                "Final_Expiry_PnL_INR": round(final_pnl, 2),
                "Gross_PnL_INR": round(final_pnl, 2),
                "Entry_Cost_INR": 0.0,
                "Exit_Cost_INR": 0.0,
                "Net_PnL_INR": round(final_pnl, 2),
                "Holding_Trading_Days": len(daily_marks),
                "Exit_Reason": "EXPIRY_LAST_COMMON_QUOTE",
                "Rollover": "NO",
            })
            audit["trades_completed"] += 1
            last_exit = exit_date

    trades_df = pd.DataFrame(trades)
    trades_path = os.path.join(output_dir, "expiry_contract_pnl_trades.csv")
    daily_path = os.path.join(output_dir, "daily_trade_pnl.csv")
    summary_path = os.path.join(output_dir, "expiry_contract_pnl_summary.csv")
    audit_path = os.path.join(output_dir, "expiry_contract_backtest_audit.csv")
    daily_columns = [
        "Trade_ID", "Ticker1", "Ticker2", "SignalDate", "EntryDate",
        "ContractExpiry", "TradeDate", "Day_Number_From_Entry",
        "Days_From_Entry_Calendar", "Action1", "Action2", "LotSize1",
        "LotSize2", "FuturesClose1", "FuturesClose2",
        "Combined_PnL_From_Entry_INR", "Change_From_Previous_Trading_Day_INR",
        "Is_Entry_Day", "Is_Last_Common_Quote",
    ]
    trades_df.to_csv(trades_path, index=False)
    pd.DataFrame(daily_trade_rows, columns=daily_columns).to_csv(daily_path, index=False)
    audit["daily_trade_mark_rows"] = len(daily_trade_rows)
    pd.DataFrame([audit]).to_csv(audit_path, index=False)

    universe_note = (
        "LIMITATION: historical signals and PairAnalyzer filters are walk-forward, "
        "but candidate pair discovery still starts from the current scan's active "
        "F&O symbols and current sector/correlation candidate set. This is not a "
        "fully survivorship-bias-free historical universe test."
    )
    if trades_df.empty:
        summary = pd.DataFrame([{
            "Trades": 0,
            "Note": "No eligible same-expiry contract pairs/signals.",
            "Exit_Rule": "Last common quote on/before exact contract expiry",
            "Stop_Loss": "OFF",
            "Profit_Target": "OFF",
            "Costs_Included": "NO",
            "Historical_Universe_Limitation": universe_note,
        }])
    else:
        pnl = trades_df["Final_Expiry_PnL_INR"].astype(float)
        winners, losers = pnl[pnl > 0], pnl[pnl < 0]
        gross_profit = float(winners.sum())
        gross_loss = abs(float(losers.sum()))
        summary = pd.DataFrame([{
            "Trades": len(trades_df),
            "Winning_Trades": int((pnl > 0).sum()),
            "Losing_Trades": int((pnl < 0).sum()),
            "Breakeven_Trades": int((pnl == 0).sum()),
            "Win_Rate_Pct": round(float((pnl > 0).mean() * 100), 2),
            "Final_Expiry_PnL_INR": round(float(pnl.sum()), 2),
            "Average_Expiry_PnL_INR": round(float(pnl.mean()), 2),
            "Median_Expiry_PnL_INR": round(float(pnl.median()), 2),
            "Profit_Factor": round(gross_profit / gross_loss, 3) if gross_loss else np.inf,
            "Average_MFE_INR": round(float(trades_df["MFE_Max_Profit_INR"].mean()), 2),
            "Average_MAE_INR": round(float(trades_df["MAE_Worst_Combined_PnL_INR"].mean()), 2),
            "Largest_MFE_INR": round(float(trades_df["MFE_Max_Profit_INR"].max()), 2),
            "Worst_MAE_INR": round(float(trades_df["MAE_Worst_Combined_PnL_INR"].min()), 2),
            "Average_Holding_Trading_Days": round(float(trades_df["Holding_Trading_Days"].mean()), 2),
            "Stop_Loss_Trades": 0,
            "Profit_Target_Trades": 0,
            "Expiry_Exit_Trades": len(trades_df),
            "Exit_Rule": "Last common quote on/before exact contract expiry",
            "Rollover": "NO",
            "Costs_Included": "NO (excluded consistently)",
            "Historical_Universe_Limitation": universe_note,
        }])
    summary.to_csv(summary_path, index=False)

    print("Expiry-only walk-forward pair backtest complete: SL OFF; target OFF; exact contracts; no rollover.", flush=True)
    print(summary.to_string(index=False), flush=True)
    print(f"Audit: {audit_path}", flush=True)
    print(f"Saved {trades_path}, {daily_path}, and {summary_path}", flush=True)
    return trades_df, summary
