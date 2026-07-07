# login.py
"""
Angel One SmartAPI Login Module for Professional Pair Trading Scanner V5.
Handles authentication and provides client object for API interactions.
"""

import pyotp
from SmartApi import SmartConnect
import logging
from config import (
    CLIENT_ID, API_KEY, PIN, TOTP_SECRET
)

logger = logging.getLogger(__name__)

def login():
    """
    Existing login() function - kept with exact signature and return format.
    Returns: (obj, jwt_token, refresh_token, feed_token)
    """
    try:
        obj = SmartConnect(api_key=API_KEY)
        
        # Generate TOTP
        totp = pyotp.TOTP(TOTP_SECRET).now()
        
        # Login
        data = obj.generateSession(CLIENT_ID, PIN, totp)
        
        if data.get('status') is False:
            logger.error(f"Login failed: {data.get('message')}")
            return None, None, None, None
            
        # Extract tokens
        jwt_token = data['data']['jwtToken']
        refresh_token = data['data']['refreshToken']
        feed_token = data['data']['feedToken']
        
        # Set tokens on client
        obj.setAccessToken(jwt_token)
        obj.setRefreshToken(refresh_token)
        
        logger.info("Successfully logged in to Angel One SmartAPI")
        return obj, jwt_token, refresh_token, feed_token
        
    except Exception as e:
        logger.error(f"Login error: {e}")
        return None, None, None, None


def get_angel_client():
    """
    New function for scanner.py V5.
    Internally calls existing login() and returns only the client object (obj).
    Maintains full backward compatibility.
    """
    logger.info("Getting Angel One client via get_angel_client()...")
    obj, jwt_token, refresh_token, feed_token = login()
    
    if obj is None:
        logger.warning("Failed to obtain Angel One client. Check credentials in config.py")
    
    return obj


# Optional: Test function
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("Testing Angel One login...")
    client = get_angel_client()
    if client:
        print("✅ Login successful - Client object ready")
        try:
            profile = client.getProfile()
            print(f"Connected as: {profile.get('data', {}).get('clientName', 'Unknown')}")
        except Exception as e:
            print(f"Profile fetch test: {e}")
    else:
        print("❌ Login failed. Please verify credentials and TOTP_SECRET.")
