"""AI 表情包九宫格工厂 - PySide6 桌面 GUI。

极简极客暗色风界面：
- 拖拽/点击加载图片
- 3x3 切图预览网格
- 批量处理队列
- 状态栏实时反馈
- 微信优化开关
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, Signal, QThread, QSize
from PySide6.QtGui import QPixmap, QImage, QDragEnterEvent, QDropEvent, QFont
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QFileDialog,
    QCheckBox,
    QStatusBar,
    QFrame,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QGroupBox,
    QProgressBar,
)

import cv2
import numpy as np

from core.pipeline import process_file, collect_images, ProcessReport, SUPPORTED_EXTS
from core.segmenter import segment_image, load_image

# --------------------------------------------------------------------------- #
# 暗色极客主题 QSS
# --------------------------------------------------------------------------- #
DARK_STYLE = """
QMainWindow, QWidget {
    background-color: #1a1a2e;
    color: #e0e0e0;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 13px;
}
QGroupBox {
    border: 1px solid #0f3460;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 14px;
    font-weight: bold;
    color: #00d2ff;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}
QPushButton {
    background-color: #0f3460;
    color: #00d2ff;
    border: 1px solid #00d2ff;
    border-radius: 4px;
    padding: 8px 18px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #16213e;
    border-color: #00fff5;
    color: #00fff5;
}
QPushButton:pressed {
    background-color: #0a1628;
}
QLabel#dropZone {
    border: 2px dashed #0f3460;
    border-radius: 8px;
    color: #5c6b8a;
    font-size: 15px;
    min-height: 80px;
}
QLabel#dropZone:hover {
    border-color: #00d2ff;
    color: #00d2ff;
}
QLabel#previewCell {
    border: 1px solid #0f3460;
    border-radius: 4px;
    background-color: #16213e;
}
QCheckBox {
    color: #b0b0b0;
    spacing: 6px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
}
QCheckBox::indicator:checked {
    background-color: #00d2ff;
    border-radius: 3px;
}
QCheckBox::indicator:unchecked {
    background-color: #2a2a4a;
    border: 1px solid #0f3460;
    border-radius: 3px;
}
QStatusBar {
    background-color: #0a0a1a;
    color: #00d2ff;
    border-top: 1px solid #0f3460;
    font-size: 12px;
}
QProgressBar {
    border: 1px solid #0f3460;
    border-radius: 3px;
    background-color: #16213e;
    text-align: center;
    color: #e0e0e0;
    max-height: 16px;
}
QProgressBar::chunk {
    background-color: #00d2ff;
    border-radius: 2px;
}
QSpinBox {
    background-color: #16213e;
    color: #e0e0e0;
    border: 1px solid #0f3460;
    border-radius: 3px;
    padding: 2px 6px;
}
QScrollArea {
    border: none;
}
"""


# --------------------------------------------------------------------------- #
# 后台处理线程
# --------------------------------------------------------------------------- #
class ProcessWorker(QThread):
    """在后台处理图片队列，避免阻塞 UI。"""

    progress = Signal(int, int)  # (当前序号, 总数)
    finished_one = Signal(object)  # ProcessReport
    all_done = Signal()

    def __init__(self, files: List[Path], size: int, wechat: bool, trim: bool):
        super().__init__()
        self.files = files
        self.size = size
        self.wechat = wechat
        self.trim = trim

    def run(self):
        total = len(self.files)
        for i, f in enumerate(self.files, 1):
            self.progress.emit(i, total)
            report = process_file(
                f, grid=(3, 3), size=self.size,
                wechat_optimize=self.wechat, trim_cells=self.trim,
            )
            self.finished_one.emit(report)
        self.all_done.emit()


# --------------------------------------------------------------------------- #
# 主窗口
# --------------------------------------------------------------------------- #
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI 表情包九宫格工厂 v1.0")
        self.setMinimumSize(820, 680)
        self.setAcceptDrops(True)

        self._worker: Optional[ProcessWorker] = None
        self._last_report: Optional[ProcessReport] = None

        self._build_ui()
        self.statusBar().showMessage("就绪 | 拖拽图片或文件夹到窗口开始处理")

    # ---- UI 构建 ---- #
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 8)
        root.setSpacing(10)

        # --- 顶部：标题 --- #
        title = QLabel("AI 表情包九宫格工厂")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #00d2ff; margin-bottom: 4px;")
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)

        # --- 拖拽区 --- #
        self.drop_label = QLabel("将图片或文件夹拖拽到此处\n或点击下方按钮选择文件")
        self.drop_label.setObjectName("dropZone")
        self.drop_label.setAlignment(Qt.AlignCenter)
        self.drop_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.drop_label.setMinimumHeight(90)
        root.addWidget(self.drop_label)

        # --- 按钮行 --- #
        btn_row = QHBoxLayout()
        self.btn_file = QPushButton("选择图片")
        self.btn_folder = QPushButton("选择文件夹")
        self.btn_file.clicked.connect(self._on_pick_files)
        self.btn_folder.clicked.connect(self._on_pick_folder)
        btn_row.addWidget(self.btn_file)
        btn_row.addWidget(self.btn_folder)
        root.addLayout(btn_row)

        # --- 设置行 --- #
        settings_group = QGroupBox("处理设置")
        settings_lay = QHBoxLayout(settings_group)
        self.chk_wechat = QCheckBox("微信优化 (240x240)")
        self.chk_wechat.setChecked(True)
        self.chk_trim = QCheckBox("智能修整边距")
        self.chk_trim.setChecked(True)
        self.spin_size = QSpinBox()
        self.spin_size.setRange(64, 1024)
        self.spin_size.setValue(240)
        self.spin_size.setSuffix(" px")
        settings_lay.addWidget(self.chk_wechat)
        settings_lay.addWidget(QLabel("尺寸:"))
        settings_lay.addWidget(self.spin_size)
        settings_lay.addWidget(self.chk_trim)
        settings_lay.addStretch()
        root.addWidget(settings_group)

        # --- 进度条 --- #
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        # --- 3x3 预览区 --- #
        preview_group = QGroupBox("切图预览 (3x3)")
        preview_lay = QGridLayout(preview_group)
        preview_lay.setSpacing(4)
        self.preview_labels: List[QLabel] = []
        for r in range(3):
            for c in range(3):
                lbl = QLabel()
                lbl.setObjectName("previewCell")
                lbl.setFixedSize(140, 140)
                lbl.setAlignment(Qt.AlignCenter)
                lbl.setScaledContents(False)
                preview_lay.addWidget(lbl, r, c)
                self.preview_labels.append(lbl)
        root.addWidget(preview_group)

        # --- 状态栏 --- #
        self.setStatusBar(QStatusBar())

    # ---- 拖拽事件 ---- #
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drop_label.setStyleSheet(
                "border: 2px dashed #00d2ff; color: #00d2ff; border-radius: 8px; min-height: 80px;"
            )

    def dragLeaveEvent(self, event):
        self.drop_label.setStyleSheet("")

    def dropEvent(self, event: QDropEvent):
        self.drop_label.setStyleSheet("")
        urls = event.mimeData().urls()
        paths = [Path(u.toLocalFile()) for u in urls if u.isLocalFile()]
        if paths:
            self._start_processing(paths)

    # ---- 文件选择 ---- #
    def _on_pick_files(self):
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTS))
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择图片", "", f"图片文件 ({exts})"
        )
        if files:
            self._start_processing([Path(f) for f in files])

    def _on_pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if d:
            self._start_processing([Path(d)])

    # ---- 处理逻辑 ---- #
    def _start_processing(self, paths: List[Path]):
        images = collect_images(paths)
        if not images:
            self.statusBar().showMessage("未找到可处理的图片文件")
            return

        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(images))
        self.progress_bar.setValue(0)
        self.statusBar().showMessage(f"开始处理 {len(images)} 张图片...")
        self._clear_preview()

        self._worker = ProcessWorker(
            files=images,
            size=self.spin_size.value(),
            wechat=self.chk_wechat.isChecked(),
            trim=self.chk_trim.isChecked(),
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_one.connect(self._on_finished_one)
        self._worker.all_done.connect(self._on_all_done)
        self._worker.start()

    def _on_progress(self, current: int, total: int):
        self.progress_bar.setValue(current)
        self.statusBar().showMessage(f"处理中... {current}/{total}")

    def _on_finished_one(self, report: ProcessReport):
        self._last_report = report
        if report.ok:
            self._show_preview(report)
        else:
            self.statusBar().showMessage(f"[错误] {report.src.name}: {report.error}")

    def _on_all_done(self):
        self.progress_bar.setVisible(False)
        if self._last_report and self._last_report.ok:
            self.statusBar().showMessage(
                f"完成! [{self._last_report.mode}模式] "
                f"输出: {self._last_report.out_dir}"
            )
        elif self._last_report:
            self.statusBar().showMessage(f"完成 (有错误)")

    # ---- 预览 ---- #
    def _clear_preview(self):
        for lbl in self.preview_labels:
            lbl.setPixmap(QPixmap())
            lbl.setText("")

    def _show_preview(self, report: ProcessReport):
        """显示最后处理的一张大图的 9 格预览。"""
        for i, fpath in enumerate(report.files[:9]):
            pix = QPixmap(str(fpath))
            if not pix.isNull():
                scaled = pix.scaled(
                    QSize(136, 136), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
                self.preview_labels[i].setPixmap(scaled)
            else:
                self.preview_labels[i].setText(f"{i+1}")


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_STYLE)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
