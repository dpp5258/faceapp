"""
登录与注册窗口
包含登录页和注册页的切换逻辑
"""

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QLabel, QFrame, QCheckBox, QMessageBox
from PyQt6.QtCore import Qt
from .styles.style_manager import apply_global_style
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Controllers.auth_controller import AuthController
from views.admin_window import AdminWindow
from views.main_window import MainWindow
from views.register_window import RegisterWindow

class LoginWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("皮肤检测 · 登录")
        self.resize(400, 500)
        
        # 应用全局样式
        apply_global_style(self)
        
        # 主布局
        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # 登录卡片容器
        card = QFrame()
        card.setObjectName("card_frame")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(40, 40, 40, 40)
        
        # 标题
        title = QLabel("欢迎回来")
        title.setObjectName("title_label")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(title)
        
        # 副标题
        # P5-7：原文案是「人脸识别 · 颜值测评 · 安全社交」，
        # 三处都在说已不存在的东西 —— 人脸登录从未实现（见 03 文档 A4）、
        # 产品从颜值转向皮肤检测、社交功能已在 P5-5 裁掉。
        subtitle = QLabel("局域网协同 · 手机拍摄 · 电脑分析")
        subtitle.setObjectName("subtitle_label")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(subtitle)
        
        # 输入框
        self.user_input = QLineEdit()
        self.user_input.setPlaceholderText("请输入用户名")
        self.pwd_input = QLineEdit()
        self.pwd_input.setPlaceholderText("请输入密码")
        self.pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        
        card_layout.addWidget(self.user_input)
        card_layout.addWidget(self.pwd_input)
        
        # 记住密码与注册链接
        remember_cb = QCheckBox("记住密码")
        card_layout.addWidget(remember_cb)
        
        # 登录按钮
        login_btn = QPushButton("登 录")
        login_btn.setObjectName("success_btn")
        login_btn.clicked.connect(self.handle_login)
        card_layout.addWidget(login_btn)
        
        # 去注册链接
        register_link = QPushButton("没有账号？去注册")
        register_link.setStyleSheet("background-color: transparent; border: none; color: #9368E9; text-decoration: underline;")
        register_link.clicked.connect(self.go_to_register)
        card_layout.addWidget(register_link)
        
        layout.addWidget(card)
        self.setLayout(layout)

    def handle_login(self):
        """处理登录请求（调用控制器）"""
        username = self.user_input.text().strip()
        password = self.pwd_input.text()
        
        success, message, user_info = AuthController.handle_login(username, password)
        
        if success:
            QMessageBox.information(self, "成功", message)
            self.close()
            # 按角色分流（P5-6）：
            #   admin → 管理端（仅电脑端；手机端登录会被后端 403 拒签令牌）
            #   user  → 普通主窗口
            # 桌面端登录是本地直连 SQLite、不经 HTTP，所以"管理员只在电脑端"
            # 不需要额外判断设备，靠的是网络层边界（见 backend/auth.py）。
            role = str((user_info or {}).get('role') or 'user').lower()
            window_cls = AdminWindow if role == 'admin' else MainWindow
            self.main_window = window_cls(user_info)
            # 连接退出登录信号，重新显示登录窗口
            self.main_window.logout_signal.connect(self.reopen_login)
            self.main_window.show()
        else:
            QMessageBox.warning(self, "错误", message)
    
    def reopen_login(self):
        """重新显示登录窗口"""
        self.show()

    def go_to_register(self):
        """跳转到注册页面"""
        self.register_window = RegisterWindow()
        self.register_window.show()
        self.close()
