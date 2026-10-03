"""
Trade Log Analyzer - V18.0 (PRODUCTION VERSION)
===============================================================================
- Exit Reason performance with detailed debug
- Sector performance (both legs)
- Z-Score range performance (with edge case fix)
- Best/Worst pairs
- Holding days analysis
- Risk-Adjusted Metrics (Profit Factor, Sharpe, Max Drawdown)
- Win/Loss Patterns
- Monthly Performance
- Excel Export
- Recommendations
===============================================================================
"""

import pandas as pd
import numpy as np
import os

# ==================== SECTOR MAP ====================
try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return None

# ==================== REQUIRED COLUMNS ====================
REQUIRED_COLUMNS = [
    'pnl', 'exit_reason', 'entry_z', 'exit_z',
    'holding_days', 'ticker1', 'ticker2'
]

# ==================== LOAD TRADE LOG ====================
def load_trade_log(filepath="output/trade_log.xlsx"):
    if not os.path.exists(filepath):
        print(f"❌ {filepath} not found. Run backtest first.")
        return None

    df = pd.read_excel(filepath)

    if df.empty:
        print("❌ Trade log is empty. No trades to analyze.")
        return None

    print(f"✅ Loaded {len(df)} trades")
    return df


def validate_columns(df, required_cols):
    """Check if all required columns exist in dataframe"""
    missing = [col for col in required_cols if col not in df.columns]
    if missing:
        print(f"❌ Missing required columns: {missing}")
        print(f"   Available columns: {list(df.columns)}")
        return False
    return True


# ==================== EXIT REASON ANALYSIS (REFACTORED) ====================
def debug_exit_reason(df, reason_name, detailed=False):
    """Generic function to debug any exit reason - avoids code duplication"""
    subset = df[df['exit_reason'] == reason_name]
    if subset.empty:
        return None

    print(f"\n📊 {reason_name} Trades: {len(subset)}")
    print(f"  Avg PnL: {subset['pnl'].mean():.2f}%")
    print(f"  Avg Entry Z: {subset['entry_z'].mean():.2f}")
    print(f"  Avg Exit Z: {subset['exit_z'].mean():.2f}")
    print(f"  Avg Holding Days: {subset['holding_days'].mean():.1f}")

    if detailed:
        print(f"  Min PnL: {subset['pnl'].min():.2f}%")
        print(f"  Max PnL: {subset['pnl'].max():.2f}%")
        pos_pct = len(subset[subset['pnl'] > 0]) / len(subset) * 100
        print(f"  % Positive: {pos_pct:.1f}%")

        print(f"\n📋 First 10 {reason_name} Trades:")
        cols = ['entry_z', 'exit_z', 'pnl', 'holding_days']
        print(subset[cols].head(10).to_string(index=False))

    return subset


def analyze_exit_reasons(df):
    print("\n" + "=" * 60)
    print("📊 EXIT REASON ANALYSIS")
    print("=" * 60)

    exit_stats = df.groupby('exit_reason').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    exit_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    exit_stats = exit_stats.sort_values('Trades', ascending=False)

    print(exit_stats.to_string())

    # Debug each exit reason dynamically (no hardcoding needed)
    unique_reasons = df['exit_reason'].unique()

    for reason in unique_reasons:
        is_stop_loss = (reason == 'STOP_LOSS')
        debug_exit_reason(df, reason, detailed=is_stop_loss)

    return exit_stats


