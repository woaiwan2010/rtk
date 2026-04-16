"""
许可证完整性保护模块
提供：许可证数据签名/验证、时间一致性检查
"""

import hashlib
import json
import time
import logging

logger = logging.getLogger(__name__)

_last_check_time = 0.0
_SIGN_SECRET = b"CT_INTEGRITY_2024_v1"


def check_time_tampering():
    """检测系统时间是否被回拨（超过5分钟视为异常）"""
    global _last_check_time
    now = time.time()
    if _last_check_time > 0 and now < _last_check_time - 300:
        logger.warning("System time rollback detected!")
        return True
    _last_check_time = now
    return False


def is_tampered():
    """兼容接口：始终返回 False（已移除调试器检测）"""
    return False


def sign_license_data(data: dict) -> str:
    """对许可证数据签名（密钥在前）"""
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(_SIGN_SECRET + canonical.encode("utf-8")).hexdigest()


def verify_license_signature(data: dict, signature: str) -> bool:
    """验证许可证数据签名"""
    expected = sign_license_data(data)
    return _constant_time_compare(expected, signature)


def _constant_time_compare(a: str, b: str) -> bool:
    """恒定时间字符串比较，防止时序侧信道攻击"""
    if len(a) != len(b):
        return False
    result = 0
    for x, y in zip(a.encode(), b.encode()):
        result |= x ^ y
    return result == 0


def initialize():
    """初始化模块（建立时间基线）"""
    check_time_tampering()
    logger.info("Integrity protection initialized")


def shutdown():
    """停止防护（兼容接口）"""
    pass
