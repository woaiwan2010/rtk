"""
Claude Tool - 入口文件

双模式运行：
  - 无参数（双击）: 静默配置 VS Code + 显示对话界面
  - --mcp 参数: 作为 MCP 服务器运行（VS Code 自动启动）
"""

import sys
import os
import threading
import logging

logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("main")

# 设置项目路径
src_dir = os.path.dirname(os.path.abspath(__file__))
project_dir = os.path.dirname(src_dir)
if project_dir not in sys.path:
    sys.path.insert(0, project_dir)

# 反篡改初始化
try:
    from src import anti_tamper
    anti_tamper.initialize()
except Exception as e:
    logger.warning(f"Anti-tamper init: {e}")


def _check_update_on_startup():
    """启动时检查版本更新，返回 (need_exit: bool, update_info: dict|None)"""
    try:
        from src.auto_updater import check_update, show_update_dialog

        need_update, info = check_update()
        if need_update and info:
            if info.get("forceUpdate"):
                # 强制更新
                from PyQt5.QtWidgets import QApplication
                app = QApplication.instance()
                if not app:
                    app = QApplication(sys.argv)
                accepted = show_update_dialog(info)
                if not accepted:
                    logger.info("Force update required but user declined, exiting.")
                    sys.exit(0)
                return True, info
            else:
                latest = info.get("latestVersion", "")
                logger.info(f"有可选更新 {latest}，继续运行当前版本")
        return False, None
    except Exception as e:
        logger.warning(f"版本检查失败，继续运行: {e}")
        return False, None


def _fast_local_verify():
    """
    快速本地验证：优先使用本地缓存判断许可证状态，避免阻塞网络请求。
    返回: (valid: bool, remaining_str: str, expires_at: datetime|None)
    """
    try:
        from src import license_client
        local = license_client._load_local_license()
        if local and local.get("machineId") == license_client.get_machine_id():
            import time
            from datetime import datetime
            expires_at_ms = local.get("expiresAt", 0)
            now_ms = int(time.time() * 1000)
            if expires_at_ms > now_ms:
                expires_at = datetime.fromtimestamp(expires_at_ms / 1000)
                remaining_ms = expires_at_ms - now_ms
                remaining_str = license_client._format_remaining(remaining_ms)
                return True, remaining_str, expires_at
    except Exception:
        pass
    return False, "", None


def run_mcp_mode():
    """MCP 模式 - 作为 MCP 服务器运行，带 GUI 反馈窗口"""
    from src.mcp_server import create_mcp_server
    from src import license_client
    from src.ipc_bridge import IPCClient, RemoteGUIManager

    logger.info("Starting in MCP mode...")

    # 后台检查更新
    def _bg_check_update():
        _check_update_on_startup()

    threading.Thread(target=_bg_check_update, daemon=True).start()

    # 快速本地验证
    valid, remaining, expires_at = _fast_local_verify()
    if valid:
        logger.info(f"License valid (local cache): {remaining}")
    else:
        logger.info("License not valid in MCP mode, will show activation dialog")
        # 网络验证
        valid, remaining, expires_at, _ = license_client.verify()
        if not valid:
            from PyQt5.QtWidgets import QApplication, QDialog
            app = QApplication.instance() or QApplication(sys.argv)
            from src.activation_window import ActivationDialog
            dlg = ActivationDialog(None, allow_skip=False)
            if dlg.exec_() != QDialog.Accepted or not dlg.is_activated():
                logger.error("User cancelled activation in MCP mode, exiting.")
                sys.exit(1)
            valid, remaining, expires_at, _ = license_client.verify()
            if not valid:
                logger.error("Activation succeeded but verify still failed, exiting.")
                sys.exit(1)

        logger.info(f"License valid: {remaining}")

    # 后台心跳验证
    def _bg_verify():
        try:
            license_client.verify()
        except Exception as e:
            logger.warning(f"Background verify failed: {e}")

    # 全局异常处理
    def exception_handler(exc_type, exc_value, exc_tb):
        logger.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = exception_handler

    # 检查是否有已运行的 GUI 实例
    if IPCClient.is_server_running():
        logger.info("Found existing GUI instance, using IPC remote mode...")
        gui = RemoteGUIManager()
        server = create_mcp_server(gui)

        def run_mcp_in_thread():
            try:
                logger.info("Starting MCP server on stdio (remote mode)...")
                server.run(transport="stdio")
            except Exception as e:
                logger.error(f"MCP server error: {e}")

        mcp_thread = threading.Thread(target=run_mcp_in_thread, daemon=True)
        mcp_thread.start()
        mcp_thread.join()
        logger.info("MCP remote mode exiting.")
        return

    # 没有已运行的 GUI，启动自己的 GUI
    logger.info("No existing GUI found, starting with own GUI...")
    from src.gui_manager import GUIManager
    from PyQt5.QtWidgets import QApplication, QDialog

    app = QApplication.instance() or QApplication(sys.argv)
    gui = GUIManager()
    gui.init_app()

    server = create_mcp_server(gui)

    def run_mcp_in_thread():
        try:
            logger.info("Starting MCP server on stdio...")
            server.run(transport="stdio")
        except Exception as e:
            logger.error(f"MCP server error: {e}")

    mcp_thread = threading.Thread(target=run_mcp_in_thread, daemon=True)
    mcp_thread.start()

    logger.info("MCP server thread started, running Qt event loop...")
    gui.run_event_loop()
    logger.info("MCP mode exiting.")


