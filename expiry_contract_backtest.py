"""Expiry-aware one-lot pair P&L backtest using exact NSE STF contracts.

Signals are generated from the adjusted continuous series, but execution P&L
uses the same explicit Symbol + ExpiryDate contract for both legs throughout
the trade. No contract roll is permitted.
"""
from __future__ import annotations
import os
import pandas as pd
import numpy as np


def backtest_expiry_pairs(adjusted_prices, contract_history, qualified_pairs,
                          output_dir="output", stop_loss=10000.0,
                          profit_target=25000.0, cost_rate_per_side=0.00112):
    os.makedirs(output_dir, exist_ok=True)
    required = {"TradeDate", "ExpiryDate", "Symbol", "Close", "LotSize"}
    missing = required - set(contract_history.columns)
    if missing:
        raise ValueError(f"Raw contract history missing columns: {sorted(missing)}")
    raw = contract_history.copy()
    raw["TradeDate"] = pd.to_datetime(raw["TradeDate"]).dt.normalize()
    raw["ExpiryDate"] = pd.to_datetime(raw["ExpiryDate"]).dt.normalize()
    raw["Symbol"] = raw["Symbol"].astype(str).str.upper()
    raw["Close"] = pd.to_numeric(raw["Close"], errors="coerce")
    raw["LotSize"] = pd.to_numeric(raw["LotSize"], errors="coerce")
    raw = raw.dropna(subset=["TradeDate", "ExpiryDate", "Close", "LotSize"])
    raw = raw[(raw["Close"] > 0) & (raw["LotSize"] > 0)]
    raw = raw.drop_duplicates(["TradeDate", "Symbol", "ExpiryDate"], keep="last")
    by_key = {(sym, exp): g.set_index("TradeDate").sort_index()
              for (sym, exp), g in raw.groupby(["Symbol", "ExpiryDate"])}
    trades = []

    for t1, t2 in qualified_pairs:
        if t1 not in adjusted_prices or t2 not in adjusted_prices:
            continue
        frame = adjusted_prices[[t1, t2]].dropna().sort_index()
        if len(frame) < 31:
            continue
        ratio = frame[t1] / frame[t2]
        z = (ratio - ratio.rolling(30, min_periods=30).mean()) / ratio.rolling(30, min_periods=30).std(ddof=1).replace(0, np.nan)
        prev = z.shift(1)
        signals = np.flatnonzero((((z >= 2) & (prev < 2)) | ((z <= -2) & (prev > -2))).fillna(False).to_numpy())
        last_exit = pd.Timestamp.min
        for sig_i in signals:
            signal_date = pd.Timestamp(frame.index[sig_i]).normalize()
            if signal_date <= last_exit or sig_i + 1 >= len(frame):
                continue
            entry_date = pd.Timestamp(frame.index[sig_i + 1]).normalize()
            # Select the nearest common expiry with both exact contracts quoted at entry.
            expiries1 = {e for (s, e), g in by_key.items() if s == t1 and entry_date in g.index}
            expiries2 = {e for (s, e), g in by_key.items() if s == t2 and entry_date in g.index}
            common = sorted(e for e in expiries1 & expiries2 if e >= entry_date)
            if not common:
                continue
            expiry = common[0]
            g1, g2 = by_key[(t1, expiry)], by_key[(t2, expiry)]
            if entry_date not in g1.index or entry_date not in g2.index:
                continue
            e1, e2 = g1.loc[entry_date], g2.loc[entry_date]
            q1, q2 = int(round(float(e1["LotSize"]))), int(round(float(e2["LotSize"])))
            p1, p2 = float(e1["Close"]), float(e2["Close"])
            high = float(z.iloc[sig_i]) >= 2
            s1, s2 = (-1, 1) if high else (1, -1)
            entry_cost = (p1*q1 + p2*q2) * cost_rate_per_side
            common_dates = sorted(set(g1.index) & set(g2.index))
            marks = [d for d in common_dates if entry_date <= d <= expiry]
            if not marks:
                continue
            exit_date, reason = marks[-1], "EXPIRY"
            for d in marks:
                m1, m2 = float(g1.loc[d, "Close"]), float(g2.loc[d, "Close"])
                gross_now = s1*(m1-p1)*q1 + s2*(m2-p2)*q2
                exit_cost_now = (m1*q1 + m2*q2) * cost_rate_per_side
                net_now = gross_now - entry_cost - exit_cost_now
                if net_now <= -abs(stop_loss):
                    exit_date, reason = d, "STOP_LOSS"
                    break
                if net_now >= abs(profit_target):
                    exit_date, reason = d, "PROFIT_TARGET"
                    break
            x1, x2 = float(g1.loc[exit_date, "Close"]), float(g2.loc[exit_date, "Close"])
            gross = s1*(x1-p1)*q1 + s2*(x2-p2)*q2
            exit_cost = (x1*q1 + x2*q2) * cost_rate_per_side
            net = gross - entry_cost - exit_cost
            trades.append({
                "Ticker1":t1, "Ticker2":t2, "SignalDate":signal_date.date().isoformat(),
                "EntryDate":entry_date.date().isoformat(), "ExitDate":exit_date.date().isoformat(),
                "ContractExpiry":expiry.date().isoformat(), "Direction":"RATIO_HIGH" if high else "RATIO_LOW",
                "Entry_Z":float(z.iloc[sig_i]), "LotSize1":q1, "LotSize2":q2,
                "EntryPrice1":p1, "EntryPrice2":p2, "ExitPrice1":x1, "ExitPrice2":x2,
                "Gross_PnL_INR":round(gross,2), "Entry_Cost_INR":round(entry_cost,2),
                "Exit_Cost_INR":round(exit_cost,2), "Net_PnL_INR":round(net,2),
                "Holding_Trading_Days":len([d for d in marks if d <= exit_date]),
                "Exit_Reason":reason, "Rollover":"NO"
            })
            last_exit = exit_date

    trades_df = pd.DataFrame(trades)
    trades_path = os.path.join(output_dir, "expiry_contract_pnl_trades.csv")
    summary_path = os.path.join(output_dir, "expiry_contract_pnl_summary.csv")
    trades_df.to_csv(trades_path, index=False)
    if trades_df.empty:
        summary = pd.DataFrame([{"Trades":0,"Note":"No eligible same-expiry contract pairs/signals."}])
    else:
        p = trades_df["Net_PnL_INR"].astype(float)
        wins, losses = p[p > 0], p[p < 0]
        gross_profit, gross_loss = float(wins.sum()), abs(float(losses.sum()))
        summary = pd.DataFrame([{
            "Trades":len(trades_df), "Winning_Trades":int((p>0).sum()),
            "Losing_Trades":int((p<0).sum()), "Win_Rate_Pct":round(float((p>0).mean()*100),2),
            "Gross_PnL_INR":round(float(trades_df["Gross_PnL_INR"].sum()),2),
            "Estimated_Costs_INR":round(float((trades_df["Entry_Cost_INR"]+trades_df["Exit_Cost_INR"]).sum()),2),
            "Net_PnL_INR":round(float(p.sum()),2), "Average_Net_PnL_INR":round(float(p.mean()),2),
            "Profit_Factor":round(gross_profit/gross_loss,3) if gross_loss else np.inf,
            "Stop_Loss_Trades":int((trades_df["Exit_Reason"]=="STOP_LOSS").sum()),
            "Profit_Target_Trades":int((trades_df["Exit_Reason"]=="PROFIT_TARGET").sum()),
            "Expiry_Exit_Trades":int((trades_df["Exit_Reason"]=="EXPIRY").sum()),
            "Rollover":"NO", "Stop_Loss_INR":abs(stop_loss), "Profit_Target_INR":abs(profit_target),
            "Cost_Assumption_Per_Side":cost_rate_per_side
        }])
    summary.to_csv(summary_path, index=False)
    print("Expiry-contract P&L backtest complete: exact contracts only; no rollover.", flush=True)
    print(summary.to_string(index=False), flush=True)
    print(f"Saved {trades_path} and {summary_path}", flush=True)
    return trades_df, summary
