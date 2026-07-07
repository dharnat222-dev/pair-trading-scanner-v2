from login import login

print("================================")
print("PAIR TRADING SCANNER V2")
print("================================")

obj = login()

print("================================")
print("SCANNER STARTED")
print("================================")

profile = obj.getProfile()

print(profile)
