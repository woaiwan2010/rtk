"""样式定义模块 - 定义应用的所有 QSS 样式"""

MAIN_STYLE = """
QWidget {
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
}
QMainWindow {
    background-color: #f5f7fa;
}

/* ===== 顶部工具栏 ===== */
#topBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e4e7ed;
    padding: 6px 12px;
}
#topBar QLabel {
    color: #303133;
    font-size: 14px;
    font-weight: bold;
}
#statusLabel {
    color: #67C23A;
    font-size: 12px;
    padding: 2px 8px;
    background-color: #f0f9eb;
    border-radius: 4px;
}

/* ===== 左侧面板 - AI 回复区 ===== */
#aiPanel {
    background-color: #ffffff;
    border: 1px solid #e4e7ed;
    border-radius: 8px;
}
#aiPanelHeader {
    background-color: #f5f7fa;
    border-bottom: 1px solid #e4e7ed;
    border-radius: 8px 8px 0 0;
    padding: 8px 12px;
}
#aiPanelHeader QLabel {
    font-weight: bold;
    color: #409EFF;
    font-size: 14px;
}
#aiMessageArea {
    background-color: #1e1e2e;
    color: #cdd6f4;
    border: none;
    border-radius: 0 0 8px 8px;
    padding: 12px;
    font-family: "Cascadia Code", "Consolas", "Microsoft YaHei", monospace;
    font-size: 13px;
    line-height: 1.6;
}

/* ===== 右侧面板 - 输入区 ===== */
#inputPanel {
    background-color: #ffffff;
    border: 1px solid #e4e7ed;
    border-radius: 8px;
}
#inputHeader {
    background-color: #f5f7fa;
    border-bottom: 1px solid #e4e7ed;
    border-radius: 8px 8px 0 0;
    padding: 8px 12px;
}
#inputHeader QLabel {
    font-weight: bold;
    color: #E6A23C;
    font-size: 14px;
}
#inputArea {
    background-color: #ffffff;
    color: #303133;
    border: 1px solid #dcdfe6;
    border-radius: 6px;
    padding: 10px;
    font-size: 14px;
    line-height: 1.5;
}
#inputArea:focus {
    border-color: #409EFF;
}
#placeholderLabel {
    color: #c0c4cc;
    font-size: 13px;
}
#tipsLabel {
    color: #909399;
    font-size: 11px;
    background-color: #fdf6ec;
    border: 1px solid #faecd8;
    border-radius: 4px;
    padding: 6px 10px;
}

/* ===== 按钮 ===== */
#sendButton {
    background-color: #409EFF;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 10px 28px;
    font-size: 14px;
    font-weight: bold;
    min-height: 40px;
}
#sendButton:hover {
    background-color: #66b1ff;
}
#sendButton:pressed {
    background-color: #3a8ee6;
}
#sendButton:disabled {
    background-color: #a0cfff;
}

/* ===== 底部状态栏 ===== */
#bottomBar {
    background-color: #ffffff;
    border-top: 1px solid #e4e7ed;
    padding: 4px 12px;
}
#bottomBar QCheckBox {
    color: #606266;
    font-size: 12px;
    spacing: 4px;
}
#bottomBar QCheckBox::indicator {
    width: 14px;
    height: 14px;
}
#versionLabel {
    color: #909399;
    font-size: 11px;
}
#statsLabel {
    color: #909399;
    font-size: 11px;
}

/* ===== 附件区域 ===== */
#attachmentSection {
    background-color: #f5f7fa;
    border: 1px dashed #dcdfe6;
    border-radius: 6px;
    padding: 8px;
}
#attachmentSection QLabel {
    color: #909399;
    font-size: 12px;
}
QPushButton.attachBtn {
    background-color: #ffffff;
    color: #606266;
    border: 1px solid #dcdfe6;
    border-radius: 4px;
    padding: 4px 12px;
    font-size: 12px;
}
QPushButton.attachBtn:hover {
    color: #409EFF;
    border-color: #c6e2ff;
    background-color: #ecf5ff;
}

/* ===== 滚动条 ===== */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #c0c4cc;
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: #909399;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
"""
