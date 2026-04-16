"""设置窗口 - 双击 exe 时自动完成配置，显示结果"""

import datetime

from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                              QLabel, QPushButton, QMessageBox, QApplication)
from PyQt5.QtCore import Qt, QTimer

from src import vscode_config
from src.vscode_config import configure_vscode, remove_vscode_config, check_vscode_configured, find_vscode_settings_paths

SETUP_STYLE = """
QMainWindow { background-color: #f5f7fa; }
QWidget { font-family: "Microsoft YaHei", "Segoe UI", sans-serif; font-size: 13px; }
#titleLabel {
    font-size: 24px; font-weight: bold; color: #303133; padding: 20px 0 6px 0;
}
#resultOk {
    font-size: 16px; font-weight: bold; color: #67C23A;
    background-color: #f0f9eb; border: 1px solid #e1f3d8;
    border-radius: 8px; padding: 16px;
}
#resultFail {
    font-size: 16px; font-weight: bold; color: #F56C6C;
    background-color: #fef0f0; border: 1px solid #fde2e2;
    border-radius: 8px; padding: 16px;
}
#howItWorks {
    color: #606266; font-size: 13px; line-height: 1.8;
    background-color: #ecf5ff; border: 1px solid #d9ecff;
    border-radius: 8px; padding: 14px;
}
#retryBtn {
    background-color: #409EFF; color: white; border: none;
    border-radius: 6px; padding: 10px 24px; font-size: 14px; font-weight: bold;
}
#retryBtn:hover { background-color: #66b1ff; }
#removeBtn {
    background-color: transparent; color: #F56C6C;
    border: 1px solid #fde2e2; border-radius: 6px;
    padding: 10px 24px; font-size: 14px;
}
#removeBtn:hover { background-color: #fef0f0; }
"""


class SetupWindow(QMainWindow):
    """设置窗口 - 启动时自动配置，显示结果和使用方法"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Claude Tool")
        self.setFixedSize(520, 420)
        self.setStyleSheet(SETUP_STYLE)
        self._build_ui()
        QTimer.singleShot(200, self._auto_configure)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(28, 12, 28, 20)
        layout.setSpacing(12)

        # 标题
        title = QLabel("Claude Tool")
        title.setObjectName("titleLabel")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # 结果标签
        self.result_label = QLabel("正在自动配置 VS Code ...")
        self.result_label.setObjectName("resultOk")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setWordWrap(True)
        layout.addWidget(self.result_label)

        # 路径标签
        self.path_label = QLabel("")
        self.path_label.setObjectName("pathLabel")
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)

        layout.addStretch(True)

        # 使用说明
        how = QLabel(
            "使用方法：\n\n"
            "1. 重启 VS Code\n"
            "2. 打开 Copilot Chat (Ctrl+Shift+I) 正常提问\n"
            "3. AI 完成任务后桌面窗口弹出，输入下一步指示\n"
            "4. 一次 request 内无限对话，输入\"结束\"停止"
        )
        how.setObjectName("howItWorks")
        layout.addWidget(how)

        # 按钮
        btn_row = QHBoxLayout()
        self.retry_btn = QPushButton("重新配置")
        self.retry_btn.setObjectName("retryBtn")
        self.retry_btn.clicked.connect(self._auto_configure)
        self.retry_btn.setVisible(False)
        btn_row.addWidget(self.retry_btn)

        remove_btn = QPushButton("卸载配置")
        remove_btn.setObjectName("removeBtn")
        remove_btn.clicked.connect(self._on_remove)
        btn_row.addWidget(remove_btn)
        layout.addLayout(btn_row)

    def _auto_configure(self):
        self.result_label.setText("正在自动配置 VS Code ...")
        self.result_label.setObjectName("resultOk")
        self.result_label.style().unpolish(self.result_label)
        self.result_label.style().polish(self.result_label)
        QApplication.processEvents()

        success, msg = configure_vscode(None)
        if success:
            self.result_label.setText(
                "配置完成\n\nMCP 服务器 + AI 指令已写入 VS Code\n请重启 VS Code 后即可使用"
            )
            self.result_label.setObjectName("resultOk")
            self.path_label.setText("")
        else:
            self.result_label.setText(f"配置失败\n\n{msg}")
            self.result_label.setObjectName("resultFail")
            self.retry_btn.setVisible(True)

    def _on_remove(self):
        reply = QMessageBox.question(
            self, "确认", "确定移除全部配置吗？",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            success, msg = remove_vscode_config(None)
            if success:
                self.result_label.setText("已移除配置")
            else:
                self.result_label.setText(f"移除失败: {msg}")
            self.result_label.setObjectName("resultFail")
            self.result_label.style().unpolish(self.result_label)
            self.result_label.style().polish(self.result_label)
            self.retry_btn.setVisible(True)
