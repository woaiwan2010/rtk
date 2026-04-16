"""
反馈窗口 - Qt 聊天界面
"""

import sys
import os
import json
import time
import base64
import tempfile
import logging
from datetime import datetime

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTextEdit, QPlainTextEdit, QPushButton, QSplitter, QScrollArea,
    QFrame, QSizePolicy, QFileDialog, QApplication, QLineEdit,
    QComboBox, QShortcut,
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QBuffer, QByteArray
from PyQt5.QtGui import QFont, QKeySequence, QIcon, QPixmap, QImage, QScreen

from src.styles import MAIN_STYLE
from src import notification

logger = logging.getLogger(__name__)

_HISTORY_DIR = os.path.join(os.path.expanduser("~"), ".claude-tool")
_HISTORY_FILE = os.path.join(_HISTORY_DIR, "chat_history.json")
_SETTINGS_FILE = os.path.join(_HISTORY_DIR, "settings.json")


class FeedbackWindow(QMainWindow):
    """主反馈窗口 - 类似 Claude King 的聊天界面"""

    feedback_submitted = pyqtSignal(str, str)
    license_expired_signal = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._waiting = False
        self._message_count = 0
        self._today_count = 0
        self._start_date = datetime.now().strftime("%Y-%m-%d")
        self._attached_images = []
        self._history = []
        self._is_showing_history = False
        self._license_expires_at = None
        self._countdown_timer = None
        self._font_size = 14

        self._load_ui_settings()

        self.setWindowTitle(
            "Claude Tool — Claude 全系列模型无限使用，支持 Opus 4.6 及后续所有模型无限使用"
        )
        self.setMinimumSize(900, 600)
        self.resize(1100, 700)
        self.setStyleSheet(MAIN_STYLE)
        self._set_window_icon()
        self._load_history()
        self._build_ui()
        self._setup_shortcuts()
        self._restore_history_to_display()

        self.license_expired_signal.connect(self._on_license_expired)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # === 顶部工具栏 ===
        top_bar = QWidget()
        top_bar.setObjectName("topBar")
        top_bar.setFixedHeight(54)
        top_h = QHBoxLayout(top_bar)
        top_h.setContentsMargins(12, 0, 12, 0)

        title_label = QLabel("Claude Tool")
        title_label.setObjectName("titleLabel")
        title_label.setStyleSheet("color: #303133; font-size: 16px; font-weight: bold;")
        top_h.addWidget(title_label)
        top_h.addStretch()

        self.status_label = QLabel("● 已启用")
        self.status_label.setObjectName("statusLabel")
        top_h.addWidget(self.status_label)

        self.license_label = QLabel("")
        self.license_label.setObjectName("licenseLabel")
        self.license_label.setStyleSheet("color: #3fb950; font-size: 12px;")
        top_h.addWidget(self.license_label)

        self.renew_btn = QPushButton("续费")
        self.renew_btn.setProperty("class", "attachBtn")
        self.renew_btn.setFixedWidth(54)
        self.renew_btn.setVisible(False)
        self.renew_btn.clicked.connect(self._on_renew_click)
        top_h.addWidget(self.renew_btn)

        right_widget = QWidget()
        right_h = QHBoxLayout(right_widget)
        right_h.setContentsMargins(0, 0, 0, 0)

        qq_label = QLabel("售后QQ: 345235793")
        qq_label.setStyleSheet("color: #303133; font-size: 11px; font-weight: 500;")
        right_h.addWidget(qq_label)
        top_h.addWidget(right_widget)

        main_layout.addWidget(top_bar)

        # === 分割器 ===
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(3)

        # === 左侧面板 - AI 回复区 ===
        left_panel = QWidget()
        left_panel.setObjectName("aiPanel")
        left_vbox = QVBoxLayout(left_panel)
        left_vbox.setContentsMargins(0, 0, 0, 0)
        left_vbox.setSpacing(0)

        # AI 头部
        ai_header = QWidget()
        ai_header.setObjectName("aiPanelHeader")
        ai_h = QHBoxLayout(ai_header)
        ai_h.setContentsMargins(12, 8, 12, 8)

        ai_h.addWidget(QLabel("🤖 AI 回复内容:"))
        ai_h.addStretch()

        # 字体大小控制
        btn_font_down = QPushButton("−")
        btn_font_down.setFixedSize(32, 26)
        btn_font_down.setStyleSheet("color: #909399; font-size: 11px; min-width: 32px;")
        btn_font_down.clicked.connect(lambda: self._change_font_size(-2))
        ai_h.addWidget(btn_font_down)

        self.font_size_label = QLabel(f"{self._font_size}px")
        self.font_size_label.setAlignment(Qt.AlignCenter)
        self.font_size_label.setStyleSheet("color: #909399; font-size: 11px; min-width: 32px;")
        ai_h.addWidget(self.font_size_label)

        btn_font_up = QPushButton("+")
        btn_font_up.setFixedSize(32, 26)
        btn_font_up.setStyleSheet("color: #909399; font-size: 11px; min-width: 32px;")
        btn_font_up.clicked.connect(lambda: self._change_font_size(2))
        ai_h.addWidget(btn_font_up)

        btn_clear_history = QPushButton("清空历史")
        btn_clear_history.setProperty("class", "attachBtn")
        btn_clear_history.clicked.connect(self._on_clear_history)
        ai_h.addWidget(btn_clear_history)

        left_vbox.addWidget(ai_header)

        # 搜索栏
        search_row = QHBoxLayout()
        search_row.setContentsMargins(6, 4, 6, 4)
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("🔍 搜索历史对话...")
        self.history_search.setStyleSheet(
            "QLineEdit { border: 1px solid #dcdfe6; border-radius: 4px; "
            "padding: 2px 8px; font-size: 12px; background: #fff; }"
        )
        self.history_search.returnPressed.connect(self._on_search_history)
        search_row.addWidget(self.history_search)

        btn_search = QPushButton("搜索")
        btn_search.setProperty("class", "attachBtn")
        btn_search.clicked.connect(self._on_search_history)
        search_row.addWidget(btn_search)

        btn_show_all = QPushButton("全部")
        btn_show_all.setProperty("class", "attachBtn")
        btn_show_all.clicked.connect(self._on_show_all_history)
        search_row.addWidget(btn_show_all)

        left_vbox.addLayout(search_row)

        # AI 显示区
        self.ai_display = QTextEdit()
        self.ai_display.setObjectName("aiMessageArea")
        self.ai_display.setReadOnly(True)
        self.ai_display.setPlaceholderText("等待 AI 消息...")
        left_vbox.addWidget(self.ai_display)

        splitter.addWidget(left_panel)

        # === 右侧面板 - 输入区 ===
        right_panel = QWidget()
        right_panel.setObjectName("inputPanel")
        right_vbox = QVBoxLayout(right_panel)
        right_vbox.setContentsMargins(0, 0, 0, 0)
        right_vbox.setSpacing(0)

        # 输入头部
        input_header = QWidget()
        input_header.setObjectName("inputHeader")
        inp_h = QHBoxLayout(input_header)
        inp_h.setContentsMargins(12, 8, 12, 8)
        inp_h.addWidget(QLabel("✏️ 请输入请求:"))
        inp_h.addStretch()
        right_vbox.addWidget(input_header)

        # 输入内容区
        input_content = QWidget()
        ic_layout = QVBoxLayout(input_content)
        ic_layout.setContentsMargins(8, 8, 8, 8)
        ic_layout.setSpacing(6)

        self.input_area = QPlainTextEdit()
        self.input_area.setObjectName("inputArea")
        self.input_area.setPlaceholderText(
            "请输入您的请求、指示或问题...\n\n"
            "您可以:\n"
            "• 确认 AI 的工作成果\n"
            "• 提供下一步指示\n"
            "• 指出需要修改的地方\n"
            "• 提供额外的上下文信息"
        )
        self.input_area.installEventFilter(self)
        self.input_area.setWordWrap(True)
        ic_layout.addWidget(self.input_area)

        # 提示
        tips = QLabel("💡 提示:  Enter 换行 | Ctrl+Enter 发送 | Ctrl+V 粘贴文字/图片")
        tips.setObjectName("tipsLabel")
        ic_layout.addWidget(tips)

        # 附件区
        attach_frame = QWidget()
        attach_frame.setObjectName("attachmentSection")
        att_layout = QHBoxLayout(attach_frame)
        att_layout.setContentsMargins(8, 6, 8, 6)

        att_label = QLabel("📎 附件 (截图/图片):")
        att_layout.addWidget(att_label)

        btn_row = QHBoxLayout()
        btn_screenshot = QPushButton("截图")
        btn_screenshot.setProperty("class", "attachBtn")
        btn_screenshot.clicked.connect(self._on_screenshot)
        btn_row.addWidget(btn_screenshot)

        btn_paste = QPushButton("粘贴")
        btn_paste.setProperty("class", "attachBtn")
        btn_paste.clicked.connect(self._on_paste_image)
        btn_row.addWidget(btn_paste)

        btn_select = QPushButton("选择")
        btn_select.setProperty("class", "attachBtn")
        btn_select.clicked.connect(self._on_select_image)
        btn_row.addWidget(btn_select)

        btn_clear = QPushButton("清空")
        btn_clear.setProperty("class", "attachBtn")
        btn_clear.clicked.connect(self._on_clear_images)
        btn_row.addWidget(btn_clear)
        att_layout.addLayout(btn_row)

        self.image_preview_area = QWidget()
        self.image_preview_layout = QHBoxLayout(self.image_preview_area)
        self.image_preview_layout.setContentsMargins(0, 0, 0, 0)
        self.image_preview_area.hide()
        att_layout.addWidget(self.image_preview_area)

        ic_layout.addWidget(attach_frame)

        # 发送按钮
        send_row = QHBoxLayout()
        send_row.addStretch()
        self.send_btn = QPushButton("🚀 发送请求")
        self.send_btn.setObjectName("sendButton")
        self.send_btn.setEnabled(False)
        self.send_btn.clicked.connect(self._on_send)
        send_row.addWidget(self.send_btn)
        ic_layout.addLayout(send_row)

        right_vbox.addWidget(input_content)
        splitter.addWidget(right_panel)
        splitter.setSizes([600, 400])
        main_layout.addWidget(splitter)

        # === 底部状态栏 ===
        bottom_bar = QWidget()
        bottom_bar.setObjectName("bottomBar")
        bot_h = QHBoxLayout(bottom_bar)
        bot_h.setContentsMargins(12, 4, 12, 4)

        logo_label = QLabel("🔵")
        logo_label.setStyleSheet("font-size: 14px;")
        bot_h.addWidget(logo_label)

        self.version_label = QLabel("V1.3.0")
        self.version_label.setObjectName("versionLabel")
        self.version_label.setCursor(Qt.PointingHandCursor)
        self.version_label.setToolTip("点击检查更新")
        self.version_label.mousePressEvent = lambda e: self._on_check_update()
        bot_h.addWidget(self.version_label)

        bot_h.addStretch()

        self.stats_label = QLabel("📊 今日: 0")
        self.stats_label.setObjectName("statsLabel")
        bot_h.addWidget(self.stats_label)

        main_layout.addWidget(bottom_bar)

        # 启动后确保省配额模式
        self._ensure_quota_saving_enabled()

    def _setup_shortcuts(self):
        shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        shortcut.activated.connect(self._on_send)

    def eventFilter(self, obj, event):
        """拦截输入区的 Ctrl+V：剪贴板有图片时粘贴图片，否则走默认文本粘贴"""
        if obj is self.input_area and event.type() == event.KeyPress:
            if event.key() == Qt.Key_V and event.modifiers() & Qt.ControlModifier:
                clipboard = QApplication.clipboard()
                mime = clipboard.mimeData()
                if mime.hasImage() or self._clipboard_has_image_url(mime):
                    self._on_paste_image()
                    return True
        return super().eventFilter(obj, event)

    @staticmethod
    def _clipboard_has_image_url(mime):
        """检查剪贴板 URL 是否为图片文件"""
        if mime.hasUrls():
            url = mime.urls()[0]
            path = url.toLocalFile()
            if os.path.isfile(path):
                ext = os.path.splitext(path)[1].lower()
                return ext in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
        return False

    def _update_license_display(self):
        """更新许可证剩余时间显示，启动倒计时"""
        try:
            from src import license_client
            valid, remaining, expires_at, _ = license_client.verify()
            if expires_at:
                self._license_expires_at = expires_at
                self._start_countdown()

            if not valid and remaining == "网络异常":
                self.license_label.setText("⚠️ 网络异常")
                self.license_label.setStyleSheet("color: #d29922; font-size: 12px; margin-left: 12px;")
            elif not valid:
                self.license_label.setText("🔑 未激活")
                self.license_label.setStyleSheet("color: #f85149; font-size: 12px; margin-left: 12px;")
                self.renew_btn.setVisible(True)
                self.renew_btn.setStyleSheet(
                    "background: #f85149; color: white; border: none; border-radius: 4px; "
                    "padding: 2px 10px; font-size: 12px; font-weight: bold;"
                )
                self.send_btn.setEnabled(False)
                self.input_area.setReadOnly(True)
                self._stop_countdown()
        except Exception:
            QTimer.singleShot(10800000, self._update_license_display)

    def _start_countdown(self):
        """启动每秒倒计时"""
        if not self._countdown_timer:
            self._countdown_timer = QTimer()
            self._countdown_timer.timeout.connect(self._tick_countdown)
        if not self._countdown_timer.isActive():
            self._countdown_timer.start(1000)

    def _stop_countdown(self):
        """停止倒计时"""
        if self._countdown_timer and self._countdown_timer.isActive():
            self._countdown_timer.stop()

    def _tick_countdown(self):
        """每秒更新倒计时显示"""
        if not self._license_expires_at:
            self._stop_countdown()
            return

        now = datetime.now()
        remaining = (self._license_expires_at - now).total_seconds()
        if remaining <= 0:
            self._stop_countdown()
            self.license_label.setText("🔑 已过期")
            self.license_label.setStyleSheet("color: #f85149; font-size: 12px; margin-left: 12px;")
            self.renew_btn.setVisible(True)
            self.renew_btn.setStyleSheet(
                "background: #f85149; color: white; border: none; border-radius: 4px; "
                "padding: 2px 10px; font-size: 12px; font-weight: bold;"
            )
            self._show_activation_dialog()
            return

        days = int(remaining // 86400)
        hours = int((remaining % 86400) // 3600)
        minutes = int((remaining % 3600) // 60)
        seconds = int(remaining % 60)

        if days > 0:
            text = f"🔑 {days}天{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            text = f"🔑 {hours:02d}:{minutes:02d}:{seconds:02d}"

        # 颜色根据剩余时间变化
        if remaining < 3600:
            color = "#f85149"
            btn_style = "background: #f85149; color: white; border: none; border-radius: 4px; padding: 2px 10px; font-size: 12px;"
        elif remaining < 86400:
            color = "#d29922"
            btn_style = "background: #d29922; color: white; border: none; border-radius: 4px; padding: 2px 10px; font-size: 12px;"
        else:
            color = "#3fb950"
            btn_style = ""

        self.license_label.setText(text)
        self.license_label.setStyleSheet(f"color: {color}; font-size: 12px; margin-left: 12px;")
        if btn_style:
            self.renew_btn.setStyleSheet(btn_style)
            self.renew_btn.setVisible(remaining < 600)

    def _show_activation_dialog(self):
        """弹出激活码输入对话框"""
        try:
            from src.activation_window import ActivationDialog
            dlg = ActivationDialog(self, allow_skip=True)
            result = dlg.exec_()
            if dlg.is_activated():
                self._update_license_display()
                self.send_btn.setEnabled(True)
                self.input_area.setReadOnly(False)
                self._waiting = False
        except Exception as e:
            logger.error(f"Activation dialog error: {e}")

    def _on_license_expired(self):
        """
        许可证过期处理（由心跳线程通过信号触发，在主线程执行）:
        1. 禁用右侧输入区
        2. 弹出不可关闭的强制续费激活框
        """
        logger.warning("License expired detected, disabling input and showing renewal dialog")
        self.send_btn.setEnabled(False)
        self.input_area.setReadOnly(True)
        self._waiting = False

        self._stop_countdown()
        self._license_expires_at = None
        self.license_label.setText("🔑 已过期")
        self.license_label.setStyleSheet("color: #f85149; font-size: 12px; margin-left: 12px;")
        self.renew_btn.setVisible(True)
        self.renew_btn.setStyleSheet(
            "background: #f85149; color: white; border: none; border-radius: 4px; "
            "padding: 2px 10px; font-size: 12px; font-weight: bold;"
        )
        self._show_activation_dialog()

    # ===== 截图功能 =====

    def _on_screenshot(self):
        """截取截图 — 先最小化自身，然后显示全屏选区叠加层让用户框选"""
        try:
            self.showMinimized()
            QApplication.processEvents()
            QTimer.singleShot(500, self._do_screenshot)
        except Exception as e:
            logger.error(f"Screenshot error: {e}")

    def _do_screenshot(self):
        """延迟执行截图：先抓全屏，再弹出选区工具让用户自定义截取区域"""
        try:
            screen = QApplication.primaryScreen()
            full_pixmap = screen.grabWindow(0)
            if full_pixmap.isNull():
                logger.warning("Screenshot returned null pixmap")
                self.showNormal()
                self.raise_()
                self.activateWindow()
                return

            self._region_selector = _ScreenshotSelector(full_pixmap)
            self._region_selector.region_selected.connect(self._on_region_selected)
            self._region_selector.selection_cancelled.connect(self._on_region_cancelled)
            self._region_selector.showFullScreen()
        except Exception as e:
            logger.error(f"Screenshot capture error: {e}")
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _on_region_selected(self, pixmap):
        """用户完成框选后回调"""
        if not pixmap.isNull():
            self._add_image(pixmap)
            logger.info("Region screenshot captured successfully")
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_region_cancelled(self):
        """用户取消框选"""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ===== 图片附件功能 =====

    def _on_paste_image(self):
        """从剪贴板粘贴图片"""
        try:
            clipboard = QApplication.clipboard()
            mime = clipboard.mimeData()

            if mime.hasImage():
                image = mime.image()
                if not image.isNull():
                    pixmap = QPixmap.fromImage(image)
                    self._add_image(pixmap)
                    logger.info("Image pasted from clipboard")
                    return

            if mime.hasUrls():
                url = mime.urls()[0]
                path = url.toLocalFile()
                if os.path.isfile(path):
                    ext = os.path.splitext(path)[1].lower()
                    if ext in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"):
                        pixmap = QPixmap(path)
                        if not pixmap.isNull():
                            self._add_image(pixmap)
                            logger.info(f"Image pasted from file: {path}")
                            return

            logger.info("No image found in clipboard")
        except Exception as e:
            logger.error(f"Paste image error: {e}")

    def _on_select_image(self):
        """打开文件对话框选择图片"""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self, "选择图片", "",
                "图片文件 (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;所有文件 (*)"
            )
            if file_path and os.path.isfile(file_path):
                pixmap = QPixmap(file_path)
                if not pixmap.isNull():
                    self._add_image(pixmap)
                    logger.info(f"Image selected: {file_path}")
        except Exception as e:
            logger.error(f"Select image error: {e}")

    def _on_clear_images(self):
        """清空所有附件图片"""
        self._attached_images.clear()
        self._clear_preview_layout()
        self.image_preview_area.hide()
        logger.info("Images cleared")

    @staticmethod
    def _add_image(self, pixmap):
        """添加一张图片到附件列表并更新预览"""
        self._attached_images.append(pixmap)
        self._update_preview()

    def _clear_preview_layout(self):
        """清空预览布局中的所有缩略图"""
        while self.image_preview_layout.count():
            item = self.image_preview_layout.takeAt(1)
            if item.widget():
                item.widget().deleteLater()

    def _update_preview(self):
        """更新图片预览显示"""
        count = len(self._attached_images)
        if count == 0:
            self.image_preview_area.hide()
            return

        self._clear_preview_layout()
        self.image_preview_area.show()

        for i, pixmap in enumerate(self._attached_images):
            size = max(40, 80 - i * 10)
            thumb = pixmap.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            lbl = QLabel()
            lbl.setPixmap(thumb)
            lbl.setStyleSheet("border: 1px solid #dcdfe6; border-radius: 4px; padding: 2px; background: #fff;")
            lbl.setToolTip(f"图片 {i + 1}/{count}")
            self.image_preview_layout.insertWidget(i, lbl)

    def _images_to_base64_list(self):
        """将附件图片转换为 base64 字符串列表"""
        result = []
        for pixmap in self._attached_images:
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QBuffer.WriteOnly)
            pixmap.save(buf, "PNG")
            buf.close()
            b64 = base64.b64encode(ba.data()).decode("ascii")
            result.append(b64)
        return result

    def _save_images_to_temp(self):
        """将附件图片保存到临时文件，返回路径列表"""
        paths = []
        for i, pixmap in enumerate(self._attached_images):
            tmp = os.path.join(
                tempfile.gettempdir(),
                f"claude_feedback_img_{int(time.time())}_{i}.png",
            )
            pixmap.save(tmp, "PNG")
            paths.append(tmp)
        return paths

    # ===== 历史记录 =====

    def _load_history(self):
        """从文件加载历史记录"""
        try:
            if os.path.isfile(_HISTORY_FILE):
                with open(_HISTORY_FILE, "r", encoding="utf-8") as f:
                    self._history = json.load(f)
                today = datetime.now().strftime("%Y-%m-%d")
                self._today_count = sum(
                    1 for msg in self._history
                    if msg.get("role") == "user" and msg.get("timestamp", "").startswith(today)
                )
                logger.info(f"Loaded {len(self._history)} history messages")
        except Exception as e:
            logger.error(f"Failed to load history: {e}")

    def _save_history(self):
        """保存历史记录到文件"""
        try:
            os.makedirs(_HISTORY_DIR, exist_ok=True)
            with open(_HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self._history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save history: {e}")

    def _add_history_entry(self, role, content, project_dir=None):
        """添加一条历史记录"""
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "role": role,
            "content": content,
        }
        if project_dir:
            entry["project_dir"] = project_dir
        self._history.append(entry)
        self._save_history()

    def _restore_history_to_display(self):
        """启动时恢复历史记录到 AI 显示区域"""
        self.ai_display.clear()
        for entry in self._history:
            ts = entry.get("timestamp", "")
            role = entry.get("role", "")
            content = entry.get("content", "")
            project_dir = entry.get("project_dir")

            content_escaped = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            separator_html = (
                '<div style="color: #6c7086; margin: 8px 0 4px 0;">'
                '════════════════════════════════════════'
                f'<br>🤖 {ts}</div>'
            )

            if role == "ai":
                content_html = f'<div style="color: #a6e3a1; font-size: {self._font_size}px;">'
                if project_dir:
                    content_html += f'<div style="color: #89b4fa; font-size: {self._font_size}px;">📁 项目: {project_dir}</div>'
                self.ai_display.append(separator_html + content_html + content_escaped.replace("\n", "<br>") + "</div>")
            elif role == "user":
                user_header_html = (
                    f'<div style="color: #89b4fa; font-size: {self._font_size}px; '
                    f'border-left: 3px solid #89b4fa; padding-left: 8px; margin: 8px 0 2px 0;">'
                    f'👤 [{ts}] 用户反馈:</div>'
                )
                user_content_html = (
                    f'<div style="color: #cdd6f4; font-size: {self._font_size}px; '
                    f'border-left: 3px solid #89b4fa; padding-left: 8px;">'
                    f'{content_escaped.replace(chr(10), "<br>")}</div>'
                )
                self.ai_display.append(user_header_html + user_content_html)

        self.stats_label.setText(f"📊 今日: {self._today_count}")
        QTimer.singleShot(100, lambda: self.ai_display.verticalScrollBar().setValue(
            self.ai_display.verticalScrollBar().maximum()
        ))

    def _on_search_history(self):
        """搜索历史记录"""
        keyword = self.history_search.text().strip().lower()
        if not keyword:
            return
        filtered = [
            entry for entry in self._history
            if keyword in entry.get("content", "").lower()
        ]
        self._display_filtered_history(filtered, keyword)

    def _on_show_all_history(self):
        """显示全部历史"""
        self.history_search.clear()
        self.ai_display.clear()
        self._restore_history_to_display()

    def _display_filtered_history(self, entries, keyword):
        """显示搜索结果"""
        self.ai_display.clear()
        if not entries:
            self.ai_display.append(f'<div style="color: #6c7086;">🔍 未找到包含 "{keyword}" 的对话记录</div>')
            return

        self.ai_display.append(f'<div style="color: #6c7086;">🔍 搜索 "{keyword}" - 找到 {len(entries)} 条结果:</div>')
        for entry in entries:
            ts = entry.get("timestamp", "")
            role = entry.get("role", "")
            content = entry.get("content", "")
            content_escaped = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

            if role == "ai":
                separator_html = (
                    '<div style="color: #6c7086; margin: 8px 0 4px 0;">'
                    '══════════════════════════════'
                    f'<br>🤖 {ts}</div>'
                )
                self.ai_display.append(
                    separator_html +
                    f'<div style="color: #a6e3a1; font-size: {self._font_size}px;">'
                    f'{content_escaped.replace(chr(10), "<br>")}</div>'
                )
            elif role == "user":
                self.ai_display.append(
                    f'<div style="color: #89b4fa; font-size: {self._font_size}px; '
                    f'border-left: 3px solid #89b4fa; padding-left: 8px; margin: 8px 0 2px 0;">'
                    f'👤 [{ts}] 用户反馈:</div>'
                    f'<div style="color: #cdd6f4; font-size: {self._font_size}px; '
                    f'border-left: 3px solid #89b4fa; padding-left: 8px;">'
                    f'{content_escaped.replace(chr(10), "<br>")}</div>'
                )

    def _on_clear_history(self):
        """清空所有历史记录"""
        self._history.clear()
        self._save_history()
        self.ai_display.clear()
        self._today_count = 0
        self.stats_label.setText("📊 今日: 0")
        logger.info("History cleared")

    # ===== 许可证检查 =====

    def _check_license_valid(self):
        """检查许可证是否有效，无效时弹出激活并阻止使用"""
        try:
            from src import license_client
            valid, remaining, expires_at, _ = license_client.verify()
            if not valid and remaining == "网络异常":
                self._show_activation_dialog()
                return False
            if not valid:
                self._show_activation_dialog()
                return False
            return True
        except Exception as e:
            logger.error(f"License check error: {e}")
            return False

    # ===== 核心：AI 消息显示和用户反馈 =====

    def show_ai_message(self, summary, project_dir=None):
        """显示 AI 消息，进入等待用户输入状态"""
        if not self._check_license_valid():
            return
        self._waiting = True
        self.send_btn.setEnabled(True)
        self.input_area.setReadOnly(False)
        self.input_area.clear()
        self.input_area.setFocus()

        self._add_history_entry("ai", summary, project_dir)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        separator_html = (
            '<div style="color: #6c7086; margin: 8px 0 4px 0;">'
            '════════════════════════════════════════'
            f'<br>🤖 {timestamp}<br>'
            '</div>'
        )
        content_escaped = summary.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        content_html = f'<div style="color: #a6e3a1; font-size: {self._font_size}px;">'
        project_html = ""
        if project_dir:
            project_html = f'<div style="color: #89b4fa; font-size: {self._font_size}px;">📁 项目: {project_dir}</div>'
        self.ai_display.append(separator_html + content_html + project_html + content_escaped.replace("\n", "<br>") + "</div>")

        sb = self.ai_display.verticalScrollBar()
        sb.setValue(sb.maximum())

        notification.play()
        self.show()
        self.raise_()
        self.activateWindow()
        if self.windowState() & Qt.WindowMinimized:
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized | Qt.WindowActive)

    def _on_send(self):
        """用户点击发送"""
        if not self._waiting:
            return
        if not self._check_license_valid():
            return

        text = self.input_area.toPlainText().strip()
        if not text and not self._attached_images:
            return

        self._waiting = False
        self.send_btn.setEnabled(False)

        images_b64 = self._images_to_base64_list()
        images_json = json.dumps(images_b64) if images_b64 else "[]"

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 显示用户消息
        user_header_html = (
            f'<div style="color: #89b4fa; font-size: {self._font_size}px; '
            f'border-left: 3px solid #89b4fa; padding-left: 8px; margin: 8px 0 2px 0;">'
            f'👤 [{timestamp}] 用户反馈:</div>'
        )
        text_escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        user_content_html = (
            f'<div style="color: #cdd6f4; font-size: {self._font_size}px; '
            f'border-left: 3px solid #89b4fa; padding-left: 8px;">'
            f'{text_escaped.replace(chr(10), "<br>")}</div>'
        )

        if images_b64:
            user_content_html += (
                f'<div style="color: #89b4fa; font-size: {self._font_size}px; padding-left: 11px;">'
                f'📎 {len(images_b64)} 张图片已附加</div>'
            )

        self.ai_display.append(user_header_html + user_content_html)
        sb = self.ai_display.verticalScrollBar()
        sb.setValue(sb.maximum())

        # 记录历史
        self._add_history_entry("user", text)
        self._today_count += 1
        self.stats_label.setText(f"📊 今日: {self._today_count}")

        # 清空输入和附件
        self.input_area.clear()
        self._on_clear_images()

        # 发射信号
        self.feedback_submitted.emit(text, images_json)

    # ===== Properties =====

    @property
    def is_waiting(self):
        return self._waiting

    @property
    def auto_allow_enabled(self):
        return False

    @property
    def auto_keep_enabled(self):
        return False

    @property
    def auto_retry_enabled(self):
        return False

    # ===== 其他功能 =====

    def _on_renew_click(self):
        """点击续费按钮"""
        self._show_activation_dialog()
        self._update_license_display()

    def _on_check_update(self):
        """手动检查更新"""
        try:
            from src.auto_updater import check_update, show_update_dialog
            self.version_label.setText("检查中...")
            QApplication.processEvents()

            need_update, info = check_update()
            if need_update and info:
                latest = info.get("latestVersion", "?")
                if info.get("forceUpdate"):
                    show_update_dialog(info, self)
                else:
                    self.version_label.setText(f"发现新版本 V{latest}")
                    self.version_label.setStyleSheet("color: #d29922; font-size: 11px; cursor: pointer;")
                    QTimer.singleShot(3000, lambda: self.version_label.setText(f"V{self._get_current_version()}"))
            else:
                self.version_label.setText("已是最新版本 ✓")
                QTimer.singleShot(3000, lambda: self.version_label.setText(f"V{self._get_current_version()}"))
        except Exception as e:
            logger.error(f"Check update error: {e}")
            self.version_label.setText("检查失败")

    def _get_current_version(self):
        """获取当前版本号"""
        try:
            from src.license_client import CLIENT_VERSION
            return CLIENT_VERSION
        except ImportError:
            return "?.?.?"

    def _change_font_size(self, delta):
        """调整 AI 回复区字体大小"""
        new_size = max(10, min(24, self._font_size + delta))
        if new_size != self._font_size:
            self._font_size = new_size
            self.font_size_label.setText(f"{new_size}px")
            self._save_ui_settings()
            self.ai_display.clear()
            self._restore_history_to_display()

    def _set_window_icon(self):
        """设置窗口图标"""
        try:
            base_dir = ""
            if getattr(sys, "_MEIPASS", False):
                base_dir = sys._MEIPASS
            elif getattr(sys, "frozen", False):
                base_dir = os.path.dirname(sys.executable)
            elif hasattr(sys, "__compiled__"):
                base_dir = os.path.dirname(os.path.abspath(sys.executable))
            else:
                base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

            for name in ("icon.ico",):
                icon_path = os.path.join(base_dir, name)
                if os.path.isfile(icon_path):
                    self.setWindowIcon(QIcon(icon_path))
                    return
        except Exception as e:
            logger.debug(f"Set window icon error: {e}")

    def _load_ui_settings(self):
        """加载 UI 设置（字体大小等）"""
        try:
            if os.path.isfile(_SETTINGS_FILE):
                with open(_SETTINGS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._font_size = data.get("font_size", 14)
        except Exception:
            self._font_size = 14

    def _save_ui_settings(self):
        """保存 UI 设置"""
        try:
            os.makedirs(_HISTORY_DIR, exist_ok=True)
            data = {"font_size": self._font_size}
            with open(_SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception as e:
            logger.error(f"Save settings error: {e}")

    def _ensure_quota_saving_enabled(self):
        """确保省配额模式始终开启"""
        try:
            from src import vscode_config
            if not vscode_config.is_quota_saving_active():
                ok, msg = vscode_config.enable_quota_saving_mode(None)
                logger.info(f"Quota saving auto-enabled: {msg}")
        except Exception as e:
            logger.warning(f"Quota saving enable error: {e}")


class _ScreenshotSelector(QWidget):
    """全屏半透明叠加层，让用户拖拽框选截图区域"""

    region_selected = pyqtSignal(QPixmap)
    selection_cancelled = pyqtSignal()

    def __init__(self, full_pixmap):
        super().__init__()
        self._full_pixmap = full_pixmap
        self._origin = None
        self._current = None
        self._selecting = False

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)

    def paintEvent(self, event):
        from PyQt5.QtGui import QPainter, QColor, QPen, QBrush
        from PyQt5.QtCore import QRect

        painter = QPainter(self)
        # 绘制全屏截图
        painter.drawPixmap(0, 0, self._full_pixmap)

        # 绘制暗色遮罩
        full_rect = self.rect()
        painter.setBrush(QColor(0, 0, 0, 100))
        painter.setPen(Qt.NoPen)
        painter.drawRect(full_rect)

        if self._origin and self._current:
            rect = QRect(self._origin, self._current).normalized()
            # 清除选中区域的遮罩
            painter.setCompositionMode(QPainter.CompositionMode_Source)
            painter.drawPixmap(rect, self._full_pixmap, rect)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

            # 绘制选中边框
            painter.setPen(QPen(QColor(64, 158, 255), 2, Qt.SolidLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect)

            # 显示尺寸
            size_text = f"{rect.width()} × {rect.height()}"
            painter.setFont(QFont("Microsoft YaHei", 14))
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(rect, Qt.AlignCenter, size_text)
        else:
            painter.setFont(QFont("Microsoft YaHei", 14))
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(full_rect, Qt.AlignCenter, "拖拽框选截图区域，按 Esc 取消")

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._origin = event.pos()
            self._current = event.pos()
            self._selecting = True
            self.update()

    def mouseMoveEvent(self, event):
        if self._selecting:
            self._current = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._selecting:
            self._selecting = False
            from PyQt5.QtCore import QRect
            rect = QRect(self._origin, event.pos()).normalized()
            if rect.width() > 5 and rect.height() > 5:
                cropped = self._full_pixmap.copy(rect)
                self.region_selected.emit(cropped)
            else:
                self.selection_cancelled.emit()
            self.close()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.selection_cancelled.emit()
            self.close()
