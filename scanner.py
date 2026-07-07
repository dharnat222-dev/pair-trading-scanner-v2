from login import login

print("================================")
print("PAIR TRADING SCANNER V2")
print("================================")

obj, jwt_token, refresh_token, feed_token = login()

print("================================")
print("SCANNER STARTED")
print("================================")

print("JWT Token:", jwt_token)
print("Feed Token:", feed_token)

profile = obj.getProfile(refresh_token)

print("================================")
print("PROFILE")
print(profile)
print("================================")
