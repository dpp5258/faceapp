"""主窗口框架 — views/main_window.py

P5-5 裁剪后只剩两栏：**主页（检测）** 与 **个人**。
原有的「广场」「趣味」两栏、以及配套的全屏防窥遮罩都已移除 —— 它们对应的
社交/发帖、吃苹果游戏、面部匹配、屏幕防窥在 `03-功能清单与取舍.md` 里
已确定不做。

保留的原则：桌面端只负责「拍摄→检测→看分数」这一条主线，
追踪与展示的主战场是手机端（Flutter），电脑主要作为算力与存储宿主。
"""

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QStackedWidget, QLabel,
)
from PyQt6.QtCore import pyqtSignal

from .pages.home_page import HomePage
from .pages.profile_page import ProfilePage
from .styles.style_manager import apply_global_style


class MainWindow(QMainWindow):
    # 定义退出登录信号
    logout_signal = pyqtSignal()

    def __init__(self, user_info=None):
        super().__init__()
        self.setWindowTitle("AI 肌肤管理桌面端")
        self.resize(1000, 700)

        # 存储当前登录用户信息
        self.user_info = user_info or {}

        # 初始化背景音乐管理器（可选，缺依赖时静默跳过）
        try:
            from utils.bgm_manager import BGMManager
            self.bgm_manager = BGMManager()
            if self.bgm_manager.is_enabled():
                self.bgm_manager.play()
        except ImportError:
            pass

        # 应用全局样式
        apply_global_style(self)

        # 中央控件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # 顶部导航栏
        top_bar = QWidget()
        top_bar.setObjectName("top_bar")
        top_bar.setFixedHeight(60)
        top_layout = QHBoxLayout(top_bar)

        username = self.user_info.get('username', '用户')
        user_label = QLabel(f"👤 {username}")
        user_label.setStyleSheet("color: #B89BFF; font-weight: bold;")
        top_layout.addWidget(user_label)

        top_layout.addStretch()

        self.btn_home = QPushButton("主页")
        self.btn_profile = QPushButton("个人")
        top_layout.addWidget(self.btn_home)
        top_layout.addWidget(self.btn_profile)

        # 页面堆叠器
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.addWidget(HomePage(self.user_info))
        self.stacked_widget.addWidget(ProfilePage(self.user_info))

        main_layout.addWidget(top_bar)
        main_layout.addWidget(self.stacked_widget)

        self.btn_home.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        self.btn_profile.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(1))

    def logout(self):
        """退出登录：关窗并发信号（由登录窗接回）。"""
        from PyQt6.QtWidgets import QMessageBox

        reply = QMessageBox.question(
            self,
            "确认退出",
            "确定要退出登录吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.user_info = {}
            self.logout_signal.emit()
            self.close()
