"""
趣味功能页（普通用户）
功能：面部体感游戏、面部匹配、屏幕防窥
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox,
    QPushButton, QCheckBox, QFrame, QMessageBox, QScrollArea,
)
from PyQt6.QtCore import Qt

from ..styles.style_manager import apply_global_style


class FunPage(QWidget):
    def __init__(self, user_info=None):
        super().__init__()
        self.user_info = user_info or {}
        self.user_id = self.user_info.get('id', None)
        self.privacy_controller = None
        self._main_window = None  # 由 MainWindow 注入

        apply_global_style(self)

        layout = QVBoxLayout()
        layout.setSpacing(12)

        # ═══════════════════════════════════════════
        # 游戏功能组（hardcoded — 待开发）
        # ═══════════════════════════════════════════
        game_group = QGroupBox("🎮 面部体感游戏")
        game_layout = QVBoxLayout(game_group)
        game_layout.addWidget(QLabel("通过摇头、张嘴控制游戏角色吃掉苹果！"))
        btn_start_game = QPushButton("开始游戏 (弹出新窗口)")
        btn_start_game.clicked.connect(self._on_game_clicked)
        game_layout.addWidget(btn_start_game)
        layout.addWidget(game_group)

        # ═══════════════════════════════════════════
        # 面部匹配功能组（✅ 已实现）
        # ═══════════════════════════════════════════
        match_group = QGroupBox("🔗 面部匹配")
        match_layout = QVBoxLayout(match_group)
        match_layout.addWidget(QLabel(
            "基于人脸特征向量，在注册用户中寻找与你最相似的人。\n"
            "匹配成功后可以获取对方的联系方式。"
        ))
        self.btn_start_match = QPushButton("🔍 开始匹配")
        self.btn_start_match.setObjectName("success_btn")
        self.btn_start_match.clicked.connect(self._on_match_clicked)
        if not self.user_id:
            self.btn_start_match.setEnabled(False)
            self.btn_start_match.setToolTip("请先登录")
        match_layout.addWidget(self.btn_start_match)
        layout.addWidget(match_group)

        # ═══════════════════════════════════════════
        # 防窥功能组 — 实时状态仪表盘
        # ═══════════════════════════════════════════
        privacy_group = QGroupBox("🛡️ 屏幕防窥")
        privacy_layout = QVBoxLayout(privacy_group)
        privacy_layout.setSpacing(6)

        # 状态行
        status_row = QHBoxLayout()
        status_row.addWidget(QLabel("状态:"))
        self.lbl_privacy_state = QLabel("⚪ 未启动")
        self.lbl_privacy_state.setStyleSheet("font-weight: bold; font-size: 14px;")
        status_row.addWidget(self.lbl_privacy_state)
        status_row.addStretch()
        privacy_layout.addLayout(status_row)

        # 提示文字
        self.lbl_privacy_hint = QLabel(
            "开启后，摄像头将持续监控屏幕前人脸。\n"
            "检测到陌生人或多人围观时，将自动模糊屏幕内容。"
        )
        self.lbl_privacy_hint.setStyleSheet("color: #888; font-size: 12px;")
        privacy_layout.addWidget(self.lbl_privacy_hint)

        # 事件日志区
        self.lbl_event_title = QLabel("📋 事件记录:")
        self.lbl_event_title.setStyleSheet("color: #666; font-size: 12px;")
        self.lbl_event_title.hide()
        privacy_layout.addWidget(self.lbl_event_title)

        self.event_frame = QScrollArea()
        self.event_frame.setWidgetResizable(True)
        self.event_frame.setMaximumHeight(160)
        self.event_frame.setStyleSheet(
            "QScrollArea { background-color: #1A1A2E; border-radius: 4px; border: none; }"
            "QScrollBar:vertical { width: 6px; background: #2A2A3E; border-radius: 3px; }"
            "QScrollBar::handle:vertical { background: #555; border-radius: 3px; min-height: 20px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
        )
        self.event_frame.hide()
        self._event_inner = QWidget()
        self._event_inner.setStyleSheet("background-color: #1A1A2E;")
        self.event_layout = QVBoxLayout(self._event_inner)
        self.event_layout.setSpacing(1)
        self.event_layout.addStretch()
        self.event_frame.setWidget(self._event_inner)
        self.event_labels: list[QLabel] = []
        privacy_layout.addWidget(self.event_frame)

        # 开关复选框
        self.cb_privacy = QCheckBox("启用屏幕防窥监控")
        self.cb_privacy.setStyleSheet("font-size: 14px; font-weight: bold;")
        self.cb_privacy.stateChanged.connect(self._on_privacy_toggled)
        privacy_layout.addWidget(self.cb_privacy)

        layout.addWidget(privacy_group)

        layout.addStretch()
        self.setLayout(layout)

    # ═══════════════════════════════════════════
    # MainWindow 引用注入
    # ═══════════════════════════════════════════

    def set_main_window(self, main_window):
        """由 MainWindow 在构造后调用，注入引用"""
        self._main_window = main_window

    # ═══════════════════════════════════════════
    # 事件处理
    # ═══════════════════════════════════════════

    def _on_match_clicked(self):
        """打开面部匹配弹窗"""
        if not self.user_id:
            return
        from ..fun_windows.match_window import MatchWindow
        match_win = MatchWindow(self.user_id, parent=self)
        match_win.exec()

    def _on_game_clicked(self):
        """启动吃苹果游戏"""
        # 与防窥互斥检查
        if self.privacy_controller and self.privacy_controller.is_running:
            QMessageBox.warning(
                self, "摄像头冲突",
                "屏幕防窥正在使用摄像头，请先关闭防窥监控后再启动游戏。"
            )
            return

        from ..fun_windows.game_window import GameWindow
        game_win = GameWindow(parent=self)
        game_win.exec()

    # ═══════════════════════════════════════════
    # 防窥：开关逻辑
    # ═══════════════════════════════════════════

    def _on_privacy_toggled(self, state):
        """复选框状态变化 → 启动/停止防窥"""
        if state:
            self._start_privacy()
        else:
            self._stop_privacy()

    def _start_privacy(self):
        """启动防窥监控"""
        if not self.user_id:
            QMessageBox.warning(self, "提示", "请先登录")
            self.cb_privacy.blockSignals(True)
            self.cb_privacy.setChecked(False)
            self.cb_privacy.blockSignals(False)
            return

        # 延迟导入，避免循环依赖
        from Controllers.privacy_controller import PrivacyController

        # 创建控制器
        self.privacy_controller = PrivacyController(self.user_id)

        if not self.privacy_controller.is_ready:
            QMessageBox.warning(
                self, "无法启动",
                "你尚未录入人脸特征，请先在主页完成一次面部测评后再开启防窥。"
            )
            self.cb_privacy.blockSignals(True)
            self.cb_privacy.setChecked(False)
            self.cb_privacy.blockSignals(False)
            self.privacy_controller = None
            return

        # 连接状态信号到仪表盘更新
        self.privacy_controller.status_updated.connect(self._update_dashboard)

        # 连接控制器到主窗口遮罩层
        if self._main_window:
            self._main_window.setup_privacy_guard(self.privacy_controller)

        # 启动
        self.privacy_controller.start()

    def _stop_privacy(self):
        """停止防窥监控"""
        if self.privacy_controller:
            self.privacy_controller.stop()
            self.privacy_controller = None

        self.lbl_privacy_state.setText("⚪ 已停止")
        self.lbl_privacy_state.setStyleSheet(
            "font-weight: bold; font-size: 14px; color: #888;"
        )
        self.lbl_event_title.hide()
        self.event_frame.hide()

    # ═══════════════════════════════════════════
    # 防窥：仪表盘更新
    # ═══════════════════════════════════════════

    def _update_dashboard(self, status: dict):
        """接收 PrivacyController 的状态快照，刷新 UI"""
        state_text = status.get("state_text", "⚪ 已停止")
        running = status.get("running", False)

        # 状态指示灯
        if "🟢" in state_text:
            color = "#4CAF50"
        elif "🚨" in state_text or "⚠️" in state_text:
            color = "#FF9800"
        elif "🔒" in state_text:
            color = "#FF6B6B"
        else:
            color = "#888"

        self.lbl_privacy_state.setText(f"状态: {state_text}")
        self.lbl_privacy_state.setStyleSheet(
            f"font-weight: bold; font-size: 14px; color: {color};"
        )

        # 事件日志
        events = status.get("events", [])
        if events:
            self.lbl_event_title.show()
            self.event_frame.show()
            self._render_events(events)
        elif not running:
            self.lbl_event_title.hide()
            self.event_frame.hide()

    def _render_events(self, events: list[str]):
        """渲染事件日志标签"""
        # 清除旧标签
        for lbl in self.event_labels:
            self.event_layout.removeWidget(lbl)
            lbl.deleteLater()
        self.event_labels.clear()

        # 添加新标签（最多 5 条）
        for e in events[:5]:
            lbl = QLabel(e)
            lbl.setStyleSheet("color: #AAA; font-size: 11px; padding: 1px 4px;")
            self.event_layout.addWidget(lbl)
            self.event_labels.append(lbl)