# ==================== SECTOR PERFORMANCE (IMPROVED) ====================
def analyze_sector_performance(df):
    print("\n" + "=" * 60)
    print("📊 SECTOR PERFORMANCE")
    print("=" * 60)

    df['sector1'] = df['ticker1'].apply(lambda x: get_sector(x + ".NS"))
    df['sector2'] = df['ticker2'].apply(lambda x: get_sector(x + ".NS"))

    df_sector = df[(df['sector1'].notna()) & (df['sector2'].notna())].copy()

    if df_sector.empty:
        print("⚠️ No sector data available")
        return None

    # Create combined sector-pair label (captures cross-sector pairs too)
    df_sector['sector_pair'] = df_sector.apply(
        lambda row: f"{row['sector1']} ↔ {row['sector2']}"
        if row['sector1'] != row['sector2']
        else f"{row['sector1']} (Same Sector)",
        axis=1
    )

    sector_stats = df_sector.groupby('sector_pair').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    sector_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    sector_stats = sector_stats.sort_values('Total_PnL', ascending=False)

    print(sector_stats.to_string())

    # Also show individual sector breakdown
    print("\n📊 INDIVIDUAL SECTOR BREAKDOWN (Ticker1):")
    single_sector_stats = df_sector.groupby('sector1').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    single_sector_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    single_sector_stats = single_sector_stats.sort_values('Total_PnL', ascending=False)
    print(single_sector_stats.to_string())

    return sector_stats


# ==================== Z-SCORE RANGES (FIXED EDGE CASE) ====================
def analyze_zscore_ranges(df):
    print("\n" + "=" * 60)
    print("📊 Z-SCORE RANGE PERFORMANCE (DETAILED)")
    print("=" * 60)

    def get_z_range(z):
        abs_z = abs(z)
        if abs_z < 2.0:
            return "⚠️ Below 2.0 (Check Entry Logic)"
        elif abs_z < 3.0:
            return "2.0-3.0"
        elif abs_z < 3.2:
            return "3.0-3.2"
        elif abs_z < 3.5:
            return "3.2-3.5"
        elif abs_z < 4.0:
            return "3.5-4.0"
        else:
            return "4.0+"

    df['z_range'] = df['entry_z'].apply(get_z_range)

    z_stats = df.groupby('z_range').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    z_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    z_stats = z_stats.sort_values('Trades', ascending=False)

    print(z_stats.to_string())

    # Warn if trades found below Z=2.0 (shouldn't happen in proper backtest)
    if "⚠️ Below 2.0 (Check Entry Logic)" in z_stats.index:
        count = z_stats.loc["⚠️ Below 2.0 (Check Entry Logic)", 'Trades']
        print(f"\n⚠️ WARNING: {count} trades found with entry_z < 2.0!")
        print("   This suggests entry logic may not be filtering correctly.")

    if not z_stats.empty:
        # Only consider valid ranges (exclude warning range) for best Z calc
        valid_stats = z_stats[~z_stats.index.str.contains("⚠️", na=False)]
        if not valid_stats.empty:
            best_z = valid_stats['Avg_PnL'].idxmax()
            best = valid_stats.loc[best_z]
            print(f"\n🏆 Best Z-Score Range: {best_z} (Avg PnL: {best['Avg_PnL']:.2f}%)")

    return z_stats


# ==================== TOP/BOTTOM PAIRS ====================
def analyze_top_pairs(df, top_n=10):
    print("\n" + "=" * 60)
    print("📊 TOP & BOTTOM PAIRS")
    print("=" * 60)

    pair_stats = df.groupby(['ticker1', 'ticker2']).agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    pair_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    pair_stats = pair_stats.sort_values('Total_PnL', ascending=False)

    actual_n = min(top_n, len(pair_stats))

    print(f"\n🏆 TOP {actual_n} PAIRS:")
    print(pair_stats.head(actual_n).to_string())

    print(f"\n⚠️ BOTTOM {actual_n} PAIRS:")
    print(pair_stats.tail(actual_n).to_string())

    return pair_stats


# ==================== HOLDING DAYS (FIXED EDGE CASE) ====================
def analyze_holding_days(df):
    print("\n" + "=" * 60)
    print("📊 HOLDING DAYS ANALYSIS")
    print("=" * 60)

    def get_holding_range(days):
        if days <= 2:
            return "0-2"
        elif days <= 4:
            return "3-4"
        elif days <= 6:
            return "5-6"
        elif days <= 8:
            return "7-8"
        elif days <= 10:
            return "9-10"
        else:
            return "10+"

    df['holding_range'] = df['holding_days'].apply(get_holding_range)

    holding_stats = df.groupby('holding_range').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    holding_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']

    print(holding_stats.to_string())

    return holding_stats


