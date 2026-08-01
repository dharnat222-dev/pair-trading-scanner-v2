"""
Angel One API Wrapper - V18 (Optimized Token Lookup)
================================================================================
Fixes:
1. Token dictionary built ONCE after login (no repeated DataFrame filtering)
2. Retry reduced to 1 (max_retries = 1)
3. No time.sleep(1) on failures
4. Instrument master cached to disk (loads fast on subsequent runs)
5. 100% compatible with existing scanner.py and pair_engine.py
"""

import pandas as pd
import numpy as np
import os
import time
import requests
import json
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# Try to import SmartConnect
try:
    from SmartApi import SmartConnect
    print("✅ Imported SmartConnect from SmartApi")
except ImportError:
    print("❌ SmartConnect not found. Please install: pip install SmartApi")
    SmartConnect = None

class AngelAPI:
    def __init__(self):
        """Initialize Angel API with SmartConnect"""
        if SmartConnect is None:
            raise ImportError("SmartConnect not available. Install SmartApi")
        
        # Get credentials from environment
        self.api_key = os.getenv('ANGEL_API_KEY')
        self.client_id = os.getenv('ANGEL_CLIENT_ID')
        self.password = os.getenv('ANGEL_PASSWORD')
        self.totp_secret = os.getenv('ANGEL_TOTP_SECRET')
        
        if not all([self.api_key, self.client_id, self.password]):
            raise ValueError("Missing Angel One credentials in environment")
        
        # Initialize SmartConnect
        self.obj = SmartConnect(api_key=self.api_key)
        self.is_login = False
        
        # Token cache (built once)
        self.token_map = None
        self.expiry_map = None
        self.instrument_df = None
        
        # Cache file
        self.cache_file = "instrument_cache.pkl"
        
        print("🔧 AngelAPI initialized (V18 - Optimized Token Lookup)")

    def login(self):
        """Login to Angel One and build token dictionary"""
        if self.is_login:
            return True
        
        try:
            print("🔐 Logging into Angel One...")
            
            # Generate TOTP if secret is available
            totp_value = None
            if self.totp_secret:
                try:
                    import pyotp
                    totp_value = pyotp.TOTP(self.totp_secret).now()
                    print(f"🔑 TOTP generated: {totp_value}")
                except:
                    print("⚠️ TOTP generation failed, trying without...")
            
            # Login using SmartConnect
            response = self.obj.generateSession(
                clientCode=self.client_id,
                password=self.password,
                totp=totp_value
            )
            
            if response.get('status'):
                self.is_login = True
                print("✅ Angel One login successful")
                
                # Build token dictionary after login
                self._build_token_dictionary()
                return True
            else:
                print(f"❌ Login failed: {response}")
                return False
                
        except Exception as e:
            print(f"❌ Login exception: {e}")
            return False

    def _build_token_dictionary(self):
        """
        Build token lookup dictionary from instrument master.
        This runs ONCE after login. No repeated DataFrame filtering.
        """
        print("📥 Building token dictionary...")
        
        # Try to load from cache first
        if os.path.exists(self.cache_file):
            try:
                import pickle
                with open(self.cache_file, 'rb') as f:
                    data = pickle.load(f)
                    self.token_map = data['token_map']
                    self.expiry_map = data['expiry_map']
                    self.instrument_df = data.get('instrument_df', None)
                print(f"✅ Token dictionary loaded from cache: {len(self.token_map)} symbols")
                return
            except Exception as e:
                print(f"⚠️ Cache load failed: {e}")
        
        # Build from API
        try:
            # Get instrument master from API
            if hasattr(self.obj, 'get_instrument_list'):
                df = self.obj.get_instrument_list(exchange="NFO")
            else:
                # Fallback: download from URL
                url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
                resp = requests.get(url, timeout=30)
                data = resp.json()
                df = pd.DataFrame(data)
            
            if df is None or df.empty:
                print("❌ Failed to get instrument master")
                return
            
            print(f"📊 Instrument master: {len(df)} rows")
            
            # Filter for NFO Futures
            futures_df = df[
                (df['exch_seg'] == 'NFO') & 
                (df['instrumenttype'] == 'FUTSTK')
            ].copy()
            
            print(f"📊 Futures stocks: {len(futures_df)}")
            
            # Build token map: {symbol: token}
            token_map = {}
            expiry_map = {}
            
            # Process each row
            for _, row in futures_df.iterrows():
                symbol = row.get('name', row.get('symbol'))
                token = row.get('token')
                expiry = row.get('expiry')
                
                if symbol and token:
                    token_map[symbol] = token
                    if expiry:
                        expiry_map[symbol] = expiry
            
            self.token_map = token_map
            self.expiry_map = expiry_map
            self.instrument_df = futures_df
            
            # Save to cache
            try:
                import pickle
                with open(self.cache_file, 'wb') as f:
                    pickle.dump({
                        'token_map': token_map,
                        'expiry_map': expiry_map,
                        'instrument_df': futures_df
                    }, f)
                print(f"✅ Token dictionary saved to cache: {len(token_map)} symbols")
            except:
                pass
            
            print(f"✅ Token dictionary built: {len(token_map)} symbols")
            
        except Exception as e:
            print(f"❌ Error building token dictionary: {e}")

    def get_historical_data(self, symbol, exchange="NFO", interval="ONE_DAY", 
                            from_date=None, to_date=None, max_retries=1):
        """
        Fetch historical data for a given symbol.
        Optimized: uses token_map dictionary (O(1) lookup).
        """
        if not self.is_login:
            if not self.login():
                return pd.DataFrame()
        
        # Ensure token map is built
        if self.token_map is None:
            self._build_token_dictionary()
            if self.token_map is None:
                return pd.DataFrame()
        
        # Get token from map (O(1) lookup - FAST!)
        token = self.token_map.get(symbol)
        if token is None:
            print(f"⚠️ {symbol}: Token not found")
            return pd.DataFrame()
        
        # Prepare dates
        if from_date is None:
            from_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
        if to_date is None:
            to_date = datetime.now().strftime("%Y-%m-%d")
        
        # Fetch historical data with retry
        for attempt in range(max_retries):
            try:
                params = {
                    'exchange': exchange,
                    'symboltoken': token,
                    'fromdate': from_date,
                    'todate': to_date,
                    'interval': interval
                }
                
                if hasattr(self.obj, 'getHistoricalData'):
                    data = self.obj.getHistoricalData(**params)
                else:
                    # Fallback
                    print(f"⚠️ getHistoricalData method not found")
                    return pd.DataFrame()
                
                if data and 'data' in data:
                    df = pd.DataFrame(data['data'])
                    if not df.empty:
                        df['datetime'] = pd.to_datetime(df['datetime'])
                        df.set_index('datetime', inplace=True)
                        # Standardize column names
                        rename_map = {
                            'open': 'open', 'high': 'high', 
                            'low': 'low', 'close': 'close', 
                            'volume': 'volume'
                        }
                        # Only rename columns that exist
                        rename_existing = {k: v for k, v in rename_map.items() if k in df.columns}
                        if rename_existing:
                            df.rename(columns=rename_existing, inplace=True)
                        return df
                return pd.DataFrame()
                
            except Exception as e:
                if attempt < max_retries - 1:
                    continue
                print(f"⚠️ get_historical_data error for {symbol}: {e}")
                return pd.DataFrame()
        
        return pd.DataFrame()

    def get_current_contract(self, symbol):
        """Get the current futures contract token for a symbol"""
        if self.token_map is None:
            self._build_token_dictionary()
        
        token = self.token_map.get(symbol)
        if token:
            expiry = self.expiry_map.get(symbol)
            return {'token': token, 'expiry': expiry}
        return None

    def logout(self):
        """Logout from Angel One"""
        try:
            if self.obj:
                self.obj.logout()
            self.is_login = False
            print("✅ Logged out")
        except:
            pass

    def clear_cache(self):
        """Clear instrument cache"""
        if os.path.exists(self.cache_file):
            os.remove(self.cache_file)
            self.token_map = None
            self.expiry_map = None
            print("✅ Cache cleared")