"""自动升级模块 — 启动时检查版本，强制升级"""

import json
import logging
import os
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.error import URLError

logger = logging.getLogger(__name__)

_SERVER_URL = os.environ.get("CT_SERVER_URL", "https://www.zsmeter.com/ct-sys")


def _get_current_version():
    try:
        from src.license_client import CLIENT_VERSION
        return CLIENT_VERSION
    except ImportError:
        return "0.0.0"


def check_update():
    """
    检查是否需要升级。
    返回: (need_update: bool, info: dict|None)
    info 包含: latestVersion, downloadUrl, changelog, forceUpdate
    """
    current = _get_current_version()
    url = f"{_SERVER_URL}/api/public/version?current={current}"

    try:
        req = Request(url, method="GET")
        req.add_header("X-Client-Version", current)
        resp = urlopen(req, timeout=10)
        data = json.loads(resp.read().decode("utf-8"))

        if data.get("code") == 200:
            info = data.get("data", {})
            if info.get("forceUpdate"):
                logger.info(f"Forced update available: {info.get('latestVersion')}")
                return True, info
            if _compare_versions(current, info.get("latestVersion", "0.0.0")) < 0:
                logger.info(f"Optional update available: {info.get('latestVersion')}")
                return True, info

        return False, None
    except URLError:
        return False, None
    except Exception as e:
        logger.warning(f"版本检查失败: {e}")
        return False, None


def _compare_versions(v1, v2):
    """比较版本号: 返回负数表示v1<v2"""
    parts1 = [int(x) for x in v1.split(".")]
    parts2 = [int(x) for x in v2.split(".")]
    max_len = max(len(parts1), len(parts2))
    parts1.extend([0] * (max_len - len(parts1)))
    parts2.extend([0] * (max_len - len(parts2)))
    for a, b in zip(parts1, parts2):
        if a != b:
            return a - b
    return 0


def download_update(download_url, progress_callback=None):
    """
    下载新版本到临时目录。
    返回: 下载后的文件路径 或 None
    """
    if not download_url.startswith("http"):
        download_url = f"{_SERVER_URL}/{download_url}"

    try:
        resp = urlopen(download_url, timeout=60)
        total = int(resp.headers.get("Content-Length", 0))
        tmp_dir = os.path.join(tempfile.gettempdir(), "claude-tool-update")
        os.makedirs(tmp_dir, exist_ok=True)
        tmp_path = os.path.join(tmp_dir, "ClaudeTool_new.exe")

        downloaded = 0
        with open(tmp_path, "wb") as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_callback:
                    progress_callback(downloaded, total)

        return tmp_path
    except Exception as e:
        logger.error(f"Download failed: {e}")
        return None


def apply_update(new_exe_path):
    """
    应用更新：生成替换脚本，退出当前进程，由脚本完成替换并重启。
    Windows 下运行中的 exe 无法直接替换，需要通过外部脚本。
    """
    if sys.platform != "win32":
        return

    if not getattr(sys, "frozen", False) and not getattr(sys, "__compiled__", None):
        logger.warning("Not a packaged exe, skipping apply_update")
        return

    import subprocess

    current_exe = sys.executable
    batch_content = f"""@echo off
chcp 65001 >nul
:wait
tasklist /FI "PID eq {os.getpid()}" | find "{os.getpid()}" >nul
if %ERRORLEVEL%==0 (
    timeout /t 1 /nobreak >nul
    goto wait
)
copy /Y "{new_exe_path}" "{current_exe}"
start "" "{current_exe}"
rd /s /q "{os.path.dirname(new_exe_path)}"
del /Q "%~f0"
"""

    bat_path = os.path.join(tempfile.gettempdir(), "claude_tool_update.bat")
    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(batch_content)

    CREATE_NO_WINDOW = 0x08000000
    DETACHED_PROCESS = 0x00000008
    subprocess.Popen(
        ["cmd", "/c", bat_path],
        creationflags=CREATE_NO_WINDOW | DETACHED_PROCESS,
        close_fds=True,
    )
    sys.exit(0)