# ==================== WIN/LOSS PATTERNS ====================
def analyze_win_loss_patterns(df):
    print("\n" + "=" * 60)
    print("📊 WIN/LOSS PATTERNS")
    print("=" * 60)

    df['result'] = df['pnl'].apply(
        lambda x: 'WIN' if x > 0 else ('LOSS' if x < 0 else 'BREAK-EVEN')
    )

    win_loss_stats = df.groupby('result').agg({
        'pnl': ['count', 'mean'],
        'entry_z': 'mean',
        'exit_z': 'mean',
        'holding_days': 'mean'
    }).round(2)
    win_loss_stats.columns = ['Trades', 'Avg_PnL', 'Avg_Entry_Z', 'Avg_Exit_Z', 'Avg_Holding']

    print(win_loss_stats.to_string())

    return win_loss_stats


# ==================== RISK-ADJUSTED METRICS (NEW) ====================
def calculate_risk_metrics(df):
    print("\n" + "=" * 60)
    print("📊 RISK-ADJUSTED METRICS")
    print("=" * 60)

    gross_profit = df[df['pnl'] > 0]['pnl'].sum()
    gross_loss = abs(df[df['pnl'] < 0]['pnl'].sum())

    profit_factor = gross_profit / gross_loss if gross_loss != 0 else float('inf')

    pnl_std = df['pnl'].std()
    sharpe = df['pnl'].mean() / pnl_std if pnl_std != 0 and not np.isnan(pnl_std) else 0

    # Max consecutive losses
    df_sorted = df.copy()
    df_sorted['is_loss'] = df_sorted['pnl'] < 0
    df_sorted['streak_group'] = (df_sorted['is_loss'] != df_sorted['is_loss'].shift()).cumsum()
    df_sorted['loss_streak'] = df_sorted.groupby('streak_group')['is_loss'].cumsum()
    max_consec_loss = df_sorted[df_sorted['is_loss']]['loss_streak'].max()
    max_consec_loss = int(max_consec_loss) if not pd.isna(max_consec_loss) else 0

    # Max consecutive wins
    df_sorted['is_win'] = df_sorted['pnl'] > 0
    df_sorted['win_streak_group'] = (df_sorted['is_win'] != df_sorted['is_win'].shift()).cumsum()
    df_sorted['win_streak'] = df_sorted.groupby('win_streak_group')['is_win'].cumsum()
    max_consec_win = df_sorted[df_sorted['is_win']]['win_streak'].max()
    max_consec_win = int(max_consec_win) if not pd.isna(max_consec_win) else 0

    print(f"Gross Profit: {gross_profit:.2f}%")
    print(f"Gross Loss: {gross_loss:.2f}%")
    print(f"Profit Factor: {profit_factor:.2f}  {'(Excellent)' if profit_factor > 2 else '(Needs Improvement)' if profit_factor < 1 else '(Acceptable)'}")
    print(f"Sharpe Ratio (per trade): {sharpe:.2f}")
    print(f"Max Consecutive Losses: {max_consec_loss}")
    print(f"Max Consecutive Wins: {max_consec_win}")

    return {
        'profit_factor': profit_factor,
        'sharpe': sharpe,
        'max_consec_loss': max_consec_loss,
        'max_consec_win': max_consec_win
    }


