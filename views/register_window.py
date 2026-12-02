"""
注册窗口
功能：用户名、密码、确认密码、手机号等表单输入
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, 
    QLabel, QFrame, QMessageBox
)
from PyQt6.QtCore import Qt
from .styles.style_manager import apply_global_style
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Controllers.auth_controller import AuthController

class RegisterWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("皮肤检测 · 注册")
        self.resize(400, 550)
        
        # 应用全局样式
        apply_global_style(self)
        
        # 主布局
        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # 注册卡片容器
        card = QFrame()
        card.setObjectName("card_frame")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(40, 40, 40, 40)
        card_layout.setSpacing(12)
        
        # 标题
        title = QLabel("创建新账号")
        title.setObjectName("title_label")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(title)
        
        # 副标题（P5-7：原为「加入 AI 颜值社交，开启美丽之旅」——社交与颜值均已不在定位内）
        subtitle = QLabel("创建账号后即可在手机端同步你的皮肤记录")
        subtitle.setObjectName("subtitle_label")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(subtitle)
        
        # 输入框
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("请输入用户名（1-6个字符）")
        
        self.phone_input = QLineEdit()
        self.phone_input.setPlaceholderText("请输入手机号（可选）")

        self.pwd_input = QLineEdit()
        self.pwd_input.setPlaceholderText("请输入密码（6-20位）")
        self.pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        
        self.confirm_pwd_input = QLineEdit()
        self.confirm_pwd_input.setPlaceholderText("请再次输入密码")
        self.confirm_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        
        card_layout.addWidget(self.username_input)
        card_layout.addWidget(self.phone_input)
        card_layout.addWidget(self.pwd_input)
        card_layout.addWidget(self.confirm_pwd_input)
        
        # 注册按钮
        register_btn = QPushButton("注 册")
        register_btn.setObjectName("success_btn")
        register_btn.clicked.connect(self.handle_register)
        card_layout.addWidget(register_btn)
        
        # 返回登录链接
        back_to_login = QPushButton("已有账号？返回登录")
        back_to_login.setStyleSheet("background-color: transparent; border: none; color: #9368E9; text-decoration: underline;")
        back_to_login.clicked.connect(self.back_to_login)
        card_layout.addWidget(back_to_login)
        
        layout.addWidget(card)
        self.setLayout(layout)
    
    # ==================== 逻辑层对接方法 ====================
    
    def handle_register(self):
        """处理注册请求（调用控制器）"""
        username = self.username_input.text().strip()
        phone = self.phone_input.text().strip()
        password = self.pwd_input.text()
        confirm_password = self.confirm_pwd_input.text()
        
        success, message = AuthController.handle_register(username, phone, password, confirm_password)
        
        if success:
            QMessageBox.information(self, "成功", message)
            self.back_to_login()
        else:
            QMessageBox.warning(self, "错误", message)
    
    def back_to_login(self):
        """返回登录窗口"""
        # TODO: 关闭当前窗口，打开 LoginWindow
        from .login_window import LoginWindow
        self.login_window = LoginWindow()
        self.login_window.show()
        self.close()
