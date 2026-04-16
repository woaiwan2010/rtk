"""通知提示音 — 跨平台
优先使用 alarm.wav 文件，找不到时回退到生成 WAV
"""

import io
import math
import os
import struct
import sys
import wave
import logging
import threading

logger = logging.getLogger(__name__)

_wav_cache: bytes = b""


def _is_packaged():
    """Detect packaged exe (PyInstaller or Nuitka)"""
    if getattr(sys, "frozen", False):
        return True
    try:
        return bool(getattr(sys, "__compiled__"))
    except NameError:
        return False


def _find_alarm_wav():
    """查找 alarm.wav 文件路径"""
    base_dir = getattr(sys, "_MEIPASS", None)
    if base_dir:
        alarm_path = os.path.join(base_dir, "alarm.wav")
        if os.path.isfile(alarm_path):
            return alarm_path

    if _is_packaged():
        alarm_path = os.path.join(os.path.dirname(sys.executable), "alarm.wav")
    else:
        alarm_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alarm.wav")

    if os.path.isfile(alarm_path):
        return alarm_path
    return None


def _load_alarm_wav():
    """加载 alarm.wav 文件"""
    path = _find_alarm_wav()
    if path:
        try:
            with open(path, "rb") as f:
                return f.read()
        except Exception:
            logger.debug("Failed to load alarm.wav")
    return None


def _generate_wav():
    """生成可爱风格的八音盒提示音乐 — 约1.2秒的愉悦旋律"""
    global _wav_cache
    if _wav_cache:
        return _wav_cache

    sample_rate = 44100
    samples = []
    # 八音盒旋律音符 (频率Hz, 时长秒)
    notes = [
        (1047, 0.12),  # C6
        (1319, 0.12),  # E6
        (1568, 0.12),  # G6
        (2093, 0.18),  # C7
        (1568, 0.10),  # G6
        (1319, 0.10),  # E6
        (1047, 0.10),  # C6
        (1568, 0.20),  # G6
    ]

    for freq, dur in notes:
        n_samples = int(sample_rate * dur)
        for i in range(n_samples):
            t = i / sample_rate
            # 指数衰减包络，模拟八音盒音色
            envelope = math.exp(-6 * t / dur) * 0.5
            tone = envelope * math.sin(2 * math.pi * freq * t)
            samples.append(max(-1, min(32767, int(tone * 32767))))

    buf = io.BytesIO()
    with wave.open(buf, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))

    _wav_cache = buf.getvalue()
    return _wav_cache


def play():
    """异步播放提示音（非阻塞）"""
    threading.Thread(target=_play_sync, daemon=True).start()


def _play_sync():
    """同步播放提示音"""
    wav_data = _load_alarm_wav() or _generate_wav()
    try:
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(wav_data, winsound.SND_MEMORY)
        elif sys.platform == "darwin":
            import subprocess
            import tempfile
            import time
            tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
            tmp.write(wav_data)
            tmp.close()
            subprocess.Popen(["afplay", tmp.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(2)
            os.unlink(tmp.name)
        else:
            logger.debug("Notification sound not supported on this platform")
    except Exception:
        logger.debug("Failed to play notification")
