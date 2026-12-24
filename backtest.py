"""
Professional Pair Trading Backtester V17.2 - PNL BASED EXITS (SL=15000)
===============================================================================
- Uses EXACT SAME entry filters as scanner.py (Sector ON, Z Entry = ±2.0)
- TRUE walk-forward backtest with date_idx (NO LOOK-AHEAD)
- Exit ONLY on: Profit Target (₹20,000), Stop Loss (₹15,000), or Futures Expiry
- Position Sizing: ₹1,00,000 capital allocation per trade
- FIXED: All datetime columns timezone-naive for Excel
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import warnings
warnings.filterwarnings('ignore')
from angel_api import AngelAPI
from futures_validation import (
    IncompleteFuturesDataError,
    validate_contract_identity,
    validate_coverage,
)

# ==================== IMPORT FROM PAIR ENGINE ====================
try:
    from pair_engine import (
        PairAnalyzer, STATIC_FNO_STOCKS, BAD_TICKERS,
        CORRELATION_THRESHOLD, COINTEGRATION_THRESHOLD,
        ZSCORE_ENTRY, MIN_NET_SCORE, ROLLING_WINDOW,
        ADF_THRESHOLD, BETA_MIN, BETA_MAX,
        VOLATILITY_THRESHOLD, LIQUIDITY_THRESHOLD,
        CORRELATION_DAYS
    )
    print(f"✅ Using pair_engine.py as source of truth")
except ImportError:
    print("❌ pair_engine.py not found.")
    exit(1)

# ==================== CONFIGURATION ====================
BACKTEST_YEARS = 2
DEBUG_MODE = True

# ==================== PNL & POSITION SIZING ====================
CAPITAL = 1000000  # ₹10,00,000
CAPITAL_PER_TRADE = 100000  # ₹1,00,000 per trade (10% of capital)
PROFIT_TARGET = 20000  # ₹20,000
STOP_LOSS = 15000  # 🔥 ₹10,000 થી વધારીને ₹15,000

# Futures lot sizes (NSE typical values)
LOT_SIZES = {
    "RELIANCE": 250, "TCS": 125, "HDFCBANK": 450, "INFY": 200, "HINDUNILVR": 120,
    "ICICIBANK": 450, "ITC": 300, "SBIN": 350, "BHARTIARTL": 200, "KOTAKBANK": 200,
    "HCLTECH": 200, "WIPRO": 200, "AXISBANK": 350, "LT": 150, "ASIANPAINT": 200,
    "MARUTI": 125, "SUNPHARMA": 200, "TITAN": 100, "ULTRACEMCO": 150, "BAJFINANCE": 50,
    "NTPC": 500, "ONGC": 500, "POWERGRID": 500, "M&M": 150, "TATASTEEL": 500,
    "JSWSTEEL": 300, "HDFCLIFE": 500, "SBILIFE": 250, "TECHM": 200, "NESTLEIND": 50,
    "BRITANNIA": 100, "HINDALCO": 300, "GRASIM": 150, "DIVISLAB": 100, "DRREDDY": 200,
    "CIPLA": 200, "APOLLOHOSP": 100, "COALINDIA": 500, "EICHERMOT": 50, "HEROMOTOCO": 100,
    "BAJAJ-AUTO": 50, "TATACONSUM": 250, "TATAPOWER": 500, "VEDL": 500,
    "INDUSINDBK": 250, "BANKBARODA": 500, "PNB": 500, "CANBK": 500, "IOC": 500,
    "BPCL": 250, "GAIL": 500, "HAL": 200, "BEL": 500, "BHEL": 500,
    "SAIL": 500, "ADANIPORTS": 400, "ADANIENT": 100, "ADANIGREEN": 50,
    "AMBUJACEM": 500, "ACC": 200, "DABUR": 250, "MARICO": 400,
    "GODREJCP": 250, "GODREJPROP": 100, "HAVELLS": 250, "VOLTAS": 150,
    "CROMPTON": 250, "LAURUSLABS": 200, "BIOCON": 250, "LUPIN": 200,
    "AUROPHARMA": 250, "GLENMARK": 200, "TORNTPHARM": 100, "ABB": 150, "SIEMENS": 100,
    "BOSCHLTD": 50, "KALYANKJIL": 100, "MPHASIS": 100, "COFORGE": 100,
    "PERSISTENT": 100, "MOTHERSON": 300, "ESCORTS": 100, "TVSMOTOR": 100,
    "ASHOKLEY": 500, "APOLLOTYRE": 250, "PIDILITIND": 150,
    "CHOLAFIN": 150, "MUTHOOTFIN": 100, "LICHSGFIN": 250, "PFC": 500, "RECLTD": 500,
    "SUNTV": 200, "IDEA": 5000, "JIOFIN": 250, "ASTRAL": 100,
    "BERGEPAINT": 200, "INDIGO": 100, "RBLBANK": 350, "FEDERALBNK": 500,
    "IDFCFIRSTB": 500, "BANDHANBNK": 500, "AUBANK": 250, "JINDALSTEL": 250,
    "JSWENERGY": 300, "NMDC": 500, "HINDZINC": 250, "PETRONET": 500,
    "HINDPETRO": 500, "KEI": 250, "VBL": 500, "IRCTC": 100, "IRFC": 500,
    "RVNL": 200, "NBCC": 500, "POWERINDIA": 100, "LTF": 250, "M&MFIN": 250,
    "DEEPAKNTR": 100, "ZYDUSLIFE": 200, "ALKEM": 100, "JUBLFOOD": 100,
    "RADICO": 100, "IGL": 250, "MGL": 150, "IRB": 500,
    "CUMMINSIND": 100, "UNIONBANK": 500, "BANKINDIA": 500,
    "CONCOR": 200, "NAM-INDIA": 200, "CAMS": 100,
    "360ONE": 100, "PRESTIGE": 150, "PHOENIXLTD": 100, "SHRIRAMFIN": 100,
    "COCHINSHIP": 200, "MAZDOCK": 200, "BDL": 200, "ABCAPITAL": 250, "RBLBANK": 350,
    "OBEROIRLTY": 150, "LODHA": 100, "GVT&D": 100,
    "BLUESTARCO": 100, "CDSL": 100, "KFINTECH": 100,
}

def get_lot_size(ticker):
    clean = ticker.replace('.NS', '')
    return LOT_SIZES.get(clean, 250)

# ==================== TRANSACTION COSTS ====================
BROKERAGE = 0.0005
STT = 0.0001
EXCHANGE_CHARGE = 0.00002
SLIPPAGE = 0.0005
TOTAL_COST_PCT = BROKERAGE + STT + EXCHANGE_CHARGE + SLIPPAGE

def calculate_transaction_cost(value):
    return value * TOTAL_COST_PCT

# ==================== TICKERS ====================
def get_ticker_universe():
    try:
        from pair_engine import get_ticker_universe
        return get_ticker_universe()
    except:
        return [s for s in STATIC_FNO_STOCKS if s not in BAD_TICKERS]

TICKERS = get_ticker_universe()
print(f"📊 Total stocks loaded: {len(TICKERS)}")

# ==================== SECTOR MAP ====================
try:
    from sector_map import get_sector
except ImportError:
    def get_sector(ticker):
        return None
    print("⚠️ sector_map.py not found. Sector filter disabled.")

# ==================== DATA FETCHING ====================
def fetch_historical_data(tickers, start_date, end_date):
    print(f"📥 Fetching NFO FUTSTK data from {start_date} to {end_date}...")
    close_data = {}
    volume_data = {}
    trading_calendar = None
    start = pd.Timestamp(start_date).date()
    end = pd.Timestamp(end_date).date()
    api = AngelAPI()
    total = len(tickers)
    for i, ticker in enumerate(tickers, 1):
        clean = ticker.replace('.NS', '')
        history = api.get_historical_data(
            clean,
            interval="ONE_DAY",
            start_date=start,
            end_date=end,
        )
        if history is None or history.empty:
            raise IncompleteFuturesDataError(
                f"{clean}: no verified NFO FUTSTK history returned"
            )
        metadata = history.attrs
        contracts = metadata.get("contracts")
        if (
            metadata.get("verified") is not True
            or metadata.get("source") != "angel-one"
            or metadata.get("exchange") != "NFO"
            or metadata.get("instrumenttype") != "FUTSTK"
            or metadata.get("underlying") != clean
            or metadata.get("start_date") != start.isoformat()
            or metadata.get("end_date") != end.isoformat()
            or not isinstance(contracts, list)
            or not contracts
            or not all(
                validate_contract_identity(contract, clean)
                for contract in contracts
            )
            or not isinstance(metadata.get("trading_holidays"), list)
        ):
            raise IncompleteFuturesDataError(
                f"{clean}: unverified or non-FUTSTK history rejected"
            )
        holidays = metadata.get("trading_holidays", [])
        current_calendar = tuple(holidays)
        if trading_calendar is None:
            trading_calendar = current_calendar
        elif current_calendar != trading_calendar:
            raise IncompleteFuturesDataError(
                "Backtest futures histories use inconsistent trading calendars"
            )
        missing = validate_coverage(history.index, start, end, holidays)
        if missing:
            dates = ", ".join(day.isoformat() for day in missing[:10])
            raise IncompleteFuturesDataError(
                f"{clean}: incomplete history; missing sessions: {dates}"
            )
        if not {"close", "volume"}.issubset(history.columns):
            raise IncompleteFuturesDataError(
                f"{clean}: required close/volume columns are missing"
            )
        if (
            not np.isfinite(history["close"]).all()
            or (history["close"] <= 0).any()
            or not np.isfinite(history["volume"]).all()
        ):
            raise IncompleteFuturesDataError(
                f"{clean}: non-finite or invalid close/volume data"
            )
        close_data[clean] = history["close"]
        volume_data[clean] = history["volume"]
        if i % 20 == 0:
            print(f"    Downloaded {i}/{total} verified futures histories")

    close_df = pd.DataFrame(close_data)
    volume_df = pd.DataFrame(volume_data)
    expected = validate_coverage(
        close_df.index, start, end, trading_calendar or ()
    )
    if expected:
        raise IncompleteFuturesDataError(
            "Backtest futures calendar is incomplete: "
            + ", ".join(day.isoformat() for day in expected[:10])
        )
    if close_df.isna().any().any() or volume_df.isna().any().any():
        raise IncompleteFuturesDataError(
            "Backtest futures matrix contains missing close or volume values"
        )

    print(f"    ✅ Final: {len(close_df.columns)} stocks over {len(close_df)} days")
    return close_df, volume_df

# ==================== NSE FUTURES EXPIRY (LAST THURSDAY) ====================
def get_nse_expiry_date(entry_date):
    if entry_date.month == 12:
        next_month = entry_date.replace(year=entry_date.year + 1, month=1, day=1)
    else:
        next_month = entry_date.replace(month=entry_date.month + 1, day=1)
    last_day = next_month - timedelta(days=1)
    day_offset = (last_day.weekday() - 3) % 7
    return last_day - timedelta(days=day_offset)

# ==================== POSITION SIZING ====================
def calculate_position_size(price1, price2, lot1, lot2):
    capital_per_leg = CAPITAL_PER_TRADE * 0.5
    lots1 = max(1, int(capital_per_leg / (price1 * lot1)))
    lots2 = max(1, int(capital_per_leg / (price2 * lot2)))
    return lots1, lots2

def calculate_pnl(price_entry, price_exit, lots, lot_size):
    return (price_exit - price_entry) * lots * lot_size

# ==================== HELPER: Convert datetime to timezone-naive ====================
def make_timezone_naive(df):
    datetime_cols = ['entry_date', 'exit_date', 'expiry_date']
    for col in datetime_cols:
        if col in df.columns:
            try:
                df[col] = pd.to_datetime(df[col], utc=True).dt.tz_localize(None)
            except Exception:
                df[col] = pd.to_datetime(df[col]).dt.strftime('%Y-%m-%d %H:%M:%S')
    return df

# ==================== BACKTEST ENGINE ====================
def run_backtest():
    print("=" * 80)
    print("📊 PAIR TRADING BACKTESTER - SL=₹15,000 TEST")
    print("=" * 80)
    print("📋 CONFIGURATION:")
    print(f"   • Z-Score Entry: ±{ZSCORE_ENTRY}")
    print(f"   • Profit Target: ₹{PROFIT_TARGET:,}")
    print(f"   • Stop Loss: ₹{STOP_LOSS:,}")
    print(f"   • Capital Per Trade: ₹{CAPITAL_PER_TRADE:,}")
    print(f"   • Years: {BACKTEST_YEARS}")
    print("=" * 80)

    end_date = datetime.now() - timedelta(days=1)
    start_date = end_date - timedelta(days=365*BACKTEST_YEARS)

    close_df, volume_df = fetch_historical_data(TICKERS, start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d"))
    if close_df.empty:
        print("❌ No data available")
        return None

    tickers = list(close_df.columns)
    print(f"\n✅ Loaded {len(tickers)} stocks")
    print(f"📅 Testing period: {close_df.index[0].strftime('%Y-%m-%d')} to {close_df.index[-1].strftime('%Y-%m-%d')} ({len(close_df)} days)")

    total_pairs = len(tickers) * (len(tickers) - 1) // 2
    print(f"🔍 Scanning {total_pairs:,} pairs daily...")

    analyzer = PairAnalyzer()
    trades = []
    active_trades = {}
    filter_counts = {
        'Sector': 0, 'Length': 0, 'Correlation': 0, 'RollCorr': 0,
        'Cointegration': 0, 'Beta': 0, 'ADF': 0, 'Volatility': 0,
        'Liquidity': 0, 'NetScore': 0, 'Passed': 0, 'Total': 0
    }

    start_backtest_idx = 365

    for date_idx in range(start_backtest_idx, len(close_df)):
        current_date = close_df.index[date_idx]
        if date_idx % 50 == 0:
            print(f"    Processing {current_date.strftime('%Y-%m-%d')} ({date_idx}/{len(close_df)})")

        expired_trades = []
        for trade_id, trade in active_trades.items():
            try:
                t1 = trade['ticker1']
                t2 = trade['ticker2']
                
                price1 = close_df[t1].iloc[date_idx]
                price2 = close_df[t2].iloc[date_idx]
                
                lot1 = trade['lot1']
                lot2 = trade['lot2']
                
                pnl1 = calculate_pnl(trade['entry_price1'], price1, trade['lots1'], lot1)
                pnl2 = calculate_pnl(trade['entry_price2'], price2, trade['lots2'], lot2)
                
                if trade['action'] == 'BUY_SPREAD':
                    gross_pnl = pnl1 - pnl2
                else:
                    gross_pnl = -pnl1 + pnl2
                
                exit_value = abs(price1 * lot1 * trade['lots1']) + abs(price2 * lot2 * trade['lots2'])
                exit_cost = calculate_transaction_cost(exit_value)
                total_pnl = gross_pnl - trade['entry_cost'] - exit_cost
                
                exit_reason = None
                
                if total_pnl >= PROFIT_TARGET:
                    exit_reason = "TARGET"
                elif total_pnl <= -STOP_LOSS:
                    exit_reason = "STOP_LOSS"
                elif current_date >= trade['expiry_date']:
                    exit_reason = "EXPIRY"
                
                if exit_reason:
                    trade['exit_date'] = current_date
                    trade['exit_price1'] = price1
                    trade['exit_price2'] = price2
                    trade['pnl'] = total_pnl
                    trade['exit_reason'] = exit_reason
                    trade['exit_z'] = 0
                    trade['holding_days'] = (current_date - trade['entry_date']).days
                    expired_trades.append(trade_id)
                    trades.append(trade)
                    
            except Exception as e:
                trade['exit_date'] = current_date
                trade['exit_price1'] = close_df[trade['ticker1']].iloc[date_idx]
                trade['exit_price2'] = close_df[trade['ticker2']].iloc[date_idx]
                trade['pnl'] = 0
                trade['exit_reason'] = "ERROR"
                trade['exit_z'] = 0
                trade['holding_days'] = (current_date - trade['entry_date']).days
                expired_trades.append(trade_id)
                trades.append(trade)

        for trade_id in expired_trades:
            del active_trades[trade_id]

        qualified_pairs = []
        for i in range(len(tickers)):
            for j in range(i+1, len(tickers)):
                t1 = tickers[i]
                t2 = tickers[j]
                pair_key = "_".join(sorted([t1, t2]))
                if pair_key in active_trades:
                    continue

                result, stage = analyzer.analyze_pair(
                    t1, t2, close_df, volume_df, 
                    date_idx=date_idx
                )
                filter_counts['Total'] += 1
                
                if result is not None and result['Entry_Status'] == "✅ ENTRY":
                    filter_counts['Passed'] += 1
                    qualified_pairs.append(result)
                else:
                    if stage in filter_counts:
                        filter_counts[stage] += 1

        for pair in qualified_pairs:
            t1 = pair['Ticker1']
            t2 = pair['Ticker2']
            pair_key = "_".join(sorted([t1, t2]))
            if pair_key in active_trades:
                continue

            zscore = pair['Z_Score']
            action = 'SELL_SPREAD' if zscore > 0 else 'BUY_SPREAD'
            
            price1 = close_df[t1].iloc[date_idx]
            price2 = close_df[t2].iloc[date_idx]
            
            lot1 = get_lot_size(t1)
            lot2 = get_lot_size(t2)
            
            lots1, lots2 = calculate_position_size(price1, price2, lot1, lot2)
            
            entry_value = abs(price1 * lot1 * lots1) + abs(price2 * lot2 * lots2)
            entry_cost = calculate_transaction_cost(entry_value)
            
            expiry_date = get_nse_expiry_date(current_date)
            
            trade = {
                'ticker1': t1,
                'ticker2': t2,
                'entry_date': current_date,
                'entry_z': zscore,
                'entry_spread': pair['Rolling_Mean'],
                'entry_std': pair['Rolling_Std'],
                'entry_price1': price1,
                'entry_price2': price2,
                'beta': pair['Beta'],
                'action': action,
                'correlation': pair['Correlation'],
                'net_score': pair['Net_Score'],
                'lots1': lots1,
                'lots2': lots2,
                'lot1': lot1,
                'lot2': lot2,
                'expiry_date': expiry_date,
                'entry_cost': entry_cost,
                'exit_date': None,
                'exit_z': None,
                'exit_price1': None,
                'exit_price2': None,
                'pnl': None,
                'exit_reason': None,
                'holding_days': 0
            }
            active_trades[pair_key] = trade

    for trade in active_trades.values():
        trade['exit_date'] = close_df.index[-1]
        trade['exit_price1'] = close_df[trade['ticker1']].iloc[-1]
        trade['exit_price2'] = close_df[trade['ticker2']].iloc[-1]
        trade['exit_reason'] = "END_OF_BACKTEST"
        trade['exit_z'] = 0
        trade['holding_days'] = (trade['exit_date'] - trade['entry_date']).days
        
        pnl1 = calculate_pnl(trade['entry_price1'], trade['exit_price1'], trade['lots1'], trade['lot1'])
        pnl2 = calculate_pnl(trade['entry_price2'], trade['exit_price2'], trade['lots2'], trade['lot2'])
        
        if trade['action'] == 'BUY_SPREAD':
            gross_pnl = pnl1 - pnl2
        else:
            gross_pnl = -pnl1 + pnl2
        
        exit_value = abs(trade['exit_price1'] * trade['lot1'] * trade['lots1']) + abs(trade['exit_price2'] * trade['lot2'] * trade['lots2'])
        exit_cost = calculate_transaction_cost(exit_value)
        
        trade['pnl'] = gross_pnl - trade['entry_cost'] - exit_cost
        trades.append(trade)

    print(f"\n📊 Analyzing {len(trades)} trades...")

    if not trades:
        print("❌ No trades executed.")
        return None

    df_trades = pd.DataFrame(trades)
    df_trades = make_timezone_naive(df_trades)

    if 'entry_date' in df_trades.columns and 'exit_date' in df_trades.columns:
        df_trades['holding_days'] = (pd.to_datetime(df_trades['exit_date']) - pd.to_datetime(df_trades['entry_date'])).dt.days

    df_trades = df_trades[df_trades['holding_days'] > 0]

    if df_trades.empty:
        print("❌ No trades with positive holding days.")
        return None

    winning = df_trades[df_trades['pnl'] > 0]
    losing = df_trades[df_trades['pnl'] < 0]
    total = len(df_trades)
    wins = len(winning)
    losses = len(losing)
    win_rate = wins / total * 100 if total > 0 else 0

    avg_return = df_trades['pnl'].mean()
    avg_win = winning['pnl'].mean() if wins > 0 else 0
    avg_loss = losing['pnl'].mean() if losses > 0 else 0
    largest_winner = winning['pnl'].max() if wins > 0 else 0
    largest_loser = losing['pnl'].min() if losses > 0 else 0
    avg_holding = df_trades['holding_days'].mean()

    gross_profit = winning['pnl'].sum() if wins > 0 else 0
    gross_loss = abs(losing['pnl'].sum()) if losses > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
    expectancy = avg_return

    df_trades_sorted = df_trades.sort_values('exit_date')
    df_trades_sorted['cumulative'] = df_trades_sorted['pnl'].cumsum()
    df_trades_sorted['running_max'] = df_trades_sorted['cumulative'].expanding().max()
    df_trades_sorted['drawdown'] = df_trades_sorted['cumulative'] - df_trades_sorted['running_max']
    max_drawdown = df_trades_sorted['drawdown'].min()

    daily_returns = df_trades['pnl'] / df_trades['holding_days']
    if daily_returns.std() > 0:
        sharpe = daily_returns.mean() / daily_returns.std() * np.sqrt(252)
    else:
        sharpe = 0

    avg_z_entry = df_trades['entry_z'].mean()
    avg_z_exit = df_trades['exit_z'].mean() if 'exit_z' in df_trades.columns else 0

    if DEBUG_MODE:
        print("\n" + "="*60)
        print("📊 FILTER-WISE PAIR COUNT REPORT:")
        print("="*60)
        total_scans = filter_counts['Total']
        print(f"🔄 Total scans                   : {total_scans:,}")
        print(f"❌ Failed at Sector              : {filter_counts['Sector']:,}")
        print(f"❌ Failed at Length/Data         : {filter_counts['Length']:,}")
        print(f"❌ Failed at Correlation         : {filter_counts['Correlation']:,}")
        print(f"❌ Failed at Rolling Corr        : {filter_counts['RollCorr']:,}")
        print(f"❌ Failed at Cointegration       : {filter_counts['Cointegration']:,}")
        print(f"❌ Failed at Beta                : {filter_counts['Beta']:,}")
        print(f"❌ Failed at ADF                 : {filter_counts['ADF']:,}")
        print(f"❌ Failed at Volatility          : {filter_counts['Volatility']:,}")
        print(f"❌ Failed at Liquidity           : {filter_counts['Liquidity']:,}")
        print(f"❌ Failed at Net Score           : {filter_counts['NetScore']:,}")
        print("-" * 60)
        print(f"✅ QUALIFIED PAIRS                : {filter_counts['Passed']:,}")
        print("="*60)

    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    df_trades = make_timezone_naive(df_trades)

    df_trades.to_excel(f"{output_dir}/trade_log.xlsx", index=False)
    print(f"    ✓ trade_log.xlsx ({total} trades)")

    results_df = pd.DataFrame({
        'Metric': [
            'Total Trades', 'Winning Trades', 'Losing Trades', 'Win Rate (%)',
            'Average Return (₹)', 'Average Win (₹)', 'Average Loss (₹)',
            'Average Holding Days', 'Maximum Drawdown (₹)', 'Profit Factor',
            'Sharpe Ratio', 'Expectancy (₹)', 'Average Z Entry',
            'Largest Winner (₹)', 'Largest Loser (₹)'
        ],
        'Value': [
            total, wins, losses, round(win_rate, 2),
            round(avg_return, 2), round(avg_win, 2), round(avg_loss, 2),
            round(avg_holding, 2), round(max_drawdown, 2),
            round(profit_factor, 2), round(sharpe, 2), round(expectancy, 2),
            round(avg_z_entry, 2), round(largest_winner, 2), round(largest_loser, 2)
        ]
    })
    results_df.to_excel(f"{output_dir}/backtest_results.xlsx", index=False)
    print(f"    ✓ backtest_results.xlsx")

    pair_perf = df_trades.groupby(['ticker1', 'ticker2']).agg({
        'pnl': ['count', 'sum', 'mean'],
        'holding_days': 'mean'
    }).round(2)
    pair_perf.columns = ['Trades', 'Total_PnL', 'Avg_PnL', 'Avg_Holding']
    pair_perf = pair_perf.sort_values('Total_PnL', ascending=False).head(10)
    pair_perf.to_excel(f"{output_dir}/backtest_summary.xlsx")
    print(f"    ✓ backtest_summary.xlsx")

    exit_stats = df_trades.groupby('exit_reason').agg({
        'pnl': ['count', 'sum', 'mean']
    }).round(2)
    exit_stats.columns = ['Trades', 'Total_PnL', 'Avg_PnL']
    exit_stats.to_excel(f"{output_dir}/exit_analysis.xlsx")
    print(f"    ✓ exit_analysis.xlsx")

    print("\n" + "=" * 80)
    print("📈 BACKTEST COMPLETE! (SL=₹15,000)")
    print("=" * 80)
    print(f"    Total Trades: {total}")
    print(f"    Winning Trades: {wins}")
    print(f"    Losing Trades: {losses}")
    print(f"    Win Rate: {win_rate:.2f}%")
    print(f"    Average Return: ₹{avg_return:,.2f}")
    print(f"    Profit Factor: {profit_factor:.2f}")
    print(f"    Sharpe Ratio: {sharpe:.2f}")
    print(f"    Max Drawdown: ₹{max_drawdown:,.2f}")
    print(f"    Avg Holding Days: {avg_holding:.2f}")
    print("=" * 80)

    print("\n📊 EXIT REASON BREAKDOWN:")
    print(exit_stats.to_string())

    if not pair_perf.empty:
        print("\n📈 TOP 10 PERFORMING PAIRS:")
        print(pair_perf.to_string())
    print("=" * 80)

    return {
        'trades': df_trades,
        'metrics': results_df,
        'pairs': pair_perf
    }

if __name__ == "__main__":
    run_backtest()