# ==================== MAX DRAWDOWN (NEW) ====================
def calculate_drawdown(df, date_col='exit_date'):
    print("\n" + "=" * 60)
    print("📊 DRAWDOWN ANALYSIS")
    print("=" * 60)

    if date_col not in df.columns:
        print(f"⚠️ No '{date_col}' column found. Skipping drawdown calc.")
        print("   (Add exit_date column to trade log for this analysis)")
        return None

    df_sorted = df.sort_values(date_col).copy()
    df_sorted['cumulative_pnl'] = df_sorted['pnl'].cumsum()
    df_sorted['running_max'] = df_sorted['cumulative_pnl'].cummax()
    df_sorted['drawdown'] = df_sorted['cumulative_pnl'] - df_sorted['running_max']

    max_dd = df_sorted['drawdown'].min()
    max_dd_idx = df_sorted['drawdown'].idxmin()
    max_dd_date = df_sorted.loc[max_dd_idx, date_col]

    final_pnl = df_sorted['cumulative_pnl'].iloc[-1]
    peak_pnl = df_sorted['cumulative_pnl'].max()

    print(f"Peak Cumulative PnL: {peak_pnl:.2f}%")
    print(f"Final Cumulative PnL: {final_pnl:.2f}%")
    print(f"📉 Max Drawdown: {max_dd:.2f}%")
    print(f"   Occurred near: {max_dd_date}")

    return df_sorted


# ==================== MONTHLY PERFORMANCE (NEW) ====================
def analyze_monthly_performance(df, date_col='exit_date'):
    print("\n" + "=" * 60)
    print("📊 MONTHLY PERFORMANCE")
    print("=" * 60)

    if date_col not in df.columns:
        print(f"⚠️ No '{date_col}' column found. Skipping monthly analysis.")
        return None

    df_copy = df.copy()
    df_copy[date_col] = pd.to_datetime(df_copy[date_col], errors='coerce')
    df_copy = df_copy.dropna(subset=[date_col])

    if df_copy.empty:
        print("⚠️ Could not parse dates. Skipping.")
        return None

    df_copy['month'] = df_copy[date_col].dt.to_period('M')

    monthly_stats = df_copy.groupby('month').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    monthly_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']

    print(monthly_stats.to_string())

    # Best and worst month
    if not monthly_stats.empty:
        best_month = monthly_stats['Total_PnL'].idxmax()
        worst_month = monthly_stats['Total_PnL'].idxmin()
        print(f"\n🏆 Best Month: {best_month} (PnL: {monthly_stats.loc[best_month, 'Total_PnL']:.2f}%)")
        print(f"⚠️ Worst Month: {worst_month} (PnL: {monthly_stats.loc[worst_month, 'Total_PnL']:.2f}%)")

    return monthly_stats


# ==================== RECOMMENDATIONS ====================
def generate_recommendations(df, exit_stats, z_stats, risk_metrics):
    print("\n" + "=" * 60)
    print("💡 RECOMMENDATIONS")
    print("=" * 60)

    rec_num = 1

    if exit_stats is not None and not exit_stats.empty:
        worst_exit = exit_stats['Avg_PnL'].idxmin()
        worst = exit_stats.loc[worst_exit]
        print(f"{rec_num}. ⚠️ Worst Exit Reason: '{worst_exit}' (Avg PnL: {worst['Avg_PnL']:.2f}%)")
        if worst_exit == "MAX_HOLDING":
            print("   → Consider reducing MAX_HOLDING_DAYS from 10 to 7 or 5")
        elif worst_exit == "STOP_LOSS":
            print("   → Consider widening Stop Loss to 3.0 standard deviations")
        elif worst_exit == "Z_TO_ZERO":
            print("   → Z_TO_ZERO is working well, keep it")
        rec_num += 1

    if z_stats is not None and not z_stats.empty:
        valid_stats = z_stats[~z_stats.index.str.contains("⚠️", na=False)]
        if not valid_stats.empty:
            best_z = valid_stats['Avg_PnL'].idxmax()
            best = valid_stats.loc[best_z]
            print(f"{rec_num}. 🏆 Best Z-Score Range: '{best_z}' (Avg PnL: {best['Avg_PnL']:.2f}%)")
            if best_z == "4.0+":
                print("   → Consider increasing ZSCORE_ENTRY to 4.0")
            elif best_z == "3.5-4.0":
                print("   → Consider ZSCORE_ENTRY = 3.5")
            elif best_z == "3.0-3.2":
                print("   → Current Z=3.0 is good, keep it")
            elif best_z == "2.0-3.0":
                print("   → Consider lowering ZSCORE_ENTRY to 2.5")
            rec_num += 1

    if risk_metrics is not None:
        pf = risk_metrics['profit_factor']
        print(f"{rec_num}. 📊 Profit Factor: {pf:.2f}")
        if pf < 1:
            print("   → ⚠️ CRITICAL: Strategy is losing money overall. Review entry/exit logic.")
        elif pf < 1.5:
            print("   → Marginal profitability. Consider tightening entry filters.")
        elif pf >= 2:
            print("   → Strong strategy performance. Consider increasing position size.")
        rec_num += 1

        max_loss_streak = risk_metrics['max_consec_loss']
        if max_loss_streak >= 5:
            print(f"{rec_num}. ⚠️ Max Consecutive Losses = {max_loss_streak}")
            print("   → Consider adding a circuit breaker / cooldown after 3-4 consecutive losses")
            rec_num += 1


