"""Bootstrap launcher for Claude Tool (clean build)."""

import sys
import os
import traceback


def _show_crash_dialog(error_text: str):
    """崩溃时显示对话框（即使控制台不可见也能看到）"""
    import ctypes
    ctypes.windll.user32.MessageBoxW(0, error_text, "Claude Tool — 启动失败", 16)

    # 同时写入崩溃日志
    log_path = os.path.join(os.path.expanduser("~"), ".claude-tool", "crash.log")
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            import datetime
            f.write(f"\n{'=' * 60}\n")
            f.write(f"[{datetime.datetime.now()}] Claude Tool crashed\n")
            f.write(error_text)
            f.write("\n")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        # 设置 Qt 插件路径
        base_dir = os.path.dirname(os.path.abspath(__file__))
        _qt_plugins = os.path.join(base_dir, "qt-plugins", "platforms")
        if os.path.isdir(_qt_plugins):
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _qt_plugins
            os.environ["QT_PLUGIN_PATH"] = os.path.dirname(_qt_plugins)

        from src.main import main
        main()

    except Exception as e:
        error_msg = f"启动失败:\n{type(e).__name__}: {e}\n\n{traceback.format_exc()}"
        try:
            _show_crash_dialog(error_msg)
        except Exception:
            pass
        sys.exit(1)
