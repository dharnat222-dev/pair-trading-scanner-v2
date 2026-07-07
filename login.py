from SmartApi import SmartConnect
import pyotp

from config import API_KEY, CLIENT_ID, PIN, TOTP_SECRET

def login():
    print("==============================")
    print("ANGEL ONE LOGIN")
    print("==============================")

    obj = SmartConnect(api_key=API_KEY)

    totp = pyotp.TOTP(TOTP_SECRET).now()

    data = obj.generateSession(
        CLIENT_ID,
        PIN,
        totp
    )

    if data["status"]:
        print("✅ Login Successful")
        return obj

    else:
        print("❌ Login Failed")
        print(data)
        return None
