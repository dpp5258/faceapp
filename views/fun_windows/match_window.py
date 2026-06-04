"""
面部匹配结果弹窗 (V层)
打开即自动匹配，展示结果列表
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QWidget, QMessageBox,
    QProgressBar, QSizePolicy, QApplication,
)
from PyQt6.QtCore import Qt

from Controllers.match_controller import FaceMatchController
from ..styles.style_manager import apply_global_style


class MatchWindow(QDialog):
    """面部匹配结果弹窗 — 打开即自动匹配"""

    def __init__(self, user_id: int, parent=None):
        super().__init__(parent)
        self.user_id = user_id

        self.setWindowTitle("面部匹配 — 寻找相似的人")
        self.resize(480, 500)
        self.setMinimumSize(400, 380)
        apply_global_style(self)

        self._build_ui()

        # 打开即自动执行匹配
        self._run_match()

    # ═══════════════════════════════════════════
    # UI 构建
    # ═══════════════════════════════════════════

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(12)

        # 标题
        title = QLabel("🔗 面部匹配结果")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #B89BFF;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title)

        # 状态提示
        self.status_label = QLabel("⏳ 正在匹配中...")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("color: #888; font-size: 14px; padding: 8px;")
        main_layout.addWidget(self.status_label)

        # 结果滚动区
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.result_container = QWidget()
        self.result_layout = QVBoxLayout(self.result_container)
        self.result_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.result_layout.setSpacing(8)

        self.scroll_area.setWidget(self.result_container)
        main_layout.addWidget(self.scroll_area, 1)

        # 关闭按钮
        self.btn_close = QPushButton("关闭")
        self.btn_close.clicked.connect(self.close)
        main_layout.addWidget(self.btn_close)

    # ═══════════════════════════════════════════
    # 匹配逻辑
    # ═══════════════════════════════════════════

    def _run_match(self):
        """执行匹配并渲染结果"""
        try:
            controller = FaceMatchController(self.user_id)
            results, error = controller.run_match()

            if error:
                self._show_message(error)
                return

            self.status_label.setText(f"✅ 找到 {len(results)} 个相似用户")
            self.status_label.setStyleSheet("color: #4CAF50; font-size: 14px; padding: 8px;")
            self._render_results(results)

        except Exception as e:
            self._show_message(f"匹配过程异常: {str(e)}")

    def _show_message(self, message: str):
        """显示提示消息（无结果时）"""
        self.status_label.setText("ℹ️ 暂无匹配结果")
        self.status_label.setStyleSheet("color: #888; font-size: 14px; padding: 8px;")

        hint = QLabel(message)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("color: #666; font-size: 13px; padding: 30px;")
        hint.setWordWrap(True)
        self.result_layout.addWidget(hint)

    # ═══════════════════════════════════════════
    # 结果渲染
    # ═══════════════════════════════════════════

    def _render_results(self, results: list[dict]):
        """逐条渲染匹配结果卡片"""
        for r in results:
            card = self._create_card(r)
            self.result_layout.addWidget(card)
        self.result_layout.addStretch()

    def _create_card(self, result: dict) -> QFrame:
        """创建单条结果卡片"""
        card = QFrame()
        card.setObjectName("card_frame")
        card.setStyleSheet(
            "QFrame#card_frame { background-color: #1E1E2E; border-radius: 8px; "
            "border: 1px solid #333; padding: 12px; }"
        )

        layout = QVBoxLayout(card)
        layout.setSpacing(6)

        # ── 行1: 用户 ID + 用户名 + 相似度 ──
        row1 = QHBoxLayout()

        id_label = QLabel(f"ID: {result['user_id']}")
        id_label.setStyleSheet("color: #666; font-size: 12px;")
        row1.addWidget(id_label)

        name_label = QLabel(f"👤 {result['username']}")
        name_label.setStyleSheet("font-size: 15px; font-weight: bold; color: #E0E0E0;")
        row1.addWidget(name_label)

        row1.addStretch()

        score_text = f"{result['score']*100:.1f}%"
        score_label = QLabel(score_text)
        score_label.setStyleSheet(self._score_style(result['score']))
        row1.addWidget(score_label)

        layout.addLayout(row1)

        # ── 行2: 相似度进度条 ──
        progress = QProgressBar()
        progress.setFixedHeight(8)
        progress.setRange(0, 100)
        progress.setValue(int(result['score'] * 100))
        progress.setTextVisible(False)
        progress.setStyleSheet(self._progress_style(result['score']))
        layout.addWidget(progress)

        # ── 行3: 联系方式 ──
        phone = result.get('phone', '')
        if phone:
            masked = phone[:3] + "****" + phone[-4:] if len(phone) >= 7 else "****"
            phone_btn = QPushButton(f"📞 {masked}  (点击查看)")
            phone_btn.setStyleSheet(
                "QPushButton { background: transparent; color: #9368E9; border: none; "
                "font-size: 12px; text-align: left; }"
                "QPushButton:hover { color: #B89BFF; }"
            )
            phone_btn.clicked.connect(
                lambda checked, p=phone, u=result['username']: self._show_phone(p, u)
            )
            layout.addWidget(phone_btn)
        else:
            no_phone = QLabel("📞 未填写联系方式")
            no_phone.setStyleSheet("color: #555; font-size: 12px;")
            layout.addWidget(no_phone)

        return card

    def _show_phone(self, phone: str, username: str):
        """弹窗显示完整手机号"""
        QMessageBox.information(
            self,
            f"{username} 的联系方式",
            f"📞 手机号: {phone}\n\n快去联系ta吧！"
        )

    # ═══════════════════════════════════════════
    # 样式工具
    # ═══════════════════════════════════════════

    def _score_style(self, score: float) -> str:
        if score >= 0.8:
            color = "#4CAF50"
        elif score >= 0.65:
            color = "#FFC107"
        else:
            color = "#FF9800"
        return f"font-size: 18px; font-weight: bold; color: {color};"

    def _progress_style(self, score: float) -> str:
        if score >= 0.8:
            color = "#4CAF50"
        elif score >= 0.65:
            color = "#FFC107"
        else:
            color = "#FF9800"
        return (
            f"QProgressBar {{ background-color: #2A2A3E; border-radius: 4px; border: none; }}"
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
        )
