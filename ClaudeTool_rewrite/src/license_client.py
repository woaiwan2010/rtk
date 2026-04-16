"""
激活码客户端模块 — ClaudeTool.exe 激活验证
"""

import hashlib
import hmac
import json
import logging
import os
import platform
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta
from urllib.request import Request, urlopen
from urllib.error import URLError

logger = logging.getLogger(__name__)

_DATA_DIR = os.path.join(os.path.expanduser("~"), ".claude-tool")
_LICENSE_FILE = os.path.join(_DATA_DIR, "license.json")
_MACHINE_ID_FILE = os.path.join(_DATA_DIR, ".machine_id")

_SERVER_URL = os.environ.get("CT_SERVER_URL", "https://www.zsmeter.com/ct-sys")
_HMAC_SECRET = "CT_HMAC_2024_ClientSecretKey"
_HEARTBEAT_INTERVAL = 900  # 15 分钟
_GRACE_PERIOD_HOURS = 24

CLIENT_VERSION = "1.4.3"


def get_machine_id():
    """
    获取设备标识: 优先使用已缓存的 machine_id 文件（兼容旧版本），
    新安装则生成随机 UUID 并持久化。
    不访问注册表、MAC 地址等硬件信息，避免触发杀毒软件。
    """
    try:
        os.makedirs(_DATA_DIR, exist_ok=True)
    except Exception:
        pass

    if os.path.exists(_MACHINE_ID_FILE):
        try:
            with open(_MACHINE_ID_FILE, "r") as f:
                cached_id = f.read().strip()
                if len(cached_id) >= 32:
                    return cached_id
        except Exception:
            pass

    # 生成新 ID
    machine_id = hashlib.sha256(uuid.uuid4().hex.encode()).hexdigest()
    try:
        with open(_MACHINE_ID_FILE, "w") as f:
            f.write(machine_id)
    except Exception:
        pass
    return machine_id


def get_machine_name():
    """获取设备名称"""
    return f"{socket.gethostname()} ({platform.system()} {platform.release()})"


def _sign_request(body_bytes):
    """生成 HMAC-SHA256 签名头"""
    timestamp = str(int(time.time() * 1000))
    nonce = uuid.uuid4().hex
    body_str = body_bytes.decode("utf-8") if body_bytes else ""
    payload = f"{timestamp}{nonce}{body_str}"
    signature = hmac.new(
        _HMAC_SECRET.encode(), payload.encode(), hashlib.sha256
    ).hexdigest()
    return timestamp, nonce, signature


def _api_post(path, data):
    """调用服务端API（带 HMAC 签名 + 版本头）"""
    url = _SERVER_URL.rstrip("/") + path
    payload = json.dumps(data).encode("utf-8")
    timestamp, nonce, signature = _sign_request(payload)

    req = Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Timestamp", timestamp)
    req.add_header("X-Nonce", nonce)
    req.add_header("X-Signature", signature)
    req.add_header("X-Client-Version", CLIENT_VERSION)

    try:
        resp = urlopen(req, timeout=5)
        return json.loads(resp.read().decode("utf-8"))
    except URLError as e:
        logger.warning(f"API call failed: {path} - {e}")
        return None
    except Exception as e:
        logger.error(f"API error: {e}")
        return None


