"""
管理员专属后台主窗口
包含多标签页导航：内容审核、用户管理、个人中心
"""

from PyQt6.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QTabWidget, QLabel, QHBoxLayout
from .pages.content_audit_page import ContentAuditPage
from .pages.user_audit_page import UserAuditPage
from .pages.profile_page import ProfilePage
from .pages.announcement_management_page import AnnouncementManagementPage
from .styles.style_manager import apply_global_style

class AdminWindow(QMainWindow):
    def __init__(self, user_info=None):
        super().__init__()
        self.setWindowTitle("管理员后台")
        self.resize(1000, 700)
        
        # 存储当前登录管理员信息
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
        
        # 顶部管理员信息栏
        top_bar = QWidget()
        top_bar.setObjectName("top_bar")
        top_bar.setFixedHeight(60)
        top_layout = QHBoxLayout(top_bar)
        
        # 显示管理员用户名
        username = self.user_info.get('username', '管理员')
        admin_label = QLabel(f"👑 管理员: {username}")
        admin_label.setStyleSheet("color: #B89BFF; font-weight: bold; font-size: 12pt;")
        top_layout.addWidget(admin_label)
        
        top_layout.addStretch()
        
        main_layout.addWidget(top_bar)
        
        # ==================== 多标签页容器 ====================
        self.tab_widget = QTabWidget()
        
        # Tab 1: 内容审核（帖子审核）
        self.content_audit_page = ContentAuditPage(admin_info=self.user_info)
        self.tab_widget.addTab(self.content_audit_page, "📝 内容审核")
        
        # Tab 2: 用户账号管理
        self.user_audit_page = UserAuditPage()
        self.tab_widget.addTab(self.user_audit_page, "👥 用户管理")
        
        # Tab 3: 管理员个人中心
        self.admin_profile_page = ProfilePage(self.user_info)
        self.tab_widget.addTab(self.admin_profile_page, "👤 个人中心")
        
        # Tab 4: 公告管理
        from .pages.announcement_management_page import AnnouncementManagementPage
        self.announcement_management_page = AnnouncementManagementPage(admin_info=self.user_info)
        self.tab_widget.addTab(self.announcement_management_page, "📢 公告管理")
        
        main_layout.addWidget(self.tab_widget)