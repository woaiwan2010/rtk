import hashlib, json

SECRET = "ClaudeTool2024IntegrityProtectionKey"

data = {
    "machineId": "4585d518850b0165f1d6bfd4ba019c7d95bf1f60d0f5a010073a84452a6df44b",
    "activationId": 128,
    "expiresAt": 1778594231000,
    "lastVerified": 1776186009315,
    "licenseCode": "CT-RD2A-BKFJ-8RVX",
    "licenseType": "month"
}

canonical = json.dumps(data, sort_keys=True, ensure_ascii=False)
print("canonical:", canonical)
sig = hashlib.sha256(canonical.encode("utf-8") + SECRET.encode("utf-8")).hexdigest()
expected = "e25ad251f15908fa3724350ec549d04b59ab92c30a541af377112a551724d0f2"
print("computed:", sig)
print("expected:", expected)
print("match:", sig == expected)