def show_update_dialog(info, parent=None):
    """
    显示强制升级对话框，下载并应用更新。
    返回: True 表示用户同意升级（即将重启），False 表示取消（应退出程序）
    """
    try:
        from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QLabel,
                                      QPushButton, QProgressBar, QHBoxLayout)
        from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer
        from PyQt5.QtGui import QFont
    except ImportError:
        return False

    class DownloadThread(QThread):
        progress = pyqtSignal(int, str)
        finished = pyqtSignal(str)

        def __init__(self, url):
            super().__init__()
            self.url = url

        def run(self):
            result = download_update(
                self.url,
                lambda d, t: self.progress.emit(d, t),
            )
            self.finished.emit(result or "")

    class UpdateDialog(QDialog):
        def __init__(self, info, parent):
            super().__init__(parent)
            self.info = info
            self.setWindowTitle("Claude Tool — 版本更新")
            self.setFixedSize(440, 300)
            self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
            self.setStyleSheet("""
                QDialog { background: #0d1117; }
                QLabel { color: #f0f6fc; }
                QPushButton { border-radius: 6px; padding: 10px 24px; font-size: 14px; }
            """)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(20, 20, 20, 20)

            # 标题
            title = QLabel("🔄 发现新版本")
            title.setStyleSheet("font-size: 18px; font-weight: bold; color: #f0f6fc;")
            layout.addWidget(title)

            # 版本信息
            version_text = (
                f"当前版本: {_get_current_version()}  →  "
                f"最新版本: {info.get('latestVersion', '未知')}"
            )
            version_label = QLabel(version_text)
            version_label.setStyleSheet("color: #58a6ff; font-size: 14px;")
            layout.addWidget(version_label)

            # 更新日志
            changelog = info.get("changelog", "")
            if changelog:
                cl = QLabel(f"更新内容: {changelog}")
                cl.setStyleSheet("color: #8b949e; font-size: 13px;")
                cl.setWordWrap(True)
                layout.addWidget(cl)

            # 状态标签
            self.status_label = QLabel('请点击"立即升级"开始下载')
            self.status_label.setStyleSheet("color: #8b949e; font-size: 13px;")
            layout.addWidget(self.status_label)

            # 进度条
            self.progress_bar = QProgressBar()
            self.progress_bar.setRange(0, 100)
            self.progress_bar.hide()
            layout.addWidget(self.progress_bar)

            # 按钮
            btn_row = QHBoxLayout()
            self.exit_btn = QPushButton("退出程序")
            self.exit_btn.setStyleSheet(
                "background: transparent; color: #8b949e; border: 1px solid #30363d;"
            )
            btn_row.addWidget(self.exit_btn)

            self.update_btn = QPushButton("立即升级")
            self.update_btn.setStyleSheet(
                "background: #238636; color: white; border: none;"
            )
            self.update_btn.clicked.connect(self._start_download)
            btn_row.addWidget(self.update_btn)
            layout.addLayout(btn_row)

            self._download_path = None
            self._thread = None

        def _start_download(self):
            self.update_btn.setEnabled(False)
            self.exit_btn.setEnabled(False)
            self.progress_bar.show()
            self.status_label.setText("正在下载更新...")
            self.status_label.setStyleSheet("color: #58a6ff; font-size: 13px;")

            url = self.info.get("downloadUrl", "")
            self._thread = DownloadThread(url)
            self._thread.progress.connect(self._on_progress)
            self._thread.finished.connect(self._on_download_done)
            self._thread.start()

        def _on_progress(self, downloaded, total):
            if total > 0:
                self.progress_bar.setValue(int(downloaded * 100 / total))
            mb_down = downloaded / 1048576
            mb_total = total / 1048576 if total else 0
            self.status_label.setText(f"下载中... {mb_down:.1f} / {mb_total:.1f} MB")

        def _on_download_done(self, path):
            if path:
                self.status_label.setText("✅ 下载完成，正在应用更新...")
                self.status_label.setStyleSheet("color: #3fb950; font-size: 13px;")
                self.progress_bar.setValue(100)
                apply_update(path)
                QTimer.singleShot(1500, lambda: (
                    self.status_label.setText("更新即将完成，程序将自动重启..."),
                    sys.exit(0),
                ))
            else:
                if not getattr(sys, "frozen", False):
                    self.status_label.setText("⚠️ 自动更新不支持开发模式，请手动替换")
                    self.status_label.setStyleSheet("color: #d29922; font-size: 13px;")
                else:
                    self.status_label.setText("❌ 下载失败，请检查网络后重试")
                    self.status_label.setStyleSheet("color: #f85149; font-size: 13px;")
                self.exit_btn.setEnabled(True)

    dialog = UpdateDialog(info, parent)
    dialog.exit_btn.clicked.connect(dialog.reject)
    result = dialog.exec_()
    return result == QDialog.Accepted
