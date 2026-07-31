"""
Trade Log Analyzer - V17.2 (DEBUG VERSION)
===============================================================================
- Exit Reason performance with STOP_LOSS debug
- Sector performance
- Z-Score range performance (3.0-3.2, 3.2-3.5, 3.5+)
- Best/Worst pairs
- Holding days analysis
- Recommendations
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

# ==================== LOAD TRADE LOG ====================
def load_trade_log(filepath="output/trade_log.xlsx"):
    if not os.path.exists(filepath):
        print(f"❌ {filepath} not found. Run backtest first.")
        return None
    df = pd.read_excel(filepath)
    print(f"✅ Loaded {len(df)} trades")
    return df

# ==================== EXIT REASON ANALYSIS (WITH DEBUG) ====================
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
    
    # ===== STOP_LOSS DEBUG =====
    stop_loss = df[df['exit_reason'] == 'STOP_LOSS']
    if not stop_loss.empty:
        print("\n" + "=" * 60)
        print("🔍 STOP_LOSS DEBUG")
        print("=" * 60)
        print(f"Total STOP_LOSS Trades: {len(stop_loss)}")
        print(f"  Avg PnL: {stop_loss['pnl'].mean():.2f}%")
        print(f"  Min PnL: {stop_loss['pnl'].min():.2f}%")
        print(f"  Max PnL: {stop_loss['pnl'].max():.2f}%")
        print(f"  % Positive: {len(stop_loss[stop_loss['pnl'] > 0]) / len(stop_loss) * 100:.1f}%")
        print(f"\n  Avg Entry Z: {stop_loss['entry_z'].mean():.2f}")
        print(f"  Avg Exit Z: {stop_loss['exit_z'].mean():.2f}")
        print(f"  Avg Holding Days: {stop_loss['holding_days'].mean():.1f}")
        
        print("\n📋 First 10 STOP_LOSS Trades:")
        cols = ['entry_z', 'exit_z', 'pnl', 'holding_days']
        print(stop_loss[cols].head(10).to_string(index=False))
    
    # ===== Z_TO_ZERO =====
    z_to_zero = df[df['exit_reason'] == 'Z_TO_ZERO']
    if not z_to_zero.empty:
        print(f"\n📊 Z_TO_ZERO Trades: {len(z_to_zero)}")
        print(f"  Avg PnL: {z_to_zero['pnl'].mean():.2f}%")
        print(f"  Avg Entry Z: {z_to_zero['entry_z'].mean():.2f}")
        print(f"  Avg Exit Z: {z_to_zero['exit_z'].mean():.2f}")
    
    # ===== MAX_HOLDING =====
    max_holding = df[df['exit_reason'] == 'MAX_HOLDING']
    if not max_holding.empty:
        print(f"\n📊 MAX_HOLDING Trades: {len(max_holding)}")
        print(f"  Avg PnL: {max_holding['pnl'].mean():.2f}%")
        print(f"  Avg Entry Z: {max_holding['entry_z'].mean():.2f}")
        print(f"  Avg Exit Z: {max_holding['exit_z'].mean():.2f}")
    
    return exit_stats

# ==================== SECTOR PERFORMANCE ====================
def analyze_sector_performance(df):
    print("\n" + "=" * 60)
    print("📊 SECTOR PERFORMANCE")
    print("=" * 60)
    
    df['sector1'] = df['ticker1'].apply(lambda x: get_sector(x + ".NS"))
    df['sector2'] = df['ticker2'].apply(lambda x: get_sector(x + ".NS"))
    
    df_sector = df[(df['sector1'].notna()) & (df['sector2'].notna())]
    
    if df_sector.empty:
        print("⚠️ No sector data available")
        return None
    
    sector_stats = df_sector.groupby('sector1').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    sector_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    sector_stats = sector_stats.sort_values('Total_PnL', ascending=False)
    
    print(sector_stats.to_string())
    
    return sector_stats

# ==================== Z-SCORE RANGES (DETAILED) ====================
def analyze_zscore_ranges(df):
    print("\n" + "=" * 60)
    print("📊 Z-SCORE RANGE PERFORMANCE (DETAILED)")
    print("=" * 60)
    
    def get_z_range(z):
        abs_z = abs(z)
        if abs_z < 3.0:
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
    
    if not z_stats.empty:
        best_z = z_stats['Avg_PnL'].idxmax()
        best = z_stats.loc[best_z]
        print(f"\n🏆 Best Z-Score Range: {best_z} (Avg PnL: {best['Avg_PnL']:.2f}%)")
    
    return z_stats

# ==================== TOP/BOTTOM PAIRS ====================
def analyze_top_pairs(df):
    print("\n" + "=" * 60)
    print("📊 TOP 10 & BOTTOM 10 PAIRS")
    print("=" * 60)
    
    pair_stats = df.groupby(['ticker1', 'ticker2']).agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    pair_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    pair_stats = pair_stats.sort_values('Total_PnL', ascending=False)
    
    print("\n🏆 TOP 10 PAIRS:")
    print(pair_stats.head(10).to_string())
    
    print("\n⚠️ BOTTOM 10 PAIRS:")
    print(pair_stats.tail(10).to_string())
    
    return pair_stats

# ==================== HOLDING DAYS ====================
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
        else:
            return "9-10"
    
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
    
    df['result'] = df['pnl'].apply(lambda x: 'WIN' if x > 0 else ('LOSS' if x < 0 else 'BREAK-EVEN'))
    
    win_loss_stats = df.groupby('result').agg({
        'pnl': ['count', 'mean'],
        'entry_z': 'mean',
        'exit_z': 'mean',
        'holding_days': 'mean'
    }).round(2)
    win_loss_stats.columns = ['Trades', 'Avg_PnL', 'Avg_Entry_Z', 'Avg_Exit_Z', 'Avg_Holding']
    
    print(win_loss_stats.to_string())
    
    return win_loss_stats

# ==================== RECOMMENDATIONS ====================
def generate_recommendations(df, exit_stats, z_stats):
    print("\n" + "=" * 60)
    print("💡 RECOMMENDATIONS")
    print("=" * 60)
    
    if exit_stats is not None and not exit_stats.empty:
        worst_exit = exit_stats['Avg_PnL'].idxmin()
        worst = exit_stats.loc[worst_exit]
        print(f"1. ⚠️ Worst Exit Reason: '{worst_exit}' (Avg PnL: {worst['Avg_PnL']:.2f}%)")
        if worst_exit == "MAX_HOLDING":
            print("   → Consider reducing MAX_HOLDING_DAYS from 10 to 7 or 5")
        elif worst_exit == "STOP_LOSS":
            print("   → Consider widening Stop Loss to 3.0 standard deviations")
        elif worst_exit == "Z_TO_ZERO":
            print("   → Z_TO_ZERO is working well, keep it")
    
    if z_stats is not None and not z_stats.empty:
        best_z = z_stats['Avg_PnL'].idxmax()
        best = z_stats.loc[best_z]
        print(f"2. 🏆 Best Z-Score Range: '{best_z}' (Avg PnL: {best['Avg_PnL']:.2f}%)")
        if best_z == "4.0+":
            print("   → Consider increasing ZSCORE_ENTRY to 4.0")
        elif best_z == "3.5-4.0":
            print("   → Consider ZSCORE_ENTRY = 3.5")
        elif best_z == "3.0-3.2":
            print("   → Current Z=3.0 is good, keep it")
        elif best_z == "2.0-3.0":
            print("   → Consider lowering ZSCORE_ENTRY to 2.5")

# ==================== MAIN ====================
def main():
    print("=" * 80)
    print("🔍 PAIR TRADING TRADE LOG ANALYZER (DEBUG VERSION)")
    print("=" * 80)
    
    df = load_trade_log()
    if df is None:
        return
    
    print(f"\n📊 Basic Trade Statistics:")
    print(f"   Total Trades: {len(df)}")
    print(f"   Winners: {len(df[df['pnl'] > 0])}")
    print(f"   Losers: {len(df[df['pnl'] < 0])}")
    print(f"   Win Rate: {len(df[df['pnl'] > 0]) / len(df) * 100:.2f}%")
    print(f"   Total PnL: {df['pnl'].sum():.2f}%")
    print(f"   Avg PnL: {df['pnl'].mean():.2f}%")
    
    # Run all analyses
    exit_stats = analyze_exit_reasons(df)
    sector_stats = analyze_sector_performance(df)
    z_stats = analyze_zscore_ranges(df)
    pair_stats = analyze_top_pairs(df)
    holding_stats = analyze_holding_days(df)
    win_loss_stats = analyze_win_loss_patterns(df)
    
    # Generate recommendations
    generate_recommendations(df, exit_stats, z_stats)
    
    print("\n" + "=" * 80)
    print("✅ ANALYSIS COMPLETE!")
    print("=" * 80)

if __name__ == "__main__":
    main()