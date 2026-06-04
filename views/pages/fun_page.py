"""
趣味功能页（普通用户）
功能：面部体感游戏、面部匹配、屏幕防窥
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QGroupBox, QPushButton, QCheckBox
)
from PyQt6.QtCore import Qt

from ..styles.style_manager import apply_global_style


class FunPage(QWidget):
    def __init__(self, user_info=None):
        super().__init__()
        self.user_info = user_info or {}
        self.user_id = self.user_info.get('id', None)

        # 应用全局样式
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
        # 防窥功能组（hardcoded — 待开发）
        # ═══════════════════════════════════════════
        privacy_group = QGroupBox("🛡️ 屏幕防窥")
        privacy_layout = QVBoxLayout(privacy_group)
        privacy_layout.addWidget(QLabel("开启后，检测到陌生人将自动模糊屏幕"))
        self.cb_privacy = QCheckBox("启用屏幕防窥监控")
        self.cb_privacy.stateChanged.connect(self._on_privacy_toggled)
        privacy_layout.addWidget(self.cb_privacy)
        layout.addWidget(privacy_group)

        layout.addStretch()
        self.setLayout(layout)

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
        """游戏功能（待开发）"""
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.information(self, "提示", "面部体感游戏功能正在开发中，敬请期待！")

    def _on_privacy_toggled(self, state):
        """防窥开关（待开发）"""
        pass  # TODO: 实现防窥后台线程启动/停止
