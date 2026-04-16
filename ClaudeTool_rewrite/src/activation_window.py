"""激活码输入窗口 — 在许可证无效时显示"""

import logging

from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                              QLineEdit, QPushButton, QWidget)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from src import license_client

logger = logging.getLogger(__name__)

_STYLE = """
QDialog { background: #0d1117; }
QLabel { color: #f0f6fc; }
QLineEdit {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 10px 14px;
    color: #f0f6fc;
    font-size: 16px;
    font-family: Consolas, Monaco, monospace;
    letter-spacing: 2px;
}
QLineEdit:focus { border-color: #58a6ff; }
QPushButton#activateBtn {
    background: #238636; color: white; border: none;
    border-radius: 6px; padding: 10px 32px;
    font-size: 15px; font-weight: 500;
}
QPushButton#activateBtn:hover { background: #2ea043; }
QPushButton#activateBtn:disabled { background: #21262d; color: #484f58; }
QPushButton#exitBtn {
    background: transparent; color: #8b949e;
    border: 1px solid #30363d; border-radius: 6px;
    padding: 10px 24px; font-size: 14px;
}
QPushButton#exitBtn:hover { border-color: #8b949e; color: #f0f6fc; }
"""


class ActivationDialog(QDialog):
    """激活码输入对话框"""

    def __init__(self, parent=None, allow_skip=True):
        super().__init__(parent)
        self._activated = False
        self._allow_skip = allow_skip

        self.setWindowTitle("Claude Tool — 激活")
        self.setFixedSize(480, 320)
        self.setStyleSheet(_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 20, 40, 20)
        layout.setSpacing(8)

        # 标题
        title = QLabel("🔐 Claude Tool 激活")
        title.setFont(QFont("Microsoft YaHei", 16, QFont.Bold))
        layout.addWidget(title)

        # 说明
        desc = QLabel("请输入激活码以继续使用")
        desc.setStyleSheet("color: #8b949e; font-size: 14px;")
        layout.addWidget(desc)

        # 输入框
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText("CT-XXXX-XXXX-XXXX")
        self.code_input.setMaxLength(32)
        self.code_input.returnPressed.connect(self._on_activate)
        layout.addWidget(self.code_input)

        # 状态标签
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-size: 13px;")
        layout.addWidget(self.status_label)

        layout.addStretch()

        # 按钮行
        btn_row = QHBoxLayout()
        self.exit_btn = QPushButton("跳过")
        self.exit_btn.setObjectName("exitBtn")
        self.exit_btn.clicked.connect(self.reject)
        self.exit_btn.setVisible(allow_skip)
        btn_row.addWidget(self.exit_btn)

        self.activate_btn = QPushButton("激 活")
        self.activate_btn.setObjectName("activateBtn")
        self.activate_btn.clicked.connect(self._on_activate)
        btn_row.addWidget(self.activate_btn)
        layout.addLayout(btn_row)

    def _on_activate(self):
        code = self.code_input.text().strip().upper()
        if not code:
            self._show_status("请输入激活码", "warning")
            return

        self.activate_btn.setEnabled(False)
        self.activate_btn.setText("验证中...")
        self._show_status("正在连接服务器...", "info")

        from PyQt5.QtCore import QTimer
        QTimer.singleShot(100, lambda: self._do_activate(code))

    def _do_activate(self, code):
        try:
            success, message, expires_at = license_client.activate(code)
            if success:
                import time
                remaining = int(expires_at.timestamp() - time.time())
                remaining_str = self._format_remaining(remaining)
                self._show_status(f"✅ {message}  {remaining_str}", "success")
                self._activated = True
                from PyQt5.QtCore import QTimer
                QTimer.singleShot(1000, self.accept)
            else:
                self._show_status(f"❌ {message}", "error")
                self.activate_btn.setEnabled(True)
                self.activate_btn.setText("激 活")
        except Exception as e:
            self._show_status(f"❌ 激活异常: {e}", "error")
            self.activate_btn.setEnabled(True)
            self.activate_btn.setText("激 活")

    def _format_remaining(self, seconds):
        if seconds <= 0:
            return "已过期"
        days = seconds // 86400
        hours = (seconds % 86400) // 3600
        minutes = (seconds % 3600) // 60
        if days > 0:
            return f"剩余 {days}天{hours}小时"
        if hours > 0:
            return f"剩余 {hours}小时{minutes}分钟"
        return f"剩余 {minutes}分钟"

    def _show_status(self, text, level="info"):
        colors = {
            "info": "#58a6ff",
            "success": "#3fb950",
            "warning": "#d29922",
            "error": "#f85149",
        }
        color = colors.get(level, "#8b949e")
        self.status_label.setStyleSheet(f"color: {color}; font-size: 13px;")
        self.status_label.setText(text)

    def is_activated(self):
        return self._activated
