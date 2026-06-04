"""
视图层 —— 纯 PyQt6 UI 组件
零业务逻辑：不导入 cv2/numpy/mediapipe/dashscope 或任何 function/* 模块
只负责：定义控件布局 + 发射信号 + 暴露公开方法供 Controller 调用
"""

import os
import traceback
from typing import Optional

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QLabel, QPushButton, QFileDialog,
    QVBoxLayout, QHBoxLayout, QTextEdit, QComboBox, QSplitter,
    QMessageBox,
)
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import Qt, pyqtSignal


class MainWindow(QMainWindow):
    """
    纯 View 组件：
      - 发射信号通知 Controller 用户操作
      - 暴露公开方法供 Controller 更新显示
    """

    # ---- 信号（View → Controller） ----
    scoring_requested = pyqtSignal()  # 用户点击"开始打分"

    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI 智能皮肤检测与护理顾问系统")
        self.resize(1100, 750)
        self._current_img_path: Optional[str] = None
        try:
            self._build_ui()
            print("[视图] ✅ 主界面构建完成")
        except Exception as e:
            print(f"[视图] ❌ 界面构建失败: {e}")
            traceback.print_exc()
            raise

    # ======================== UI 构建 ========================
    def _build_ui(self):
        """创建所有控件和布局（纯 Qt 代码）"""
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QHBoxLayout(main_widget)

        # --- 左侧：图片展示与操作区 ---
        left_layout = QVBoxLayout()

        self.image_label = QLabel("📷 请加载照片")
        self.image_label.setFixedSize(450, 450)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet(
            "border: 2px solid #ccc; background-color: #f9f9f9; border-radius: 8px;"
        )

        self.gender_combo = QComboBox()
        self.gender_combo.addItems(["女性 (Female)", "男性 (Male)"])

        btn_layout = QHBoxLayout()
        self.load_btn = QPushButton("📂 选择照片")
        self.score_btn = QPushButton("✨ 开始打分")
        self.load_btn.clicked.connect(self._on_load_image)
        self.score_btn.clicked.connect(self.scoring_requested.emit)
        btn_layout.addWidget(self.load_btn)
        btn_layout.addWidget(self.score_btn)

        left_layout.addWidget(self.image_label)
        left_layout.addWidget(self.gender_combo)
        left_layout.addLayout(btn_layout)

        # --- 右侧：上下分割面板 (CV 数据 + AI 建议) ---
        right_splitter = QSplitter(Qt.Orientation.Vertical)

        self.report_text = QTextEdit()
        self.report_text.setReadOnly(True)
        self.report_text.setMaximumHeight(300)
        self.report_text.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 13px; "
            "background-color: #2b2b2b; color: #dcdcdc;"
        )

        self.ai_suggestion_text = QTextEdit()
        self.ai_suggestion_text.setReadOnly(True)
        self.ai_suggestion_text.setStyleSheet(
            "font-family: 'Microsoft YaHei', sans-serif; font-size: 14px; "
            "padding: 10px; line-height: 1.5;"
        )
        self.ai_suggestion_text.setPlaceholderText(
            "💡 点击'开始打分'后，AI 皮肤分析大师将根据您的数据生成专属护肤建议..."
        )

        right_splitter.addWidget(self.report_text)
        right_splitter.addWidget(self.ai_suggestion_text)
        right_splitter.setStretchFactor(0, 1)
        right_splitter.setStretchFactor(1, 3)

        layout.addLayout(left_layout)
        layout.addWidget(right_splitter)

    # ======================== 内部事件（不涉及业务逻辑） ========================
    def _on_load_image(self):
        """打开文件对话框选择照片（纯 View 操作）"""
        try:
            file, _ = QFileDialog.getOpenFileName(
                self, "选择照片", "",
                "图片文件 (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)"
            )
            if file:
                self._current_img_path = file
                success = self.display_image(file)
                if not success:
                    print(f"[视图] ⚠️ 图片加载失败，但路径已记录: {file}")
                self.report_text.clear()
                self.ai_suggestion_text.clear()
                self.ai_suggestion_text.setPlaceholderText("正在准备新的分析...")
        except Exception as e:
            print(f"[视图] ❌ 文件选择对话框异常: {e}")
            traceback.print_exc()

    # ======================== 公开方法（Controller → View） ========================

    def display_image(self, file_path: str) -> bool:
        """在左侧面板显示图片，返回是否成功"""
        try:
            if not os.path.exists(file_path):
                print(f"[视图] ❌ 图片文件不存在: {file_path}")
                self.image_label.setText("📷 文件不存在")
                return False

            pixmap = QPixmap(file_path)
            if pixmap.isNull():
                print(f"[视图] ❌ 无法解码图片（格式不支持或文件损坏）: {file_path}")
                self.image_label.setText("📷 图片格式不支持或已损坏")
                return False

            scaled = pixmap.scaled(
                self.image_label.width(), self.image_label.height(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.image_label.setPixmap(scaled)
            print(f"[视图] ✅ 图片加载成功: {os.path.basename(file_path)} "
                  f"({pixmap.width()}x{pixmap.height()})")
            return True
        except Exception as e:
            print(f"[视图] ❌ 图片显示异常: {file_path} — {e}")
            traceback.print_exc()
            self.image_label.setText("📷 图片加载失败")
            return False

    def set_report_text(self, text: str) -> None:
        """替换 CV 报告面板的全部文本"""
        self.report_text.setPlainText(text)

    def append_report_line(self, line: str) -> None:
        """追加一行到 CV 报告面板"""
        self.report_text.append(line)

    def clear_ai_suggestion(self) -> None:
        """清空 AI 建议面板"""
        self.ai_suggestion_text.clear()

    def append_ai_chunk(self, chunk: str) -> None:
        """追加 AI 流式文本块（打字机效果）"""
        self.ai_suggestion_text.insertPlainText(chunk)
        scrollbar = self.ai_suggestion_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def append_ai_completion(self, text: str) -> None:
        """追加 AI 完成提示"""
        self.ai_suggestion_text.append(text)

    def get_gender(self) -> str:
        """返回当前选择的性别（'male' 或 'female'）"""
        return 'male' if self.gender_combo.currentIndex() == 1 else 'female'

    def get_current_image_path(self) -> Optional[str]:
        """返回当前加载的图片路径"""
        if self._current_img_path and os.path.exists(self._current_img_path):
            return self._current_img_path
        return None

    def set_buttons_enabled(self, enabled: bool) -> None:
        """启用/禁用操作按钮（分析中禁用防重复点击）"""
        self.load_btn.setEnabled(enabled)
        self.score_btn.setEnabled(enabled)

    def show_error(self, title: str, message: str) -> None:
        """弹出错误对话框并输出到控制台"""
        print(f"[视图] ❌ {title}: {message}")
        try:
            QMessageBox.critical(self, title, message)
        except Exception as e:
            print(f"[视图] ❌ 错误对话框显示失败: {e}")
