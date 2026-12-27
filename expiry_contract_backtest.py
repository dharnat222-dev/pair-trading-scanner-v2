"""Expiry-aware pair P&L research using exact NSE stock-futures contracts.

Entry signals use the adjusted continuous series. Execution P&L uses the same
explicit Symbol + ExpiryDate contract for both legs throughout each trade.
No rollover, stop-loss, or profit-target exit is permitted in this experiment.

MFE/MAE are calculated from the combined two-leg daily mark-to-market P&L:
    MFE = maximum combined P&L observed from entry through expiry
    MAE = minimum combined P&L observed from entry through expiry
The final P&L is marked on the last common trading date on/before contract
expiry. Transaction costs remain excluded, consistent with the preceding run.
"""
from __future__ import annotations

import os
import pandas as pd
import numpy as np


def backtest_expiry_pairs(adjusted_prices, contract_history, qualified_pairs,
                          output_dir="output"):
    os.makedirs(output_dir, exist_ok=True)
    required = {"TradeDate", "ExpiryDate", "Symbol", "Close", "LotSize"}
    missing = required - set(contract_history.columns)
    if missing:
        raise ValueError(f"Raw contract history missing columns: {sorted(missing)}")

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
        (sym, exp): group.set_index("TradeDate").sort_index()
        for (sym, exp), group in raw.groupby(["Symbol", "ExpiryDate"])
    }
    expiries_by_symbol = {}
    for sym, expiry in by_key:
        expiries_by_symbol.setdefault(sym, set()).add(expiry)

    trades = []

    for t1, t2 in qualified_pairs:
        t1, t2 = str(t1).upper(), str(t2).upper()
        if t1 not in adjusted_prices.columns or t2 not in adjusted_prices.columns:
            continue

        frame = adjusted_prices[[t1, t2]].dropna().sort_index()
        if len(frame) < 31:
            continue

        ratio = frame[t1] / frame[t2]
        rolling_mean = ratio.rolling(30, min_periods=30).mean()
        rolling_std = ratio.rolling(30, min_periods=30).std(ddof=1).replace(0, np.nan)
        z = (ratio - rolling_mean) / rolling_std
        prev_z = z.shift(1)
        crossed = (((z >= 2) & (prev_z < 2)) | ((z <= -2) & (prev_z > -2))).fillna(False)
        signal_indices = np.flatnonzero(crossed.to_numpy())

        last_exit = None
        for signal_i in signal_indices:
            signal_date = pd.Timestamp(frame.index[signal_i]).normalize()
            if last_exit is not None and signal_date <= last_exit:
                continue
            if signal_i + 1 >= len(frame):
                continue

            entry_date = pd.Timestamp(frame.index[signal_i + 1]).normalize()
            expiries1 = expiries_by_symbol.get(t1, set())
            expiries2 = expiries_by_symbol.get(t2, set())
            common_expiries = sorted(
                expiry for expiry in (expiries1 & expiries2)
                if expiry >= entry_date
                and entry_date in by_key[(t1, expiry)].index
                and entry_date in by_key[(t2, expiry)].index
            )
            if not common_expiries:
                continue

            expiry = common_expiries[0]
            g1, g2 = by_key[(t1, expiry)], by_key[(t2, expiry)]
            e1, e2 = g1.loc[entry_date], g2.loc[entry_date]
            lot1 = int(round(float(e1["LotSize"])))
            lot2 = int(round(float(e2["LotSize"])))
            entry_price1 = float(e1["Close"])
            entry_price2 = float(e2["Close"])
            if lot1 <= 0 or lot2 <= 0 or entry_price1 <= 0 or entry_price2 <= 0:
                continue

            ratio_high = float(z.iloc[signal_i]) >= 2
            # High ratio: short leg 1, long leg 2. Low ratio: long leg 1, short leg 2.
            sign1, sign2 = (-1, 1) if ratio_high else (1, -1)

            common_dates = sorted(set(g1.index).intersection(g2.index))
            marks = [day for day in common_dates if entry_date <= day <= expiry]
            if not marks:
                continue

            daily_marks = []
            for day in marks:
                mark1 = float(g1.at[day, "Close"])
                mark2 = float(g2.at[day, "Close"])
                if not np.isfinite(mark1) or not np.isfinite(mark2) or mark1 <= 0 or mark2 <= 0:
                    continue
                combined_pnl = (
                    sign1 * (mark1 - entry_price1) * lot1
                    + sign2 * (mark2 - entry_price2) * lot2
                )
                daily_marks.append((day, float(combined_pnl), mark1, mark2))

            if not daily_marks:
                continue

            # No discretionary exit: close on the last available paired quote
            # for these exact contracts on/before their listed expiry.
            exit_date, final_pnl, exit_price1, exit_price2 = daily_marks[-1]
            mfe_day, mfe_pnl, _, _ = max(daily_marks, key=lambda row: row[1])
            mae_day, mae_pnl, _, _ = min(daily_marks, key=lambda row: row[1])

            trades.append({
                "Ticker1": t1,
                "Ticker2": t2,
                "SignalDate": signal_date.date().isoformat(),
                "EntryDate": entry_date.date().isoformat(),
                "ExitDate": exit_date.date().isoformat(),
                "ContractExpiry": expiry.date().isoformat(),
                "Direction": "RATIO_HIGH" if ratio_high else "RATIO_LOW",
                "Entry_Z": float(z.iloc[signal_i]),
                "LotSize1": lot1,
                "LotSize2": lot2,
                "EntryPrice1": entry_price1,
                "EntryPrice2": entry_price2,
                "ExitPrice1": exit_price1,
                "ExitPrice2": exit_price2,
                "MFE_Max_Profit_INR": round(mfe_pnl, 2),
                "MFE_Date": mfe_day.date().isoformat(),
                "MAE_Max_Loss_INR": round(mae_pnl, 2),
                "MAE_Date": mae_day.date().isoformat(),
                "Final_Expiry_PnL_INR": round(final_pnl, 2),
                "Gross_PnL_INR": round(final_pnl, 2),
                "Entry_Cost_INR": 0.0,
                "Exit_Cost_INR": 0.0,
                "Net_PnL_INR": round(final_pnl, 2),
                "Holding_Trading_Days": len(daily_marks),
                "Exit_Reason": "EXPIRY",
                "Rollover": "NO",
            })
            last_exit = exit_date

    trades_df = pd.DataFrame(trades)
    trades_path = os.path.join(output_dir, "expiry_contract_pnl_trades.csv")
    summary_path = os.path.join(output_dir, "expiry_contract_pnl_summary.csv")
    trades_df.to_csv(trades_path, index=False)

    if trades_df.empty:
        summary = pd.DataFrame([{
            "Trades": 0,
            "Note": "No eligible same-expiry contract pairs/signals.",
            "Exit_Rule": "Last common quote on/before exact contract expiry",
            "Stop_Loss": "OFF",
            "Profit_Target": "OFF",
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
            "Average_MAE_INR": round(float(trades_df["MAE_Max_Loss_INR"].mean()), 2),
            "Largest_MFE_INR": round(float(trades_df["MFE_Max_Profit_INR"].max()), 2),
            "Worst_MAE_INR": round(float(trades_df["MAE_Max_Loss_INR"].min()), 2),
            "Average_Holding_Trading_Days": round(float(trades_df["Holding_Trading_Days"].mean()), 2),
            "Stop_Loss_Trades": 0,
            "Profit_Target_Trades": 0,
            "Expiry_Exit_Trades": len(trades_df),
            "Exit_Rule": "Last common quote on/before exact contract expiry",
            "Rollover": "NO",
            "Costs_Included": "NO (excluded consistently)",
        }])

    summary.to_csv(summary_path, index=False)
    print("Expiry-only pair P&L backtest complete: SL OFF; target OFF; exact contracts; no rollover.", flush=True)
    print(summary.to_string(index=False), flush=True)
    print(f"Saved {trades_path} and {summary_path}", flush=True)
    return trades_df, summary
