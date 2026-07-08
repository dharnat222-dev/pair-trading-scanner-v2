# ==================== CHECK SMARTAPI INSTALLATION ====================
print("🔍 Checking SmartAPI installation...")
try:
    import SmartApi
    print(f"✅ SmartApi version: {SmartApi.__version__ if hasattr(SmartApi, '__version__') else 'unknown'}")
except ImportError:
    print("❌ SmartApi not found")
    try:
        import smartapi
        print("✅ smartapi found (legacy)")
    except ImportError:
        print("❌ smartapi not found either")

"""
Pair Trading Entry-Exit System V3 - Excel Based + Angel One API Futures
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import os
import json
from smartapi import SmartConnect

# ==================== CONFIGURATION ====================
EXCEL_FILE = "output/pair_signals_final.xlsx"  # Scanner output
RISK_PER_TRADE = 15000  # ₹15,000 SL
TARGET_PROFIT = 25000   # ₹25,000 target
MAX_PROFIT = 30000      # ₹30,000 max profit
MAX_HOLD_DAYS = 5       # 5 days max hold

# Angel One Credentials
ANGEL_CLIENT_ID = os.environ.get('ANGEL_CLIENT_ID')
ANGEL_API_KEY = os.environ.get('ANGEL_API_KEY')
ANGEL_PASSWORD = os.environ.get('ANGEL_PASSWORD')
ANGEL_TOTP_SECRET = os.environ.get('ANGEL_TOTP_SECRET')

# ==================== ANGEL ONE API ====================
class AngelOneAPI:
    def __init__(self):
        self.obj = None
        self.auth_token = None
        self.refresh_token = None
        self.feed_token = None
        
    def connect(self):
        """Connect to Angel One API"""
        try:
            self.obj = SmartConnect(api_key=ANGEL_API_KEY)
            
            # Login
            data = self.obj.generateSession(
                clientCode=ANGEL_CLIENT_ID,
                password=ANGEL_PASSWORD,
                totp=ANGEL_TOTP_SECRET
            )
            
            self.auth_token = data['data']['jwtToken']
            self.refresh_token = data['data']['refreshToken']
            self.feed_token = self.obj.getfeedToken()
            
            print(f"✅ Angel One Connected Successfully")
            return True
            
        except Exception as e:
            print(f"❌ Connection Failed: {e}")
            return False
    
    def get_ltp(self, symbol, exchange="NFO"):
        """Get Last Traded Price for Futures"""
        try:
            ltp_data = self.obj.ltpData(exchange, symbol, "")
            return float(ltp_data['data']['ltp'])
        except Exception as e:
            print(f"❌ LTP Error for {symbol}: {e}")
            return None
    
    def place_order(self, symbol, qty, buy_sell, price=None, exchange="NFO"):
        """Place Futures Order"""
        try:
            order_params = {
                "variety": "NORMAL",
                "tradingsymbol": symbol,
                "symboltoken": self.get_token(symbol, exchange),
                "transactiontype": buy_sell,  # BUY or SELL
                "exchange": exchange,
                "ordertype": "MARKET" if not price else "LIMIT",
                "quantity": qty,
                "producttype": "INTRADAY",
                "duration": "DAY"
            }
            
            if price:
                order_params["price"] = price
            
            order = self.obj.placeOrder(order_params)
            print(f"✅ Order: {symbol} {buy_sell} Qty:{qty}")
            return order
            
        except Exception as e:
            print(f"❌ Order Failed: {e}")
            return None
    
    def get_token(self, symbol, exchange="NFO"):
        """Get Symbol Token"""
        try:
            search = self.obj.searchScrip(exchange, symbol)
            if search and 'data' in search:
                for item in search['data']:
                    if item['symbol'] == symbol:
                        return item['token']
            return None
        except:
            return None

# ==================== EXCEL SIGNAL READER ====================
class SignalReader:
    def __init__(self, excel_path):
        self.excel_path = excel_path
        self.signals = []
        
    def read_signals(self):
        """Read signals from Excel file"""
        try:
            if not os.path.exists(self.excel_path):
                print(f"❌ File not found: {self.excel_path}")
                return []
            
            df = pd.read_excel(self.excel_path)
            
            # Check if required columns exist
            required_cols = ['Ticker1', 'Ticker2', 'Z_Score', 'Signal']
            for col in required_cols:
                if col not in df.columns:
                    print(f"⚠️ Column '{col}' not found in Excel")
                    return []
            
            # Filter only READY trades
            if 'Trade_Status' in df.columns:
                df = df[df['Trade_Status'] == 'READY']
            
            # Generate signals
            signals = []
            for _, row in df.iterrows():
                signal = self._parse_signal(row)
                if signal:
                    signals.append(signal)
            
            print(f"✅ Found {len(signals)} signals from Excel")
            return signals
            
        except Exception as e:
            print(f"❌ Error reading Excel: {e}")
            return []
    
    def _parse_signal(self, row):
        """Parse individual signal"""
        ticker1 = row['Ticker1']
        ticker2 = row['Ticker2']
        zscore = row['Z_Score']
        signal_text = row.get('Signal', '')
        
        # Determine buy/sell based on Z-Score
        if zscore > 1.2:
            # SELL Stock1 / BUY Stock2
            action1 = "SELL"
            action2 = "BUY"
        elif zscore < -1.2:
            # BUY Stock1 / SELL Stock2
            action1 = "BUY"
            action2 = "SELL"
        else:
            return None
        
        return {
            'Ticker1': ticker1,
            'Ticker2': ticker2,
            'Z_Score': zscore,
            'Action1': action1,
            'Action2': action2,
            'Signal': f"{action1} {ticker1} / {action2} {ticker2}",
            'Spread': row.get('Spread', 0),
            'Rolling_Std': row.get('Rolling_Std', 0.01),
            'Row': row
        }

# ==================== FUTURES SYMBOL HELPER ====================
class FuturesSymbolHelper:
    @staticmethod
    def get_futures_symbol(stock_symbol):
        """Convert stock to futures symbol"""
        now = datetime.now()
        
        # Get current month expiry
        month_names = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", 
                       "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
        
        # If current month expiry passed, use next month
        if now.day > 25:  # Approximate expiry check
            month_idx = (now.month) % 12
            year = now.year + (1 if now.month == 12 else 0)
        else:
            month_idx = now.month - 1
            year = now.year
        
        month_str = month_names[month_idx]
        year_str = str(year)[2:]
        
        # Format: BANKBARODA26AUGFUT
        return f"{stock_symbol}{year_str}{month_str}FUT"
    
    @staticmethod
    def get_futures_quantity(stock_price, sl_points):
        """Calculate futures quantity based on risk"""
        # For futures, 1 lot = quantity depends on symbol
        # Let's use a simple formula
        quantity = int(RISK_PER_TRADE / (sl_points * stock_price / 100))
        return max(quantity, 1)

# ==================== ENTRY SYSTEM ====================
class EntryManager:
    def __init__(self, api):
        self.api = api
        self.active_positions = []
        self.symbol_helper = FuturesSymbolHelper()
    
    def enter_trade(self, signal):
        """Execute entry for a signal"""
        ticker1 = signal['Ticker1']
        ticker2 = signal['Ticker2']
        action1 = signal['Action1']
        action2 = signal['Action2']
        zscore = signal['Z_Score']
        
        # Get futures symbols
        fut1 = self.symbol_helper.get_futures_symbol(ticker1)
        fut2 = self.symbol_helper.get_futures_symbol(ticker2)
        
        print("\n" + "=" * 60)
        print(f"📈 ENTRY: {ticker1} - {ticker2}")
        print(f"   Signal: {action1} {ticker1} / {action2} {ticker2}")
        print(f"   Z-Score: {zscore:.2f}")
        
        # Get LTP
        price1 = self.api.get_ltp(fut1)
        price2 = self.api.get_ltp(fut2)
        
        if not price1 or not price2:
            print(f"❌ Price not available for {ticker1} or {ticker2}")
            return None
        
        print(f"   {ticker1} Future Price: ₹{price1:.2f}")
        print(f"   {ticker2} Future Price: ₹{price2:.2f}")
        
        # Calculate SL points
        spread = signal['Spread']
        rolling_std = signal['Rolling_Std']
        sl_points = abs(3 * rolling_std * price1)
        
        # Calculate quantity
        qty = self.symbol_helper.get_futures_quantity(price1, sl_points)
        qty = max(qty, 1)  # Minimum 1 lot
        
        print(f"   Quantity: {qty} lots")
        print(f"   Stop Loss Points: {sl_points:.2f}")
        
        # Place orders
        order1 = self.api.place_order(fut1, qty, action1)
        if not order1:
            print(f"❌ Order 1 Failed for {ticker1}")
            return None
        
        order2 = self.api.place_order(fut2, qty, action2)
        if not order2:
            print(f"❌ Order 2 Failed for {ticker2}")
            return None
        
        # Save position
        position = {
            'Ticker1': ticker1,
            'Ticker2': ticker2,
            'Fut1': fut1,
            'Fut2': fut2,
            'Action1': action1,
            'Action2': action2,
            'Entry_Price_1': price1,
            'Entry_Price_2': price2,
            'Quantity': qty,
            'Entry_Date': datetime.now(),
            'Entry_ZScore': zscore,
            'SL_Price_1': price1 - sl_points if action1 == 'SELL' else price1 + sl_points,
            'SL_Price_2': price2 + sl_points if action2 == 'SELL' else price2 - sl_points,
            'Target_Price_1': price1 + (zscore * rolling_std * price1 * 2),
            'Target_Price_2': price2 - (zscore * rolling_std * price2 * 2),
            'Order1': order1,
            'Order2': order2,
            'Status': 'ACTIVE'
        }
        
        self.active_positions.append(position)
        print(f"✅ Entry Complete: {ticker1}-{ticker2}")
        print(f"   Order1: {order1}")
        print(f"   Order2: {order2}")
        print("=" * 60)
        
        return position

# ==================== EXIT SYSTEM ====================
class ExitManager:
    def __init__(self, api):
        self.api = api
        self.closed_positions = []
    
    def check_and_exit(self, position):
        """Check and execute exit if conditions met"""
        ticker1 = position['Ticker1']
        ticker2 = position['Ticker2']
        fut1 = position['Fut1']
        fut2 = position['Fut2']
        qty = position['Quantity']
        
        # Get current prices
        price1 = self.api.get_ltp(fut1)
        price2 = self.api.get_ltp(fut2)
        
        if not price1 or not price2:
            print(f"⚠️ Could not get prices for {ticker1} or {ticker2}")
            return None
        
        # Calculate P&L
        if position['Action1'] == 'BUY':
            pnl1 = (price1 - position['Entry_Price_1']) * qty
        else:
            pnl1 = (position['Entry_Price_1'] - price1) * qty
        
        if position['Action2'] == 'BUY':
            pnl2 = (price2 - position['Entry_Price_2']) * qty
        else:
            pnl2 = (position['Entry_Price_2'] - price2) * qty
        
        total_pnl = pnl1 + pnl2
        hold_days = (datetime.now() - position['Entry_Date']).days
        
        # Check exit conditions
        exit_reason = None
        
        if total_pnl <= -RISK_PER_TRADE:
            exit_reason = "STOP LOSS"
        elif total_pnl >= TARGET_PROFIT and total_pnl <= MAX_PROFIT:
            exit_reason = "TARGET HIT"
        elif total_pnl >= MAX_PROFIT:
            exit_reason = "MAX PROFIT"
        elif hold_days >= MAX_HOLD_DAYS:
            exit_reason = "TIME EXIT"
        
        # Also check Z-Score (optional)
        # You can add Z-Score check if you have current Z-Score
        
        if exit_reason:
            print("\n" + "=" * 60)
            print(f"📉 EXIT: {ticker1}-{ticker2}")
            print(f"   Reason: {exit_reason}")
            print(f"   Current Price 1: ₹{price1:.2f}")
            print(f"   Current Price 2: ₹{price2:.2f}")
            print(f"   Total P&L: ₹{total_pnl:.2f}")
            
            # Exit orders (opposite of entry)
            exit_action1 = "SELL" if position['Action1'] == 'BUY' else "BUY"
            exit_action2 = "SELL" if position['Action2'] == 'BUY' else "BUY"
            
            order1 = self.api.place_order(fut1, qty, exit_action1)
            if not order1:
                print(f"❌ Exit Order 1 Failed for {ticker1}")
                return None
            
            order2 = self.api.place_order(fut2, qty, exit_action2)
            if not order2:
                print(f"❌ Exit Order 2 Failed for {ticker2}")
                return None
            
            # Update position status
            position['Status'] = 'CLOSED'
            position['Exit_Date'] = datetime.now()
            position['Exit_Price_1'] = price1
            position['Exit_Price_2'] = price2
            position['Exit_Reason'] = exit_reason
            position['Total_PnL'] = total_pnl
            
            self.closed_positions.append(position)
            print(f"✅ Exit Complete: {ticker1}-{ticker2}")
            print(f"   P&L: ₹{total_pnl:.2f}")
            print("=" * 60)
            
            return position
        
        # Update if holding
        print(f"📊 HOLD: {ticker1}-{ticker2} | P&L: ₹{total_pnl:.2f} | Days: {hold_days}")
        return None

# ==================== MAIN SYSTEM ====================
class PairTradingSystem:
    def __init__(self):
        self.api = AngelOneAPI()
        self.signal_reader = SignalReader(EXCEL_FILE)
        self.entry_manager = EntryManager(self.api)
        self.exit_manager = ExitManager(self.api)
        
    def run(self):
        """Main execution loop"""
        print("=" * 60)
        print("🚀 PAIR TRADING SYSTEM V3")
        print("   Excel Based + Angel One Futures")
        print("=" * 60)
        
        # Connect to Angel One
        print("\n🔌 Connecting to Angel One...")
        if not self.api.connect():
            print("❌ Could not connect to Angel One")
            return
        
        # Read signals from Excel
        print(f"\n📂 Reading signals from: {EXCEL_FILE}")
        signals = self.signal_reader.read_signals()
        
        if not signals:
            print("❌ No signals found in Excel")
            return
        
        # Show signals
        print("\n📊 SIGNALS FROM EXCEL:")
        for i, signal in enumerate(signals, 1):
            print(f"   {i}. {signal['Ticker1']} - {signal['Ticker2']}")
            print(f"      Z-Score: {signal['Z_Score']:.2f}")
            print(f"      Action: {signal['Signal']}")
        
        # Entry
        print("\n" + "=" * 60)
        print("📈 EXECUTING ENTRIES")
        print("=" * 60)
        
        for signal in signals[:3]:  # Only first 3 pairs
            position = self.entry_manager.enter_trade(signal)
            if position:
                print(f"✅ Position Active: {position['Ticker1']}-{position['Ticker2']}")
        
        # Continuous monitoring for exit
        print("\n" + "=" * 60)
        print("📊 MONITORING POSITIONS")
        print("=" * 60)
        
        while self.entry_manager.active_positions:
            print(f"\n⏰ Checking {len(self.entry_manager.active_positions)} active positions at {datetime.now().strftime('%H:%M:%S')}")
            
            # Check each position
            for position in self.entry_manager.active_positions[:]:
                exited = self.exit_manager.check_and_exit(position)
                if exited:
                    # Remove from active positions
                    self.entry_manager.active_positions.remove(position)
            
            # Wait before next check (30 seconds)
            if self.entry_manager.active_positions:
                time.sleep(30)
        
        # Show summary
        print("\n" + "=" * 60)
        print("📊 TRADING SUMMARY")
        print("=" * 60)
        
        if self.exit_manager.closed_positions:
            df_summary = pd.DataFrame(self.exit_manager.closed_positions)
            print(df_summary[['Ticker1', 'Ticker2', 'Exit_Reason', 'Total_PnL']].to_string(index=False))
            
            total_pnl = df_summary['Total_PnL'].sum()
            print(f"\nTotal P&L: ₹{total_pnl:.2f}")
        else:
            print("No positions closed yet")

# ==================== RUN ====================
if __name__ == "__main__":
    system = PairTradingSystem()
    system.run()