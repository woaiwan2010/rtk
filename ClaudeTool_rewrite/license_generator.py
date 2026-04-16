"""
ClaudeTool 离线授权码生成器
生成绑定机器ID的离线许可证文件，支持天/月/年有效期。
"""

import hashlib
import json
import os
import random
import string
import time
import uuid
from datetime import datetime, timedelta
from urllib.request import Request, urlopen
from urllib.error import URLError

# 与原始 exe 中 anti_tamper.py 保持一致的签名密钥
_SIGN_SECRET = b"CT_INTEGRITY_2024_v1"

# 授权码前缀
_CODE_PREFIX = "CT"


def sign_license_data(data: dict) -> str:
    """对许可证数据签名（与 anti_tamper.py 算法一致，密钥在前）"""
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(
        _SIGN_SECRET + canonical.encode("utf-8")
    ).hexdigest()


def generate_license_code() -> str:
    """生成 CT-XXXX-XXXX-XXXX 格式的授权码"""
    chars = string.ascii_uppercase + string.digits
    segments = [
        "".join(random.choices(chars, k=4))
        for _ in range(3)
    ]
    return f"{_CODE_PREFIX}-{'-'.join(segments)}"


def calc_expires_at(duration: int, unit: str) -> int:
    """计算过期时间戳（毫秒）"""
    now = datetime.now()
    if unit == "d":
        expires = now + timedelta(days=duration)
    elif unit == "m":
        expires = now + timedelta(days=duration * 30)
    elif unit == "y":
        expires = now + timedelta(days=duration * 365)
    else:
        raise ValueError(f"不支持的时间单位: {unit}")
    return int(expires.timestamp() * 1000)


def generate_license(machine_id: str, duration: int, unit: str,
                     output_dir: str = None) -> dict:
    """生成离线授权许可证文件"""
    code = generate_license_code()
    expires_at = calc_expires_at(duration, unit)

    unit_type_map = {"d": "day", "m": "month", "y": "year"}

    license_data = {
        "activationId": hashlib.md5(
            f"{code}{machine_id}{time.time()}".encode()
        ).hexdigest(),
        "expiresAt": expires_at,
        "lastVerified": int(time.time() * 1000),
        "licenseCode": code,
        "licenseType": unit_type_map.get(unit, "month"),
        "machineId": machine_id,
    }

    sig = sign_license_data(license_data)
    license_file = dict(license_data)
    license_file["_sig"] = sig

    out_path = os.path.join(output_dir or ".", "license.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(license_file, f, ensure_ascii=False, indent=2)

    return {"path": out_path, "code": code, "data": license_data}


def generate_machine_id() -> str:
    """生成机器ID（与 license_client.get_machine_id 一致）"""
    return hashlib.sha256(uuid.uuid4().hex.encode()).hexdigest()


def generate_for_new_machine(duration: int, unit: str,
                             output_dir: str = None) -> dict:
    """为全新电脑生成 .machine_id + license.json"""
    out = output_dir or "."
    os.makedirs(out, exist_ok=True)

    machine_id = generate_machine_id()
    mid_path = os.path.join(out, ".machine_id")
    with open(mid_path, "w", encoding="utf-8") as f:
        f.write(machine_id)

    result = generate_license(machine_id, duration, unit, out)
    result["machine_id_path"] = mid_path
    result["machine_id"] = machine_id
    return result


def register_to_server(license_data: dict, server_url: str,
                       admin_token: str) -> bool:
    """将生成的许可证注册到验证服务器"""
    url = server_url.rstrip("/") + "/api/admin/register"
    payload = json.dumps(license_data).encode("utf-8")
    req = Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {admin_token}")
    try:
        resp = urlopen(req, timeout=10)
        result = json.loads(resp.read().decode("utf-8"))
        return result.get("code") == 200
    except URLError as e:
        print(f"⚠️  注册到服务器失败: {e}")
        return False


def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="ClaudeTool 离线授权码生成器"
    )
    parser.add_argument(
        "machine_id", nargs="?", default=None,
        help="目标机器ID（省略时配合 --new）"
    )
    parser.add_argument(
        "-n", "--new", action="store_true",
        help="为全新电脑生成（.machine_id + license.json）"
    )
    parser.add_argument(
        "-d", "--duration", type=int, default=30,
        help="有效期数量（默认30）"
    )
    parser.add_argument(
        "-u", "--unit", choices=["d", "m", "y"], default="d",
        help="d=天, m=月, y=年（默认: d）"
    )
    parser.add_argument(
        "-o", "--output", default=None, help="输出目录"
    )
    parser.add_argument(
        "-s", "--server", default=None,
        help="验证服务器地址（如 http://localhost:5000），生成后自动注册"
    )
    parser.add_argument(
        "-t", "--token", default="change-me-in-production",
        help="服务器管理员 token"
    )
    args = parser.parse_args()

    if not args.new and not args.machine_id:
        parser.error("请提供 machine_id 或使用 --new")

    unit_map = {"d": "天", "m": "月", "y": "年"}

    if args.new:
        result = generate_for_new_machine(
            args.duration, args.unit, args.output
        )
        expires_dt = datetime.fromtimestamp(
            result["data"]["expiresAt"] / 1000
        )
        print(f"✅ 新机器授权包已生成")
        print(f"   授权码:     {result['code']}")
        print(f"   机器ID:     {result['machine_id'][:16]}...")
        print(f"   有效期:     {args.duration}{unit_map[args.unit]}")
        print(f"   到期时间:   {expires_dt:%Y-%m-%d %H:%M:%S}")
        print(f"   license:    {result['path']}")
        print(f"   machine_id: {result['machine_id_path']}")
        print(f"\n📋 将以下两个文件复制到目标电脑 ~/.claude-tool/:")
        print(f"   1. .machine_id")
        print(f"   2. license.json")

        if args.server:
            ok = register_to_server(result["data"], args.server, args.token)
            print(f"\n{'✅' if ok else '❌'} 服务器注册: {'成功' if ok else '失败'}")
    else:
        result = generate_license(
            args.machine_id, args.duration, args.unit, args.output
        )
        expires_dt = datetime.fromtimestamp(
            result["data"]["expiresAt"] / 1000
        )
        print(f"✅ 授权码已生成")
        print(f"   授权码:   {result['code']}")
        print(f"   机器ID:   {args.machine_id[:16]}...")
        print(f"   有效期:   {args.duration}{unit_map[args.unit]}")
        print(f"   到期时间: {expires_dt:%Y-%m-%d %H:%M:%S}")
        print(f"   文件:     {result['path']}")
        print(f"\n📋 复制 license.json 到 ~/.claude-tool/")

        if args.server:
            ok = register_to_server(result["data"], args.server, args.token)
            print(f"\n{'✅' if ok else '❌'} 服务器注册: {'成功' if ok else '失败'}")


if __name__ == "__main__":
    main()
