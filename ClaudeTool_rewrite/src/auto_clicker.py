"""自动点击模块 - 自动点击 VS Code 中的 Allow/Keep/Retry 按钮
使用 uiautomation 库访问 Chromium/Electron 的无障碍树来查找并点击按钮
"""

import threading
import time
import logging

logger = logging.getLogger(__name__)


class AutoClicker:
    """
    自动点击器 - 定时检测并点击 VS Code 中的特定按钮。
    使用 uiautomation 库通过 Windows UI Automation API 访问 Electron 的无障碍树。
    """

    def __init__(self, get_config_fn):
        """
        get_config_fn: 无参函数，返回 dict:
            { 'allow': bool, 'keep': bool, 'retry': bool }
        """
        self._get_config = get_config_fn
        self._running = False
        self._thread = None
        self._interval = 1.5

    def start(self):
        """启动自动点击后台线程"""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logger.info("AutoClicker started")

    def stop(self):
        """停止自动点击"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        logger.info("AutoClicker stopped")

    def _loop(self):
        """后台循环检测"""
        while self._running:
            try:
                config = self._get_config()
                if any(config.values()):
                    self._check_and_click(config)
            except Exception as e:
                logger.error(f"AutoClicker check error: {e}")
            time.sleep(self._interval)

    def _check_and_click(self, config):
        """检测 VS Code 窗口中的按钮并点击"""
        target_texts = []
        if config.get("allow"):
            target_texts.extend(["Allow", "允许"])
        if config.get("keep"):
            target_texts.extend(["Keep", "保留"])
        if config.get("retry"):
            target_texts.extend(["Retry", "重试"])

        if not target_texts:
            return

        if not self._try_uiautomation_click(target_texts):
            self._try_pyautogui_click(target_texts)

    def _try_uiautomation_click(self, target_texts):
        """使用 uiautomation 库查找并点击按钮（支持 Electron/Chromium）"""
        try:
            import uiautomation as auto
            auto.SetGlobalSearchTimeout(2)

            root = auto.GetRootControl()
            for child in root.GetChildren():
                name = child.Name or ""
                if "Visual Studio Code" in name or "VS Code" in name:
                    for text in target_texts:
                        btn = child.ButtonControl(Name=text)
                        if btn.Exists(15, 0.5):
                            btn.Click()
                            logger.info(f"AutoClicker [UIA]: clicking '{text}'")
                            return True
            return False
        except ImportError:
            logger.info("uiautomation not installed, falling back to pyautogui")
            return False
        except Exception as e:
            logger.error(f"uiautomation click error: {e}")
            return False

    def _try_pyautogui_click(self, target_texts):
        """使用 pyautogui + pygetwindow 作为备用方案"""
        try:
            import pygetwindow
            windows = pygetwindow.getAllWindows()
            for win in windows:
                if not win.visible:
                    continue
                title = win.title
                if "Visual Studio Code" in title or "VS Code" in title:
                    self._try_win32_click(target_texts)
                    return
        except Exception:
            pass

    def _try_win32_click(self, target_texts):
        """使用 Win32 API 方式（基础回退，对 Electron 效果有限）"""
        try:
            import ctypes
            import ctypes.wintypes

            user32 = ctypes.windll.user32
            EnumChildWindowsProc = ctypes.WINFUNCTYPE(
                ctypes.wintypes.BOOL,
                ctypes.wintypes.HWND,
                ctypes.wintypes.LPARAM,
            )

            matched_hwnds = []

            def enum_callback(hwnd, _):
                if user32.IsWindowVisible(hwnd):
                    length = user32.GetWindowTextLengthW(hwnd) + 1
                    buf = ctypes.create_unicode_buffer(length)
                    user32.GetWindowTextW(hwnd, buf, length)
                    title = buf.value
                    if "Visual Studio Code" in title or "VS Code" in title:
                        matched_hwnds.append(hwnd)
                return True

            user32.EnumWindows(EnumChildWindowsProc(enum_callback), 0)

            for hwnd in matched_hwnds:

                def enum_child_callback(child_hwnd, _):
                    length = user32.GetWindowTextLengthW(child_hwnd) + 1
                    buf = ctypes.create_unicode_buffer(length)
                    user32.GetWindowTextW(child_hwnd, buf, length)
                    text = buf.value
                    for target in target_texts:
                        if target in text:
                            user32.PostMessageW(child_hwnd, 0x00F5, 0, 0)  # BM_CLICK = 245
                            logger.info(f"AutoClicker [Win32]: clicking '{text}'")
                            break
                    return True

                user32.EnumChildWindows(hwnd, EnumChildWindowsProc(enum_child_callback), 0)
        except Exception as e:
            logger.error(f"Win32 click error: {e}")
