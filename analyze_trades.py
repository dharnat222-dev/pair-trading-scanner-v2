"""
Trade Log Analyzer - V17.2
===============================================================================
Analyzes trade_log.xlsx to find:
- Exit Reason performance
- Sector performance
- Z-Score range performance
- Best/Worst pairs
- Optimization insights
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

# ==================== ANALYSIS FUNCTIONS ====================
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
    
    # Best exit reason
    best = exit_stats.loc[exit_stats['Avg_PnL'].idxmax()]
    print(f"\n🏆 Best Exit Reason: {exit_stats.index[exit_stats['Avg_PnL'].idxmax()]} (Avg PnL: {best['Avg_PnL']:.2f}%)")
    
    # Worst exit reason
    worst = exit_stats.loc[exit_stats['Avg_PnL'].idxmin()]
    print(f"⚠️ Worst Exit Reason: {exit_stats.index[exit_stats['Avg_PnL'].idxmin()]} (Avg PnL: {worst['Avg_PnL']:.2f}%)")
    
    return exit_stats

def analyze_sector_performance(df):
    print("\n" + "=" * 60)
    print("📊 SECTOR PERFORMANCE")
    print("=" * 60)
    
    # Get sector for each ticker1
    df['sector1'] = df['ticker1'].apply(lambda x: get_sector(x + ".NS"))
    df['sector2'] = df['ticker2'].apply(lambda x: get_sector(x + ".NS"))
    
    # Filter out None sectors
    df_sector = df[(df['sector1'] is not None) & (df['sector2'] is not None)]
    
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

def analyze_zscore_ranges(df):
    print("\n" + "=" * 60)
    print("📊 Z-SCORE RANGE PERFORMANCE")
    print("=" * 60)
    
    # Create Z-score ranges
    def get_z_range(z):
        abs_z = abs(z)
        if abs_z < 2.0:
            return "1.0-2.0"
        elif abs_z < 2.2:
            return "2.0-2.2"
        elif abs_z < 2.5:
            return "2.2-2.5"
        elif abs_z < 3.0:
            return "2.5-3.0"
        else:
            return "3.0+"
    
    df['z_range'] = df['entry_z'].apply(get_z_range)
    
    z_stats = df.groupby('z_range').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    z_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    z_stats = z_stats.sort_values('Trades', ascending=False)
    
    print(z_stats.to_string())
    
    # Best range
    best = z_stats.loc[z_stats['Avg_PnL'].idxmax()]
    print(f"\n🏆 Best Z-Score Range: {z_stats.index[z_stats['Avg_PnL'].idxmax()]} (Avg PnL: {best['Avg_PnL']:.2f}%)")
    
    return z_stats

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

def analyze_holding_days(df):
    print("\n" + "=" * 60)
    print("📊 HOLDING DAYS ANALYSIS")
    print("=" * 60)
    
    # Create holding day ranges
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

def analyze_win_loss_patterns(df):
    print("\n" + "=" * 60)
    print("📊 WIN/LOSS PATTERNS")
    print("=" * 60)
    
    df['result'] = df['pnl'].apply(lambda x: 'WIN' if x > 0 else ('LOSS' if x < 0 else 'BREAK-EVEN'))
    
    # Average entry/exit Z for wins vs losses
    win_loss_stats = df.groupby('result').agg({
        'pnl': ['count', 'mean'],
        'entry_z': 'mean',
        'exit_z': 'mean',
        'holding_days': 'mean'
    }).round(2)
    win_loss_stats.columns = ['Trades', 'Avg_PnL', 'Avg_Entry_Z', 'Avg_Exit_Z', 'Avg_Holding']
    
    print(win_loss_stats.to_string())
    
    # Monthly performance
    df['month'] = df['entry_date'].dt.to_period('M')
    monthly = df.groupby('month')['pnl'].sum().round(2)
    
    print("\n📅 MONTHLY PnL:")
    print(monthly.to_string())
    
    return win_loss_stats

def generate_recommendations(df, exit_stats, z_stats):
    print("\n" + "=" * 60)
    print("💡 RECOMMENDATIONS")
    print("=" * 60)
    
    # Find worst exit reason
    if exit_stats is not None:
        worst_exit = exit_stats.index[exit_stats['Avg_PnL'].idxmin()]
        print(f"1. ⚠️ Worst Exit Reason: '{worst_exit}' (Avg PnL: {exit_stats.loc[worst_exit]['Avg_PnL']:.2f}%)")
        if worst_exit == "MAX_HOLDING":
            print("   → Consider reducing MAX_HOLDING_DAYS from 10 to 7 or 5")
        elif worst_exit == "STOP_LOSS":
            print("   → Consider widening Stop Loss to 2.5 or 3.0 standard deviations")
        elif worst_exit == "Z_TO_ZERO":
            print("   → Z_TO_ZERO is working well, keep it")
    
    # Find best Z-score range
    if z_stats is not None:
        best_z = z_stats.index[z_stats['Avg_PnL'].idxmax()]
        print(f"2. 🏆 Best Z-Score Range: '{best_z}' (Avg PnL: {z_stats.loc[best_z]['Avg_PnL']:.2f}%)")
        if best_z == "2.5-3.0" or best_z == "3.0+":
            print("   → Consider increasing ZSCORE_ENTRY from 2.0 to 2.2 or 2.5")
        elif best_z == "2.0-2.2":
            print("   → Current Z-Score 2.0 is good, keep it")
    
    # Find losing pairs
    pair_stats = df.groupby(['ticker1', 'ticker2']).agg({
        'pnl': ['count', 'sum']
    }).round(2)
    pair_stats.columns = ['Trades', 'Total_PnL']
    losing_pairs = pair_stats[pair_stats['Total_PnL'] < 0]
    
    if not losing_pairs.empty:
        print(f"3. ⚠️ {len(losing_pairs)} Pairs have negative total PnL")
        print(f"   → Consider removing these pairs from scanner or using a pair filter")

# ==================== MAIN ====================
def main():
    print("=" * 80)
    print("🔍 PAIR TRADING TRADE LOG ANALYZER")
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