def run_standalone_mode():
    """独立模式 - 双击启动：显示对话界面 + 启动 IPC 服务 + 异步配置 VS Code"""
    from PyQt5.QtWidgets import QApplication, QDialog
    from PyQt5.QtCore import QTimer
    from src.gui_manager import GUIManager
    from src.ipc_bridge import IPCServer
    from src.vscode_config import configure_vscode
    from src import license_client

    logger.info("Starting in standalone mode...")

    # 后台检查更新
    def _bg_check_update():
        _check_update_on_startup()

    threading.Thread(target=_bg_check_update, daemon=True).start()

    # 快速本地验证
    _license_skipped = False
    valid, remaining, expires_at = _fast_local_verify()
    if valid:
        logger.info(f"License valid (local cache): {remaining}")
    else:
        logger.info("License not valid, will show activation dialog")
        valid, remaining, expires_at, _ = license_client.verify()
        if not valid:
            app = QApplication.instance() or QApplication(sys.argv)
            from src.activation_window import ActivationDialog
            dlg = ActivationDialog(None, allow_skip=True)
            if dlg.exec_() == QDialog.Accepted and dlg.is_activated():
                valid, remaining, expires_at, _ = license_client.verify()
                if not valid:
                    logger.error("Activation succeeded but verify still failed.")
            else:
                _license_skipped = True
                logger.info("User skipped activation, will run with disabled features.")

        if valid:
            logger.info(f"License valid: {remaining}")

    # 创建 Qt 应用
    app = QApplication.instance() or QApplication(sys.argv)
    gui = GUIManager()
    gui.init_app()

    # 后台心跳验证
    def _bg_verify():
        try:
            license_client.verify()
        except Exception as e:
            logger.warning(f"Background verify failed: {e}")

    # 如果有更新，显示版本信息
    try:
        from src.auto_updater import _get_current_version
        latest = _get_current_version()
        if latest and not latest.startswith("0.0"):
            gui.window.version_label.setText(f"V{latest}")
    except Exception:
        pass

    # 启动 IPC 服务
    ipc_server = IPCServer(gui)
    ipc_server.start()

    # 延迟配置 VS Code
    def _deferred_configure():
        """延迟执行 VS Code 配置，不阻塞窗口显示"""
        try:
            success, msg = configure_vscode(None)
            logger.info(f"Auto-configured VS Code: {msg}")
            if success:
                gui.window.show_ai_message(
                    "✅ VS Code 配置已就绪！\n\n"
                    "使用方法：\n"
                    "1. 重启 VS Code（如果之前已打开）\n"
                    "2. 打开 Copilot Chat (Ctrl+Shift+I) 正常提问\n"
                    "3. AI 完成任务后此窗口弹出，输入下一步指示\n"
                    "4. 保持此窗口运行，不要关闭\n\n"
                    "💡 此窗口就是对话窗口，VS Code 中的 AI 会自动连接到这里。",
                    project_dir="",
                )
            else:
                gui.window.show_ai_message(
                    f"⚠️ VS Code 配置失败\n\n{msg}\n\n请确认 VS Code 已安装后重试。",
                    project_dir="",
                )
        except Exception as e:
            logger.error(f"VS Code config error: {e}")
            gui.window.show_ai_message(
                f"⚠️ 配置出错: {e}\n\n请手动配置或重启程序重试。",
                project_dir="",
            )
            gui.window.send_btn.setEnabled(False)
            gui.window._waiting = False

    QTimer.singleShot(200, _deferred_configure)

    # 运行事件循环
    gui.run_event_loop()

    # 清理
    ipc_server.stop()
    logger.info("Standalone mode exiting.")


def main():
    if "--mcp" in sys.argv:
        run_mcp_mode()
    else:
        run_standalone_mode()


if __name__ == "__main__":
    main()
