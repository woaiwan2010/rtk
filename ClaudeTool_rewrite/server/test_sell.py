import requests, json, time, hashlib, hmac, sys

S = requests.Session()
B = "http://127.0.0.1:5000"
H = {"Authorization": "Bearer change-me-in-production", "Content-Type": "application/json"}
out = []

def log(msg):
    out.append(msg)
    print(msg, flush=True)

# 1. Login
r = S.post(B + "/login", data={"username": "admin", "password": "admin123"})
log(f"1. Login: {r.status_code}")

# 2. Generate license (month)
r = S.post(B + "/dashboard/generate",
           json={"licenseType": "month", "duration": 1, "maxDevices": 3, "note": "sell test"},
           headers={"Content-Type": "application/json"})
d = r.json()
c1 = d.get("licenseCode", "")
log(f"2. Gen1: {c1}")

# 3. Sell API
r = requests.post(B + "/api/admin/sell/" + c1, json={"platform": "咸鱼"}, headers=H)
log(f"3. Sell: {r.json()}")

# 4. Try sell again (should fail - already sold)
r = requests.post(B + "/api/admin/sell/" + c1, json={"platform": "咸鱼"}, headers=H)
log(f"4. Sell again: {r.json()}")

# 5. Generate another (year)
r = S.post(B + "/dashboard/generate",
           json={"licenseType": "year", "duration": 1, "maxDevices": 2, "note": "activate test"},
           headers={"Content-Type": "application/json"})
d2 = r.json()
c2 = d2.get("licenseCode", "")
log(f"5. Gen2: {c2}")

# 6. Activate (device bind)
ts = str(int(time.time() * 1000))
nonce = "test-nonce-12345"
payload = {"code": c2, "machineId": "TESTM001", "machineName": "TestPC"}
body_str = json.dumps(payload, separators=(",", ":"), sort_keys=True)
sig_payload = ts + nonce + body_str
sig = hmac.new(b"CT_HMAC_2024_ClientSecretKey", sig_payload.encode(), hashlib.sha256).hexdigest()
r = requests.post(B + "/api/client/activate", data=body_str,
                  headers={"Content-Type": "application/json", "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": sig})
log(f"6. Activate: {r.status_code} {r.json()}")

# 7. Check states
r = requests.get(B + "/api/admin/list", headers=H)
lics = r.json().get("licenses", [])
for l in lics:
    log(f"   {l['license_code'][:16]} s={l['status']} p={l.get('platform','')} dd={l.get('duration_days','')}")

with open("test_sell_result.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
log("Done!")
