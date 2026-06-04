"""
主窗口框架
包含顶部/底部导航栏、页面切换逻辑
"""

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QStackedWidget, QLabel,
)
from PyQt6.QtCore import Qt, pyqtSignal
from .pages.home_page import HomePage
from .pages.square_page import SquarePage
from .pages.fun_page import FunPage
from .pages.profile_page import ProfilePage
from .styles.style_manager import apply_global_style

class MainWindow(QMainWindow):
    # 定义退出登录信号
    logout_signal = pyqtSignal()
    
    def __init__(self, user_info=None):
        super().__init__()
        self.setWindowTitle("AI颜值社交桌面端")
        self.resize(1000, 700)
        
        # 存储当前登录用户信息
        self.user_info = user_info or {}
        
        # 初始化背景音乐管理器
        try:
            from utils.bgm_manager import BGMManager
            self.bgm_manager = BGMManager()
            # 如果用户设置了开启背景音乐，则开始播放
            if self.bgm_manager.is_enabled():
                self.bgm_manager.play()
        except ImportError:
            # 如果BGMManager不可用，跳过初始化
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
        
        # 显示当前用户名
        username = self.user_info.get('username', '用户')
        user_label = QLabel(f"👤 {username}")
        user_label.setStyleSheet("color: #B89BFF; font-weight: bold;")
        top_layout.addWidget(user_label)
        
        top_layout.addStretch()
        
        # 模拟导航按钮
        self.btn_home = QPushButton("主页")
        self.btn_square = QPushButton("广场")
        self.btn_fun = QPushButton("趣味")
        self.btn_profile = QPushButton("个人")
        
        top_layout.addWidget(self.btn_home)
        top_layout.addWidget(self.btn_square)
        top_layout.addWidget(self.btn_fun)
        top_layout.addWidget(self.btn_profile)
        
        # 页面堆叠器
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.addWidget(HomePage(self.user_info))
        self.stacked_widget.addWidget(SquarePage(self.user_info))  # 传递用户信息
        self.fun_page = FunPage(self.user_info)
        self.fun_page.set_main_window(self)  # 注入引用，让 fun_page 能调用 setup_privacy_guard
        self.stacked_widget.addWidget(self.fun_page)
        self.stacked_widget.addWidget(ProfilePage(self.user_info))  # 传递用户信息
        
        main_layout.addWidget(top_bar)
        main_layout.addWidget(self.stacked_widget)
        
        # 绑定按钮切换页面事件（伪代码逻辑）
        self.btn_home.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        self.btn_square.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(1))
        self.btn_fun.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(2))
        self.btn_profile.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(3))

        # ── 全屏模糊遮罩层（防窥使用，默认隐藏）──
        self.blur_overlay = QLabel(self)
        self.blur_overlay.setGeometry(0, 0, self.width(), self.height())
        self.blur_overlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.blur_overlay.setStyleSheet(
            "background-color: rgba(20, 20, 35, 230);"
            "color: #FF6B6B; font-size: 22px; font-weight: bold;"
        )
        self.blur_overlay.setText("🛡️ 屏幕已锁定\n\n检测到未经授权的人员")
        self.blur_overlay.hide()
        self.blur_overlay.raise_()  # 置于最顶层

        # ── 连接防窥控制器（由 fun_page 调用 setup_privacy_guard）──
        self.privacy_controller = None
    
    # ═══════════════════════════════════════════
    # 防窥接口
    # ═══════════════════════════════════════════

    def setup_privacy_guard(self, controller):
        """连接防窥控制器的信号到主窗口遮罩层"""
        self.privacy_controller = controller
        controller.blur_show_requested.connect(self._on_show_blur)
        controller.blur_hide_requested.connect(self._on_hide_blur)
        controller.lock_screen_requested.connect(self._on_lock_screen)

    def _on_show_blur(self, reason: str):
        """显示全屏模糊遮罩"""
        self.blur_overlay.setText(f"🛡️ {reason}")
        self.blur_overlay.show()
        self.blur_overlay.raise_()

    def _on_hide_blur(self):
        """隐藏全屏模糊遮罩"""
        self.blur_overlay.hide()

    def _on_lock_screen(self):
        """触发 Windows 锁屏"""
        import ctypes
        ctypes.windll.user32.LockWorkStation()

    def resizeEvent(self, event):
        """窗口大小变化时同步调整遮罩层"""
        super().resizeEvent(event)
        if hasattr(self, 'blur_overlay'):
            self.blur_overlay.setGeometry(0, 0, self.width(), self.height())

    # ═══════════════════════════════════════════
    # 退出登录
    # ═══════════════════════════════════════════

    def logout(self):
        """退出登录，关闭主窗口并发送信号"""
        from PyQt6.QtWidgets import QMessageBox
        
        reply = QMessageBox.question(
            self,
            "确认退出",
            "确定要退出登录吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # 清除用户信息
            self.user_info = {}
            # 发送退出信号
            self.logout_signal.emit()
            # 关闭主窗口
            self.close()