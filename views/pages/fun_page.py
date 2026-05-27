"""
趣味功能页（普通用户）
功能：游戏入口、防窥开关
"""

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QGroupBox, QPushButton, QCheckBox
from ..styles.style_manager import apply_global_style

class FunPage(QWidget):
    def __init__(self):
        super().__init__()
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        
        # 游戏功能组
        game_group = QGroupBox("面部体感游戏")
        game_layout = QVBoxLayout(game_group)
        game_layout.addWidget(QLabel("通过摇头、张嘴控制游戏角色！"))
        btn_start_game = QPushButton("开始游戏 (弹出新窗口)")
        game_layout.addWidget(btn_start_game)
        
        # 防窥功能组
        privacy_group = QGroupBox("屏幕防窥")
        privacy_layout = QVBoxLayout(privacy_group)
        privacy_layout.addWidget(QLabel("开启后，检测到陌生人将自动模糊屏幕"))
        cb_privacy = QCheckBox("启用屏幕防窥监控")
        privacy_layout.addWidget(cb_privacy)
        
        layout.addWidget(game_group)
        layout.addWidget(privacy_group)
        self.setLayout(layout)