def _load_local_license():
    """加载本地缓存的许可信息（带签名验证）"""
    if not os.path.exists(_LICENSE_FILE):
        return None
    try:
        with open(_LICENSE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 签名验证
        sig = data.pop("_sig", "")
        try:
            from src.anti_tamper import verify_license_signature
            if not verify_license_signature(data, sig):
                logger.warning("License file signature mismatch — possible tampering")
                _clear_local_license()
                return None
        except ImportError:
            pass
        return data
    except Exception:
        return None


def _save_local_license(data):
    """保存许可信息到本地（带签名）"""
    try:
        os.makedirs(_DATA_DIR, exist_ok=True)
        try:
            from src.anti_tamper import sign_license_data
            data_to_save = dict(data)
            sig = sign_license_data(data_to_save)
            data_to_save["_sig"] = sig
        except ImportError:
            data_to_save = data

        with open(_LICENSE_FILE, "w", encoding="utf-8") as f:
            json.dump(data_to_save, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _clear_local_license():
    """清除本地许可信息"""
    try:
        if os.path.exists(_LICENSE_FILE):
            os.remove(_LICENSE_FILE)
    except OSError:
        pass


def activate(code):
    """
    激活码激活
    返回: (success: bool, message: str, expires_at: datetime|None)
    """
    machine_id = get_machine_id()
    machine_name = get_machine_name()

    result = _api_post("/api/client/activate", {
        "code": code,
        "machineId": machine_id,
        "machineName": machine_name,
    })

    if result and result.get("code") == 200:
        data = result.get("data", {})
        expires_at = datetime.fromtimestamp(int(data.get("expiresAt", 0)) / 1000)
        _save_local_license({
            "activationId": data.get("activationId"),
            "expiresAt": data.get("expiresAt"),
            "lastVerified": int(time.time() * 1000),
            "licenseCode": code,
            "licenseType": data.get("licenseType", "month"),
            "machineId": machine_id,
        })
        return True, "激活成功", expires_at

    message = result.get("message", "激活失败") if result else "激活失败"
    return False, message, None


def verify():
    """
    验证当前设备是否有有效许可
    返回: (valid: bool, remaining_str: str, expires_at: datetime|None)
    第4个返回值表示是否为网络错误（区分真正过期 vs 网络异常）
    """
    # 反篡改检查
    try:
        from src.anti_tamper import is_tampered, check_time_tampering
        if is_tampered() or check_time_tampering():
            _clear_local_license()
            return False, "已过期", None, False
    except ImportError:
        pass

    machine_id = get_machine_id()
    result = _api_post("/api/client/verify", {"machineId": machine_id})

    if result and result.get("code") == 200:
        data = result.get("data", {})
        expires_at = datetime.fromtimestamp(int(data.get("expiresAt", 0)) / 1000)
        remaining_ms = data.get("remainingMs", 0)

        _save_local_license({
            "activationId": data.get("activationId"),
            "expiresAt": data.get("expiresAt"),
            "lastVerified": int(time.time() * 1000),
            "licenseCode": data.get("licenseCode", ""),
            "licenseType": data.get("licenseType", "month"),
            "machineId": machine_id,
        })

        remaining_str = _format_remaining(remaining_ms)
        return True, remaining_str, expires_at, False

    if result and result.get("code") == 401:
        # 服务器返回 401，尝试用保存的激活码重新激活
        local = _load_local_license()
        saved_code = local.get("licenseCode", "") if local else ""
        if saved_code:
            logger.info("Server returned 401, attempting auto-reactivate with saved code...")
            reactivate_result = _api_post("/api/client/activate", {
                "code": saved_code,
                "machineId": machine_id,
                "machineName": get_machine_name(),
            })
            if reactivate_result and reactivate_result.get("code") == 200:
                expires_at_ms = reactivate_result.get("data", {}).get("expiresAt", 0)
                _save_local_license({
                    "activationId": reactivate_result.get("data", {}).get("activationId"),
                    "expiresAt": expires_at_ms,
                    "lastVerified": int(time.time() * 1000),
                    "licenseCode": saved_code,
                    "licenseType": reactivate_result.get("data", {}).get("licenseType", "month"),
                    "machineId": machine_id,
                })
                logger.info(f"Auto-reactivate succeeded, expires: {expires_at_ms}")
                expires_at = datetime.fromtimestamp(int(expires_at_ms) / 1000)
                return True, _format_remaining(int(expires_at_ms) - int(time.time() * 1000)), expires_at, False
            logger.warning(f"Auto-reactivate failed: {reactivate_result}")

            # 检查本地缓存是否仍在宽限期内
            local = _load_local_license()
            if local:
                expires_at_ms = local.get("expiresAt", 0)
                now_ms = int(time.time() * 1000)
                if expires_at_ms > now_ms:
                    last_verified_ms = local.get("lastVerified", 0)
                    grace_ms = _GRACE_PERIOD_HOURS * 3600 * 1000
                    if (now_ms - last_verified_ms) < grace_ms:
                        remaining = int((expires_at_ms - now_ms) / 60000)
                        logger.warning(
                            f"Verify 401 + reactivate failed, but local expiresAt still valid ({remaining} min remaining). Using local cache."
                        )
                        return True, _format_remaining(expires_at_ms - now_ms) + " (离线)", None, False

        return False, "已过期", None, False

    # 网络错误
    local = _load_local_license()
    if local and local.get("expiresAt"):
        expires_at_ms = local.get("expiresAt", 0)
        now_ms = int(time.time() * 1000)
        if expires_at_ms > now_ms:
            remaining = int((expires_at_ms - now_ms) / 60000)
            logger.info(f"Network error, using local cache ({remaining} min remaining)")
            return True, _format_remaining(expires_at_ms - now_ms), None, True

    return False, "网络异常", None, True


def heartbeat():
    """
    发送心跳。
    返回: (success: bool, expired: bool)
    - success=True, expired=False: 正常
    - success=True, expired=True: 服务器明确返回已过期(401)且自动重新激活也失败
    - success=False, expired=False: 网络错误等
    """
    machine_id = get_machine_id()
    result = _api_post("/api/client/heartbeat", {"machineId": machine_id})

    if result and result.get("code") == 200:
        data = result.get("data", {})
        _save_local_license({
            "activationId": data.get("activationId"),
            "expiresAt": data.get("expiresAt"),
            "lastVerified": int(time.time() * 1000),
            "licenseCode": data.get("licenseCode", ""),
            "licenseType": data.get("licenseType", "month"),
            "machineId": machine_id,
        })
        return True, False

    if result and result.get("code") == 401:
        # 尝试自动重新激活
        local = _load_local_license()
        saved_code = local.get("licenseCode", "") if local else ""
        if saved_code:
            logger.info("Heartbeat 401, attempting auto-reactivate...")
            reactivate_result = _api_post("/api/client/activate", {
                "code": saved_code,
                "machineId": machine_id,
                "machineName": get_machine_name(),
            })
            if reactivate_result and reactivate_result.get("code") == 200:
                activation_id = reactivate_result.get("data", {}).get("activationId")
                _save_local_license({
                    "activationId": activation_id,
                    "expiresAt": reactivate_result.get("data", {}).get("expiresAt"),
                    "lastVerified": int(time.time() * 1000),
                    "licenseCode": saved_code,
                    "licenseType": reactivate_result.get("data", {}).get("licenseType", "month"),
                    "machineId": machine_id,
                })
                logger.info("Auto-reactivate from heartbeat succeeded")
                return True, False

        # 检查本地缓存
        local = _load_local_license()
        if local:
            expires_at_ms = local.get("expiresAt", 0)
            now_ms = int(time.time() * 1000)
            if expires_at_ms > now_ms:
                remaining = int((expires_at_ms - now_ms) / 60000)
                logger.warning(
                    f"Heartbeat 401 and auto-reactivate failed, but local license still valid (expires in {remaining} min). "
                    "Keeping local cache, will retry next heartbeat."
                )
                return True, False

        return True, True

    return False, False


def _format_remaining(remaining_ms):
    """格式化剩余时间"""
    if remaining_ms <= 0:
        return "已过期"
    total_seconds = remaining_ms / 1000
    days = int(total_seconds / 86400)
    hours = int((total_seconds % 86400) / 3600)
    minutes = int((total_seconds % 3600) / 60)
    if days > 0:
        return f"剩余 {days}天{hours}小时"
    if hours > 0:
        return f"剩余 {hours}小时{minutes}分钟"
    return f"剩余 {minutes}分钟"


def get_remaining_display():
    """获取剩余时间显示文本（用于UI）"""
    valid, remaining_str, _ = verify()
    return remaining_str


class HeartbeatThread:
    """后台心跳线程 — 15分钟间隔，检测过期自动回调"""

    def __init__(self, callback=None, expired_callback=None):
        self._running = False
        self._thread = None
        self._callback = callback
        self._expired_callback = expired_callback

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def _run(self):
        while self._running:
            try:
                success, expired = heartbeat()
                if expired:
                    logger.warning("Heartbeat detected expired license, triggering callback")
                    if self._expired_callback:
                        self._expired_callback()
                elif success and self._callback:
                    self._callback()
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")

            try:
                time.sleep(_HEARTBEAT_INTERVAL)
            except Exception:
                break
