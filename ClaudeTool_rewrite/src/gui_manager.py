"""
GUI 管理器 - 桥接 MCP 异步服务器和 Qt GUI 主线程
"""

import json
import threading

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot

from src.feedback_window import FeedbackWindow


class _GUISignals(QObject):
    """线程安全的信号对象，用于从 MCP 线程向 Qt 主线程发送信号"""
    show_feedback_request = pyqtSignal(str, str)


class GUIManager(QObject):
    """
    管理 Qt 应用和反馈窗口。
    Qt 事件循环在主线程运行，MCP 服务器在子线程运行。
    通过 Qt Signal/Slot 机制实现线程安全通信。
    继承 QObject 以支持 @pyqtSlot 装饰器。
    """

    def __init__(self):
        super().__init__()
        self.app = None
        self.window = None
        self.signals = _GUISignals()
        self._feedback_event = threading.Event()
        self._feedback_result = ""
        self._feedback_images = []
        self._auto_click_timer = None

    def init_app(self):
        """初始化 Qt 应用（必须在主线程调用）"""
        if not QApplication.instance():
            self.app = QApplication([])
        else:
            self.app = QApplication.instance()

        self.window = FeedbackWindow()
        self.signals.show_feedback_request.connect(self._on_show_feedback)
        self.window.feedback_submitted.connect(self._on_feedback_received)

    @pyqtSlot(str, str)
    def _on_show_feedback(self, summary, project_dir):
        """[主线程] 显示反馈窗口"""
        self.window.show_ai_message(summary, project_dir)

    def _on_feedback_received(self, text, images_json):
        """[主线程] 用户提交了反馈 (含图片 base64 列表)"""
        self._feedback_result = text
        try:
            self._feedback_images = json.loads(images_json) if images_json else []
        except Exception:
            self._feedback_images = []
        self._feedback_event.set()

    def request_feedback(self, summary, project_dir):
        """
        [MCP 子线程调用] 请求用户反馈。
        通过信号通知主线程显示窗口，然后阻塞等待用户输入。
        返回 (text, list_of_base64_images)
        """
        self._feedback_event.clear()
        self._feedback_result = ""
        self._feedback_images = []
        self.signals.show_feedback_request.emit(summary, project_dir)
        self._feedback_event.wait()
        return self._feedback_result, self._feedback_images

    def run_event_loop(self):
        """运行 Qt 事件循环（阻塞主线程）"""
        self.window.show()
        self.app.exec_()