# ==================== EXCEL EXPORT (NEW) ====================
def export_full_report(df, exit_stats, sector_stats, z_stats,
                        pair_stats, holding_stats, win_loss_stats,
                        output_path="output/analysis_report.xlsx"):
    try:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Raw_Trades', index=False)
            exit_stats.to_excel(writer, sheet_name='Exit_Reasons')

            if sector_stats is not None:
                sector_stats.to_excel(writer, sheet_name='Sector_Performance')

            z_stats.to_excel(writer, sheet_name='ZScore_Ranges')
            pair_stats.to_excel(writer, sheet_name='Pair_Performance')
            holding_stats.to_excel(writer, sheet_name='Holding_Days')
            win_loss_stats.to_excel(writer, sheet_name='Win_Loss_Patterns')

        print(f"\n✅ Full report exported to: {output_path}")
    except Exception as e:
        print(f"\n⚠️ Could not export report: {e}")


# ==================== MAIN ====================
def main():
    print("=" * 80)
    print("🔍 PAIR TRADING TRADE LOG ANALYZER (PRODUCTION VERSION)")
    print("=" * 80)

    df = load_trade_log()
    if df is None:
        return

    # Validate required columns before proceeding
    if not validate_columns(df, REQUIRED_COLUMNS):
        return

    # ===== Basic Stats (with zero-division protection) =====
    print(f"\n📊 Basic Trade Statistics:")
    print(f"   Total Trades: {len(df)}")

    winners = len(df[df['pnl'] > 0])
    losers = len(df[df['pnl'] < 0])
    win_rate = (winners / len(df) * 100) if len(df) > 0 else 0

    print(f"   Winners: {winners}")
    print(f"   Losers: {losers}")
    print(f"   Win Rate: {win_rate:.2f}%")
    print(f"   Total PnL: {df['pnl'].sum():.2f}%")
    print(f"   Avg PnL: {df['pnl'].mean():.2f}%")

    # ===== Run all analyses =====
    exit_stats = analyze_exit_reasons(df)
    sector_stats = analyze_sector_performance(df)
    z_stats = analyze_zscore_ranges(df)
    pair_stats = analyze_top_pairs(df)
    holding_stats = analyze_holding_days(df)
    win_loss_stats = analyze_win_loss_patterns(df)

    # ===== New: Risk Metrics =====
    risk_metrics = calculate_risk_metrics(df)

    # ===== New: Drawdown (only if date column exists) =====
    calculate_drawdown(df, date_col='exit_date')

    # ===== New: Monthly Performance (only if date column exists) =====
    analyze_monthly_performance(df, date_col='exit_date')

    # ===== Recommendations =====
    generate_recommendations(df, exit_stats, z_stats, risk_metrics)

    # ===== Export Report =====
    export_full_report(df, exit_stats, sector_stats, z_stats,
                        pair_stats, holding_stats, win_loss_stats)

    print("\n" + "=" * 80)
    print("✅ ANALYSIS COMPLETE!")
    print("=" * 80)


if __name__ == "__main__":
    main()