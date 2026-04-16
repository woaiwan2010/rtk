"""快速测试 Web UI 接口 — 三分类版"""
import requests, json, pathlib

lines = []
def log(msg):
    lines.append(msg)

BASE = "http://127.0.0.1:5000"
TOKEN = "change-me-in-production"
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
s = requests.Session()

# 1. 登录
r = s.post(f"{BASE}/login", data={"username": "admin", "password": "admin123"})
log(f"[Login] redirect={r.url}")

# 2. Dashboard
r = s.get(f"{BASE}/dashboard")
log(f"[Dashboard] status={r.status_code} len={len(r.text)}")
assert "tab-unsold" in r.text, "Missing unsold tab"
assert "tab-sold" in r.text, "Missing sold tab"
assert "tab-expired" in r.text, "Missing expired tab"
log("[Dashboard] 三个标签页都存在 ✓")

# 3. 生成2个授权码
codes = []
for i in range(2):
    r = s.post(f"{BASE}/dashboard/generate", json={
        "licenseType": "month", "duration": 1,
        "maxDevices": 3, "note": f"test-{i}"
    })
    d = r.json()
    codes.append(d["licenseCode"])
    log(f"[Generate] {d['licenseCode']}")

# 4. 列表检查 — 都应该在 unsold 状态
r = requests.get(f"{BASE}/api/admin/list", headers=HEADERS)
data = r.json()["data"]
log(f"[List] total={len(data)}")
for lic in data:
    log(f"  {lic['license_code']}  status={lic['status']}  max_dev={lic['max_devices']}")
    assert lic["status"] == "unsold", f"Expected unsold, got {lic['status']}"
log("[Status] 全部 unsold ✓")

# 5. 设置平台
r = requests.post(f"{BASE}/api/admin/set_platform/{codes[0]}",
    headers=HEADERS, json={"platform": "咸鱼"})
log(f"[SetPlatform] {r.json()}")

# 6. 续期 API
r = requests.post(f"{BASE}/api/admin/renew/{codes[1]}",
    headers=HEADERS, json={"days": 60})
log(f"[Renew] {r.json()}")

# 7. 刷新 dashboard 检查渲染
r = s.get(f"{BASE}/dashboard")
log(f"[Dashboard refresh] status={r.status_code} has_copyCode={'copyCode' in r.text}")

log("\n=== All tests passed ===")
out = "\n".join(lines)
pathlib.Path("test_result.txt").write_text(out, encoding="utf-8")
print(out)
