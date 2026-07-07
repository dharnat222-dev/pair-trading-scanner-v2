import os

API_KEY = os.getenv("ANGEL_API_KEY")
CLIENT_ID = os.getenv("ANGEL_CLIENT_ID")
PIN = os.getenv("ANGEL_PIN")
TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET")

print("================================")
print("PAIR TRADING SCANNER V2")
print("================================")
print()

print("ANGEL ONE LOGIN")
print("----------------")

if API_KEY:
    print("✓ API KEY Loaded")
else:
    print("✗ API KEY Missing")

if CLIENT_ID:
    print("✓ CLIENT ID Loaded")
else:
    print("✗ CLIENT ID Missing")

if PIN:
    print("✓ PIN Loaded")
else:
    print("✗ PIN Missing")

if TOTP_SECRET:
    print("✓ TOTP Loaded")
else:
    print("✗ TOTP Missing")
