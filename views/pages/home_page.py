"""
首页组件（普通用户）
功能：颜值打分、配对、建议
"""

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QFrame, QHBoxLayout, QProgressBar
from PyQt6.QtCore import Qt
from ..styles.style_manager import apply_global_style

class HomePage(QWidget):
    def __init__(self):
        super().__init__()
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        
        # 摄像头画面占位符
        video_placeholder = QLabel("摄像头实时画面区域 (OpenCV)")
        video_placeholder.setObjectName("card_frame")
        video_placeholder.setFixedHeight(300)
        video_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(video_placeholder)
        
        # 上次测评结果卡片
        result_card = QFrame()
        result_card.setObjectName("card_frame")
        result_layout = QHBoxLayout(result_card)
        result_layout.addWidget(QLabel("上次颜值分: 88.5"))
        result_layout.addWidget(QLabel("肤质: 混合性"))
        layout.addWidget(result_card)
        
        # 进度条占位
        progress = QProgressBar()
        progress.setValue(75)
        layout.addWidget(QLabel("AI分析进度:"))
        layout.addWidget(progress)
        
        # 功能按钮
        btn_start = QPushButton("开始颜值测评")
        btn_pair = QPushButton("颜值配对")
        layout.addWidget(btn_start)
        layout.addWidget(btn_pair)
        
        self.setLayout(layout)
