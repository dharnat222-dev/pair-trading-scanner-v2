from SmartApi import SmartConnect
import pyotp
from config import API_KEY, CLIENT_ID, PIN, TOTP_SECRET

def login():
    print("================================")
    print("ANGEL ONE LOGIN")
    print("================================")

    obj = SmartConnect(api_key=API_KEY)

    data = obj.generateSession(
        CLIENT_ID,
        PIN,
        pyotp.TOTP(TOTP_SECRET).now()
    )

    if data["status"]:
        print("✅ Login Successful")

        jwt_token = data["data"]["jwtToken"]
        refresh_token = data["data"]["refreshToken"]
        feed_token = obj.getfeedToken()

        return obj, jwt_token, refresh_token, feed_token

    else:
        print("❌ Login Failed")
        print(data)
        return None
